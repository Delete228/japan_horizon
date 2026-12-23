// SPDX-License-Identifier: GPL-3.0-only
//! Check both directions through the northern blocks and around Yodobashi.
use model::{Input, STEP};
use simulation::{Base, Car, Pilot, Simulation, akiba};

type Position = [f32; 2]; // east, north

// Follow the left side in both directions. Zero-radius waypoints change
// the lane offset on a straight. The four turns use tangent quarter circles.
fn north_corners(clockwise: bool) -> [(Position, f32); 8] {
    if clockwise {
        [
            // This left turn goes from the outer lane into a 7 m street.
            ([-5.25, 106.7], 6.),
            ([-53.75, 106.7], 11.),
            ([-53.75, 553.75], 11.),
            ([2.25, 553.75], 12.),
            ([2.25, 510.], 0.),
            ([6.5, 450.], 0.),
            ([6.5, 184.], 0.),
            ([5.25, 160.], 0.),
        ]
    } else {
        [
            ([-5.25, 160.], 0.),
            ([-6.5, 184.], 0.),
            ([-6.5, 550.25], 7.),
            ([-50.25, 550.25], 7.),
            ([-50.25, 109.75], 7.),
            ([1.75, 109.75], 11.),
            ([1.75, 80.], 0.),
            ([5.25, 25.], 0.),
        ]
    }
}

fn route<const N: usize>(
    mut start: Position,
    corners: [(Position, f32); N],
    finish: Position,
) -> Vec<(Position, f32)> {
    let mut path = Vec::new();
    let direction = |[x, n]: Position, [u, v]: Position| {
        let length = (u - x).hypot(v - n);
        [(u - x) / length, (v - n) / length]
    };
    for (i, (corner, r)) in corners.into_iter().chain([(finish, 0.)]).enumerate() {
        let a = direction(start, corner);
        let entry: Position = std::array::from_fn(|k| corner[k] - r * a[k]);
        let steps = (entry[0] - start[0]).hypot(entry[1] - start[1]).ceil() as usize;
        for j in 0..steps {
            let t = j as f32 / steps as f32;
            let p = std::array::from_fn(|k| start[k] + (entry[k] - start[k]) * t);
            path.push((p, 12_f32));
        }
        start = corner;
        if r > 0. {
            let b = direction(corner, corners.get(i + 1).map_or(finish, |p| p.0));
            let steps = (r * std::f32::consts::FRAC_PI_2).ceil() as usize;
            for j in 0..steps {
                let (s, c) = (std::f32::consts::FRAC_PI_2 * j as f32 / steps as f32).sin_cos();
                let p = std::array::from_fn(|k| entry[k] + r * (s * a[k] + (1. - c) * b[k]));
                path.push((p, 4.5));
            }
            start = std::array::from_fn(|k| corner[k] + r * b[k]);
        }
    }
    path.push((finish, 2.));
    // Leave 3 m/s² for braking as in the short station comparison.
    for i in (0..path.len() - 1).rev() {
        let ([x, n], speed) = path[i + 1];
        let ([u, v], target) = &mut path[i];
        *target = target.min((speed * speed + 6. * (x - *u).hypot(n - *v)).sqrt());
    }
    path
}

fn check_wheels(car: &Car) {
    let plan = akiba::plan();
    let (s, c) = car.yaw.sin_cos();
    for wheel in 0..4 {
        let [right, forward] = car.hub_offset(wheel);
        let x = car.x + c * right + s * forward;
        let n = -car.z - s * right + c * forward;
        let paved = plan.roads.iter().any(|r| r.contains([x, n]))
            || plan
                .junctions
                .iter()
                .any(|&[a, b, r]| (x - a).hypot(n - b) <= r);
        assert!(paved, "wheel {wheel} outside the pavement at E{x}, N{n}");
    }
}

fn drive(mut sim: Simulation, path: &[(Position, f32)], name: &str, clockwise: bool) {
    assert_eq!(sim.setup().base, Base::B600);
    check_wheels(&sim.car);
    let mut index = 0;
    let mut length = 0.;
    for _ in 0..(210. / STEP) as usize {
        let car = sim.car;
        let gap = |i: usize| (path[i].0[0] - car.x).hypot(path[i].0[1] + car.z);
        while index + 1 < path.len() && gap(index + 1) < gap(index) {
            index += 1;
        }
        assert!(
            gap(index) < 1.5,
            "missed {:?} on {name} clockwise={clockwise}",
            path[index].0
        );
        let input = if index + 1 == path.len() {
            if car.speed.hypot(car.side_speed) < 0.1 {
                break;
            }
            Input {
                brake: 1.,
                ..Input::default()
            }
        } else {
            let [x, n] = path[(index + 4).min(path.len() - 1)].0;
            let (dx, dz) = (x - car.x, -n - car.z);
            let (s, c) = car.yaw.sin_cos();
            let curvature = 2. * (dx * c + dz * s) / (dx * dx + dz * dz).max(1.);
            let steer = (sim.setup().wheelbase_m * curvature).atan()
                * (1.3 + 0.014 * car.speed * car.speed);
            Input {
                steer: steer.clamp(-1., 1.),
                ..sim.autopilot(path[index].1)
            }
        };
        sim.tick(input);
        let step = (sim.car.x - car.x).hypot(sim.car.z - car.z);
        assert!(step < 0.5, "pose jump near {:?}", path[index].0);
        length += step;
        assert_eq!(sim.contacts, 0, "impact near {:?}", path[index].0);
        check_wheels(&sim.car);
    }
    assert_eq!(index + 1, path.len(), "stalled near {:?}", path[index].0);
    assert!(sim.car.speed.hypot(sim.car.side_speed) < 0.1);
    let elapsed = sim.ticks as f64 * STEP;
    println!("{name} clockwise={clockwise} B600 {length:.1} m in {elapsed:.1} s");
}

