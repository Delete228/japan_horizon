//! The renderer and collision solver share these footprints and post locations.
use super::{District, EAST, NORTH, Plot, Rail, Road, RoadKind, SOUTH, WEST};

impl District {
    pub(super) fn populate(&mut self) {
        let corners = [[WEST, NORTH], [EAST, NORTH], [EAST, SOUTH], [WEST, SOUTH]];
        for i in 0..4 {
            let [x, z] = corners[i];
            let [u, v] = corners[(i + 1) % 4];
            let n = ((x - u).abs() + (z - v).abs()) as usize * 4;
            let at = |k: f32| [x + (u - x) * k / n as f32, z + (v - z) * k / n as f32];
            let mut start = None;
            for k in 0..=n {
                let [mx, mz] = at(k as f32 + 0.5);
                let solid = k < n && self.clearance(mx, mz) > 0.;
                if let Some(a) = start
                    && (!solid || k - a >= 48)
                {
                    self.fences.push(Rail {
                        flyover: false,
                        a: at(a as f32),
                        b: at(k as f32),
                        kind: RoadKind::OldTown,
                    });
                    start = None;
                }
                if solid && start.is_none() {
                    start = Some(k);
                }
            }
        }
        let mut seed = 21973u32;
        let mut roll = || {
            seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
            (seed >> 8) as usize
        };
        for road in &self.roads {
            if !matches!(
                road.kind,
                RoadKind::Mile
                    | RoadKind::Electric
                    | RoadKind::OldTown
                    | RoadKind::Hill
                    | RoadKind::Gravel
                    | RoadKind::Rural
            ) {
                continue;
            }
            let rural = matches!(
                road.kind,
                RoadKind::Rural | RoadKind::Gravel | RoadKind::Hill
            );
            let [x, z] = road.a;
            let (dx, dz) = (road.b[0] - x, road.b[1] - z);
            let len = dx.hypot(dz);
            let n = if rural {
                1
            } else {
                (len / 21.).round() as usize
            };
            for k in 0..n {
                let t = (k as f32 + 0.5) / n as f32;
                for side in [-1., 1.] {
                    let id = roll();
                    if rural && id % 5 != 0 {
                        continue;
                    }
                    let facing = [-side * dz / len, side * dx / len];
                    let width = if rural {
                        9. + (roll() % 6) as f32
                    } else if road.half_width < 5. {
                        9. + (roll() % 5) as f32
                    } else {
                        12. + (roll() % 8) as f32
                    };
                    let setback = if rural {
                        6. + (roll() % 38) as f32
                    } else {
                        4. + (roll() % 4) as f32
                    };
                    let dist = road.half_width + 0.5 * width + setback;
                    let cx = x + t * dx - facing[0] * dist;
                    let cz = z + t * dz - facing[1] * dist;
                    let radius = width * 0.71;
                    let edge = Self::town_boundary(cx, cz).0;
                    if (if rural {
                        edge < radius + 2.
                    } else {
                        edge > -radius - 3.
                    }) || self.clearance(cx, cz) < radius + 0.8
                        || self.plots.iter().any(|p| {
                            (p.centre[0] - cx).hypot(p.centre[1] - cz)
                                < 0.62 * (width + p.width) + 1.8
                        })
                    {
                        continue;
                    }
                    self.plots.push(Plot {
                        centre: [cx, cz],
                        facing,
                        width,
                        id,
                        kind: road.kind,
                    });
                }
            }
        }
        // Infill on deep blocks. A service lane fits behind every shop.
        // Align small houses with the nearest street, leaving room to turn.
        let mut remaining = 55;
        for _ in 0..850 {
            let x = WEST + 18. + (roll() % 622) as f32;
            let z = NORTH + 18. + (roll() % 444) as f32;
            let width = 8. + (roll() % 4) as f32;
            if self.clearance(x, z) < 20.
                || self.plots.iter().any(|p| {
                    (x - p.centre[0]).hypot(z - p.centre[1]) < (width + p.width) * 0.71 + 6.
                })
            {
                continue;
            }
            let (road, _) = self.nearest(x, z);
            let (dx, dz) = (road.b[0] - road.a[0], road.b[1] - road.a[1]);
            let normal = if (x - road.a[0]) * dz - (z - road.a[1]) * dx > 0. {
                -1.
            } else {
                1.
            };
            let length = dx.hypot(dz) * normal;
            self.plots.push(Plot {
                centre: [x, z],
                facing: [dz / length, -dx / length],
                width,
                id: roll(),
                kind: RoadKind::OldTown,
            });
            remaining -= 1;
            if remaining == 0 {
                break;
            }
        }
        self.waterfront();
        for rail in &self.rails {
            let (dx, dz) = (rail.b[0] - rail.a[0], rail.b[1] - rail.a[1]);
            let len = dx.hypot(dz);
            if len < 6. {
                continue;
            }
            let x = (rail.b[0] + rail.a[0]) * 0.5;
            let z = (rail.b[1] + rail.a[1]) * 0.5;
            if Self::town_boundary(x, z).0 > -2. {
                continue;
            }
            for sign in [1., -1.] {
                let cx = x + dz * sign * 0.5 / len;
                let cz = z - dx * sign * 0.5 / len;
                if self.clearance(cx, cz) > 0.25
                    && self.posts.iter().all(|&[a, b]| (a - cx).hypot(b - cz) > 4.)
                {
                    self.posts.push([cx, cz]);
                    break;
                }
            }
        }
    }
}

