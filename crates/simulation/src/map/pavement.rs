// SPDX-License-Identifier: GPL-3.0-only
//! Physical faces share their vertices with the rendered road. Build the owner
//! graph once, then query without allocations in the fixed step.
use super::{BakedMap, Car, MapIndex, Point, STEP, Tree};

/// A short curb is mountable. A free edge of a separated deck cannot drop
/// onto (or scoop the vehicle up from) the ground through a missing approach.
const LIP: f32 = 0.15;

/// Game XYZ in meters. Kinds 0–3 are pavement, raised road, tunnel and loose
/// pavement. Higher kinds are visual only, even when their projection covers a road.
#[derive(Clone, Copy, Debug)]
pub struct MapTriangle {
    pub points: [[f32; 3]; 3],
    pub owner: u32,
    pub kind: u32,
}

#[derive(Clone, Copy)]
struct Hit {
    owner: u32,
    kind: u32,
    y: f32,
    slope: [f32; 2],
}

impl MapTriangle {
    pub(crate) fn twice_area(&self) -> f64 {
        let [[x, _, z], [a, _, b], [c, _, d]] = self.points.map(|p| p.map(f64::from));
        (a - x) * (d - z) - (b - z) * (c - x)
    }

    /// Offsets from each closest edge point in the game plane, and height there.
    fn edge_samples(&self, x: f32, z: f32) -> impl Iterator<Item = [f32; 3]> + '_ {
        (0..3).map(move |i| {
            let a = self.points[i];
            let b = self.points[(i + 1) % 3];
            let (u, v) = (b[0] - a[0], b[2] - a[2]);
            let along = (((x - a[0]) * u + (z - a[2]) * v) / (u * u + v * v)).clamp(0., 1.);
            [
                x - a[0] - along * u,
                a[1] + along * (b[1] - a[1]),
                z - a[2] - along * v,
            ]
        })
    }

    /// Use f64 for the differences and products. On long thin junction faces,
    /// f32 cancellation could miss a shared diagonal with both triangles.
    fn project(&self, x: f32, z: f32) -> Option<Hit> {
        let [a, b, c] = self.points.map(|p| p.map(f64::from));
        let u = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
        let v = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
        let (dx, dz) = (f64::from(x) - a[0], f64::from(z) - a[2]);
        let det = u[0] * v[2] - u[2] * v[0];
        let r = (dx * v[2] - dz * v[0]) / det;
        let s = (u[0] * dz - u[2] * dx) / det;
        if !(r >= -1e-9 && s >= -1e-9 && r + s <= 1. + 1e-9) {
            return None;
        }
        Some(Hit {
            owner: self.owner,
            kind: self.kind,
            y: (a[1] + r * u[1] + s * v[1]) as f32,
            slope: [
                ((u[1] * v[2] - v[1] * u[2]) / det) as f32,
                ((u[0] * v[1] - u[1] * v[0]) / det) as f32,
            ],
        })
    }
}

#[derive(Clone, Debug, Default)]
pub(super) struct Pavement {
    faces: Tree,
    // Pairs of pavement owners that meet at one or more shared vertices.
    joins: Vec<(u32, u32)>,
}

