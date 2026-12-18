//! Vehicle feedback. Game state flows one way into the audio callback.
mod synth;

use cpal::{
    Device, FromSample, SizedSample, Stream, StreamConfig,
    traits::{DeviceTrait, HostTrait, StreamTrait},
};
use model::Input;
use simulation::Simulation;
use std::sync::{
    Arc,
    atomic::{AtomicBool, AtomicU32, Ordering::Relaxed},
};
use synth::Synth;

#[derive(Clone, Copy, Default)]
struct Targets {
    rpm: f32,
    throttle: f32,
    skid: f32,
    /// Locked contact (-1), sideways scrub (0) or powered wheelspin (+1).
    spin: f32,
    /// Rolling noise on loose aggregate, independent of tyre slip.
    gravel: f32,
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
        for wheel in &car.wheels {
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
            // Sum contact power, with two loaded tyres enough for full volume.
            let weight = wheel.load / 5200.;
            let drag = weight * longitudinal * longitudinal;
            power += drag + weight * lateral * lateral;
            spin += drag * wheel.longitudinal_slip.signum() * (car.gear as f32).signum();
        }
        Self {
            rpm: car.rpm.clamp(650., 16383.),
            throttle: if car.gear < 0 { input.brake } else { input.gas },
            skid: power.min(1.).sqrt(),
            spin: spin / power.max(0.001),
            gravel: if sim.road_kind() == Some(simulation::RoadKind::Gravel) {
                fade(speed, 0.5, 18.)
            } else {
                0.
            },
        }
    }

    // A single atomic frame on every ABI. RPM (14 bits, zero means muted),
    // throttle (8), scrub level (6), contact character (4). Codes 0..8
    // encode signed spin on asphalt, 9..15 encode loose gravel intensity.
    fn pack(self) -> u32 {
        let throttle = (self.throttle.clamp(0., 1.) * 255.).round() as u32;
        let skid = (self.skid * 63.).round() as u32;
        let gravel = (self.gravel * 7.).round() as u32;
        let contact = if gravel > 0 {
            8 + gravel
        } else {
            (self.spin * 4. + 4.).round() as u32
        };
        self.rpm as u32 | (throttle << 14) | (skid << 22) | (contact << 28)
    }

    fn unpack(value: u32) -> Self {
        let contact = value >> 28;
        Self {
            rpm: (value & 16383) as f32,
            throttle: ((value >> 14) & 255) as f32 / 255.,
            skid: ((value >> 22) & 63) as f32 / 63.,
            spin: if contact > 8 {
                0.
            } else {
                (contact as f32 - 4.) / 4.
            },
            gravel: contact.saturating_sub(8) as f32 / 7.,
        }
    }
}

#[derive(Default)]
struct Shared {
    targets: AtomicU32,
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
    let mut synth = Synth::new(config.sample_rate.0);
    let control = shared.clone();
    let errors = shared.clone();
    let stream = device.build_output_stream(
        config,
        move |data: &mut [T], _| {
            let targets = Targets::unpack(control.targets.load(Relaxed));
            for frame in data.chunks_mut(channels) {
                frame.fill(T::from_sample(synth.next(targets)));
            }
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