impl District {
    fn waterfront(&mut self) {
        use RoadKind::*;
        // Keep each temple on a view axis. The summit shrine faces the ascent.
        for (id, centre, facing, width) in [
            (41000, [-570., -588.], [-1., 0.], 54.),
            (41001, [-643., -579.], [1., 0.], 38.),
            (41002, [-645., -714.], [1., 0.], 44.),
            (42000, [-1350., -1495.], [0., 1.], 66.),
            (
                43000,
                [-570., -880.],
                [
                    -std::f32::consts::FRAC_1_SQRT_2,
                    std::f32::consts::FRAC_1_SQRT_2,
                ],
                32.,
            ),
            (
                43001,
                [-650., -800.],
                [
                    std::f32::consts::FRAC_1_SQRT_2,
                    -std::f32::consts::FRAC_1_SQRT_2,
                ],
                34.,
            ),
            (40000, [-6040., -895.], [1., 0.], 22.),
            (40001, [-1620., -1090.], [1., 0.], 35.),
            (40002, [-1420., -806.], [0., -1.], 27.),
            (40003, [-1150., -915.], [-1., 0.], 22.),
            (40004, [-1320., -1350.], [0., 1.], 24.),
            (40005, [-1025., -1290.], [0., -1.], 23.),
            (40006, [-1621., -1045.], [1., 0.], 28.),
        ] {
            self.plots.push(Plot {
                id,
                centre,
                facing,
                width,
                kind: if id >= 41000 { Arcade } else { Temple },
            });
        }
        for (i, p) in self.plots.iter().enumerate() {
            self.index.add_plot(i, p);
        }
        for i in 0..self.roads.len() {
            let road = self.roads[i];
            if road.kind == Arcade {
                self.arcade_row(road);
                continue;
            }
            let [x, z] = road.a;
            let (dx, dz) = (road.b[0] - x, road.b[1] - z);
            let length = dx.hypot(dz);
            let (kind, pitch) = match road.kind {
                Temple if length >= 10. => (road.kind, 11.6),
                Harbor if !road.is_flyover() && length > 85. => (Harbor, 43.),
                Trail | Fields if x >= -3500. => (Fields, 18.),
                _ => continue,
            };
            let count = (length / pitch).round() as usize;
            for i in 0..count {
                let t = (i as f32 + 0.5) / count as f32;
                for side in [-1., 1.] {
                    let facing = [-side * dz / length, side * dx / length];
                    // Key variations to the lot, independently of nearby road edits.
                    let key = (x as i32 as u32).wrapping_mul(3119)
                        ^ (z as i32 as u32).wrapping_mul(65537)
                        ^ (dx as i32 as u32).rotate_left(12)
                        ^ (dz as i32 as u32).rotate_left(23)
                        ^ (i as u32 * 71)
                        ^ if side < 0. { 0x12345 } else { 0 };
                    let hash = key.wrapping_mul(2654435761);
                    let mask = if kind == Temple {
                        INFILL - 1
                    } else {
                        0x7fff_ffff
                    };
                    let id = ((hash ^ (hash >> 16)) as usize & mask) | 0x10000;
                    if kind == Fields && !id.is_multiple_of(13) {
                        continue;
                    }
                    // The width follows the actual frontage, leaving a narrow
                    // seam between neighbors and a continuous sidewalk.
                    let (width, setback) = match kind {
                        Harbor => (17. + (id % 15) as f32, 5. + (id % 13) as f32),
                        Fields => (9. + (id % 6) as f32, 10. + (id % 23) as f32),
                        _ => ((length / count as f32 - 0.31).min(13.), 0.1),
                    };
                    let dist = road.half_width + (width * 0.71 + setback).max(width * 0.5 + 2.5);
                    let plot = Plot {
                        centre: [x + dx * t - facing[0] * dist, z + dz * t - facing[1] * dist],
                        facing,
                        width,
                        id,
                        kind,
                    };
                    if self.available(&plot) {
                        self.index.add_plot(self.plots.len(), &plot);
                        self.plots.push(plot);
                    }
                }
            }
        }
        // Deep blocks get a second skyline behind the street-facing shops.
        // Leave the western hillside and the railway approaches open.
        for row in 0..65 {
            for column in 0..73 {
                let key = (73 * row + column) as u32;
                let hash = key.wrapping_mul(2654435761);
                let id = INFILL | ((hash ^ (hash >> 16)) as usize & (INFILL - 1));
                let x = -1630. + column as f32 * 18. + 0.15 * (id % 4) as f32;
                let z = -1510. + row as f32 * 18. + 0.15 * ((id / 13) % 4) as f32;
                if x < -980. && z > -800. {
                    continue;
                }
                // A smaller row house fits against a diagonal or sloping
                // edge where a full apartment block would clip the shops.
                for width in [15. + 0.55 * ((id / 7) % 5) as f32, 10.] {
                    let plot = Plot {
                        centre: [x, z],
                        facing: [if x < -610. { 1. } else { -1. }, 0.],
                        width,
                        id,
                        kind: if x < -965. { Temple } else { Arcade },
                    };
                    if self.available(&plot) {
                        self.index.add_plot(self.plots.len(), &plot);
                        self.plots.push(plot);
                        break;
                    }
                }
            }
        }
    }

