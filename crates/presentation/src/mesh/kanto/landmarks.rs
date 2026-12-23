// SPDX-License-Identifier: GPL-3.0-only
//! The three shops opposite Electric Town South, from the Kanto sightline study.
use super::{Mesh, cuboid, quad, shops::station, sign, world};
use glam::Vec3;
use jh_art::{AD_H01, AD_H02, AD_H03, AD_P02, SHOP_01, SHOP_02, WINDOW_03};
use simulation::akiba::Building;

const CREAM: u32 = 0xfff8e7;
const INK: u32 = 0x142536;
const GLASS: u32 = 0x385e74;
const GOLD: u32 = 0xffcc31;

// Footprints run counterclockwise. Each straight wall reads left to right
// from the street, so the arcade is on the left when looking south from JR.
struct Wall<'a> {
    mesh: &'a mut Mesh,
    origin: [f32; 2],
    right: [f32; 2],
    width: f32,
    base: f32,
}

impl<'a> Wall<'a> {
    fn new(mesh: &'a mut Mesh, b: &Building, edge: usize) -> Self {
        let ring = &b.footprint;
        let origin = ring[edge];
        let end = ring[(edge + 1) % ring.len()];
        let dx = end[0] - origin[0];
        let dy = end[1] - origin[1];
        debug_assert!(dx == 0.0 || dy == 0.0);
        let width = dx.hypot(dy);
        Self {
            mesh,
            origin,
            right: [dx / width, dy / width],
            width,
            base: b.base,
        }
    }

    fn point(&self, u: f32, z: f32, depth: f32) -> [f32; 3] {
        let [x, y] = self.origin;
        let [dx, dy] = self.right;
        [
            x + dx * u + dy * depth,
            y + dy * u - dx * depth,
            self.base + z,
        ]
    }

    fn print(&mut self, corners: [[f32; 2]; 4], depth: f32, color: u32) {
        let points = corners.map(|[u, z]| self.point(u, z, depth));
        quad(self.mesh, points, color);
    }

    fn panel(&mut self, [a, b]: [f32; 2], [z, h]: [f32; 2], depth: f32, color: u32) {
        self.print([[a, z], [b, z], [b, h], [a, h]], depth, color);
    }

    fn decal(&mut self, [a, b]: [f32; 2], [z, h]: [f32; 2], depth: f32, material: u32, tint: u32) {
        let center = self.point((a + b) * 0.5, (z + h) * 0.5, depth);
        let across = Vec3::new(self.right[0], 0., -self.right[1]);
        self.mesh.decal(
            Vec3::from_array(world(center)),
            across * ((b - a) * 0.5),
            Vec3::Y * ((h - z) * 0.5),
            material,
            tint,
        );
    }

    fn trim(&mut self, [a, b]: [f32; 2], [z, h]: [f32; 2], depth: f32, color: u32) {
        let [x, y, lo] = self.point(a, z, 0.0);
        let [u, v, hi] = self.point(b, h, depth);
        cuboid(
            self.mesh,
            [x.min(u), y.min(v), lo],
            [x.max(u), y.max(v), hi],
            color,
        );
    }

    fn label(
        &mut self,
        [a, b]: [f32; 2],
        [z, h]: [f32; 2],
        depth: f32,
        text: &str,
        fg: u32,
        bg: u32,
    ) {
        let [x, y, lo] = self.point(a, z, depth);
        let [u, v, hi] = self.point(b, h, depth);
        sign(self.mesh, [x, y], [u, v], [lo, hi], text, fg, bg);
    }

    fn sun(&mut self, x: f32, z: f32, radius: f32, depth: f32, color: u32) {
        // Three trapezoids form an octagon without a fan of small triangles.
        let p = radius * (std::f32::consts::SQRT_2 - 1.0);
        let r = radius;
        self.panel([x - r, x + r], [z - p, z + p], depth, color);
        self.print(
            [
                [x - r, z + p],
                [x + r, z + p],
                [x + p, z + r],
                [x - p, z + r],
            ],
            depth,
            color,
        );
        self.print(
            [
                [x - p, z - r],
                [x + p, z - r],
                [x + r, z - p],
                [x - r, z - p],
            ],
            depth,
            color,
        );
    }
}

