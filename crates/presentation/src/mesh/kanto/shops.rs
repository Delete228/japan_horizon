// SPDX-License-Identifier: GPL-3.0-only
//! Narrow shops on the Akihabara approach and the end of the station lane.
use super::{Mesh, cuboid, shell, sign, world};
use glam::Vec3;
use jh_art::{
    AD_H01, AD_H02, AD_H03, AD_H04, AD_H08, AD_V01, AD_V02, AD_V03, AD_V04, SHOP_01, SHOP_02,
    WINDOW_03,
};
use simulation::akiba::Building;

const WALLS: [u32; 7] = [
    0xc6b9a7, 0xb8c2c4, 0xdfddcb, 0xc1afa0, 0x9ba9ad, 0xd0cabc, 0xac8172,
];
const FASCIAS: [u32; 5] = [AD_H01, AD_H02, AD_H03, AD_H04, AD_H08];
const POSTERS: [u32; 4] = [AD_V01, AD_V02, AD_V03, AD_V04];

// Local coordinates run left to right as seen from the pavement.
struct Front {
    centre: Vec3,
    right: Vec3,
    half: f32,
}

impl Front {
    fn at(&self, x: f32, y: f32, depth: f32) -> Vec3 {
        self.centre + self.right * x + Vec3::Y * y + self.right.cross(Vec3::Y) * depth
    }

    fn panel(&self, m: &mut Mesh, [l, b, r, t]: [f32; 4], depth: f32, color: u32) {
        m.quad(
            [[l, b], [r, b], [r, t], [l, t]].map(|[x, y]| self.at(x, y, depth).to_array()),
            color,
        );
    }

    fn decal(&self, m: &mut Mesh, [l, b, r, t]: [f32; 4], depth: f32, art: u32, tint: u32) {
        m.decal(
            self.at((l + r) * 0.5, (b + t) * 0.5, depth),
            self.right * ((r - l) * 0.5),
            Vec3::Y * ((t - b) * 0.5),
            art,
            tint,
        );
    }

    // Reserve the large fields of color for the two corners facing the bridge.
    // Each shop keeps the same identity around the turn onto Chuo.
    fn corner(&self, m: &mut Mesh, camera: bool, south: bool) {
        let (image, brand, accent) = if camera {
            (jh_art::AD_P01, AD_H01, 0xb1322a)
        } else {
            (jh_art::AD_P02, AD_H02, 0x1a417c)
        };
        let w = self.half - 0.18;
        let top = if camera { 17.2 } else { 13.6 };
        if south {
            self.panel(m, [-w, 4., w, top], 0.14, 0x253443);
            self.decal(
                m,
                [-w + 0.18, 4.35, w - 0.18, top - 0.25],
                0.18,
                image,
                0xfff8ed,
            );
        } else {
            let end = if camera { w } else { -w };
            let x = end - end.signum() * 1.56;
            self.panel(m, [x - 1.43, 4., x + 1.43, top], 0.14, accent);
            self.decal(
                m,
                [x - 1.24, 4.35, x + 1.24, top - 0.26],
                0.18,
                if camera { AD_V01 } else { AD_V02 },
                0xffffff,
            );
        }
        self.panel(m, [-w, top, w, top + 1.94], 0.22, accent);
        let half = w.min(4.1);
        self.decal(
            m,
            [-half, top + 0.06, half, top + 1.88],
            0.25,
            brand,
            0xffffff,
        );
    }

    // Projecting signs are legible along the avenue, where flush signs
    // disappear edge-on. Both faces stay above the sidewalk.
    fn blade(&self, m: &mut Mesh, brand: usize, height: f32) {
        let direction = self.right.cross(Vec3::Y);
        let anchor = 1.2 - self.half;
        let half = height * 0.125;
        let p = self.at(anchor, 4.6 + height * 0.5, 0.25 + half);
        let extent = direction.abs() * (half + 0.035)
            + self.right.abs() * 0.105
            + Vec3::Y * (height * 0.5 + 0.12);
        m.block(p.to_array(), (extent * 2.).to_array(), 0x414759);
        for side in [-1., 1.] {
            m.decal(
                p + self.right * (0.13 * side),
                -direction * (half * side),
                Vec3::Y * (height * 0.5),
                POSTERS[brand],
                0xffffff,
            );
        }
        for y in [4.86, 4.34 + height] {
            let bracket = self.at(anchor, y, 0.14);
            let size = direction.abs() * 0.28 + self.right.abs() * 0.14 + Vec3::Y * 0.16;
            m.block(bracket.to_array(), size.to_array(), 0x414759);
        }
    }