    // Pack narrow, deep shops from one corner to the next. A shallow unit
    // can close a row at a diagonal crossing or against another shop's back.
    fn arcade_row(&mut self, road: Road) {
        let [x, z] = road.a;
        let dx = road.b[0] - x;
        let dz = road.b[1] - z;
        let length = dx.hypot(dz);
        let avenue = (x + 610.).abs() < 3. && dx.abs() < 3.;
        let walk = if avenue { 2.42 } else { 1.68 };
        for side in [-1., 1.] {
            let facing = [-side * dz / length, side * dx / length];
            let mut cursor = 0.;
            while length - cursor >= 4.8 {
                let key = (x as i32 as u32).wrapping_mul(3119)
                    ^ (z as i32 as u32).wrapping_mul(65537)
                    ^ (dx as i32 as u32).rotate_left(12)
                    ^ (dz as i32 as u32).rotate_left(23)
                    ^ ((cursor * 100.) as u32).wrapping_mul(71)
                    ^ if side < 0. { 0x12345 } else { 0 };
                let hash = key.wrapping_mul(2654435761);
                let seed = (hash ^ (hash >> 16)) as usize;
                let span = if avenue {
                    5.2 + (seed % 15) as f32 * 0.23
                } else {
                    6. + (seed % 17) as f32 * 0.28
                };
                let depth = 14 + (seed / 31) % 7;
                let mut step = 0.72;
                for (width, depth) in [(span, depth), (span, 12), (span, 8), (4.8, 12), (4.8, 8)] {
                    let width = width.min(length - cursor);
                    let t = (cursor + 0.5 * width) / length;
                    let dist = road.half_width + walk + 0.5 * depth as f32;
                    let plot = Plot {
                        centre: [x + dx * t - facing[0] * dist, z + dz * t - facing[1] * dist],
                        facing,
                        width,
                        id: FRONT
                            | ((depth - 8) << DEPTH_SHIFT)
                            | (seed & ((1 << DEPTH_SHIFT) - 1)),
                        kind: RoadKind::Arcade,
                    };
                    if self.available(&plot) {
                        self.index.add_plot(self.plots.len(), &plot);
                        self.plots.push(plot);
                        step = width + 0.2;
                        break;
                    }
                }
                cursor += step;
            }
        }
    }

