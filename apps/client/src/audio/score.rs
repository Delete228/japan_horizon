// SPDX-License-Identifier: GPL-3.0-only
//! Original Kanto instrumentals. Pitch numbers are MIDI notes before transposition.
//! Each line pairs eight bars of harmony with four possible melody entries per bar.
//! Zero leaves a rest. The rhythm and instrumentation come from the arrangement.
use super::band::Part;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(super) enum Area {
    Outside,
    City,
    Pass,
}

impl Area {
    pub fn pilot(id: Option<&str>) -> Self {
        match id {
            Some("akihabara") => Self::City,
            Some(id) if id.starts_with("haruna-") => Self::Pass,
            _ => Self::Outside,
        }
    }

    pub fn decode(value: u8) -> Self {
        match value {
            1 => Self::City,
            2 => Self::Pass,
            _ => Self::Outside,
        }
    }
}

// Root plus a compact right hand in C major / A minor. Keep the top
// voices close across changes. The bass player supplies the low root.
#[derive(Clone, Copy)]
pub(super) struct Chord(pub i8, pub [i8; 4]);
const C: Chord = Chord(36, [55, 59, 62, 64]); // Cmaj9
const D: Chord = Chord(38, [57, 60, 64, 65]); // Dm9
const E: Chord = Chord(40, [55, 59, 62, 67]); // Em7
const F: Chord = Chord(41, [57, 60, 64, 67]); // Fmaj9
const G: Chord = Chord(43, [55, 59, 62, 65]); // G7
const A: Chord = Chord(45, [55, 60, 64, 69]); // Am7
const B: Chord = Chord(35, [57, 59, 62, 65]); // Bm7b5
const V: Chord = Chord(40, [56, 59, 62, 64]); // E7
const S: Chord = Chord(43, [55, 60, 62, 65]); // G7sus4
const H: Chord = Chord(38, [54, 57, 60, 64]); // D9
const M: Chord = Chord(41, [56, 60, 62, 65]); // Fm6
const T: Chord = Chord(34, [57, 62, 65, 70]); // Bbmaj7

pub(super) struct Phrase(pub [Chord; 8], pub [[i8; 4]; 8]);

pub(super) struct Song {
    #[cfg(test)]
    pub title: &'static str,
    pub bpm: u32,
    pub beats: u32,
    pub key: i8,
    pub lead: Part,
    pub comp: Part,
    pub rhythm: [u32; 4],
    pub phrases: [Phrase; 3],
}

