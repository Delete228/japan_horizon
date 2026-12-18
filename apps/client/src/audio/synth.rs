use super::Targets;
use std::f32::consts::TAU;

// A low-cost state-variable bandpass for the squeal's moving resonances.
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

pub(super) struct Synth {
    dt: f32,
    targets: Targets,
    volume: f32,
    cycle: f32,
    seed: u32,
    jitter: f32,
    air: f32,
    pipe: Resonator,
    rubber: [Resonator; 2],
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
            rubber: Default::default(),
        }
    }

    pub fn next(&mut self, target: Targets) -> f32 {
        let dt = self.dt;
        let active = target.rpm != 0.;
        if !active && self.volume < 0.0001 {
            self.volume = 0.;
            return 0.;
        }
        self.volume += (active as u8 as f32 - self.volume) * 140. * dt;
        let p = &mut self.targets;
        if active {
            p.rpm += (target.rpm - p.rpm) * 48. * dt;
        }
        p.throttle += (target.throttle - p.throttle) * 30. * dt;
        p.skid += (target.skid - p.skid) * dt * if target.skid > p.skid { 45. } else { 14. };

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

        // Narrow resonances emerge from contact noise as grip runs out.
        let pitch = 770. + p.skid * 270. + self.jitter * 540.;
        let freq = TAU * dt * pitch.clamp(570., 1190.);
        let low = self.rubber[0].process(noise, freq, 0.038);
        let high = self.rubber[1].process(noise, freq * 1.39, 0.065);
        let tires = p.skid * (0.055 * low + 0.032 * high + noise * 0.032);
        let mix = (engine + tires) * self.volume;
        mix / (1. + mix.abs())
    }
}
