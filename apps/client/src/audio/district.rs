// SPDX-License-Identifier: GPL-3.0-only
//! Two independent listening clocks, one band and a continuous ambient bed.
use super::{
    Synth, Targets,
    band::Band,
    fade,
    score::{Area, SONGS, Schedule},
    synth::Resonator,
};
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

// Android recreates the client across the route picker. The process owns
// these bookmarks. Nothing in the callback accesses preferences or storage.
static BOOKMARKS: [AtomicU64; 2] = [AtomicU64::new(0), AtomicU64::new(0)];

pub(super) struct Mixer {
    car: Synth,
    band: Band,
    air: Air,
    schedules: [Schedule; 2],
    area: Area,
    dt: f64,
    master: f32,
    music: f32,
    ambience: [f32; 2],
    last_tick: u32,
    duck: f32,
}

impl Mixer {
    pub fn new(rate: u32, positions: [u64; 2]) -> Self {
        Self {
            car: Synth::new(rate),
            band: Band::new(rate),
            air: Air::new(
                rate,
                (positions[0] ^ positions[0] >> 32 ^ positions[1].rotate_left(21)) as u32,
            ),
            schedules: std::array::from_fn(|i| Schedule::restore(i, positions[i])),
            area: Area::Outside,
            dt: 1. / rate as f64,
            master: 0.,
            music: 0.,
            ambience: [0.; 2],
            last_tick: u32::MAX,
            duck: 0.,
        }
    }

    pub fn resume(rate: u32) -> Self {
        // Vary the first performance on a cold start. Only the thread that
        // opens the audio device reads wall time. Each district then follows
        // samples heard, independent of speed, route resets and sim.ticks.
        let seed = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap_or_default()
            .subsec_nanos();
        Self::new(
            rate,
            std::array::from_fn(|i| {
                let saved = BOOKMARKS[i].load(Relaxed);
                if saved == 0 {
                    u64::from(1 + (seed >> (8 * i)) % 120) << 32
                } else {
                    saved
                }
            }),
        )
    }

    pub fn checkpoint(&self) {
        for (clock, slot) in self.schedules.iter().zip(&BOOKMARKS) {
            slot.store(clock.pack(), Relaxed);
        }
    }

    pub fn next(&mut self, target: Targets, area: Area) -> [f32; 2] {
        let car = self.car.next(target);
        let background = self.background(area, target);
        // Preserve the vehicle path bit for bit outside the pilot. Bound
        // background peaks in the remaining headroom without ducking the car.
        background.map(|v| car + (1. - car.abs()) * v / (1. + 4. * v.abs()))
    }

    pub fn background(&mut self, area: Area, target: Targets) -> [f32; 2] {
        let dt = self.dt as f32;
        self.master = if target.rpm == 0. {
            (self.master - 100. * dt).max(0.)
        } else {
            (self.master + 48. * dt).min(1.)
        };
        if self.master == 0.
            || self.area == Area::Outside && area == Area::Outside && self.ambience == [0.; 2]
        {
            return [0.; 2];
        }
        // Fade through the environment so unrelated keys never compete.
        if self.area != area {
            self.music = (self.music - 0.65 * dt).max(0.);
            if self.music == 0. {
                self.area = area;
                self.band.clear_notes();
                self.last_tick = u32::MAX;
            }
        } else {
            self.music = (self.music + 0.48 * dt).min(1.);
        }
        for (amount, place) in self.ambience.iter_mut().zip([Area::City, Area::Pass]) {
            *amount = (*amount + if area == place { dt * 0.45 } else { -dt * 0.45 }).clamp(0., 1.);
        }
        let air = self.air.next(dt, self.ambience);
        let pool = match self.area {
            Area::City => 0,
            Area::Pass => 1,
            Area::Outside => return air.map(|x| x * self.master),
        };
        let clock = &mut self.schedules[pool];
        let song = &SONGS[clock.song];
        let t = clock.seconds;
        let tick = (t * song.bpm as f64 / 15.) as u32;
        if tick != self.last_tick {
            self.last_tick = tick;
            song.arrange(&mut self.band, clock.song, clock.serial, tick);
        }
        let gate = fade(t as f32, 0., 3.) * fade((clock.duration - t) as f32, 0., 7.);
        clock.advance(self.dt);
        let notes = self.band.next();
        let busy = (0.44 * target.throttle + 0.29 * target.skid).clamp(0., 0.64);
        self.duck += (busy - self.duck) * dt * if busy > self.duck { 6. } else { 1.25 };
        let gain = 0.042 * gate * fade(self.music, 0., 1.) * (1. - self.duck);
        std::array::from_fn(|ch| (air[ch] + notes[ch] * gain) * self.master)
    }
}

