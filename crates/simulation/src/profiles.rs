use super::*;
use model::STEP;

#[test]
fn carousel_cycles_factory_presets_with_fresh_budgets() {
    assert_eq!(Base::Stock.cycle(1), Base::B600);
    assert_eq!(Base::Stock.cycle(-1), Base::Drift);
    let mut current = Base::B600;
    for base in Base::PLAYABLE {
        assert_eq!(current, base);
        assert_eq!(base.cycle(0), base);
        assert_eq!(base.cycle(1).cycle(-1), base);
        let setup = base.setup();
        assert_eq!(setup.base, base);
        assert_eq!(setup.cost(), 0);
        setup.validate_tune(&setup).unwrap();
        current = current.cycle(1);
    }
    assert_eq!(current, Base::B600);
}

#[test]
fn switching_vehicle_preserves_track_and_section_but_resets_the_run() {
    let mut sim = Simulation::default();
    let track = Arc::clone(&sim.track);
    let mark = track.skidpad_distance();
    sim.apply_tune(Setup {
        steering: 1.3,
        ..Setup::stock()
    })
    .unwrap();
    sim.teleport(mark, 18.);
    sim.tune.power = 2.;
    for _ in 0..60 {
        sim.tick(Input {
            steer: 1.,
            gas: 1.,
            ..Default::default()
        });
    }
    let point = track.sample(sim.car.distance);
    sim.laps = 2;
    sim.contacts = 7;
    sim.select_vehicle(Base::Suv);
    assert!(Arc::ptr_eq(&sim.track, &track));
    assert_eq!(
        (sim.car.x, sim.car.z, sim.car.distance),
        (point.x, point.z, point.distance)
    );
    assert_eq!(
        (sim.car.speed, sim.car.side_speed, sim.car.yaw_rate),
        (0., 0., 0.)
    );
    assert_eq!(
        (sim.ticks, sim.laps, sim.contacts, sim.progress),
        (0, 0, 0, 0.)
    );
    assert_eq!(sim.tune.power, 1.);
    assert_eq!(sim.setup(), &Setup::suv());
    assert!(sim.apply_tune(Setup::stock()).is_err());
    sim.apply_tune(Setup::suv()).unwrap();
}

#[test]
fn playable_profiles_finish_a_lap_under_the_same_driver() {
    for base in Base::PLAYABLE {
        let mut sim = Simulation::with_setup(base.setup()).unwrap();
        while sim.ticks < 18000 && sim.laps == 0 {
            sim.tick(sim.autopilot(18.));
        }
        println!(
            "{base:?}: lap {:.2}s, {} contacts",
            sim.ticks as f64 * STEP,
            sim.contacts
        );
        assert_eq!((sim.laps, sim.contacts), (1, 0), "{base:?}");
    }
}

fn slip(sim: &Simulation) -> f32 {
    sim.car.side_speed.atan2(sim.car.speed).to_degrees().abs()
}

fn straight_line(base: Base) -> (f64, f32) {
    let mut sim = Simulation::with_setup(base.setup()).unwrap();
    let hundred = 100. / 3.6;
    sim.teleport(660., 0.);
    while sim.ticks < 1200 && sim.car.speed < hundred {
        sim.tick(Input {
            gas: 1.,
            ..Default::default()
        });
    }
    assert!(sim.car.speed >= hundred && sim.contacts == 0);
    let seconds = sim.ticks as f64 * STEP;
    sim.teleport(680., hundred);
    while sim.ticks < 800 && sim.car.speed > 0.05 {
        sim.tick(Input {
            brake: 1.,
            ..Default::default()
        });
    }
    assert!(sim.car.speed.abs() <= 0.05 && sim.contacts == 0);
    let metres = sim.car.distance - 680.;
    println!("{base:?} 0–100 {seconds:.2} s, 100–0 {metres:.1} m");
    (seconds, metres)
}

