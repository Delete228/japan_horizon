// SPDX-License-Identifier: GPL-3.0-only
//! Streets and pedestrian margins use the same plan as the collision model.
mod planting;
mod profile;
#[cfg(test)]
mod tests;

use super::{Mesh, cuboid, quad};
use profile::Section;
use simulation::akiba::{BARRIER_HALF, BOLLARD_HALF, Plan, Street, ground};

const ASPHALT: u32 = 0x505968;
const PAINT: u32 = 0xf2eee2;
const STEEL: u32 = 0x556a74;
const PAVING: u32 = 0xd8d1c1;

// All streets in the pilot run east or north. Split even the transverse
// paint into the same one-meter strips on the eased approach to the bridge.
fn surface(m: &mut Mesh, [x, mut y, u, v]: [f32; 4], lift: f32, tint: u32) {
    if u <= x {
        return;
    }
    while y < v {
        let n = if y < -38. {
            -38.
        } else if y < 0. {
            y.floor() + 1.
        } else {
            v
        };
        let n = n.min(v);
        let a = ground(y) + lift;
        let b = ground(n) + lift;
        quad(m, [[x, y, a], [u, y, a], [u, n, b], [x, n, b]], tint);
        y = n;
    }
}

fn bounds(points: &[[f32; 2]]) -> [f32; 4] {
    let [x, y] = points[0];
    points.iter().fold([x, y, x, y], |[w, s, e, n], &[x, y]| {
        [w.min(x), s.min(y), e.max(x), n.max(y)]
    })
}

// The perimeter is the outermost chain of the very same solid lines
// used for collision, even when a new block extends the old district.
fn extent(plan: &Plan) -> [f32; 4] {
    let [x, y, ..] = plan.barriers[0];
    plan.barriers
        .iter()
        .fold([x, y, x, y], |[w, s, e, n], &[a, b, c, d]| {
            [
                w.min(a).min(c),
                s.min(b).min(d),
                e.max(a).max(c),
                n.max(b).max(d),
            ]
        })
}

fn banks(m: &mut Mesh, plan: &Plan, [west, south, east, north]: [f32; 4]) {
    let bank = &plan.north_bank;
    let top = bank.iter().map(|p| p[1]).fold(f32::NEG_INFINITY, f32::max);
    let start = m.verts.len();
    // The east side can end earlier than the shopping avenue. Follow
    // the upper envelope of the horizontal perimeter segments.
    for &[x, y, u, v] in &plan.barriers {
        if y == v
            && y > 0.
            && (y == north
                || !plan.barriers.iter().any(|&[a, b, c, d]| {
                    b == d && b > y && a.min(c) < x.max(u) && a.max(c) > x.min(u)
                }))
        {
            surface(m, [x.min(u), top, x.max(u), y], -0.055, 0xb9b6aa);
        }
    }
    surface(m, [west, south, east, -42.], -0.055, 0xb9b6aa);
    // Continue the grade along the irregular bank, including the shop row
    // opposite station lane. The solid quay faces end at the waterline.
    for pair in bank.windows(2) {
        let [[x, y], [u, v]] = [pair[0], pair[1]];
        let count = (y - v).abs().ceil().max(1.) as usize;
        let point = |i| {
            let t = i as f32 / count as f32;
            let n = y + (v - y) * t;
            [x + (u - x) * t, n, ground(n) - 0.055]
        };
        for i in 0..count {
            let a = point(i);
            let b = point(i + 1);
            quad(m, [[a[0], a[1], -2.], [b[0], b[1], -2.], b, a], 0x67696a);
            if a[1] < top || b[1] < top {
                let c = [b[0], top, ground(top) - 0.055];
                let d = [a[0], top, ground(top) - 0.055];
                if b[1] < top {
                    m.tri(super::world(a), super::world(b), super::world(c), 0xb9b6aa);
                }
                if a[1] < top {
                    m.tri(super::world(a), super::world(c), super::world(d), 0xb9b6aa);
                }
            }
        }
    }
    super::wall(
        m,
        [west, -42.],
        [east, -42.],
        [-2., ground(-42.) - 0.055],
        0x757771,
    );
    m.tile(start, jh_art::CONCRETE, 4.);
    quad(
        m,
        [
            [west, -42., -1.8],
            [east, -42., -1.8],
            [east, top, -1.8],
            [west, top, -1.8],
        ],
        0x407e8d,
    );
    for side in [-8.56, 8.56] {
        for y in -42..-10 {
            let n = y as f32;
            quad(
                m,
                [
                    [side, n, ground(n)],
                    [side, n + 1., ground(n + 1.)],
                    [side, n + 1., ground(n + 1.) - 0.72],
                    [side, n, ground(n) - 0.72],
                ],
                0x683a39,
            );
        }
    }
}

