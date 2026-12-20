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
                pipe_hz: 185.,
                intake_hz: 745.,
                edge: 0.62,
                turbo: 0.,
                shift_s: 0.12,
            },
            Self::Twelve => Timbre {
                pipe_hz: 265.,
                intake_hz: 880.,
                edge: 0.28,
                turbo: 0.,
                shift_s: 0.08,
            },
            Self::Diesel => Timbre {
                pipe_hz: 117.,
                intake_hz: 510.,
                edge: 0.42,
                turbo: 0.46,
                shift_s: 0.08,
            },
            Self::Rally => Timbre {
                pipe_hz: 245.,
                intake_hz: 980.,
                edge: 0.91,
                turbo: 1.,
                shift_s: 0.14,
            },
            Self::Rotary => Timbre {
                pipe_hz: 320.,
                intake_hz: 1170.,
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

    pub fn next(&mut self, dt: f32, p: &Targets, noise: f32) -> f32 {
        let voice = p.voice.timbre();
        self.flutter += (noise - self.flutter) * 185. * dt;
        self.air += (noise - self.air) * 6200. * dt;

        // A short torque cut on the way up, a blip on the way down.
        // The envelope starts and ends at zero to avoid a step in output.
        let engaged = (1. - fade(self.shift, 0.82, 1.)) * fade(self.shift, 0., 0.70);
        self.shift = (self.shift - dt / voice.shift_s).max(0.);
        let demand = 0.73 * p.throttle + 0.27 * p.load;
        let load = if self.upshift {
            demand * (1. - 0.88 * engaged)
        } else {
            demand + (1. - demand) * 0.55 * engaged
        };
        let revs = (p.rpm / 9000.).min(1.);
        let idle = 1. - fade(p.rpm, 1200., 2600.);

        // Keep the exhaust banks, shaft and firing pulses phase locked.
        // One oscillator spans two revolutions. Derive shaft orders 1, 2
        // and 3 by angle addition, including during gear changes.
        let flutter = self.flutter * (0.064 + 0.24 * idle);
        self.cycle += p.rpm * (dt / 120.) * (1. + flutter);
        self.cycle -= self.cycle.floor();
        let (half, other) = (self.cycle * TAU).sin_cos();
        let (s1, c1) = (2. * half * other, 1. - 2. * half * half);
        let (s2, c2) = (2. * c1 * s1, 1. - 2. * s1 * s1);
        let (s3, c3) = (s1 * c2 + c1 * s2, c1 * c2 - s1 * s2);

        // Return the firing wave, events per shaft turn and the lower
        // exhaust and mechanical components that survive throttle lift.
        let (s, c, order, body, level) = match p.voice {
            Voice::FlatFour => (s2, c2, 2., 0.46 * c1 + 0.19 * half, 0.76 + 0.24 * s1),
            Voice::Twelve => {
                // Six events per turn, three per bank. At high RPM favor
                // the bank over the merged exhaust to soften the top note.
                let high = fade(p.rpm, 3500., 7800.);
                let bank = (0.44 + 0.14 * high + 0.21 * s1) * c3 + 0.31 * s2 + 0.26 * c1;
                (
                    2. * s3 * c3,
                    c3 * c3 - s3 * s3,
                    6.,
                    bank,
                    0.69 - 0.29 * high + 0.10 * s1,
                )
            }
            Voice::Diesel => (s2, c2, 2., 0.57 * s1 + 0.17 * c1, 0.84 + 0.25 * half),
            Voice::Rally => (s2, c2, 2., 0.39 * s1 + 0.22 * half, 0.72 + 0.36 * other),
            // A three-rotor fires three times per eccentric shaft turn.
            Voice::Rotary => (
                s3,
                c3,
                3.,
                0.28 * c1 + 0.20 * s2,
                0.77 + 0.21 * s1 + 0.57 * idle * half,
            ),
        };
        let fire_step = p.rpm * order * dt / 60.;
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
            bright += (0.65 * cos + 0.76 * sin) * gain * (1. - fade(cycles, 0.32, 0.44));
        }
        let edge = voice.edge * (0.38 + 0.68 * load);
        let pulse = (0.86 * c + 0.34 * s + edge * bright) * level;
        let texture = 1. + self.flutter * (2.4 + 2.8 * idle) + self.air * 0.48;
        let source = (pulse + body) * texture;

        // Turbulence decays more slowly than the throttle. Release part
        // of the stored pressure as a brief breath on lift and upshifts.
        let boost = voice.turbo * load * fade(p.rpm, 1300., 3900.);
        self.boost += (boost - self.boost) * dt * 8.;
        let release = (self.boost - boost).max(0.);
        let breath = self.air * (0.21 + 0.72 * load + 0.77 * self.boost + 3.6 * release);
        // Uneven gas flow excites the pipe on each exhaust stroke. Keep
        // the resonance audible between pulses, especially on overrun.
        let flow = self.air * (1. + 0.61 * c) * (1.55 + 1.35 * load + 1.7 * self.boost);
        let chatter = if p.voice == Voice::Diesel {
            // Short injection clatter follows the compression peaks.
            noise * (1. + c).powi(2) * (0.12 + 0.12 * idle)
        } else {
            0.
        };
        let band = |hz: f32| (TAU * dt * hz).min(1.05);
        let exhaust = self.pipe.process(source + flow, band(voice.pipe_hz), 0.85);
        let intake = self.intake.process(
            bright * edge * 0.66 + breath + chatter,
            band(voice.intake_hz * (0.87 + 0.20 * revs)),
            0.78,
        );
        let bump = self.mount.process(engaged, band(78.), 0.40);
        let note = source * 0.71
            + exhaust * 0.53
            + intake * (0.23 + 0.26 * load + 0.40 * release)
            + breath * 0.19;
        let gain = (0.065 + 0.092 * load + 0.047 * revs) * (1. - 0.15 * voice.edge);
        note * gain + bump * (0.03 + 0.10 * demand)
    }
}
