// SPDX-License-Identifier: GPL-3.0-only
//! Crank-synchronous combustion, intake and exhaust. No recorded samples.
use super::{Targets, fade, synth::Resonator};
use simulation::Base;
use std::f32::consts::TAU;

#[derive(Default, Clone, Copy, Debug, PartialEq, Eq)]
#[repr(u8)]
pub(super) enum Voice {
    #[default]
    FlatFour,
    Twelve,
    Diesel,
    Rally,
    Rotary,
}

struct Timbre {
    pipe_hz: f32,
    intake_hz: f32,
    edge: f32,
    turbo: f32,
    shift_s: f32,
}

impl Voice {
    pub fn for_car(base: Base) -> Self {
        match base {
            Base::Stock | Base::B600 => Self::FlatFour,
            Base::Supercar => Self::Twelve,
            Base::Suv => Self::Diesel,
            Base::Rally => Self::Rally,
            Base::Drift => Self::Rotary,
        }
    }

    pub fn decode(code: u8) -> Self {
        match code {
            1 => Self::Twelve,
            2 => Self::Diesel,
            3 => Self::Rally,
            4 => Self::Rotary,
            _ => Self::FlatFour,
        }
    }

    fn timbre(self) -> Timbre {
        match self {
            Self::FlatFour => Timbre {
                pipe_hz: 151.,
                intake_hz: 635.,
                edge: 0.68,
                turbo: 0.,
                shift_s: 0.12,
            },
            Self::Twelve => Timbre {
                pipe_hz: 282.,
                intake_hz: 770.,
                edge: 0.28,
                turbo: 0.,
                shift_s: 0.08,
            },
            Self::Diesel => Timbre {
                pipe_hz: 103.,
                intake_hz: 450.,
                edge: 0.42,
                turbo: 0.55,
                shift_s: 0.08,
            },
            Self::Rally => Timbre {
                pipe_hz: 212.,
                intake_hz: 820.,
                edge: 0.91,
                turbo: 1.,
                shift_s: 0.095,
            },
            Self::Rotary => Timbre {
                pipe_hz: 245.,
                intake_hz: 925.,
                edge: 0.79,
                turbo: 0.8,
                shift_s: 0.12,
            },
        }
    }
}

#[derive(Default)]
pub(super) struct Engine {
    cycle: f32,
    flutter: f32,
    air: f32,
    filtered: f32,
    firing: f32,
    charge: f32,
    pressure: f32,
    shell: Resonator,
    manifold: Resonator,
    coast: Resonator,
    boost: f32,
    shift: f32,
    upshift: bool,
    pipe: Resonator,
    intake: Resonator,
    mount: Resonator,
}

impl Engine {
    pub fn change_gear(&mut self, upshift: bool) {
        self.shift = 1.;
        self.upshift = upshift;
    }

