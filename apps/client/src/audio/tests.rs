use super::*;
use simulation::Base;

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
fn loose_wheelspin_and_engine_load_survive_the_same_snapshot() {
    let mut sim = Simulation::with_setup(Base::Drift.setup()).unwrap();
    sim.travel(simulation::RoadKind::Gravel, 0.);
    sim.car.gear = -1;
    sim.car.wheels[2].longitudinal_slip = -2.5;
    sim.car.wheels[2].longitudinal_force = -sim.setup().mass_kg * 9.81 * 0.5;
    let input = Input {
        brake: 1.,
        ..Default::default()
    };
    let p = Targets::unpack(Targets::from_vehicle(&sim, input).pack());
    assert_eq!(p.voice, Voice::Rotary);
    assert_eq!((p.gear, p.throttle, p.spin), (-1, 1., 1.));
    assert!((p.load - 0.5).abs() < 0.01);
    // A stationary burnout has no rolling noise, even on gravel.
    assert_eq!((p.gravel, p.loose), (0., 1.));
    assert!(p.skid > 0.5);
}

#[test]
fn different_cars_sound_distinct_at_identical_rpm_and_pedal() {
    let clips = Base::PLAYABLE.map(|car| {
        let mut synth = Synth::new(48000);
        let voice = Voice::for_car(car);
        let target = Targets::unpack(
            Targets {
                rpm: 4200.,
                throttle: 0.7,
                voice,
                gear: 3,
                ..Default::default()
            }
            .pack(),
        );
        assert_eq!(target.voice, voice);
        (0..9600).map(|_| synth.next(target)).collect::<Vec<_>>()
    });
    for (i, a) in clips.iter().enumerate() {
        for b in &clips[..i] {
            let power: f32 = a.iter().map(|x| x * x).sum();
            let diff: f32 = a.iter().zip(b).map(|(x, y)| (x - y).powi(2)).sum();
            assert!(
                diff > power * 0.03,
                "indistinct voice {}",
                Base::PLAYABLE[i].id()
            );
        }
    }
}

#[test]
fn firing_order_and_bank_balance_follow_shaft_speed() {
    // Measure coherent tones over 200 ms of sustained power. Each
    // selected shaft speed gives a whole number of cycles per window.
    for (car, rpm, order) in [
        (Base::B600, 4200., 2.),
        (Base::Suv, 3600., 2.),
        (Base::Rally, 6000., 2.),
        (Base::Drift, 7800., 3.),
        (Base::Supercar, 7200., 6.),
        (Base::Supercar, 9000., 6.),
    ] {
        let mut synth = Synth::new(48000);
        let target = Targets {
            rpm,
            voice: Voice::for_car(car),
            throttle: 1.,
            load: 0.8,
            ..Default::default()
        };
        for _ in 0..14400 {
            synth.next(target);
        }
        let samples: Vec<_> = (0..9600).map(|_| synth.next(target)).collect();
        let energy: f32 = samples.iter().map(|x| x * x).sum();
        let fraction = |multiple: f32| {
            let step = std::f32::consts::TAU * rpm * multiple / (60. * 48000.);
            let (mut re, mut im) = (0., 0.);
            for (i, sample) in samples.iter().enumerate() {
                let (sin, cos) = (i as f32 * step).sin_cos();
                re += sample * cos;
                im += sample * sin;
            }
            2. * (re * re + im * im) / (energy * samples.len() as f32)
        };
        let firing = fraction(order);
        assert!(firing > 0.05, "{car:?} at {rpm} RPM, firing {firing}");
        if car == Base::Supercar {
            let bank = fraction(3.);
            let upper = fraction(12.);
            assert!(
                bank > 2. * firing && upper < 0.03,
                "{rpm} RPM, bank {bank}, firing {firing}, upper {upper}"
            );
        }
    }
}

#[test]
fn all_voices_keep_headroom_at_maximum_load() {
    for rate in [8000, 48000] {
        let mut synth = Synth::new(rate);
        for car in Base::PLAYABLE {
            let target = Targets {
                rpm: car.setup().redline_rpm,
                voice: Voice::for_car(car),
                throttle: 1.,
                load: 1.,
                skid: 1.,
                spin: 1.,
                ..Default::default()
            };
            let mut energy = 0.;
            for _ in 0..rate / 4 {
                let sample = synth.next(target);
                assert!(sample.abs() < 0.8, "{car:?} at {rate} Hz");
                energy += sample * sample;
            }
            assert!(energy > rate as f32 * 0.0002);
        }
    }
}

