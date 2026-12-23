use super::*;
use model::STEP;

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
    // A short tap at rest must still leave the car in drive.
    for _ in 0..12 {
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
            // Enter on 10% throttle for 0.5 s, floor it for 1.5 s and coast for 2 s.
            for tick in 0..480 {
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
                    slip(&car) < 23.,
                    "speed {speed}, steer {steer}, tick {tick}"
                );
                if tick == 359 {
                    assert!(slip(&car) < 6.);
                }
                if tick == 239 {
                    assert!(car.yaw_rate * steer > 0.);
                    assert!(car.lateral_accel.abs() > 6. * steer.abs());
                }
            }
            assert!(slip(&car) < 0.4, "speed {speed}, steer {steer}");
        }
    }
}

fn run_on_plane(mut car: Car, road: Point, input: Input, ticks: usize) -> Car {
    for _ in 0..ticks {
        car.integrate(input, Tune::default(), road);
    }
    car
}

#[test]
fn throttle_steering_and_brake_control_a_power_slide() {
    let road = Track::default().sample(720.);
    for direction in [-1., 1.] {
        // Positive when the tail steps out of the turn.
        let angle = |c: Car| -direction * c.side_speed.atan2(c.speed).to_degrees();
        let steer = 0.4 * direction;
        let entry = run_on_plane(
            Car::new(road, 17.),
            road,
            Input {
                steer,
                gas: 0.1,
                ..GAS
            },
            60,
        );
        let exit = |gas| run_on_plane(entry, road, Input { steer, gas, ..GAS }, 180);
        let slide = exit(1.);
        let [_, _, left, right] = slide.wheels;
        let (loaded, inside) = if direction > 0. {
            (left, right)
        } else {
            (right, left)
        };
        assert!(loaded.load > inside.load);
        assert!(loaded.longitudinal_slip > 0.08);
        assert!(inside.longitudinal_slip > loaded.longitudinal_slip);
        assert!((5.0..10.0).contains(&angle(slide)));
        assert!(angle(exit(0.6)).abs() < 2.);
        assert!((3.0..6.0).contains(&angle(exit(0.9))));

        // Replay the same slide. Full gas keeps it rotating, partial gas
        // sustains it and countersteer catches it without lifting.
        let follow = |input| run_on_plane(slide, road, input, 120);
        let full = follow(GAS);
        let partial = follow(Input { gas: 0.6, ..GAS });
        let caught = follow(Input {
            steer: -0.35 * direction,
            ..GAS
        });
        let lifted = follow(Input::default());
        let braked = follow(BRAKE);
        assert!(angle(full) > angle(partial) + 1.);
        assert!((7.0..12.0).contains(&angle(partial)));
        assert!((0.0..6.0).contains(&angle(caught)));
        assert!(angle(lifted).abs() < 1. && angle(braked).abs() < 1.);
        assert!(braked.speed < lifted.speed - 4.);
        println!(
            "Power slide {:.1}°, after 1 s full {:.1}°, partial {:.1}°, countersteer {:.1}°, lift {:.1}°, brake {:.1}°",
            angle(slide),
            angle(full),
            angle(partial),
            angle(caught),
            angle(lifted),
            angle(braked)
        );
    }
}

#[test]
fn sudden_steering_at_full_power_slides_both_rear_tyres() {
    let road = Track::default().sample(720.);
    let entry = run_on_plane(Car::new(road, 14.), road, GAS, 60);
    for steer in [-0.65, 0.65] {
        let c = run_on_plane(entry, road, Input { steer, ..GAS }, 180);
        let angle = -steer.signum() * c.side_speed.atan2(c.speed).to_degrees();
        assert!((9.0..21.0).contains(&angle));
        assert!(c.wheels[2..].iter().all(|w| w.longitudinal_slip > 0.1));
        let exit = run_on_plane(c, road, Input::default(), 180);
        assert!(exit.side_speed.abs() < 0.3 && exit.speed > 10.);
    }
}