fn yodobashi(plan: &Plan) -> Option<[f32; 4]> {
    plan.buildings
        .iter()
        .find(|b| b.id == "yodobashi")
        .map(|b| bounds(&b.footprint))
}

// A mid-block crossing to the south walk is possible on the west side
// of the store. Re-evaluate it if the store rotates or the access loop
// moves. Where the walk reaches a junction, use its own crossing instead.
fn store_crossing(plan: &Plan) -> Option<(f32, f32)> {
    let [west, south, ..] = yodobashi(plan)?;
    let n = south - 4.;
    let street = plan
        .roads
        .iter()
        .filter(|r| r.kind == "local")
        .map(Section::new)
        .filter(|s| {
            s.along == 1
                && (s.start + 2. ..=s.end - 2.).contains(&n)
                && (0. ..=8.).contains(&(west - s.center - s.half))
        })
        .max_by(|a, b| a.center.total_cmp(&b.center))?;
    crossing_clear(plan, street, n).then_some((street.center, n))
}

fn crossing_clear(plan: &Plan, street: Section, n: f32) -> bool {
    (street.start + 2. ..=street.end - 2.).contains(&n)
        && plan
            .junctions
            .iter()
            .all(|&[x, y, radius]| (street.center - x).hypot(n - y) > radius + 7.)
        && plan.barriers.iter().all(|&[x, y, u, v]| {
            x.min(u) > street.center + street.half + 1.
                || x.max(u) < street.center - street.half - 1.
                || y.min(v) > n + 1.5
                || y.max(v) < n - 1.5
        })
}

// The gap between the two shelters is the pedestrian route. Use the
// island footprint and both curbs, even when the approach moves east.
struct Terminal {
    island: [f32; 4],
    west: Section,
    east: Section,
    crossing: f32,
}

fn terminal(plan: &Plan) -> Option<Terminal> {
    let island = plan.buildings.iter().find(|b| b.id == "terminal_island")?;
    let [x, y, u, v] = bounds(&island.footprint);
    let n = (y + v) * 0.5;
    let side = |edge: f32, sign: f32| {
        let gap = |s: &Section| (s.center - edge) * sign - s.half;
        plan.roads
            .iter()
            .map(Section::new)
            .filter(|s| {
                s.along == 1 && (s.start..s.end).contains(&n) && (0. ..=6.).contains(&gap(s))
            })
            .min_by(|a, b| gap(a).total_cmp(&gap(b)))
    };
    Some(Terminal {
        island: [x, y, u, v],
        west: side(x, -1.)?,
        east: side(u, 1.)?,
        crossing: n,
    })
}

impl Terminal {
    fn open(&self, plan: &Plan) -> bool {
        [self.west, self.east]
            .into_iter()
            .all(|s| crossing_clear(plan, s, self.crossing))
    }

