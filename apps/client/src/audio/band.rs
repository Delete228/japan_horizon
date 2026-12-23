// SPDX-License-Identifier: GPL-3.0-only
//! Fixed voice pool, keyboard and mallet partials, brushed kit and two room taps.
use std::f32::consts::TAU;

#[derive(Default, Clone, Copy, PartialEq, Eq)]
pub(super) enum Part {
    #[default]
    Keys,
    Tine,
    Pluck,
    Felt,
    Reed,
    Bell,
    Pad,
    Bass,
    Kick,
    Brush,
    Hat,
}

#[derive(Default, Clone, Copy)]
struct Note {
    part: Part,
    phase: f32,
    delay: f32,
    vibrato: f32,
    step: f32,
    overtone: f32,
    ratio: f32,
    color: f32,
    attack: f32,
    ramp: f32,
    decay: f32,
    level: f32,
    hold: f32,
    pan: f32,
}

const SIZE: usize = 2048;

fn sine(table: &[f32; SIZE + 1], phase: f32) -> f32 {
    let x = phase.fract() * SIZE as f32;
    let i = x as usize;
    table[i] + (table[i + 1] - table[i]) * (x - i as f32)
}

pub(super) struct Band {
    dt: f32,
    table: [f32; SIZE + 1],
    notes: [Note; 32],
    count: usize,
    seed: u32,
    air: f32,
    room: [Vec<f32>; 2],
    taps: [usize; 2],
    tail: [f32; 2],
}

impl Band {
    // Build tables and reserve both delay lines before opening the stream.
    pub fn new(rate: u32) -> Self {
        Self {
            dt: 1. / rate as f32,
            table: std::array::from_fn(|i| (i as f32 * TAU / SIZE as f32).sin()),
            notes: [Note::default(); 32],
            count: 0,
            seed: 0x314159,
            air: 0.,
            room: [
                vec![0.; rate as usize * 173 / 1000],
                vec![0.; rate as usize * 257 / 1000],
            ],
            taps: [0; 2],
            tail: [0.; 2],
        }
    }

    pub fn clear_notes(&mut self) {
        self.count = 0;
    }

    pub fn play(&mut self, part: Part, midi: i8, length: f32, level: f32, pan: f32) {
        if self.count == self.notes.len() {
            return;
        }
        // Attack seconds, natural decay rate, ratio and strength of partial.
        let (attack, loss, ratio, color) = match part {
            Part::Keys => (0.015, 1.45, 2.003, 0.23),
            Part::Tine => (0.006, 1.8, 3.01, 0.32),
            Part::Pluck => (0.004, 3.8, 2.001, 0.42),
            Part::Felt => (0.011, 1.9, 2.006, 0.27),
            Part::Reed => (0.105, 0.52, 3., 0.21),
            Part::Bell => (0.01, 2.1, 3.97, 0.31),
            Part::Pad => (0.42, 0.22, 1.006, 0.6),
            Part::Bass => (0.009, 1.8, 2., 0.38),
            Part::Kick => (0.002, 18., 1., 0.),
            Part::Brush => (0.004, 22., 1., 0.),
            Part::Hat => (0.003, 44., 1., 0.),
        };
        let step = 440. * ((midi as f32 - 69.) / 12.).exp2() * self.dt;
        self.notes[self.count] = Note {
            part,
            phase: 0.,
            // A lightly rolled chord and a backbeat behind the bass.
            delay: match part {
                Part::Keys | Part::Pad | Part::Tine => (pan + 0.4) * 0.019,
                Part::Brush => 0.011,
                Part::Hat => 0.005,
                _ => 0.,
            },
            vibrato: 0.,
            step,
            overtone: 0.,
            ratio,
            color: if step * ratio < 0.45 { color } else { 0. },
            attack: self.dt / attack,
            ramp: 0.,
            decay: 1. - loss * self.dt,
            level,
            hold: length,
            pan,
        };
        self.count += 1;
    }

    pub fn next(&mut self) -> [f32; 2] {
        self.seed = self.seed.wrapping_mul(1664525).wrapping_add(1013904223);
        let noise = self.seed as i32 as f32 / 2147483648.;
        self.air += (noise - self.air) * (self.dt * 12400.).min(0.78);
        let mut dry = [0.; 2];
        let mut i = 0;
        while i < self.count {
            let n = &mut self.notes[i];
            if n.delay > 0. {
                n.delay -= self.dt;
                i += 1;
                continue;
            }
            n.ramp = (n.ramp + n.attack).min(1.);
            n.hold -= self.dt;
            n.level *= if n.hold > 0. {
                n.decay
            } else {
                1. - self.dt * 23.
            };
            if n.level < 0.00005 {
                self.count -= 1;
                self.notes[i] = self.notes[self.count];
                continue;
            }
            let bend = if n.part == Part::Reed {
                n.vibrato = (n.vibrato + 4.93 * self.dt).fract();
                1. + 0.0032 * n.ramp * sine(&self.table, n.vibrato)
            } else {
                1.
            };
            n.phase = (n.phase + n.step * bend).fract();
            let body = sine(&self.table, n.phase);
            let tone = match n.part {
                Part::Hat => noise - self.air,
                Part::Brush => self.air * 1.55 + 0.32 * body,
                Part::Kick => {
                    n.step += (54. * self.dt - n.step) * self.dt * 55.;
                    body
                }
                _ => {
                    n.overtone = (n.overtone + n.step * n.ratio * bend).fract();
                    let over = sine(&self.table, n.overtone);
                    match n.part {
                        Part::Tine | Part::Keys | Part::Felt | Part::Pluck | Part::Bell => {
                            n.color *= 1. - self.dt * 4.;
                            let second = sine(&self.table, 2. * n.phase);
                            let chime = match n.part {
                                Part::Tine => {
                                    0.65 * n.color * sine(&self.table, 3. * n.phase) + 0.23 * second
                                }
                                Part::Pluck => {
                                    0.29 * sine(&self.table, 3. * n.phase) + 0.18 * body * noise
                                }
                                Part::Felt => 0.14 * second + 0.16 * self.air,
                                _ => 0.18 * second,
                            };
                            body + n.color * over + chime
                        }
                        _ => body + n.color * over,
                    }
                }
            };
            let value = tone * n.level * n.ramp;
            dry[0] += value * (1. - n.pan);
            dry[1] += value * (1. + n.pan);
            i += 1;
        }
        // Diffuse the note releases. Read both channels before cross feedback.
        for ch in 0..2 {
            self.tail[ch] +=
                (self.room[ch][self.taps[ch]] - self.tail[ch]) * (10800. * self.dt).min(1.);
        }
        for (ch, sample) in dry.iter_mut().enumerate() {
            if self.tail[ch].abs() < 1e-12 {
                self.tail[ch] = 0.;
            }
            self.room[ch][self.taps[ch]] = *sample + self.tail[1 - ch] * 0.35;
            self.taps[ch] = (self.taps[ch] + 1) % self.room[ch].len();
            *sample += self.tail[1 - ch] * 0.23;
        }
        dry
    }
}

#[test]
fn brush_and_hat_survive_low_output_rates() {
    for rate in [8000, 12000, 48000] {
        for part in [Part::Brush, Part::Hat] {
            let mut band = Band::new(rate);
            band.play(part, 54, 0.1, 0.4, 0.);
            let power: f32 = (0..rate / 10).map(|_| band.next()[0].powi(2)).sum();
            assert!(power > 0.00001 * rate as f32);
        }
    }
}