// A, answer and bridge for each piece. A full performance also has an
// introduction, instrumental breaks, returns in new registers and a coda.
#[rustfmt::skip]
pub(super) const SONGS: [Song; 6] = [
    Song {
        #[cfg(test)] title: "Last Local", bpm: 106, beats: 4, key: 2, lead: Part::Tine, comp: Part::Keys,
        rhythm: [0, 3, 6, 12],
        phrases: [
            Phrase([F,E,D,G,C,A,D,S], [
                [0,72,76,79],[78,76,71,0],[69,72,76,77],[74,0,71,69],
                [67,0,71,74],[76,72,0,69],[72,74,77,76],[74,0,0,67]]),
            Phrase([C,H,F,M,E,A,D,G], [
                [79,0,76,74],[76,78,81,0],[79,77,76,72],[74,72,68,0],
                [67,71,74,76],[0,79,76,72],[69,72,74,0],[71,0,0,74]]),
            Phrase([A,V,A,H,D,E,F,G], [
                [76,0,81,79],[80,0,76,71],[72,0,0,69],[66,69,72,76],
                [77,76,0,72],[71,74,0,67],[69,72,79,76],[74,71,0,0]]),
        ],
    },
    Song {
        #[cfg(test)] title: "Vending Machine Blue", bpm: 94, beats: 4, key: -3, lead: Part::Reed, comp: Part::Tine,
        rhythm: [2, 6, 9, 14],
        phrases: [
            Phrase([A,D,E,A,F,D,B,V], [
                [69,0,72,76],[77,76,0,72],[71,0,67,71],[72,0,0,76],
                [81,79,0,76],[74,0,69,65],[65,69,71,0],[68,0,0,71]]),
            Phrase([D,G,C,F,B,V,A,A], [
                [77,0,74,72],[71,74,79,0],[76,0,71,74],[72,0,69,0],
                [71,65,0,69],[71,68,76,0],[72,0,69,67],[69,0,0,0]]),
            Phrase([T,F,G,E,F,E,D,V], [
                [74,77,81,0],[79,76,0,72],[74,0,71,65],[67,0,0,71],
                [69,0,72,76],[79,0,76,74],[77,72,69,0],[68,71,0,0]]),
        ],
    },
    Song {
        #[cfg(test)] title: "Green Signal", bpm: 112, beats: 4, key: 5, lead: Part::Pluck, comp: Part::Pad,
        rhythm: [0, 4, 7, 10],
        phrases: [
            Phrase([C,E,F,G,E,V,A,G], [
                [64,67,71,0],[71,74,67,0],[69,72,0,76],[74,0,71,67],
                [64,67,71,74],[76,0,68,0],[69,72,76,0],[74,0,0,71]]),
            Phrase([F,G,E,A,D,H,S,G], [
                [72,0,69,72],[74,0,71,74],[76,74,71,67],[69,0,0,64],
                [65,69,72,74],[78,0,76,72],[74,72,0,67],[71,0,0,0]]),
            Phrase([E,F,E,F,T,A,D,S], [
                [67,71,0,74],[76,72,0,69],[71,0,74,79],[76,0,72,0],
                [70,74,77,0],[76,72,69,0],[65,0,69,72],[67,0,0,0]]),
        ],
    },
    Song {
        #[cfg(test)] title: "Mist Above Takane", bpm: 72, beats: 4, key: -2, lead: Part::Felt, comp: Part::Pad,
        rhythm: [0, 6, 8, 14],
        phrases: [
            Phrase([C,C,F,F,A,E,D,S], [
                [0,67,74,0],[76,0,0,71],[72,0,69,0],[0,0,67,0],
                [64,0,69,72],[71,0,67,0],[65,0,64,0],[62,0,0,0]]),
            Phrase([A,A,F,C,D,E,F,M], [
                [76,0,0,79],[81,0,76,0],[72,0,69,0],[67,0,0,64],
                [65,69,0,72],[71,0,74,0],[76,0,0,72],[68,0,0,0]]),
            Phrase([F,C,E,A,F,C,G,G], [
                [69,0,72,0],[67,0,0,0],[71,74,0,0],[72,0,0,69],
                [67,0,64,0],[62,0,0,64],[59,0,62,0],[67,0,0,0]]),
        ],
    },
    Song {
        #[cfg(test)] title: "Three Stone Steps", bpm: 78, beats: 3, key: 3, lead: Part::Bell, comp: Part::Pluck,
        rhythm: [0, 4, 6, 10],
        phrases: [
            Phrase([A,E,F,C,D,A,B,V], [
                [69,72,0,76],[74,0,71,0],[72,0,67,0],[64,0,0,0],
                [65,69,0,72],[69,0,64,0],[62,0,65,0],[68,0,0,0]]),
            Phrase([F,G,C,E,D,G,A,A], [
                [77,0,76,0],[74,71,0,67],[71,0,72,0],[0,0,67,0],
                [69,0,74,77],[79,0,74,0],[76,0,72,69],[0,0,0,0]]),
            Phrase([T,F,C,G,D,F,E,V], [
                [70,0,69,0],[65,0,60,0],[62,0,64,67],[62,0,0,0],
                [65,69,0,72],[76,0,77,0],[74,0,71,0],[68,0,0,0]]),
        ],
    },
    Song {
        #[cfg(test)] title: "Pine Shadows", bpm: 64, beats: 4, key: -5, lead: Part::Reed, comp: Part::Felt,
        rhythm: [0, 5, 10, 12],
        phrases: [
            Phrase([D,D,E,F,G,F,D,D], [
                [74,0,0,69],[0,72,0,77],[76,0,74,0],[72,0,0,0],
                [71,0,67,0],[69,0,72,0],[65,0,0,64],[62,0,0,0]]),
            Phrase([T,C,D,D,T,F,A,G], [
                [77,0,74,0],[76,0,0,79],[81,0,0,0],[0,0,77,0],
                [74,0,0,69],[72,0,0,67],[69,0,64,0],[67,0,0,0]]),
            Phrase([G,E,F,C,G,E,D,D], [
                [67,0,71,74],[76,0,0,0],[77,0,0,72],[71,0,67,0],
                [62,0,0,65],[67,0,71,0],[69,0,65,0],[62,0,0,0]]),
        ],
    },
];