    fn paving(&self, m: &mut Mesh, plan: &Plan) {
        let [x, y, u, v] = self.island;
        let [w, _, a, _] = self.west.pavement();
        let [b, _, e, _] = self.east.pavement();
        let start = m.verts.len();
        let station = plan
            .buildings
            .iter()
            .map(|site| bounds(&site.footprint))
            .filter(|&[_, low, end, high]| low < self.crossing && self.crossing < high && end < w)
            .map(|site| site[2])
            .fold(w - 20., f32::max);
        surface(
            m,
            [station, self.west.start, w, self.west.end],
            -0.019,
            PAVING,
        );
        surface(m, [a, y - 2., b, v + 2.], -0.019, PAVING);
        let shop = yodobashi(plan).map_or(e + 2., |site| site[0] - 2.);
        surface(m, [e, y - 2., shop, v + 2.], -0.019, PAVING);
        m.tile(start, jh_art::SIDEWALK, 3.2);
        if self.open(plan) {
            let n = self.crossing;
            for (left, right) in [(station, w), (a, x), (u, b), (e, shop)] {
                surface(m, [left, n - 0.2, right, n + 0.2], -0.004, 0xf0af3a);
            }
        }
    }
}

fn paving(m: &mut Mesh, plan: &Plan) {
    if let Some(t) = terminal(plan) {
        t.paving(m, plan);
    }
    let start = m.verts.len();
    // These separate pedestrian spaces connect the station, arcade and
    // forecourt. Ordinary sidewalks use the individual street profiles.
    for area in [
        [78., 95., 160., 118.],
        [78., 48., 151., 54.],
        [12., 118., 87., 124.],
        [13., 104., 77., 118.],
    ] {
        surface(m, area, -0.017, PAVING);
    }
    for b in &plan.rail {
        let [x, y, u, v] = bounds(&b.footprint);
        // Only the deck's shadow, never a land bridge over the river.
        if y < -42. {
            surface(m, [x, y, u, -42.], -0.035, 0x888889);
        }
        surface(m, [x, y.max(-22.), u, v], -0.035, 0x888889);
    }
    let store = yodobashi(plan);
    if let Some([x, y, u, v]) = store {
        surface(m, [x - 4., y - 7., u + 4., v + 4.], -0.017, PAVING);
    }
    for r in &plan.roads {
        Section::new(r).walks(m, r, plan);
    }
    m.tile(start, jh_art::SIDEWALK, 3.2);
    for area in [
        [134.8, 113.8, 135.2, 118.],
        [84.8, 113.8, 135.2, 114.2],
        [84.8, 114., 85.2, 121.2],
        [16., 120.8, 85., 121.2],
        [134.8, 97., 135.2, 105.45],
        [101.8, 95., 102.2, 97.4],
        [102., 97., 135.2, 97.4],
    ] {
        surface(m, area, -0.004, 0xf0af3a);
    }
    if let Some([x, y, u, v]) = store {
        for area in [
            [x - 2., y - 4.2, u, y - 3.8],
            [x - 2.2, y - 4., x - 1.8, v + 2.],
            [x - 2., v + 1.6, u, v + 2.],
        ] {
            surface(m, area, -0.004, 0xf0af3a);
        }
    }
    surface(m, [13., 122.4, 82., 124.], -0.009, 0x80786c);
    surface(m, [78., 95., 151., 96.2], -0.008, 0xa1998d);
}