fn check_turns(east: [f32; 2], north: f32) {
    for x in east {
        assert!(
            akiba::plan()
                .junctions
                .iter()
                .any(|&[e, n, _]| e == x && n == north),
            "missing turn at E{x}, N{north}"
        );
    }
}

#[test]
fn northern_blocks_and_west_return_in_both_directions() {
    check_turns([0., -52.], 552.);
    for clockwise in [false, true] {
        let sim = Simulation::with_pilot(Pilot::Akihabara);
        assert_eq!([sim.car.x, -sim.car.z, sim.car.speed], [-5.25, -65., 0.]);
        let path = route([-5.25, -65.], north_corners(clockwise), [5.25, -65.]);
        drive(sim, &path, "North loop", clockwise);
    }
}

// Start off the station guide, stationary and facing north. From the first
// tick onward all travel, including the drop-off turns, uses player inputs.
fn yodobashi_start(east: f32) -> Simulation {
    let mut sim = Simulation::with_pilot(Pilot::Akihabara);
    sim.car.x = east;
    sim.car.y = akiba::ground(74.);
    sim.car.z = -74.;
    sim.car.yaw = 0.;
    sim
}

#[test]
fn yodobashi_from_jr_and_showa_in_both_directions() {
    check_turns([224., 307.], 246.);
    for clockwise in [false, true] {
        let (start, turns, finish) = if clockwise {
            (222., [([222., 248.], 11.), ([308.75, 248.], 11.)], 308.75)
        } else {
            (305.25, [([305.25, 244.5], 7.), ([225.5, 244.5], 6.)], 225.5)
        };
        let path = route([start, 74.], turns, [finish, 74.]);
        drive(yodobashi_start(start), &path, "Yodobashi", clockwise);
    }
}

#[test]
fn yodobashi_drop_off_around_the_island_and_back_to_jr() {
    check_turns([202., 224.], 165.);
    check_turns([202., 224.], 225.);
    // Stay in the northbound lane of the 8 m approach. Follow the center
    // of the service lane around the raised boarding island.
    let turns = [
        ([222., 165.], 8.),
        ([202., 165.], 7.5),
        ([202., 225.], 7.5),
        ([222., 225.], 8.),
    ];
    let path = route([222., 74.], turns, [222., 246.]);
    drive(yodobashi_start(222.), &path, "Yodobashi drop-off", false);
}

#[test]
fn east_along_radio_kaikan_then_south_beside_namco() {
    let mut sim = Simulation::with_pilot(Pilot::Akihabara);
    sim.car.x = 80.;
    sim.car.y = akiba::ground(109.);
    sim.car.z = -109.;
    sim.car.yaw = std::f32::consts::FRAC_PI_2;
    let path = route([80., 109.], [([130.4, 109.], 6.5)], [130.4, 47.]);
    drive(sim, &path, "Namco southbound", true);
}

#[test]
fn angled_river_street_passes_the_station_lane_and_both_rows_of_piers() {
    for eastbound in [true, false] {
        let mut sim = Simulation::with_pilot(Pilot::Akihabara);
        let offset = if eastbound { 2. } else { -2. };
        let mut turns = [
            ([42., 34. + offset], 0.),
            ([68., 36. + offset], 0.),
            ([129.5, 40. + offset], 0.),
            ([224., 46. + offset], 0.),
            ([307., 51. + offset], 0.),
        ];
        let (mut start, mut end) = ([13., 34. + offset], [323., 52.28 + offset]);
        if !eastbound {
            turns.reverse();
            std::mem::swap(&mut start, &mut end);
        }
        sim.car.x = start[0];
        sim.car.y = 0.;
        sim.car.z = -start[1];
        sim.car.yaw = if eastbound {
            std::f32::consts::FRAC_PI_2
        } else {
            -std::f32::consts::FRAC_PI_2
        };
        drive(sim, &route(start, turns, end), "River street", eastbound);
    }
}
