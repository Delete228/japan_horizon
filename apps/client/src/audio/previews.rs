// SPDX-License-Identifier: GPL-3.0-only
//! Optional offline listening takes. No platform audio or simulation clock.
use super::*;
use simulation::Base;
use std::path::PathBuf;

const RATE: usize = 48000;

fn save(name: &str, samples: impl Iterator<Item = f32>) {
    let Some(path) = std::env::var_os("JH_AUDIO_DIR") else {
        return;
    };
    let mut pcm = Vec::new();
    let mut peak = 0.0_f32;
    let mut step = 0.0_f32;
    let mut last = 0.;
    for x in samples {
        assert!(x.abs() < 1., "{name}: {x}");
        peak = peak.max(x.abs());
        step = step.max((x - last).abs());
        pcm.extend_from_slice(&((x * 32767.) as i16).to_le_bytes());
        last = x;
    }
    println!("{name} peak {peak:.4}, max step {step:.4}");
    let mut wav = b"RIFF".to_vec();
    wav.extend((36 + pcm.len() as u32).to_le_bytes());
    wav.extend(b"WAVEfmt ");
    wav.extend(16u32.to_le_bytes());
    wav.extend([1, 0, 1, 0]);
    wav.extend((RATE as u32).to_le_bytes());
    wav.extend((RATE as u32 * 2).to_le_bytes());
    wav.extend([2, 0, 16, 0]);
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
