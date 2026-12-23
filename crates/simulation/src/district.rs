//! A rolling practice district attached to the west side of the skidpad.
//! Roads are unions of swept discs and rectangular pads. Junctions have no internal walls.
use std::f32::consts::PI;
mod alleys;
mod bay;
mod coast;
mod index;
mod lots;
mod ridge;
mod scenery;
pub use scenery::{Impact, Prop};
mod terrain;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum RoadKind {
    Mile,
    Electric,
    OldTown,
    Rural,
    Gravel,
    Hill,
    Proving,
    Arcade,
    Temple,
    Harbor,
    Fields,
    Trail,
    Pass,
    Summit,
    Beach,
}

#[derive(Clone, Copy, Debug)]
enum Shape {
    Lane,
    Flyover,
    Pad { loose: bool },
}

#[derive(Clone, Copy, Debug)]
pub struct Road {
    pub a: [f32; 2],
    pub b: [f32; 2],
    pub half_width: f32,
    pub kind: RoadKind,
    shape: Shape,
}

#[derive(Clone, Copy, Debug)]
pub struct Rail {
    pub flyover: bool,
    pub a: [f32; 2],
    pub b: [f32; 2],
    pub kind: RoadKind,
}

#[derive(Clone, Debug)]
pub struct District {
    pub(crate) index: index::Index,
    pub roads: Vec<Road>,
    pub rails: Vec<Rail>,
    pub fences: Vec<Rail>,
    pub plots: Vec<Plot>,
    pub posts: Vec<[f32; 2]>,
    pub props: Vec<Prop>,
    pub(crate) walls: Vec<crate::pilot::Wall>,
    pub(crate) fixtures: Vec<[f32; 4]>,
}

/// Oriented footprint in meters. The facade normal points toward the street.
#[derive(Clone, Copy, Debug)]
pub struct Plot {
    pub centre: [f32; 2],
    pub facing: [f32; 2],
    pub width: f32,
    pub id: usize,
    pub kind: RoadKind,
}

const WEST: f32 = -980.;
const EAST: f32 = -322.;
const NORTH: f32 = -295.;
const SOUTH: f32 = 185.;

// Flat, clear ground south of the measured mile. Both pads share a test axis.
const ASPHALT_X: f32 = -1930.;
const GRAVEL_X: f32 = -2610.;
const PAD_Z: f32 = 400.;
const HALF_PAD: f32 = 250.;

// The pad reaches x = -257.5 at its widest. Move all four wheels
// past its lip before switching entirely to the street contact solver.
pub(super) const JOIN: f32 = -261.;
const PAVING: f32 = -254.;
pub(super) const WIDTH: f32 = 12.5;

impl Road {
    pub fn is_flyover(self) -> bool {
        matches!(self.shape, Shape::Flyover)
    }
    // Ignore the transverse street at the other level, but keep all four
    // ramp joins and the intersections at the two ends of the viaduct.
    fn separated(self, other: Self) -> bool {
        self.is_flyover() != other.is_flyover()
            && self.a[1] == District::CROSSING_Z
            && self.b[1] == District::CROSSING_Z
    }

    /// A rectangular surface with flat ends at a and b, ordered north to south.
    pub fn is_pad(self) -> bool {
        matches!(self.shape, Shape::Pad { .. })
    }

    pub fn is_loose(self) -> bool {
        matches!(
            self.kind,
            RoadKind::Gravel | RoadKind::Trail | RoadKind::Beach
        ) || matches!(self.shape, Shape::Pad { loose: true })
    }

    fn pad_boundary(self, x: f32, z: f32) -> (f32, [f32; 2]) {
        rectangle(
            x - self.a[0],
            z,
            -self.half_width,
            self.half_width,
            self.a[1],
            self.b[1],
        )
    }

    fn offset(self, x: f32, z: f32) -> [f32; 2] {
        let [dx, dz] = [self.b[0] - self.a[0], self.b[1] - self.a[1]];
        let (u, v) = (x - self.a[0], z - self.a[1]);
        let t = ((u * dx + v * dz) / (dx * dx + dz * dz)).clamp(0., 1.);
        [u - t * dx, v - t * dz]
    }

    /// Signed clearance in meters, negative on this road or pad.
    pub fn gap(self, x: f32, z: f32) -> f32 {
        if self.is_pad() {
            return self.pad_boundary(x, z).0;
        }
        let [u, v] = self.offset(x, z);
        (u * u + v * v).sqrt() - self.half_width
    }

