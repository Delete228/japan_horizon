//! A flat practice district attached to the west side of the skidpad.
//! Roads are unions of swept discs. Junctions have no internal walls.
use std::f32::consts::PI;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum RoadKind {
    Mile,
    Electric,
    OldTown,
    Rural,
    Gravel,
}

#[derive(Clone, Copy, Debug)]
pub struct Road {
    pub a: [f32; 2],
    pub b: [f32; 2],
    pub half_width: f32,
    pub kind: RoadKind,
}

#[derive(Clone, Copy, Debug)]
pub struct Rail {
    pub a: [f32; 2],
    pub b: [f32; 2],
    pub kind: RoadKind,
}

#[derive(Clone, Debug)]
pub struct District {
    pub roads: Vec<Road>,
    pub rails: Vec<Rail>,
}

// The pad reaches x = -257.5 at its widest. Move all four wheels
// past its lip before switching entirely to the street contact solver.
pub(super) const JOIN: f32 = -261.;
const PAVING: f32 = -254.;
pub(super) const WIDTH: f32 = 12.5;

impl Road {
    fn offset(self, x: f32, z: f32) -> [f32; 2] {
        let [dx, dz] = [self.b[0] - self.a[0], self.b[1] - self.a[1]];
        let (u, v) = (x - self.a[0], z - self.a[1]);
        let t = ((u * dx + v * dz) / (dx * dx + dz * dz)).clamp(0., 1.);
        [u - t * dx, v - t * dz]
    }

    fn gap(self, x: f32, z: f32) -> f32 {
        let [u, v] = self.offset(x, z);
        (u * u + v * v).sqrt() - self.half_width
    }

    fn near(self, x: f32, z: f32, r: f32) -> bool {
        let d = self.half_width + r;
        x >= self.a[0].min(self.b[0]) - d
            && x <= self.a[0].max(self.b[0]) + d
            && z >= self.a[1].min(self.b[1]) - d
            && z <= self.a[1].max(self.b[1]) + d
    }
}

impl District {
    pub(crate) fn new() -> Self {
        use RoadKind::*;
        let mut roads = Vec::new();
        let mut add = |a, b, half_width, kind| {
            roads.push(Road {
                a,
                b,
                half_width,
                kind,
            })
        };
        add([-244., 0.], [-2350., 0.], WIDTH, Mile);
        add([-2349., 0.], [-2350., 0.], 35., Mile);
        for x in [-370., -550., -740., -930.] {
            add(
                [x, 0.],
                [x, -240.],
                8.,
                if x >= -550. { Electric } else { OldTown },
            );
        }
        add([-370., -120.], [-930., -120.], 8., Electric);
        add([-370., -240.], [-930., -240.], 8., OldTown);
        for x in [-370., -930.] {
            add([x, 0.], [x, 145.], 8., OldTown);
        }
        add([-370., 145.], [-930., 145.], 8., OldTown);

        // Interpolate the rural lanes through authored control points.
        for (nodes, width, kind) in [
            (
                &[
                    [-930., -240.],
                    [-1060., -252.],
                    [-1170., -340.],
                    [-1340., -330.],
                    [-1470., -170.],
                    [-1490., 0.],
                ][..],
                7.,
                Rural,
            ),
            (
                &[
                    [-550., 145.],
                    [-590., 360.],
                    [-740., 414.],
                    [-950., 430.],
                    [-1090., 320.],
                    [-1210., 358.],
                    [-1320., 280.],
                    [-1430., 212.],
                    [-1490., 0.],
                ][..],
                8.,
                Gravel,
            ),
        ] {
            for i in 0..nodes.len() - 1 {
                let mut prev = nodes[i];
                for j in 1..=12 {
                    let t = j as f32 / 12.;
                    let next = std::array::from_fn(|k| {
                        let a = nodes[i.saturating_sub(1)][k];
                        let b = nodes[i][k];
                        let c = nodes[i + 1][k];
                        let d = nodes[(i + 2).min(nodes.len() - 1)][k];
                        b + 0.5
                            * t
                            * (c - a
                                + t * (2. * a - 5. * b + 4. * c - d + t * (3. * (b - c) + d - a)))
                    });
                    add(prev, next, width, kind);
                    prev = next;
                }
            }
        }
        let mut world = Self {
            roads,
            rails: Vec::new(),
        };
        world.build_rails();
        world
    }

