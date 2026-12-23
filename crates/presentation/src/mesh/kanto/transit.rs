// SPDX-License-Identifier: GPL-3.0-only
//! Rail decks, the buildings they carry and the occupied bays below them.
use super::{Mesh, cuboid, quad, shell, sign, world};
use glam::Vec3;
use jh_art::{
    AD_H01, AD_H02, AD_H03, AD_H08, AD_P01, AD_P02, AD_P04, DOOR_01, SHOP_01, SHOP_02, WINDOW_03,
};
use simulation::akiba::{Building, PIER_HALF, Plan, ground};

const STEEL: u32 = 0x435966;
const CONCRETE: u32 = 0xafb8b6;
const CREAM: u32 = 0xf8ecd2;
const GLASS: u32 = 0x325060;

pub(super) fn build(m: &mut Mesh, plan: &Plan) {
    let mut cafe_index = 0;
    for site in &plan.buildings {
        match site.id {
            "station" | "atre" => station(m, site),
            "radio_center" => market(m, site),
            "yodobashi" => store(m, site),
            "terminal_island" => boarding_island(m, site),
            id if id.starts_with("walk_column_") => shell(m, site, CONCRETE),
            id if id.starts_with("walk_landing_") => {
                shell(m, site, 0x667375);
                for edge in 0..4 {
                    let f = Face::new(site, edge);
                    f.decal(
                        m,
                        [0.17, 0.15, f.width - 0.17, 3.11],
                        0.05,
                        DOOR_01,
                        0xc3d4d4,
                    );
                    f.panel(m, [0., 3.23, f.width, 3.68], 0.09, 0x286754);
                    f.panel(m, [0.14, 3.81, f.width - 0.14, 6.67], 0.07, GLASS);
                }
            }
            id if id.starts_with("sobu_shops_") => sobu_shops(m, site),
            id if id.starts_with("station_bays_") => station_shops(m, site),
            id if id.starts_with("under_rail_") => {
                cafe(m, site, cafe_index);
                cafe_index += 1;
            }
            _ => {}
        }
    }
    for span in &plan.rail {
        deck(m, span);
        if span.id == "sobu" {
            roof_supports(m, plan, span);
        }
    }
    let showa = plan.upper.iter().find(|b| b.id == "showa_upper");
    for &[x, y] in &plan.piers {
        // At a stacked crossing only the lower deck can carry a ground pier.
        let deck = plan
            .rail
            .iter()
            .filter(|b| {
                let [w, s] = b.footprint[0];
                let [e, n] = b.footprint[2];
                x >= w && x <= e && y >= s && y <= n
            })
            .min_by(|a, b| a.base.total_cmp(&b.base))
            .or_else(|| {
                showa.filter(|b| {
                    let [west, south] = b.footprint[0];
                    let [east, north] = b.footprint[2];
                    (west - 2.5..=east + 2.5).contains(&x) && (south..=north).contains(&y)
                })
            })
            .expect("pier outside the transit structures");
        let bottom = ground(y + PIER_HALF);
        cuboid(
            m,
            [x - PIER_HALF, y - PIER_HALF, bottom],
            [x + PIER_HALF, y + PIER_HALF, bottom + 0.7],
            0x697f86,
        );
        // The road deck bears on a crosshead between the two sidewalks.
        // Railway columns bear directly on the underside of their deck.
        let cap = if deck.id == "showa_upper" {
            deck.base - 2.1
        } else {
            deck.base
        };
        cuboid(
            m,
            [x - 0.68, y - 0.68, bottom + 0.7],
            [x + 0.68, y + 0.68, cap - 0.8],
            CONCRETE,
        );
        cuboid(
            m,
            [x - 1., y - 1., cap - 0.8],
            [x + 1., y + 1., cap],
            0x85999b,
        );
        if deck.id == "showa_upper" || (deck.id == "sobu" && x >= 184.) {
            for delta in [-0.7, 0.7] {
                for (h, color) in [(0.78, 0x34434b), (1.12, 0xffbe49), (1.46, 0x34434b)] {
                    panel(
                        m,
                        [x - 0.67, y + delta],
                        [x + 0.67, y + delta],
                        [h, h + 0.34],
                        color,
                    );
                }
            }
        }
    }
    for site in &plan.upper {
        match site.id {
            "atre_upper" => atrium(m, site),
            "plaza_walk" => {
                shell(m, site, 0xe2e1d6);
                for edge in [1, 3] {
                    let f = Face::new(site, edge);
                    let z = site.height;
                    f.panel(m, [0., z, f.width, z + 0.94], 0.06, 0x728c94);
                    f.panel(m, [0., z + 0.94, f.width, z + 1.04], 0.08, CREAM);
                    f.panel(m, [0., 0.07, f.width, 0.19], 0.08, STEEL);
                    let mut d = 0.;
                    while d + 0.11 < f.width {
                        f.panel(m, [d, z, d + 0.11, z + 0.94], 0.1, STEEL);
                        d += 2.8;
                    }
                }
            }
            "atre_south" | "atre_north" => stepped_wing(m, site),
            "showa_upper" => expressway(m, site, plan),
            "hotel_upper" => {
                let track = plan
                    .rail
                    .iter()
                    .find(|r| r.id == "yamanote")
                    .expect("hotel needs the Yamanote deck");
                hotel(m, site, track.base + track.height);
            }
            _ => shell(m, site, CONCRETE),
        }
    }
}

// Left and right are as seen from the street.
fn panel(m: &mut Mesh, [x, y]: [f32; 2], [u, v]: [f32; 2], [z, h]: [f32; 2], color: u32) {
    quad(m, [[x, y, z], [u, v, z], [u, v, h], [x, y, h]], color);
}

fn deck(m: &mut Mesh, b: &Building) {
    shell(m, b, STEEL);
    let [x, y] = b.footprint[0];
    let [u, v] = b.footprint[2];
    let top = b.base + b.height;
    let (start, end, left, right) = if b.id == "sobu" {
        (x, u, y, v)
    } else {
        (y, v, x, u)
    };
    let point = |s, t, z| if b.id == "sobu" { [s, t, z] } else { [t, s, z] };
    if b.id == "sobu" {
        // A deep green web and paired flanges frame the west openings.
        // Keep the lowest beams above the 11.6 m tenant roofs.
        for edge in [left - 0.08, right + 0.08] {
            cuboid(
                m,
                [start, edge - 0.12, b.base - 0.21],
                [86., edge + 0.12, top + 0.09],
                0x357565,
            );
            for level in [b.base - 0.23, top - 0.06] {
                cuboid(
                    m,
                    [start, edge - 0.25, level],
                    [86., edge + 0.25, level + 0.16],
                    0x244e45,
                );
            }
            for i in 0..51 {
                let x = start + 1. + i as f32 * 4.;
                cuboid(
                    m,
                    [x, edge - 0.21, b.base - 0.08],
                    [x + 0.12, edge + 0.21, top],
                    0x548779,
                );
            }
        }
        for (w, e) in [(-103., -85.), (-62., -42.), (-13., 13.)] {
            for i in 0..5 {
                let n = left + 1. + i as f32 * 4.;
                cuboid(m, [w, n, b.base - 0.6], [e, n + 0.4, b.base], 0x334a46);
                for x in [w + 3., e - 3.] {
                    cuboid(
                        m,
                        [x - 0.8, n, b.base - 0.68],
                        [x + 0.8, n + 0.4, b.base - 0.6],
                        0xffebc2,
                    );
                }
            }
        }
        // Through the underpass, ribs and lights continue across the
        // pedestrian walk and above both open street crossings.
        for t in [left + 0.67, left + 5.7, right - 5.7, right - 0.67] {
            cuboid(
                m,
                point(182., t - 0.22, b.base - 0.59),
                point(end, t + 0.22, b.base),
                0x2b4046,
            );
        }
        let mut x = 184.;
        while x + 0.55 < end {
            cuboid(
                m,
                point(x, left + 0.3, b.base - 0.76),
                point(x + 0.42, right - 0.3, b.base - 0.59),
                0x667e7c,
            );
            for t in [left + 3., right - 3.] {
                cuboid(
                    m,
                    point(x - 0.03, t - 1.26, b.base - 0.84),
                    point(x + 0.45, t + 1.26, b.base - 0.76),
                    0xffedbd,
                );
            }
            x += 8.;
        }
    }
    let mut strip = |t: f32, half: f32, low, high, color| {
        cuboid(
            m,
            point(start, t - half, low),
            point(end, t + half, high),
            color,
        );
    };
    for edge in [left + 0.2, right - 0.2] {
        strip(edge, 0.18, top, top + 1., CONCRETE);
        strip(edge, 0.25, top + 1., top + 1.12, STEEL);
    }
    let tracks: &[f32] = if b.id == "sobu" {
        &[0.3, 0.7]
    } else {
        &[0.14, 0.34, 0.66, 0.86]
    };
    for &track in tracks {
        let center = left + (right - left) * track;
        strip(center, 1.8, top, top + 0.15, 0x666961);
        for rail in [center - 0.62, center + 0.62] {
            strip(rail, 0.09, top + 0.15, top + 0.36, 0xd8d9c9);
        }
    }
    let mut s = start + 1.;
    while s + 0.22 < end {
        for edge in [left + 0.2, right - 0.2] {
            cuboid(
                m,
                point(s, edge - 0.3, b.base + 0.09),
                point(s + 0.22, edge + 0.3, top + 0.94),
                0x799398,
            );
        }
        s += 7.5;
    }
}

