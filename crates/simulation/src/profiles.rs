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
        spec: VehicleSpec {
            steering: 1.3,
            ..Setup::stock().spec
        },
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
    assert!(slow - quick > 2. && long - short > 4.);
    let (supercar, low) = powered_corner(Base::Supercar, 1.);
    let (suv, high) = powered_corner(Base::Suv, 1.);
    assert!(supercar.car.speed > suv.car.speed + 5.);
    assert!(slip(&supercar) < 4. && high > low * 2.);
}

#[test]
fn b600_can_rotate_on_throttle_or_trail_braking_and_recover() {
    let (seconds, metres) = straight_line(Base::B600);
    assert!((3.05..3.35).contains(&seconds) && (36.0..38.5).contains(&metres));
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
                    gas: straight_throttle(setup.base),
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
    assert!((21.0..29.).contains(&car.lateral_accel));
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
        (Base::Rally, [17., 12., 9.], [26., 17., 12.]),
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
            Base::B600 => {
                assert!((64.0..69.).contains(&asphalt[0]) && (41.0..44.).contains(&asphalt[1]))
            }
            Base::Supercar => assert!((13.0..16.).contains(&asphalt[2]) && gravel[2] > 60.),
            Base::Suv => assert!(gravel[2] < 49.),
            Base::Rally => assert!((29.0..33.).contains(&gravel[2])),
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
        (Base::Rally, 1.0..3.),
        (Base::Supercar, 8.0..18.),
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
        if matches!(base, Base::Suv | Base::Rally) {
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

// Use a controlled launch here. The drift car breaks rear traction on
// full throttle, covered separately by the launch and recovery tests.
fn straight_throttle(base: Base) -> f32 {
    if base == Base::Drift { 0.7 } else { 1. }
}

#[test]
fn standing_start_on_flat_ground_preserves_acceleration_and_distinguishes_tyres() {
    let road = flat_road();
    for (base, target, gravel_range) in [
        (Base::B600, 3.32, 4.4..5.3),
        (Base::Supercar, 2.16, 7.5..9.5),
        (Base::Suv, 4.41, 4.5..5.4),
        (Base::Rally, 3.78, 4.1..4.6),
        (Base::Drift, 4.32, 11.0..14.0),
    ] {
        let setup = base.setup();
        let [dry, gravel] = [0., 1.].map(|loose| {
            let mut c = Car::with_setup(road, 0., &setup);
            let input = Input {
                gas: straight_throttle(base),
                ..Input::default()
            };
            let mut ticks = 0;
            while ticks < 1800 && c.speed < 100. / 3.6 {
                c.integrate_surface(input, Tune::default(), road, &setup, [loose; 4]);
                ticks += 1;
            }
            assert!(c.speed >= 100. / 3.6);
            if base == Base::B600 {
                let right = (c.x - road.x) * road.yaw.cos() + (c.z - road.z) * road.yaw.sin();
                assert!(if loose == 0. {
                    (-4.4..-3.1).contains(&right)
                } else {
                    (-2.4..-1.).contains(&right)
                });
                assert!(c.yaw_rate.abs() < 0.05);
            } else {
                assert!(c.yaw_rate.abs() < 0.001);
            }
            ticks as f64 * STEP
        });
        println!("{base:?} flat 0–100 km/h: asphalt {dry:.2} s, gravel {gravel:.2} s");
        assert!((dry - target).abs() < 0.12 && gravel_range.contains(&gravel));
    }
}

#[test]
fn braking_through_a_speed_band_keeps_the_driveline_ready_for_release() {
    let setup = Setup::b600();
    let road = flat_road();
    let mut c = Car::with_setup(road, 225. / 3.6, &setup);
    let mut distance = 0.;
    let mut seconds = 0.;
    for _ in 0..720 {
        let start = c.speed;
        let gear = c.gear;
        c.integrate_setup(
            Input {
                brake: 1.,
                ..Input::default()
            },
            Tune::default(),
            road,
            &setup,
        );
        assert!(c.speed < start && c.gear <= gear && c.rpm < setup.redline_rpm);
        let upper = start.min(180. / 3.6);
        let lower = c.speed.max(60. / 3.6);
        if upper > lower {
            let dt = STEP as f32 * (upper - lower) / (start - c.speed);
            seconds += dt;
            distance += 0.5 * (upper + lower) * dt;
        }
        if c.speed <= 60. / 3.6 {
            break;
        }
    }
    println!("B600 180–60 km/h in {seconds:.2} s over {distance:.1} m");
    assert!((2.95..3.25).contains(&seconds) && (100.0..105.).contains(&distance));
    assert_eq!(c.gear, 1);
    let start = c.speed;
    for _ in 0..60 {
        c.integrate_setup(
            Input {
                gas: 1.,
                ..Input::default()
            },
            Tune::default(),
            road,
            &setup,
        );
    }
    assert!(c.speed > start + 2.);
}

#[test]
fn supercar_downforce_is_present_at_a_rolling_start_and_shortens_high_speed_braking() {
    let road = flat_road();
    let car = Setup::supercar();
    let bare = Setup {
        spec: VehicleSpec {
            front_downforce: 0.,
            rear_downforce: 0.,
            ..car.spec
        },
        ..car
    };
    let start = 300. / 3.6;
    let mut times = [0.; 2];
    for (i, setup) in [car, bare].iter().enumerate() {
        let mut c = Car::with_setup(road, start, setup);
        let total = c.wheels.iter().map(|w| w.load).sum::<f32>();
        let extra = (setup.front_downforce + setup.rear_downforce) * start * start;
        assert!((total - setup.mass_kg * 9.81 - extra).abs() < 0.01);
        for tick in 1..600 {
            c.integrate_setup(
                Input {
                    brake: 1.,
                    ..Input::default()
                },
                Tune::default(),
                road,
                setup,
            );
            if c.speed <= 120. / 3.6 {
                times[i] = f64::from(tick) * STEP;
                break;
            }
        }
        assert!(times[i] > 0. && c.yaw_rate.abs() < 0.001);
    }
    println!("Supercar 300–120 km/h with and without downforce {times:.2?} s");
    assert!(times[0] + 0.12 < times[1]);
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
            // The car rolls toward the same world point even when facing across the slope.
            let downhill = 9.81 * hill.pitch.sin() * STEP as f32;
            assert!((c.speed + downhill * angle.cos()).abs() < 1e-5);
            assert!((c.side_speed - downhill * angle.sin()).abs() < 1e-5);
        }
    }
}