fn powered_corner(base: Base, sign: f32) -> (Simulation, f32) {
    let mut sim = Simulation::with_setup(base.setup()).unwrap();
    sim.teleport(sim.track.skidpad_distance() - 12., 17.);
    let mut peak_roll = 0f32;
    // Enter on maintenance throttle for 0.5 s, then floor it for 1.5 s.
    for i in 0..240 {
        sim.tick(Input {
            steer: 0.4 * sign,
            gas: if i < 60 { 0.1 } else { 1. },
            ..Default::default()
        });
        peak_roll = peak_roll.max(sim.car.roll.to_degrees().abs());
    }
    assert_eq!(sim.contacts, 0);
    println!(
        "{base:?} peak roll {peak_roll:.1}°, exit slip {:.1}°",
        slip(&sim)
    );
    (sim, peak_roll)
}

#[test]
fn supercar_brakes_later_and_rolls_less_than_the_heavy_suv() {
    let (quick, short) = straight_line(Base::Supercar);
    let (slow, long) = straight_line(Base::Suv);
    assert!(slow - quick > 2. && long - short > 10.);
    let (supercar, low) = powered_corner(Base::Supercar, 1.);
    let (suv, high) = powered_corner(Base::Suv, 1.);
    assert!(supercar.car.speed > suv.car.speed + 5.);
    assert!(slip(&supercar) < 4. && high > low * 2.);
}

#[test]
fn b600_can_rotate_on_throttle_or_trail_braking_and_recover() {
    let (seconds, metres) = straight_line(Base::B600);
    assert!((3.05..3.35).contains(&seconds) && (31.0..34.0).contains(&metres));
    for sign in [-1., 1.] {
        let (power, _) = powered_corner(Base::B600, sign);
        assert!((15.5..19.).contains(&slip(&power)));
        let mut sim = Simulation::with_setup(Setup::b600()).unwrap();
        sim.teleport(sim.track.skidpad_distance() - 12., 25.);
        // Hold half lock, then transition from maintenance throttle to braking.
        for tick in 0..108 {
            sim.tick(Input {
                steer: 0.5 * sign,
                gas: if tick < 48 { 0.3 } else { 0. },
                brake: if tick < 48 { 0. } else { 0.75 },
                handbrake: 0.,
            });
        }
        assert!(sim.car.speed < 23. && sim.car.yaw_rate * sign > 0.);
        assert!((4.2..7.).contains(&slip(&sim)));
        for _ in 0..120 {
            sim.tick(Input::default());
        }
        assert!(slip(&sim) < 1. && sim.contacts == 0);
    }
}

#[test]
fn drift_driver_can_sustain_or_catch_a_slide_with_the_pedals() {
    for sign in [-1., 1.] {
        let (mut sustain, _) = powered_corner(Base::Drift, sign);
        assert!((15.0..25.).contains(&slip(&sustain)));
        assert!(sustain.car.side_speed * sign < 0.);
        let mut catch = sustain.clone();
        // From exactly the same slide, hold the same opposite lock for 1 s.
        for _ in 0..120 {
            let input = Input {
                steer: -sign * 0.45,
                gas: 0.5,
                ..Default::default()
            };
            sustain.tick(input);
            catch.tick(Input { gas: 0.3, ..input });
        }
        println!("Sustain {:.1}°, catch {:.1}°", slip(&sustain), slip(&catch));
        assert_eq!((sustain.contacts, catch.contacts), (0, 0));
        assert!((10.0..23.).contains(&slip(&sustain)) && sustain.car.side_speed * sign < 0.);
        assert!(slip(&catch) < 4. && catch.car.speed > 10.);
    }
}

#[test]
fn high_speed_acceleration_braking_and_cornering_on_level_ground() {
    // Use an unbounded flat surface. A 200 km/h pull would leave the test straight.
    let road = Track::default().sample(680.);
    let limit = 200. / 3.6;
    for (setup, seconds, metres) in [(Setup::supercar(), 5.7, 100.), (Setup::drift(), 14., 155.)] {
        let mut car = Car::with_setup(road, 0., &setup);
        let mut ticks = 0;
        while ticks < 2000 && car.speed < limit {
            car.integrate_setup(
                Input {
                    gas: 1.,
                    ..Default::default()
                },
                Tune::default(),
                road,
                &setup,
            );
            ticks += 1;
        }
        let elapsed = ticks as f64 * STEP;
        assert!(car.speed >= limit && elapsed < seconds);

        let mut car = Car::with_setup(road, limit, &setup);
        for _ in 0..1200 {
            car.integrate_setup(
                Input {
                    brake: 1.,
                    ..Default::default()
                },
                Tune::default(),
                road,
                &setup,
            );
            if car.speed <= 0.05 {
                break;
            }
        }
        let distance = (car.x - road.x).hypot(car.z - road.z);
        println!(
            "{:?} 0–200 {elapsed:.2} s, 200–0 {distance:.1} m",
            setup.base
        );
        assert!(car.speed.abs() <= 0.05 && distance < metres);
    }

    let setup = Setup::supercar();
    let mut car = Car::with_setup(road, 120. / 3.6, &setup);
    // One second at full lock on light throttle. Check sustained lateral grip,
    // not a single-frame spike. A 70 m turn at 200 km/h would require 44 m/s².
    for _ in 0..120 {
        car.integrate_setup(
            Input {
                steer: 1.,
                gas: 0.15,
                ..Default::default()
            },
            Tune::default(),
            road,
            &setup,
        );
    }
    assert!((14.0..20.).contains(&car.lateral_accel));
}