struct Air {
    seed: u32,
    noise_gain: f32,
    wind: f32,
    slow: f32,
    bed: Resonator,
    leaves: Resonator,
    traffic: Resonator,
    event: f32,
    distance: f32,
    phase: f32,
    rail: Resonator,
}

impl Air {
    fn new(rate: u32, offset: u32) -> Self {
        let seed = offset.wrapping_mul(1_664_525).wrapping_add(0xc10d).max(1);
        Self {
            seed,
            noise_gain: (rate as f32 / 48000.).sqrt(),
            wind: 0.,
            slow: 0.,
            bed: Resonator::default(),
            leaves: Resonator::default(),
            traffic: Resonator::default(),
            event: -3. - (seed % 875) as f32 * 0.01,
            distance: seed.rotate_left(12) as i32 as f32 / 2147483648.,
            phase: 0.,
            rail: Resonator::default(),
        }
    }
    fn next(&mut self, dt: f32, [city, pass]: [f32; 2]) -> [f32; 2] {
        use std::f32::consts::TAU;
        self.seed ^= self.seed << 13;
        self.seed ^= self.seed >> 17;
        self.seed ^= self.seed << 5;
        let random = self.seed as i32 as f32 / 2147483648.;
        let x = random * self.noise_gain;
        self.wind += (x - self.wind) * dt * 2.;
        self.slow += (self.wind - self.slow) * dt * 1.5;
        let breeze = (0.66 + 130. * self.slow).clamp(0.22, 1.);
        let band = |hz: f32| (TAU * hz * dt).min(1.05);
        let low = self.bed.process(x, band(177.), 1.);
        let rustle = self.leaves.process(x, band(1650.), 1.);
        let mid = self.traffic.process(x, band(590.), 0.91);
        // An occasional distant pass-by in town, a short falling call on
        // the pass. Random intervals, perspective and call register.
        self.event += dt;
        if self.event > 7. {
            self.event = -13. - random * 10.;
            self.distance = self.seed.rotate_left(13) as i32 as f32 / 2147483648.;
        }
        let t = self.event;
        let near = fade(t, 0., 3.) * fade(7. - t, 0., 4.);
        // Two bogies per carriage. A narrow rail band drops slightly
        // in pitch as the train goes by, with a softer bed between joints.
        let joint = (t * (1.32 + 0.17 * self.distance)).fract().max(0.);
        let thump =
            (1. - 11. * (joint - 0.10).abs()).max(0.) + (1. - 12. * (joint - 0.31).abs()).max(0.);
        let steel = self.rail.process(
            x,
            band(490. + 60. * self.distance - 85. * fade(t, 2., 5.)),
            0.15,
        );
        let drive = city
            * near
            * (0.73 + 0.27 * self.distance)
            * (0.034 * low
                + 0.009 * mid
                + 0.004 * rustle
                + 0.008 * steel
                + thump * (0.036 * mid + 0.089 * low));
        let pan = (t - 3.) * 0.18;
        let mut call = 0.;
        if pass > 0. && (0.0..0.67).contains(&t) {
            let u = if t < 0.4 { t } else { t - 0.4 };
            let hz = 1720. + 230. * self.distance + if t < 0.4 { 260. } else { 0. } - 1400. * u;
            self.phase = (self.phase + hz * dt).fract();
            call = 0.004
                * pass
                * fade(u, 0., 0.04)
                * fade(0.25 - u, 0., 0.17)
                * (TAU * self.phase).sin();
        }
        let road = city * (0.031 * low + 0.007 * mid);
        let trees = pass * breeze * (0.024 * low + 0.010 * rustle + 0.009 * mid);
        [
            road + trees + drive * (1. - pan) + call * (1. - self.distance * 0.45),
            road + trees + drive * (1. + pan) + call * (1. + self.distance * 0.45),
        ]
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use simulation::Pilot;

    const IDLE: Targets = Targets {
        rpm: 700.,
        throttle: 0.,
        voice: super::super::Voice::FlatFour,
        gear: 1,
        load: 0.,
        speed_mps: 0.,
        skid: 0.,
        spin: 0.,
        gravel: 0.,
        loose: 0.,
    };

    #[test]
    fn scope_is_pilot_only() {
        for route in Pilot::ALL {
            let area = Area::pilot(Some(route.id()));
            assert_eq!(
                area,
                if route == Pilot::Akihabara {
                    Area::City
                } else {
                    Area::Pass
                }
            );
            assert_eq!(Area::decode(area as u8), area);
        }
        assert_eq!(Area::pilot(Some("haruna-b2-wide")), Area::Pass);
        for other in [None, Some("pass"), Some("harunabay"), Some("arcade")] {
            assert_eq!(Area::pilot(other), Area::Outside);
        }
        let mut car = Synth::new(48000);
        let mut mix = Mixer::new(48000, [0; 2]);
        for _ in 0..24000 {
            assert_eq!(mix.next(IDLE, Area::Outside), [car.next(IDLE); 2]);
        }
    }

    #[test]
    fn pause_resume_reentry_and_change_of_rate() {
        let mut mixer = Mixer::new(8000, [0; 2]);
        for _ in 0..8000 * 13 {
            mixer.next(IDLE, Area::City);
        }
        let before = mixer.schedules[0].seconds;
        for _ in 0..160 {
            mixer.next(Targets::default(), Area::City);
        }
        let frozen = mixer.schedules[0].seconds;
        assert!((0.009..0.011).contains(&(frozen - before)));
        for _ in 0..8000 {
            assert_eq!(mixer.next(Targets::default(), Area::City), [0.; 2]);
        }
        assert_eq!(mixer.schedules[0].seconds, frozen);
        mixer.checkpoint();
        let mut mixer = Mixer::resume(44100);
        assert!((mixer.schedules[0].seconds - frozen).abs() < 0.000002);
        for _ in 0..44100 {
            mixer.next(IDLE, Area::City);
        }
        let city = mixer.schedules[0].seconds;
        assert!((city - frozen - 1.).abs() < 0.000002);
        for _ in 0..44100 * 3 {
            mixer.next(IDLE, Area::Pass);
        }
        let held = mixer.schedules[0].seconds;
        assert!(held > city && held < city + 1.);
        assert_eq!(mixer.area, Area::Pass);
        for _ in 0..44100 * 2 {
            mixer.next(IDLE, Area::City);
        }
        assert!(mixer.schedules[1].seconds > 2.);
        assert!(mixer.schedules[0].seconds > held);
        assert_eq!(mixer.area, Area::City);
    }

    #[test]
    fn score_keeps_headroom_and_fades_on_mute() {
        for rate in [8000, 44100, 48000, 96000] {
            let mut mixer = Mixer::new(rate, [45_000_000; 2]);
            let mut energy = 0.;
            let mut delta = 0.0_f32;
            let mut previous = [0.; 2];
            for i in 0..rate * 2 {
                let muted = (rate..rate + rate / 5).contains(&i);
                let target = if muted {
                    Targets::default()
                } else {
                    Targets {
                        rpm: 7520.,
                        throttle: 1.,
                        load: 1.,
                        skid: 1.,
                        ..IDLE
                    }
                };
                let x = mixer.next(target, Area::City);
                if muted && i > rate + rate / 50 {
                    assert_eq!(x, [0.; 2]);
                }
                for ch in 0..2 {
                    assert!(x[ch].abs() < 0.8);
                    energy += x[ch] * x[ch];
                    if i.abs_diff(rate) < 2 || i.abs_diff(rate + rate / 5) < 2 {
                        delta = delta.max((previous[ch] - x[ch]).abs());
                    }
                }
                previous = x;
            }
            assert!(energy > 0.001 * rate as f32);
            assert!(delta < if rate == 8000 { 0.35 } else { 0.12 });
        }
    }
}
