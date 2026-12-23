// SPDX-License-Identifier: GPL-3.0-only
//! Drive into Takane, hold the car off the asphalt and merge back into the
//! left lane. The driving line supplies targets only, never a moving pose.
use model::Input;
use simulation::{Base, Pilot, Point, Simulation};

const BAY: f32 = Pilot::TAKANE_M;
const PARK: f32 = 8.35;

fn at(p: Point, r: f32) -> [f32; 2] {
    [p.x + p.yaw.cos() * r, p.z + p.yaw.sin() * r]
}

fn lateral(p: Point, sim: &Simulation) -> f32 {
    (sim.car.x - p.x) * p.yaw.cos() + (sim.car.z - p.z) * p.yaw.sin()
}

#[test]
fn haruna_wide_landmarks_and_navigation_keep_the_order_of_the_descent() {
    let mut sim = Simulation::with_pilot(Pilot::HarunaB2Wide);
    assert_eq!(sim.track.pilot.unwrap().id(), "haruna-b2-wide");
    let start = sim.track.sample(0.);
    let end = sim.track.sample(sim.track.length);
    sim.navigate(Some([end.x, end.z]));
    assert_eq!(sim.atlas.route.len(), sim.track.points.len());
    assert!(sim.atlas.distance > sim.track.length);
    for expected in [592., 1682., 2082., 2542., BAY, 5422.] {
        sim.next_destination();
        assert_eq!(sim.car.distance, expected);
    }
    sim.jump_to([end.x, end.z]);
    assert!((sim.car.yaw - end.yaw).cos() < -0.999);
    sim.navigate(Some([start.x, start.z]));
    assert_eq!(sim.atlas.route.len(), sim.track.points.len());
    let target = sim.track.sample(BAY);
    for source in [start, end] {
        sim.jump_to([source.x, source.z]);
        sim.navigate(Some(at(target, PARK)));
        assert_eq!(sim.atlas.target, Some([target.x, target.z]));
        assert!((sim.atlas.distance - (source.distance - BAY).abs()).abs() < 20.);
    }
}

// A slow approach from either direction. Relative distance increases in
// the direction of travel and is zero at the midpoint of the lookout.
fn park_and_leave(base: Base, dir: f32) {
    let mut sim = Simulation::with_pilot(Pilot::HarunaB2Wide);
    let lane = -dir * Pilot::WIDE_LANE_M * 0.5;
    let start = sim.track.sample(BAY - 100. * dir);
    sim.teleport(start.distance, 0.);
    [sim.car.x, sim.car.z] = at(start, lane);
    if dir < 0. {
        sim.car.yaw += std::f32::consts::PI;
    }
    sim.select_vehicle(base);
    let mut held = 0;
    let mut stopped_at = None;
    let mut max_step = 0_f32;
    let mut min_clear = f32::INFINITY;
    for _ in 0..9000 {
        let d = sim.car.distance;
        let progress = (d - BAY) * dir;
        let mut input = if progress >= -1. && held < 360 {
            Input {
                brake: 1.,
                handbrake: 1.,
                ..Input::default()
            }
        } else {
            let look = 5. + sim.car.speed * 0.5;
            let aim = sim.track.sample(d + look * dir);
            let t = ((62. - (progress + look).abs()) / 48.).clamp(0., 1.);
            let r = lane + (PARK - lane) * t * t * (3. - 2. * t);
            let [x, z] = at(aim, r);
            let (dx, dz) = (x - sim.car.x, z - sim.car.z);
            let (s, c) = sim.car.yaw.sin_cos();
            let curvature = 2. * (c * dx + s * dz) / (dx * dx + dz * dz).max(4.);
            let stick = (sim.setup().wheelbase_m * curvature).atan() * 1.55;
            Input {
                steer: stick.clamp(-1., 1.),
                ..sim.autopilot(6.)
            }
        };
        if progress < -1. && progress > -20. {
            let target = (-progress * 1.8).sqrt();
            let controls = sim.autopilot(target);
            input.gas = controls.gas;
            input.brake = controls.brake;
        }
        sim.tick(input);
        assert_eq!(sim.contacts, 0, "{base:?} {dir} {d}");
        let step = (sim.car.distance - d).abs();
        max_step = max_step.max(step);
        assert!(step < 0.085, "station jumped at {d} by {step}");
        let p = sim.track.sample(sim.car.distance);
        assert!((sim.car.y - p.y).abs() < 0.001);
        let r = lateral(p, &sim);
        let [rear, nose, half] = sim.car.body_bounds();
        let angle = sim.car.yaw - p.yaw;
        let extent = angle.cos().abs() * half + angle.sin().abs() * nose.max(-rear);
        if held < 360 && progress >= -1. && sim.car.speed.hypot(sim.car.side_speed) < 0.05 {
            let stop = *stopped_at.get_or_insert(sim.car.distance);
            assert!((stop - BAY).abs() < 3. && (sim.car.distance - stop).abs() < 0.12);
            let gap = r - extent - p.half_width;
            min_clear = min_clear.min(gap);
            assert!(
                gap > 0.6 && r + extent < sim.track.edge_width(p, 1.) - 0.6,
                "{base:?} {dir} {r} {extent}"
            );
            assert_eq!(sim.track.district.wheel_surfaces(&sim.car), [1.; 4]);
            held += 1;
        }
        if progress > 90. {
            assert_eq!(held, 360);
            assert!((r - lane).abs() < 0.35, "{base:?} {dir} {r}");
            assert_eq!(sim.track.district.wheel_surfaces(&sim.car), [0.; 4]);
            println!(
                "{base:?} direction {dir} stopped at {:.2} m, min asphalt clearance {min_clear:.2} m, peak step {max_step:.3} m, rejoined at {r:.2} m, {} contacts",
                stopped_at.unwrap(),
                sim.contacts
            );
            return;
        }
    }
    panic!(
        "{base:?} {dir} timed out at {} m, hold {held}",
        sim.car.distance
    );
}

