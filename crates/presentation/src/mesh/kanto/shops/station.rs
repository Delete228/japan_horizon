// SPDX-License-Identifier: GPL-3.0-only
//! Faces around Electric Town South. The plaza doors, signs and arcade
//! machines stay in landmarks. The other sides follow the same kit as Chuo.
use super::{
    FOOT, Front, Mesh, Shop, Style,
    ground::{HEADER, Use},
    site,
};
use jh_art::{AD_H02, AD_H03, AD_P01, AD_P02, AD_V03, CONCRETE, ELECTRIC_WALL, METAL};
use simulation::akiba::Building;

const INK: u32 = 0x263444;
const IVORY: u32 = 0xeee5d3;
const COPPER: u32 = 0xaf6041;
const TEAL: u32 = 0x136578;

pub(in crate::mesh::kanto) fn envelope(m: &mut Mesh, b: &Building, neighbor: f32) {
    site::roof(m, b);
    let h = b.height;
    for edge in 0..b.footprint.len() {
        let f = Front::edge(b, edge).left_origin();
        let w = f.half * 2.;
        if b.id == "radio_kaikan" && edge == 4 {
            west(m, &f, w, h);
            continue;
        }
        let tint = match b.id {
            "radio_kaikan" => 0xbababc,
            "namco" => 0xc2b3a7,
            _ => 0xd2d6d5,
        };
        f.tile(m, [0., FOOT, w, h], 0., CONCRETE, tint, 4.);
        match (b.id, edge) {
            (_, 0) => rear(m, &f, w, h, b.id, neighbor),
            ("radio_kaikan", 2) => north(m, &f, w, h),
            ("radio_kaikan", 3) => corner(m, &f, w, h),
            ("namco", 1) => game_halls(m, &f, w, h),
            // The two one-meter slots around Sofmap need only cladding
            // up to its roof. Put plant screens on the exposed area above.
            ("radio_kaikan", 1) | ("namco", 3) => {
                let end = h - 0.55;
                f.panel(m, [0., end, w, h], 0.06, INK);
                for x in [w * 0.25, w * 0.75] {
                    f.tile(
                        m,
                        [x - 2.3, end - 3., x + 2.3, end - 0.84],
                        0.085,
                        METAL,
                        0x626e74,
                        0.56,
                    );
                    f.panel(m, [x - 2.3, end - 3.2, x + 2.3, end - 3.], 0.14, INK);
                }
            }
            _ => (),
        }
    }
}

// A narrower audio shop beside the yellow entrance. Its rust-colored
// surround and tall light box turn the corner onto the west street.
fn north(m: &mut Mesh, f: &Front, w: f32, h: f32) {
    for y in [h - 7.35, h - 4.1] {
        f.ribbon(m, [0.46, y, 19.8, y + 2.08], 0.08, 0xacc4d2);
    }
    f.casing(m, [20.2, 8.6, w - 0.12, h - 0.5], 0.32, COPPER);
    f.panel(m, [20.8, 8.9, w - 0.66, h - 1.1], 0.38, INK);
    for y in [10., 14., 18., 22., 26., 30., 34., 38.] {
        f.ribbon(
            m,
            [21.1, y, w - 3.55, y + 2.76],
            0.45,
            if y == 14. || y == 26. {
                0xffd28e
            } else {
                0xc2dbe3
            },
        );
        f.panel(m, [21.1, y - 0.24, w - 3.55, y], 0.51, 0xb9ada3);
    }
    for (y, art) in [(9.4, AD_V03), (23., jh_art::AD_V02)] {
        f.decal(m, [w - 3.2, y, w - 0.9, y + 9.2], 0.51, art, 0xffffef);
    }
    f.panel(m, [0., h - 0.46, w, h], 0.07, INK);
}

fn corner(m: &mut Mesh, f: &Front, w: f32, h: f32) {
    f.panel(m, [0., 0., w, h - 0.5], 0.035, INK);
    f.decal(m, [0.22, 0.32, w - 0.22, 3.42], 0.1, AD_P02, 0xfff9ee);
    f.casing(m, [0.14, 3.77, w - 0.14, 8.48], 0.31, TEAL);
    f.record(m, w * 0.5, 6.1, 1.06, 0.36);
    for i in 0..5 {
        let x = 0.24 + i as f32 * (w - 0.66) * 0.25;
        f.casing(m, [x, 8.8, x + 0.16, h - 0.72], 0.25, COPPER);
    }
}

