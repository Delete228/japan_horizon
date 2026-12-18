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
    assert!((3.05..3.35).contains(&seconds) && (34.0..40.0).contains(&metres));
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