#[test]
fn haruna_wide_park_and_rejoin_in_both_directions() {
    for base in [Base::B600, Base::Suv] {
        for dir in [1., -1.] {
            park_and_leave(base, dir);
        }
    }
}

#[test]
fn haruna_wide_gravel_stays_off_the_opposite_shoulder_and_through_lanes() {
    let mut sim = Simulation::with_pilot(Pilot::HarunaB2Wide);
    sim.select_vehicle(Base::Suv);
    for i in 3380..=3524 {
        let p = sim.track.sample(i as f32);
        sim.teleport(p.distance, 0.);
        let limit = p.half_width - sim.car.body_bounds()[2] - 0.1;
        for r in [-limit, -2.2, 2.2, 4.4] {
            [sim.car.x, sim.car.z] = at(p, r);
            assert_eq!(
                sim.track.district.wheel_surfaces(&sim.car),
                [0.; 4],
                "{i} m at {r}"
            );
        }
    }
}

// Shift the same braking schedule toward the second apex. Steer from
// the B2 left lane and replay its exact inputs on Wide, starting in the
// corresponding lane. After first contact the two paths can diverge.
#[test]
fn haruna_wide_second_hairpin_still_rewards_braking() {
    for delay in [0., 50., 60.] {
        let mut runs = [Pilot::HarunaB2, Pilot::HarunaB2Wide].map(Simulation::with_pilot);
        for (sim, offset) in runs.iter_mut().zip([-1.75, -2.2]) {
            sim.teleport(2222., 80. / 3.6);
            [sim.car.x, sim.car.z] = at(sim.track.sample(2222.), offset);
        }
        let mut entry = [0.; 2];
        for _ in 0..3000 {
            let sim = &runs[0];
            let c = &sim.car;
            let aim = sim.track.sample(c.distance + 1. + c.speed * 0.5);
            let [x, z] = at(aim, -1.75);
            let (dx, dz) = (x - c.x, z - c.z);
            let (s, co) = (c.yaw + c.side_speed.atan2(c.speed.max(1.))).sin_cos();
            let curvature = 2. * (co * dx + s * dz) / (dx * dx + dz * dz).max(9.);
            let stick =
                (sim.setup().wheelbase_m * curvature).atan() * (1.3 + 0.014 * c.speed * c.speed);
            // v² = v_corner² + 2 a d, with a 3 m/s² braking allowance.
            let target = (110. + (2332. + delay - c.distance).max(0.) * 6.)
                .sqrt()
                .min(80. / 3.6);
            let input = Input {
                steer: stick.clamp(-1., 1.),
                ..sim.autopilot(target)
            };
            for (i, run) in runs.iter_mut().enumerate() {
                run.tick(input);
                if run.car.distance >= 2332. && entry[i] == 0. {
                    entry[i] = run.car.speed * 3.6;
                }
            }
            if runs[0].car.distance > 2432. || runs.iter().all(|sim| sim.contacts > 0) {
                break;
            }
        }
        let impacts = runs.each_ref().map(|sim| sim.contacts);
        println!("B2 vs Wide, delayed {delay} m, entry {entry:.1?} km/h, impacts {impacts:?}");
        assert!(
            runs.iter()
                .all(|sim| sim.car.distance > 2430. || sim.contacts > 0)
        );
        if delay == 0. {
            assert_eq!(impacts, [0, 0]);
        } else if delay == 60. {
            assert!(impacts.iter().all(|hits| *hits > 0));
        }
    }
}