fn roof_supports(m: &mut Mesh, plan: &Plan, span: &Building) {
    // The last JR bearing at 153.5 m east lands on its roof, inside the
    // extended station footprint. No extra pier belongs on the street.
    for b in &plan.buildings {
        if !matches!(b.id, "radio_center" | "station" | "atre") {
            continue;
        }
        let y = span.footprint[0][1];
        let mut x = b.footprint[0][0] + 3.;
        while x + 1. <= b.footprint[1][0] {
            cuboid(
                m,
                [x, y + 2., b.base + b.height],
                [x + 1., y + 10., span.base],
                CONCRETE,
            );
            x += 13.;
        }
    }
}

fn display(m: &mut Mesh, at: [f32; 3], right: Vec3, half_height: f32, material: u32, tint: u32) {
    m.decal(
        Vec3::from_array(world(at)),
        right,
        Vec3::Y * half_height,
        material,
        tint,
    );
}

// Closed glass doors and a painted concourse. The floor and ceiling
// converge towards the ticket line without cutting a hole through JR.
fn concourse(m: &mut Mesh, [a, y]: [f32; 2], end: f32, tickets: bool) {
    let d = y - 0.15;
    let mid = (a + end) * 0.5;
    let lo = a + 0.24;
    let hi = end - 0.05;
    quad(
        m,
        [
            [lo, d, 0.06],
            [hi, d, 0.06],
            [hi - 0.72, d, 0.83],
            [lo + 0.72, d, 0.83],
        ],
        0x898981,
    );
    quad(
        m,
        [
            [lo + 0.72, d, 2.38],
            [hi - 0.72, d, 2.38],
            [hi, d, 3.54],
            [lo, d, 3.54],
        ],
        0x48616a,
    );
    for (h, w) in [(2.52, 1.), (2.84, 1.32), (3.31, 1.68)] {
        panel(
            m,
            [mid - w, y - 0.18],
            [mid + w, y - 0.18],
            [h, h + 0.07],
            0xfff1c5,
        );
    }
    if tickets {
        for x in [mid - 0.86, mid, mid + 0.86] {
            cuboid(m, [x - 0.39, y - 0.36, 0.08], [x + 0.39, y, 1.91], 0x96a6a0);
            panel(
                m,
                [x - 0.29, y - 0.38],
                [x + 0.29, y - 0.38],
                [0.91, 1.66],
                0x112d38,
            );
            panel(
                m,
                [x - 0.24, y - 0.41],
                [x + 0.24, y - 0.41],
                [1.21, 1.58],
                0x80c4c4,
            );
            panel(
                m,
                [x - 0.2, y - 0.41],
                [x + 0.15, y - 0.41],
                [1.01, 1.09],
                0xf4cc67,
            );
        }
        sign(
            m,
            [lo, y - 0.26],
            [hi, y - 0.26],
            [1.98, 2.49],
            "TICKETS",
            CREAM,
            0x247455,
        );
    } else {
        for offset in [-1.05, 0., 1.05] {
            let x = mid + offset;
            panel(
                m,
                [x - 0.18, y - 0.19],
                [x + 0.18, y - 0.19],
                [0.54, 1.27],
                0x799293,
            );
            panel(
                m,
                [x - 0.15, y - 0.22],
                [x + 0.15, y - 0.22],
                [1.13, 1.22],
                0xb5f589,
            );
        }
        for x in [lo, mid - 1., mid, mid + 1., hi] {
            cuboid(
                m,
                [x - 0.045, y - 0.32, 0.06],
                [x + 0.045, y - 0.23, 2.62],
                0xa5b8b8,
            );
        }
        for (z, h, tint) in [
            (0.06, 0.17, STEEL),
            (1.32, 1.43, 0x5dad83),
            (2.57, 2.66, CONCRETE),
        ] {
            panel(m, [lo, y - 0.34], [hi, y - 0.34], [z, h], tint);
        }
    }
}

// Carry the storefront around the corner seen on the eastbound approach.
fn atre_west(m: &mut Mesh, b: &Building) {
    let [x, y] = b.footprint[0];
    let length = b.footprint[2][1] - y;
    let bays = (length / 4.2).round() as usize;
    let pitch = length / bays as f32;
    for i in 0..bays {
        let a = y + i as f32 * pitch;
        let mid = a + pitch * 0.5;
        let right = Vec3::Z * (pitch * 0.5 - 0.16);
        display(
            m,
            [x - 0.08, mid, 1.75],
            right,
            1.6,
            [SHOP_01, SHOP_02][i % 2],
            0xf6e9d2,
        );
        for z in [6.61, 8.82] {
            display(m, [x - 0.08, mid, z], right, 0.96, WINDOW_03, 0xd0d6cc);
        }
        cuboid(
            m,
            [x - 0.24, a, 0.08],
            [x, a + 0.16, b.height - 0.32],
            CREAM,
        );
    }
    cuboid(m, [x - 0.83, y, 3.54], [x, y + length, 4.1], 0x673e36);
    panel(
        m,
        [x - 0.86, y + length],
        [x - 0.86, y],
        [3.58, 3.69],
        0xffe1a5,
    );
    sign(
        m,
        [x - 0.29, y + length],
        [x - 0.29, y],
        [4.13, 5.55],
        "ATRE AKIHABARA",
        CREAM,
        0x704d47,
    );
    sign(
        m,
        [x - 0.35, y + 6.5],
        [x - 0.35, y + 0.32],
        [5.6, 10.6],
        "ATRE",
        CREAM,
        0x723c40,
    );
    cuboid(m, [x - 0.31, y, 9.77], [x, y + length, 10.06], 0x64423a);
}