impl MapIndex {
    pub(crate) fn index_triangles(
        &mut self,
        triangles: &[MapTriangle],
    ) -> Result<(), &'static str> {
        if triangles.is_empty() {
            return Ok(());
        }
        let tops = || triangles.iter().enumerate().filter(|(_, t)| t.kind <= 3);
        let bounds = |t: &MapTriangle| {
            let [[x, _, z], [a, _, b], [c, _, d]] = t.points;
            [
                x.min(a).min(c),
                z.min(b).min(d),
                x.max(a).max(c),
                z.max(b).max(d),
            ]
        };
        let joins = {
            // Bound both local query work and total overlap before building
            // the tree. A file of coincident kilometer-wide faces can fit the
            // byte budget yet force a full scan at every wheel, every step.
            const SIDE: usize = 1025; // 8 m cells, inclusive -4096 through +4096
            let mut counts = vec![0u16; SIDE * SIDE];
            let mut references = 0;
            let mut keys = Vec::with_capacity(tops().count() * 3);
            for (_, t) in tops() {
                let [w, n, e, s] = bounds(t).map(|v| ((v / 8.).floor() + 512.) as usize);
                if e >= SIDE || s >= SIDE {
                    return Err("Triangle outside district limits");
                }
                references += (e + 1 - w) * (s + 1 - n);
                if references > 1 << 24 {
                    return Err("Excessive pavement coverage");
                }
                for j in n..=s {
                    for count in &mut counts[j * SIDE + w..=j * SIDE + e] {
                        *count += 1;
                        if *count > 1024 {
                            return Err("Excessive pavement density");
                        }
                    }
                }
                for p in t.points {
                    keys.push((p.map(|v| (v * 1000.).round() as i32), t.owner));
                }
            }
            keys.sort_unstable();
            keys.dedup();
            let mut joins = Vec::new();
            // A shared endpoint on the same level is enough for T junctions
            // where the two mouths subdivide the shared edge differently.
            for ports in keys.chunk_by(|a, b| a.0 == b.0) {
                if ports.len() > 32 || joins.len() + ports.len() * (ports.len() - 1) / 2 > 1 << 23 {
                    return Err("Excessive pavement junction fan");
                }
                for (i, &(_, from)) in ports.iter().enumerate() {
                    joins.extend(ports[i + 1..].iter().map(|&(_, to)| (from, to)));
                }
            }
            joins.sort_unstable();
            joins.dedup();
            joins
        };
        let faces = Tree::new(tops().map(|(id, t)| (id, bounds(t))));
        self.pavement = Pavement { faces, joins };
        Ok(())
    }
}

impl Pavement {
    fn connected(&self, from: Option<u32>, to: u32) -> bool {
        let Some(owner) = from else { return true };
        owner == to
            || self
                .joins
                .binary_search(&(owner.min(to), owner.max(to)))
                .is_ok()
    }
}

impl BakedMap {
    /// Pavement owner, height and [dy/dx, dy/dz] on the chosen face. Pass the
    /// last owner during motion or None for a fresh placement. The old level
    /// must remain reachable even where several decks project to the same XZ.
    pub fn support_at(
        &self,
        x: f32,
        y: f32,
        z: f32,
        previous: Option<u32>,
    ) -> Option<(u32, f32, [f32; 2])> {
        self.pavement_hit(x, y, z, previous)
            .map(|hit| (hit.owner, hit.y, hit.slope))
    }

    /// A wheel or bumper can already be on the outgoing arm while the center
    /// is still on the incoming one. Require a nearby, same-level connector
    /// that joins both owners. Bound the extra search on crowded interchanges.
    fn through_connector(&self, from: Option<u32>, to: u32, x: f32, y: f32, z: f32) -> bool {
        const REACH: f32 = 3.;
        let pavement = &self.index.pavement;
        pavement.faces.near(x, z, REACH).take(64).any(|id| {
            let middle = &self.triangles[id];
            Some(middle.owner) != from
                && middle.owner != to
                && middle
                    .edge_samples(x, z)
                    .any(|[dx, h, dz]| dx * dx + dz * dz <= REACH * REACH && (h - y).abs() <= STEP)
                && pavement.connected(from, middle.owner)
                && pavement.connected(Some(middle.owner), to)
        })
    }

    pub(super) fn exit_tolerance(&self, last: Point, owner: Option<u32>) -> f32 {
        if owner.is_some()
            && self
                .pavement_hit(last.x, last.y, last.z, owner)
                .is_some_and(|h| matches!(h.kind, 1 | 2))
        {
            LIP
        } else {
            STEP
        }
    }

    fn pavement_hit(&self, x: f32, y: f32, z: f32, previous: Option<u32>) -> Option<Hit> {
        let pavement = &self.index.pavement;
        let mut chosen = None;
        let mut best = (true, f32::INFINITY, u32::MAX, usize::MAX);
        for id in pavement.faces.near(x, z, 0.) {
            let Some(hit) = self.triangles[id].project(x, z) else {
                continue;
            };
            let delta = (hit.y - y).abs();
            let rank = (previous != Some(hit.owner), delta, hit.owner, id);
            let reach = if previous.is_none() && matches!(hit.kind, 1 | 2) {
                LIP
            } else {
                STEP
            };
            if delta <= reach
                && rank < best
                && (pavement.connected(previous, hit.owner)
                    || self.through_connector(previous, hit.owner, x, y, z))
            {
                chosen = Some(hit);
                best = rank;
            }
        }
        chosen
    }

