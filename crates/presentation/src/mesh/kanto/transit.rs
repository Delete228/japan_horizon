// SPDX-License-Identifier: GPL-3.0-only
//! Rail decks, the buildings they carry and the occupied bays below them.
use super::{Mesh, cuboid, quad, shell, sign, world};
use glam::Vec3;
use jh_art::{SHOP_01, SHOP_02, WINDOW_03};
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
            .expect("rail pier outside the decks");
        let bottom = ground(y + PIER_HALF);
        cuboid(
            m,
            [x - PIER_HALF, y - PIER_HALF, bottom],
            [x + PIER_HALF, y + PIER_HALF, bottom + 0.7],
            0x697f86,
        );
        cuboid(
            m,
            [x - 0.68, y - 0.68, bottom + 0.7],
            [x + 0.68, y + 0.68, deck.base - 0.8],
            CONCRETE,
        );
        cuboid(
            m,
            [x - 1., y - 1., deck.base - 0.8],
            [x + 1., y + 1., deck.base],
            0x85999b,
        );
    }
    for site in &plan.upper {
        match site.id {
            "atre_upper" => atrium(m, site),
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
    for track in [0.3, 0.7] {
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
        display(m, [x - 0.08, mid, 7.67], right, 1.89, WINDOW_03, 0xd0d6cc);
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
        display(
            m,
            [mid, y - 0.09, 2.52 + b.height * 0.5],
            right,
            (b.height - 6.48) * 0.5,
            WINDOW_03,
            0xc4d7dc,
        );
        cuboid(
            m,
            [a, y - 0.47, 0.],
            [a + 0.2, y, b.height - 0.28],
            if jr { CONCRETE } else { CREAM },
        );
    }
    if !jr {
        atre_west(m, b);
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
    let pitch = (b.footprint[1][0] - x) / 18.;
    let colors = [0xbe4634, 0x167469, 0xb99a49, 0x336094, 0x904141];
    shell(m, b, 0x243841);
    for i in 0..18 {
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
}

fn atrium(m: &mut Mesh, b: &Building) {
    let [u, y] = b.footprint[1];
    let cap = b.base + b.height;
    let wine = 0x723c40;
    shell(m, b, 0xe3ded1);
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

fn store(m: &mut Mesh, b: &Building) {
    let [x, y] = b.footprint[0];
    let u = b.footprint[1][0];
    // The northwestern chamfer shortens the west frontage.
    let v = b.footprint.last().unwrap()[1];
    shell(m, b, 0xe1ddd3);
    let mut z = 1.;
    while z < b.height - 5. {
        panel(
            m,
            [x - 0.1, v - 0.4],
            [x - 0.1, y + 0.4],
            [z, z + 2.8],
            GLASS,
        );
        panel(
            m,
            [x + 0.4, y - 0.1],
            [u - 0.4, y - 0.1],
            [z, z + 2.8],
            GLASS,
        );
        z += 5.;
    }
    let mut t = y + 1.;
    while t + 0.28 < v {
        cuboid(
            m,
            [x - 0.24, t, 0.2],
            [x, t + 0.28, b.height - 6.],
            CONCRETE,
        );
        t += 4.;
    }
    let band = [b.height - 5.9, b.height - 0.4];
    sign(
        m,
        [x - 0.3, v - 0.16],
        [x - 0.3, y + 0.16],
        band,
        "YODOBASHI",
        0xe6352c,
        0xfff8ed,
    );
    sign(
        m,
        [x + 0.2, y - 0.26],
        [u - 0.2, y - 0.26],
        band,
        "YODOBASHI AKIBA",
        0xe6352c,
        0xfff8ed,
    );
    sign(
        m,
        [x - 0.4, v - 1.],
        [x - 0.4, y + 1.],
        [4., 5.85],
        "CAMERA AUDIO",
        CREAM,
        0xb73028,
    );
}