fn roads(m: &mut Mesh, plan: &Plan) {
    let start = m.verts.len();
    for r in &plan.roads {
        if r.kind == "access" {
            continue;
        }
        let [x, y, u, v] = Section::new(r).pavement();
        surface(m, [x, y, u, v], 0., ASPHALT);
        for b in &plan.rail {
            let [a, c, e, n] = bounds(&b.footprint);
            let overlap = [x.max(a), y.max(c), u.min(e), v.min(n)];
            if overlap[0] < overlap[2] && overlap[1] < overlap[3] {
                surface(m, overlap, 0.005, 0x343e50);
            }
        }
    }
    // Match the circular fillets used for wider turns. Slice across the
    // grade so the south apron cannot form a hump at the bridge approach.
    for &[x, y, r] in &plan.junctions {
        let width = |dy: f32| (r * r - dy * dy).max(0.).sqrt();
        let mut a = -r;
        while a < r {
            let b = (a + 0.5).min(r);
            let point =
                |t: f32, side: f32| super::world([x + side * width(t), y + t, ground(y + t)]);
            let [p, q, s, t] = [point(a, -1.), point(a, 1.), point(b, 1.), point(b, -1.)];
            if a > -r {
                m.tri(p, q, s, ASPHALT);
            }
            if b < r {
                m.tri(p, s, t, ASPHALT);
            }
            a = b;
        }
    }
    m.tile(start, jh_art::ASPHALT, 5.);
    for r in &plan.roads {
        match (r.kind, r.id) {
            ("access", "station_lane") => lane(m, r, plan),
            ("access", "frontage") => frontage(m, r, plan),
            ("access", _) => {
                let tile = m.verts.len();
                surface(m, Section::new(r).pavement(), 0.006, 0x92928d);
                m.tile(tile, jh_art::SIDEWALK, 1.25);
            }
            _ => Section::new(r).detail(m, r, plan),
        }
    }
}

fn bollard(m: &mut Mesh, x: f32, y: f32) {
    let w = BOLLARD_HALF;
    let z = ground(y);
    cuboid(m, [x - w, y - w, z - 0.06], [x + w, y + w, z + 0.75], STEEL);
    cuboid(
        m,
        [x - w, y - w, z + 0.75],
        [x + w, y + w, z + 0.86],
        0xf3d080,
    );
    cuboid(
        m,
        [x - w, y - w, z + 0.86],
        [x + w, y + w, z + 0.94],
        0xa8b6be,
    );
}

// The open south crossing and the frontage share a single paved lane.
// Stop curb lines at the turn to keep the path clear in both directions.
fn lane(m: &mut Mesh, r: &Street, plan: &Plan) {
    let [x, y] = r.points[0];
    let end = r.points[1][1];
    let turn = r.points.last().unwrap()[1];
    let curb = r.width * 0.5;
    let half = plan
        .roads
        .iter()
        .find(|road| road.id == "return")
        .unwrap()
        .width
        * 0.5;
    let start = y + half;
    let tile = m.verts.len();
    surface(m, [x - curb, start, x + curb, turn], 0.006, 0x92928d);
    m.tile(tile, jh_art::SIDEWALK, 1.25);
    for side in [-1., 1.] {
        let edge = x + curb * side;
        let to = if side < 0. { turn - 5. } else { turn + curb };
        surface(m, [edge - 0.1, start, edge + 0.1, to], 0.015, STEEL);
    }
    let bars = (half * 2. / 0.90).floor() as usize;
    for i in 0..bars {
        let n = y + (i as f32 - (bars as f32 - 1.) * 0.5) * 0.90;
        surface(m, [x - curb, n - 0.225, x + curb, n + 0.225], 0.02, PAINT);
    }
    // Put the lamps on the protected posts. The gaps are driveable
    // wherever the plan supplies no physical post or barrier.
    let mut next = start + 10.;
    let mut posts: Vec<_> = plan
        .bollards
        .iter()
        .copied()
        .filter(|&[a, n]| (x + curb..=x + curb + 1.).contains(&a) && n < end)
        .collect();
    posts.sort_by(|a, b| a[1].total_cmp(&b[1]));
    for [pole, n] in posts {
        if n < next {
            continue;
        }
        cuboid(
            m,
            [pole - 0.065, n - 0.065, 0.9],
            [pole + 0.065, n + 0.065, 4.4],
            STEEL,
        );
        cuboid(
            m,
            [pole - 0.84, n - 0.19, 4.29],
            [pole + 0.12, n + 0.19, 4.5],
            STEEL,
        );
        cuboid(
            m,
            [pole - 0.8, n - 0.16, 4.23],
            [pole - 0.2, n + 0.16, 4.29],
            0xffe9ae,
        );
        next = n + 16.;
    }
    // Suspend the light from the end wall behind the crossing.
    let pole = x + curb;
    let Some(n) = plan
        .buildings
        .iter()
        .map(|b| bounds(&b.footprint))
        .filter(|&[a, _, u, b]| a < pole - 2.6 && pole <= u && b <= y - half && b >= y - half - 6.)
        .map(|b| b[3] + 0.3)
        .next()
    else {
        return;
    };
    cuboid(m, [pole - 0.2, n - 0.4, 4.44], [pole, n, 4.6], STEEL);
    cuboid(
        m,
        [pole - 2., n - 0.1, 4.44],
        [pole, n + 0.1, 4.6],
        0x657276,
    );
    cuboid(
        m,
        [pole - 2.58, n - 0.18, 4.19],
        [pole - 1.23, n + 0.18, 4.76],
        0x242f36,
    );
    for (i, light) in [0x42555d, 0x42555d, 0xff5941].into_iter().enumerate() {
        let a = pole - 1.45 - i as f32 * 0.45;
        cuboid(
            m,
            [a - 0.13, n + 0.18, 4.34],
            [a + 0.13, n + 0.22, 4.6],
            light,
        );
    }
}