    fn upper(&self, m: &mut Mesh, height: f32, index: usize, style: usize, detailed: bool) {
        // Separate the compact masonry bays, a steel curtain wall, and
        // older ribbon glazing by their proportions as well as their tint.
        let pitch = [3.35, 4.15, 3.8, 3.15, 3.65][style];
        let opening = [1.46, 3.38, 2.38, 1.94, 2.71][style];
        let width = self.half - [0.24, 0.12, 0.5, 0.68, 0.38][style];
        let count = (width * 2. / [3.4, 4.8, 2.7, 3.3, 4.2][style])
            .round()
            .max(1.) as usize;
        let step = width * 2. / count as f32;
        let gap = [0.06, 0.12, 0.29, 0.49, 0.2][style];
        let mut floor = 0;
        let mut y = 4.52;
        if style == 1 && height > 8. {
            self.panel(m, [-width, 4.15, width, height - 0.3], 0.025, 0x293e50);
        }
        while y + opening < height - 0.28 {
            let lit = (index + floor * 3).is_multiple_of(7);
            let tint = if lit {
                0xffe4ab
            } else {
                [0xb2cedb, 0xb0cdd2, 0x95b2c2, 0xc7c8c0, 0x7397b6][style]
            };
            let material = if style == 1 || style == 4 {
                jh_art::ELECTRIC_WINDOW
            } else {
                WINDOW_03
            };
            let bays = if detailed { count } else { 1 };
            for i in 0..bays {
                let a = -width + step * i as f32;
                let b = if detailed { a + step } else { width };
                let rect = [a + gap, y, b - gap, y + opening];
                if detailed && lit && (i + index).is_multiple_of(3) {
                    self.decal(m, rect, 0.06, jh_art::LIT_03, 0xffde9f);
                } else if detailed || count == 1 {
                    self.decal(m, rect, 0.06, material, tint);
                } else {
                    let [l, b, r, t] = rect;
                    let repeat = count as f32;
                    m.uv_quad(
                        [[l, b], [r, b], [r, t], [l, t]]
                            .map(|[x, h]| self.at(x, h, 0.06).to_array()),
                        [[0., 1.], [repeat, 1.], [repeat, 0.], [0., 0.]],
                        material,
                        tint,
                    );
                }
            }
            if detailed && (style == 0 || style == 4) {
                self.panel(m, [-width, y - 0.21, width, y - 0.04], 0.087, 0x54616a);
            }
            floor += 1;
            y += pitch;
        }
        if detailed && height > 7. {
            let tone = if style == 3 { 0x743e39 } else { 0x3a4856 };
            self.panel(
                m,
                [-self.half, height - 0.4, self.half, height - 0.1],
                0.07,
                tone,
            );
        }
    }

    fn shopfront(&self, m: &mut Mesh, index: usize, brand: usize, street: bool) {
        let w = self.half;
        let bays = (2. * w / 6.5).ceil() as usize;
        let step = 2. * w / bays as f32;
        let food = brand >= 3;
        let trim = [0x9e362e, 0x204584, 0x3f454a, 0x85244b, 0x623e32][brand];
        let tone = if food { 0xffe4be } else { 0xfffdf0 };
        self.panel(m, [-w, 0.03, w, 3.03], 0.025, 0x1f303c);
        for i in 0..bays {
            let a = i as f32 * step - w + 0.12;
            let b = a + step - 0.24;
            let door = street && i == index % bays && b - a > 3.25;
            let l = if door { a + 1.39 } else { a };
            if door {
                self.decal(
                    m,
                    [a, 0.05, a + 1.32, 2.95],
                    0.075,
                    jh_art::DOOR_01,
                    0xe7eef1,
                );
            }
            self.decal(
                m,
                [l, 0.12, b, 2.95],
                0.065,
                if food { SHOP_02 } else { SHOP_01 },
                tone,
            );
        }
        if !street {
            return;
        }
        let top = if food { 3.7 } else { 4.13 };
        self.panel(m, [-w, 2.95, w, top], 0.14, trim);
        let half = (w - 0.2).min(if food { 2.1 } else { 3.2 });
        let offset = if w > 5. { (w - half) * 0.78 } else { 0. };
        self.decal(
            m,
            [offset - half, 3.01, offset + half, top - 0.06],
            0.2,
            FASCIAS[brand],
            0xffffff,
        );
        // A short sloping hood casts a dark line below the fascia. It ends
        // above the sidewalk and leaves the street-level silhouette intact.
        if food || index.is_multiple_of(3) {
            let a = w - 0.11;
            let points = [
                self.at(-a, 3., 0.15),
                self.at(a, 3., 0.15),
                self.at(a, 2.7, 0.68),
                self.at(-a, 2.7, 0.68),
            ];
            m.quad(
                points.map(|p| p.to_array()),
                if food { 0xa0553a } else { 0x426e77 },
            );
            self.panel(m, [-a, 2.54, a, 2.7], 0.68, 0x302e38);
        }
    }
}