    fn available(&self, plot: &Plot) -> bool {
        let [x, z] = plot.centre;
        let radius = plot.radius();
        let [nx, nz] = plot.facing;
        let r = plot.width * 0.5;
        let d = plot.depth() * 0.5;
        let rx = nx.abs() * d + nz.abs() * r;
        let rz = nz.abs() * d + nx.abs() * r;
        // Keep the station clock, the malls and the diagonal screens visible
        // from the avenue. Keep clear of the railway and the temple gate.
        let near =
            |cx: f32, cz: f32, w: f32, d: f32| (x - cx).abs() < w + rx && (z - cz).abs() < d + rz;
        if near(-2380., -705., 300., 285.)
            || near(-595., -548., 7., 13.)
            || near(-624., -550., 6., 10.)
            || near(-610., -840., 23., 23.)
            || near(-638., -813., 17., 17.)
            || near(-582., -867., 17., 17.)
            || near(Self::RAIL_X, -930., 7., 580.)
            || near(-1538., -1090., 6., 12.)
            // Temple courtyards and the waterfront tower approach.
            || near(-1593., -1090., 16., 12.)
            || near(-1593., -1045., 16., 12.)
            || near(-1420., -830., 11., 14.)
            || near(-1183., -915., 25., 9.)
            || near(-1320., -1330., 10., 10.)
            || near(-1025., -1310., 10., 10.)
            || near(-1350., -1390., 7., 72.)
            || near(-1350., -1543., 17., 15.)
            || (plot.kind != RoadKind::Harbor && near(-1440., -3850., 1160., 650.))
            || (Self::BAY_NORTH - radius - 8. ..Self::BAY_SOUTH + radius + 8.).contains(&z)
                && x > Self::BAY_WEST - radius
            || (x + 450.).hypot(z + 321.) < 23. + radius
            || Self::town_boundary(x, z).0 < radius + 4.
        {
            return false;
        }
        // Check the corner sidewalks at angled intersections too.
        let corners = [(d, r), (d, -r), (-d, r), (-d, -r)]
            .map(|(a, b)| (x + a * nx + b * nz, z + a * nz - b * nx));
        !self.index.any_road(plot, |i| {
            let road = self.roads[i];
            road.gap(x, z) < radius + 0.05 || corners.iter().any(|&(u, v)| road.gap(u, v) < 1.6)
        }) && !self.index.any_plot(plot, |i| plot.overlaps(&self.plots[i]))
    }
}

// Keep keys below 2^31 on every target. Commercial fronts use 26 variant
// bits and four bits of depth (8–23 m). Only rear lots use the 01 prefix.
const DEPTH_SHIFT: usize = 26;
const FRONT: usize = 1 << 30;
const INFILL: usize = 1 << 29;

impl Plot {
    /// Size in meters along the facade normal.
    pub fn depth(&self) -> f32 {
        if self.kind == RoadKind::Arcade && self.id & FRONT != 0 {
            8. + ((self.id >> DEPTH_SHIFT) & 15) as f32
        } else {
            self.width
        }
    }

    pub fn radius(&self) -> f32 {
        self.width.hypot(self.depth()) * 0.5
    }

    pub fn is_landmark(&self) -> bool {
        matches!(self.kind, RoadKind::Arcade | RoadKind::Temple) && self.width >= 18.
    }

    pub fn is_infill(&self) -> bool {
        matches!(self.kind, RoadKind::Arcade | RoadKind::Temple)
            && self.id & (INFILL | FRONT) == INFILL
    }

