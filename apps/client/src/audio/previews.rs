// SPDX-License-Identifier: GPL-3.0-only
//! Optional offline listening takes. No platform audio or simulation clock.
use super::*;
use simulation::Base;
use std::path::PathBuf;

const RATE: usize = 48000;

fn save(name: &str, samples: impl Iterator<Item = f32>) {
    wave(name, samples.map(|x| [x]));
}

fn wave<const N: usize>(name: &str, samples: impl Iterator<Item = [f32; N]>) {
    let Some(path) = std::env::var_os("JH_AUDIO_DIR") else {
        return;
    };
    let mut pcm = Vec::new();
    let mut peak = 0.0_f32;
    let mut step = 0.0_f32;
    let mut last = [0.; N];
    for frame in samples {
        for (ch, x) in frame.into_iter().enumerate() {
            assert!(x.abs() < 1., "{name}: {x}");
            peak = peak.max(x.abs());
            step = step.max((x - last[ch]).abs());
            pcm.extend_from_slice(&((x * 32767.) as i16).to_le_bytes());
            last[ch] = x;
        }
    }
    println!("{name} peak {peak:.4}, max step {step:.4}");
    let mut wav = b"RIFF".to_vec();
    wav.extend((36 + pcm.len() as u32).to_le_bytes());
    wav.extend(b"WAVEfmt ");
    wav.extend(16u32.to_le_bytes());
    wav.extend([1, 0, N as u8, 0]);
    wav.extend((RATE as u32).to_le_bytes());
    wav.extend((RATE as u32 * 2 * N as u32).to_le_bytes());
    wav.extend([2 * N as u8, 0, 16, 0]);
    wav.extend(b"data");
    wav.extend((pcm.len() as u32).to_le_bytes());
    wav.extend(pcm);
    std::fs::write(PathBuf::from(path).join(format!("{name}.wav")), wav).unwrap();
}

#[test]
fn fixed_revs_and_tread() {
    let mut synth = Synth::new(RATE as u32);
    let cars = [
        Base::B600,
        Base::Drift,
        Base::Supercar,
        Base::Rally,
        Base::Suv,
    ];
    save(
        "load",
        (0..cars.len() * 4 * RATE).map(|i| {
            let voice = Voice::for_car(cars[i / (4 * RATE)]);
            let t = (i % (4 * RATE)) as f32 / RATE as f32;
            let throttle = if (0.55..2.25).contains(&t) { 1. } else { 0. };
            synth.next(Targets {
                voice,
                rpm: if t < 3.85 { 3800. } else { 0. },
                gear: 3,
                throttle,
                load: throttle * 0.72,
                ..Default::default()
            })
        }),
    );
    save(
        "tires",
        (0..16 * RATE).map(|i| {
            let t = i as f32 / RATE as f32;
            let skid = fade(t, 0., 4.) * (1. - fade(t, 9., 10.))
                + fade(t, 12., 13.) * (1. - fade(t, 14., 15.));
            let spin = fade(t, 6., 7.) - 2. * fade(t, 8., 9.);
            let loose = fade(t, 10., 10.5);
            let speed = 28. * (1. - fade(t, 14., 15.9));
            let (_, tires) = synth.layers(Targets {
                rpm: 3800.,
                speed_mps: speed,
                skid,
                spin,
                loose,
                gravel: loose * fade(speed, 0.5, 18.),
                ..Default::default()
            });
            tires * 3.
        }),
    );
}

fn cue(serial: u32, seconds: f64) -> u64 {
    let mut schedule = score::Schedule::new(0, serial);
    schedule.seconds = seconds;
    schedule.pack()
}

#[test]
fn district_sampler() {
    if std::env::var_os("JH_AUDIO_DIR").is_none() {
        return;
    }
    let idle = Targets {
        rpm: 700.,
        gear: 1,
        ..Default::default()
    };
    for (area, name) in [(Area::City, "akihabara"), (Area::Pass, "haruna")] {
        // Three twenty-second excerpts with the car soloed out. Start at the
        // eighth bar so the listener hears a melody even on the slowest song.
        let mut mixer = Mixer::new(RATE as u32, [0; 2]);
        wave(
            name,
            (0..60 * RATE).map(|i| {
                let local = i % (20 * RATE);
                if local == 0 {
                    let serial = (i / (20 * RATE)) as u32;
                    let song =
                        &score::SONGS[serial as usize + if area == Area::City { 0 } else { 3 }];
                    let pos = cue(serial, (7 * song.beats * 60) as f64 / song.bpm as f64);
                    mixer = Mixer::new(RATE as u32, [pos; 2]);
                }
                let out = mixer.background(area, idle);
                let gain = 4. * fade((20 * RATE - local) as f32 / RATE as f32, 0., 0.75);
                out.map(|v| v * gain)
            }),
        );
    }
    let mut mixer = Mixer::new(RATE as u32, [cue(0, 28.), cue(1, 24.)]);
    wave(
        "transition",
        (0..32 * RATE).map(|i| {
            let t = i as f32 / RATE as f32;
            let area = if (9.0..21.0).contains(&t) {
                Area::Pass
            } else {
                Area::City
            };
            let throttle = fade(t, 3., 5.) * (1. - fade(t, 6., 7.));
            let target = Targets {
                rpm: 700. + 4300. * throttle,
                load: throttle * 0.65,
                throttle,
                ..idle
            };
            let muted = (25.0..26.5).contains(&t) || t >= 31.9;
            mixer.next(if muted { Targets::default() } else { target }, area)
        }),
    );
    let mut mixer = Mixer::new(RATE as u32, [cue(0, 210.), cue(0, 304.)]);
    wave(
        "ambience",
        (0..26 * RATE).map(|i| {
            let place = if i < 13 * RATE {
                Area::City
            } else {
                Area::Pass
            };
            mixer
                .background(place, idle)
                .map(|v| v * 9. * fade((26 * RATE - i) as f32 / RATE as f32, 0., 0.7))
        }),
    );
}