fn flat_road() -> Point {
    Point {
        x: 0.,
        y: 0.,
        z: 0.,
        yaw: 0.,
        pitch: 0.,
        distance: 0.,
        half_width: 8.,
    }
}

#[test]
fn turn_in_changes_the_course_of_motion_at_half_and_full_stick() {
    let road = flat_road();
    // Lower bounds for course change in degrees after 1 s on 25% throttle.
    for (base, half, full) in [
        (Base::B600, [19., 16., 13.], [27., 20., 14.]),
        (Base::Supercar, [21., 19., 16.], [36., 29., 23.]),
        (Base::Suv, [14., 9., 6.], [23., 15., 10.]),
        (Base::Drift, [18., 13., 10.], [27., 19., 13.5]),
    ] {
        let setup = base.setup();
        for (i, speed) in [60., 90., 130.].into_iter().enumerate() {
            let course = [0.5, 1.].map(|steer| {
                let mut c = Car::with_setup(road, speed / 3.6, &setup);
                let input = Input {
                    steer,
                    gas: 0.25,
                    ..Input::default()
                };
                for _ in 0..120 {
                    c.integrate_setup(input, Tune::default(), road, &setup);
                }
                let slide = c.side_speed.atan2(c.speed);
                assert!(slide.abs().to_degrees() < 15.);
                wrap(c.yaw - road.yaw + slide).to_degrees()
            });
            println!("{base:?} at {speed} km/h: half/full stick {course:.1?}°");
            assert!(course[0] > half[i] && course[1] > full[i] && course[1] > course[0]);
        }
    }
}

#[test]
fn pedal_travel_modulates_stopping_distance_on_both_surfaces() {
    let road = flat_road();
    for base in Base::PLAYABLE {
        let setup = base.setup();
        let [asphalt, gravel] = [0., 1.].map(|loose| {
            let metres = [0.35, 0.6, 1.].map(|brake| {
                let mut car = Car::with_setup(road, 100. / 3.6, &setup);
                let input = Input {
                    brake,
                    ..Input::default()
                };
                for _ in 0..1200 {
                    car.integrate_surface(input, Tune::default(), road, &setup, [loose; 4]);
                    if car.speed == 0. {
                        break;
                    }
                }
                assert_eq!(car.speed, 0.);
                (car.x - road.x).hypot(car.z - road.z)
            });
            assert!(metres.windows(2).all(|pair| pair[0] > pair[1] + 0.75));
            metres
        });
        println!("{base:?} 100–0 at 35/60/100%: asphalt {asphalt:.1?} m, gravel {gravel:.1?} m");
        assert!(gravel[2] > asphalt[2] * 1.1);
        match base {
            Base::B600 => assert!(asphalt[0] < 45. && asphalt[1] < 37.),
            Base::Supercar => assert!((21.0..23.).contains(&asphalt[2]) && gravel[2] > 65.),
            Base::Suv => assert!(gravel[2] < 49.),
            _ => (),
        }
    }
}