    fn tire_contacts(&self, car: &Car, owner: Option<u32>, y: f32) -> [Option<Hit>; 4] {
        let (s, k) = car.yaw.sin_cos();
        std::array::from_fn(|i| {
            let [right, along] = car.hub_offset(i);
            self.pavement_hit(
                car.x + along * s + right * k,
                y,
                car.z - along * k + right * s,
                owner,
            )
        })
    }

    pub(super) fn pavement_grip(&self, car: &Car) -> [f32; 4] {
        self.tire_contacts(car, car.support, car.y).map(|hit| {
            if hit.is_some_and(|h| h.kind != 3) {
                0.
            } else {
                1.
            }
        })
    }

    /// Exact support under the center. Average the two axle slopes and the two
    /// side slopes so the attitude changes over the wheelbase at a grade break.
    pub(super) fn pavement_ground(&self, car: &Car) -> (Point, Option<u32>) {
        let (x, z) = (car.x, car.z);
        let (owner, y, dx, dz) = if let Some(hit) = self.pavement_hit(x, car.y, z, car.support) {
            let contacts = self.tire_contacts(car, Some(hit.owner), hit.y);
            let [dx, dz] = if let [Some(fl), Some(fr), Some(rl), Some(rr)] = contacts {
                let [track, nose] = car.hub_offset(1);
                let base = nose - car.hub_offset(3)[1];
                let along = ((fl.y - rl.y) + (fr.y - rr.y)) / (2. * base);
                let right = ((fr.y - fl.y) + (rr.y - rl.y)) / (4. * track);
                let (s, k) = car.yaw.sin_cos();
                [along * s + right * k, -along * k + right * s]
            } else {
                hit.slope
            };
            (Some(hit.owner), hit.y, dx, dz)
        } else {
            let h = |x, z| self.terrain.height(x, z);
            (
                None,
                h(x, z),
                h(x + 0.5, z) - h(x - 0.5, z),
                h(x, z + 0.5) - h(x, z - 0.5),
            )
        };
        (
            Point {
                x,
                y,
                z,
                yaw: dx.atan2(-dz),
                pitch: dx.hypot(dz).atan(),
                distance: 0.,
                // District telemetry uses a positive width as the on-road flag.
                // Contact at a junction uses the actual boundary below.
                half_width: if owner.is_some() { 1. } else { 0. },
            },
            owner,
        )
    }