pub(super) fn build(m: &mut Mesh, b: &Building) {
    let neighbor = if b.id == "radio_kaikan" {
        simulation::akiba::plan()
            .buildings
            .iter()
            .find(|n| n.id == "shop_180")
    } else {
        None
    };
    station::envelope(m, b, neighbor.map_or(0., |n| n.base + n.height - b.base));
    let mut front = Wall::new(m, b, 2);
    storefront(&mut front, b.id);
    match b.id {
        "namco" => {
            arcade(&mut front, b.height);
            station_lane(&mut Wall::new(m, b, 1));
        }
        "sofmap" => escalators(&mut front),
        "radio_kaikan" => {
            let width = b.footprint[1][0] - b.footprint[0][0];
            radio(&mut front, width, b.height);
        }
        _ => unreachable!("only the three station landmarks have custom fronts"),
    }
    if neighbor.is_none() {
        card_lane(m, b);
    }
}

fn storefront(f: &mut Wall<'_>, id: &str) {
    let (left, right, accent, poster) = match id {
        "radio_kaikan" => (4.9, 14.9, 0xffc455, AD_H03),
        "sofmap" => (8.7, 13.6, 0x93d9ff, AD_H01),
        _ => (5.1, 11.5, 0xff7c51, AD_H02),
    };
    f.panel([0., f.width], [0.04, 3.84], 0.035, INK);
    // A closed glazed pair sits behind splayed bronze jambs. All pieces
    // stay in front of the solid wall, with no passage through the shell.
    let center = (left + right) * 0.5;
    let half = (right - left) * 0.36;
    for side in [-1., 1.] {
        let inner = center + side * half;
        let outer = center + side * (half + 0.72);
        let glass = if side < 0. {
            [inner, center - 0.05]
        } else {
            [center + 0.05, inner]
        };
        let leaves = if id == "radio_kaikan" { 3 } else { 2 };
        let pitch = (glass[1] - glass[0]) / leaves as f32;
        for j in 0..leaves {
            let u = glass[0] + j as f32 * pitch;
            f.decal(
                [u + 0.05, u + pitch - 0.05],
                [0.12, 2.65],
                0.075,
                WINDOW_03,
                if j == 0 { 0x91adb2 } else { 0x647e8c },
            );
            f.panel([u - 0.02, u + 0.02], [0.08, 2.68], 0.15, 0x90a3ae);
        }
        f.panel(glass, [1.04, 1.16], 0.12, accent);
        for u in [inner, center + side * 0.12] {
            f.panel([u - 0.045, u + 0.045], [0.1, 2.7], 0.16, 0xabb8b8);
        }
        let mut face = [
            f.point(inner, 0.08, 0.11),
            f.point(outer, 0.08, 0.66),
            f.point(outer, 3.5, 0.66),
            f.point(inner, 2.7, 0.11),
        ];
        if side < 0. {
            face.reverse();
        }
        quad(f.mesh, face, if side < 0. { 0x9a6240 } else { 0x68412d });
        f.trim([outer - 0.09, outer + 0.09], [0.07, 3.55], 0.71, 0x493731);
        f.panel([outer - 0.05, outer + 0.05], [0.29, 3.3], 0.74, accent);
    }
    f.trim([left, right], [3.42, 3.64], 0.79, 0x253339);
    for (i, depth) in [0.2, 0.43, 0.66].into_iter().enumerate() {
        let z = 2.75 + i as f32 * 0.24;
        let span = half + i as f32 * 0.29;
        f.panel(
            [center - span, center + span],
            [z, z + 0.10],
            depth,
            0xffedb2,
        );
    }
    // Narrow display bays flank the wider doorway. The west tenant at
    // Radio Kaikan has a warmer palette and a separate illuminated header.
    for (a, b) in [(0., left), (right, f.width)] {
        let n = ((b - a) / 3.65).ceil() as usize;
        let bay = (b - a) / n as f32;
        for i in 0..n {
            let x = a + i as f32 * bay;
            let glass = [x + 0.13, x + bay - 0.13];
            let warm = id == "radio_kaikan" && x > 19.;
            if id == "namco" {
                machines(f, x, bay, i);
            } else {
                f.decal(
                    glass,
                    [0.22, 2.79],
                    0.14,
                    if warm { SHOP_02 } else { SHOP_01 },
                    CREAM,
                );
                if i.is_multiple_of(2) {
                    f.decal(glass, [2.86, 3.45], 0.19, poster, CREAM);
                } else {
                    f.panel(glass, [3.12, 3.28], 0.19, accent);
                }
            }
            f.trim([x + 0.02, x + 0.12], [0.08, 3.59], 0.25, 0x64717a);
        }
    }
}