#[test]
fn changing_only_the_display_identity_cannot_change_the_run() {
    for base in Base::PLAYABLE {
        let original = base.setup();
        let renamed = Setup {
            base: base.cycle(1),
            ..original
        };
        for surface in [[0.; 4], [1.; 4], [0., 0.7, 0.2, 1.]] {
            let run = |setup| FlatRun::new(setup, Tune::default(), 0., surface).unwrap();
            let (mut a, mut b) = (run(original), run(renamed));
            for tick in 0..840 {
                let input = Input {
                    gas: if tick < 450 { 1. } else { 0. },
                    steer: match tick {
                        285..360 => 0.5,
                        360..450 => -0.7,
                        _ => 0.,
                    },
                    handbrake: if (320..362).contains(&tick) { 1. } else { 0. },
                    brake: if tick >= 500 { 1. } else { 0. },
                };
                a.tick(input);
                b.tick(input);
                assert_eq!(a.car(), b.car(), "{base:?} at tick {tick} on {surface:?}");
            }
        }
    }
}

fn hold(run: &mut FlatRun, ticks: usize, steer: f32, gas: f32, handbrake: f32) {
    for _ in 0..ticks {
        run.tick(Input {
            steer,
            gas,
            handbrake,
            brake: 0.,
        });
    }
}