    /// Distance to the nearest district road. Negative on the driving surface.
    pub fn clearance(&self, x: f32, z: f32) -> f32 {
        self.roads
            .iter()
            .map(|r| r.gap(x, z))
            .fold(f32::INFINITY, f32::min)
    }

    // Generate visual rails once from the same signed distance used by contact.
    // Collapse long exposed runs. Clip openings to within 10 cm of the union.
    fn build_rails(&mut self) {
        for (index, &road) in self.roads.iter().enumerate() {
            let nearby: Vec<_> = self
                .roads
                .iter()
                .enumerate()
                .filter(|&(i, r)| {
                    let radius = road.half_width + r.half_width;
                    i != index
                        && (0..2).all(|k| {
                            road.a[k].min(road.b[k]) <= r.a[k].max(r.b[k]) + radius
                                && r.a[k].min(r.b[k]) <= road.a[k].max(road.b[k]) + radius
                        })
                })
                .collect();
            let mut line = |a: [f32; 2], b: [f32; 2]| {
                let len = (b[0] - a[0]).hypot(b[1] - a[1]);
                let n = (len / 0.16).ceil() as usize;
                let at = |i: f32| {
                    let t = i / n as f32;
                    [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]
                };
                let mut start = None;
                for i in 0..=n {
                    let [x, z] = at(i as f32 + 0.5);
                    let exposed = i < n
                        && x <= PAVING
                        && !nearby.iter().any(|&(j, r)| {
                            r.near(x, z, 0.01)
                                && r.gap(x, z) < if j < index { 0.001 } else { -0.001 }
                        });
                    if let Some(first) = start
                        && (!exposed || i - first >= 70)
                    {
                        self.rails.push(Rail {
                            a: at(first as f32),
                            b: at(i as f32),
                            kind: road.kind,
                        });
                        start = None;
                    }
                    if exposed && start.is_none() {
                        start = Some(i);
                    }
                }
            };
            let angle = (road.b[1] - road.a[1]).atan2(road.b[0] - road.a[0]);
            let w = road.half_width;
            let edge = |p: [f32; 2], t: f32| [p[0] + w * t.cos(), p[1] + w * t.sin()];
            let n = (w * PI / 1.5).ceil() as usize;
            for (center, other, theta) in [
                (road.b, road.a, angle - PI * 0.5),
                (road.a, road.b, angle + PI * 0.5),
            ] {
                line(edge(center, theta), edge(other, theta));
                for i in 0..n {
                    let at = |j: usize| edge(center, theta + PI * j as f32 / n as f32);
                    line(at(i), at(i + 1));
                }
            }
        }
    }
}

use super::{Car, Point, Simulation, collision};

impl RoadKind {
    pub const ALL: [Self; 5] = [
        Self::Mile,
        Self::Electric,
        Self::OldTown,
        Self::Gravel,
        Self::Rural,
    ];

    pub fn id(self) -> &'static str {
        match self {
            Self::Mile => "mile",
            Self::Electric => "electric",
            Self::OldTown => "oldtown",
            Self::Rural => "rural",
            Self::Gravel => "gravel",
        }
    }

    fn start(self, map: &District) -> [f32; 3] {
        match self {
            Self::Mile => [-310., 0., -PI / 2.],
            Self::Electric => [-398., -120., -PI / 2.],
            Self::OldTown => [-890., -240., PI / 2.],
            Self::Rural | Self::Gravel => {
                let road = map.roads.iter().filter(|r| r.kind == self).nth(3).unwrap();
                [
                    road.a[0],
                    road.a[1],
                    (road.b[0] - road.a[0]).atan2(road.a[1] - road.b[1]),
                ]
            }
        }
    }
}

impl Simulation {
    pub fn road_kind(&self) -> Option<RoadKind> {
        (self.car.x < JOIN).then(|| self.track.district.nearest(self.car.x, self.car.z).0.kind)
    }

    pub fn travel(&mut self, kind: RoadKind, speed: f32) {
        if !speed.is_finite() {
            return;
        }
        let [x, z, yaw] = kind.start(&self.track.district);
        self.restart_at(self.track.district_point(x, z, yaw), speed);
    }