fn machines(f: &mut Wall<'_>, x: f32, width: f32, index: usize) {
    let neon = [0xff5b59, 0x65e0ef, 0xffbf49][index % 3];
    let mid = x + width * 0.5;
    let bay = [x + 0.14, x + width - 0.14];
    f.panel(bay, [0.24, 3.09], 0.1, 0x20344f);
    f.panel(bay, [2.89, 3.05], 0.15, neon);
    if index % 3 == 1 {
        f.decal([mid - 0.78, mid + 0.78], [0.51, 2.68], 0.16, AD_P02, CREAM);
    } else {
        for i in 0..2 {
            let u = x + width * (0.25 + 0.5 * i as f32);
            let r = width * 0.20;
            f.panel([u - r, u + r], [0.42, 2.61], 0.15, 0xd1d5d3);
            f.panel([u - r + 0.06, u + r - 0.06], [0.97, 2.43], 0.19, 0x244967);
            f.panel([u - r, u + r], [0.73, 0.93], 0.2, neon);
            f.panel([u - 0.04, u + 0.04], [1.82, 2.45], 0.22, CREAM);
            f.sun(u, 1.42, 0.28, 0.23, if i == 0 { neon } else { 0xffdf8c });
        }
    }
}

fn arcade(f: &mut Wall<'_>, h: f32) {
    let end = f.width - 3.5;
    f.trim([0.3, end], [7.5, h - 1.0], 0.88, INK);
    f.panel([0.8, end - 0.5], [8.1, h - 1.6], 0.94, 0xea4941);
    for z in [9.0, 17.0] {
        f.print(
            [
                [0.8, z],
                [end - 0.5, z + 8.0],
                [end - 0.5, z + 11.0],
                [0.8, z + 3.0],
            ],
            1.0,
            0x98345b,
        );
    }
    let x = end / 2.0;
    f.sun(x, 19.0, 5.25, 1.06, 0xffb548);
    f.print(
        [
            [x - 3.8, 17.4],
            [x - 0.7, 18.0],
            [x + 1.0, 26.0],
            [x - 2.0, 21.8],
        ],
        1.12,
        CREAM,
    );
    f.print(
        [
            [x - 3.8, 17.4],
            [x + 4.0, 19.1],
            [x + 4.0, 20.7],
            [x - 3.0, 19.1],
        ],
        1.12,
        CREAM,
    );
    f.print(
        [
            [x - 1.7, 12.4],
            [x + 4.0, 19.1],
            [x + 2.0, 19.2],
            [x - 1.0, 16.0],
        ],
        1.12,
        CREAM,
    );

    // Bevel the display frame. The building retains its rectangular footprint.
    let mut bevel = |a: f32, b: f32, z: f32, top: f32, d: f32, color| {
        let at = |t, level| f.point(end + t * 3.5, level, 0.88 - 0.84 * t + d);
        let points = [at(a, z), at(b, z), at(b, top), at(a, top)];
        quad(f.mesh, points, color);
    };
    bevel(0.0, 1.0, 7.5, h - 1.0, 0.0, CREAM);
    bevel(0.13, 0.86, 9.0, h - 3.0, 0.06, 0xd64a36);
    for i in 0..7 {
        let z = 10.0 + i as f32 * 3.0;
        bevel(0.26, 0.73, z, z + 1.6, 0.12, 0xffedaa);
    }
    f.trim([0.0, f.width], [3.7, 7.54], 0.96, CREAM);
    f.label(
        [3.0, f.width - 2.0],
        [3.86, 7.38],
        1.02,
        "NAMCO",
        0xdb332d,
        CREAM,
    );
}