#[test]
fn rolling_throttle_builds_revs_without_restarting_the_launch() {
    // Gently rolling on gravel, then two asphalt pulls with and without turn-in.
    // The first 200 ms constrain the flare. Keep the full-pedal response after it.
    for (base, kmh, loose, steer, early, late) in [
        (Base::B600, 14., 1., 0., 950.0..1450., 1850.),
        (Base::Drift, 32., 0., -0.5, 2900.0..3700., 8000.),
        (Base::Drift, 49., 0., 0., 4350.0..5400., 8000.),
    ] {
        let setup = base.setup();
        let mut run = FlatRun::new(setup, Tune::default(), kmh / 3.6, [loose; 4]).unwrap();
        let mut partial = run.clone();
        for tick in 1..=120 {
            hold(&mut run, 1, steer, 1., 0.);
            hold(&mut partial, 1, steer, 0.4, 0.);
            let rpm = run.car().rpm;
            if tick <= 24 {
                assert!(
                    rpm < early.end,
                    "{base:?} at {kmh} km/h, tick {tick}: {rpm}"
                );
            }
            if tick == 24 {
                assert!(rpm > early.start && rpm > partial.car().rpm);
            }
            assert!(rpm <= setup.redline_rpm + 100.);
        }
        assert!(run.car().rpm > late && partial.car().rpm < late);
    }
}

#[test]
fn b600_countersteering_changes_the_outcome_of_a_handbrake_slide() {
    for loose in [0., 1.] {
        for sign in [-1., 1.] {
            let mut free = FlatRun::new(Setup::b600(), Tune::default(), 24., [loose; 4]).unwrap();
            hold(&mut free, 40, sign * 0.72, 0.3, 0.);
            hold(&mut free, 30, sign * 0.72, 0., 1.);
            let mut caught = free.clone();
            let slip = |run: &FlatRun| {
                let c = run.car();
                -sign * c.side_speed.atan2(c.speed).to_degrees()
            };
            // Both drivers keep the same throttle. Only one moves the stick.
            for tick in 1..=240 {
                hold(&mut free, 1, 0., 0.75, 0.);
                hold(&mut caught, 1, -0.5 * sign, 0.75, 0.);
                assert!(slip(&free).abs() < 55. && slip(&caught).abs() < 55.);
                if tick == 120 {
                    assert!(free.car().steering.abs() < 0.0001);
                    assert!(slip(&free) > 20.);
                    assert!(slip(&caught).abs() < 0.5 * slip(&free));
                }
            }
        }
    }
}

#[test]
fn rolling_power_slide_needs_heavy_throttle_and_spinning_tires_on_asphalt() {
    for sign in [-1., 1.] {
        for (gas, loose) in [(1., 0.), (0.7, 0.), (1., 1.)] {
            let turn = |setup| {
                let mut run = FlatRun::new(setup, Tune::default(), 9., [loose; 4]).unwrap();
                hold(&mut run, 180, sign, gas, 0.);
                *run.car()
            };
            let mut setup = Setup::drift();
            let driven = turn(setup);
            setup.spin_scrub = 0.;
            let rolling = turn(setup);
            if gas == 1. && loose == 0. {
                let angle = |c: Car| -sign * c.side_speed.atan2(c.speed).to_degrees();
                assert!((50.0..80.).contains(&angle(driven)));
                assert!(angle(rolling).abs() < 20.);
            } else {
                assert_eq!(driven, rolling);
            }
        }
    }
}

#[test]
fn braking_turn_builds_rotation_progressively_on_both_sides() {
    for sign in [-1., 1.] {
        let mut run = FlatRun::new(Setup::b600(), Tune::default(), 36., [0.; 4]).unwrap();
        for step in 0..224 {
            run.tick(Input {
                steer: sign * ((step as f32 - 80.) / 10.).clamp(0., 1.),
                brake: 1.,
                ..Input::default()
            });
            let c = run.car();
            let rate = c.yaw_rate.to_degrees() * sign;
            match step {
                79 => assert!(rate.abs() < 1.),
                103 => assert!((8.0..20.).contains(&rate)),
                127 => assert!((21.0..32.).contains(&rate)),
                223 => {
                    assert!((39.0..54.).contains(&rate));
                    assert!((62.0..74.).contains(&(3.6 * c.speed.hypot(c.side_speed))));
                }
                _ => {}
            }
        }
    }
}