fn frontage(m: &mut Mesh, r: &Street, plan: &Plan) {
    let [west, n] = r.points[0];
    let east = r.points.last().unwrap()[0];
    let approach = plan
        .roads
        .iter()
        .find(|road| road.id == "arcade")
        .map_or(west, |road| west + road.width * 0.5);
    let half = r.width * 0.5;
    let south = n - half;
    let start = m.verts.len();
    surface(m, [approach, south, east + half, n + half], 0.006, 0x92928d);
    m.tri(
        super::world([east - 5., south, 0.006]),
        super::world([east - half, n - 5., 0.006]),
        super::world([east - half, south, 0.006]),
        0x92928d,
    );
    m.tile(start, jh_art::SIDEWALK, 1.25);
    let start = m.verts.len();
    let [a, b, c, d] = plan.loading_bay;
    quad(m, plan.loading_bay.map(|[x, y]| [x, y, 0.008]), 0x777c7b);
    m.tile(start, jh_art::SIDEWALK, 1.25);
    for (x, u) in [(approach, a[0]), (d[0], east - 5.)] {
        surface(m, [x, south - 0.10, u, south + 0.10], 0.016, STEEL);
    }
    surface(
        m,
        [approach, n + half - 0.1, east + half, n + half + 0.1],
        0.016,
        STEEL,
    );
    // A parallel loading space. The tactile paving leads to a marked
    // crossing rather than ending in the middle of the vehicle path.
    for x in [b[0], c[0] - 0.12] {
        surface(m, [x, b[1] + 0.18, x + 0.12, south - 0.18], 0.017, PAINT);
    }
    for i in 0..8 {
        let x = b[0] + 0.25 + i as f32 * 1.9;
        surface(m, [x, south - 0.15, x + 1., south], 0.017, PAINT);
    }
    for i in 0..6 {
        let y = south + 0.22 + i as f32 * 0.81;
        surface(m, [133., y, 137., y + 0.41], 0.019, PAINT);
    }
}

