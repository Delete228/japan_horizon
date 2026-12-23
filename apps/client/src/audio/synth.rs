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
    color: f32,
    stone: f32,
    drift: f32,
    wear: f32,
    grit: f32,
    body: Resonator,
    rub: Resonator,
    edge: Resonator,
    hiss: Resonator,
    stones: Resonator,
}

impl Tread {
    fn new() -> Self {
        Self {
            seed: 0xba7e0,
            ..Default::default()
        }
    }

    fn next(&mut self, dt: f32, p: &Targets, noise_gain: f32) -> f32 {
        let (skid, spin) = (p.skid, p.spin);
        let pace = fade(p.speed_mps, 1., 55.);
        // A separate random stream keeps the engine waveform independent of slip.
        self.seed ^= self.seed << 13;
        self.seed ^= self.seed >> 17;
        self.seed ^= self.seed << 5;
        let noise = self.seed as i32 as f32 / 2147483648.;
        // Irregular asphalt patches change the pressure and color slowly.
        // Fine stick-slip chatter is faster and rougher on a locked tire.
        let texture = noise * noise_gain;
        self.patch += (texture - self.patch) * dt * 39.;
        self.grit += (texture - self.grit) * dt * 750.;
        self.color += (self.patch - self.color) * dt * 31.;
        let patch = (self.color * 69.).clamp(-1., 1.);
        let grit = (self.grit * 11.).clamp(-1., 1.);
        // Grip breaks with a short brighter edge. Let it settle into
        // a broad sliding sound, with slower, uncorrelated pressure changes.
        self.drift += (texture - self.drift) * dt * 5.;
        let drift = (self.drift * 164.).clamp(-1., 1.);
        self.wear += (skid - self.wear) * dt * if skid > self.wear { 1.8 } else { 7. };
        let onset = (skid - self.wear).max(0.);
        let pressure = 1. + 0.12 * patch + 0.11 * drift + (0.11 - spin * 0.05) * grit;
        let excitation = texture * pressure;
        // Broad, overlapping bands. A locked contact patch drags lower,
        // spinning the wheel brings up the brighter edge of the rubber.
        let band = |hz: f32| (TAU * dt * hz).min(1.05);
        let body = self
            .body
            .process(excitation, band(320. + 54. * patch + 60. * spin), 0.95);
        // Begin with broad noise. Only develop a rubber resonance in a slide.
        let pitch = 585.
            + 144. * skid
            + 125. * pace
            + 147. * spin
            + 80. * patch
            + 48. * drift
            + 140. * onset;
        let rub = self.rub.process(
            excitation,
            band(pitch),
            0.9 - 0.67 * skid - 0.12 * onset + 0.02 * drift,
        );
        // Stagger the two tread modes so a sustained slide has a moving peak.
        let edge = self.edge.process(
            excitation,
            band(1.38 * pitch - 185. * patch - 124. * drift),
            0.86 - 0.40 * skid,
        );
        let hiss = self.hiss.process(excitation, band(2100. + 220. * spin), 1.);
        let rubber = 0.88
            * skid
            * (body * (0.109 - 0.024 * spin)
                + rub * (0.014 + 0.038 * skid - spin * 0.003)
                + edge * (0.018 * skid + 0.027 * onset)
                + hiss * (0.039 - 0.019 * skid + 0.011 * onset));
        // Sparse bipolar impacts suggest stones even with freely rolling tires.
        let strikes = if noise.abs() > 0.992 { texture } else { 0. };
        self.stone += (strikes - self.stone) * (dt * 9800.).min(1.);
        let crunch = self
            .stones
            .process(self.stone, band(1260. + 390. * grit), 0.75);
        let rolling = pace * (0.018 * body + 0.010 * hiss);
        let churn = p.loose * skid;
        rolling
            + rubber * (1. - 0.82 * p.loose)
            + (p.gravel + churn * 0.7) * (0.079 * body + 0.38 * crunch)
            + churn * hiss * 0.036
    }
}

pub(super) struct Synth {
    dt: f32,
    targets: Targets,
    volume: f32,
    noise_gain: f32,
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
            // Keep the noise energy in each audio band similar across devices.
            noise_gain: (sample_rate as f32 / 48000.).sqrt(),
            seed: 0xcab55,
            engine: Engine::default(),
            tread: Tread::new(),
        }
    }

    pub fn next(&mut self, target: Targets) -> f32 {
        let (engine, tires) = self.layers(target);
        // Leave room for the combustion and tread peaks to coincide.
        let mix = engine + tires;
        mix / (1. + mix.abs())
    }

    pub(super) fn layers(&mut self, target: Targets) -> (f32, f32) {
        let dt = self.dt;
        let p = &mut self.targets;
        // Fade out the old car before resetting the resonators and gear.
        let switching = target.voice != p.voice && self.volume > 0.;
        if target.rpm == 0. || switching {
            self.volume = (self.volume - dt * 100.).max(0.);
            if self.volume == 0. {
                return (0., 0.);
            }
        } else {
            if self.volume == 0. {
                self.engine = Engine::default();
                self.tread = Tread::new();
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
            let spin = if target.skid > 0. { target.spin } else { 0. };
            p.spin += (spin - p.spin) * dt * 29.;
            if target.skid > 0. {
                p.loose += (target.loose - p.loose) * dt * 20.;
            }
        }

        self.seed = self.seed.wrapping_mul(1664525).wrapping_add(1013904223);
        let noise = self.seed as i32 as f32 / 2147483648.;
        let engine = self.engine.next(dt, p, noise, self.noise_gain);
        let tires = if p.skid > 0.0001 || p.gravel > 0.0001 || p.speed_mps > 1. {
            self.tread.next(dt, p, self.noise_gain)
        } else {
            0.
        };
        let gain = self.volume * 0.72;
        (engine * gain, tires * gain)
    }
}