fn escalators(f: &mut Wall<'_>) {
    let blue = 0x184999;
    f.trim([0.25, f.width - 0.25], [3.65, 6.6], 0.77, blue);
    f.label(
        [1.0, f.width - 1.0],
        [3.78, 6.47],
        0.84,
        "SOFMAP",
        CREAM,
        blue,
    );
    f.panel([1.0, f.width - 0.6], [6.6, 23.6], 0.08, GLASS);
    for (i, floor) in ["2F", "3F", "4F", "5F"].into_iter().enumerate() {
        let z = 7.4 + i as f32 * 3.8;
        let (a, b) = if i % 2 == 0 {
            (z, z + 3.8)
        } else {
            (z + 3.8, z)
        };
        f.panel([1.0, f.width - 0.6], [z - 0.61, z + 0.3], 0.18, CREAM);
        f.label([15.3, 17.4], [z + 0.3, z + 3.2], 0.33, floor, CREAM, blue);
        // The darker underside separates the descending flight from the glazing.
        for (y, t, d, color) in [
            (-0.89, 1.74, 0.38, INK),
            (-0.65, 1.5, 0.44, CREAM),
            (-0.46, 1.12, 0.50, 0x5684a0),
            (0.37, 0.14, 0.56, 0xb6e1e5),
        ] {
            f.print(
                [
                    [3.5, a + y],
                    [13.3, b + y],
                    [13.3, b + y + t],
                    [3.5, a + y + t],
                ],
                d,
                color,
            );
        }
        let landing = if i % 2 == 0 { [2.1, 3.5] } else { [13.3, 14.7] };
        f.panel(landing, [z - 0.65, z + 0.85], 0.44, CREAM);
        f.panel(landing, [z - 0.46, z + 0.66], 0.5, GLASS);
    }
}

fn radio(f: &mut Wall<'_>, width: f32, h: f32) {
    f.panel([0.0, 20.2], [8.0, h - 8.0], 0.05, 0x223849);
    f.trim([0.6, 8.2], [9.0, h - 9.0], 0.27, CREAM);
    for (i, (word, bg)) in [
        ("TOOLS", 0x226c72),
        ("MODELS", 0xce6739),
        ("BOOKS", 0x315880),
        ("CARDS", 0xce3d34),
        ("KITS", 0x43746c),
        ("HOBBY", 0x704593),
    ]
    .into_iter()
    .enumerate()
    {
        let z = 9.5 + i as f32 * 4.0;
        f.label([1.0, 7.8], [z, z + 3.5], 0.33, word, CREAM, bg);
    }
    f.trim([8.7, 19.8], [9.0, h - 9.0], 0.28, CREAM);
    f.panel([9.1, 19.4], [9.4, h - 9.4], 0.35, 0x137e9c);
    f.sun(14.1, 23.5, 4.8, 0.41, 0xff8a56);
    f.sun(14.1, 23.5, 3.8, 0.47, 0xffcd64);
    f.print(
        [[9.1, 9.4], [19.4, 9.4], [16.7, 23.0], [13.0, 15.5]],
        0.53,
        CREAM,
    );
    f.print(
        [[9.1, 9.4], [18.7, 9.4], [16.0, 18.8], [14.2, 15.5]],
        0.59,
        0x194572,
    );
    // Only the entrance gets yellow louvers. The west bay stays dark.
    let split = width * 0.60;
    f.trim([0.0, f.width], [3.85, 8.6], 0.91, 0x1f242a);
    f.trim([0.0, split], [3.95, 8.64], 1.14, GOLD);
    for i in 0..25 {
        let u = i as f32 * split / 25.0;
        f.panel([u, u + 0.18], [4.0, 8.6], 1.19, 0xd79922);
    }
    f.label(
        [0.5, split - 0.5],
        [4.65, 7.86],
        1.26,
        "RADIO KAIKAN",
        0xc72c26,
        GOLD,
    );
    f.label(
        [split + 0.22, f.width - 0.42],
        [4.7, 7.85],
        0.99,
        "THE AKIBA",
        CREAM,
        0x1f242a,
    );
    f.trim([0.0, split], [3.7, 4.13], 1.24, 0xaf332a);
    for x in [0.3, split - 0.85] {
        f.trim([x, x + 0.55], [0.05, 3.7], 0.37, 0x965a41);
    }
}