#[test]
fn parked_schedule() {
    use score::{SONGS, Schedule};
    use std::fmt::Write;
    let mut history = String::new();
    for pool in 0..2 {
        // Advance the actual schedule in one-second increments. Also sweep
        // start offsets since cold start can join a different permutation.
        for serial in 0..120 {
            let mut clock = Schedule::new(pool, serial);
            let mut last = [None; 6];
            let mut prior = None;
            let mut starts = 0;
            let mut quiet = 0;
            let mut min_return = 3600;
            for s in 0..3600 {
                if clock.seconds >= clock.duration {
                    quiet += 1;
                }
                if prior != Some(clock.serial) {
                    assert_eq!(clock.song / 3, pool);
                    if let Some(start) = last[clock.song] {
                        min_return = min_return.min(s - start);
                        assert!(s - start > 480);
                    }
                    last[clock.song] = Some(s);
                    prior = Some(clock.serial);
                    starts += 1;
                    if serial == 0 {
                        writeln!(
                            history,
                            "{:02}:{:02}  {}  {:.1} s + {:.0} s ambient",
                            s / 60,
                            s % 60,
                            SONGS[clock.song].title,
                            clock.duration,
                            clock.gap
                        )
                        .unwrap();
                    }
                }
                if s == 1199 || s == 3599 {
                    assert!(last.iter().flatten().count() >= 2 && quiet > 60);
                    if serial == 0 {
                        writeln!(history,"{} min, {starts} starts, {quiet} s ambient, shortest return {min_return} s\n",(s+1)/60).unwrap();
                    }
                }
                clock.advance(1.);
            }
            assert_eq!(last.iter().flatten().count(), 3);
        }
    }
    println!("{history}");
    if let Some(folder) = std::env::var_os("JH_AUDIO_DIR") {
        std::fs::write(PathBuf::from(folder).join("schedule.txt"), history).unwrap();
    }
}

#[test]
fn offline_budget() {
    use std::{hint::black_box, time::Instant};
    if std::env::var_os("JH_AUDIO_LONG").is_none() {
        return;
    }
    let idle = Targets {
        rpm: 700.,
        gear: 1,
        ..Default::default()
    };
    let drift = Targets {
        rpm: 8100.,
        throttle: 1.,
        gear: 2,
        speed_mps: 27.,
        voice: Voice::Rotary,
        skid: 1.,
        load: 0.8,
        ..Default::default()
    };
    const BLOCK: usize = 240;
    for (area, target, seconds) in [
        (Area::Outside, drift, 60),
        (Area::City, drift, 60),
        (Area::Pass, drift, 60),
        (Area::City, idle, 3600),
        (Area::Pass, idle, 3600),
    ] {
        let parked = target.skid == 0.;
        let mut mixer = Mixer::new(RATE as u32, if parked { [0; 2] } else { [36_000_000; 2] });
        let start = Instant::now();
        let mut energy = 0.0_f64;
        let mut peak = 0.0_f32;
        let mut delta = 0.0_f32;
        let mut last = [0.; 2];
        let mut frame = [[0.; 2]; BLOCK];
        for block in 1..=seconds * RATE / BLOCK {
            let target = black_box(target);
            for out in &mut frame {
                *out = mixer.next(target, area);
            }
            for x in black_box(&frame) {
                for ch in 0..2 {
                    assert!(x[ch].abs() < 0.8);
                    peak = peak.max(x[ch].abs());
                    delta = delta.max((x[ch] - last[ch]).abs());
                    last[ch] = x[ch];
                    energy += f64::from(x[ch] * x[ch]);
                }
            }
            if block == seconds * RATE / BLOCK || block == 1200 * RATE / BLOCK {
                let elapsed = start.elapsed().as_secs_f64();
                let frames = (block * BLOCK) as f64;
                println!(
                    "{area:?}, parked {parked}, {:.0}s, {:.2} ns/frame ({:.2}% of audio time), peak {:.1} dBFS, RMS {:.1} dBFS, max step {delta:.4}",
                    frames / RATE as f64,
                    1e9 * elapsed / frames,
                    100. * elapsed * RATE as f64 / frames,
                    20. * peak.log10(),
                    10. * (energy / (2. * frames)).log10()
                );
            }
        }
        assert!(energy > 0. && delta < 0.15);
    }
}
