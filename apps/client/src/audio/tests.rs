use super::*;

#[test]
fn drift_follows_wheel_contact_and_slip() {
    let mut sim = Simulation::default();
    let input = Input::default();
    sim.car.wheels[2].slip = 0.3;
    assert_eq!(Targets::from_vehicle(&sim, input).skid, 0.);
    sim.car.speed = 18.;
    sim.car.wheels[2].slip = 0.08;
    assert_eq!(Targets::from_vehicle(&sim, input).skid, 0.);
    sim.car.wheels[2].slip = 0.12;
    let brush = Targets::unpack(Targets::from_vehicle(&sim, input).pack());
    assert!((0.04..0.15).contains(&brush.skid));
    sim.car.wheels[2].slip = 0.3;
    let drift = Targets::from_vehicle(&sim, input);
    assert!((0.6..0.8).contains(&Targets::unpack(drift.pack()).skid));
    assert_eq!(Targets::unpack(drift.pack()).spin, 0.);
    sim.car.wheels[2].load = 0.;
    assert_eq!(Targets::from_vehicle(&sim, input).skid, 0.);
    sim.car.wheels[0].longitudinal_slip = -0.85;
    let locked = Targets::from_vehicle(&sim, input);
    assert!(locked.skid > 0.7);
    assert_eq!(Targets::unpack(locked.pack()).spin, -1.);
    sim.car.speed = 1.;
    sim.car.wheels[0].longitudinal_slip = -0.25;
    assert_eq!(Targets::from_vehicle(&sim, input).skid, 0.);
    sim.car.wheels[0].longitudinal_slip = 2.5;
    let spinning = Targets::from_vehicle(&sim, input);
    assert!(spinning.skid > 0.7);
    assert_eq!(Targets::unpack(spinning.pack()).spin, 1.);
}

#[test]
fn bounded_audio_and_fade_to_silence() {
    for rate in [8000, 44100, 48000, 96000] {
        let mut synth = Synth::new(rate);
        let mut energy = 0.;
        for i in 0..rate {
            let x = synth.next(Targets {
                rpm: 900. + 7600. * i as f32 / rate as f32,
                throttle: 1.,
                skid: 1.,
                spin: 1.,
                gravel: 0.,
            });
            assert!(x.abs() < 1.);
            energy += x * x;
        }
        assert!(energy / rate as f32 > 0.001);
        for _ in 0..rate / 10 {
            synth.next(Targets::default());
        }
        assert_eq!(synth.next(Targets::default()), 0.);
    }
}

#[test]
fn resuming_after_a_slide_starts_with_clean_tyres() {
    let mut dry = Synth::new(48000);
    let mut wet = Synth::new(48000);
    let idle = Targets {
        rpm: 900.,
        ..Default::default()
    };
    for _ in 0..4800 {
        dry.next(idle);
        wet.next(Targets { skid: 1., ..idle });
    }
    for _ in 0..4800 {
        dry.next(Targets::default());
        wet.next(Targets::default());
    }
    for _ in 0..4800 {
        assert_eq!(dry.next(idle), wet.next(idle));
    }
}

#[test]
fn full_slide_is_audible_under_the_engine_and_releases() {
    for spin in [-1., 0., 1.] {
        let mut engine = Synth::new(48000);
        let mut mix = Synth::new(48000);
        let mut energy = 0.;
        let mut difference = 0.;
        for i in 0..96000 {
            let dry = Targets {
                rpm: 5100.,
                throttle: 0.75,
                ..Default::default()
            };
            let x = engine.next(dry);
            let y = mix.next(Targets {
                skid: if i < 48000 { 1. } else { 0. },
                spin,
                ..dry
            });
            if i < 48000 {
                energy += x * x;
                difference += (y - x).powi(2);
            } else if i > 90000 {
                assert_eq!(x, y);
            }
        }
        let db = 10. * (difference / energy).log10();
        println!("Full slide, spin {spin}: {db:.1} dB relative to engine");
        assert!((-21.0..-8.0).contains(&db), "spin={spin}, {db:.1} dB");
    }
}