#[test]
fn load_and_shifts_change_the_note_without_a_step() {
    let target = Targets {
        rpm: 4300.,
        gear: 2,
        throttle: 0.5,
        ..Default::default()
    };
    let power = |gear, load| {
        let mut synth = Synth::new(48000);
        let mut energy = 0.;
        for i in 0..19200 {
            let x = synth.next(Targets {
                gear: if i < 14400 { 2 } else { gear },
                load,
                ..target
            });
            if (15360..16800).contains(&i) {
                energy += x * x;
            }
        }
        energy
    };
    // Compare the torque cut and rev blip with a steady gear.
    let steady = power(2, 0.);
    assert!(power(2, 1.) > steady * 1.2);
    assert!(power(3, 0.) < steady * 0.85);
    assert!(power(1, 0.) > steady * 1.15);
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
                ..Default::default()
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
    let mut pcm = Vec::new();
    for car in Base::PLAYABLE {
        let setup = car.setup();
        let mut synth = Synth::new(48000);
        for (stage, (ms, from, to, throttle, skid)) in [
            (800, 900., 900., 0., 0.),
            (2000, 900., 7100., 1., 0.),
            (170, 7100., 4500., 0., 0.),
            (1700, 4500., 6500., 1., 0.),
            (530, 6500., 3950., 0., 0.4),
            (1250, 3950., 6200., 0.75, 0.92),
            (1000, 6200., 4000., 0.2, 0.35),
            (1250, 4000., 1500., 0., 0.),
            (100, 0., 0., 0., 0.),
        ]
        .into_iter()
        .enumerate()
        {
            for i in 0..ms * 48 {
                let rev = from + (to - from) * i as f32 / (ms * 48) as f32;
                let rpm = if rev == 0. {
                    0.
                } else {
                    setup.idle_rpm + (setup.shift_up_rpm - setup.idle_rpm) * ((rev - 900.) / 6200.)
                };
                let sample = synth.next(Targets {
                    rpm,
                    throttle,
                    gear: if (2..7).contains(&stage) { 2 } else { 1 },
                    voice: Voice::for_car(car),
                    load: throttle * 0.8,
                    speed_mps: (rev - 900.) / 240.,
                    skid,
                    ..Default::default()
                });
                pcm.extend_from_slice(&((sample * 32767.) as i16).to_le_bytes());
            }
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

#[test]
fn opening_the_throttle_changes_color_at_fixed_rpm() {
    // At the same shaft phase and RPM, scaling the coasting waveform alone
    // cannot reproduce full load. Include all five at the same road speed.
    for car in Base::PLAYABLE {
        let mut a = Synth::new(48000);
        let mut b = Synth::new(48000);
        let free = Targets {
            rpm: 3800.,
            voice: Voice::for_car(car),
            gear: 3,
            ..Default::default()
        };
        let mut powers = [0.; 3];
        for i in 0..24000 {
            let x = a.next(free);
            let y = b.next(Targets {
                throttle: 1.,
                load: 0.72,
                ..free
            });
            if i >= 14400 {
                powers[0] += x * x;
                powers[1] += y * y;
                powers[2] += x * y;
            }
        }
        let [coast, load, cross] = powers;
        let residual = 1. - cross * cross / (coast * load);
        println!(
            "{car:?} load vs coast {:.1} dB, residual {residual:.2}",
            10. * (load / coast).log10()
        );
        assert!(load > 2. * coast && residual > 0.09);
    }
}

#[test]
fn sustained_slide_has_no_five_second_loop_or_fixed_whistle() {
    let mut synth = Synth::new(48000);
    let mut start = Vec::new();
    let mut power = 0.;
    let mut repeated = 0.;
    // The old upper tread mode rang around 1.5 kHz. Look for persistent
    // narrow lines over the steady part, excluding the initial attack.
    let mut window = [0.; 2400];
    for i in 0..7 * 48000 {
        let x = synth
            .layers(Targets {
                rpm: 5000.,
                speed_mps: 28.,
                skid: 1.,
                ..Default::default()
            })
            .1;
        if (48000..96000).contains(&i) {
            start.push(x);
        } else if i >= 6 * 48000 {
            power += x * x;
            repeated += (start[i - 6 * 48000] - x).powi(2);
            if i < 6 * 48000 + window.len() {
                window[i - 6 * 48000] = x;
            }
        }
    }
    assert!(power > 0.5 && repeated > power);
    // Contiguous 20 Hz bins. Check that no single one dominates a 50 ms window.
    let power: f32 = window.iter().map(|x| x * x).sum();
    for hz in (500..=2000).step_by(20) {
        let (mut re, mut im) = (0., 0.);
        for (i, x) in window.iter().enumerate() {
            let (s, c) = (std::f32::consts::TAU * hz as f32 * i as f32 / 48000.).sin_cos();
            re += x * c;
            im += x * s;
        }
        assert!(2. * (re * re + im * im) / (window.len() as f32 * power) < 0.18);
    }
}

#[test]
fn rolling_gravel_recovers_after_lock_or_spin() {
    let mut a = Synth::new(48000);
    let mut b = Synth::new(48000);
    let rolling = Targets {
        rpm: 2800.,
        speed_mps: 18.,
        gravel: 1.,
        loose: 1.,
        ..Default::default()
    };
    for _ in 0..12000 {
        a.next(Targets {
            skid: 1.,
            spin: -1.,
            ..rolling
        });
        b.next(Targets {
            skid: 1.,
            spin: 1.,
            ..rolling
        });
    }
    for _ in 0..48000 {
        a.next(rolling);
        b.next(rolling);
    }
    for _ in 0..2400 {
        assert_eq!(a.next(rolling), b.next(rolling));
    }
}
