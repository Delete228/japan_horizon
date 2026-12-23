//! Vehicle feedback. Game state flows one way into the audio callback.
mod band;
mod district;
mod engine;
mod score;
mod synth;

use cpal::{
    Device, FromSample, SizedSample, Stream, StreamConfig,
    traits::{DeviceTrait, HostTrait, StreamTrait},
};
use district::Mixer;
use engine::Voice;
use model::Input;
use score::Area;
use simulation::Simulation;
use std::sync::{
    Arc,
    atomic::{AtomicBool, AtomicU8, AtomicU64, Ordering::Relaxed},
};
use synth::Synth;

#[derive(Clone, Copy, Default)]
struct Targets {
    rpm: f32,
    throttle: f32,
    voice: Voice,
    gear: i8,
    /// Positive tractive force as a fraction of static weight.
    load: f32,
    speed_mps: f32,
    skid: f32,
    /// Locked contact (-1), sideways scrub (0) or powered wheelspin (+1).
    spin: f32,
    /// Rolling noise on loose aggregate, independent of tire slip.
    gravel: f32,
    /// Fraction of sliding contact power on loose ground.
    loose: f32,
}

fn fade(value: f32, start: f32, end: f32) -> f32 {
    let t = ((value - start) / (end - start)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}

impl Targets {
    fn from_vehicle(sim: &Simulation, input: Input) -> Self {
        let car = &sim.car;
        let speed = car.speed.hypot(car.side_speed);
        let mut power = 0.;
        let mut spin = 0.;
        let mut loose_power = 0.;
        let mut weight_sum = 0.;
        let mut gravel_load = 0.;
        let mut traction = 0.;
        let loose = sim.track.district.wheel_surfaces(car);
        for (wheel, coverage) in car.wheels.iter().zip(loose) {
            // Estimate tread speed relative to the ground in m/s. A locked wheel
            // quiets as the car stops, but a stationary burnout can still roar.
            let (sin, cos) = wheel.slip.abs().sin_cos();
            let ratio = wheel.longitudinal_slip.abs();
            // A faint brush precedes the sustained slide. Keep slow turns quiet.
            let brush = fade(wheel.slip.abs(), 0.08, 0.15) * fade(speed * sin, 0.8, 2.5);
            let slide = fade(wheel.slip.abs(), 0.11, 0.28) * fade(speed * sin, 1., 5.5);
            let lateral = 0.24 * brush + 0.76 * slide;
            let longitudinal =
                fade(ratio, 0.17, 0.68) * fade(ratio * (speed * cos).max(4.), 1.5, 8.);
            // Sum contact power, with two loaded tires enough for full volume.
            let weight = wheel.load.max(0.) / 5200.;
            let drag = weight * longitudinal * longitudinal;
            let contact = drag + weight * lateral * lateral;
            power += contact;
            loose_power += contact * coverage;
            weight_sum += weight;
            gravel_load += weight * coverage;
            traction += wheel.longitudinal_force;
            spin += drag * wheel.longitudinal_slip.signum() * (car.gear as f32).signum();
        }
        Self {
            rpm: car.rpm.clamp(650., 16383.),
            throttle: if car.gear < 0 { input.brake } else { input.gas },
            voice: Voice::for_car(sim.setup().base),
            gear: car.gear,
            load: (traction * car.gear.signum() as f32 / (sim.setup().mass_kg * 9.81))
                .clamp(0., 1.),
            speed_mps: speed,
            skid: power.min(1.).sqrt(),
            spin: spin / power.max(0.001),
            gravel: fade(speed, 0.5, 18.) * gravel_load / weight_sum.max(0.001),
            loose: loose_power / power.max(0.001),
        }
    }

    // One coherent snapshot on every target ABI. RPM zero means muted.
    // Preserve spin and surface separately even with two tires off the road.
    fn pack(self) -> u64 {
        let field = |value: f32, max: f32| value.clamp(0., max).round() as u64;
        field(self.rpm, 16383.)
            | (field(self.throttle * 255., 255.) << 14)
            | (field(self.skid * 127., 127.) << 22)
            | (field(15. + self.spin * 15., 30.) << 29)
            | (field(self.gravel * 63., 63.) << 34)
            | (field(self.speed_mps, 127.) << 40)
            | (((self.gear + 1) as u64 & 15) << 47)
            | ((self.voice as u64) << 51)
            | (field(self.load * 63., 63.) << 54)
            | (field(self.loose * 15., 15.) << 60)
    }

    fn unpack(value: u64) -> Self {
        if value == 0 {
            return Self::default();
        }
        Self {
            rpm: (value & 16383) as f32,
            throttle: ((value >> 14) & 255) as f32 / 255.,
            skid: ((value >> 22) & 127) as f32 / 127.,
            spin: ((value >> 29) & 31) as f32 / 15. - 1.,
            gravel: ((value >> 34) & 63) as f32 / 63.,
            speed_mps: ((value >> 40) & 127) as f32,
            gear: ((value >> 47) & 15) as i8 - 1,
            voice: Voice::decode(((value >> 51) & 7) as u8),
            load: ((value >> 54) & 63) as f32 / 63.,
            loose: (value >> 60) as f32 / 15.,
        }
    }
}

#[derive(Default)]
struct Shared {
    targets: AtomicU64,
    area: AtomicU8,
    failed: AtomicBool,
}

#[derive(Default)]
pub(crate) struct Audio {
    stream: Option<Stream>,
    shared: Arc<Shared>,
}

impl Audio {
    #[cfg(feature = "debug-api")]
    pub fn status(&self) -> (bool, f32) {
        let playing = self.stream.is_some() && !self.shared.failed.load(Relaxed);
        (
            playing,
            Targets::unpack(self.shared.targets.load(Relaxed)).skid,
        )
    }

    pub fn suspend(&mut self) {
        self.shared.targets.store(0, Relaxed);
        self.stream = None;
        // A new endpoint can be selected on the next foreground frame.
        self.shared = Arc::default();
    }

    pub fn update(&mut self, sim: &Simulation, input: Input, enabled: bool) {
        let targets = if enabled {
            Targets::from_vehicle(sim, input).pack()
        } else {
            0
        };
        // The pilot label can lag one buffer. It never changes contact or handling.
        self.shared.area.store(
            Area::pilot(sim.track.pilot.map(simulation::Pilot::id)) as u8,
            Relaxed,
        );
        self.shared.targets.store(targets, Relaxed);
        if self.shared.failed.load(Relaxed) {
            self.stream = None;
        } else if enabled && self.stream.is_none() {
            match open(&self.shared) {
                Ok(stream) => self.stream = Some(stream),
                Err(error) => {
                    self.shared.failed.store(true, Relaxed);
                    eprintln!("Audio unavailable until resume: {error}");
                }
            }
        }
    }
}

type OpenResult = Result<Stream, Box<dyn std::error::Error>>;

fn open(shared: &Arc<Shared>) -> OpenResult {
    let device = cpal::default_host()
        .default_output_device()
        .ok_or("no output device")?;
    #[cfg(target_os = "android")]
    {
        // AAudio's shared stereo mixer. Avoid JNI device enumeration on the render thread.
        let config = StreamConfig {
            channels: 2,
            sample_rate: cpal::SampleRate(48000),
            buffer_size: cpal::BufferSize::Default,
        };
        build::<f32>(&device, &config, shared).or_else(|_| build::<i16>(&device, &config, shared))
    }
    #[cfg(not(target_os = "android"))]
    {
        let config = device.default_output_config()?;
        match config.sample_format() {
            cpal::SampleFormat::F32 => build::<f32>(&device, &config.into(), shared),
            cpal::SampleFormat::I16 => build::<i16>(&device, &config.into(), shared),
            cpal::SampleFormat::I32 => build::<i32>(&device, &config.into(), shared),
            cpal::SampleFormat::U16 => build::<u16>(&device, &config.into(), shared),
            cpal::SampleFormat::F64 => build::<f64>(&device, &config.into(), shared),
            _ => Err("unsupported output format".into()),
        }
    }
}

fn build<T: SizedSample + FromSample<f32>>(
    device: &Device,
    config: &StreamConfig,
    shared: &Arc<Shared>,
) -> OpenResult {
    let channels = config.channels as usize;
    if channels == 0 || config.sample_rate.0 < 8000 {
        return Err("invalid output configuration".into());
    }
    let mut mixer = Mixer::resume(config.sample_rate.0);
    let control = shared.clone();
    let errors = shared.clone();
    let stream = device.build_output_stream(
        config,
        move |data: &mut [T], _| {
            let targets = Targets::unpack(control.targets.load(Relaxed));
            let area = Area::decode(control.area.load(Relaxed));
            for frame in data.chunks_mut(channels) {
                let [left, right] = mixer.next(targets, area);
                if let [l, r] = frame {
                    *l = T::from_sample(left);
                    *r = T::from_sample(right);
                } else {
                    frame.fill(T::from_sample((left + right) * 0.5));
                }
            }
            mixer.checkpoint();
        },
        move |_| errors.failed.store(true, Relaxed),
        None,
    )?;
    stream.play()?;
    Ok(stream)
}

#[test]
fn high_revs_fit_the_audio_frame_without_changing_throttle() {
    let mut sim = Simulation::with_setup(simulation::Setup::b600()).unwrap();
    sim.car.rpm = sim.car.redline_rpm();
    let targets = Targets::from_vehicle(&sim, Input::default());
    let decoded = Targets::unpack(targets.pack());
    assert_eq!(decoded.rpm, sim.car.rpm);
    assert_eq!(decoded.throttle, 0.);
}

#[cfg(test)]
mod tests;

#[cfg(test)]
mod previews;
