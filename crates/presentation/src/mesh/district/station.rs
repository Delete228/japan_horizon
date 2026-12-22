//! The station square. Each facade faces local +Z. Side signs face approaching
//! traffic before the main entrance comes into view.
use super::{CAMERA, CREAM, DARK, Mesh, Pack, RADIO, Vec3, lettering, quad, sign, vending_machine};
use jh_art::{
    AD_H01, AD_H02, AD_H03, AD_H04, AD_P01, AD_P02, AD_P04, AD_V03, LIT_03, SHOP_01, WINDOW_03,
};
use simulation::Plot;

const RED: u32 = 0xe5333a;
const GOLD: u32 = 0xffce1e;
const GREEN: u32 = 0x14846a;
const X: Vec3 = Vec3::X;
const Y: Vec3 = Vec3::Y;
const Z: Vec3 = Vec3::Z;

// Original bitmap lettering for the station and the two mall marquees.
// Each number encodes one row, most significant pixel at the left.
const STATION: [[u16; 11]; 4] = [
    [196, 1796, 260, 2005, 277, 934, 836, 1290, 1290, 273, 289], // 秋
    [136, 2047, 136, 548, 2047, 572, 1022, 32, 2047, 248, 1831], // 葉
    [1023, 528, 766, 642, 766, 642, 766, 528, 596, 658, 1329],   // 原
    [
        2015, 1297, 2001, 1297, 2015, 1300, 2004, 84, 1874, 1362, 161,
    ], // 駅
];
const EXIT: [[u16; 11]; 4] = [
    [1022, 32, 2047, 1057, 1453, 32, 1022, 546, 1022, 33, 63], // 電
    [256, 510, 512, 1276, 0, 2044, 36, 580, 389, 579, 1057],   // 気
    [295, 624, 1056, 375, 514, 1570, 626, 546, 562, 706, 518], // 街
    [0, 1022, 514, 514, 514, 514, 514, 514, 514, 1022, 0],     // 口
];
const VOLT: [[u8; 7]; 6] = [
    [21, 16, 127, 16, 53, 85, 16], // ボ
    [4, 20, 20, 21, 21, 37, 70],   // ル
    [32, 32, 56, 38, 33, 32, 32],  // ト
    RADIO[0],
    RADIO[1],
    RADIO[2],
];
const SORA: [[u8; 7]; 5] = [
    [65, 33, 17, 2, 2, 4, 24], // ソ
    RADIO[0],                  // ラ
    CAMERA[0],
    CAMERA[1],
    CAMERA[2],
];

fn marquee<const N: usize, T: Copy + Into<u16>>(
    m: &mut Mesh,
    at: Vec3,
    right: Vec3,
    glyphs: &[[T; N]],
    height: f32,
    tint: u32,
) {
    let unit = height / N as f32;
    for (i, rows) in glyphs.iter().enumerate() {
        let offset = (i as f32 - (glyphs.len() - 1) as f32 * 0.5) * height * 1.21;
        for (j, &row) in rows.iter().enumerate() {
            let bits: u16 = row.into();
            let y = ((N - 1) as f32 * 0.5 - j as f32) * unit;
            let mut run = 0;
            for end in 1..=N {
                if bits & (1 << (N - end)) == 0 {
                    continue;
                }
                run += 1;
                if end == N || bits & (1 << (N - end - 1)) == 0 {
                    let x = offset + (end as f32 - (N + run) as f32 * 0.5) * unit;
                    quad(
                        m,
                        at + Y * y + right * x,
                        right * (unit * run as f32 * 0.5),
                        Y * (unit * 0.5),
                        tint,
                    );
                    run = 0;
                }
            }
        }
    }
}