// The centre has three storeys beneath Sobu. The two additional volumes
// stand on that common plinth, stopping short of the railway on each side.
fn stepped_wing(m: &mut Mesh, b: &Building) {
    let south = b.id == "atre_south";
    let wine = 0x713837;
    let brick = if south { 0x9a6049 } else { 0xa68269 };
    shell(m, b, brick);
    for edge in 0..4 {
        let f = Face::new(b, edge);
        let bays = (f.width / 4.).round() as usize;
        let pitch = f.width / bays as f32;
        let levels = if south { 4 } else { 1 };
        for level in 0..levels {
            let z = level as f32 * 3.8;
            f.panel(m, [0., z, f.width, z + 0.32], 0.05, wine);
            for i in 0..bays {
                if south && edge == 0 && (3..6).contains(&i) && level < 3 {
                    continue;
                }
                let a = i as f32 * pitch;
                f.decal(
                    m,
                    [a + 0.25, z + 0.54, a + pitch - 0.25, z + 2.93],
                    0.086,
                    WINDOW_03,
                    if (level + i) % 4 == 1 {
                        0xf1dfbd
                    } else {
                        0xacc7cc
                    },
                );
                f.panel(
                    m,
                    [a + 0.17, z + 0.37, a + pitch - 0.17, z + 0.56],
                    0.13,
                    CREAM,
                );
            }
        }
        f.canopy(m, [0., f.width], b.height - 0.45, 0.36, 0xe7dac6);
        if south && edge == 0 {
            // A continuous poster panel breaks the retail glazing over the exit.
            f.panel(m, [3. * pitch, 0.13, 6. * pitch, 11.4], 0.16, wine);
            f.decal(
                m,
                [3. * pitch + 0.37, 0.54, 6. * pitch - 0.37, 8.34],
                0.21,
                AD_P04,
                0xffefd6,
            );
            f.label(
                m,
                [3. * pitch + 0.3, 8.6, 6. * pitch - 0.3, 11.28],
                0.22,
                "ATRE",
                CREAM,
                wine,
            );
        }
    }
}

fn station(m: &mut Mesh, b: &Building) {
    let [x, y] = b.footprint[0];
    let u = b.footprint[1][0];
    let width = (u - x) / 8.;
    let jr = b.id == "station";
    let (wall, band, name) = if jr {
        (0xc1c9c6, 0x215746, "JR AKIHABARA")
    } else {
        (0xb6967c, 0x704d47, "ATRE AKIHABARA")
    };
    shell(m, b, wall);
    for i in 0..8 {
        let a = x + width * i as f32;
        let end = a + width - 0.12;
        panel(
            m,
            [a + 0.12, y - 0.09],
            [end, y - 0.09],
            [0.12, 3.64],
            0x142c37,
        );
        let right = Vec3::X * (width * 0.5 - 0.18);
        let mid = a + width * 0.5;
        if jr {
            concourse(m, [a, y], end, matches!(i, 0 | 1 | 6));
        } else {
            display(
                m,
                [mid, y - 0.14, 1.76],
                right,
                1.55,
                [SHOP_01, SHOP_02, SHOP_01][i % 3],
                0xfff3dd,
            );
        }
        if jr {
            display(m, [mid, y - 0.09, 7.52], right, 1.76, WINDOW_03, 0xc4d7dc);
        } else {
            for z in [6.76, 9.15] {
                display(m, [mid, y - 0.09, z], right, 1.05, WINDOW_03, 0xc4d7dc);
            }
        }
        cuboid(
            m,
            [a, y - 0.47, 0.],
            [a + 0.2, y, b.height - 0.28],
            if jr { CONCRETE } else { CREAM },
        );
    }
    if !jr {
        atre_west(m, b);
        let f = Face::new(b, 2);
        f.canopy(m, [0., f.width], 3.58, 0.91, band);
        for i in 0..8 {
            let a = i as f32 * width + 0.13;
            let e = a + width - 0.26;
            f.decal(
                m,
                [a, 0.17, e, 3.4],
                0.07,
                if i % 2 == 0 { SHOP_02 } else { SHOP_01 },
                0xffe7bf,
            );
            for z in [4.52, 7.64] {
                f.decal(m, [a, z, e, z + 2.36], 0.08, WINDOW_03, 0xc6cebf);
            }
        }
    } else {
        // The opposite station face remains visible across the guideway.
        // Keep the doors shut and put a dark lintel above the glazing.
        for edge in [1, 2] {
            let f = Face::new(b, edge);
            let count = (f.width / 4.4).round() as usize;
            let step = f.width / count as f32;
            for i in 0..count {
                let a = i as f32 * step;
                f.decal(
                    m,
                    [a + 0.15, 0.19, a + step - 0.15, 3.33],
                    0.065,
                    if i % 4 == 1 { SHOP_01 } else { WINDOW_03 },
                    0xb6c4bd,
                );
                f.panel(m, [a + 0.16, 5.6, a + step - 0.16, 8.85], 0.05, GLASS);
            }
            f.canopy(m, [0., f.width], 3.45, 0.64, 0x205a47);
        }
    }
    panel(
        m,
        [x, y - 1.22],
        [u, y - 1.22],
        [3.76, 3.89],
        if jr { 0xd7f9ba } else { 0xffe4a5 },
    );
    cuboid(m, [x, y - 1.2, 3.71], [u, y, 4.12], band);
    sign(
        m,
        [x + 0.8, y - 0.51],
        [u - 0.8, y - 0.51],
        [4.21, 5.55],
        name,
        CREAM,
        band,
    );
}

