// SPDX-License-Identifier: GPL-3.0-only
//! Drive from rest with ordinary inputs. The line is a reference, never a pose.
use model::{Input, STEP};
use simulation::{Base, Car, Pilot, Simulation, Track, akiba};

// Limit lateral acceleration in bends and propagate a 3 m/s² braking
// allowance back along the road. All descents use the same controller.
fn speed_plan(track: &Track, city: bool, uphill: bool) -> Vec<f32> {
    let (cruise, lateral): (f32, f32) = if city { (12., 2.5) } else { (23., 5.) };
    let mut squared = vec![cruise * cruise; track.points.len()];
    // Cross the final station at walking pace so there is room to stop.
    let last = squared.len() - 1;
    squared[if uphill { 0 } else { last }] = 2.0f32.powi(2);
    for i in (0..last).rev() {
        let (i, next) = if uphill {
            (last - i, last - i - 1)
        } else {
            (i, i + 1)
        };
        let pair = &track.points[i.min(next)..=i.max(next)];
        let ds = pair[1].distance - pair[0].distance;
        let (sin, cos) = (pair[1].yaw - pair[0].yaw).sin_cos();
        let curvature = sin.atan2(cos).abs() / ds;
        squared[i] = squared[i]
            .min(lateral / curvature.max(0.0001))
            .min(squared[next] + 6. * ds);
    }
    squared.into_iter().map(f32::sqrt).collect()
}

fn drive_input(sim: &Simulation, speeds: &[f32], uphill: bool) -> Input {
    let c = &sim.car;
    if (uphill && c.distance <= 0.) || (!uphill && c.distance >= sim.track.length) {
        return Input {
            brake: 1.,
            ..Input::default()
        };
    }
    let points = &sim.track.points;
    let next = if uphill {
        points
            .partition_point(|p| p.distance <= c.distance)
            .saturating_sub(1)
    } else {
        points.partition_point(|p| p.distance < c.distance)
    };
    // Look only a few meters ahead in the 7 m radius city turns. Aim from
    // the direction of travel and increase stick travel as speed rises.
    let lookahead = 1. + c.speed * 0.5;
    let aim = sim
        .track
        .sample(c.distance + if uphill { -lookahead } else { lookahead });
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
        let street = plan.roads.iter().any(|r| r.contains([x, north]));
        let apron = plan
            .junctions
            .iter()
            .any(|&[u, v, radius]| (x - u).hypot(north - v) <= radius);
        let bay = plan.loading_bay;
        let inside_bay = bay.iter().enumerate().all(|(i, &[u, v])| {
            let [a, b] = bay[(i + 1) % bay.len()];
            (a - u) * (north - v) >= (b - v) * (x - u)
        });
        assert!(
            street || apron || inside_bay,
            "wheel {wheel} at ({x}, {north}) off pavement at {} m",
            c.distance
        );
    }
}

fn drive(pilot: Pilot, hairpins: &[f32]) {
    drive_direction(pilot, hairpins, false);
}