#[test]
fn lift_off_slows_through_driven_wheels_and_stops_without_creep() {
    let road = Track::default().sample(720.);
    for (speed, seconds, metres) in [
        (17., 13.0..19.0, 85.0..110.0),
        (28., 24.0..33.0, 320.0..400.0),
    ] {
        let mut c = Car::new(road, speed);
        let mut ticks = 0;
        while c.speed > 0. && ticks < 4200 {
            c.integrate(Input::default(), Tune::default(), road);
            ticks += 1;
            if ticks == 30 {
                assert!(c.wheels[2..].iter().all(|w| w.longitudinal_force < -300.));
            }
        }
        let distance = (c.x - road.x).hypot(c.z - road.z);
        let time = ticks as f64 * STEP;
        println!("Coast from {speed} m/s: {distance:.1} m in {time:.1} s");
        assert!(seconds.contains(&time) && metres.contains(&distance));
        assert_eq!(c.speed, 0.);
        let stopped = run_on_plane(
            c,
            road,
            Input {
                steer: 1.,
                ..Default::default()
            },
            360,
        );
        assert_eq!((stopped.x, stopped.z, stopped.yaw), (c.x, c.z, c.yaw));
        assert!(stopped.wheels.iter().all(|w| w.omega == 0.));
    }
}

#[test]
fn engine_drag_opposes_reverse_without_reengaging_first() {
    let road = Track::default().sample(720.);
    let reverse = run_on_plane(Car::new(road, 0.), road, BRAKE, 180);
    assert!(reverse.speed < -2.);
    let lifted = run_on_plane(reverse, road, Input::default(), 60);
    assert!(lifted.speed > reverse.speed && lifted.speed < 0.);
    assert!(lifted.wheels[2..].iter().all(|w| w.longitudinal_force > 0.));
    let stopped = run_on_plane(lifted, road, Input::default(), 1800);
    assert_eq!(stopped.speed, 0.);
    assert_eq!(stopped.gear, -1);
}

#[test]
fn slope_rolls_after_brake_release() {
    let road = Track::default().sample(180.);
    // Light pressure can hold a hill longer before selecting reverse.
    let held = run_on_plane(
        Car::new(road, 0.),
        road,
        Input {
            brake: 0.3,
            ..BRAKE
        },
        30,
    );
    assert_eq!(held.speed, 0.);
    let rolling = run_on_plane(held, road, Input::default(), 120);
    assert!(rolling.speed > 0.3);
}

#[test]
fn wheel_phase_tracks_handbrake_lock() {
    let road = Track::default().sample(720.);
    let mut c = Car::new(road, 17.);
    assert_eq!(c.wheels[0].angle_rad, 0.);
    c.integrate(Input::default(), Tune::default(), road);
    assert!((c.wheels[0].angle_rad - 17. / Car::WHEEL_RADIUS * STEP as f32).abs() < 0.01);
    let handbrake = Input {
        handbrake: 1.,
        ..Default::default()
    };
    let locked = run_on_plane(c, road, handbrake, 30);
    let next = run_on_plane(locked, road, handbrake, 1);
    assert_eq!(locked.wheels[2].angle_rad, next.wheels[2].angle_rad);
    assert_ne!(locked.wheels[0].angle_rad, next.wheels[0].angle_rad);
}

fn assert_contained(sim: &Simulation) {
    let c = sim.car;
    let (s, k) = c.yaw.sin_cos();
    let [rear, front, half] = c.body_bounds();
    for along in [rear, 0., front] {
        for across in [-half, half] {
            let x = c.x + along * s + across * k;
            let z = c.z - along * k + across * s;
            let (p, offset) = sim.track.project(x, z, c.distance);
            assert!(
                offset.abs() <= p.half_width + 0.005,
                "rail penetration {} m at {} m",
                offset.abs() - p.half_width,
                c.distance
            );
        }
    }
}

