use super::{Targets, engine::Engine, fade};
use std::f32::consts::TAU;

// A low-cost state-variable bandpass.
#[derive(Default)]
pub(super) struct Resonator {
    low: f32,
    band: f32,
}

impl Resonator {
    pub(super) fn process(&mut self, input: f32, frequency: f32, damping: f32) -> f32 {
        self.low += frequency * self.band;
        self.band += frequency * (input - self.low - damping * self.band);
        self.band
    }
}

#[derive(Default)]
struct Tread {
    seed: u32,
    patch: f32,
    grit: f32,
    body: Resonator,
    rub: Resonator,
    edge: Resonator,
    hiss: Resonator,
    stones: Resonator,
    gain: f32,
}

impl Tread {
    fn new(rate: u32) -> Self {
        Self {
            seed: 0xba7e0,
            // Keep the noise energy in each audio band similar across devices.
            gain: (rate as f32 / 48000.).sqrt(),
            ..Default::default()
        }
    }

    fn next(&mut self, dt: f32, p: &Targets) -> f32 {
        let (skid, spin) = (p.skid, p.spin);
        let pace = fade(p.speed_mps, 1., 55.);
        // A separate random stream keeps the engine waveform independent of slip.
        self.seed ^= self.seed << 13;
        self.seed ^= self.seed >> 17;
        self.seed ^= self.seed << 5;
        let noise = self.seed as i32 as f32 / 2147483648.;
        // Irregular asphalt patches change the pressure and color slowly.
        // Fine stick-slip chatter is faster and rougher on a locked tire.
        let texture = noise * self.gain;
        self.patch += (texture - self.patch) * dt * 39.;
        self.grit += (texture - self.grit) * dt * 750.;
        let patch = (self.patch * 56.).clamp(-1., 1.);
        let grit = (self.grit * 11.).clamp(-1., 1.);
        let pressure = 1. + 0.14 * patch + (0.18 - spin * 0.08) * grit;
        let excitation = texture * pressure;
        // Broad, overlapping bands. A locked contact patch drags lower,
        // spinning the wheel brings up the brighter edge of the rubber.
        let band = |hz: f32| (TAU * dt * hz).min(1.05);
        let body = self
            .body
            .process(excitation, band(365. + 65. * patch), 0.95);
        // Begin with broad noise. Only develop a rubber resonance in a slide.
        let pitch = 760. + 210. * skid + 120. * pace + 105. * spin + 110. * patch + 22. * grit;
        let rub = self
            .rub
            .process(excitation, band(pitch), 1.05 - 0.92 * skid * skid);
        // Stagger the two tread modes so a sustained slide has a moving peak.
        let edge = self.edge.process(
            excitation,
            band(1.53 * pitch - 185. * patch),
            0.5 - 0.4 * skid,
        );
        let hiss = self.hiss.process(excitation, band(2100. + 220. * spin), 1.);
        let rubber = skid
            * (body * 0.084
                + rub * (0.022 + 0.038 * skid + spin * 0.009)
                + edge * (0.024 * skid * skid)
                + hiss * (0.054 - 0.025 * skid));
        // Sparse bipolar impacts suggest stones even with freely rolling tires.
        let strikes = if noise.abs() > 0.988 { texture } else { 0. };
        let crunch = self
            .stones
            .process(strikes, band(1450. + 480. * grit), 0.75);
        let rolling = pace * (0.018 * body + 0.010 * hiss);
        let churn = p.loose * skid;
        rolling
            + rubber * (1. - 0.82 * p.loose)
            + (p.gravel + churn * 0.7) * (0.086 * body + 0.21 * crunch)
            + churn * hiss * 0.042
    }
}

pub(super) struct Synth {
    dt: f32,
    targets: Targets,
    volume: f32,
    seed: u32,
    engine: Engine,
    tread: Tread,
}

impl Synth {
    pub fn new(sample_rate: u32) -> Self {
        Self {
            dt: 1. / sample_rate as f32,
            targets: Targets::default(),
            volume: 0.,
            seed: 0xcab55,
            engine: Engine::default(),
            tread: Tread::new(sample_rate),
        }
    }

    pub fn next(&mut self, target: Targets) -> f32 {
        let dt = self.dt;
        let p = &mut self.targets;
        // Fade out the old car before resetting the resonators and gear.
        let switching = target.voice != p.voice && self.volume > 0.;
        if target.rpm == 0. || switching {
            self.volume = (self.volume - dt * 100.).max(0.);
            if self.volume == 0. {
                return 0.;
            }
        } else {
            if self.volume == 0. {
                self.engine = Engine::default();
                self.tread = Tread::new((1. / dt).round() as u32);
                *p = Targets {
                    rpm: target.rpm,
                    gear: target.gear,
                    voice: target.voice,
                    ..Default::default()
                };
            }
            self.volume += (1. - self.volume) * 140. * dt;
            if target.gear != p.gear && p.gear > 0 && target.gear > 0 {
                self.engine.change_gear(target.gear > p.gear);
            }
            p.gear = target.gear;
            p.rpm += (target.rpm - p.rpm) * 48. * dt;
            p.throttle += (target.throttle - p.throttle) * 30. * dt;
            p.load += (target.load - p.load) * 30. * dt;
            p.speed_mps += (target.speed_mps - p.speed_mps) * 25. * dt;
            p.skid += (target.skid - p.skid) * dt * if target.skid > p.skid { 18. } else { 12. };
            p.gravel += (target.gravel - p.gravel) * dt * 15.;
            if target.skid > 0. {
                p.spin += (target.spin - p.spin) * dt * 29.;
                p.loose += (target.loose - p.loose) * dt * 20.;
            }
        }

        self.seed = self.seed.wrapping_mul(1664525).wrapping_add(1013904223);
        let noise = self.seed as i32 as f32 / 2147483648.;
        let engine = self.engine.next(dt, p, noise);
        let tires = if p.skid > 0.0001 || p.gravel > 0.0001 || p.speed_mps > 1. {
            self.tread.next(dt, p)
        } else {
            0.
        };
        // Leave room for the combustion and tread peaks to coincide.
        let mix = (engine + tires) * self.volume * 0.72;
        mix / (1. + mix.abs())
    }
}