    fn near(self, x: f32, z: f32, r: f32) -> bool {
        if self.is_pad() {
            return (x - self.a[0]).abs() <= self.half_width + r
                && z >= self.a[1] - r
                && z <= self.b[1] + r;
        }
        let d = self.half_width + r;
        x >= self.a[0].min(self.b[0]) - d
            && x <= self.a[0].max(self.b[0]) + d
            && z >= self.a[1].min(self.b[1]) - d
            && z <= self.a[1].max(self.b[1]) + d
    }
}

// Signed depth and unit outward normal at the most restrictive edge.
fn rectangle(x: f32, z: f32, west: f32, east: f32, north: f32, south: f32) -> (f32, [f32; 2]) {
    let mut best = (west - x, [-1., 0.]);
    for edge in [
        (x - east, [1., 0.]),
        (north - z, [0., -1.]),
        (z - south, [0., 1.]),
    ] {
        if edge.0 > best.0 {
            best = edge;
        }
    }
    best
}

impl District {
    fn town_boundary(x: f32, z: f32) -> (f32, [f32; 2]) {
        rectangle(x, z, WEST, EAST, NORTH, SOUTH)
    }

    pub fn in_town(x: f32, z: f32) -> bool {
        (WEST..=EAST).contains(&x) && (NORTH..=SOUTH).contains(&z)
    }

    fn loose_bounds(x: f32, z: f32) -> (f32, [f32; 2]) {
        let fields = rectangle(x, z, -3490., -2700., -1840., -120.);
        let sand = Self::beach_bounds(x, z);
        if fields.0 < sand.0 { fields } else { sand }
    }

    pub fn open_ground(x: f32, z: f32) -> bool {
        Self::loose_bounds(x, z).0 <= 0.
    }

    fn free_boundary(x: f32, z: f32) -> (f32, [f32; 2]) {
        let lane = rectangle(x, z, WEST, EAST, -1490., SOUTH);
        let temple = rectangle(x, z, -1660., -950., -1490., -690.);
        let urban = if lane.0 < temple.0 { lane } else { temple };
        let rural = Self::loose_bounds(x, z);
        if urban.0 < rural.0 { urban } else { rural }
    }

    pub fn wheel_surfaces(&self, c: &Car) -> [f32; 4] {
        let local = self.index.near(c.x, c.z);
        if Self::loose_bounds(c.x, c.z).0 > 4. && !local.iter().any(|&i| self.roads[i].is_loose()) {
            return [0.; 4];
        }
        let (s, t) = c.yaw.sin_cos();
        std::array::from_fn(|i| {
            let [right, along] = c.hub_offset(i);
            let x = c.x + along * s + right * t;
            let z = c.z - along * t + right * s;
            let (mut dirt, mut paved) = (Self::loose_bounds(x, z).0, f32::INFINITY);
            for &i in local {
                let road = self.roads[i];
                if road.near(x, z, 1.) {
                    let gap = road.gap(x, z);
                    if road.is_loose() {
                        dirt = dirt.min(gap);
                    } else {
                        paved = paved.min(gap);
                    }
                }
            }
            (0.5 - dirt).min(0.5 + paved).clamp(0., 1.)
        })
    }