#[test]
fn car_dimensions_set_the_four_contacts_and_the_unloaded_stance() {
    for base in Base::PLAYABLE {
        let setup = base.setup();
        let mut car = FlatRun::new(setup, Tune::default(), 0., [0.; 4]).unwrap();
        for _ in 0..120 {
            car.tick(Input::default());
            let c = car.car();
            assert!(c.heave_m.abs() < 0.00001 && c.pitch.abs() < 0.00001 && c.roll.abs() < 0.00001);
            let load: f32 = c.wheels.iter().map(|w| w.load).sum();
            assert!((load - setup.mass_kg * 9.81).abs() < 0.1, "{base:?}");
        }
        let mut run = FlatRun::new(setup, Tune::default(), 20., [0.; 4]).unwrap();
        let c = run.car();
        let [tail, nose, half] = c.body_bounds();
        for (i, w) in c.wheels.iter().enumerate() {
            let [right, forward] = c.hub_offset(i);
            let radius = setup.tire_radius(i);
            assert!((w.omega * radius - 20.).abs() < 0.0001);
            assert!((2. * right.abs() - setup.axle_track(i)).abs() < 0.0001);
            assert!(half >= right.abs() + setup.tire_width(i) * 0.5);
            assert!(tail <= forward - radius && nose >= forward + radius);
        }
        assert!((c.hub_offset(0)[1] - c.hub_offset(2)[1] - setup.wheelbase_m).abs() < 0.0001);
        for _ in 0..35 {
            run.tick(BRAKE);
        }
        assert!(run.car().pitch < -0.001, "{base:?} should dive on braking");
    }
}

#[test]
fn third_city_stop_faces_the_kaikan_corner_before_the_turn() {
    let mut sim = Simulation::with_pilot(Pilot::Akihabara);
    for _ in 0..3 {
        sim.next_destination();
    }
    let c = &sim.car;
    assert!((15.0..22.).contains(&c.x) && (c.z + 110.).abs() < 0.1);
    assert!(c.yaw.sin() > 0.99);
}

#[test]
fn third_stop_compares_the_same_approach_and_fifth_b2_stop_shows_the_view() {
    for (pilot, apex) in [(Pilot::HarunaB, 2848.), (Pilot::HarunaB2, 2380.)] {
        let mut sim = Simulation::with_pilot(pilot);
        for _ in 0..3 {
            sim.next_destination();
        }
        assert_eq!(apex - sim.car.distance, 298.);
        if pilot == Pilot::HarunaB2 {
            sim.next_destination();
            sim.next_destination();
            assert_eq!(sim.car.distance, 3452.);
        }
    }
}

#[test]
fn both_sides_of_the_second_hairpin_and_its_exit_contain_each_body() {
    let mut sim = Simulation::with_pilot(Pilot::HarunaB2);
    for base in Base::PLAYABLE {
        sim.select_vehicle(base);
        for distance in [2380., 2440.] {
            for side in [-1., 1.] {
                sim.teleport(distance, 16.);
                let p = sim.track.sample(distance);
                let offset = side * (p.half_width - sim.car.body_bounds()[2] - 0.22);
                sim.car.x += offset * p.yaw.cos();
                sim.car.z += offset * p.yaw.sin();
                sim.car.side_speed = side * 5.;
                for _ in 0..72 {
                    sim.tick(Input {
                        steer: side * 0.3,
                        ..GAS
                    });
                    assert_contained(&sim);
                }
                assert!(sim.contacts > 0, "{base:?} at {distance} on side {side}");
                assert!(sim.car.distance > distance + 3.);
            }
        }
    }
}