#[test]
fn brush_precedes_full_slide_and_gravel_rolls_without_skid() {
    let mut sim = Simulation::default();
    sim.travel(simulation::RoadKind::Gravel, 0.);
    assert_eq!(Targets::from_vehicle(&sim, Input::default()).gravel, 0.);
    sim.travel(simulation::RoadKind::Gravel, 18.);
    let gravel = Targets::unpack(Targets::from_vehicle(&sim, Input::default()).pack());
    assert_eq!((gravel.gravel, gravel.skid), (1., 0.));
    let level = |skid, gravel| {
        let mut dry = Synth::new(48000);
        let mut wet = Synth::new(48000);
        let target = Targets {
            rpm: 4600.,
            throttle: 0.5,
            ..Default::default()
        };
        let mut early = 0.;
        let mut settled = 0.;
        for i in 0..24000 {
            let x = dry.next(target);
            let y = wet.next(if i < 4800 {
                target
            } else {
                Targets {
                    skid,
                    gravel,
                    ..target
                }
            });
            if (4800..5760).contains(&i) {
                early += (y - x).powi(2);
            }
            if i >= 14400 {
                settled += (y - x).powi(2);
            }
        }
        let db = 10. * (settled / 9600.).log10();
        let attack = 10. * (early * 10. / settled).log10();
        println!(
            "Skid {skid}, gravel {gravel}: {db:.1} dBFS RMS, first 20 ms {attack:.1} dB relative"
        );
        assert!(attack < -8.);
        db
    };
    let brush = level(0.25, 0.);
    let full = level(1., 0.);
    let stones = level(0., gravel.gravel);
    assert!(brush > -58. && brush < full - 10.);
    assert!(stones > brush && stones < full);
}

#[test]
fn listening() {
    // Optional mono, 48 kHz, S16LE clip. The test never opens a device.
    let Some(path) = std::env::var_os("JH_AUDIO_PREVIEW") else {
        return;
    };
    let mut synth = Synth::new(48000);
    let mut pcm = Vec::new();
    for (ms, from, to, throttle, skid) in [
        (800, 900., 900., 0., 0.),
        (2000, 900., 7100., 1., 0.),
        (170, 7100., 4500., 0., 0.),
        (1700, 4500., 6500., 1., 0.),
        (530, 6500., 3950., 0., 0.4),
        (1250, 3950., 6200., 0.75, 0.92),
        (1000, 6200., 4000., 0.2, 0.35),
        (1250, 4000., 1500., 0., 0.),
        (100, 0., 0., 0., 0.),
    ] {
        for i in 0..ms * 48 {
            let rpm = from + (to - from) * i as f32 / (ms * 48) as f32;
            let sample = synth.next(Targets {
                rpm,
                throttle,
                skid,
                spin: 0.,
                gravel: 0.,
            });
            pcm.extend_from_slice(&((sample * 32767.) as i16).to_le_bytes());
        }
    }
    std::fs::write(path, pcm).unwrap();
}

#[test]
fn skidpad_take() {
    // Optionally render this exact drive as 48 kHz mono S16LE, including
    // launch, handbrake at 4.5 s, countersteer, and throttle on exit.
    let mut sim = Simulation::default();
    sim.teleport(sim.track.skidpad_distance() - 50., 0.);
    let mut synth = Synth::new(48000);
    let path = std::env::var_os("JH_AUDIO_DRIVE");
    let mut pcm = Vec::new();
    let mut peak = 0.0_f32;
    for tick in 0..960 {
        let input = match tick {
            0..60 => Input::default(),
            60..540 => sim.autopilot(20.),
            540..606 => Input {
                handbrake: 1.,
                steer: -0.45,
                ..Default::default()
            },
            606..696 => Input {
                steer: (sim.car.side_speed * 0.13 - sim.car.yaw_rate * 0.5).clamp(-1., 1.),
                ..Default::default()
            },
            696..900 => Input {
                gas: 0.8,
                ..Default::default()
            },
            _ => Input::default(),
        };
        sim.tick(input);
        let mut target = Targets::unpack(Targets::from_vehicle(&sim, input).pack());
        if (480..540).contains(&tick) {
            assert!(target.skid < 0.1);
        } else if (540..606).contains(&tick) {
            peak = peak.max(target.skid);
        } else if tick >= 948 {
            target = Targets::default();
        }
        if path.is_some() {
            for _ in 0..(48000. * model::STEP) as usize {
                let sample = synth.next(target);
                pcm.extend_from_slice(&((sample * 32767.) as i16).to_le_bytes());
            }
        }
    }
    assert!(peak > 0.7);
    assert_eq!(sim.contacts, 0);
    if let Some(path) = path {
        std::fs::write(path, pcm).unwrap();
    }
}