fn station_lane(f: &mut Wall<'_>) {
    let bay = f.width / 9.0;
    for i in 0..9 {
        let u = i as f32 * bay;
        f.panel([u, u + bay], [0.1, 3.76], 0.08, INK);
        if matches!(i, 2 | 7) {
            f.decal(
                [u + 0.26, u + bay - 0.26],
                [0.18, 2.81],
                0.13,
                jh_art::ELECTRIC_WINDOW,
                0x94afbe,
            );
            for x in [u + 0.23, u + bay * 0.5, u + bay - 0.31] {
                f.panel([x, x + 0.08], [0.13, 2.88], 0.18, CREAM);
            }
            f.panel([u + 0.22, u + bay - 0.22], [1.08, 1.22], 0.22, 0xee553b);
            f.trim([u + 0.13, u + bay - 0.13], [2.92, 3.13], 0.53, INK);
        } else {
            machines(f, u, bay, i);
        }
        f.trim([u + 0.02, u + 0.14], [0.1, 3.21], 0.27, 0x66717a);
        if i == 4 {
            f.decal(
                [u - bay * 0.5, u + bay * 1.5],
                [3.92, 5.8],
                0.15,
                AD_H02,
                CREAM,
            );
        } else if i % 3 == 1 {
            f.label(
                [u - bay, u + bay * 2.0],
                [3.9, 5.83],
                0.15,
                "NAMCO",
                0xd5342b,
                CREAM,
            );
        }
    }
    f.trim([0.0, f.width], [3.22, 3.61], 0.42, 0xcf432d);
    // The two blades face both approaches above the western sidewalk.
    for (u, bg) in [(4.0, 0x1c5187), (f.width - 2.0, 0xbf4131)] {
        f.trim([u - 0.13, u + 0.13], [3.94, 7.9], 1.12, INK);
        for side in [-1.0, 1.0] {
            let at = |d| {
                let [x, y, _] = f.point(u + side * 0.17, 0.0, 0.56 + d * side);
                [x, y]
            };
            let (left, right) = (at(0.49), at(-0.49));
            for (i, letter) in ["G", "A", "M", "E"].into_iter().enumerate() {
                let z = f.base + 6.9 - i as f32 * 0.95;
                sign(f.mesh, left, right, [z, z + 0.86], letter, CREAM, bg);
            }
        }
    }
}

pub(super) fn card_lane(m: &mut Mesh, b: &Building) {
    let f = &mut Wall::new(m, b, 0);
    let count = if f.width > 26. { 5 } else { 3 };
    let span = f.width / count as f32;
    let shops = [
        ("CARDS", 0x1a5888),
        ("BOOKS", 0x1c776f),
        ("TRADE", 0x963b36),
        ("HOBBY", 0x405885),
        ("USED", 0xb94730),
    ];
    let offset = match b.id {
        "namco" => 3,
        "sofmap" => 1,
        _ => 0,
    };
    for i in 0..count {
        let (word, bg) = shops[(i + offset) % shops.len()];
        let a = i as f32 * span;
        let end = a + span;
        f.trim([a + 0.1, end - 0.1], [0.08, 3.15], 0.2, INK);
        f.panel([a + 0.35, end - 0.35], [0.52, 2.5], 0.26, GLASS);
        let door = if (i + offset) % 2 == 0 { 1.52 } else { 0. };
        if door > 0. {
            f.decal(
                [a + 0.24, a + 1.6],
                [0.12, 2.58],
                0.36,
                jh_art::DOOR_01,
                CREAM,
            );
            f.panel([a + 1.21, a + 1.29], [0.88, 1.51], 0.41, 0xd1c3a8);
        }
        let count = if door > 0. { 4 } else { 6 };
        let cell = (span - 1. - door) / count as f32;
        for k in 0..count {
            for row in 0..2 {
                let x = a + door + 0.5 + k as f32 * cell;
                let z = 0.72 + row as f32 * 0.83;
                let color = [0xd69247, 0xabcad4, 0xc1a48a, 0xa9b865][(i + row * 2 + k) % 4];
                f.panel([x, x + cell * 0.78], [z, z + 0.63], 0.32, color);
            }
        }
        f.trim([a + 0.04, end - 0.04], [2.77, 3.42], 0.9, bg);
        f.label([a + 0.22, end - 0.22], [2.82, 3.37], 0.96, word, CREAM, bg);
        f.panel([a + 0.3, end - 0.3], [2.58, 2.72], 0.34, 0xffefb6);
    }
}