fn west(m: &mut Mesh, f: &Front, w: f32, h: f32) {
    // Shelves, a parts counter, a separate upstairs entrance and a
    // shuttered delivery bay. No outer shell crosses the recesses.
    let long = w >= 35.;
    let end = if long { 24.6 } else { w };
    let units = [
        (0., 8.6, 2, Use::Parts),
        (8.6, 18.6, 1, Use::Showroom),
        (18.6, end, 2, Use::Upstairs),
        (24.6, w - 6.5, 4, Use::Diner),
        (w - 6.5, w, 2, Use::Workshop),
    ];
    for &(l, r, brand, kind) in &units[..if long { 5 } else { 3 }] {
        let shop = Shop {
            id: 0,
            height: h,
            brand,
            style: Style::Ribbon,
            wall: if l < 8.6 { 0xab7056 } else { 0xbfbeb9 },
        };
        f.section(l, r).tenant(m, &shop, kind, true);
    }
    f.tile(m, [0., HEADER, w, h], 0., ELECTRIC_WALL, 0xc7c5bb, 3.8);
    f.panel(m, [0., 4., 8.6, h - 0.5], 0.07, COPPER);
    f.casing(m, [0.27, 4.24, 3.03, 19.2], 0.34, INK);
    for (i, letter) in ["C", "A", "R", "D"].into_iter().enumerate() {
        let y = 15.5 - i as f32 * 3.6;
        let at = |x| {
            let p = f.at(x, 0., 0.42);
            [p.x, -p.z]
        };
        let base = f.centre.y + y;
        super::sign(
            m,
            at(0.45),
            at(2.85),
            [base, base + 3.3],
            letter,
            IVORY,
            0x14527a,
        );
    }
    f.light_box(m, [3.33, 4.35, 8.18, 10.67], 0.28, AD_P01);
    for y in [11.5, 15.5, 19.5, 23.5, 27.5, 31.5, 35.5] {
        let l = if y < 19. { 3.4 } else { 0.54 };
        f.ribbon(m, [l, y, 8.12, y + 2.8], 0.15, 0xc3d3de);
        f.panel(m, [l, y - 0.26, 8.12, y], 0.2, IVORY);
    }
    // Double-height sales gallery and two darker studio floors above.
    f.casing(m, [8.8, 4.14, 18.45, 13.24], 0.42, INK);
    for y in [4.48, 9.51] {
        f.ribbon(m, [9.14, y, 18.11, y + 3.4], 0.49, 0xb6e3ea);
    }
    f.decal(m, [10.5, 8.02, 16.74, 9.4], 0.68, AD_H02, 0xffffff);
    for x in [9.04, 13.55, 18.04] {
        f.panel(m, [x, 4.27, x + 0.1, 13.14], 0.61, 0xa8bcbe);
    }
    f.casing(m, [18.84, 4.04, 24.36, 31.1], 0.35, TEAL);
    for i in 0..6 {
        let y = 4.53 + i as f32 * 4.;
        f.ribbon(
            m,
            [19.22, y, 23.98, y + 2.53],
            0.43,
            if i == 1 { 0xffdb9d } else { 0x97c4cf },
        );
    }
    f.decal(m, [19.12, 28.68, 24.08, 29.92], 0.44, AD_H03, 0xffffff);
    for y in [14.2, 17.8, 24.9, 28.5] {
        f.ribbon(m, [9.24, y, 18.12, y + 2.08], 0.08, 0xb4c4cc);
    }
    f.light_box(m, [9.24, 20.48, 18.12, 23.24], 0.22, AD_H02);
    // When the card annex takes the southern 13 m, the restaurant and
    // deliveries move out of this elevation. Keep the stair and gallery.
    if long {
        for y in [4.56, 8.45, 12.34, 16.23, 20.12, 24.01, 27.9] {
            f.ribbon(
                m,
                [25.12, y, w - 6.98, y + 2.15],
                0.09,
                if y < 10. { 0xffd496 } else { 0xbac6c9 },
            );
            if y < 10. {
                f.awning(m, [25., w - 6.86], y + 2.28, 0x813733, 0.61);
            }
        }
        f.tile(m, [w - 6.5, 3.35, w, h - 0.5], 0.05, METAL, 0x737778, 4.);
        for y in [4.1, 8., 11.9, 15.8, 19.7, 23.6, 27.5, 31.4, 35.3] {
            f.tile(
                m,
                [w - 5.6, y, w - 2.1, y + 1.37],
                0.15,
                METAL,
                0x3f4d54,
                0.38,
            );
            f.panel(m, [w - 5.6, y + 1.37, w - 2.1, y + 1.53], 0.22, INK);
        }
        f.casing(m, [w - 1.45, 3.39, w - 1.1, h - 0.54], 0.25, 0x93999a);
    } else {
        f.casing(m, [24.68, 4.16, w - 0.22, 31.1], 0.24, INK);
        for i in 0..6 {
            f.vent(m, (w + 24.46) * 0.5, 5.38 + i as f32 * 4., 0.34);
        }
    }
    for y in [32.1, 35.9, 39.7] {
        f.ribbon(
            m,
            [9., y, if long { w - 7. } else { w - 0.56 }, y + 1.92],
            0.075,
            0x9baebc,
        );
    }
    f.panel(m, [0., h - 0.46, w, h], 0.09, INK);
}