fn market(m: &mut Mesh, b: &Building) {
    let [x, y] = b.footprint[0];
    let count = 12;
    let pitch = (b.footprint[1][0] - x) / count as f32;
    let colors = [0xbe4634, 0x167469, 0xb99a49, 0x336094, 0x904141];
    shell(m, b, 0x243841);
    // A second floor of small dealers above the market. The west opening
    // reads as a lit pedestrian arcade. Its back is the solid tenant wall.
    for edge in [0, 1, 2, 3] {
        let f = Face::new(b, edge);
        let bays = (f.width / pitch).round() as usize;
        let step = f.width / bays as f32;
        f.panel(m, [0., 5., f.width, b.height - 0.4], 0.043, 0x968b73);
        for i in 0..bays {
            let a = i as f32 * step + 0.12;
            let e = a + step - 0.24;
            f.decal(
                m,
                [a, 5.39, e, 7.95],
                0.08,
                if i % 3 == 1 { SHOP_01 } else { WINDOW_03 },
                0xe4d3ae,
            );
            f.panel(m, [a, 8.22, e, 10.89], 0.081, 0x3c5055);
            if i % 4 == 0 && edge != 1 {
                f.decal(
                    m,
                    [a, 8.26, e, 10.84],
                    0.12,
                    if i % 8 == 0 { AD_H03 } else { AD_H08 },
                    CREAM,
                );
            } else {
                for z in [8.51, 9.05, 9.59, 10.13, 10.67] {
                    f.panel(m, [a, z, e, z + 0.17], 0.12, 0x738682);
                }
            }
            if matches!(edge, 1 | 2) {
                f.decal(m, [a, 0.15, e, 3.2], 0.09, SHOP_02, 0xd7c5a5);
                f.panel(m, [a, 3.26, e, 4.01], 0.12, colors[i % 5]);
            }
        }
        f.canopy(m, [0., f.width], 4.88, 0.42, 0x525553);
    }
    for i in 0..count {
        let a = x + i as f32 * pitch;
        let end = a + pitch;
        let tone = colors[i % 5];
        panel(
            m,
            [a + 0.14, y - 0.06],
            [end - 0.1, y - 0.06],
            [0.3, 2.65],
            0x101e29,
        );
        cuboid(
            m,
            [a + 0.22, y - 0.83, 0.1],
            [end - 0.22, y, 0.94],
            0x576c70,
        );
        let center = a + pitch * 0.5;
        display(
            m,
            [center, y - 0.15, 1.61],
            Vec3::X * (pitch * 0.5 - 0.2),
            0.75,
            SHOP_01,
            0xbdc5bf,
        );
        for j in 0..4 {
            let p = a + 0.28 + j as f32 * 0.81;
            panel(
                m,
                [p, y - 0.86],
                [p + 0.71, y - 0.86],
                [0.18, 0.79],
                if (i + j) % 3 == 1 { 0xcca061 } else { 0x789397 },
            );
            panel(
                m,
                [p + 0.19, y - 0.89],
                [p + 0.53, y - 0.89],
                [0.55, 0.69],
                CREAM,
            );
        }
        panel(
            m,
            [a + 0.15, y - 0.21],
            [end - 0.15, y - 0.21],
            [2.39, 2.53],
            0xfff6bb,
        );
        let front = y - 1.43;
        quad(
            m,
            [
                [a, y, 3.51],
                [a, front, 3.04],
                [end, front, 3.04],
                [end, y, 3.51],
            ],
            tone,
        );
        panel(m, [a, front], [end, front], [2.55, 3.04], tone);
    }
    sign(
        m,
        [x + 1., y - 0.12],
        [x + 15., y - 0.12],
        [3.57, 4.84],
        "RADIO CENTER",
        CREAM,
        0x204a47,
    );
    for (i, &tone) in colors.iter().take(4).enumerate() {
        let a = y + i as f32 * 6.;
        panel(
            m,
            [x - 0.08, a + 5.72],
            [x - 0.08, a + 0.25],
            [0.25, 2.87],
            0x102836,
        );
        let f = Face::new(b, 3);
        let t = f.width - (a - y) - 5.72;
        for dx in [0.06, 3.92] {
            f.decal(
                m,
                [t + dx, 0.17, t + dx + 1.49, 2.47],
                0.14,
                SHOP_01,
                0xffe3ad,
            );
            f.panel(m, [t + dx, 2.47, t + dx + 1.49, 2.58], 0.17, 0xfce2a0);
        }
        for z in [1.92, 2.18, 2.49] {
            f.panel(m, [t + 1.79, z, t + 3.67, z + 0.067], 0.17, 0xfad99a);
        }
        cuboid(m, [x - 1.4, a, 2.88], [x, a + 5.94, 3.31], tone);
        panel(
            m,
            [x - 0.14, a + 5.73],
            [x - 0.14, a + 0.24],
            [2.54, 2.7],
            0xffebb7,
        );
    }
    sign(
        m,
        [x - 0.18, y + 15.],
        [x - 0.18, y + 0.16],
        [3.47, 4.85],
        "RADIO CENTER",
        CREAM,
        0xb93f32,
    );
}

// Retain the full west wall under Yamanote. The lane runs along these
// windows, and the changing shop names never indicate a crossing.
fn cafe(m: &mut Mesh, b: &Building, index: usize) {
    const BANDS: [(u32, &str); 6] = [
        (0x554339, "ROASTERY"),
        (0x30534c, "TEA"),
        (0x735647, "BAKERY"),
        (0x354854, "KISSA"),
        (0x544238, "CAFE"),
        (0x2c514c, "COFFEE"),
    ];
    let (tone, name) = BANDS[index % BANDS.len()];
    let [x, y] = b.footprint[0];
    let [u, v] = b.footprint[2];
    let roof = b.height + b.base;
    shell(m, b, 0x71685e);
    panel(
        m,
        [u + 0.05, y],
        [u + 0.05, v],
        [0.22, roof - 0.45],
        0x596872,
    );
    panel(
        m,
        [x - 0.05, v],
        [x - 0.05, y],
        [0.06, roof - 0.2],
        0x203038,
    );
    cuboid(m, [x - 0.22, y, 0.1], [x, v, 0.38], 0x594c43);
    let count = ((v - y) / 3.2).round() as usize;
    let width = (v - y) / count as f32;
    for j in 0..count {
        let lo = y + j as f32 * width;
        let hi = lo + width;
        let warm = (j + index) % 3 != 1;
        cuboid(m, [x - 0.21, lo, 0.], [x, lo + 0.12, roof - 0.25], 0x374246);
        panel(
            m,
            [x - 0.09, hi],
            [x - 0.09, lo + 0.12],
            [0.38, 3.1],
            if warm { 0x745844 } else { 0x446069 },
        );
        panel(
            m,
            [x - 0.13, hi],
            [x - 0.13, lo + 0.12],
            [0.47, 1.05],
            if warm { 0xaf8056 } else { 0x617579 },
        );
        if j == count / 2 {
            display(
                m,
                [x - 0.12, (lo + hi) * 0.5, 1.74],
                Vec3::Z * (width * 0.5 - 0.15),
                1.36,
                SHOP_02,
                0xffedcf,
            );
        } else if warm {
            let lamp = hi - 0.58;
            panel(
                m,
                [x - 0.14, lamp + 0.03],
                [x - 0.14, lamp - 0.03],
                [2.39, 3.07],
                0x332f2c,
            );
            let l = x - 0.15;
            quad(
                m,
                [
                    [l, lamp + 0.26, 2.22],
                    [l, lamp - 0.26, 2.22],
                    [l, lamp - 0.09, 2.46],
                    [l, lamp + 0.09, 2.46],
                ],
                0xffdd99,
            );
        }
        let p = x - 0.17;
        quad(
            m,
            [
                [p, hi, 1.63],
                [p, lo + 0.12, 2.48],
                [p, lo + 0.12, 2.78],
                [p, hi, 1.93],
            ],
            if warm { 0x866e59 } else { 0x617f86 },
        );
        let mid = (lo + hi) * 0.5;
        panel(
            m,
            [x - 0.19, mid + 0.04],
            [x - 0.19, mid - 0.04],
            [0.39, 3.11],
            0x28373c,
        );
    }
    cuboid(m, [x - 0.94, y, 3.11], [x, v, 3.64], tone);
    let center = (y + v) * 0.5;
    sign(
        m,
        [x - 0.99, center + 1.83],
        [x - 0.99, center - 1.83],
        [3.2, 3.6],
        name,
        CREAM,
        tone,
    );
    let mut t = y + 0.21;
    while t < v - 0.2 {
        panel(
            m,
            [x - 0.14, t + 0.12],
            [x - 0.14, t],
            [3.71, roof - 0.28],
            0x847f73,
        );
        t += 0.39;
    }
    cuboid(m, [x - 0.34, y, roof - 0.24], [x, v, roof], STEEL);
    if index == 0 {
        let end = Face::new(b, 0);
        for i in 0..5 {
            let a = end.width * i as f32 / 5. + 0.18;
            let e = a + end.width / 5. - 0.36;
            end.decal(m, [a, 0.14, e, 3.15], 0.09, SHOP_02, 0xffefc6);
            end.panel(m, [a, 4.4, e, roof - 0.43], 0.07, 0x384344);
        }
        end.canopy(m, [0., end.width], 3.31, 0.7, tone);
        end.label(
            m,
            [1.2, 3.55, end.width - 1.2, 4.34],
            0.1,
            "STATION SHOPS",
            CREAM,
            tone,
        );
    }
    // The eastern service return faces the approach to the central gate.
    // These are occupied units, with no opening into the namco lane.
    let f = Face::new(b, 1);
    let n = (f.width / 4.2).round() as usize;
    let step = f.width / n as f32;
    for i in 0..n {
        let a = i as f32 * step + 0.16;
        let end = a + step - 0.32;
        if (i + index).is_multiple_of(4) {
            f.shutter(m, a, end);
        } else {
            f.decal(
                m,
                [a, 0.16, end, 3.26],
                0.09,
                if index.is_multiple_of(2) {
                    SHOP_01
                } else {
                    SHOP_02
                },
                0xdbc9a7,
            );
            f.panel(m, [a, 3.32, end, 3.47], 0.14, 0xffd788);
        }
        f.panel(m, [a, 4.18, end, roof - 0.5], 0.13, 0x334247);
    }
    f.canopy(m, [0., f.width], 3.51, 0.58, tone);
}

