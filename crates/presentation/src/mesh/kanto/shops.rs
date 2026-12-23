// SPDX-License-Identifier: GPL-3.0-only
//! Narrow shops on the Akihabara approach and the end of the station lane.
mod chuo;
mod ground;
mod site;
pub(super) mod station;
#[cfg(test)]
mod tests;
mod trade;
mod upper;
mod utilities;

use super::{Mesh, cuboid, sign};
use glam::Vec3;
use jh_art::{AD_H01, AD_H02, AD_H03, AD_H04, AD_H08, AD_V01, AD_V02, AD_V03, AD_V04, WINDOW_03};
use simulation::akiba::{self, Building, Street};
use site::{Exposure, FOOT};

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

    fn tile(&self, m: &mut Mesh, rect: [f32; 4], depth: f32, art: u32, tint: u32, scale: f32) {
        let start = m.verts.len();
        self.panel(m, rect, depth, tint);
        m.tile(start, art, scale);
    }

    // Four returns from the wall to an inset or a projection. No backing
    // plane over an opening and no hidden face against a wall.
    fn rim(&self, m: &mut Mesh, [l, b, r, t]: [f32; 4], depth: f32, trim: u32) {
        for x in [l, r] {
            self.side(m, x, [b, t], [0., depth], trim);
        }
        self.slab(
            m,
            [l, r],
            b,
            [0., depth],
            if depth < 0. { 0x8c8b86 } else { 0x31333e },
        );
        self.slab(
            m,
            [l, r],
            t,
            [0., depth],
            if depth < 0. { 0x34323a } else { trim },
        );
    }

    fn side(&self, m: &mut Mesh, x: f32, [b, t]: [f32; 2], [back, front]: [f32; 2], tint: u32) {
        m.quad(
            [[b, back], [t, back], [t, front], [b, front]]
                .map(|[y, d]| self.at(x, y, d).to_array()),
            tint,
        );
    }

    fn slab(&self, m: &mut Mesh, [l, r]: [f32; 2], y: f32, [back, front]: [f32; 2], tint: u32) {
        m.quad(
            [[l, back], [r, back], [r, front], [l, front]]
                .map(|[x, d]| self.at(x, y, d).to_array()),
            tint,
        );
    }
}

#[derive(Clone, Copy, PartialEq)]
enum Style {
    Ribbon,
    Curtain,
    Arcade,
    Flats,
    Brick,
}

#[derive(Clone, Copy, PartialEq)]
enum Display {
    Corner { bridge: bool },
    Blade,
    Ordinary,
}

struct Shop {
    id: usize,
    height: f32,
    brand: usize,
    style: Style,
    wall: u32,
}

impl Shop {
    fn new(b: &Building) -> Self {
        use Style::*;
        // Keep the existing addresses and their hand-authored exceptions.
        // Named sites have a separate, bounded variation key on all targets.
        let id =
            b.id.strip_prefix("shop_")
                .and_then(|suffix| suffix.parse::<u16>().ok())
                .map(usize::from)
                .unwrap_or_else(|| {
                    let key = b.id.bytes().fold(2166136261u32, |h, c| {
                        (h ^ u32::from(c)).wrapping_mul(16777619)
                    });
                    65536 + usize::from((key ^ (key >> 16)) as u16)
                });
        let style = match id {
            13 | 79 | 92 => Curtain,
            14 | 83 | 94 => Arcade,
            38 | 91 | 137 => Ribbon,
            30 | 80 | 90 | 116 => Flats,
            87 | 93 | 111 | 136 => Brick,
            _ => [Ribbon, Curtain, Arcade, Flats, Brick][(id * 7 + id / 9) % 5],
        };
        let brand = match id {
            14 | 83 | 94 => 0,
            38 | 79 | 92 => 1,
            22 | 95 | 137 => 2,
            62 | 87 => 3,
            30 | 91 | 136 => 4,
            _ => (id * 3 + id / 7) % 5,
        };
        let wall = match style {
            Arcade if id == 94 => 0xeee2ce,
            Brick => [0xb87a63, 0xa26553, 0x976358][id % 3],
            Curtain => [0x51636d, 0x445564, 0x526a74][id % 3],
            _ => WALLS[(id * 3 + id / 5) % WALLS.len()],
        };
        Self {
            id,
            height: b.height,
            brand,
            style,
            wall,
        }
    }