// The dark game floors are mostly enclosed. Tall graphics and three
// bands of daylight at the landings lead to the two existing blades.
fn game_halls(m: &mut Mesh, f: &Front, w: f32, h: f32) {
    f.tile(m, [0., 5.9, w, h - 0.48], 0.055, METAL, 0x6e4242, 4.);
    for (l, r, art) in [(0.65, 10.5, AD_P02), (w - 11.8, w - 0.65, AD_P01)] {
        f.light_box(m, [l, 8.2, r, 19.6], 0.23, art);
        for y in [21., 25., 29.] {
            f.ribbon(m, [l, y, r, y + 1.65], 0.13, 0xc8baba);
        }
    }
    f.casing(m, [11.1, 6.32, w - 12.43, h - 1.], 0.44, INK);
    for i in 0..6 {
        let y = 7. + i as f32 * 4.;
        f.ribbon(
            m,
            [11.47, y, w - 12.81, y + 2.74],
            0.51,
            if i % 2 == 0 { 0x8ec3d7 } else { 0xffcc9c },
        );
        f.panel(m, [11.47, y + 2.8, w - 12.81, y + 3.32], 0.56, 0xd64938);
    }
    f.panel(m, [0., h - 0.47, w, h], 0.085, INK);
}

fn rear(m: &mut Mesh, f: &Front, w: f32, h: f32, id: &str, neighbor: f32) {
    // Keep the card stalls below. A central service shaft separates a
    // narrow stair window from the working floors above each shop.
    let (shaft, tint, rise) = match id {
        "radio_kaikan" => (w * 0.32, 0x927365, 4.),
        "sofmap" => (w * 0.6, 0x4d687d, 3.8),
        _ => (w * 0.42, 0x9a473d, 4.4),
    };
    let start = (neighbor + 0.24).max(3.54);
    f.casing(m, [shaft - 1.5, start, shaft + 1.5, h - 0.4], 0.33, tint);
    for x in [shaft - 1.82, shaft + 1.63] {
        f.casing(m, [x, start, x + 0.16, h - 0.6], 0.15, 0x6b7174);
    }
    let mut y = start + 0.96;
    while y + 2.9 < h {
        f.tile(
            m,
            [shaft - 1., y, shaft + 1., y + 0.86],
            0.39,
            METAL,
            0x324452,
            0.4,
        );
        f.ribbon(
            m,
            [shaft - 4.67, y + 0.54, shaft - 2.31, y + 2.65],
            0.08,
            0x9eb8cc,
        );
        if id != "namco" || y > 18. {
            f.ribbon(m, [shaft + 2.2, y, w - 0.65, y + 1.68], 0.08, 0xa6b6c8);
        }
        y += rise;
    }
    if id == "namco" {
        f.light_box(m, [shaft + 2.23, 4.17, w - 0.63, 16.4], 0.18, AD_P02);
    } else if shaft > 8. && neighbor == 0. {
        for y in [5.1, 9.4, 13.7] {
            f.condenser(m, 1.42, y);
            f.condenser(m, 3.03, y);
        }
    }
    f.panel(m, [0., h - 0.35, w, h], 0.07, tint);
}

// A second, lower address facing the turn. The display stalls continue
// on the south wall at the same point on the pedestrian lane.
pub(super) fn annex(m: &mut Mesh, f: &Front, s: &Shop) {
    let w = f.half;
    let h = s.height;
    let case = Shop {
        brand: 4,
        wall: 0x885243,
        ..*s
    };
    f.section(-w, w - 4.3).tenant(m, &case, Use::Diner, true);
    f.section(w - 4.3, w).tenant(m, &case, Use::Lobby, true);
    f.tile(m, [-w, HEADER, w, h], 0., ELECTRIC_WALL, 0xbc7557, 2.25);
    f.casing(m, [w - 4.1, 3.64, w - 0.24, h - 0.45], 0.38, 0x254a44);
    f.decal(
        m,
        [w - 3.79, 4.4, w - 0.56, h - 1.3],
        0.45,
        AD_V03,
        0xffffe3,
    );
    for y in [4.43, 8.1, 11.77, 15.44] {
        f.ribbon(
            m,
            [-w + 0.45, y, w - 4.55, y + 2.31],
            0.095,
            if y < 9. { 0xffce91 } else { 0xc8d1c9 },
        );
        f.panel(m, [-w + 0.38, y - 0.24, w - 4.46, y], 0.14, IVORY);
        if y < 9. {
            f.awning(m, [-w + 0.36, w - 4.45], y + 2.38, 0x244e47, 0.55);
        }
    }
    f.panel(m, [-w, h - 0.38, w, h], 0.07, 0x36443b);
}

pub(super) fn stalls(m: &mut Mesh, f: &Front, s: &Shop) {
    let w = f.half;
    let h = s.height;
    f.tile(m, [-w, FOOT, w, h], 0., ELECTRIC_WALL, 0xb27353, 2.25);
    for y in [4.6, 8.3, 12., 15.7] {
        for (l, r) in [(-w + 0.53, -2.3), (2.3, w - 0.53)] {
            f.ribbon(m, [l, y, r, y + 1.94], 0.085, 0xbcbeb8);
        }
        f.tile(m, [-1.5, y, 1.5, y + 1.06], 0.08, METAL, 0x545959, 0.44);
    }
    f.panel(m, [-w, h - 0.33, w, h], 0.08, INK);
}