// Signal masts use the exported posts at intersections. A change to
// Showa or the station cross street must also move their ground contacts.
fn signals(m: &mut Mesh, plan: &Plan) {
    for &[x, n] in &plan.bollards {
        let Some(axis) = plan
            .roads
            .iter()
            .filter(|r| matches!(r.id, "east" | "showa") || r.kind == "arterial")
            .map(Section::new)
            .find(|axis| {
                axis.along == 1
                    && (axis.half..=axis.half + 2.5).contains(&(x - axis.center).abs())
                    && plan.junctions.iter().any(|&[a, b, _]| {
                        a == axis.center
                            && (axis.start..=axis.end).contains(&b)
                            && (4.5..=10.).contains(&(b - n).abs())
                    })
            })
        else {
            continue;
        };
        let side = (axis.center - x).signum();
        let mid = x + side * 3.35;
        cuboid(m, [x - 0.10, n - 0.10, 0.9], [x + 0.1, n + 0.1, 5.3], STEEL);
        cuboid(m, [x, n - 0.065, 5.17], [mid, n + 0.065, 5.31], STEEL);
        cuboid(
            m,
            [mid - 0.79, n - 0.16, 4.52],
            [mid + 0.79, n + 0.16, 5.17],
            0x24353a,
        );
        for i in -1..=1 {
            let u = mid + i as f32 * 0.48;
            cuboid(
                m,
                [u - 0.16, n - 0.19, 4.68],
                [u + 0.16, n + 0.19, 5.],
                if i == -1 { 0x74e8bc } else { 0x475357 },
            );
        }
    }
}

// The edge of the taxi rank on the station side is a closed rectangle.
// Draw the shelter only when its entire enclosure has collision.
fn taxi_rank(m: &mut Mesh, plan: &Plan) {
    for &[x, y, u, v] in &plan.barriers {
        if y != v || u - x != 4.5 {
            continue;
        }
        let top = y + 19.;
        let Some(curb) = plan
            .roads
            .iter()
            .map(Section::new)
            .filter(|s| s.along == 1 && s.start < top && s.end > y)
            .map(|s| s.center - s.half)
            .find(|edge| (1.0..=5.0).contains(&(edge - u)))
        else {
            continue;
        };
        if ![[u, y, u, top], [u, top, x, top], [x, top, x, y]]
            .iter()
            .all(|e| plan.barriers.contains(e))
        {
            continue;
        }
        let start = m.verts.len();
        surface(m, [x, y, curb, top], -0.015, PAVING);
        m.tile(start, jh_art::SIDEWALK, 3.2);
        let support = u - 1.5;
        for n in [y + 0.5, y + 6.5, y + 12.5, y + 18.5] {
            cuboid(
                m,
                [support - 0.12, n - 0.12, -0.04],
                [support + 0.12, n + 0.12, 3.25],
                STEEL,
            );
            cuboid(m, [x + 0.12, n - 0.12, 3.03], [u, n + 0.12, 3.22], STEEL);
        }
        cuboid(m, [x, y, 3.24], [u, top, 3.51], 0x51828b);
        super::sign(
            m,
            [x + 0.1, y - 0.1],
            [u, y - 0.1],
            [2.45, 3.2],
            "TAXI",
            PAINT,
            0x1c505e,
        );
        for n in [y + 1.5, y + 7.5, y + 13.5] {
            cuboid(m, [x + 1.45, n, 0.28], [x + 2.45, n + 3.6, 0.61], 0xa78463);
            cuboid(m, [x + 1.45, n, 0.55], [x + 1.62, n + 3.6, 1.21], STEEL);
            surface(m, [u + 0.1, n - 0.4, curb - 0.05, n - 0.24], 0.01, PAINT);
        }
        surface(m, [u + 0.15, y + 1.1, u + 0.3, top], 0.01, PAINT);
    }
}