    fn cladding(&self, f: &Front, m: &mut Mesh, bottom: f32, top: f32) {
        let (material, scale) = match self.style {
            Style::Curtain => (jh_art::METAL, 5.2),
            Style::Brick => (jh_art::ELECTRIC_WALL, 1.85),
            Style::Arcade => (jh_art::ELECTRIC_WALL, 3.6),
            _ => (jh_art::CONCRETE, 4.),
        };
        let color = if f.right.x - f.right.z < 0. {
            self.wall - ((self.wall & 0xf8f8f8) >> 3)
        } else {
            self.wall
        };
        f.tile(
            m,
            [-f.half, bottom, f.half, top],
            0.,
            material,
            color,
            scale,
        );
    }
}

pub(super) fn build(m: &mut Mesh, b: &Building) {
    let plan = akiba::plan();
    build_site(m, b, &plan.roads, &plan.buildings);
}

fn build_site(m: &mut Mesh, b: &Building, roads: &[Street], buildings: &[Building]) {
    let shop = Shop::new(b);
    let id = shop.id;
    site::roof(m, b);
    for edge in 0..b.footprint.len() {
        Front::edge(b, edge).exposed(b, roads, buildings, |f, bottom, role| {
            if id == 180 && b.height >= 18. && f.half >= 5. {
                match edge {
                    0 => {
                        station::stalls(m, f, &shop);
                        super::landmarks::card_lane(m, b);
                        return;
                    }
                    3 => {
                        station::annex(m, f, &shop);
                        return;
                    }
                    _ => (),
                }
            }
            // Preserve the authored face at the end of the station lane.
            if id == 153 && edge == 2 {
                shop.cladding(f, m, bottom, b.height);
                center(m, b);
                return;
            }
            // The east corner now faces the river directly. Keep its
            // bridge-facing poster above a closed wall.
            if id == 79
                && edge == 0
                && matches!(role, Exposure::Open)
                && f.half >= 2.5
                && b.height >= 20.
            {
                shop.cladding(f, m, bottom, b.height);
                f.corner(m, false, true);
                return;
            }
            let (street, gap) = match role {
                Exposure::Street(road, gap) if f.half >= 1.65 && b.height > 4.1 => (road, gap),
                Exposure::Street(_, _) if f.half >= 1.3 && b.height > 4.1 => {
                    f.tenant(m, &shop, ground::Use::Parts, false);
                    f.upper(m, &shop, false, Display::Ordinary);
                    return;
                }
                _ => {
                    shop.cladding(f, m, bottom, b.height);
                    let reveal = match role {
                        Exposure::Gap(y) => y,
                        _ => 0.,
                    };
                    f.back(m, &shop, reveal);
                    return;
                }
            };
            let chuo = street.kind == "arterial"
                && street.points[0][0].abs() < 0.001
                && f.right.x.abs() < 0.001;
            if (chuo || (street.id == "outer" && b.height >= 55.))
                && -f.centre.z >= 150.
                && b.height >= 9.
            {
                chuo::front(m, f, &shop, gap);
                return;
            }
            if b.id.starts_with("shop_chuo_") && f.half >= 7. && b.height >= 9. {
                chuo::side_street(m, f, &shop);
                return;
            }
            let bridge =
                matches!(street.id, "quay" | "return") && edge == 0 && matches!(id, 14 | 79);
            let display =
                if matches!(id, 14 | 79) && (chuo || bridge) && f.half >= 2.5 && b.height >= 20. {
                    Display::Corner { bridge }
                } else if chuo
                    && gap >= 2.
                    && matches!(id, 22 | 38 | 62 | 83 | 87 | 95)
                    && f.half >= 2.5
                    && b.height >= 12.
                {
                    Display::Blade
                } else {
                    Display::Ordinary
                };
            let detailed = chuo
                || matches!(street.id, "reveal" | "arcade" | "loading" | "station_lane")
                || (matches!(street.id, "quay" | "return") && f.centre.x.abs() < 153.);
            f.store(m, &shop, street.kind == "service", detailed);
            f.upper(m, &shop, detailed, display);
            match display {
                Display::Corner { bridge } => f.corner(m, id == 14, bridge),
                Display::Blade => f.blade(m, shop.brand, 4.8 + 0.7 * (id % 3) as f32),
                Display::Ordinary => (),
            }
        });
    }
    if id == 122 {
        let [east, north] = b.footprint[2];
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