    /// Signed contact response at a body corner beyond the covered deck.
    /// Interior diagonals can never push on the car. The closest point outside
    /// a union of triangles lies on one of the exterior edges.
    pub(super) fn pavement_edge(&self, car: &Car, x: f32, z: f32) -> Option<(f32, f32, f32)> {
        let previous = car.support?;
        if self.pavement_hit(x, car.y, z, car.support).is_some() {
            return None;
        }
        let pavement = &self.index.pavement;
        let mut best = 4.;
        let mut correction = None;
        for id in pavement.faces.near(x, z, best) {
            let t = &self.triangles[id];
            if !pavement.connected(Some(previous), t.owner) {
                continue;
            }
            for [dx, y, dz] in t.edge_samples(x, z) {
                if (y - car.y).abs() > STEP {
                    continue;
                }
                let depth = dx.hypot(dz);
                if depth < best {
                    if depth < 1e-5 {
                        return None;
                    }
                    best = depth;
                    correction = Some((depth, dx / depth, dz / depth));
                }
            }
        }
        correction
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{Base, Simulation, Span, Terrain};
    use model::Input;
    use std::sync::Arc;

    fn road(owner: u32, kind: u32, start: [f32; 2], end: [f32; 2]) -> [MapTriangle; 2] {
        let at = |x, [z, y]: [f32; 2]| [x, y, z];
        let a = at(-4., start);
        let b = at(4., start);
        let c = at(-4., end);
        let d = at(4., end);
        [[a, b, d], [a, d, c]].map(|points| MapTriangle {
            owner,
            kind,
            points,
        })
    }

    fn map(spawn: [f32; 3], triangles: Vec<MapTriangle>) -> BakedMap {
        let [x, y, z] = spawn;
        let spawn = Point {
            x,
            y,
            z,
            yaw: 0.,
            pitch: 0.,
            distance: 0.,
            half_width: 4.,
        };
        let terrain = Terrain {
            x: -96.,
            z: -96.,
            step: 32.,
            cols: 7,
            rows: 7,
            heights: vec![0.; 49],
        };
        // Deliberately inaccurate duplicate minimap cues must have no effect.
        let cue = Span {
            a: [0., y + 0.34, 90.],
            b: [0., y + 0.34, -90.],
            half_width: 18.,
            kind: 0,
        };
        BakedMap::with_triangles(spawn, vec![cue, cue], vec![], terrain, triangles)
    }

    fn run(map: BakedMap, speed: f32) -> Simulation {
        let mut sim = Simulation::with_setup(Base::B600.setup()).unwrap();
        sim.set_world(Some(Arc::new(map)));
        sim.teleport(0., speed);
        sim
    }

    #[test]
    fn crossing_selects_the_same_level_for_contact_grip_and_recovery() {
        let mut triangles = road(1, 3, [90., 0.], [-90., 0.]).to_vec();
        triangles.extend(road(2, 1, [90., 6.], [-90., 6.]));
        triangles.extend(road(3, 4, [90., 0.], [-90., 0.]));
        triangles.extend(road(4, 19, [90., 6.], [-90., 6.]));
        for (height, owner, loose) in [(0., 1, 1.), (6., 2, 0.)] {
            let mut sim = run(map([0., height, 30.], triangles.clone()), 25.);
            for _ in 0..270 {
                assert_eq!(sim.car.support, Some(owner));
                assert_eq!(sim.wheel_surfaces(), [loose; 4]);
                assert_eq!(sim.car.y, height);
                sim.tick(Input::default());
            }
            assert!(sim.car.z < -15.);
            assert_eq!(sim.contacts, 0);
            sim.select_vehicle(Base::Rally);
            assert_eq!(sim.car.support, Some(owner));
            sim.reset();
            assert_eq!(sim.car.support, Some(owner));
            sim.set_world(None);
            assert_eq!(sim.car.support, None);
        }
    }

    #[test]
    fn restrict_unconnected_overlapping_levels_even_within_step_height() {
        let mut triangles = road(7, 2, [90., -0.4], [-90., -0.4]).to_vec();
        triangles.extend(road(11, 1, [90., 0.], [-90., 0.]));
        let map = map([0., 0., 0.], triangles);
        assert_eq!(map.support_at(0., 0., 0., Some(7)).unwrap().0, 7);
        assert_eq!(map.support_at(0., -0.4, 0., Some(11)).unwrap().0, 11);
        assert!(map.support_at(0., 0., 0., Some(19)).is_none());
        assert!(map.support_at(0., 2., 0., Some(11)).is_none());
    }

    #[test]
    fn query_exact_sloped_face_and_smooth_vehicle_attitude_over_join() {
        let mut triangles = road(12, 1, [40., 4.], [0., 4.]).to_vec();
        triangles.extend(road(13, 1, [0., 4.], [-80., 12.]));
        let map = map([0., 4., 0.], triangles);
        let (owner, y, [dx, dz]) = map.support_at(0., 4., -0.5, Some(12)).unwrap();
        assert_eq!(owner, 13);
        assert!((y - 4.05).abs() < 1e-6 && dx.abs() < 1e-6 && (dz + 0.1).abs() < 1e-6);
        let mut sim = run(map, 22.);
        assert!((0.03..0.07).contains(&sim.ground().pitch));
        for _ in 0..220 {
            let prior = sim.ground();
            sim.tick(Input::default());
            let point = sim.ground();
            assert!((point.pitch - prior.pitch).abs() < 0.01);
            assert!((point.y - (4. - 0.1 * sim.car.z)).abs() < 1e-5);
        }
        assert_eq!(sim.car.support, Some(13));
        assert!(sim.car.z < -20.);
        assert_eq!(sim.contacts, 0);
    }

    #[test]
    fn climb_shallow_split_at_all_speeds_matches_continuous_control() {
        for speed in [8., 28., 60.] {
            let mut split = road(1, 1, [90., 3.5], [0., 8.]).to_vec();
            split.extend(road(2, 1, [0., 8.], [-90., 12.5]));
            let mut sim = run(map([0., 7.5, 10.], split), speed);
            let mut control = run(
                map(
                    [0., 7.5, 10.],
                    road(1, 1, [90., 3.5], [-90., 12.5]).to_vec(),
                ),
                speed,
            );
            for _ in 0..(2400. / speed) as usize {
                sim.tick(Input::default());
                control.tick(Input::default());
                assert!((sim.car.y - control.car.y).abs() < 1e-5);
                assert!((sim.car.pitch - control.car.pitch).abs() < 1e-5);
                assert!((sim.car.speed - control.car.speed).abs() < 1e-4);
                assert_eq!(sim.contacts, 0);
            }
            assert_eq!(sim.car.support, Some(2));
        }
    }

    #[test]
    fn short_junction_under_the_body_keeps_all_tires_on_the_deck() {
        let mut faces = road(12, 1, [80., 5.], [0., 5.]).to_vec();
        faces.extend(road(13, 1, [0., 5.], [-0.12, 5.]));
        faces.extend(road(14, 1, [-0.12, 5.], [-80., 5.]));
        let mut sim = run(map([0., 5., 10.], faces), 55.);
        for _ in 0..80 {
            sim.tick(Input::default());
            assert_eq!(sim.wheel_surfaces(), [0.; 4]);
            assert_eq!(sim.car.y, 5.);
            assert_eq!(sim.contacts, 0);
        }
        assert_eq!(sim.car.support, Some(14));
    }

    #[test]
    fn low_bridge_end_never_drops_to_the_ground_or_lifts_the_car_from_below() {
        let mut faces = road(11, 1, [90., 0.55], [0., 0.55]).to_vec();
        faces.extend(road(13, 3, [90., 0.], [-90., 0.]));
        let mut sim = run(map([0., 0.55, 10.], faces), 18.);
        assert_eq!(sim.car.support, Some(11));
        for _ in 0..150 {
            sim.tick(Input::default());
            assert_eq!(sim.car.support, Some(11));
        }
        assert_eq!(sim.contacts, 1);
        assert!(sim.car.z >= 2.);
        let empty_under = map(
            [0., 0., 0.],
            road(11, 1, [90., 0.55], [-90., 0.55]).to_vec(),
        );
        assert!(empty_under.support_at(0., 0., 1., None).is_none());
    }

    #[test]
    fn changing_car_on_a_seam_preserves_the_incoming_owner() {
        let mut faces = road(17, 1, [90., 4.], [0., 4.]).to_vec();
        faces.extend(road(3, 1, [0., 4.], [-90., 4.]));
        let mut sim = run(map([0., 4., 4.], faces), 0.);
        sim.car.z = 0.;
        assert_eq!(sim.car.support, Some(17));
        sim.select_vehicle(Base::Rally);
        assert_eq!(sim.car.support, Some(17));
        sim.reset();
        assert_eq!(sim.car.z, 4.);
    }

    #[test]
    fn free_exit_at_grade_and_collision_at_a_high_edge() {
        for height in [0., 6.] {
            let mut data = map(
                [0., height, 0.],
                road(4, 1, [70., height], [-70., height]).to_vec(),
            );
            data.spawn.yaw = std::f32::consts::FRAC_PI_2;
            let mut sim = run(data, 36.);
            for _ in 0..120 {
                sim.tick(Input::default());
                assert_eq!(sim.car.y, height);
            }
            if height == 0. {
                assert!(sim.car.x > 20.);
                assert_eq!(sim.contacts, 0);
                assert_eq!(sim.car.support, None);
                assert_eq!(sim.wheel_surfaces(), [1.; 4]);
            } else {
                assert!((1.8..2.).contains(&sim.car.x));
                assert_eq!(sim.contacts, 1);
                assert_eq!(sim.car.support, Some(4));
            }
        }
    }
}
