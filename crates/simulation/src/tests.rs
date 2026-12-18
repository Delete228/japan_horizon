use super::*;

const GAS: Input = Input {
    gas: 1.,
    brake: 0.,
    handbrake: 0.,
    steer: 0.,
};
const BRAKE: Input = Input {
    gas: 0.,
    brake: 1.,
    ..GAS
};

#[test]
fn headless_laps_cross_both_decks_without_touching_rails() {
    for speed in [15., 20., 23.] {
        let mut sim = Simulation::default();
        let mut peak = 0f32;
        let (mut upper, mut lower) = (false, false);
        for _ in 0..24000 {
            sim.tick(sim.autopilot(speed));
            let c = sim.car;
            let (_, offset) = sim.track.project(c.x, c.z, c.distance);
            peak = peak.max(offset.abs());
            if c.x.hypot(c.z) < 2. {
                upper |= c.y > 7.4;
                lower |= c.y < 0.1;
            }
            if sim.laps == 2 {
                break;
            }
        }
        assert!(upper && lower);
        assert_eq!(sim.laps, 2);
        assert_eq!(sim.contacts, 0);
        assert!(peak < 2.);
        println!(
            "{speed:.0} m/s: two laps, {:.2} s, max offset {peak:.2} m",
            sim.ticks as f64 * STEP
        );
    }
}

#[test]
fn longitudinal_test_and_automatic_reverse() {
    let mut sim = Simulation::default();
    for _ in 0..1200 {
        sim.tick(GAS);
        if sim.car.speed >= 100. / 3.6 {
            break;
        }
    }
    let c = sim.car;
    assert!(c.speed >= 100. / 3.6 && c.gear >= 2);
    assert!(c.wheels[2].load > 2700.);
    let seconds = sim.ticks as f64 * STEP;
    for i in 0..480 {
        sim.tick(BRAKE);
        if i == 60 {
            assert!(sim.car.wheels[0].load > 3400.);
        }
        if sim.car.speed < 0.1 {
            break;
        }
    }
    assert_eq!(sim.car.speed, 0.);
    let stopping = sim.car.distance - c.distance;
    println!("0–100 km/h over ramp {seconds:.2} s, braking {stopping:.1} m");
    assert!((30.0..50.0).contains(&stopping));
    for _ in 0..40 {
        sim.tick(BRAKE);
    }
    assert_eq!(sim.car.speed, 0.);
    assert_ne!(sim.car.gear, -1);
    for _ in 0..150 {
        sim.tick(BRAKE);
    }
    assert_eq!(sim.car.gear, -1);
    assert!(sim.car.speed < -2.);
    for _ in 0..150 {
        sim.tick(GAS);
    }
    assert_eq!(sim.car.gear, 1);
    assert!(sim.car.speed > 1.);
}

#[test]
fn geometry_is_continuous_including_loop_seam_and_skidpad() {
    let track = Track::default();
    for (i, a) in track.points.iter().enumerate() {
        let b = track.points[(i + 1) % track.points.len()];
        let len = (a.x - b.x).hypot(a.z - b.z);
        assert!((1.39..1.41).contains(&len));
        assert!((a.y - b.y).abs() < 0.17);
        assert!(wrap(a.yaw - b.yaw).abs() < 0.03);
        for side in [-1., 1.] {
            let offset = (a.half_width - 1.) * side;
            let x = a.x + offset * a.yaw.cos();
            let z = a.z + offset * a.yaw.sin();
            let (p, d) = track.project(x, z, a.distance - 0.8);
            assert!((offset - d).abs() < 0.001);
            assert!((p.x - a.x).hypot(p.z - a.z) < 0.001);
        }
    }
    assert!(track.sample(track.skidpad_distance()).half_width > 45.);
}

