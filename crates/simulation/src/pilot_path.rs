// SPDX-License-Identifier: GPL-3.0-only
//! Open routes in horizontal meters. The station drive is a suggested line
//! through free-roam streets. The pass centerline also locates its guardrails.
use crate::{Pilot, Point, Track, akiba, wrap};

pub(crate) fn samples(pilot: Pilot) -> Vec<Point> {
    let variant = match pilot {
        Pilot::Akihabara => return station_drive(),
        Pilot::HarunaA => "A",
        Pilot::HarunaB => "B",
    };
    include_str!("../../../docs/proposals/kanto/pass/centerline.csv")
        .lines()
        .skip(1)
        .filter_map(|row| {
            let (name, values) = row.split_once(',').expect("pass variant");
            if name != variant {
                return None;
            }
            let mut values = values.split(',');
            let mut number = || {
                values
                    .next()
                    .expect("pass column")
                    .parse::<f32>()
                    .expect("numeric pass sample")
            };
            Some(Point {
                distance: number(),
                x: number(),
                z: -number(),
                y: number(),
                pitch: (number() * 0.01).atan(),
                // The drawing measures heading counterclockwise from east.
                yaw: wrap((90. - number()).to_radians()),
                half_width: 4.,
            })
        })
        .collect()
}

fn station_drive() -> Vec<Point> {
    let line = &akiba::plan().drive;
    let mut distance = 0.;
    let mut points = Vec::with_capacity(line.len());
    for (i, &[x, north]) in line.iter().enumerate() {
        let [ax, an] = line[i.saturating_sub(1)];
        let [bx, bn] = line[(i + 1).min(line.len() - 1)];
        distance += (x - ax).hypot(north - an);
        let run = (bx - ax).hypot(bn - an);
        points.push(Point {
            distance,
            x,
            y: akiba::ground(north),
            z: -north,
            yaw: (bx - ax).atan2(bn - an),
            pitch: (akiba::ground(bn) - akiba::ground(an)).atan2(run),
            // Clearance checked along the guide, independent of street edges.
            half_width: 1.25,
        });
    }
    points
}

impl Track {
    pub(crate) fn sample_pilot(&self, distance: f32) -> Point {
        let distance = distance.clamp(0., self.length);
        let i = self.points.partition_point(|p| p.distance < distance);
        if i == 0 || self.points[i].distance == distance {
            return self.points[i];
        }
        let a = self.points[i - 1];
        let b = self.points[i];
        let t = (distance - a.distance) / (b.distance - a.distance);
        Point {
            x: a.x + t * (b.x - a.x),
            y: a.y + t * (b.y - a.y),
            z: a.z + t * (b.z - a.z),
            yaw: wrap(a.yaw + t * wrap(b.yaw - a.yaw)),
            pitch: a.pitch + t * (b.pitch - a.pitch),
            distance,
            half_width: a.half_width,
        }
    }

    pub(crate) fn project_pilot(&self, x: f32, z: f32, previous: f32) -> (Point, f32) {
        let mut point = self.sample_pilot(previous);
        // Stay on the current leg at crossings. A full search is only needed
        // after leaving the suggested drive or moving to a distant position.
        let squared = |p: &Point| (p.x - x).powi(2) + (p.z - z).powi(2);
        const LOCAL_RADIUS_SQUARED: f32 = 7. * 7.;
        if squared(&point) > LOCAL_RADIUS_SQUARED {
            point = *self
                .points
                .iter()
                .min_by(|a, b| squared(a).total_cmp(&squared(b)))
                .unwrap();
        }
        // Follow the interpolated road normal. Using the nearest chord alone
        // would make a car beside the outer rail pause at every chord joint.
        for _ in 0..5 {
            let (s, c) = point.yaw.sin_cos();
            let advance = (x - point.x) * s - (z - point.z) * c;
            // Off the drive, stay at the nearest guide sample. A normal
            // projection beyond a tight city bend's radius can diverge.
            if advance.abs() < 0.00025 || squared(&point) > LOCAL_RADIUS_SQUARED {
                break;
            }
            point = self.sample_pilot(point.distance + advance);
        }
        let (s, c) = point.yaw.sin_cos();
        (point, (x - point.x) * c + (z - point.z) * s)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn station_approach_keeps_both_bridge_lanes_and_crossing_legs_distinct() {
        let track = Track::pilot(Pilot::Akihabara);
        assert!((track.length - 718.85).abs() < 0.01);
        let start = track.sample(-1.);
        let end = track.sample(track.length + 1.);
        assert_eq!([start.x, start.z, start.y], [-5.25, 65., 1.25]);
        assert_eq!([end.x, end.z, end.y], [5.25, 65., 1.25]);
        assert!(track.sample(46.).pitch < -0.04);
        assert!(track.sample(track.length - 46.).pitch > 0.04);
        let north = track.project(-5.25, -110., 174.).0;
        let east = track.project(-5.25, -110., 417.).0;
        assert!((north.distance - 175.).abs() < 0.001);
        assert!(east.distance > 400. && east.distance < 420.);
        assert!(north.yaw.abs() < 0.001 && east.yaw.sin() > 0.999);

        // A detour on the east side must not project back onto the bridge.
        let (nearest, _) = track.project(202., -192., 0.);
        assert!(nearest.x > 60. && nearest.z < -100.);
    }

    #[test]
    fn both_passes_share_grade_and_stations_but_turn_differently() {
        let a = Track::pilot(Pilot::HarunaA);
        let b = Track::pilot(Pilot::HarunaB);
        assert_eq!([a.length, b.length], [6732.; 2]);
        assert_eq!([a.points.len(), b.points.len()], [1684; 2]);
        for (p, q) in a.points.iter().zip(&b.points) {
            assert_eq!([p.distance, p.y, p.pitch], [q.distance, q.y, q.pitch]);
            assert!(p.pitch < 0. && p.pitch.tan() >= -0.101);
        }
        assert!(a.sample(2848.).yaw.sin() > 0.999);
        assert!(b.sample(2848.).yaw.abs() < 0.001);
        assert_eq!(b.sample(-5.).distance, 0.);
        assert_eq!(b.sample(7000.).distance, b.length);
        assert!((b.sample(0.).y - b.sample(b.length).y - 406.61).abs() < 0.01);
    }

    #[test]
    fn both_rails_project_back_to_the_same_station_in_every_bend() {
        for kind in [Pilot::HarunaA, Pilot::HarunaB] {
            let track = Track::pilot(kind);
            for i in 0..=6732 {
                let p = track.sample(i as f32);
                for lateral in [-4., 4.] {
                    let (s, c) = p.yaw.sin_cos();
                    let (q, offset) =
                        track.project(p.x + lateral * c, p.z + lateral * s, p.distance - 2.);
                    assert!((q.distance - p.distance).abs() < 0.002, "{p:?} to {q:?}");
                    assert!((offset - lateral).abs() < 0.002);
                }
            }
        }
    }
}