    // Separating axes of both oriented rectangles. Reject a candidate
    // when all four projections overlap, leaving room for the plinth seam.
    fn overlaps(&self, other: &Self) -> bool {
        let dx = other.centre[0] - self.centre[0];
        let dz = other.centre[1] - self.centre[1];
        let margin = if self.is_landmark() || other.is_landmark() {
            0.65
        } else {
            0.14
        };
        if dx.abs().max(dz.abs())
            > self.width.max(self.depth()) + other.width.max(other.depth()) + margin
        {
            return false;
        }
        let [a, b] = self.facing;
        let [c, d] = other.facing;
        let cos = (a * c + b * d).abs();
        let sin = (a * d - b * c).abs();
        let inside = |p: &Plot, q: &Plot| {
            let [nx, nz] = p.facing;
            let depth = p.depth() + cos * q.depth() + sin * q.width;
            let width = p.width + cos * q.width + sin * q.depth();
            (nx * dx + nz * dz).abs() < 0.5 * depth + margin
                && (nz * dx - nx * dz).abs() < 0.5 * width + margin
        };
        inside(self, other) && inside(other, self)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::Simulation;

    #[test]
    fn shopping_rows_share_narrow_seams_and_leave_the_approaches_clear() {
        let sim = Simulation::default();
        let map = &sim.track.district;
        let mut narrow = 0;
        let mut interior = 0;
        let mut street = 0;
        let mut adjoining = 0;
        let mut ids = std::collections::HashSet::new();
        for (i, p) in map.plots.iter().enumerate() {
            assert!(p.id <= i32::MAX as usize, "plot key over 31 bits at {p:?}");
            if !matches!(p.kind, RoadKind::Arcade | RoadKind::Temple) {
                continue;
            }
            assert!(ids.insert(p.id), "reused lot ID {}", p.id);
            assert!(!map.plots[..i].iter().any(|q| p.overlaps(q)), "{p:?}");
            if p.is_landmark() {
                continue;
            }
            let [x, z] = p.centre;
            let [nx, nz] = p.facing;
            let r = p.width * 0.5;
            let d = p.depth() * 0.5;
            for (a, b) in [(d, r), (d, -r), (-d, r), (-d, -r)] {
                let u = x + a * nx + b * nz;
                let v = z + a * nz - b * nx;
                assert!(map.clearance(u, v) >= 1.6, "sidewalk at {p:?}");
                if (-1510. ..-350.).contains(&v) {
                    assert!((u - District::RAIL_X).abs() >= 7., "railway at {p:?}");
                }
            }
            // Trace the default approach to the clock and station entrance.
            if (x + 590.).abs() < 40. && (z + 550.).abs() < 60. {
                for [u, v] in [[-590.5, -568.5], [-595., -588.]] {
                    for j in 0..=100 {
                        let t = j as f32 / 100.;
                        let dx = -610. + t * (u + 610.) - x;
                        let dz = -515. + t * (v + 515.) - z;
                        assert!(
                            (dx * nx + dz * nz).abs() > d || (dx * nz - dz * nx).abs() > r,
                            "station sightline at {p:?}"
                        );
                    }
                }
            }
            if p.width * 1.5 < p.depth() && p.width < 8. {
                narrow += 1;
            }
            if p.is_infill() {
                interior += 1;
            } else {
                street += 1;
                if map.plots.iter().any(|q| {
                    if p.id == q.id || p.facing != q.facing {
                        return false;
                    }
                    let dx = q.centre[0] - x;
                    let dz = q.centre[1] - z;
                    let gap = (dx * nz - dz * nx).abs() - r - q.width * 0.5;
                    (nx * dx + nz * dz + (q.depth() - p.depth()) * 0.5).abs() < 0.1
                        && (0.15..0.6).contains(&gap)
                }) {
                    adjoining += 1;
                }
            }
        }
        assert!(narrow > 700, "{narrow} narrow shops");
        assert!(interior > 1100, "{interior} rear lots");
        assert!(street > 1700, "{street} storefronts");
        assert!(
            adjoining * 5 > street * 4,
            "{adjoining} adjoining of {street}"
        );
    }

    #[test]
    fn plots_posts_and_perimeter_leave_the_streets_clear() {
        let sim = Simulation::default();
        let map = &sim.track.district;
        for p in &map.plots {
            if matches!(p.id, 41000..=41002) {
                let [x, z] = p.centre;
                let r = p.width * 0.5;
                for dx in [-r, 0., r] {
                    for dz in [-r, 0., r] {
                        assert!(map.clearance(x + dx, z + dz) > 2., "mall {p:?}");
                    }
                }
            } else {
                assert!(
                    map.clearance(p.centre[0], p.centre[1]) > p.radius(),
                    "{p:?}"
                );
            }
            assert!((p.facing[0].hypot(p.facing[1]) - 1.).abs() < 1e-5);
        }
        for &[x, z] in &map.posts {
            assert!(District::in_town(x, z));
            assert!(map.clearance(x, z) > 0.2);
        }
        for fence in &map.fences {
            let [x, z] = fence.a;
            for k in 0..=10 {
                let t = k as f32 * 0.1;
                assert!(map.clearance(x + t * (fence.b[0] - x), z + t * (fence.b[1] - z)) >= -0.13);
            }
        }
    }
}