    pub fn next_destination(&mut self) {
        let i = RoadKind::ALL
            .iter()
            .position(|&k| Some(k) == self.road_kind());
        self.travel(
            RoadKind::ALL[i.map_or(0, |i| (i + 1) % RoadKind::ALL.len())],
            0.,
        );
    }
}

impl super::Track {
    pub(super) fn district_point(&self, x: f32, z: f32, yaw: f32) -> Point {
        Point {
            x,
            y: 0.,
            z,
            yaw,
            pitch: 0.,
            distance: self.skidpad_distance(),
            half_width: self.district.nearest(x, z).0.half_width,
        }
    }
}

impl District {
    // Cheap bounding boxes reject remote streets. Keep junctions on the
    // surface with most clearance. Ties follow the authored road order.
    fn nearest(&self, x: f32, z: f32) -> (Road, f32) {
        let mut best = (self.roads[0], self.roads[0].gap(x, z));
        for &r in &self.roads {
            if r.near(x, z, 6.) {
                let d = r.gap(x, z);
                if d < best.1 {
                    best = (r, d);
                }
            }
        }
        if best.1 > 6. {
            // Even for a displaced car beyond the broad phase, always
            // return a finite distance and the actual nearest segment.
            for &road in &self.roads {
                let d = road.gap(x, z);
                if d < best.1 {
                    best = (road, d);
                }
            }
        }
        best
    }