// Bank of individual rooftop condenser cabinets. Intake grilles face the
// street, with separate fan housings and a trunk line along the back.
fn condensers(m: &mut Mesh, centre: Vec3, count: usize) {
    let length = 2.7 * count as f32;
    m.block(
        (centre + Y * 0.16).to_array(),
        [length, 0.32, 2.15],
        0x52576a,
    );
    m.block(
        (centre + Y * 0.71 - Z * 0.88).to_array(),
        [length, 0.53, 0.39],
        0x8999a2,
    );
    for i in 0..count {
        let c = centre + X * (2.7 * i as f32 - length * 0.5 + 1.35);
        m.tiled_block(
            (c + Y * 1.39).to_array(),
            [2.25, 2.14, 1.53],
            0xc5cdd3,
            jh_art::METAL,
            1.5,
        );
        for x in [-0.48, 0.48] {
            let fan = c + X * x + Y * 2.49;
            let rim = |k: usize| {
                let (s, t) = (k as f32 * std::f32::consts::TAU / 12.).sin_cos();
                (fan + (X * s + Z * t) * 0.41).to_array()
            };
            for k in 0..12 {
                m.tri(fan.to_array(), rim(k), rim(k + 1), 0x384452);
            }
            for slot in -2..=2 {
                quad(
                    m,
                    fan + Y * 0.03 + Z * slot as f32 * 0.115,
                    X * 0.29,
                    Z * 0.022,
                    0x909eaa,
                );
            }
        }
        let face = c + Z * 0.79 + Y * 1.4;
        quad(m, face, X * 0.94, Y * 0.82, DARK);
        for j in -5..=5 {
            quad(
                m,
                face + Z * 0.03 + Y * j as f32 * 0.14,
                X * 0.94,
                Y * 0.035,
                0x91a6ae,
            );
        }
    }
}

pub(super) fn building(m: &mut Mesh, plot: &Plot, art: &Pack) {
    let w = plot.width;
    m.tiled_block(
        [0., -0.10, 0.],
        [w, 0.56, w],
        0xb3ad9c,
        jh_art::SIDEWALK,
        2.,
    );
    let start = m.verts.len();
    match plot.id {
        41000 => station(m, art),
        41001 => radio(m),
        41002 => department(m),
        _ => unreachable!("missing station square landmark"),
    }
    for v in &mut m.verts[start..] {
        v.p[1] += 0.18;
    }
}

// A run of full-height glass bays, with a continuous lintel between stories.
fn glazing(m: &mut Mesh, at: Vec3, right: Vec3, height: f32, material: u32, tint: u32) {
    let up = Y * (height * 0.5);
    let n = (right.length() / 1.3).round().max(1.);
    m.uv_quad(
        [
            at - right - up,
            at + right - up,
            at + right + up,
            at - right + up,
        ]
        .map(|p| p.to_array()),
        [[0., 1.], [n, 1.], [n, 0.], [0., 0.]],
        material,
        tint,
    );
}

// The clock can be read along the avenue and across the plaza.
fn clock(m: &mut Mesh, centre: Vec3, right: Vec3) {
    let start = m.verts.len();
    let hub = Vec3::ZERO;
    for (z, r, tint) in [(0., 3.9, GREEN), (0.08, 3.5, CREAM)] {
        let edge = |i: usize| {
            let (s, c) = (std::f32::consts::TAU * i as f32 / 32.).sin_cos();
            hub + Vec3::new(s * r, c * r, z)
        };
        for i in 0..32 {
            m.tri(
                (hub + Z * z).to_array(),
                edge(i).to_array(),
                edge(i + 1).to_array(),
                tint,
            );
        }
    }
    for i in 0..12 {
        let (s, c) = (std::f32::consts::TAU * i as f32 / 12.).sin_cos();
        quad(
            m,
            hub + Vec3::new(s * 2.95, c * 2.95, 0.15),
            X * 0.13,
            Y * 0.13,
            DARK,
        );
    }
    for arm in [Vec3::new(-0.9, 0.5, 0.), Vec3::new(0.95, 0.97, 0.)] {
        quad(m, hub + Z * 0.2 + arm, arm, arm.cross(Z) * 0.14, DARK);
    }
    for vertex in &mut m.verts[start..] {
        let [x, y, z] = vertex.p;
        vertex.p = (centre + right * x + Y * y + right.cross(Y) * z).to_array();
    }
}