fn drive_direction(pilot: Pilot, hairpins: &[f32], uphill: bool) {
    let mut sim = Simulation::with_pilot(pilot);
    assert_eq!(sim.setup().base, Base::B600);
    assert_eq!((sim.car.distance, sim.car.speed), (0., 0.));
    let city = pilot == Pilot::Akihabara;
    if uphill {
        let end = sim.track.sample(sim.track.length);
        sim.jump_to([end.x, end.z]);
    }
    let speeds = speed_plan(&sim.track, city, uphill);
    let length = sim.track.length;
    let progress = |d: f32| if uphill { length - d } else { d };
    let mut peak = 0f32;
    let mut corners = Vec::new();
    let timeout = if city { 180. } else { 540. };
    for _ in 0..(timeout / STEP) as usize {
        let previous = sim.car;
        sim.tick(drive_input(&sim, &speeds, uphill));
        let c = &sim.car;
        let d = c.distance;
        assert_eq!(sim.contacts, 0, "{pilot:?} impact at {d} m");
        assert!(
            (0.0..0.5).contains(&(progress(d) - progress(previous.distance))),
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
        if hairpins
            .get(corners.len())
            .is_some_and(|&mark| progress(d) >= progress(mark))
        {
            corners.push(c.speed * 3.6);
        }
        if progress(d) >= length && c.speed.hypot(c.side_speed) < 0.1 {
            assert_eq!(sim.laps, 0);
            assert_eq!(corners.len(), hairpins.len());
            assert!(
                (c.x - p.x).hypot(c.z - p.z) < 1.5,
                "{pilot:?} overran finish by {} m",
                (c.x - p.x).hypot(c.z - p.z)
            );
            let elapsed = sim.ticks as f64 * STEP;
            let direction = if uphill { "uphill" } else { "forward" };
            println!(
                "{pilot:?} B600 {direction}  {length:.2} m in {elapsed:.1} s  max offset {peak:.2} m"
            );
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
    drive(Pilot::HarunaB2Wide, &[1868., 2380., 2764.]);
}

#[test]
fn haruna_b_and_b2_climb_back_to_the_start() {
    drive_direction(Pilot::HarunaB, &[3292., 2848., 2276.], true);
    drive_direction(Pilot::HarunaB2, &[2764., 2380., 1868.], true);
    drive_direction(Pilot::HarunaB2Wide, &[2764., 2380., 1868.], true);
}

// Short free-roam detours use the production input path but do not change
// distance on the original station guide. Corners are quarter circles with
// an 8 m radius. A driver can enter a bend from the left side of each road.
fn city_detour(corners: &[[f32; 2]]) {
    let mut path = vec![];
    let mut start = corners[0];
    let unit = |a: [f32; 2], b: [f32; 2]| {
        let (x, y) = (b[0] - a[0], b[1] - a[1]);
        let d = x.hypot(y);
        [x / d, y / d]
    };
    let straight = |path: &mut Vec<[f32; 2]>, a: [f32; 2], b: [f32; 2]| {
        let length = (b[0] - a[0]).hypot(b[1] - a[1]).ceil() as usize;
        for i in 0..length {
            let t = i as f32 / length as f32;
            path.push([a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]);
        }
    };
    for p in corners.windows(3) {
        let a = unit(p[0], p[1]);
        let b = unit(p[1], p[2]);
        let entry = std::array::from_fn(|i| p[1][i] - 8. * a[i]);
        straight(&mut path, start, entry);
        for j in 0..13 {
            let (s, c) = (std::f32::consts::FRAC_PI_2 * j as f32 / 13.).sin_cos();
            path.push(std::array::from_fn(|i| {
                entry[i] + 8. * (a[i] * s + b[i] * (1. - c))
            }));
        }
        start = std::array::from_fn(|i| p[1][i] + 8. * b[i]);
    }
    straight(&mut path, start, *corners.last().unwrap());
    follow_city_path(&path, false);
}

fn follow_city_path(path: &[[f32; 2]], stop: bool) {
    let mut sim = Simulation::with_pilot(Pilot::Akihabara);
    let [x, n] = path[0];
    sim.jump_to([x, -n]);
    let mut index = 0;
    // Allow for acceleration and cornering on top of the free-flow travel time.
    const SPEED: f32 = 4.5;
    let length: f32 = path
        .windows(2)
        .map(|p| (p[1][0] - p[0][0]).hypot(p[1][1] - p[0][1]))
        .sum();
    let timeout = f64::from(length / SPEED + 15.);
    for _ in 0..(timeout / STEP) as usize {
        let car = &sim.car;
        let gap = |i: usize| (path[i][0] - car.x).hypot(path[i][1] + car.z);
        while index + 1 < path.len() && gap(index + 1) < gap(index) {
            index += 1;
        }
        if index + 4 >= path.len() {
            if stop {
                for _ in 0..240 {
                    sim.tick(Input {
                        brake: 1.,
                        ..Input::default()
                    });
                    check_city_wheels(&sim.car);
                    if sim.car.speed.hypot(sim.car.side_speed) < 0.1 {
                        break;
                    }
                }
                let c = &sim.car;
                assert!(c.speed.hypot(c.side_speed) < 0.1);
                assert!(
                    (68.0..=77.).contains(&c.x) && (103.7..=104.3).contains(&-c.z),
                    "stopped at {}, {}",
                    c.x,
                    -c.z
                );
                assert_eq!(sim.contacts, 0);
            }
            return;
        }
        let [x, n] = path[index + 4];
        let (s, c) = car.yaw.sin_cos();
        let (dx, dz) = (x - car.x, -n - car.z);
        let curve = 2. * (dx * c + dz * s) / (dx * dx + dz * dz).max(1.);
        let steer =
            (sim.setup().wheelbase_m * curve).atan() * (1.3 + 0.014 * car.speed * car.speed);
        sim.tick(Input {
            steer: steer.clamp(-1., 1.),
            ..sim.autopilot(SPEED)
        });
        assert_eq!(sim.contacts, 0, "impact near {:?}", path[index]);
        check_city_wheels(&sim.car);
    }
    panic!("detour stopped near {:?}", path[index]);
}

#[test]
fn pass_kaikan_and_follow_namco_to_the_southern_crossing() {
    city_detour(&[[17., 109.], [130.4, 109.], [130.4, 43.]]);
}

#[test]
fn drive_past_the_station_turn_east_then_south_under_showa() {
    city_detour(&[[222., 100.], [222., 248.], [308.75, 248.], [308.75, 74.]]);
}

#[test]
fn pull_into_the_bay_in_front_of_kaikan_and_stop() {
    let path: Vec<_> = (29..=75)
        .map(|x| {
            let t = ((x as f32 - 58.) / 13.).clamp(0., 1.);
            [x as f32, 108. - 4. * t * t * (3. - 2. * t)]
        })
        .collect();
    follow_city_path(&path, true);
}
