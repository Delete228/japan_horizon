// SPDX-License-Identifier: GPL-3.0-only
//! Drive from rest with ordinary inputs. The line is a reference, never a pose.
use model::{Input, STEP};
use simulation::{Base, Car, Pilot, Simulation, Track, akiba};

// Limit lateral acceleration in bends and propagate a 3 m/s² braking
// allowance back along the road. All descents use the same controller.
fn speed_plan(track: &Track, city: bool) -> Vec<f32> {
    let (cruise, lateral): (f32, f32) = if city { (12., 2.5) } else { (23., 5.) };
    let mut squared = vec![cruise * cruise; track.points.len()];
    // Cross the final station at walking pace so there is room to stop.
    *squared.last_mut().unwrap() = 2.0f32.powi(2);
    for (i, pair) in track.points.windows(2).enumerate().rev() {
        let ds = pair[1].distance - pair[0].distance;
        let (sin, cos) = (pair[1].yaw - pair[0].yaw).sin_cos();
        let curvature = sin.atan2(cos).abs() / ds;
        squared[i] = squared[i]
            .min(lateral / curvature.max(0.0001))
            .min(squared[i + 1] + 6. * ds);
    }
    squared.into_iter().map(f32::sqrt).collect()
}

fn drive_input(sim: &Simulation, speeds: &[f32]) -> Input {
    let c = &sim.car;
    if c.distance >= sim.track.length {
        return Input {
            brake: 1.,
            ..Input::default()
        };
    }
    let next = sim
        .track
        .points
        .partition_point(|p| p.distance < c.distance);
    // Look only a few meters ahead in the 7 m radius city turns. Aim from
    // the direction of travel and increase stick travel as speed rises.
    let aim = sim.track.sample(c.distance + 1. + c.speed * 0.5);
    let (dx, dz) = (aim.x - c.x, aim.z - c.z);
    let (sin, cos) = (c.yaw + c.side_speed.atan2(c.speed.max(1.))).sin_cos();
    let curvature = 2. * (cos * dx + sin * dz) / (dx * dx + dz * dz).max(9.);
    let angle = (sim.setup().wheelbase_m * curvature).atan();
    let stick = angle * (1.3 + 0.014 * c.speed * c.speed);
    Input {
        steer: stick.clamp(-1., 1.),
        ..sim.autopilot(speeds[next])
    }
}

fn check_city_wheels(c: &Car) {
    let plan = akiba::plan();
    let (sin, cos) = c.yaw.sin_cos();
    for wheel in 0..4 {
        let [right, forward] = c.hub_offset(wheel);
        let x = c.x + right * cos + forward * sin;
        let north = -c.z - right * sin + forward * cos;
        // Each authored street is a straight strip with increasing axes.
        let street = plan.roads.iter().any(|r| {
            let [u, v] = r.points[0];
            let [end_x, end_n] = *r.points.last().unwrap();
            (x - x.clamp(u, end_x)).hypot(north - north.clamp(v, end_n)) <= r.width * 0.5
        });
        let apron = plan
            .junctions
            .iter()
            .any(|&[u, v, radius]| (x - u).hypot(north - v) <= radius);
        assert!(
            street || apron,
            "wheel {wheel} at ({x}, {north}) off pavement at {} m",
            c.distance
        );
    }
}

fn drive(pilot: Pilot, hairpins: &[f32]) {
    let mut sim = Simulation::with_pilot(pilot);
    assert_eq!(sim.setup().base, Base::B600);
    assert_eq!((sim.car.distance, sim.car.speed), (0., 0.));
    let city = pilot == Pilot::Akihabara;
    let speeds = speed_plan(&sim.track, city);
    let mut peak = 0f32;
    let mut corners = Vec::new();
    let timeout = if city { 180. } else { 540. };
    for _ in 0..(timeout / STEP) as usize {
        let previous = sim.car;
        sim.tick(drive_input(&sim, &speeds));
        let c = &sim.car;
        let d = c.distance;
        assert_eq!(sim.contacts, 0, "{pilot:?} impact at {d} m");
        assert!(
            (0.0..0.5).contains(&(d - previous.distance)),
            "{pilot:?} progress jump at {d} m"
        );
        assert!(
            (c.x - previous.x).hypot(c.z - previous.z) < 0.5 && (c.y - previous.y).abs() < 0.1,
            "{pilot:?} pose jump at {d} m"
        );
        let p = sim.track.sample(d);
        let (sin, cos) = p.yaw.sin_cos();
        let offset = ((c.x - p.x) * cos + (c.z - p.z) * sin).abs();
        peak = peak.max(offset);
        assert!(offset < 1.5, "{pilot:?} missed line by {offset} m at {d} m");
        assert!(
            (c.y - p.y).abs() < 0.05,
            "{pilot:?} lost road height at {d} m"
        );
        if city {
            check_city_wheels(c);
        }
        if hairpins.get(corners.len()).is_some_and(|&mark| d >= mark) {
            corners.push(c.speed * 3.6);
        }
        if d >= sim.track.length && c.speed.hypot(c.side_speed) < 0.1 {
            assert_eq!(sim.laps, 0);
            assert_eq!(corners.len(), hairpins.len());
            assert!(
                (c.x - p.x).hypot(c.z - p.z) < 1.5,
                "{pilot:?} overran finish"
            );
            let elapsed = sim.ticks as f64 * STEP;
            println!("{pilot:?} B600  {d:.2} m in {elapsed:.1} s  max offset {peak:.2} m");
            if !city {
                println!("{pilot:?} hairpin midpoints {corners:.1?} km/h");
            }
            return;
        }
    }
    panic!("{pilot:?} did not finish, reached {} m", sim.car.distance);
}

#[test]
fn akihabara_out_and_back_over_manseibashi() {
    drive(Pilot::Akihabara, &[]);
}

#[test]
fn haruna_descent_with_both_hairpin_layouts() {
    drive(Pilot::HarunaA, &[2232., 2720., 3208.]);
    drive(Pilot::HarunaB, &[2276., 2848., 3292.]);
}

#[test]
fn haruna_b2_descent_with_variable_shoulders() {
    drive(Pilot::HarunaB2, &[1868., 2380., 2764.]);
}