// Inward chevrons identify a closure at a distance. Mount the board on
// the actual transverse barrier, never on a free end of a street strip.
fn closures(m: &mut Mesh, plan: &Plan) {
    for r in &plan.roads {
        let axis = Section::new(r);
        for (end, toward) in [(axis.start, 1.), (axis.end, -1.)] {
            let covered = plan.barriers.iter().any(|&[x, y, u, v]| {
                let (a, b) = ([x, y], [u, v]);
                let (lo, hi) = (a[axis.across], b[axis.across]);
                a[axis.along] == end
                    && b[axis.along] == end
                    && lo.min(hi) <= axis.center - 1.5
                    && lo.max(hi) >= axis.center + 1.5
            });
            if !covered {
                continue;
            }
            let point = |t, h, inset: f32| {
                let [x, n] = axis.point(end + toward * inset, t);
                [x, n, ground(n) + h]
            };
            quad(
                m,
                [
                    point(-1.5, 0.46, 0.08),
                    point(1.5, 0.46, 0.08),
                    point(1.5, 1.18, 0.08),
                    point(-1.5, 1.18, 0.08),
                ],
                0x243039,
            );
            for start in [-1.4_f32, -0.77, 0.77, 1.4] {
                let arm = start.signum();
                for h in [0.5, 1.14] {
                    quad(
                        m,
                        [
                            point(start, h, 0.10),
                            point(start - 0.33 * arm, h, 0.10),
                            point(start - 0.64 * arm, 0.82, 0.10),
                            point(start - 0.31 * arm, 0.82, 0.10),
                        ],
                        0xffbd4e,
                    );
                }
            }
        }
    }
}

fn fence(m: &mut Mesh, [x, y, u, v]: [f32; 4], [west, south, east, north]: [f32; 4], plan: &Plan) {
    let run = (u - x).hypot(v - y);
    let bridge = x == u && x.abs() == 8.56;
    let outside = (x == u && (x == west || x == east || y.max(v) == north))
        || (y == v && (y == south || y == north || (y > 0. && x.max(u) == east)));
    let inner = !outside && y.min(v) > 0.;
    let pieces = (run / if inner || bridge { 2. } else { 3.5 }).ceil() as usize;
    let point = |i| {
        let t = i as f32 / pieces as f32;
        let n = y + (v - y) * t;
        [x + (u - x) * t, n, ground(n)]
    };
    let rail = if bridge {
        0xa44f43
    } else if inner {
        0x839598
    } else {
        STEEL
    };
    let w = if outside { 0.07 } else { BARRIER_HALF }.min(run * 0.5);
    let h = if inner { 0.86 } else { 1.1 };
    for i in 0..=pieces {
        let [a, b, c] = point(i);
        // Use existing station posts where possible. Trim the end posts
        // to the collision segment, including at short driveway openings.
        if !plan
            .bollards
            .iter()
            .any(|&[p, q]| (a - p).hypot(b - q) < 1.5)
        {
            let tangent = [(u - x) / run, (v - y) / run];
            let corner = |along: f32, across| {
                [
                    a + along * tangent[0] - across * tangent[1],
                    b + along * tangent[1] + across * tangent[0],
                ]
            };
            let l = if i == 0 { 0. } else { -w };
            let r = if i == pieces { 0. } else { w };
            super::prism(
                m,
                &[corner(l, -w), corner(r, -w), corner(r, w), corner(l, w)],
                [c - 0.06, c + h],
                rail,
            );
        }
        if i == pieces {
            break;
        }
        let [d, e, f] = point(i + 1);
        for lift in [0.23, h - 0.19] {
            let thickness = if inner {
                0.075
            } else if outside {
                0.22
            } else {
                0.16
            };
            let color = if outside {
                if i % 2 == 0 { 0xc7543b } else { PAINT }
            } else {
                rail
            };
            quad(
                m,
                [
                    [a, b, c + lift],
                    [d, e, f + lift],
                    [d, e, f + lift + thickness],
                    [a, b, c + lift + thickness],
                ],
                color,
            );
        }
    }
}

pub(super) fn build(m: &mut Mesh, plan: &Plan) {
    let bounds = extent(plan);
    banks(m, plan, bounds);
    paving(m, plan);
    roads(m, plan);
    signals(m, plan);
    closures(m, plan);
    taxi_rank(m, plan);
    planting::build(m, plan);
    for &ends in &plan.barriers {
        fence(m, ends, bounds, plan);
    }
    for &[x, y] in &plan.bollards {
        bollard(m, x, y);
    }
}