    pub fn next(&mut self, dt: f32, p: &Targets, noise: f32, gain: f32) -> f32 {
        let voice = p.voice.timbre();
        // Normalize energy per Hz for the filtered noise paths.
        let random = noise;
        let noise = random * gain;
        self.flutter += (noise - self.flutter) * 185. * dt;
        self.air += (noise - self.air) * 4600. * dt;
        self.filtered += (self.air - self.filtered) * (6200. * dt).min(1.);

        // A short torque cut on the way up, a blip on the way down.
        // The envelope starts and ends at zero to avoid a step in output.
        let engaged = (1. - fade(self.shift, 0.82, 1.)) * fade(self.shift, 0., 0.70);
        self.shift = (self.shift - dt / voice.shift_s).max(0.);
        let demand = 0.65 * p.throttle + 0.35 * p.load;
        let load = if self.upshift {
            demand * (1. - 0.88 * engaged)
        } else {
            demand + (1. - demand) * 0.55 * engaged
        };
        let revs = (p.rpm / 9000.).min(1.);
        let idle = 1. - fade(p.rpm, 1450., 2650.);
        let coast = (1. - fade(load, 0.015, 0.4)) * (1. - idle);

        // Keep the exhaust banks, shaft and firing pulses phase locked.
        // One oscillator spans two revolutions. Derive shaft orders 1, 2
        // and 3 by angle addition, including during gear changes.
        let flutter = self.flutter * (0.088 + 0.43 * idle);
        self.cycle += p.rpm * (dt / 120.) * (1. + flutter);
        self.cycle -= self.cycle.floor();
        let (half, other) = (self.cycle * TAU).sin_cos();
        let (s1, c1) = (2. * half * other, 1. - 2. * half * half);
        let (s2, c2) = (2. * c1 * s1, 1. - 2. * s1 * s1);
        let (s3, c3) = (s1 * c2 + c1 * s2, c1 * c2 - s1 * s2);

        // Return the firing wave, events per shaft turn and the lower
        // exhaust and mechanical components that survive throttle lift.
        let (s, c, order, body, level) = match p.voice {
            Voice::FlatFour => (
                s2,
                c2,
                2.,
                0.63 * c1 + 0.24 * half + 0.15 * s3,
                0.62 + 0.39 * s1,
            ),
            Voice::Twelve => {
                // Six events per turn, three per bank. At high RPM favor
                // the bank over the merged exhaust to soften the top note.
                let high = fade(p.rpm, 3500., 7800.);
                let bank = (0.52 + 0.15 * high + 0.36 * s1) * c3 + 0.30 * s2 + 0.35 * c1;
                (
                    2. * s3 * c3,
                    c3 * c3 - s3 * s3,
                    6.,
                    bank,
                    0.64 - 0.26 * high + 0.13 * s1,
                )
            }
            Voice::Diesel => (s2, c2, 2., 0.56 * s1 + 0.27 * c1, 0.73 + 0.29 * half),
            Voice::Rally => (
                s2,
                c2,
                2.,
                0.23 * s1 + 0.26 * half + 0.25 * c3,
                0.71 + 0.47 * other,
            ),
            // A three-rotor fires three times per eccentric shaft turn.
            Voice::Rotary => (
                s3,
                c3,
                3.,
                0.35 * c1 + 0.39 * s2 + 0.29 * idle * half,
                0.69 + 0.34 * s1 + 0.60 * idle * half,
            ),
        };
        // Vary the pressure of successive exhaust strokes without stepping
        // the oscillator. Keep a noisy, short blowdown even at idle, where
        // a handful of harmonics alone produces almost inaudible bass.
        let fire_step = p.rpm * order * dt / 60.;
        let phase = (self.cycle * (2. * order) + 0.5).fract();
        if phase < self.firing {
            self.charge = (1. + (0.37 + idle * 0.13) * random).clamp(0.24, 1.8);
        }
        self.firing = phase;
        let burst = self.charge * (0.5 + 0.5 * c).powi(3);
        self.pressure += (burst - self.pressure) * (dt * 1800.).min(1.);
        let plume = self.pressure;
        // Round off the exhaust pulse as it climbs out of the pipe's band.
        // Suppress orders before Nyquist even on an 8 kHz output device.
        let mut bright = 0.;
        let (mut sin, mut cos) = (s, c);
        for (index, gain) in [0.53, 0.34, 0.22, 0.13, 0.07].into_iter().enumerate() {
            let cycles = fire_step * (index + 2) as f32;
            if cycles >= 0.44 {
                break;
            }
            (sin, cos) = (sin * c + cos * s, cos * c - sin * s);
            // Let higher orders roll away as the note climbs.
            let hz = cycles / dt;
            bright += (0.65 * cos + 0.76 * sin)
                * gain
                * (1. - fade(cycles, 0.32, 0.44))
                * (1. - 0.85 * fade(hz, 740., 1770.));
        }
        let edge = voice.edge * (0.2 + 0.96 * load);
        let pulse = ((0.57 - 0.26 * coast) * c + 0.32 * s + edge * bright) * level;
        let texture = 1. + self.flutter * (3.8 + 3.5 * idle);
        let source = (pulse + body * (0.67 + 0.33 * coast)) * texture;

        // A short discharge on lift. The Focus vents hardest, the diesel
        // builds pressure slowly and the rotary keeps some air on overrun.
        let boost = voice.turbo * load * fade(p.rpm, 1300., 3900.);
        self.boost += (boost - self.boost) * dt * if p.voice == Voice::Diesel { 4. } else { 8. };
        let release = (self.boost - boost).max(0.);
        let band = |hz: f32| (TAU * dt * hz).min(1.05);
        let flow = self.filtered * (0.98 + 3.5 * plume) * (1.2 + 1.4 * load + self.boost * 0.48);
        let exhaust = self.pipe.process(
            source + flow + 1.4 * plume * level,
            band(voice.pipe_hz),
            1.08,
        );
        let manifold = self.manifold.process(
            flow + 0.43 * source,
            band(voice.pipe_hz * (1.86 + 0.52 * load)),
            0.82,
        );

        // The throttle opens the intake. A closed throttle leaves a lower,
        // hollow exhaust and transmission noise at exactly the same RPM.
        let air = self.air * (0.35 + 0.81 * load + 0.8 * self.boost + 8. * release);
        let intake = self.intake.process(
            bright * edge * 0.38 + air + 0.51 * flow,
            band(voice.intake_hz * (0.74 + 0.16 * revs + 0.23 * load)),
            1.03,
        );
        let drag = self.coast.process(
            noise * (1. + 2. * plume) + 0.22 * s2,
            band(330. + 180. * revs),
            0.79,
        );
        let shell = self.shell.process(noise * plume, band(2180.), 0.93);
        let mechanical = match p.voice {
            Voice::Diesel => shell * (0.32 + 0.46 * idle) + 0.22 * drag,
            Voice::Rally => shell * (0.15 + 0.12 * load) + 0.46 * release * intake,
            Voice::Rotary => shell * 0.15 + 0.28 * manifold * (0.5 + idle * half),
            Voice::Twelve => shell * 0.09 + 0.07 * intake,
            Voice::FlatFour => shell * (0.09 + 0.12 * idle) + 0.14 * manifold * s1,
        };
        let bump = self.mount.process(engaged, band(78.), 0.40);
        let note = source * 0.60
            + exhaust * 0.51
            + manifold * 0.31
            + intake * (0.09 + 0.28 * load + 0.34 * release)
            + mechanical
            + 0.62 * coast * drag
            + air * (0.035 + 0.15 * release);
        let gain = (0.063 + 0.104 * load + 0.027 * revs) * (1. - 0.13 * voice.edge);
        // Give the environment space while parked. The pedal brings the
        // engine back immediately, even before the shaft speeds up.
        let parked = idle * (1. - load) * (1. - fade(p.speed_mps, 0.5, 4.));
        note * gain * (1. - 0.26 * parked) + bump * (0.03 + 0.10 * demand)
    }
}