#[test]
fn hard_braking_and_handbrake_adjustments_are_isolated_from_powered_turns() {
    for base in Base::PLAYABLE {
        let mut neutral = base.setup();
        neutral.brake_steering_damping = 0.;
        neutral.brake_rear_loss = 0.;
        neutral.lever_front_loss = 0.;
        neutral.lever_rear_loss = 0.;
        let mut a = FlatRun::new(neutral, Tune::default(), 23., [0.; 4]).unwrap();
        let mut b = FlatRun::new(base.setup(), Tune::default(), 23., [0.; 4]).unwrap();
        for i in 0..240 {
            let input = Input {
                steer: if i < 120 { 0.5 } else { -0.45 },
                gas: 0.8,
                ..Input::default()
            };
            a.tick(input);
            b.tick(input);
            assert_eq!(a.car(), b.car());
        }
    }
}

#[test]
fn short_pull_can_be_caught_while_a_long_pull_rotates_the_rally_car() {
    for sign in [-1., 1.] {
        let mut car = FlatRun::new(Setup::b600(), Tune::default(), 27., [0.; 4]).unwrap();
        hold(&mut car, 36, sign, 0., 0.);
        hold(&mut car, 48, sign, 0., 1.);
        assert!(car.car().wheels[2..].iter().all(|w| w.omega == 0.));
        let entry = sign * car.car().yaw_rate;
        assert!(entry > 1.);
        assert!(entry.to_degrees() < 73.);
        hold(&mut car, 15, sign, 0., 0.);
        assert!((52.0..76.).contains(&(sign * car.car().yaw_rate.to_degrees())));
        assert!(car.car().wheels[2..].iter().all(|w| w.omega > 40.));
        hold(&mut car, 44, -sign, 0.7, 0.);
        hold(&mut car, 72, sign, 0.75, 0.);
        let c = car.car();
        assert!(c.yaw_rate.abs() < entry * 0.4);
        assert!((20.0..65.).contains(&(-sign * c.side_speed.atan2(c.speed).to_degrees())));
        assert!(c.speed.hypot(c.side_speed) > 21.);

        let mut rally = FlatRun::new(Setup::rally(), Tune::default(), 35., [0.; 4]).unwrap();
        hold(&mut rally, 36, sign, 1., 0.);
        let start = rally.car().yaw;
        hold(&mut rally, 180, sign, 1., 1.);
        assert!(rally.car().wheels[2..].iter().all(|w| w.omega == 0.));
        assert!(sign * rally.car().yaw_rate > 1.5);
        assert!(wrap(rally.car().yaw - start).abs().to_degrees() > 150.);
    }
}

#[test]
fn gravel_tuning_tightens_the_line_without_changing_asphalt_turns() {
    for base in [Base::B600, Base::Rally] {
        let mut neutral = base.setup();
        neutral.gravel_cornering = 1.;
        neutral.gravel_rear_stiffness = 1.;
        neutral.gravel_steering = 0.;
        neutral.gravel_brake_damping = 0.;
        for sign in [-1., 1.] {
            let improvement = |coverage| {
                let run = |setup| {
                    let mut car = FlatRun::new(setup, Tune::default(), 25., [coverage; 4]).unwrap();
                    hold(&mut car, 96, 0.76 * sign, 0.17, 0.);
                    *car.car()
                };
                let a = run(neutral);
                let b = run(base.setup());
                if coverage == 0. {
                    assert_eq!(a, b);
                }
                // Measure actual travel direction, not rotation in place.
                let course = |c: Car| c.yaw + c.side_speed.atan2(c.speed);
                assert!(b.side_speed.atan2(b.speed).abs() < 0.25);
                sign * (course(b) - course(a)).to_degrees()
            };
            assert_eq!(improvement(0.), 0.);
            let mixed = improvement(0.5);
            assert!(mixed > 0.5 && improvement(1.) > mixed + 0.4);
        }
    }
}