fn station(m: &mut Mesh, art: &Pack) {
    // The glazed concourse is recessed under the departure lounge. Leave
    // the roofline lower at the rail side of the site.
    m.tiled_block(
        [0., 6.2, -5.],
        [50., 12.4, 41.],
        0xd7d7ce,
        jh_art::CONCRETE,
        3.,
    );
    m.block([0., 8.8, 18.], [50., 7.2, 5.], 0xe0dfd3);
    m.block([-5., 16.8, 5.], [39., 9., 30.], 0x8fa6ae);
    for (i, y) in [14.55, 18.88].into_iter().enumerate() {
        glazing(
            m,
            Vec3::new(-5., y, 20.13),
            X * 19.,
            3.7,
            WINDOW_03,
            [0xccebe8, 0xe9faff][i],
        );
        for side in [-1., 1.] {
            glazing(
                m,
                Vec3::new(-5. + 19.62 * side, y, 5.),
                -Z * side * 14.,
                3.7,
                WINDOW_03,
                0xaccbd3,
            );
        }
    }
    for side in [-1., 1.] {
        let x = 25.13 * side;
        let along = -Z * side;
        for y in [2.6, 8.9] {
            glazing(
                m,
                Vec3::new(x, y, -6.4),
                along * 17.,
                3.7,
                WINDOW_03,
                0xa3b6c7,
            );
        }
        quad(m, Vec3::new(x, 11.55, 0.), along * 20., Y * 0.51, GREEN);
        quad(m, Vec3::new(x, 8.8, 15.6), along * 4.75, Y * 2.1, GREEN);
        lettering(
            m,
            Vec3::new(side * 25.24, 8.8, 15.6),
            along,
            "AKIBA",
            0.40,
            CREAM,
        );
    }
    // A tall station clock gives the exit a silhouette above the shop row.
    m.block([19.5, 20.6, 15.], [10., 16.8, 11.], 0xe7e2ce);
    m.block([19.5, 28.5, 15.], [10.5, 0.75, 11.45], GREEN);
    clock(m, Vec3::new(19.5, 23.5, 20.68), X);
    clock(m, Vec3::new(24.68, 23.5, 15.), -Z);
    m.decal(
        Vec3::new(24.68, 15.55, 15.),
        -Z * 4.1,
        Y * 1.1,
        AD_H01,
        0xffffff,
    );
    m.decal(
        Vec3::new(19.5, 15.55, 20.68),
        X * 4.1,
        Y * 1.1,
        AD_H03,
        0xffffff,
    );

    m.block([0., 5.31, 22.9], [51., 0.66, 5.5], 0x637383);
    m.block([0., 5.69, 25.5], [51., 0.33, 0.5], GREEN);
    m.block([0., 8.74, 20.85], [49.4, 5.7, 0.56], 0xf7f3e8);
    m.block([0., 11.92, 20.85], [50., 0.68, 0.75], GREEN);
    m.block([8., 8.74, 21.19], [13.9, 5.7, 0.1], GREEN);
    marquee(m, Vec3::new(-7., 9.6, 21.32), X, &STATION, 3.25, DARK);
    lettering(
        m,
        Vec3::new(-7., 6.92, 21.32),
        X,
        "AKIHABARA STATION",
        0.22,
        DARK,
    );
    marquee(m, Vec3::new(8., 9.6, 21.32), X, &EXIT, 2.55, CREAM);
    lettering(
        m,
        Vec3::new(8., 6.92, 21.32),
        X,
        "ELECTRIC EXIT",
        0.22,
        CREAM,
    );
    condensers(m, Vec3::new(-6., 21.3, 12.), 8);
    condensers(m, Vec3::new(0., 12.4, -21.), 10);
    // An illuminated concourse, destination boards and tactile path
    // leading to the ticket barriers under the canopy.
    for i in -5..=5 {
        let x = i as f32 * 4.;
        m.block([x, 4.92, 22.84], [0.34, 0.17, 4.8], 0xffeda7);
        if x < 14. {
            m.block([x, 16.75, 20.31], [0.21, 8.44, 0.42], 0xc0c8d0);
        }
    }
    for i in -3..=3 {
        let z = 15.9 + (i + 3) as f32 * 1.6;
        m.block([0., 0.021, z], [0.67, 0.042, 1.57], GOLD);
    }
    m.block([0., 0.021, 26.08], [39., 0.042, 0.67], GOLD);
    for side in [-1., 1.] {
        let x = side * 4.35;
        m.block([x, 3.54, 18.], [7.9, 1.73, 0.41], 0x192735);
        for (row, line) in ["BAY  2", "HILL 4"].iter().enumerate() {
            lettering(
                m,
                Vec3::new(x, 3.92 - row as f32 * 0.78, 18.26),
                X,
                line,
                0.109,
                if row == 0 { 0x81fbc0 } else { 0xffc478 },
            );
        }
        let front = Vec3::new(side * 25.25, 2.6, 3.);
        for (i, material) in [AD_P02, AD_P01, AD_P04].into_iter().enumerate() {
            m.decal(
                front + Z * (i as f32 * 3.74 - 3.74),
                -Z * side * 1.73,
                Y * 2.3,
                material,
                0xffffff,
            );
        }
    }
    for s in [-1., 1.] {
        m.decal(
            Vec3::new(19.7 * s, 8.92, 21.22),
            X * 3.9,
            Y * 1.02,
            if s < 0. { AD_H02 } else { AD_H04 },
            0xffffff,
        );
        glazing(
            m,
            Vec3::new(17. * s, 2.24, 15.64),
            X * 7.3,
            4.34,
            SHOP_01,
            0xffeebb,
        );
        vending_machine(
            m,
            Vec3::new(12. * s, 0., 15.9),
            X,
            jh_art::VENDING_ELECTRIC,
            &art.prop,
        );
    }
    quad(m, Vec3::new(0., 2.47, 15.61), X * 9., Y * 2.47, DARK);
    for x in -3..=3 {
        let x = 2. * x as f32;
        m.block([x, 0.56, 19.], [0.42, 1.12, 2.6], 0x94a3b2);
        m.block([x, 0.98, 20.4], [0.33, 0.15, 0.25], 0x64ffd8);
        m.block([x, 4.85, 18.], [0.23, 0.16, 4.], 0xfff3b4);
    }
    for x in [-23., -9., 9., 23.] {
        m.block([x, 2.53, 24.3], [0.72, 5.06, 0.72], 0xcccbbf);
        m.block([x, 1.23, 24.3], [0.8, 0.57, 0.8], GREEN);
    }
}

