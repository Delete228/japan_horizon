// SPDX-License-Identifier: GPL-3.0-only
//! The two shared lanes between JR, the market and the shop windows.
use super::{Mesh, PAINT, PAVING, Plan, STEEL, Street, bounds, cuboid, quad, surface};
use simulation::akiba::ground;

fn site(plan: &Plan, id: &str) -> Option<[f32; 4]> {
    plan.buildings
        .iter()
        .find(|b| b.id == id)
        .map(|b| bounds(&b.footprint))
}

pub(super) fn paving(m: &mut Mesh, plan: &Plan) {
    let (
        Some([west, base, end, shops]),
        Some([arcade, low, east, _]),
        Some([_, jr, wall, _]),
        Some([left, market, right, _]),
        Some([atre, ..]),
        Some(front),
    ) = (
        site(plan, "radio_kaikan"),
        site(plan, "namco"),
        site(plan, "station"),
        site(plan, "radio_center"),
        site(plan, "atre"),
        plan.roads.iter().find(|r| r.id == "frontage"),
    )
    else {
        return;
    };

    // The alley behind the shops reaches the protective rail at namco.
    let alley = plan
        .barriers
        .iter()
        .find(|&&[x, _, u, v]| x == east && u == east && v == low)
        .map_or(low - 6., |b| b[1]);
    let rear = plan
        .buildings
        .iter()
        .map(|b| bounds(&b.footprint))
        .filter(|&[x, y, _, v]| x == west && y < alley && v > alley)
        .map(|b| b[2])
        .fold(west, f32::max);
    let south = front.points[0][1] - front.width * 0.5;
    let start = m.verts.len();
    for area in [
        [west, shops, wall, jr],
        [rear, alley, east, base.min(low)],
        [left - 1., jr, atre, market],
        [left, south - 1.5, west - 1., jr],
    ] {
        surface(m, area, -0.017, PAVING);
    }
    m.tile(start, jh_art::SIDEWALK, 3.2);

    let gate = arcade + 4.;
    let turn = atre - 2.;
    let aisle = (jr + market) * 0.5;
    let door = end - 9.;
    for area in [
        [gate - 0.2, jr - 4.2, gate + 0.2, jr],
        [turn - 0.2, jr - 4.2, gate + 0.2, jr - 3.8],
        [turn - 0.2, jr - 4., turn + 0.2, aisle + 0.2],
        [left + 3., aisle - 0.2, turn, aisle + 0.2],
        [gate - 0.2, shops + 2., gate + 0.2, south - 0.05],
        [door - 0.2, shops, door + 0.2, shops + 2.4],
        [door, shops + 2., gate + 0.2, shops + 2.4],
    ] {
        surface(m, area, -0.004, 0xf0af3a);
    }
    surface(m, [left, market - 1.6, right, market], -0.009, 0x80786c);
    surface(m, [west, shops, east, shops + 1.2], -0.008, 0xa1998d);
}

// Offset both arms by the same normal distance. Solve for the shared
// corner of their offset lines so neither the bars nor the apron tear.
pub(super) fn lane(m: &mut Mesh, r: &Street, plan: &Plan) {
    let [x, y] = r.points[0];
    let end = r.points[1][1];
    let turn = r.points.last().unwrap()[1];
    let curb = r.width * 0.5;
    let Some(road) = plan.roads.iter().find(|road| road.id == "return") else {
        return;
    };
    let Some(node) = road.points.windows(3).find(|p| p[1] == [x, y]) else {
        return;
    };
    let half = road.width * 0.5;
    let slope = |[a, b]: [f32; 2]| (b - y) / (a - x);
    let (west, east) = (slope(node[0]), slope(node[2]));
    let edge = |t: f32| {
        let joint = -t * (west + east) / (west.hypot(1.) + east.hypot(1.));
        let point = |d: f32, k: f32| [x + d, y + k * d + t * k.hypot(1.)];
        [point(-curb, west), point(joint, west), point(curb, east)]
    };
    let strip = |m: &mut Mesh, a: [[f32; 2]; 3], b: [[f32; 2]; 3], lift: f32, tint| {
        if west == 0. && east == 0. {
            surface(m, [a[0][0], a[0][1], b[2][0], b[2][1]], lift, tint);
        } else {
            for i in 0..2 {
                quad(
                    m,
                    [a[i], a[i + 1], b[i + 1], b[i]].map(|[u, n]| [u, n, ground(n) + lift]),
                    tint,
                );
            }
        }
    };
    let mouth = edge(half);
    let tile = m.verts.len();
    strip(m, mouth, mouth.map(|[u, _]| [u, turn]), 0.006, 0x92928d);
    m.tile(tile, jh_art::SIDEWALK, 1.25);
    for ([u, start], to) in [(mouth[0], turn - r.width), (mouth[2], turn + curb)] {
        surface(m, [u - 0.1, start, u + 0.1, to], 0.015, STEEL);
    }
    let bars = (road.width / 0.90).floor() as usize;
    for i in 0..bars {
        let t = if west == 0. && east == 0. {
            (i as f32 - (bars as f32 - 1.) * 0.5) * 0.90
        } else {
            (road.width - 0.45) * (i as f32 / (bars - 1) as f32 - 0.5)
        };
        strip(m, edge(t - 0.225), edge(t + 0.225), 0.02, PAINT);
    }
    let start = mouth[1][1];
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

pub(super) fn frontage(m: &mut Mesh, r: &Street, plan: &Plan) {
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
        super::super::world([east - r.width, south, 0.006]),
        super::super::world([east - half, n - r.width, 0.006]),
        super::super::world([east - half, south, 0.006]),
        0x92928d,
    );
    m.tile(start, jh_art::SIDEWALK, 1.25);
    let start = m.verts.len();
    let [a, b, c, d] = plan.loading_bay;
    quad(m, plan.loading_bay.map(|[x, y]| [x, y, 0.008]), 0x777c7b);
    m.tile(start, jh_art::SIDEWALK, 1.25);
    for (x, u) in [(approach, a[0]), (d[0], east - r.width)] {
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
    let Some([arcade, ..]) = site(plan, "namco") else {
        return;
    };
    for i in 0..6 {
        let y = south + 0.22 + i as f32 * 0.81;
        surface(m, [arcade + 2., y, arcade + 6., y + 0.41], 0.019, PAINT);
    }
}
