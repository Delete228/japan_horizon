// SPDX-License-Identifier: GPL-3.0-only
//! Open routes in horizontal meters. The station drive is a suggested line
//! through free-roam streets. The pass centerline also locates its guardrails.
use crate::{Pilot, Point, Track, akiba, wrap};

pub(crate) fn samples(pilot: Pilot) -> Vec<Point> {
    let original = include_str!("../../../docs/proposals/kanto/pass/centerline.csv");
    let (table, variant) = match pilot {
        Pilot::Akihabara => return station_drive(),
        Pilot::HarunaA => (original, Some("A")),
        Pilot::HarunaB => (original, Some("B")),
        Pilot::HarunaB2 | Pilot::HarunaB2Wide => (
            include_str!("../../../docs/proposals/kanto/pass/b2.csv"),
            None,
        ),
    };
    table
        .lines()
        .skip(1)
        .filter_map(|row| {
            let values = if let Some(variant) = variant {
                let (name, values) = row.split_once(',').expect("pass variant");
                if name != variant {
                    return None;
                }
                values
            } else {
                row
            };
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
                // The CSV includes the two 3.5 m lanes and paved shoulders.
                // Keep this field symmetric and account for gravel separately.
                half_width: match pilot {
                    Pilot::HarunaB2Wide => number() + (Pilot::WIDE_LANE_M - 3.5),
                    Pilot::HarunaB2 => number(),
                    _ => 4.,
                },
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

impl Pilot {
    pub const WIDE_LANE_M: f32 = 4.4;

    // Follow the old timber fence at 10.8 m on the flat part of the
    // terrace. Sample a smooth 24 m taper at the same 4 m knots as B2,
    // then interpolate linearly so the mesh and contact normals agree.
    pub(crate) fn apron(self, distance: f32) -> f32 {
        if self != Self::HarunaB2Wide {
            return 0.;
        }
        let run = 64. - (distance - Self::TAKANE_M).abs();
        if run <= 0. {
            return 0.;
        }
        let smooth = |u: f32| u * u * (3. - 2. * u);
        let knot = (run / 4.).min(6.);
        let a = knot.floor();
        let t = knot - a;
        4.9 * (smooth(a / 6.) + t * (smooth((a + 1.) / 6.) - smooth(a / 6.)))
    }
}

impl Track {
    /// Distance in meters to the contact face on a pass. Positive side
    /// points right looking downhill, even when the car is climbing.
    pub fn edge_width(&self, p: Point, side: f32) -> f32 {
        if side > 0.
            && let Some(kind) = self.pilot
        {
            p.half_width + kind.apron(p.distance)
        } else {
            p.half_width
        }
    }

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
            half_width: a.half_width + t * (b.half_width - a.half_width),
        }
    }

    // Differentiate the same interpolated edge used for the B2 mesh.
    // The right rail alone follows the apron. The center chord also moves
    // across the interpolated heading, in opposite senses for the two rails.
    pub(crate) fn b2_edge_slope(&self, p: Point, lateral: f32) -> f32 {
        if p.distance <= 0. || p.distance >= self.length {
            return 0.;
        }
        let i = self.points.partition_point(|a| a.distance <= p.distance);
        let (a, b) = (self.points[i - 1], self.points[i]);
        let (sin, cos) = p.yaw.sin_cos();
        let (dx, dz) = (b.x - a.x, b.z - a.z);
        let ahead = dx * sin - dz * cos - lateral * wrap(b.yaw - a.yaw);
        let across = dx * cos + dz * sin;
        (self.edge_width(b, lateral) - self.edge_width(a, lateral) + lateral.signum() * across)
            / ahead
    }

    pub(crate) fn project_pilot(&self, x: f32, z: f32, previous: f32) -> (Point, f32) {
        let mut point = self.sample_pilot(previous);
        // Stay on the current leg at crossings. A full search is only needed
        // after leaving the suggested drive or moving to a distant position.
        let squared = |p: &Point| (p.x - x).powi(2) + (p.z - z).powi(2);
        // At Takane the outer rail is 10.8 m away. Include the nose
        // and a tick of travel without broadening the city crossing test.
        let wide = self.pilot == Some(Pilot::HarunaB2Wide);
        let local_radius_squared = if wide { 15. * 15. } else { 7. * 7. };
        if squared(&point) > local_radius_squared {
            point = *self
                .points
                .iter()
                .min_by(|a, b| squared(a).total_cmp(&squared(b)))
                .unwrap();
        }
        // Follow the interpolated road normal. Using the nearest chord alone
        // would make a car beside the outer rail pause at every chord joint.
        for _ in 0..if wide { 8 } else { 5 } {
            let (s, c) = point.yaw.sin_cos();
            let advance = (x - point.x) * s - (z - point.z) * c;
            // Off the drive, stay at the nearest guide sample. A normal
            // projection beyond a tight city bend's radius can diverge.
            if advance.abs() < 0.00025 || squared(&point) > local_radius_squared {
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
        assert!((track.length - 666.85).abs() < 0.01);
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
        let (nearest, _) = track.project(224., -246., 0.);
        assert!(nearest.x > 40. && nearest.z < -100.);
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
        for kind in [Pilot::HarunaA, Pilot::HarunaB, Pilot::HarunaB2] {
            let track = Track::pilot(kind);
            for i in 0..=track.length as usize {
                let p = track.sample(i as f32);
                for lateral in [-p.half_width, p.half_width] {
                    let (s, c) = p.yaw.sin_cos();
                    let (q, offset) =
                        track.project(p.x + lateral * c, p.z + lateral * s, p.distance - 2.);
                    assert!((q.distance - p.distance).abs() < 0.002, "{p:?} to {q:?}");
                    assert!((offset - lateral).abs() < 0.002);
                }
            }
        }
    }

    #[test]
    fn widening_follows_the_surface_and_both_contact_normals() {
        let t = Track::pilot(Pilot::HarunaB2);
        assert_eq!(Pilot::HarunaB2.id(), "haruna-b2");
        let b = Track::pilot(Pilot::HarunaB);
        assert!(t.length < b.length && t.length > 5000.);
        let edge = |p: Point, s: f32| {
            [
                p.x + p.yaw.cos() * s * p.half_width,
                p.z + p.yaw.sin() * s * p.half_width,
            ]
        };
        for pair in t.points.windows(2) {
            let (a, b) = (pair[0], pair[1]);
            let p = t.sample((a.distance + b.distance) * 0.5);
            assert!((p.half_width - 0.5 * (a.half_width + b.half_width)).abs() < 0.00001);
            assert!((3.89..=5.01).contains(&p.half_width));
            assert!((b.half_width - a.half_width).abs() < 0.25);
            assert!(p.pitch.tan().abs() <= 0.101);
            assert!(wrap(b.yaw - a.yaw).abs() <= (b.distance - a.distance) / 24.);
            for side in [-1., 1.] {
                let [x, z] = edge(a, side);
                let [u, v] = edge(b, side);
                let slope = t.b2_edge_slope(p, p.half_width * side);
                let (s, c) = p.yaw.sin_cos();
                let dot = (side * c - slope * s) * (u - x) + (side * s + slope * c) * (v - z);
                assert!(dot.abs() < 0.003, "normal at {} m, dot {dot}", p.distance);
            }
        }
        assert!(t.points.iter().any(|p| p.half_width > 4.9));
        assert!(t.points.iter().any(|p| p.half_width < 4.));
    }
}

#[cfg(test)]
mod haruna_wide;