#[test]
fn sustained_corner_pressure_settles_without_repeated_impacts() {
    for (distance, speed, steer, gas) in [
        (1100., 14., 0.5, 1.),
        (0., 23., 1., 1.),
        (0., 23., -1., 1.),
        (720., 11., 0.7, 0.6),
    ] {
        let mut sim = Simulation::default();
        sim.teleport(distance, speed);
        let mut reversals = 0;
        let mut last_delta = 0.;
        let mut peak = 0f32;
        for _ in 0..960 {
            let w = sim.car.yaw_rate;
            sim.tick(Input { steer, gas, ..GAS });
            assert_contained(&sim);
            if sim.contacts > 0 {
                let delta = sim.car.yaw_rate - w;
                if delta * last_delta < 0. && delta.abs() > 2. * STEP as f32 {
                    reversals += 1;
                }
                peak = peak.max(sim.car.yaw_rate.abs());
                last_delta = delta;
            }
        }
        println!(
            "{distance}m: {} impacts, {reversals} sharp reversals, peak {:.1} deg/s",
            sim.contacts,
            peak.to_degrees()
        );
        assert_eq!(sim.contacts, 1);
        assert!(reversals < 10 && peak < 1.5);
        assert!(sim.car.speed > 10.);
    }
}

#[test]
fn tapered_rails_and_loop_seam_do_not_add_impact_energy() {
    use vehicle::{MASS, YAW_INERTIA};
    let energy = |c: &Car| {
        MASS * (c.speed.powi(2) + c.side_speed.powi(2)) + YAW_INERTIA * c.yaw_rate.powi(2)
    };
    for (distance, speed, steer) in [
        (1020., 14., -0.5),
        (1070., 60., 1.),
        (1070., 60., -1.),
        (1160., 70., 0.5),
    ] {
        let mut sim = Simulation::default();
        sim.teleport(distance, speed);
        for _ in 0..960 {
            let last = sim.car;
            let mut free = last;
            let input = Input { steer, ..GAS };
            free.integrate(input, sim.tune, sim.track.sample(last.distance));
            sim.tick(input);
            assert!(energy(&sim.car) <= energy(&free) * 1.000002 + 0.001);
            assert!((sim.car.x - last.x).hypot(sim.car.z - last.z) < 0.65);
            assert_contained(&sim);
        }
        assert!(sim.contacts > 0);
        assert_eq!(sim.laps, 0);
    }
}

#[test]
fn straight_rail_stops_a_square_bumper_in_either_direction() {
    for side in [-1., 1.] {
        for speed in [-8., 23.] {
            let mut sim = Simulation::default();
            let p = sim.track.sample(720.);
            sim.car = Car::new(p, speed);
            sim.car.yaw = wrap(p.yaw + side * std::f32::consts::FRAC_PI_2);
            let initial = sim.car.yaw;
            for _ in 0..240 {
                sim.tick(Input::default());
                assert_contained(&sim);
            }
            assert_eq!(sim.contacts, 1);
            assert!(wrap(sim.car.yaw - initial).abs() < 0.001);
            assert!(sim.car.speed.abs() < 0.01);
        }
    }
}

#[test]
fn tangent_and_separating_motion_remain_free() {
    let track = Track::default();
    let p = track.sample(720.);
    for side in [-1., 1.] {
        for (speed, lateral, yaw_rate) in [(0., 0., 0.), (16., 0., 0.), (-10., -6., 2.)] {
            let mut c = Car::new(p, speed);
            let offset = side * (p.half_width - c.body_bounds()[2]);
            c.x += offset * p.yaw.cos();
            c.z += offset * p.yaw.sin();
            c.yaw_rate = yaw_rate;
            c.side_speed = lateral * side;
            let initial = (c.speed, c.side_speed, c.yaw_rate);
            let (_, impact) = collision::resolve(&mut c, &track, p.distance, &mut false);
            assert!(!impact);
            assert_eq!((c.speed, c.side_speed, c.yaw_rate), initial);
        }
    }
}