pub(super) fn build(m: &mut Mesh, b: &Building) {
    let id: usize =
        b.id.trim_start_matches("shop_")
            .parse()
            .expect("numbered shop");
    let ring = &b.footprint;
    let [_, south] = ring[0];
    let [east, north] = ring[2];
    let style = match id {
        14 => 2,
        13 | 79 => 1,
        80 => 3,
        136 => 4,
        137 => 0,
        _ => (id * 7 + b.height as usize) % 5,
    };
    let brand = match id {
        14 | 83 => 0,
        38 | 79 => 1,
        22 | 95 | 137 => 2,
        62 | 87 => 3,
        30 | 91 | 136 => 4,
        _ => (id * 3 + id / 7) % 5,
    };
    let wall = match style {
        3 => 0xb47561,
        4 => 0x899ea7,
        _ => WALLS[(id * 3 + b.height as usize) % WALLS.len()],
    };
    shell(m, b, wall);
    if b.id == "shop_153" {
        center(m, b);
        return;
    }
    for (edge, &[x, y]) in ring.iter().enumerate() {
        let [u, v] = ring[(edge + 1) % ring.len()];
        let span = (u - x).hypot(v - y);
        if span < 3. || (south < 0. && edge == 0) || (id == 154 && edge != 2) {
            continue;
        }
        let front = Front {
            centre: Vec3::from_array(world([(x + u) * 0.5, (y + v) * 0.5, b.base])),
            right: Vec3::new(u - x, 0., y - v) / span,
            half: span * 0.5,
        };
        let chuo = x == u && matches!(x.abs(), 13.0 | 15.0);
        let bridge = y == 11. && y == v && x.abs() < 45.;
        let return_street = y == v && (y == 11. || y == -9.);
        let along_road = x == u && matches!(x, -62.0 | -42.0 | 58.0 | 78.0 | 151.0 | 212.0);
        let across_road = y == v && matches!(y, 46.0 | 66.0 | 97.0 | 119.0 | 181.0 | 203.0 | 205.0);
        let street = chuo || return_street || along_road || across_road;
        front.shopfront(m, id, brand, street);
        front.upper(
            m,
            b.height,
            id,
            style,
            chuo || bridge || along_road || across_road,
        );
        if matches!(id, 14 | 79) && (chuo || bridge) {
            front.corner(m, id == 14, bridge);
        } else if chuo && matches!(id, 22 | 38 | 62 | 83 | 87 | 95) && brand < POSTERS.len() {
            front.blade(m, brand, 4.8 + 0.7 * (id % 3) as f32);
        } else if street && b.height >= 12. && (id + edge).is_multiple_of(2) {
            let left = 0.3 - front.half;
            front.decal(
                m,
                [left, 4.34, left + 1.72, 11.22],
                0.27,
                POSTERS[brand % 4],
                0xffffff,
            );
        }
    }
    if id == 122 {
        souvenir(m, east, north - 1., b.base);
    }
}

// The north wall closes the view across the crossing at the end of the lane.
fn center(m: &mut Mesh, b: &Building) {
    let x = b.footprint[0][0];
    let [u, y] = b.footprint[2];
    let z = b.base;
    let cream = 0xfff7dd;
    let red = 0x9d3932;
    let half = (u - x) * 0.5;
    for h in [2.35, 4.6, 12.8, 16.3, 19.8, 23.3, 26.4] {
        m.decal(
            Vec3::new(x + half, z + h, -y - 0.08),
            Vec3::NEG_X * (half - 0.6),
            Vec3::Y * 0.86,
            WINDOW_03,
            0xb7c3ce,
        );
    }
    cuboid(
        m,
        [x + 0.17, y, z + 5.72],
        [u - 0.17, y + 0.34, z + 10.66],
        0x233443,
    );
    for (lo, hi, word, fg, bg) in [
        (8.11, 10.48, "NEW AKIHABARA", red, cream),
        (5.9, 8.0, "CENTER", cream, red),
    ] {
        sign(
            m,
            [u - 0.34, y + 0.39],
            [x + 0.34, y + 0.39],
            [z + lo, z + hi],
            word,
            fg,
            bg,
        );
    }
}

fn souvenir(m: &mut Mesh, x: f32, y: f32, base: f32) {
    const YELLOW: u32 = 0xffce32;
    cuboid(
        m,
        [x, y - 0.13, base + 3.98],
        [x + 1.18, y + 0.13, base + 13.84],
        YELLOW,
    );
    for side in [-1., 1.] {
        let face = y + side * 0.18;
        let left = [x + 0.59 + side * 0.53, face];
        let right = [x + 0.59 - side * 0.53, face];
        for (i, letter) in ["S", "O", "U", "V", "E", "N", "I", "R"]
            .into_iter()
            .enumerate()
        {
            let top = base + 13.71 - i as f32 * 1.2;
            sign(m, left, right, [top - 1.15, top], letter, 0x17273b, YELLOW);
        }
    }
}