// Only the two public streets pass beneath the north-south deck.
// The shops show lit windows to the taxi rank and solid returns at Myojin.
fn station_shops(m: &mut Mesh, b: &Building) {
    shell(m, b, 0x586063);
    for edge in 0..4 {
        if (edge == 0 && b.id != "station_bays_3")
            || (edge == 2 && b.id != "station_bays_2")
            || (edge == 3 && b.footprint[2][1] <= 175.)
        {
            continue;
        }
        let f = Face::new(b, edge);
        let count = (f.width / 3.75).round() as usize;
        let step = f.width / count as f32;
        let tint = if edge == 1 { 0x2a5748 } else { 0x63483b };
        let central = edge == 1 && b.id == "station_bays_1";
        if central {
            f.label(
                m,
                [0.28, 3.82, f.width - 0.28, 5.32],
                0.31,
                "JR   CENTRAL GATE",
                CREAM,
                0x205a47,
            );
        }
        f.canopy(m, [0., f.width], 3.63, 0.72, tint);
        f.panel(m, [0., 3.99, f.width, 4.13], 0.08, 0xf7dfa6);
        for i in 0..count {
            let a = i as f32 * step + 0.14;
            let e = a + step - 0.28;
            if central && (1..count - 1).contains(&i) {
                f.decal(m, [a, 0.14, e, 3.32], 0.11, DOOR_01, 0xe1f0dd);
                f.panel(m, [a, 1.22, e, 1.43], 0.17, 0x33884b);
            } else if i % 6 == 2 {
                f.shutter(m, a, e);
            } else {
                f.decal(
                    m,
                    [a, 0.15, e, 3.41],
                    0.09,
                    [SHOP_02, SHOP_01, WINDOW_03][i % 3],
                    0xffe3c2,
                );
                f.panel(m, [a, 2.97, e, 3.18], 0.17, tint);
            }
            f.panel(m, [a, 4.51, e, b.height - 0.3], 0.097, 0x2d3b3d);
            for j in 0..3 {
                let z = 4.63 + j as f32 * 0.53;
                f.panel(m, [a, z, e, z + 0.14], 0.12, 0x687775);
            }
        }
    }
}

fn atrium(m: &mut Mesh, b: &Building) {
    let [u, y] = b.footprint[1];
    let cap = b.base + b.height;
    let wine = 0x723c40;
    shell(m, b, 0xe3ded1);
    for edge in [1, 2, 3] {
        let f = Face::new(b, edge);
        let count = (f.width / 3.55).round() as usize;
        let step = f.width / count as f32;
        for i in 0..count {
            let a = i as f32 * step;
            for z in [2., 5.5, 9., 12.5] {
                f.decal(
                    m,
                    [a + 0.63, z, a + step - 0.63, z + 2.1],
                    0.08,
                    WINDOW_03,
                    0xe1dacf,
                );
            }
        }
        f.panel(m, [0., 15.8, f.width, 16.35], 0.12, wine);
    }
    panel(m, [u - 9.1, y - 0.06], [u, y - 0.06], [b.base, cap], wine);
    let mut z = b.base + 1.;
    while z + 2.1 < cap {
        for x in [u - 4.85, u - 2.65] {
            panel(
                m,
                [x, y - 0.13],
                [x + 1.65, y - 0.13],
                [z, z + 2.1],
                0xd3dedd,
            );
        }
        z += 3.6;
    }
    sign(
        m,
        [u - 8.95, y - 0.14],
        [u - 5.1, y - 0.14],
        [cap - 4.3, cap - 1.7],
        "ATRE",
        CREAM,
        wine,
    );
}

fn hotel(m: &mut Mesh, b: &Building, deck_top: f32) {
    let [x, y] = b.footprint[0];
    let [u, v] = b.footprint[2];
    shell(m, b, 0xb6afa3);
    for edge in [0, 1, 2] {
        let f = Face::new(b, edge);
        let count = (f.width / 3.52).round() as usize;
        let step = f.width / count as f32;
        for i in 0..count {
            let a = i as f32 * step;
            let bay = i % 5 == 1;
            f.panel(
                m,
                [a + 0.16, 0.3, a + step - 0.16, b.height - 0.6],
                0.035,
                if bay { 0x8f7b6e } else { 0x757b79 },
            );
            for j in 0..5 {
                let z = 1.12 + j as f32 * 4.1;
                f.decal(
                    m,
                    [a + 0.58, z, a + step - 0.58, z + 2.6],
                    0.095,
                    WINDOW_03,
                    if bay { 0xe4d8c8 } else { 0xabc4c9 },
                );
            }
        }
    }
    // Carry the upper floors on the two strips outside the track beds.
    let mut bay = y + 2.;
    while bay + 0.86 < v {
        for a in [x + 0.75, u - 1.45] {
            cuboid(m, [a, bay, deck_top], [a + 0.7, bay + 0.86, b.base], STEEL);
        }
        let mut z = b.base + 1.1;
        while z + 2.9 < b.base + b.height {
            for j in 0..3 {
                let t = bay + j as f32 * 2.65;
                if t + 1.85 < v {
                    panel(
                        m,
                        [x - 0.06, t + 1.85],
                        [x - 0.06, t],
                        [z, z + 2.9],
                        0x374957,
                    );
                }
            }
            z += 4.1;
        }
        bay += 12.;
    }
}

// The Showa-dori crossing reads as a stack of two spans. Only the lower
// street belongs to the pilot road graph. Keep all feet on the plan.
fn expressway(m: &mut Mesh, b: &Building, plan: &Plan) {
    let [w, s] = b.footprint[0];
    let [e, n] = b.footprint[2];
    let z = b.base;
    let top = z + b.height;
    shell(m, b, 0x7c8988);
    for x in [w + 0.26, e - 0.26] {
        cuboid(m, [x - 0.26, s, top], [x + 0.26, n, top + 1.1], 0xabb5ae);
        cuboid(
            m,
            [x - 0.31, s, z + 0.18],
            [x + 0.31, n, z + 0.68],
            0x387366,
        );
        cuboid(
            m,
            [x - 0.35, s, top + 1.1],
            [x + 0.35, n, top + 1.24],
            STEEL,
        );
    }
    for x in [w + 0.85, w + 4.3, e - 4.3, e - 0.85] {
        cuboid(m, [x - 0.25, s, z - 0.77], [x + 0.25, n, z], 0x455d61);
        cuboid(
            m,
            [x - 0.42, s, z - 0.83],
            [x + 0.42, n, z - 0.77],
            0x708583,
        );
    }
    for &[x, y] in &plan.piers {
        if (w - 2.5..w).contains(&x) && (s..=n).contains(&y) {
            cuboid(
                m,
                [x - 0.92, y - 0.81, z - 2.1],
                [e + (w - x) + 0.92, y + 0.81, z - 0.83],
                0x778986,
            );
            for a in [w + 1., e - 1.] {
                cuboid(
                    m,
                    [a - 0.8, y - 0.22, z - 2.19],
                    [a + 0.8, y + 0.22, z - 2.1],
                    0xffedc3,
                );
            }
        }
    }
}

// The Yodobashi faces and the shop returns share a left-to-right
// frame. The original counterclockwise ground ring remains solid.
struct Face {
    start: Vec3,
    right: Vec3,
    width: f32,
}