    pub(super) fn resolve(&self, c: &mut Car, touching: &mut bool) -> bool {
        use collision::{CONTACT_MARGIN, Contact};
        let (_, gap) = self.nearest(c.x, c.z);
        if gap < -5. {
            *touching = false;
            return false;
        }
        let mut contacts = [Contact::default(); 10];
        let mut count = 0;
        let mut clearance = f32::INFINITY;
        let [half_track, nose] = c.hub_offset(1);
        let half_width = (half_track + 0.14).max(0.89);
        let front = (nose + c.radius_m()).max(2.1);
        let rear = (c.hub_offset(2)[1] - c.radius_m()).min(-2.1);
        let (sin, cos) = c.yaw.sin_cos();
        for along in [rear, rear * 0.5, 0., front * 0.5, front] {
            for across in [-half_width, half_width] {
                let x = c.x + along * sin + across * cos;
                let z = c.z - along * cos + across * sin;
                let (road, depth) = self.nearest(x, z);
                clearance = clearance.min(-depth);
                if depth < -CONTACT_MARGIN {
                    continue;
                }
                let [u, v] = road.offset(x, z);
                let len = road.half_width + depth;
                let f = (u * sin - v * cos) / len;
                let r = (u * cos + v * sin) / len;
                contacts[count] = Contact::new(c, along, across, f, r, depth);
                count += 1;
            }
        }
        collision::apply(c, &mut contacts[..count], clearance, touching)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{Base, Setup};
    use model::Input;

    #[test]
    fn roads_are_connected_and_have_no_rails_through_intersections() {
        let sim = Simulation::default();
        let d = &sim.track.district;
        let length: f32 = d
            .roads
            .iter()
            .map(|r| (r.b[0] - r.a[0]).hypot(r.b[1] - r.a[1]))
            .sum();
        println!(
            "district {length:.0} m, circuit {:.0} m, {} rail segments",
            sim.track.length,
            d.rails.len()
        );
        assert!((6000.0..8000.).contains(&length));
        let mut connected = vec![false; d.roads.len()];
        connected[0] = true;
        loop {
            let mut changed = false;
            for (i, r) in d.roads.iter().enumerate() {
                if !connected[i]
                    && d.roads.iter().enumerate().any(|(j, s)| {
                        connected[j] && [r.a, r.b].into_iter().any(|[x, z]| s.gap(x, z) < -3.)
                    })
                {
                    connected[i] = true;
                    changed = true;
                }
            }
            if !changed {
                break;
            }
        }
        assert!(connected.into_iter().all(|v| v));
        for rail in &d.rails {
            let [x, z] = [(rail.a[0] + rail.b[0]) * 0.5, (rail.a[1] + rail.b[1]) * 0.5];
            assert!(d.clearance(x, z).abs() < 0.15, "{rail:?}");
        }
    }

    #[test]
    fn direct_travel_vehicle_swap_and_reset_preserve_the_right_road() {
        let mut sim = Simulation::default();
        for kind in RoadKind::ALL {
            sim.next_destination();
            let c = sim.car;
            assert_eq!(sim.road_kind(), Some(kind));
            assert!(sim.track.district.clearance(c.x, c.z) < -5.);
            sim.select_vehicle(Base::B600);
            assert_eq!([sim.car.x, sim.car.z, sim.car.yaw], [c.x, c.z, c.yaw]);
            for _ in 0..180 {
                sim.tick(Input {
                    gas: 1.,
                    ..Default::default()
                });
            }
            assert_eq!(sim.contacts, 0);
        }
        sim.reset();
        assert_eq!(sim.road_kind(), None);
    }

    #[test]
    fn skidpad_exit_works_in_both_directions_without_free_laps() {
        for outward in [true, false] {
            let mut sim = Simulation::with_setup(Setup::b600()).unwrap();
            let (x, yaw) = if outward {
                (-220., -PI / 2.)
            } else {
                (-302., PI / 2.)
            };
            sim.restart_at(sim.track.district_point(x, 0., yaw), 22.);
            for _ in 0..360 {
                sim.tick(Input::default());
            }
            assert_eq!(sim.road_kind().is_some(), outward);
            assert_eq!((sim.contacts, sim.laps), (0, 0));
            assert!(sim.car.z.abs() < 0.01 && sim.car.speed > 14.);
        }
    }

    #[test]
    fn oblique_exit_can_scrape_either_lip_without_a_position_jump() {
        for side in [-1., 1.] {
            let mut sim = Simulation::with_setup(Setup::b600()).unwrap();
            let p = sim
                .track
                .district_point(-246., side * 9.95, -PI / 2. - side * 0.12);
            sim.restart_at(p, 24.);
            for _ in 0..180 {
                let prev = sim.car;
                sim.tick(Input::default());
                assert!((prev.x - sim.car.x).hypot(prev.z - sim.car.z) < 0.23);
            }
            assert!(
                sim.car.x < -275. && sim.car.z.abs() < WIDTH,
                "x={} z={} speed={} count={}",
                sim.car.x,
                sim.car.z,
                sim.car.speed,
                sim.contacts
            );
            assert_eq!(sim.contacts, 1);
        }
    }

    #[test]
    fn gravel_reduces_tyre_grip_without_changing_tune() {
        let mut sim = Simulation::with_setup(Setup::b600()).unwrap();
        let mut stop = |kind| {
            sim.travel(kind, 16.);
            let (x, z) = (sim.car.x, sim.car.z);
            for _ in 0..450 {
                sim.tick(Input {
                    brake: 1.,
                    ..Default::default()
                });
                if sim.car.speed < 0.1 {
                    break;
                }
            }
            assert_eq!(sim.contacts, 0);
            assert!(sim.car.speed.abs() < 0.1);
            assert_eq!(sim.tune.grip, 1.);
            (sim.car.x - x).hypot(sim.car.z - z)
        };
        let asphalt = stop(RoadKind::Mile);
        let gravel = stop(RoadKind::Gravel);
        println!("braking from 57.6 km/h asphalt {asphalt:.2} m gravel {gravel:.2} m");
        assert!(gravel > 1.2 * asphalt);
    }

    #[test]
    fn perimeter_holds_at_speed_and_mile_runoff_has_room() {
        for brake in [false, true] {
            let mut sim = Simulation::with_setup(Setup::supercar()).unwrap();
            sim.travel(RoadKind::Mile, 0.);
            for _ in 0..4200 {
                let stopping = brake && sim.car.x <= -1919.;
                sim.tick(if stopping {
                    Input {
                        brake: 1.,
                        ..Default::default()
                    }
                } else {
                    Input {
                        gas: 1.,
                        ..Default::default()
                    }
                });
                assert!(sim.track.district.clearance(sim.car.x, sim.car.z) < 0.);
                if stopping && sim.car.speed < 0.1 {
                    break;
                }
            }
            assert_eq!(sim.contacts == 0, brake);
            assert!(sim.car.x < -2100.);
        }
    }
}