pub(super) const BARS: u32 = 88;
const ORDER: [usize; 12] = [0, 1, 2, 0, 2, 1, 2, 0, 1, 0, 2, 1];

pub(super) struct Schedule {
    pub serial: u32,
    pub seconds: f64,
    pub song: usize,
    pub duration: f64,
    pub gap: f64,
}

impl Schedule {
    pub fn new(pool: usize, serial: u32) -> Self {
        let song = pool * 3 + ORDER[serial as usize % ORDER.len()];
        let piece = &SONGS[song];
        Self {
            serial,
            song,
            seconds: 0.,
            duration: (60 * BARS * piece.beats) as f64 / piece.bpm as f64,
            gap: 64. + (serial.wrapping_mul(47) % 57) as f64 + 24. * pool as f64,
        }
    }

    pub fn advance(&mut self, dt: f64) {
        self.seconds += dt;
        let end = self.duration + self.gap;
        if self.seconds >= end {
            let extra = self.seconds - end;
            *self = Self::new(self.song / 3, self.serial.wrapping_add(1));
            self.seconds = extra;
        }
    }

    // Save the two clocks independently, including the quiet intervals.
    pub fn pack(&self) -> u64 {
        (u64::from(self.serial) << 32) | (self.seconds * 1_000_000.) as u64
    }

    pub fn restore(pool: usize, value: u64) -> Self {
        let mut result = Self::new(pool, (value >> 32) as u32);
        result.seconds = (value as u32) as f64 / 1_000_000.;
        result
    }
}

