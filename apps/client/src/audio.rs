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
}

impl Targets {
    fn from_vehicle(sim: &Simulation, input: Input) -> Self {
        let car = &sim.car;
        let speed = car.speed.hypot(car.side_speed);
        let mut skid: f32 = 0.;
        for wheel in &car.wheels {
            // Slip angle in radians and longitudinal slip ratio. Fade scrub out
            // at parking speeds and ignore a spinning, unloaded wheel.
            let lateral = (wheel.slip.abs() - 0.065) / 0.18;
            let longitudinal = (wheel.longitudinal_slip.abs() - 0.16) / 0.58;
            let contact = (wheel.load / 1600.).clamp(0., 1.);
            skid = skid.max(lateral.max(longitudinal).clamp(0., 1.) * contact);
        }
        Self {
            rpm: car.rpm.clamp(650., 8800.),
            throttle: if car.gear < 0 { input.brake } else { input.gas },
            skid: skid * ((speed - 2.) / 6.).clamp(0., 1.),
        }
    }

    // A single atomic frame on every ABI. Zero RPM means muted.
    fn pack(self) -> u32 {
        let unit = |x: f32| (x.clamp(0., 1.) * 255.).round() as u32;
        self.rpm as u32 | (unit(self.throttle) << 16) | (unit(self.skid) << 24)
    }

    fn unpack(value: u32) -> Self {
        Self {
            rpm: (value & 65535) as f32,
            throttle: ((value >> 16) & 255) as f32 / 255.,
            skid: (value >> 24) as f32 / 255.,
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

#[cfg(test)]
mod tests;