impl Face {
    fn new(b: &Building, edge: usize) -> Self {
        let [x, y] = b.footprint[edge];
        let [u, v] = b.footprint[(edge + 1) % b.footprint.len()];
        let delta = Vec3::new(u - x, 0., y - v);
        Self {
            start: Vec3::from_array(world([x, y, b.base])),
            right: delta.normalize(),
            width: delta.length(),
        }
    }

    fn at(&self, x: f32, h: f32, d: f32) -> Vec3 {
        self.start + self.right * x + Vec3::Y * h + self.right.cross(Vec3::Y) * d
    }

    fn panel(&self, m: &mut Mesh, [a, z, b, h]: [f32; 4], d: f32, tint: u32) {
        m.quad(
            [[a, z], [b, z], [b, h], [a, h]].map(|[x, y]| self.at(x, y, d).to_array()),
            tint,
        );
    }

    fn decal(&self, m: &mut Mesh, [a, z, b, h]: [f32; 4], d: f32, art: u32, tint: u32) {
        m.decal(
            self.at(0.5 * (a + b), 0.5 * (z + h), d),
            self.right * (0.5 * (b - a)),
            Vec3::Y * (0.5 * (h - z)),
            art,
            tint,
        );
    }

    fn label(&self, m: &mut Mesh, [a, z, b, h]: [f32; 4], d: f32, text: &str, ink: u32, bg: u32) {
        let end = |x| {
            let p = self.at(x, 0., d);
            [p.x, -p.z]
        };
        sign(
            m,
            end(a),
            end(b),
            [z + self.start.y, h + self.start.y],
            text,
            ink,
            bg,
        );
    }

    fn canopy(&self, m: &mut Mesh, [a, b]: [f32; 2], h: f32, d: f32, color: u32) {
        let top = h + 0.43;
        for x in [a, b] {
            m.quad(
                [[h, 0.], [h, d], [top, d], [top, 0.]].map(|[z, y]| self.at(x, z, y).to_array()),
                color,
            );
        }
        for (z, shade) in [(h, 0x283238), (top, 0x7b8788)] {
            m.quad(
                [[a, 0.], [b, 0.], [b, d], [a, d]].map(|[x, y]| self.at(x, z, y).to_array()),
                shade,
            );
        }
        self.panel(m, [a, h, b, h + 0.43], d, color);
        self.panel(m, [a, h + 0.03, b, h + 0.12], d + 0.02, 0xffe4a3);
    }

    fn shutter(&self, m: &mut Mesh, a: f32, b: f32) {
        self.panel(m, [a, 0.04, b, 3.46], 0.07, 0x253440);
        self.panel(m, [a + 0.24, 0.09, b - 0.24, 3.16], 0.10, 0x647377);
        for row in 1..9 {
            let z = row as f32 * 0.34;
            self.panel(m, [a + 0.24, z, b - 0.24, z + 0.054], 0.12, 0x46575e);
        }
        self.panel(m, [a + 0.24, 0.12, b - 0.24, 0.27], 0.14, 0xe0a745);
        self.panel(m, [a + 0.45, 2.21, a + 0.91, 2.62], 0.15, CREAM);
    }
}

fn sobu_shops(m: &mut Mesh, b: &Building) {
    shell(m, b, 0x566062);
    for edge in 0..b.footprint.len() {
        let f = Face::new(b, edge);
        let w = f.width;
        let count = (w / 4.1).round() as usize;
        let pitch = w / count as f32;
        f.panel(m, [0., 0.05, w, 4.7], 0.035, 0x28363b);
        f.canopy(
            m,
            [0., w],
            3.8,
            if edge == 2 { 0.96 } else { 0.38 },
            0x485451,
        );
        for i in 0..count {
            let a = pitch * i as f32 + 0.13;
            let end = a + pitch - 0.26;
            if (edge == 0 && i == 0) || (edge == 1 && i == 1) {
                f.shutter(m, a, end);
            } else {
                let food = (edge + i).is_multiple_of(2);
                let trim = if food { 0x985238 } else { 0x365764 };
                f.decal(
                    m,
                    [a, 0.18, end, 2.95],
                    0.09,
                    if food { SHOP_02 } else { SHOP_01 },
                    0xf8d5a9,
                );
                f.panel(m, [a, 2.96, end, 3.74], 0.15, trim);
                f.decal(
                    m,
                    [a + 0.12, 3.02, end - 0.12, 3.67],
                    0.18,
                    if food { AD_H08 } else { AD_H03 },
                    CREAM,
                );
            }
            f.decal(m, [a, 6.14, end, 8.81], 0.07, WINDOW_03, 0x9baba9);
            f.panel(m, [a, 9.19, end, b.height - 0.37], 0.08, 0x374348);
            for z in [9.45, 10., 10.55] {
                f.panel(m, [a, z, end, z + 0.23], 0.12, 0x707d7a);
            }
            f.panel(m, [a, 4.81, end, 5.65], 0.07, 0x29373b);
            for j in 1..4 {
                let z = 4.81 + j as f32 * 0.21;
                f.panel(m, [a, z, end, z + 0.09], 0.11, 0x748181);
            }
        }
    }
}

const RED: u32 = 0xba2c29;
const STONE: u32 = 0x958e86;

// The arched advertising drum projects only above the doors. The contact
// surface and ground-level doors follow the two angled cuts in the plan.
fn drum(m: &mut Mesh, f: &Face, height: f32, station: bool) {
    let w = f.width;
    let bands = [
        (5., 11.6, 0x34464c),
        (11.6, 12., 0xa89e90),
        (12., 31., 0x4c5556),
        (31., 32., 0x88766e),
        (32., height - 3., 0xbbc3c2),
        (height - 3., height, 0x586867),
    ];
    let arc = |i| {
        let t = i as f32 / 6.;
        (t * w, 0.14 + 3.8 * t * (1. - t))
    };
    for i in 0..6 {
        let (a, near) = arc(i);
        let (b, far) = arc(i + 1);
        let at = |x, y, z| f.at(x, z, y).to_array();
        for (z, h, tint) in bands {
            m.quad(
                [at(a, near, z), at(b, far, z), at(b, far, h), at(a, near, h)],
                tint,
            );
        }
        for z in [5., height] {
            m.quad(
                [at(a, 0., z), at(b, 0., z), at(b, far, z), at(a, near, z)],
                STEEL,
            );
        }
        for z in [5.45, 7.65, 9.85, 33.1, 35.3, 37.5, 39.7] {
            m.quad(
                [
                    at(a, near + 0.05, z),
                    at(b, far + 0.05, z),
                    at(b, far + 0.05, z + 0.09),
                    at(a, near + 0.05, z + 0.09),
                ],
                CREAM,
            );
        }
    }
    // A camera campaign over the station corner and a blue one under
    // the elevated road give the driver a cue even without lettering.
    f.decal(
        m,
        [0.36, 17.8, w - 0.36, 28.5],
        1.15,
        if station { AD_P01 } else { AD_P02 },
        0xffffff,
    );
    f.label(
        m,
        [0.34, 13.5, w - 0.34, 16.9],
        1.16,
        if station { "PHOTO" } else { "AUDIO" },
        CREAM,
        if station { RED } else { 0x205286 },
    );
}