// Two pairs of sliding doors set back from the canopy pillars. Keep the
// contrast here stronger than in the window displays on either side.
fn entrance(m: &mut Mesh, z: f32, depth: f32, tint: u32) {
    m.block([0., 2., z], [10.4, 4., 0.36], DARK);
    for i in -2..2 {
        m.decal(
            Vec3::new((i as f32 + 0.5) * 1.84, 1.59, z + 0.27),
            X * 0.89,
            Y * 1.57,
            jh_art::DOOR_01,
            0xbbd8df,
        );
    }
    for s in [-1., 1.] {
        m.block([4.65 * s, 2., z + depth * 0.5], [0.68, 4., depth], tint);
        m.block(
            [4.65 * s, 0.37, z + depth * 0.5],
            [0.79, 0.74, depth + 0.1],
            0x777680,
        );
        m.block([2.2 * s, 3.59, z + 0.29], [3.9, 0.18, 0.18], CREAM);
    }
}

fn radio(m: &mut Mesh) {
    // A yellow electronics hall. Alternating rows and the red vertical
    // directory continue around the corner toward the south approach.
    m.tiled_block(
        [0., 18., -1.],
        [35., 36., 32.],
        GOLD,
        jh_art::ELECTRIC_WALL,
        3.,
    );
    m.block([3., 38., -3.], [23., 4., 22.], 0xb4b7b6);
    m.block([0., 35.25, -1.], [35.7, 1.5, 32.7], GOLD);
    condensers(m, Vec3::new(3., 40., -8.), 6);
    condensers(m, Vec3::new(3., 40., 3.), 6);
    m.block([-13., 42., -11.], [0.34, 12., 0.34], 0xddded6);
    for i in 0..5 {
        let width = 4.2 - 0.55 * i as f32;
        m.block(
            [-13., 44. + i as f32 * 0.77, -11.],
            [width, 0.12, 0.12],
            0x526072,
        );
    }
    // Silver cladding and vents on the service core at the rear.
    for side in [-1., 1.] {
        m.block([17.59 * side, 19.5, -13.1], [0.33, 31., 7.7], 0xb4c0c6);
        let face = Vec3::new(17.83 * side, 5.76, -13.1);
        for i in 0..7 {
            let at = face + Y * (4.15 * i as f32);
            quad(m, at, Z * 3.74, Y * 1.96, 0xd6dce0);
            quad(m, at + X * side * 0.06, Z * 2.65, Y * 0.94, 0x2a3754);
            for slot in -4..=4 {
                quad(
                    m,
                    at + X * side * 0.12 + Y * slot as f32 * 0.19,
                    Z * 2.65,
                    Y * 0.04,
                    0x8e9dba,
                );
            }
        }
    }
    for i in 0..8 {
        let y = 2.2 + 4.15 * i as f32;
        let glass = match i {
            0 => SHOP_01,
            2 | 5 => LIT_03,
            _ => WINDOW_03,
        };
        glazing(m, Vec3::new(0., y, 15.11), X * 16.95, 3.15, glass, 0xfff4d7);
        for s in [-1., 1.] {
            glazing(
                m,
                Vec3::new(17.62 * s, y, -1.),
                -Z * s * 15.2,
                3.1,
                glass,
                0xcde7fb,
            );
        }
        m.block(
            [0., y + 1.8, 15.26],
            [35., 0.52, 0.66],
            if i == 0 { RED } else { GOLD },
        );
    }
    for s in [-1., 1.] {
        let a = Vec3::new(17.77 * s, 16., 7.);
        m.decal(
            a,
            -Z * s * 5.,
            Y * 6.7,
            if s < 0. { AD_P01 } else { AD_P04 },
            0xffffff,
        );
        m.decal(
            Vec3::new(17.77 * s, 28., -1.),
            -Z * s * 10.,
            Y * 2.5,
            AD_H03,
            0xffffff,
        );
    }
    // Each glass bay is its own tenant. A color strip picks out the
    // individual levels on both ends of the long approach.
    let palette = [0xdc4679, 0x408fdc, 0x53ac9e, 0xe74336, 0xfac540, 0x8536a4];
    let tenants = [AD_H01, AD_H02, AD_H03, AD_H04];
    for floor in 2..8 {
        let y = 2.2 + 4.15 * floor as f32;
        for bay in 0..4 {
            let front = Vec3::new(-4.3 + 6.0 * bay as f32, y, 15.31);
            let c = palette[(floor * 3 + bay) % palette.len()];
            quad(m, front, X * 2.93, Y * 1.46, c);
            m.decal(
                front + Z * 0.08,
                X * 2.68,
                Y * 0.72,
                tenants[(bay + floor) % 4],
                0xffffff,
            );
        }
        for side in [-1., 1.] {
            for bay in 0..3 {
                let face = Vec3::new(side * 17.63, y + 1.91, -5. + bay as f32 * 7.7);
                quad(m, face, Z * 3.8, Y * 0.48, palette[(bay + floor) % 6]);
            }
            if floor < 6 {
                let face = Vec3::new(side * 17.88, y, -4.4);
                m.decal(
                    face,
                    -Z * side * 4.6,
                    Y * 1.17,
                    tenants[floor % 4],
                    0xffffff,
                );
            }
        }
    }
    entrance(m, 15.35, 3., GOLD);
    m.block([0., 4.24, 16.8], [36., 0.85, 3.7], RED);
    // The street-level fascia turns the corner toward the station.
    m.block([0., 6.87, 16.58], [36.6, 4.67, 3.19], GOLD);
    for side in [-1., 1.] {
        let at = Vec3::new(side * 17.9, 6.87, 0.49);
        m.block(at.to_array(), [0.8, 4.67, 35.3], GOLD);
        marquee(m, at + X * side * 0.49, -Z * side, &VOLT, 3.45, 0xbd1428);
        m.block([side * 17.88, 4.19, -0.82], [1.48, 0.61, 32.], RED);
        for i in -2..=2 {
            let at = Vec3::new(side * 18.67, 4.22, i as f32 * 6.4 - 0.8);
            m.decal(
                at,
                -Z * side * 3.09,
                Y * 0.71,
                tenants[(i + 2) as usize % 4],
                0xffffff,
            );
        }
    }
    marquee(m, Vec3::new(0., 7.32, 18.33), X, &VOLT, 3.24, 0xbd1428);
    for side in [-1., 1.] {
        lettering(
            m,
            Vec3::new(side * 14.69, 7.37, 18.34),
            X,
            "VOLT",
            0.32,
            0x193f8c,
        );
    }
    for i in -2_i32..=2 {
        let ad = [AD_H04, AD_H01, AD_H03, AD_H02, AD_H04][(i + 2) as usize];
        m.decal(
            Vec3::new(i as f32 * 6.8, 4.41, 18.74),
            X * 3.3,
            Y * 0.84,
            ad,
            0xffffff,
        );
    }
    m.block([-12.1, 20., 15.68], [8., 28., 1.37], GOLD);
    sign(m, Vec3::new(-12.1, 20.43, 16.45), X, &RADIO, 4.96, RED);
    m.block([5., 18.9, 15.79], [13., 17.1, 0.31], DARK);
    m.decal(
        Vec3::new(5., 18.9, 16.06),
        X * 6.15,
        Y * 8.2,
        AD_P02,
        0xffffff,
    );
    m.block([0., 33.25, 15.82], [34., 4.5, 0.91], GOLD);
    lettering(
        m,
        Vec3::new(1., 33.2, 16.54),
        X,
        "VOLT RADIO",
        0.71,
        0xa42431,
    );
}

