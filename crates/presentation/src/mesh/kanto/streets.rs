// SPDX-License-Identifier: GPL-3.0-only
//! Streets and pedestrian margins use the same plan as the collision model.
use super::{Mesh, cuboid, quad};
use simulation::akiba::{BARRIER_HALF, BOLLARD_HALF, Plan, Street, ground};

const ASPHALT: u32 = 0x505968;
const PAINT: u32 = 0xf2eee2;
const STEEL: u32 = 0x556a74;
const PAVING: u32 = 0xd8d1c1;

// All streets in the pilot run east or north. Split even the transverse
// paint into the same one-metre strips on the eased approach to the bridge.
fn surface(m: &mut Mesh, [x, mut y, u, v]: [f32; 4], lift: f32, tint: u32) {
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

fn banks(m: &mut Mesh, plan: &Plan) {
    let bank = &plan.north_bank;
    let west = bank[0][0];
    let east = bank.last().unwrap()[0];
    let top = bank.iter().map(|p| p[1]).fold(f32::NEG_INFINITY, f32::max);
    let start = m.verts.len();
    surface(m, [west, top, east, 240.], -0.055, 0xb9b6aa);
    surface(m, [west, -72., east, -42.], -0.055, 0xb9b6aa);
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

fn paving(m: &mut Mesh, plan: &Plan) {
    let start = m.verts.len();
    for area in [
        [78., 95., 160., 118.],
        [78., 48., 151., 54.],
        [12., 118., 87., 124.],
    ] {
        surface(m, area, -0.017, PAVING);
    }
    for b in &plan.rail {
        let [x, y] = b.footprint[0];
        let [u, v] = b.footprint[2];
        // Only the deck's shadow, never a land bridge over the river.
        if y < -42. {
            surface(m, [x, y, u, -42.], -0.035, 0x888889);
        }
        surface(m, [x, y.max(-22.), u, v], -0.035, 0x888889);
    }
    for r in &plan.roads {
        let [x, y] = r.points[0];
        let [u, v] = *r.points.last().unwrap();
        let margin = match r.id {
            "chuo" => 1.56,
            "station_lane" => 2.,
            _ => 1.8,
        };
        let half = r.width * 0.5 + margin;
        let [w, d] = if x == u { [half, 0.] } else { [0., half] };
        surface(m, [x - w, y - d, u + w, v + d], -0.022, PAVING);
    }
    m.tile(start, jh_art::SIDEWALK, 3.2);
    for area in [
        [134.8, 106., 135.2, 118.],
        [84.8, 105.8, 135.2, 106.2],
        [84.8, 106., 85.2, 121.2],
        [16., 120.8, 85., 121.2],
        [101.8, 95., 102.2, 106.],
    ] {
        surface(m, area, -0.004, 0xf0af3a);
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
        let [x, y] = r.points[0];
        let [u, v] = *r.points.last().unwrap();
        let half = r.width * 0.5;
        let [w, d] = if x == u { [half, 0.] } else { [0., half] };
        surface(m, [x - w, y - d, u + w, v + d], 0., ASPHALT);
        for b in &plan.rail {
            let [a, c] = b.footprint[0];
            let [e, n] = b.footprint[2];
            let overlap = [
                (x - w).max(a),
                (y - d).max(c),
                (u + w).min(e),
                (v + d).min(n),
            ];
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
        match r.kind {
            "access" => lane(m, r, plan),
            "service" => (),
            _ => markings(m, r, plan),
        }
    }
}

fn markings(m: &mut Mesh, r: &Street, plan: &Plan) {
    let a = r.points[0];
    let b = *r.points.last().unwrap();
    let axis = usize::from(a[0] == b[0]);
    let cross = 1 - axis;
    let line = |m: &mut Mesh, start: f32, end: f32, offset: f32, width: f32, tint: u32| {
        let lo = a[cross] + offset - width * 0.5;
        let hi = lo + width;
        let rect = if axis == 1 {
            [lo, start, hi, end]
        } else {
            [start, lo, end, hi]
        };
        surface(m, rect, 0.015, tint);
    };
    let mut breaks: Vec<_> = plan
        .junctions
        .iter()
        .filter(|j| j[cross] == a[cross] && (a[axis]..=b[axis]).contains(&j[axis]))
        .map(|j| (j[axis], j[2] + 1.))
        .collect();
    breaks.sort_by(|p, q| p.0.total_cmp(&q.0));
    breaks.push((b[axis], 0.));
    let wide = r.kind == "arterial";
    let mut start = a[axis];
    for (at, pad) in breaks {
        let end = at - pad;
        if end > start + 2. {
            for side in [-1., 1.] {
                line(m, start, end, side * (r.width * 0.5 - 0.35), 0.13, 0xdad8ce);
            }
            let zebra = wide && pad > 0. && end - start > 12.;
            let paint_end = if zebra { end - 4.2 } else { end };
            let mut s = start;
            while s < paint_end {
                if wide {
                    for offset in [-0.25 * r.width, 0.25 * r.width] {
                        line(m, s, (s + 3.).min(paint_end), offset, 0.18, PAINT);
                    }
                } else {
                    line(m, s, (s + 2.).min(end), 0., 0.17, 0xdad8ce);
                }
                s += if wide { 6. } else { 5. };
            }
            if wide {
                line(m, start, paint_end, 0., 0.17, 0xf5ae42);
                if zebra {
                    for i in -6..6 {
                        line(m, end - 3., end, i as f32 + 0.5, 0.45, PAINT);
                    }
                    line(m, end - 4.2, end - 3.8, -3.4, 6.6, PAINT);
                }
            }
        }
        start = at + pad;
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

// Station lane is paved flush to both walks. The north end terminates at
// the pedestrian rail, while the south end opens onto a marked crossing.
fn lane(m: &mut Mesh, r: &Street, plan: &Plan) {
    let [x, y] = r.points[0];
    let end = r.points.last().unwrap()[1];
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
    surface(m, [x - curb, start, x + curb, end], 0., 0x92928d);
    m.tile(tile, jh_art::SIDEWALK, 1.25);
    for side in [-1., 1.] {
        let edge = x + curb * side;
        surface(m, [edge - 0.1, start, edge + 0.1, end], 0.012, STEEL);
    }
    for i in 0..5 {
        let n = y - half + 1.6 * i as f32;
        surface(m, [x - curb - 0.1, n, x + curb + 0.1, n + 0.9], 0.02, PAINT);
    }
    let pole = x + curb + 0.52;
    let mut n = start + 12.;
    while n < end + 9. {
        cuboid(
            m,
            [pole - 0.065, n - 0.065, -0.03],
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
        n += 17.;
    }
    for n in [start + 8.5, end - 1.5] {
        cuboid(
            m,
            [pole - 0.36, n - 0.66, -0.03],
            [pole + 0.36, n + 0.66, 0.36],
            0x947e68,
        );
        cuboid(
            m,
            [pole - 0.31, n - 0.6, 0.36],
            [pole + 0.31, n + 0.6, 0.86],
            0x4e7654,
        );
        cuboid(
            m,
            [pole - 0.27, n - 0.48, 0.86],
            [pole + 0.25, n + 0.44, 1.09],
            0x87a651,
        );
    }
    let n = y - half - 1.;
    cuboid(
        m,
        [pole - 0.09, n - 0.09, ground(n) - 0.05],
        [pole + 0.09, n + 0.09, 4.6],
        STEEL,
    );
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

fn fence(m: &mut Mesh, [x, y, u, v]: [f32; 4]) {
    let run = (u - x).hypot(v - y);
    let inner = y.min(v) > 0. && y.max(v) < 240. && x.min(u) > -120. && x.max(u) < 240.;
    let bridge = x == u && x.abs() == 8.56;
    let outside = (x == u && (x == -120. || x == 240.)) || (y == v && (y == -72. || y == 240.));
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
    let w = BARRIER_HALF;
    let h = if inner { 0.86 } else { 1.1 };
    for i in 0..=pieces {
        let [a, b, c] = point(i);
        if !(x == 78. && u == 78. && (98.0..=118.0).contains(&b)) {
            cuboid(m, [a - w, b - w, c - 0.06], [a + w, b + w, c + h], rail);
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
    banks(m, plan);
    paving(m, plan);
    roads(m, plan);
    for &ends in &plan.barriers {
        fence(m, ends);
    }
    for &[x, y] in &plan.bollards {
        bollard(m, x, y);
    }
}