#[test]
fn handbrake_initiates_slide_countersteering_allows_recovery() {
    let mut sim = Simulation::default();
    sim.teleport(sim.track.skidpad_distance() - 12., 17.);
    for _ in 0..46 {
        sim.tick(Input {
            handbrake: 1.,
            steer: 0.45,
            ..Default::default()
        });
    }
    let c = sim.car;
    assert!(c.wheels[2].omega.abs() < 1.);
    assert!(c.wheels[0].omega > 30.);
    assert!(c.side_speed.abs() > 0.45);
    for _ in 0..150 {
        let steer = (sim.car.side_speed * 0.13 - sim.car.yaw_rate * 0.5).clamp(-1., 1.);
        sim.tick(Input {
            steer,
            ..Default::default()
        });
    }
    assert!(sim.car.side_speed.abs() < 0.3);
    assert_eq!(sim.contacts, 0);
}

#[test]
fn impacts_do_not_cross_rails_or_invent_laps() {
    let mut sim = Simulation::default();
    sim.teleport(0., 70.);
    for _ in 0..2400 {
        sim.tick(Input { steer: 1., ..GAS });
        let c = sim.car;
        let (p, d) = sim.track.project(c.x, c.z, c.distance);
        assert!(d.abs() < p.half_width);
        assert!(c.speed.hypot(c.side_speed) < 75.);
    }
    assert!(sim.contacts > 0);
    assert_eq!(sim.laps, 0);
    sim.reset();
    assert_eq!(sim.contacts, 0);
    assert_eq!(sim.ticks, 0);
    assert_eq!(sim.car.distance, 0.);
    for _ in 0..180 {
        sim.tick(BRAKE);
    }
    assert!(sim.car.distance > sim.track.length - 10.);
    assert_eq!(sim.laps, 0);
}

#[test]
fn deliberate_slide_recovers_with_periodic_countersteering() {
    let mut sim = Simulation::default();
    for direction in [-1., 1.] {
        sim.teleport(sim.track.skidpad_distance() - 12., 17.);
        let slip = |c: &Car| c.side_speed.atan2(c.speed).to_degrees().abs();
        for _ in 0..66 {
            sim.tick(Input {
                handbrake: 1.,
                steer: 0.45 * direction,
                ..Default::default()
            });
        }
        // Release after 0.55 s. Update the stick at 24 Hz, slower than the physics loop.
        let mut peak = slip(&sim.car);
        for _ in 0..30 {
            let steer = (sim.car.side_speed * 0.13 - sim.car.yaw_rate * 0.5).clamp(-1., 1.);
            for _ in 0..5 {
                sim.tick(Input {
                    steer,
                    ..Default::default()
                });
                peak = peak.max(slip(&sim.car));
            }
        }
        assert!((7.0..25.0).contains(&peak), "peak slip {peak}");
        assert!(slip(&sim.car) < 1.);
        assert_eq!(sim.contacts, 0);
    }
}

#[test]
fn full_throttle_mid_corner_preserves_steering_and_recovers_on_release() {
    // Use a constant road plane so the rails cannot hide a spin.
    let road = Track::default().sample(720.);
    let tune = Tune::default();
    assert!(tune.abs && !tune.tcs && !tune.stability);
    for speed in [9., 14., 17., 22., 28., 36., 46.] {
        for steer in [-1., -0.65, -0.4, -0.2, 0.2, 0.4, 0.65, 1.] {
            let mut car = Car::new(road, speed);
            let slip = |c: &Car| c.side_speed.atan2(c.speed).to_degrees().abs();
            // Enter on 10% throttle for 0.5 s, floor it for 1.5 s and coast for 1 s.
            for tick in 0..360 {
                let input = if tick < 240 {
                    Input {
                        steer,
                        gas: if tick < 60 { 0.1 } else { 1. },
                        ..GAS
                    }
                } else {
                    Input::default()
                };
                car.integrate(input, tune, road);
                assert!(
                    slip(&car) < 10.,
                    "speed {speed}, steer {steer}, tick {tick}"
                );
                if tick == 239 {
                    assert!(car.yaw_rate * steer > 0.);
                    assert!(car.lateral_accel.abs() > 6. * steer.abs());
                }
            }
            assert!(slip(&car) < 0.4, "speed {speed}, steer {steer}");
        }
    }
}
