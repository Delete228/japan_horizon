use super::Targets;
use std::f32::consts::TAU;

// A low-cost state-variable bandpass.
#[derive(Default)]
struct Resonator {
    low: f32,
    band: f32,
}

impl Resonator {
    fn process(&mut self, input: f32, frequency: f32, damping: f32) -> f32 {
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

    fn next(&mut self, dt: f32, skid: f32, spin: f32, gravel: f32) -> f32 {
        // A separate random stream keeps the engine waveform independent of slip.
        self.seed ^= self.seed << 13;
        self.seed ^= self.seed >> 17;
        self.seed ^= self.seed << 5;
        let noise = self.seed as i32 as f32 / 2147483648.;
        // Irregular asphalt patches change the pressure and colour slowly.
        // Fine stick-slip chatter is faster and rougher on a locked tyre.
        let texture = noise * self.gain;
        self.patch += (texture - self.patch) * dt * 39.;
        self.grit += (texture - self.grit) * dt * 750.;
        let patch = (self.patch * 56.).clamp(-1., 1.);
        let grit = (self.grit * 11.).clamp(-1., 1.);
        let pressure = 1. + 0.14 * patch + (0.18 - spin * 0.08) * grit;
        let excitation = texture * pressure;
        // Broad, overlapping bands. A locked contact patch drags lower,
        // spinning the wheel brings up the brighter edge of the rubber.
        let band = |hz: f32| (TAU * dt * hz).min(1.15);
        let body = self
            .body
            .process(excitation, band(365. + 65. * patch), 0.95);
        // Begin with broad noise. Only develop a rubber resonance in a slide.
        let pitch = 825. + 230. * skid + 105. * spin + 125. * patch + 30. * grit;
        let rub = self
            .rub
            .process(excitation, band(pitch), 1.05 - 0.82 * skid * skid);
        let hiss = self.hiss.process(excitation, band(2100. + 220. * spin), 1.);
        let rubber = skid
            * (body * 0.084
                + rub * (0.024 + 0.05 * skid + spin * 0.009)
                + hiss * (0.054 - 0.025 * skid));
        // Sparse bipolar impacts suggest stones even with freely rolling tyres.
        let strikes = if noise.abs() > 0.988 { texture } else { 0. };
        let crunch = self
            .stones
            .process(strikes, band(1450. + 480. * grit), 0.75);
        rubber * (1. - 0.6 * gravel) + gravel * (0.086 * body + 0.21 * crunch)
    }
}

pub(super) struct Synth {
    dt: f32,
    targets: Targets,
    volume: f32,
    cycle: f32,
    seed: u32,
    jitter: f32,
    air: f32,
    pipe: Resonator,
    tread: Tread,
}

impl Synth {
    pub fn new(sample_rate: u32) -> Self {
        Self {
            dt: 1. / sample_rate as f32,
            targets: Targets {
                rpm: 900.,
                ..Targets::default()
            },
            volume: 0.,
            cycle: 0.,
            seed: 0xcab55,
            jitter: 0.,
            air: 0.,
            pipe: Resonator::default(),
            tread: Tread::new(sample_rate),
        }
    }

    pub fn next(&mut self, target: Targets) -> f32 {
        let dt = self.dt;
        let active = target.rpm != 0.;
        if !active && self.volume < 0.0001 {
            self.volume = 0.;
            self.targets.skid = 0.;
            self.targets.gravel = 0.;
            return 0.;
        }
        self.volume += (active as u8 as f32 - self.volume) * 140. * dt;
        let p = &mut self.targets;
        if active {
            p.rpm += (target.rpm - p.rpm) * 48. * dt;
        }
        p.throttle += (target.throttle - p.throttle) * 30. * dt;
        p.skid += (target.skid - p.skid) * dt * if target.skid > p.skid { 18. } else { 12. };
        p.gravel += (target.gravel - p.gravel) * dt * 15.;
        if target.skid > 0. {
            p.spin += (target.spin - p.spin) * dt * 29.;
        }

        self.seed = self.seed.wrapping_mul(1664525).wrapping_add(1013904223);
        let noise = self.seed as i32 as f32 / 2147483648.;
        self.jitter += (noise - self.jitter) * 210. * dt;
        self.air += (noise - self.air) * 7200. * dt;

        // Four-cylinder, four-stroke. One cycle spans two crank revolutions.
        // A little crank-speed flutter and uneven impulses keep the idle alive.
        self.cycle += p.rpm * (dt / 120.) * (1. + self.jitter * 0.055);
        self.cycle -= self.cycle.floor();
        let angle = self.cycle * TAU;
        let firing = angle * 4.;
        let load = p.throttle;
        let revs = (p.rpm / 7600.).min(1.);
        let pulse = (firing.cos() * 0.5 + 0.5).powi(4) - 0.2734375;
        let combustion = pulse * (1. + 0.18 * angle.sin() + self.air * 0.35);
        let pipe = self.pipe.process(combustion, TAU * 195. * dt, 0.43);
        let intake = (2. * angle).sin() * 0.30
            + (firing * 2.).sin() * 0.17
            + (firing * 3.).sin() * 0.10
            + self.air * 0.16;
        let engine = (combustion + pipe * 0.31 + intake * (0.5 + 0.8 * load))
            * (0.09 + 0.14 * load + revs * 0.10);

        let tires = if p.skid > 0.0001 || target.skid > 0. || p.gravel > 0.0001 {
            self.tread.next(dt, p.skid, p.spin, p.gravel)
        } else {
            p.skid = 0.;
            p.gravel = 0.;
            0.
        };
        let mix = (engine + tires) * self.volume;
        mix / (1. + mix.abs())
    }
}
