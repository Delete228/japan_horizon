// SPDX-License-Identifier: GPL-3.0-only
use super::*;
use crate::{Base, Simulation, collision};

fn edge(track: &Track, p: Point, side: f32) -> [f32; 2] {
    let d = side * track.edge_width(p, side);
    [p.x + p.yaw.cos() * d, p.z + p.yaw.sin() * d]
}

#[test]
fn same_route_and_shoulders_with_one_right_hand_opening() {
    let base = Track::pilot(Pilot::HarunaB2);
    let wide = Track::pilot(Pilot::HarunaB2Wide);
    let old = Track::pilot(Pilot::HarunaB);
    assert_eq!(wide.length, 6204.);
    assert_eq!(wide.points.len(), base.points.len());
    for (&p, &q) in wide.points.iter().zip(&base.points) {
        assert_eq!(
            [p.distance, p.x, p.y, p.z, p.yaw, p.pitch],
            [q.distance, q.x, q.y, q.z, q.yaw, q.pitch]
        );
        assert!((p.half_width - q.half_width - 0.90).abs() < 1e-6);
        assert_eq!(wide.edge_width(p, -1.), p.half_width);
        if (3388.0..=3516.0).contains(&p.distance) {
            let matched = old.sample(p.distance + 528.);
            assert!((matched.yaw - p.yaw).abs() < 0.00001);
            assert_eq!(old.edge_width(matched, 1.), 4.);
        }
        let open = p.distance > 3388. && p.distance < 3516.;
        assert_eq!(wide.edge_width(p, 1.) > p.half_width, open);
        assert_eq!(base.edge_width(q, 1.), q.half_width);
    }
    assert!((wide.edge_width(wide.sample(Pilot::TAKANE_M), 1.) - 10.8).abs() < 1e-5);
    for pair in wide.points.windows(2) {
        let (a, b) = (pair[0], pair[1]);
        let p = wide.sample(a.distance + 2.);
        for side in [-1., 1.] {
            let [x, z] = edge(&wide, a, side);
            let [u, v] = edge(&wide, b, side);
            let slope = wide.b2_edge_slope(p, side * wide.edge_width(p, side));
            let (s, c) = p.yaw.sin_cos();
            assert!(slope.abs() < 0.32);
            assert!((u - x) * s - (v - z) * c > 3.);
            let dot = (side * c - slope * s) * (u - x) + (side * s + slope * c) * (v - z);
            assert!(dot.abs() < 0.003, "{} {side} {dot}", p.distance);
        }
    }
}

#[test]
fn project_both_rails_through_every_bend_and_beyond_seven_meters() {
    let track = Track::pilot(Pilot::HarunaB2Wide);
    for i in 0..=track.length as usize * 4 {
        let p = track.sample(i as f32 * 0.25);
        for side in [-1., 1.] {
            let [x, z] = edge(&track, p, side);
            for previous in [p.distance - 2., p.distance + 2.] {
                let (q, offset) = track.project(x, z, previous);
                assert!((q.distance - p.distance).abs() < 0.002, "{p:?} to {q:?}");
                assert!((offset - side * track.edge_width(p, side)).abs() < 0.002);
            }
            if (3388.0..=3516.0).contains(&p.distance) {
                let (q, _) = track.project(x, z, 0.);
                assert!((q.distance - p.distance).abs() < 0.002);
            }
        }
    }
}

#[test]
fn outer_rail_catches_both_bodies_through_both_tapers() {
    let mut sim = Simulation::with_pilot(Pilot::HarunaB2Wide);
    for base in [Base::B600, Base::Suv] {
        sim.select_vehicle(base);
        for i in 3386..=3518 {
            let p = sim.track.sample(i as f32);
            let (s, c) = p.yaw.sin_cos();
            for side in [-1., 1.] {
                for direction in [-1., 1.] {
                    let mut car = sim.car;
                    let offset =
                        side * (sim.track.edge_width(p, side) - car.body_bounds()[2] + 0.04);
                    car.x = p.x + c * offset;
                    car.z = p.z + s * offset;
                    car.yaw = p.yaw
                        + if direction > 0. {
                            0.
                        } else {
                            std::f32::consts::PI
                        };
                    car.side_speed = direction * side * 2.;
                    let (_, hit) = collision::resolve(&mut car, &sim.track, p.distance, &mut false);
                    assert!(hit, "{i} {base:?} {direction} {side}");
                }
            }
        }
    }
}