// Opaque stone upper walls carry a few large, grouped displays. The low
// shop glazing and door pairs are confined to the first floor.
fn stone(m: &mut Mesh, f: &Face, height: f32) {
    let w = f.width;
    // Broad fields of stone, a recessed belt above the shop level and
    // a crown of air intakes. Avoid a grid of office-size openings.
    let start = m.verts.len();
    f.panel(m, [0., 5., w, height - 1.3], 0.042, STONE);
    m.tile(start, jh_art::CONCRETE, 3.5);
    f.panel(m, [0., 7.82, w, 8.07], 0.09, 0x60584e);
    f.panel(m, [0., 8.08, w, 8.24], 0.095, 0xc5bca6);
    f.panel(m, [0., height - 8.2, w, height - 7.89], 0.092, 0x776f62);
    for x in [0.14, w - 0.72] {
        f.panel(m, [x, 5.01, x + 0.54, height - 2.], 0.11, 0xb4ab9b);
    }
    f.panel(m, [0., height - 2., w, height - 0.13], 0.1, 0x5c6461);
    for j in 0..4 {
        let z = height - 1.84 + j as f32 * 0.43;
        f.panel(m, [0., z, w, z + 0.17], 0.13, 0x87908c);
    }
}

fn showcase(m: &mut Mesh, f: &Face, side: usize) {
    let w = f.width;
    let bays = (w / 4.5).round() as usize;
    let step = w / bays as f32;
    f.panel(m, [0., 0.01, w, 4.95], 0.036, 0x262f33);
    for i in 0..bays {
        let a = i as f32 * step + 0.15;
        let end = a + step - 0.3;
        let entry = match side {
            0 => i == 0 || i + 1 == bays,
            1 => i == 0,
            3 => i == 1,
            _ => i + 2 == bays,
        };
        if side == 1 && (2..6).contains(&i) {
            f.shutter(m, a, end);
            continue;
        }
        if entry {
            let mid = (a + end) * 0.5;
            for x in [mid - 1.37, mid + 0.03] {
                f.decal(m, [x, 0.02, x + 1.34, 2.98], 0.09, DOOR_01, 0xf6eddf);
            }
            f.panel(m, [mid - 1.37, 1.02, mid + 1.37, 1.15], 0.14, RED);
            f.label(m, [a, 3.06, end, 3.78], 0.17, "AKIBA", CREAM, RED);
        } else if side != 0 && i.is_multiple_of(2) {
            // Freestanding illuminated screens behind glass interrupt the
            // shelving along the main facade and flank the street doors.
            let mid = (a + end) * 0.5;
            f.panel(m, [a, 0.16, end, 3.35], 0.07, 0x2a424f);
            f.panel(m, [a + 0.19, 0.34, end - 0.19, 0.66], 0.10, 0xa4b6b8);
            f.panel(m, [mid - 0.16, 0.66, mid + 0.16, 1.14], 0.12, 0x657985);
            f.panel(m, [a + 0.24, 1.12, end - 0.24, 2.78], 0.13, 0x161e27);
            let art = match (i / 2 + side) % 3 {
                0 => AD_H01,
                1 => AD_H02,
                _ => jh_art::ELECTRIC_SIGN,
            };
            f.decal(m, [a + 0.35, 1.48, end - 0.35, 2.42], 0.15, art, 0xffffff);
            f.panel(m, [a + 0.11, 3.05, end - 0.11, 3.19], 0.15, CREAM);
        } else {
            let food = side == 0 && !i.is_multiple_of(3);
            let tex = if food { SHOP_02 } else { SHOP_01 };
            f.decal(m, [a, 0.22, end, 3.32], 0.085, tex, 0xffeed0);
            if side == 0 {
                f.decal(
                    m,
                    [a, 3.32, end, 4.01],
                    0.17,
                    if food { AD_H08 } else { AD_H02 },
                    0xfff0e0,
                );
            } else if i % 3 == 1 {
                f.decal(m, [a + 0.32, 0.36, a + 2., 2.96], 0.15, AD_P04, 0xfff9f2);
            }
        }
        f.panel(m, [a - 0.12, 0.1, a, 4.05], 0.16, 0x9f8b7b);
        f.panel(m, [a, 3.89, end, 3.98], 0.19, 0xffedbb);
    }
    f.canopy(
        m,
        [0., w],
        4.08,
        if side == 5 { 1.31 } else { 0.81 },
        0x4d5655,
    );
}

// The collision ring is the raised curb. Every seat and canopy support
// stands inside it, leaving the three public approaches unobstructed.
fn boarding_island(m: &mut Mesh, b: &Building) {
    shell(m, b, 0xe1cd9e);
    let [x, y] = b.footprint[0];
    let [u, v] = b.footprint[4];
    let z = b.height;
    for (lo, hi) in [(y + 4., y + 19.), (v - 18., v - 4.)] {
        cuboid(m, [x - 1., lo, z], [u + 1., hi, z + 0.08], 0x7a8c8d);
        for n in [lo + 0.45, (lo + hi) * 0.5, hi - 0.45] {
            cuboid(m, [x + 1.3, n - 0.13, z], [x + 1.65, n + 0.13, 3.68], STEEL);
            cuboid(
                m,
                [x - 1.9, n - 0.13, 3.51],
                [u + 1.2, n + 0.13, 3.65],
                STEEL,
            );
        }
        cuboid(m, [x - 2., lo, 3.66], [u + 1.3, hi, 3.98], 0x296363);
        cuboid(m, [x - 1.94, lo, 3.51], [x - 1.79, hi, 3.65], 0xffe2ad);
        for n in [lo + 1., lo + 8.] {
            cuboid(m, [x, n, z], [x + 1., n + 4., 0.81], 0xad794c);
            cuboid(m, [x + 1., n, 0.68], [x + 1.12, n + 4., 1.42], 0x506765);
        }
        sign(
            m,
            [u + 1.35, lo + 0.3],
            [u + 1.35, hi - 0.3],
            [2.61, 3.65],
            "BUS",
            CREAM,
            0x276453,
        );
        sign(
            m,
            [x - 1.99, hi - 0.3],
            [x - 1.99, lo + 0.3],
            [2.61, 3.65],
            "BUS",
            CREAM,
            0x276453,
        );
    }
    for n in [y + 1.6, v - 1.6] {
        cuboid(m, [x + 1.5, n - 0.09, z], [x + 1.68, n + 0.09, 2.94], STEEL);
        cuboid(
            m,
            [x + 1., n - 0.12, 2.13],
            [x + 2.2, n + 0.12, 3.11],
            0xf5bf48,
        );
    }
}

// The entrance opposite JR follows the south-west arc all the way to
// the covered footpath. Keep the door pairs tangent to each solid facet.
fn curved_gate(m: &mut Mesh, f: &Face, h: f32, side: usize) {
    let w = f.width;
    f.panel(m, [0., 0.05, w, 12.], 0.035, 0x263b45);
    for i in 0..2 {
        let a = i as f32 * w * 0.5 + 0.12;
        let c = a + w * 0.5 - 0.24;
        let door = matches!(side, 7..=9);
        f.decal(
            m,
            [a, 0.12, c, 3.41],
            0.09,
            if door { DOOR_01 } else { SHOP_01 },
            0xffe9bf,
        );
        if door {
            f.panel(m, [a, 1.08, c, 1.21], 0.14, RED);
        }
    }
    f.canopy(m, [0., w], 3.72, 1.12, RED);
    f.panel(m, [0., 4.04, w, 4.22], 0.091, CREAM);
    for z in [5., 7.24, 9.48] {
        f.panel(m, [0., z, w, z + 0.12], 0.11, 0x899899);
    }
    f.panel(m, [0., 12., w, 30.], 0.06, 0x555653);
    f.decal(
        m,
        [0.18, 13.1, w - 0.18, 27.7],
        0.12,
        if side % 2 == 1 { AD_P04 } else { AD_P01 },
        0xf8f3db,
    );
    f.panel(m, [0., 30., w, h - 2.], 0.11, STONE);
    f.panel(m, [0., h - 7., w, h - 6.6], 0.13, RED);
    f.panel(m, [0., h - 2., w, h], 0.12, 0x586867);
}