fn department(m: &mut Mesh) {
    // Alternating pale floor bands wrap the red store. A stepped glass
    // central atrium carries the masthead above the main entrance.
    m.tiled_block(
        [0., 22., -1.],
        [40., 44., 39.],
        RED,
        jh_art::ELECTRIC_WALL,
        3.,
    );
    m.block([3., 46., -2.], [27., 4., 27.], 0xd8d5c9);
    condensers(m, Vec3::new(2., 48., 6.), 9);
    condensers(m, Vec3::new(2., 48., -10.), 9);
    for s in [-1., 1.] {
        let front = Vec3::new(20.59 * s, 21., -5.64);
        m.block([20.28 * s, 21., -5.64], [0.56, 26., 19.], RED);
        // A large original camera silhouette on the end walls. Concentric
        // lens rings and the viewfinder can be read before the store name.
        let right = -Z * s;
        let out = X * s;
        quad(m, front + out * 0.07, right * 8.4, Y * 5.45, CREAM);
        quad(
            m,
            front + out * 0.1 + Y * 6.11,
            right * 3.88,
            Y * 0.93,
            CREAM,
        );
        quad(
            m,
            front + out * 0.13 + Y * 4.03 + right * 6.26,
            right * 1.22,
            Y * 0.58,
            DARK,
        );
        for (i, (radius, tint)) in [
            (5.1, DARK),
            (4.42, 0xd7b148),
            (4.12, 0x222855),
            (3.48, 0x3681b5),
            (2.56, 0x132645),
        ]
        .into_iter()
        .enumerate()
        {
            let centre = front + out * (0.16 + i as f32 * 0.063);
            let rim = |k: usize| {
                let (a, b) = (k as f32 * std::f32::consts::TAU / 32.).sin_cos();
                (centre + (right * a + Y * b) * radius).to_array()
            };
            for k in 0..32 {
                m.tri(centre.to_array(), rim(k), rim(k + 1), tint);
            }
        }
        quad(
            m,
            front + out * 0.51 - right * 1.3 + Y * 1.31,
            right * 0.6,
            Y * 0.53,
            CREAM,
        );
        marquee(m, front + out * 0.1 - Y * 9.48, right, &SORA, 2.72, CREAM);
        for i in -2..=2 {
            m.decal(
                Vec3::new(20.5 * s, 5.65, i as f32 * 7.85),
                right * 3.73,
                Y * 0.96,
                [AD_H02, AD_H01, AD_H03, AD_H04, AD_H02][(i + 2) as usize],
                0xffffff,
            );
        }
    }
    for floor in 0..9 {
        let y = 2.35 + 4.25 * floor as f32;
        let glass = if floor == 0 { SHOP_01 } else { WINDOW_03 };
        for s in [-1., 1.] {
            glazing(
                m,
                Vec3::new(13. * s, y, 18.63),
                X * 6.3,
                3.25,
                glass,
                0xfaeddf,
            );
            glazing(
                m,
                Vec3::new(20.11 * s, y, -1.),
                -Z * s * 18.9,
                3.2,
                glass,
                0xcde9f5,
            );
        }
        m.block([0., y + 1.9, -1.], [40.45, 0.47, 39.45], CREAM);
    }
    m.block([0., 22., 19.45], [13., 44., 2.], 0x263759);
    for i in 0..10 {
        glazing(
            m,
            Vec3::new(0., 2.25 + 4.24 * i as f32, 20.57),
            X * 6.2,
            3.9,
            if i % 3 == 0 { LIT_03 } else { WINDOW_03 },
            0xc6dbed,
        );
    }
    entrance(m, 20.75, 0.8, RED);
    m.block([0., 4.8, 20.], [41., 0.94, 3.6], 0xe32742);
    for s in [-1., 1.] {
        m.decal(
            Vec3::new(20.4 * s, 21., 9.),
            -Z * s * 3.,
            Y * 12.,
            AD_V03,
            0xffffff,
        );
        m.decal(
            Vec3::new(13. * s, 21., 19.),
            X * 5.1,
            Y * 6.8,
            if s < 0. { AD_P04 } else { AD_P01 },
            0xffffff,
        );
        m.decal(
            Vec3::new(20.4 * s, 40.9, -1.),
            -Z * s * 12.,
            Y * 2.83,
            AD_H01,
            0xffffff,
        );
    }
    m.block([0., 40.82, 19.95], [40.7, 6.48, 2.27], RED);
    lettering(
        m,
        Vec3::new(0., 40.82, 21.17),
        X,
        "SORA CAMERA",
        0.81,
        CREAM,
    );
    lettering(m, Vec3::new(0., 4.79, 21.91), X, "SORA", 0.16, CREAM);
    m.block([0., 8.05, 20.85], [41., 5.5, 1.82], RED);
    marquee(m, Vec3::new(0., 8.16, 21.89), X, &SORA, 4.2, CREAM);
    for side in [-1., 1.] {
        let front = Vec3::new(16.38 * side, 8.16, 21.89);
        quad(m, front, X * 2.43, Y * 2.43, CREAM);
        lettering(m, front + Z * 0.06, X, "9F", 0.44, RED);
    }
}

#[test]
fn the_three_station_landmarks_stay_within_their_footprints() {
    let art = crate::baked();
    let mut mesh = Mesh {
        layer: 1,
        ..Default::default()
    };
    let track = simulation::Track::default();
    let mut triangles = 0;
    for id in 41000..=41002 {
        let lot = track.district.plots.iter().find(|p| p.id == id).unwrap();
        building(&mut mesh, lot, &art);
        for v in &mesh.verts {
            let [x, y, z] = v.p;
            assert!(
                x.abs().max(z.abs()) <= lot.width * 0.5 && y.is_finite(),
                "{id} {:?}",
                v.p
            );
        }
        triangles += mesh.verts.len() / 3;
        mesh.verts.clear();
    }
    assert!(
        triangles < 20_000,
        "Station square used {triangles} triangles"
    );
}