#[test]
fn loose_surface_rewards_tread_and_allows_a_power_slide_to_be_caught() {
    let road = flat_road();
    for (base, angle) in [
        (Base::B600, 20.0..28.),
        (Base::Suv, 0.0..4.),
        (Base::Supercar, 30.0..45.),
        (Base::Drift, 32.0..48.),
    ] {
        let setup = base.setup();
        let mut car = Car::with_setup(road, 17., &setup);
        let step = |c: &mut Car, gas, steer| {
            c.integrate_surface(
                Input {
                    gas,
                    steer,
                    ..Input::default()
                },
                Tune::default(),
                road,
                &setup,
                [1.; 4],
            );
        };
        for t in 0..240 {
            step(&mut car, if t < 60 { 0.1 } else { 1. }, 0.4);
        }
        let slip = -car.side_speed.atan2(car.speed).to_degrees();
        let spin = car.wheels[2].longitudinal_slip;
        println!("{base:?} loose power slide {slip:.1}°, loaded rear slip {spin:.2}");
        assert!(angle.contains(&slip));
        if base == Base::Supercar {
            assert!(spin > 0.5);
        }
        if base == Base::Suv {
            assert!(spin.abs() < 0.2);
        }
        for t in 0..360 {
            step(&mut car, 0., if t < 60 { -0.45 } else { 0. });
        }
        assert!(car.speed > 2. && car.side_speed.abs() < 0.5 && car.yaw_rate.abs() < 0.1);
    }
}

#[test]
fn gravel_drag_is_local_to_each_tyre_and_blends_continuously() {
    let road = flat_road();
    let setup = Setup::b600();
    let coast = |loose| {
        let mut car = Car::with_setup(road, 18., &setup);
        car.integrate_surface(Input::default(), Tune::default(), road, &setup, loose);
        car
    };
    let dry = coast([0.; 4]);
    let gravel = coast([1.; 4]);
    assert!(gravel.forward_accel < dry.forward_accel - 0.2);
    for i in 0..4 {
        let mut surface = [0.; 4];
        surface[i] = 0.5;
        let mixed = coast(surface);
        for j in 0..4 {
            let force = mixed.wheels[j].longitudinal_force;
            let asphalt = dry.wheels[j].longitudinal_force;
            if i == j {
                assert!(gravel.wheels[j].longitudinal_force < force && force < asphalt);
            } else {
                assert_eq!(force, asphalt);
            }
        }
    }
}

#[test]
fn standing_start_on_flat_ground_preserves_acceleration_and_distinguishes_tyres() {
    let road = flat_road();
    for (base, target, gravel_range) in [
        (Base::B600, 3.21, 4.4..5.3),
        (Base::Supercar, 2.04, 7.5..9.5),
        (Base::Suv, 5.82, 6.0..7.0),
        (Base::Drift, 4.32, 11.0..14.0),
    ] {
        let setup = base.setup();
        let [dry, gravel] = [0., 1.].map(|loose| {
            let mut c = Car::with_setup(road, 0., &setup);
            let input = Input {
                gas: 1.,
                ..Input::default()
            };
            let mut ticks = 0;
            while ticks < 1800 && c.speed < 100. / 3.6 {
                c.integrate_surface(input, Tune::default(), road, &setup, [loose; 4]);
                ticks += 1;
            }
            assert!(c.speed >= 100. / 3.6 && c.yaw_rate.abs() < 0.001);
            ticks as f64 * STEP
        });
        println!("{base:?} flat 0–100 km/h: asphalt {dry:.2} s, gravel {gravel:.2} s");
        assert!((dry - target).abs() < 0.12 && gravel_range.contains(&gravel));
    }
}

#[test]
fn gravity_acts_down_the_grade_regardless_of_the_direction_of_travel() {
    use std::f32::consts::{FRAC_PI_2, PI};
    let road = flat_road();
    let hill = Point { pitch: 0.1, ..road };
    for base in Base::PLAYABLE {
        let setup = base.setup();
        for angle in [0., FRAC_PI_2, -FRAC_PI_2, PI] {
            let mut c = Car::with_setup(road, 0., &setup);
            c.yaw += angle;
            c.integrate_setup(Input::default(), Tune::default(), hill, &setup);
            // The car rolls towards the same world point even when facing across the slope.
            let downhill = 9.81 * hill.pitch.sin() * STEP as f32;
            assert!((c.speed + downhill * angle.cos()).abs() < 1e-5);
            assert!((c.side_speed - downhill * angle.sin()).abs() < 1e-5);
        }
    }
}