fn store(m: &mut Mesh, b: &Building) {
    let h = b.height;
    shell(m, b, 0x736e6a);
    let west = b.footprint[5][0];
    let south = b.footprint[0][1];
    let [east, north] = b.footprint[3];
    // Recessed service plant leaves the parapet silhouette legible.
    cuboid(
        m,
        [west + 14., south + 11., h],
        [east - 6., south + 24., h + 2.4],
        0x697777,
    );
    cuboid(
        m,
        [west + 8., north - 21., h],
        [west + 25., north - 13., h + 3.6],
        0x8b8781,
    );
    // The two north cuts put the station corner opposite the Showa
    // crossing. Start at the southwest end of the covered food walk.
    for side in 0..b.footprint.len() {
        let f = Face::new(b, side);
        let w = f.width;
        if side >= 6 {
            curved_gate(m, &f, h, side);
            continue;
        }
        if matches!(side, 2 | 4) {
            let station = side == 4;
            f.panel(m, [0., 0.02, w, 4.99], 0.06, 0x29393e);
            f.decal(
                m,
                [0.22, 0.16, w - 0.22, 3.39],
                0.12,
                if station { SHOP_01 } else { SHOP_02 },
                0xffe1b5,
            );
            f.canopy(m, [0., w], 3.65, 1.08, RED);
            drum(m, &f, h, station);
            continue;
        }
        stone(m, &f, h);
        showcase(m, &f, side);
        let ink = 0xd73128;
        match side {
            0 => {
                f.label(
                    m,
                    [0.7, h - 7., w * 0.66, h - 2.6],
                    0.2,
                    "YODOBASHI",
                    0x272f38,
                    0xc1b8a9,
                );
                f.label(
                    m,
                    [w * 0.66, h - 7., w - 0.7, h - 2.6],
                    0.2,
                    "AKIBA",
                    CREAM,
                    ink,
                );
                let step = (w - 2.) / 4.;
                for i in 0..4 {
                    let a = 1. + i as f32 * step;
                    f.decal(
                        m,
                        [a, 22., a + step - 0.24, 24.4],
                        0.23,
                        [AD_H01, AD_H02, AD_H03][i % 3],
                        0xf9ecdd,
                    );
                }
                f.label(
                    m,
                    [w - 12., 5.14, w - 0.71, 6.35],
                    0.23,
                    "SHOWA DORI",
                    CREAM,
                    0x324863,
                );
            }
            1 => {
                f.label(m, [0.72, 5.25, 8.5, 6.75], 0.22, "AKIBA", CREAM, RED);
                f.label(m, [9.55, 3.5, 18., 3.98], 0.19, "SERVICE", CREAM, STEEL);
                f.panel(m, [9., 8.7, w - 1.2, 10.2], 0.14, 0x384245);
                for j in 0..5 {
                    let z = 8.79 + j as f32 * 0.27;
                    f.panel(m, [9., z, w - 1.2, z + 0.12], 0.19, 0x676f6c);
                }
                f.decal(m, [w - 8., 13.8, w - 2., 23.], 0.22, AD_P02, 0xf8ecd9);
                f.label(
                    m,
                    [0.62, h - 7., w - 0.62, h - 2.6],
                    0.2,
                    "YODOBASHI",
                    ink,
                    CREAM,
                );
            }
            3 => {
                f.label(
                    m,
                    [0.7, h - 7., w * 0.66, h - 2.6],
                    0.2,
                    "YODOBASHI",
                    0x272f38,
                    0xc1b8a9,
                );
                f.label(
                    m,
                    [w * 0.66, h - 7., w - 0.7, h - 2.6],
                    0.2,
                    "AKIBA",
                    CREAM,
                    ink,
                );
                f.label(
                    m,
                    [0.6, 5., w - 0.6, 7.36],
                    0.25,
                    "CAMERA   AUDIO   PC",
                    CREAM,
                    0x28383b,
                );
                f.panel(m, [w - 13.6, 10.1, w - 0.52, 23.8], 0.12, 0x25313b);
                f.decal(m, [w - 13.2, 10.45, w - 0.9, 23.44], 0.22, AD_P02, 0xefefdb);
                let step = (w - 2.) / 3.;
                for (i, art) in [AD_H02, AD_H03, AD_H01].into_iter().enumerate() {
                    let x = 1. + i as f32 * step;
                    f.decal(m, [x, 26.4, x + step - 0.26, 29.9], 0.21, art, 0xfffdf4);
                }
            }
            _ => {
                // The low, broad LED panel above the central-gate entrance.
                let x = w - 7.5;
                f.panel(m, [x - 5.26, 5.3, x + 5.26, 9.04], 0.18, 0x152127);
                f.decal(
                    m,
                    [x - 4.93, 5.61, x + 4.93, 8.73],
                    0.23,
                    jh_art::ELECTRIC_SIGN,
                    0xffffff,
                );
                f.label(
                    m,
                    [0.5, 10.95, w - 0.5, 13.72],
                    0.19,
                    "YODOBASHI",
                    ink,
                    CREAM,
                );
                f.decal(m, [1., 17., 8.6, 27.6], 0.21, AD_P04, 0xf0e5d2);
                f.decal(m, [9., 17., 24., 20.2], 0.24, AD_H03, 0xfff9ea);
                f.decal(m, [25., 17., 40., 20.2], 0.24, AD_H02, 0xfff9ea);
                f.label(
                    m,
                    [0.65, h - 7., w - 0.65, h - 2.6],
                    0.2,
                    "AKIBA",
                    ink,
                    CREAM,
                );
            }
        }
    }
}

#[test]
fn rail_tenants_and_supports_clear_every_crossing() {
    let plan = simulation::akiba::plan();
    let mut m = Mesh {
        layer: 1,
        ..Mesh::default()
    };
    build(&mut m, plan);
    let sobu = plan.rail.iter().find(|b| b.id == "sobu").unwrap();
    let showa = plan.upper.iter().find(|b| b.id == "showa_upper").unwrap();
    let highest_rail_edge = sobu.base + sobu.height + 1.12;
    assert!(showa.base - 0.83 > highest_rail_edge);

    // The footprint test in simulation covers the pier feet. Here include
    // the actual trim, awnings and beams when checking both road corridors.
    for id in [
        "plaza",
        "east",
        "showa",
        "west",
        "repair",
        "chuo",
        "return",
        "myojin",
        "terminal_south",
        "terminal_north",
        "terminal_west",
        "station_lane",
        "frontage",
    ] {
        let road = plan.roads.iter().find(|r| r.id == id).unwrap();
        for segment in road.points.windows(2) {
            let [[x, n], [u, v]] = [segment[0], segment[1]];
            let len = (u - x).hypot(v - n);
            let (dx, dn) = ((u - x) / len, (v - n) / len);
            let half = road.width * 0.5;
            for triangle in m.verts.as_chunks::<3>().0 {
                let verts = triangle.each_ref().map(|v| Vec3::from(v.p));
                // Project each triangle into the road frame. A segment can
                // change heading on the oblique approach along the bank.
                let project = |v: Vec3| {
                    Vec3::new(
                        (v.x - x) * dx + (-v.z - n) * dn,
                        v.y,
                        (v.x - x) * dn - (-v.z - n) * dx,
                    )
                };
                let [a, b, c] = verts.map(project);
                let lo = a.min(b).min(c);
                let hi = a.max(b).max(c);
                if lo.y < 4. && lo.x <= len && hi.x >= 0. {
                    assert!(
                        hi.z < -half || lo.z > half,
                        "obstructed {id} at {x},{n}: {verts:?}"
                    );
                }
            }
        }
    }
}