#[test]
fn spinning_rear_wheels_allow_an_earlier_third_gear_on_a_straight_pull() {
    let shift_speed = |setup| {
        let mut run = FlatRun::new(setup, Tune::default(), 30., [0.; 4]).unwrap();
        assert_eq!(run.car().gear, 2);
        for _ in 0..240 {
            hold(&mut run, 1, 0., 1., 0.);
            let c = run.car();
            if c.gear == 3 {
                assert!(c.wheels[2..].iter().all(|w| w.longitudinal_slip > 0.1));
                let kmh = c.speed * 3.6;
                hold(&mut run, 60, 0., 1., 0.);
                assert_eq!(run.car().gear, 3);
                return kmh;
            }
        }
        panic!("stayed in second gear");
    };
    let mut spec = Setup::drift();
    let upshift = shift_speed(spec);
    spec.spin_shift_margin = 0.;
    assert!((118.0..128.).contains(&upshift));
    assert!(shift_speed(spec) > upshift + 12.);
}

#[test]
fn fast_gravel_corrections_settle_on_power() {
    for sign in [-1., 1.] {
        let mut run = FlatRun::new(Setup::b600(), Tune::default(), 53., [1.; 4]).unwrap();
        hold(&mut run, 45, 0., 1., 0.);
        hold(&mut run, 17, sign, 1., 0.);
        hold(&mut run, 120, 0., 1., 0.);
        assert!(run.car().yaw * sign > 0.08);
        hold(&mut run, 16, -sign, 1., 0.);
        hold(&mut run, 120, 0., 1., 0.);
        let c = run.car();
        assert!(c.speed > 58. && c.side_speed.atan2(c.speed).abs() < 0.1);
    }
}

#[test]
fn drift_breaks_away_on_full_throttle_and_settles_on_lift() {
    let mut run = FlatRun::new(Setup::drift(), Tune::default(), 0., [0.; 4]).unwrap();
    hold(&mut run, 375, 0., 1., 0.);
    let c = run.car();
    assert!(c.wheels[2..].iter().all(|w| w.longitudinal_slip > 0.5));
    assert!((15.0..30.).contains(&c.yaw.to_degrees().abs()));
    hold(&mut run, 180, 0., 0., 0.);
    let c = run.car();
    assert!(c.speed > 8. && c.side_speed.atan2(c.speed).abs() < 0.1);
}

#[test]
fn authoring_and_tuning_use_the_specification_for_limits() {
    let car = Setup::stock();
    let mut custom = car;
    custom.braking_grip = 1.36;
    custom.validate().unwrap();
    assert!(custom.validate_tune(&car).is_err());
    custom.validate_tune(&custom).unwrap();
    let mut changed = car;
    changed.gravel_bite = 0.99;
    assert!(changed.validate_tune(&car).is_err());
    let fixed: [fn(&mut Setup, f32); 4] = [
        |s, v| s.engine_inertia_kg_m2 = v,
        |s, v| s.boost_share = v,
        |s, v| s.boost_time_s = v,
        |s, v| s.spin_scrub = v,
    ];
    for set in fixed {
        let mut spec = car;
        set(&mut spec, 0.1);
        spec.validate().unwrap();
        assert!(spec.validate_tune(&car).is_err());
        for invalid in [-0.01, 1.01, f32::NAN] {
            set(&mut spec, invalid);
            assert!(spec.validate().is_err());
        }
    }
    for invalid in [-0.01, 1.01, f32::NAN] {
        changed.gravel_bite = invalid;
        assert!(changed.validate().is_err());
        changed = car;
        changed.slide_assist = invalid;
        assert!(changed.validate().is_err());
        changed = car;
    }
}