    pub(crate) fn new() -> Self {
        use RoadKind::*;
        let mut roads = Vec::new();
        let mut add = |a, b, half_width, kind| {
            roads.push(Road {
                a,
                b,
                half_width,
                kind,
                shape: Shape::Lane,
            })
        };
        add([-244., 0.], [-2350., 0.], WIDTH, Mile);
        add([-2349., 0.], [-2350., 0.], 35., Mile);
        // Keep the test starts on a straight, with a different sightline
        // at each junction. Narrow shared lanes cross the larger blocks.
        let mut street = |points: &[[f32; 2]], width, kind| {
            for pair in points.windows(2) {
                let [a, b] = [pair[0], pair[1]];
                let (dx, dz) = (b[0] - a[0], b[1] - a[1]);
                let len = dx.hypot(dz);
                // Preserve the entry straights for reproducible launches and
                // keep the alley opening on the boulevard at x = -447.
                let straight = (a[1] == -120. && b[1] == -120.) || (a[1] == -240. && b[1] == -240.);
                let bends = if straight {
                    1
                } else {
                    (len / 29.).round().max(2.) as usize
                };
                let amplitude = (a[0] * 0.17 + a[1] * 0.61).sin() * len * 0.075;
                let mut prev = a;
                for i in 1..=bends {
                    let t = i as f32 / bends as f32;
                    let offset = amplitude * (PI * t).sin() / len;
                    let next = if i == bends {
                        b
                    } else {
                        [a[0] + dx * t - dz * offset, a[1] + dz * t + dx * offset]
                    };
                    add(prev, next, width, kind);
                    prev = next;
                }
            }
        };
        street(&[[-370., 0.], [-370., -120.], [-388., -214.]], 8., Electric);
        street(
            &[[-522., 0.], [-546., -120.], [-573., -182.], [-608., -229.]],
            7.,
            Electric,
        );
        street(
            &[[-735., 0.], [-722., -70.], [-750., -159.], [-790., -240.]],
            7.,
            OldTown,
        );
        street(&[[-935., 0.], [-914., -110.], [-930., -240.]], 8., OldTown);
        street(
            &[
                [-370., -120.],
                [-546., -120.],
                [-750., -159.],
                [-914., -110.],
            ],
            8.,
            Electric,
        );
        street(
            &[
                [-388., -214.],
                [-480., -251.],
                [-608., -229.],
                [-790., -240.],
                [-930., -240.],
            ],
            8.,
            OldTown,
        );
        street(
            &[
                [-370., 0.],
                [-364., 74.],
                [-410., 134.],
                [-550., 145.],
                [-697., 99.],
                [-825., 136.],
                [-934., 103.],
                [-935., 0.],
            ],
            7.,
            OldTown,
        );
        street(&[[-460., 0.], [-468., -54.], [-447., -120.]], 4.2, Electric);
        street(&[[-546., -120.], [-622., -64.], [-686., 0.]], 4.5, OldTown);
        street(&[[-550., 145.], [-530., 67.], [-585., 0.]], 4.6, OldTown);
        street(&[[-935., 0.], [-825., -58.], [-750., -159.]], 4.2, OldTown);
        street(&[[-825., 136.], [-807., 90.], [-812., 0.]], 4.2, OldTown);

        // Interpolate the rural lanes and test bends through authored control points.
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
            (
                &[
                    [-1170., -340.],
                    [-1230., -463.],
                    [-1350., -502.],
                    [-1430., -627.],
                    [-1580., -684.],
                    [-1750., -610.],
                    [-1660., -512.],
                    [-1535., -489.],
                    [-1510., -414.],
                    [-1665., -366.],
                    [-1840., -427.],
                    [-1920., -325.],
                    [-1800., -207.],
                    [-1630., -244.],
                    [-1470., -170.],
                ][..],
                6.5,
                Hill,
            ),
            (
                &[
                    [-2250., 0.],
                    [-2250., 42.],
                    [-2290., 82.],
                    [-2400., 95.],
                    [-2450., 125.],
                    [-2450., 160.],
                ][..],
                12.,
                Proving,
            ),
            (
                &[
                    [-2170., 560.],
                    [-2225., 560.],
                    [-2285., 614.],
                    [-2330., 585.],
                    [-2370., 585.],
                ][..],
                12.,
                Proving,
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
        // Two lanes reach the proving ground from the measured mile. The
        // straight transfer between pads has enough width for a moving start.
        add([-1760., 0.], [-1760., 160.], 12., Proving);
        add(
            [ASPHALT_X - HALF_PAD + 10., PAD_Z],
            [GRAVEL_X + HALF_PAD - 10., PAD_Z],
            16.,
            Proving,
        );
        bay::roads(&mut add);
        ridge::roads(&mut add);
        coast::roads(&mut add);
        alleys::roads(&mut add);
        for (x, loose) in [(ASPHALT_X, false), (GRAVEL_X, true)] {
            roads.push(Road {
                a: [x, PAD_Z - HALF_PAD],
                b: [x, PAD_Z + HALF_PAD],
                half_width: HALF_PAD,
                kind: Proving,
                shape: Shape::Pad { loose },
            });
        }
        roads.push(Road {
            a: [Self::FLYOVER_X, -1000.],
            b: [Self::FLYOVER_X, -1510.],
            half_width: Self::FLYOVER_HALF_WIDTH,
            kind: Harbor,
            shape: Shape::Flyover,
        });
        let mut world = Self::from_roads(roads);
        world.build_rails();
        world.populate();
        world.scenery();
        world
    }

    pub(crate) fn pilot(kind: crate::Pilot, points: &[Point]) -> Self {
        let mut roads = Vec::new();
        if kind == crate::Pilot::Akihabara {
            for street in &crate::akiba::plan().roads {
                for pair in street.points.windows(2) {
                    let point = |[x, n]: [f32; 2]| [x, -n];
                    roads.push(Road {
                        a: point(pair[0]),
                        b: point(pair[1]),
                        half_width: street.width * 0.5,
                        kind: RoadKind::Electric,
                        shape: Shape::Lane,
                    });
                }
            }
        } else {
            for pair in points.windows(2) {
                let a = pair[0];
                let b = pair[1];
                roads.push(Road {
                    a: [a.x, a.z],
                    b: [b.x, b.z],
                    half_width: a.half_width,
                    kind: RoadKind::Pass,
                    shape: Shape::Lane,
                });
                // The paved strip takes precedence in wheel_surfaces. Sweep
                // gravel inward from the outer rail, overlapping the shoulder
                // so the existing tire blend also covers both tapers.
                let extra = kind.apron(a.distance).max(kind.apron(b.distance));
                if extra > 0. {
                    let radius = 0.5 * extra + 0.5;
                    let center = |p: Point| {
                        let r = p.half_width + kind.apron(p.distance) - radius;
                        [p.x + p.yaw.cos() * r, p.z + p.yaw.sin() * r]
                    };
                    roads.push(Road {
                        a: center(a),
                        b: center(b),
                        half_width: radius,
                        kind: RoadKind::Gravel,
                        shape: Shape::Lane,
                    });
                }
            }
        }
        Self::from_roads(roads)
    }

    fn from_roads(roads: Vec<Road>) -> Self {
        Self {
            index: index::Index::build(&roads),
            roads,
            rails: Vec::new(),
            plots: Vec::new(),
            posts: Vec::new(),
            props: Vec::new(),
            fixtures: Vec::new(),
            walls: Vec::new(),
            fences: Vec::new(),
        }
    }

    /// Distance to the nearest district road. Negative on the driving surface.
    pub fn clearance(&self, x: f32, z: f32) -> f32 {
        self.nearest(x, z).1
    }

    /// Clearance at the given deck, including the two independent rail runs.
    pub fn deck_clearance(&self, x: f32, y: f32, z: f32) -> f32 {
        self.closest(x, z, Some(Self::on_flyover(x, y, z))).1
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
                        && !road.separated(*r)
                        && !r.separated(road)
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
                        && (!exposed
                            || i - first
                                >= if road.kind == RoadKind::Summit {
                                    130
                                } else {
                                    70
                                })
                    {
                        self.rails.push(Rail {
                            flyover: road.is_flyover(),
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
            let w = road.half_width;
            if road.is_pad() {
                let [x, z] = road.a;
                let far = road.b[1];
                for side in [-w, w] {
                    line([x + side, z], [x + side, far]);
                }
                for end in [z, far] {
                    line([x - w, end], [x + w, end]);
                }
                continue;
            }
            let angle = (road.b[1] - road.a[1]).atan2(road.b[0] - road.a[0]);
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
    pub const ALL: [Self; 15] = [
        Self::Mile,
        Self::Electric,
        Self::OldTown,
        Self::Gravel,
        Self::Rural,
        Self::Hill,
        Self::Proving,
        Self::Arcade,
        Self::Temple,
        Self::Harbor,
        Self::Fields,
        Self::Trail,
        Self::Pass,
        Self::Summit,
        Self::Beach,
    ];

    pub fn id(self) -> &'static str {
        match self {
            Self::Mile => "mile",
            Self::Electric => "electric",
            Self::OldTown => "oldtown",
            Self::Rural => "rural",
            Self::Hill => "hill",
            Self::Gravel => "gravel",
            Self::Proving => "proving",
            Self::Arcade => "arcade",
            Self::Temple => "temple",
            Self::Harbor => "harbor",
            Self::Fields => "fields",
            Self::Trail => "trail",
            Self::Pass => "pass",
            Self::Summit => "summit",
            Self::Beach => "beach",
        }
    }

    fn start(self, map: &District) -> [f32; 3] {
        match self {
            Self::Mile => [-310., 0., -PI / 2.],
            Self::Electric => [-398., -120., -PI / 2.],
            Self::OldTown => [-890., -240., PI / 2.],
            Self::Proving => [ASPHALT_X + HALF_PAD - 30., PAD_Z, -PI / 2.],
            Self::Summit => [-7473., -2300., PI / 2.],
            Self::Beach => [-1120., -3380., 0.],
            Self::Arcade => [-610., -515., 0.],
            Self::Temple => [-995., -1090., -PI / 2.],
            Self::Harbor => [-610., -1680., 0.],
            Self::Rural | Self::Gravel | Self::Hill | Self::Pass | Self::Fields | Self::Trail => {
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
    /// The deck tangent for gravity, contact shadow and wheel presentation.
    pub fn ground(&self) -> Point {
        let p = self.track.sample(self.car.distance);
        if self.track.pilot == Some(crate::Pilot::Akihabara) {
            crate::pilot::city_ground(p, &self.car)
        } else if self.track.pilot.is_none() && self.car.x < JOIN {
            District::contact(p, &self.car)
        } else {
            p
        }
    }

    pub fn road_kind(&self) -> Option<RoadKind> {
        (self.track.pilot.is_none() && self.car.x < JOIN)
            .then(|| self.track.district.nearest(self.car.x, self.car.z).0.kind)
    }

    pub fn travel(&mut self, kind: RoadKind, speed: f32) {
        if self.track.pilot.is_some() || !speed.is_finite() {
            return;
        }
        let [x, z, yaw] = kind.start(&self.track.district);
        self.restart_at(self.track.district_point(x, z, yaw), speed);
    }

    pub fn next_destination(&mut self) {
        if let Some(kind) = self.track.pilot {
            let stops: &[f32] = match kind {
                crate::Pilot::Akihabara => &[170., 385., 439., 474., 558.],
                crate::Pilot::HarunaB2 | crate::Pilot::HarunaB2Wide => {
                    &[592., 1682., 2082., 2542., crate::Pilot::TAKANE_M, 5422.]
                }
                crate::Pilot::HarunaA | crate::Pilot::HarunaB => {
                    &[1000., 2090., 2550., 3070., 4500., 5950.]
                }
            };
            let next = stops.iter().copied().find(|d| *d > self.car.distance + 2.);
            self.teleport(next.unwrap_or(0.), 0.);
            return;
        }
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
        self.closest(x, z, None)
    }

    fn closest(&self, x: f32, z: f32, deck: Option<bool>) -> (Road, f32) {
        let mut best = (self.roads[0], f32::INFINITY);
        let crossing = (x - Self::FLYOVER_X).abs() < 22. && (z - Self::CROSSING_Z).abs() < 22.;
        let eligible = |r: Road| !crossing || deck.is_none_or(|above| above == r.is_flyover());
        for &i in self.index.near(x, z) {
            let r = self.roads[i];
            if eligible(r) {
                let gap = r.gap(x, z);
                if gap < best.1 {
                    best = (r, gap);
                }
            }
        }
        // Beyond the grid margin the nearest road could be in a different cell.
        if best.1 > 6. {
            best.1 = f32::INFINITY;
            for &road in &self.roads {
                if eligible(road) && road.near(x, z, best.1.max(0.)) {
                    let d = road.gap(x, z);
                    if d < best.1 {
                        best = (road, d);
                    }
                }
            }
        }
        best
    }

    pub(super) fn resolve(&self, c: &mut Car, touching: &mut bool) -> bool {
        use collision::{CONTACT_MARGIN, Contact};
        let deck = Some(Self::on_flyover(c.x, c.y, c.z));
        if Self::free_boundary(c.x, c.z).0 < -5. || self.closest(c.x, c.z, deck).1 < -5. {
            c.rail_load_mps2 = 0.;
            *touching = false;
            return false;
        }
        let mut contacts = [Contact::default(); 10];
        let mut count = 0;
        let mut clearance = f32::INFINITY;
        let [rear, front, half_width] = collision::bounds(c);
        let (sin, cos) = c.yaw.sin_cos();
        for along in [rear, rear * 0.5, 0., front * 0.5, front] {
            for across in [-half_width, half_width] {
                let x = c.x + along * sin + across * cos;
                let z = c.z - along * cos + across * sin;
                let (road, depth) = self.closest(x, z, deck);
                let (border, normal) = Self::free_boundary(x, z);
                let (depth, [nx, nz]) = if border < depth {
                    (border, normal)
                } else if road.is_pad() {
                    road.pad_boundary(x, z)
                } else {
                    let [u, v] = road.offset(x, z);
                    let len = (road.half_width + depth).max(0.001);
                    (depth, [u / len, v / len])
                };
                clearance = clearance.min(-depth);
                if depth < -CONTACT_MARGIN {
                    continue;
                }
                let f = nx * sin - nz * cos;
                let r = nx * cos + nz * sin;
                contacts[count] = Contact::new(c, along, across, f, r, depth);
                count += 1;
            }
        }
        let impact = collision::apply(c, &mut contacts[..count], clearance, touching);
        collision::rail_rub(c, &contacts[..count], clearance);
        impact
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
            .filter(|r| !r.is_pad())
            .map(|r| (r.b[0] - r.a[0]).hypot(r.b[1] - r.a[1]))
            .sum();
        println!(
            "district {length:.0} m, circuit {:.0} m, {} rail segments",
            sim.track.length,
            d.rails.len()
        );
        println!(
            "{} plots ({} in town), {} posts, {} fences",
            d.plots.len(),
            d.plots
                .iter()
                .filter(|p| District::in_town(p.centre[0], p.centre[1]))
                .count(),
            d.posts.len(),
            d.fences.len()
        );
        assert!((97_000. ..97_100.).contains(&length));
        let mut connected = vec![false; d.roads.len()];
        connected[0] = true;
        loop {
            let mut changed = false;
            for (i, r) in d.roads.iter().enumerate() {
                if !connected[i]
                    && d.roads.iter().enumerate().any(|(j, s)| {
                        connected[j]
                            && !r.separated(*s)
                            && !s.separated(*r)
                            && ([r.a, r.b].into_iter().any(|[x, z]| s.gap(x, z) < -3.)
                                || [s.a, s.b].into_iter().any(|[x, z]| r.gap(x, z) < -3.))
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
            assert!(
                d.closest(x, z, Some(rail.flyover)).1.abs() < 0.15,
                "{rail:?}"
            );
        }
    }

    #[test]
    fn proving_pads_share_the_run_and_change_grip_at_each_wheel() {
        let mut sim = Simulation::with_setup(Setup::b600()).unwrap();
        sim.travel(RoadKind::Proving, 65.);
        assert_eq!(sim.road_kind(), Some(RoadKind::Proving));
        assert_eq!(sim.track.district.wheel_surfaces(&sim.car), [0.; 4]);
        let mut mixed = false;
        for _ in 0..2400 {
            sim.tick(Input::default());
            let loose = sim.track.district.wheel_surfaces(&sim.car);
            mixed |= loose == [1., 1., 0., 0.];
            if sim.car.x < GRAVEL_X + HALF_PAD - 45. {
                assert_eq!(loose, [1.; 4]);
                println!(
                    "Reached gravel after {} ticks at x={}",
                    sim.ticks, sim.car.x
                );
                break;
            }
        }
        assert!(mixed && sim.car.x < GRAVEL_X + HALF_PAD - 45.);
        assert_eq!((sim.contacts, sim.laps), (0, 0));
        assert!((sim.car.z - PAD_Z).abs() < 0.05);
    }

    #[test]
    fn proving_links_clear_the_body_and_only_the_outer_edges_stop_it() {
        let mut sim = Simulation::default();
        let track = sim.track.clone();
        let d = &track.district;
        for &road in d
            .roads
            .iter()
            .filter(|r| r.kind == RoadKind::Proving && !r.is_pad())
        {
            for j in 0..=20 {
                let [x, z] =
                    std::array::from_fn(|k| road.a[k] + (road.b[k] - road.a[k]) * j as f32 / 20.);
                assert!(d.clearance(x, z) < -10.);
                assert_eq!(District::height(x, z), 0.);
            }
        }
        for cx in [ASPHALT_X, GRAVEL_X] {
            for (dx, dz, yaw) in [
                (0., -1., 0.),
                (0., 1., PI),
                (-1., 0., -PI / 2.),
                (1., 0., PI / 2.),
            ] {
                // Avoid the open connections through the middle of each side.
                let at = |r| (cx + r * dx, PAD_Z + r * dz + 75. * dx);
                let (x, z) = at(HALF_PAD + 1.);
                assert!(d.clearance(x, z) > 0.);
                let (x, z) = at(HALF_PAD - 15.);
                sim.restart_at(track.district_point(x, z, yaw), 25.);
                for _ in 0..140 {
                    sim.tick(Input::default());
                    assert!(d.clearance(sim.car.x, sim.car.z) < 0.);
                }
                assert!(sim.contacts > 0);
            }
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
            if brake {
                let runoff = -1919. - sim.car.x;
                assert!(sim.car.speed.abs() < 0.1);
                assert!((100.0..220.).contains(&runoff), "{runoff} m");
            } else {
                assert!(sim.car.x < -2100.);
            }
        }
    }
}