impl Song {
    // Schedule only the events at this sixteenth. Different passes vary the
    // bridge order, key, accompaniment and which player takes the response.
    pub fn arrange(&self, band: &mut super::band::Band, song: usize, serial: u32, tick: u32) {
        let width = self.beats * 4;
        let bar = tick / width;
        if bar >= BARS {
            return;
        }
        let step = tick % width;
        let pass = serial as usize;
        let section = (bar / 8) as usize;
        let line = (bar % 8) as usize;
        let form = if pass.is_multiple_of(2) {
            [0, 0, 1, 0, 2, 1, 2, 0, 1, 2, 0]
        } else {
            [1, 0, 2, 1, 0, 1, 2, 1, 0, 2, 0]
        };
        let phrase = &self.phrases[form[section]];
        let Chord(root, notes) = phrase.0[line];
        let transpose = self.key + [0, 2, -2, 3, -1][pass % 5];
        let beat = 60. / self.bpm as f32;
        let city = song < 3;
        let intro = section == 0 && line < 4;
        let end = section == 10 && line >= 4;
        let break_down = section == 3 || section == 6 || end;
        let full = matches!(section, 2 | 5 | 8);
        let stamp = (bar as usize * 7 + step as usize * 3 + pass) % 11;
        let accent = 0.92 + stamp as f32 * 0.016;
        let mut play = |part, note, beats, level, pan| {
            band.play(part, note + transpose, beat * beats, level * accent, pan)
        };

        if !intro && !end && section != 6 {
            if step == 0 {
                play(Part::Bass, root, if city { 0.85 } else { 2.6 }, 0.57, 0.);
            }
            if city && !break_down {
                let sync = [6, 7, 5][song];
                if step == sync || step == 12 && full {
                    play(
                        Part::Bass,
                        root + if step == 12 { 7 } else { 12 },
                        0.58,
                        0.38,
                        0.,
                    );
                } else if step == 10 && line % 2 == 1 {
                    play(Part::Bass, root, 0.46, 0.43, 0.);
                }
            }
        }

        // Stagger voicings between hands. In the pass, break the chord into
        // a slow arpeggio, leaving space for long reed and piano releases.
        let arpeggio =
            (!city && self.comp != Part::Pad) || section == 6 || (pass % 3 == 2 && section == 3);
        let comp = if section == 6 { Part::Felt } else { self.comp };
        if arpeggio {
            let order = if line.is_multiple_of(2) {
                [0, 2, 1, 3]
            } else {
                [0, 1, 3, 2]
            };
            for i in 0..4 {
                if step == i * width / 4 {
                    play(comp, notes[order[i as usize]], 1.7, 0.28, -0.26);
                }
            }
        } else if step == 0
            || city && !intro && !break_down && step == [10, 9, 6][song] && comp != Part::Pad
        {
            let sustain = if comp == Part::Pad {
                self.beats as f32
            } else if step == 0 {
                1.5
            } else {
                0.7
            };
            for (i, note) in notes.into_iter().enumerate() {
                let velocity = if comp == Part::Pad {
                    0.115
                } else if step == 0 {
                    0.18
                } else {
                    0.13
                };
                play(comp, note, sustain, velocity, -0.38 + 0.18 * i as f32);
            }
        }

        if !intro && !end && section != 3 {
            let mut rhythm = self.rhythm;
            // Hold the downbeat of the answer. Bring the final note
            // forward on alternate lines of the reprise.
            if city && form[section] == 1 && line.is_multiple_of(2) {
                rhythm[1] += 1;
            }
            if section >= 7 && line % 2 == 1 {
                rhythm[3] -= 1;
            }
            for (i, &onset) in rhythm.iter().enumerate() {
                let pitch = phrase.1[line][i];
                if step != onset || pitch == 0 || section == 6 && i % 2 == 1 {
                    continue;
                }
                let response =
                    section == 6 || (section == 7 && line >= 4) || (section == 9 && pass % 2 == 1);
                let lead = if response { Part::Keys } else { self.lead };
                let length = (rhythm.get(i + 1).copied().unwrap_or(width) - onset) as f32 * 0.25;
                let hold = if city {
                    length * 0.9
                } else {
                    (length + 0.64).min(2.)
                };
                play(
                    lead,
                    pitch - if response { 12 } else { 0 },
                    hold,
                    if city { 0.46 } else { 0.41 },
                    0.18,
                );
            }
        }
        if full && step == width - 2 && (line + pass) % 2 == 1 {
            play(Part::Bell, notes[(line + pass) % 4] + 12, 1.25, 0.17, -0.44);
        }
        if city && !intro && !break_down {
            if step == 0 || step == [8, 10, 8][song] || (full && step == [14, 7, 11][song]) {
                band.play(Part::Kick, 51, 0.15, 0.68 * accent, 0.);
            }
            if step == 4 || step == 12 {
                band.play(Part::Brush, 54, 0.115, 0.48 * accent, -0.15);
            }
            if step % 4 == 2 || full && step.is_multiple_of(4) {
                band.play(
                    Part::Hat,
                    72,
                    0.08,
                    if step % 4 == 2 { 0.25 } else { 0.14 },
                    0.4,
                );
            }
        }
    }
}