#[test]
fn tuning_is_atomic_and_cannot_rebase_its_parts_budget() {
    let mut sim = Simulation::default();
    let first = Setup {
        spec: VehicleSpec {
            front_grip: 1.2,
            rear_grip: 1.2,
            drive: Drive::Awd,
            ..Setup::stock().spec
        },
        ..Setup::stock()
    };
    sim.apply_tune(first).unwrap();
    sim.teleport(720., 15.);
    sim.tick(GAS);
    let before = sim.car;
    for rejected in [
        Setup {
            spec: VehicleSpec {
                peak_power_kw: 250.,
                ..first.spec
            },
            ..first
        },
        Setup {
            spec: VehicleSpec {
                wheelbase_m: 2.42,
                ..first.spec
            },
            ..first
        },
        Setup {
            spec: VehicleSpec {
                rear_damping: f32::NAN,
                ..first.spec
            },
            ..first
        },
    ] {
        assert!(sim.apply_tune(rejected).is_err());
        assert_eq!(*sim.setup(), first);
        assert_eq!(sim.ticks, 1);
        assert_eq!(sim.car.speed, before.speed);
        assert_eq!(sim.car.x, before.x);
    }
    sim.tune.grip = 1.4;
    let second = Setup {
        spec: VehicleSpec {
            drive: Drive::Fwd,
            ..Setup::stock().spec
        },
        ..Setup::stock()
    };
    sim.apply_tune(second).unwrap();
    assert_eq!(sim.ticks, 0);
    assert_eq!(sim.tune.grip, 1.);
    assert_eq!(sim.car.speed, 0.);
    sim.reset();
    assert_eq!(*sim.setup(), second);
}

#[test]
fn b600_recovers_from_a_power_slide_and_steers_out_of_handbrake_slip() {
    let slip = |s: &Simulation| s.car.side_speed.atan2(s.car.speed).to_degrees().abs();
    for sign in [-1., 1.] {
        let mut sim = Simulation::with_setup(Setup::b600()).unwrap();
        let mark = sim.track.skidpad_distance() - 12.;
        sim.teleport(mark, 17.);
        for i in 0..240 {
            sim.tick(Input {
                steer: sign * 0.4,
                gas: if i < 60 { 0.1 } else { 1. },
                ..GAS
            });
        }
        assert!((10.0..22.).contains(&slip(&sim)));
        for _ in 0..120 {
            sim.tick(Input::default());
        }
        assert!(slip(&sim) < 6. && sim.contacts == 0);

        sim.teleport(mark, 17.);
        for _ in 0..66 {
            sim.tick(Input {
                steer: sign * 0.45,
                handbrake: 1.,
                ..Input::default()
            });
        }
        let mut counter = sim.clone();
        for _ in 0..120 {
            sim.tick(Input { gas: 0.4, ..GAS });
            counter.tick(Input {
                gas: 0.4,
                steer: -sign * 0.35,
                ..GAS
            });
        }
        assert!(slip(&counter) + 5. < slip(&sim));
        assert_eq!((sim.contacts, counter.contacts), (0, 0));
    }
}

#[test]
fn b600_uses_its_own_gearing_and_restarts_cleanly() {
    let mut sim = Simulation::with_setup(Setup::b600()).unwrap();
    sim.teleport(660., 0.);
    while sim.car.speed < 100. / 3.6 && sim.ticks < 600 {
        sim.tick(GAS);
    }
    let time = sim.ticks as f64 * STEP;
    assert!((3.05..3.4).contains(&time));
    assert_eq!(sim.contacts, 0);
    sim.reset();
    assert_eq!(sim.car.rpm, sim.setup().idle_rpm);
    assert_eq!(sim.car.gear, 1);
    assert_eq!(sim.car.redline_rpm(), 9000.);
    sim.teleport(660., 32.5 / 3.6);
    for _ in 0..240 {
        sim.tick(Input::default());
    }
    assert!((28.0..30.0).contains(&(sim.car.speed * 3.6)));
}
