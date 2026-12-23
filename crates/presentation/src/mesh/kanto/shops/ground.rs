// SPDX-License-Identifier: GPL-3.0-only
//! A threshold, two jambs and a soffit bound each tenancy inside the lot.
use super::{FASCIAS, FOOT, Front, Mesh, Shop};
use jh_art::{DOOR_01, ELECTRIC_WINDOW, METAL, SHOP_01, SHOP_02, WOOD};

pub(super) const HEADER: f32 = 2.92;
const SILL: f32 = 0.08;
const FRAME: u32 = 0x303942;
const BRANDS: [u32; 5] = [0xa52e2d, 0x204b92, 0x343f47, 0x8b204c, 0x71382b];

#[derive(Clone, Copy, PartialEq)]
pub(super) enum Use {
    Parts,
    Showroom,
    Upstairs,
    Diner,
    Workshop,
    Lobby,
}

impl Front {
    pub(super) fn store(&self, m: &mut Mesh, s: &Shop, service: bool, detailed: bool) {
        use Use::*;
        let w = self.half;
        // At the first crossing the karaoke building has a signed stair
        // lobby on the side street, opposite the apartments over the diner.
        let kind = if service && s.id == 87 {
            Upstairs
        } else if service {
            if s.id.is_multiple_of(3) {
                Lobby
            } else {
                Workshop
            }
        } else if s.id == 154 {
            Workshop
        } else {
            match s.brand {
                0 if s.id == 94 && self.right.x < 0. => Parts,
                0 => Showroom,
                1 if s.id.is_multiple_of(2) => Upstairs,
                1 | 2 => Parts,
                3 => Upstairs,
                _ => Diner,
            }
        };
        // Give a long frontage a separate entry to the upper floors or
        // an unadvertised service bay. Keep the main tenant at the corner.
        if w >= 5.4 && detailed {
            let width = (w * 0.65).clamp(3.5, 5.3);
            let auxiliary = if matches!(kind, Workshop | Lobby) || s.id.is_multiple_of(3) {
                Workshop
            } else {
                Lobby
            };
            self.section(-w, -w + width)
                .tenant(m, s, auxiliary, detailed);
            self.section(-w + width, w).tenant(m, s, kind, detailed);
        } else {
            self.tenant(m, s, kind, detailed);
        }
    }

    pub(super) fn tenant(&self, m: &mut Mesh, s: &Shop, kind: Use, detailed: bool) {
        use Use::*;
        let w = self.half;
        let trim = BRANDS[s.brand];
        let frame = match kind {
            Diner => 0x623c30,
            Workshop => 0x575c5d,
            _ => FRAME,
        };
        // Leave a solid pier through each corner, even when two inset shops
        // turn the corner together. A short wall gets one opening.
        let depth = match kind {
            Parts => 0.86,
            Diner => 0.65,
            Workshop => 0.32,
            _ => 0.46,
        };
        let edge = w - 0.90;
        self.panel(m, [-w, FOOT, w, SILL], 0., 0x54575b);
        for (l, r) in [(-w, -edge), (edge, w)] {
            self.tile(
                m,
                [l, SILL, r, HEADER],
                0.,
                METAL,
                if kind == Diner { 0x87533d } else { s.wall },
                2.,
            );
        }
        self.rim(m, [-edge, SILL, edge, HEADER], -depth, frame);
        // A short face left by a corner cut fits a recessed display
        // between the piers. Keep the door on the longer frontage.
        if w < 1.65 {
            self.decal(m, [-edge, SILL, edge, HEADER], -depth, SHOP_01, 0xfff9e9);
            self.fascia(m, [-edge, edge], kind, s.brand, detailed);
            return;
        }
        let span = edge * 2.;
        let door = if span < 2.65 {
            span
        } else if span >= 5.4 && kind == Showroom {
            2.15
        } else {
            1.22
        };
        let center = match kind {
            Showroom | Parts if span >= 5.4 => 0.,
            Upstairs | Diner => edge - door * 0.5,
            _ => -edge + door * 0.5,
        };
        let a = center - door * 0.5;
        let b = center + door * 0.5;
        let door_depth = if detailed && !matches!(kind, Workshop | Parts) {
            0.88
        } else {
            depth
        };
        if door_depth > depth {
            for x in [a, b] {
                self.side(m, x, [SILL, HEADER], [-door_depth, -depth], 0x36343b);
            }
            self.slab(m, [a, b], SILL, [-door_depth, -depth], 0x736e68);
            self.slab(m, [a, b], HEADER, [-door_depth, -depth], 0x272937);
        }
        self.entrance(m, [a, b], kind, -door_depth, frame, detailed);
        for (l, r) in [(-edge, a), (b, edge)] {
            if r - l < 0.1 {
                continue;
            }
            self.panel(m, [l, SILL, r, HEADER], -depth, frame);
            let glass = -depth + 0.035;
            match kind {
                Workshop => self.shutter(m, [l, r], glass),
                Lobby => {
                    self.tile(
                        m,
                        [l + 0.04, 0.14, r - 0.04, 2.83],
                        glass,
                        METAL,
                        0x858985,
                        2.,
                    );
                    self.vent(m, l + 0.58, 1.94, glass + 0.04);
                    if r - l > 3. {
                        self.shutter(m, [l + 1.24, r], glass + 0.04);
                    }
                }
                _ => {
                    let n = ((r - l) / 2.46).round().max(1.) as usize;
                    let pitch = (r - l) / n as f32;
                    for i in 0..n {
                        let x = l + i as f32 * pitch;
                        let (image, tint) = match kind {
                            Diner if i % 3 == 1 => (jh_art::OLD_WINDOW, 0xffd5a4),
                            Diner => (SHOP_02, 0xffe9cc),
                            Upstairs if i == 0 => (ELECTRIC_WINDOW, 0xb2bcc3),
                            Showroom if i == 1 && l >= 0. => (jh_art::AD_P01, 0xfff0dd),
                            Showroom if i == 1 => (ELECTRIC_WINDOW, 0xc1ddea),
                            Upstairs if s.brand == 3 && i == 1 => (jh_art::AD_P04, 0xfff4e9),
                            _ => (SHOP_01, if i % 2 == 0 { 0xfff9e9 } else { 0xbbd9e9 }),
                        };
                        self.decal(
                            m,
                            [x + 0.04, 0.22, x + pitch - 0.04, 2.65],
                            glass,
                            image,
                            tint,
                        );
                    }
                    if detailed && kind == Parts {
                        self.counter(m, [l + 0.12, l + pitch - 0.12], trim);
                    }
                    if detailed && kind == Showroom {
                        self.panel(m, [l, 0.1, r, 0.22], glass + 0.035, trim);
                    }
                }
            }
        }
        self.fascia(m, [a, b], kind, s.brand, detailed);
    }

    fn entrance(
        &self,
        m: &mut Mesh,
        [a, b]: [f32; 2],
        kind: Use,
        d: f32,
        frame: u32,
        detailed: bool,
    ) {
        use Use::*;
        let center = (a + b) * 0.5;
        let door = b - a;
        let edge = self.half - 0.9;
        self.panel(m, [a, SILL, b, HEADER], d, frame);
        match kind {
            Workshop => {
                self.tile(
                    m,
                    [a + 0.07, 0.1, b - 0.07, 2.31],
                    d + 0.035,
                    METAL,
                    0x848f8c,
                    1.65,
                );
                self.panel(m, [a + 0.19, 1.48, b - 0.19, 1.99], d + 0.06, 0x394957);
                self.panel(m, [a + 0.14, 0.94, a + 0.31, 1.03], d + 0.06, 0xdcd9c0);
                self.panel(m, [edge + 0.17, 1.48, edge + 0.62, 1.84], 0.035, 0xc4bf9e);
                self.panel(m, [edge + 0.17, 1.73, edge + 0.62, 1.84], 0.065, 0xb6462e);
            }
            Diner => {
                self.tile(
                    m,
                    [a + 0.05, SILL, b - 0.05, 2.29],
                    d + 0.03,
                    WOOD,
                    0xdbab7c,
                    1.6,
                );
                self.decal(
                    m,
                    [a + 0.16, 0.64, b - 0.16, 2.18],
                    d + 0.06,
                    jh_art::OLD_WINDOW,
                    0xffd7a1,
                );
                // Separate hanging cloth panels leave a slit at the entry.
                for (l, r) in [(a, center - 0.035), (center + 0.035, b)] {
                    self.panel(m, [l, 1.73, r, 2.43], -0.10, 0x324358);
                    self.panel(m, [l, 1.81, r, 1.87], -0.08, 0xede0c6);
                }
            }
            _ => {
                let leaves = if door > 1.95 { 2 } else { 1 };
                for i in 0..leaves {
                    let start = a + i as f32 * door / leaves as f32;
                    self.decal(
                        m,
                        [
                            start + 0.035,
                            SILL,
                            start + door / leaves as f32 - 0.035,
                            2.36,
                        ],
                        d + 0.03,
                        DOOR_01,
                        0xc9dbe4,
                    );
                }
                if detailed {
                    self.panel(m, [a + 0.06, 2.43, b - 0.06, 2.69], d + 0.04, 0xffefc3);
                }
            }
        }
    }
    fn fascia(&self, m: &mut Mesh, [a, b]: [f32; 2], kind: Use, brand: usize, detailed: bool) {
        use Use::*;
        let trim = BRANDS[brand];
        let w = self.half;
        let edge = w - 0.9;
        if matches!(kind, Workshop | Lobby) {
            self.tile(m, [-w, HEADER, w, 3.31], 0.04, METAL, 0x646d71, 2.);
            if kind == Lobby && detailed {
                self.panel(m, [-w + 0.13, 1.26, -edge - 0.12, 2.17], 0.04, FRAME);
                for i in 0..4 {
                    let y = 1.32 + i as f32 * 0.21;
                    self.panel(
                        m,
                        [-w + 0.18, y, -edge - 0.17, y + 0.14],
                        0.07,
                        if i == 2 { trim } else { 0xd5cfc2 },
                    );
                }
            }
            return;
        }

        let top = if kind == Diner { 3.72 } else { 4.0 };
        let left = if kind == Upstairs {
            (a - 0.05).max(w - 2.24)
        } else {
            w
        };
        self.panel(m, [-w, HEADER, left, top], 0.085, trim);
        let middle = (left - w) * 0.5;
        let half = ((w + left) * 0.5 - 0.06).min((top - HEADER - 0.1) * 2.);
        self.decal(
            m,
            [middle - half, HEADER + 0.05, middle + half, top - 0.05],
            0.125,
            FASCIAS[brand],
            0xffffff,
        );
        if kind == Upstairs {
            // Small directory shares the upstairs tenant's colors.
            self.panel(m, [left, HEADER, w, top], 0.085, 0x243743);
            for (i, ink) in [trim, 0x3b7279, 0xd59143].into_iter().enumerate() {
                let y = HEADER + 0.08 + i as f32 * 0.32;
                self.panel(m, [left + 0.08, y, w - 0.08, y + 0.24], 0.12, ink);
                self.panel(
                    m,
                    [left + 0.2, y + 0.09, w - 0.32, y + 0.15],
                    0.15,
                    0xffefda,
                );
            }
        }
        if kind == Parts || kind == Diner {
            let end = (w - 0.16).min(7.);
            let cloth = if kind == Diner {
                0x9c4735
            } else if brand == 2 {
                0x167b79
            } else {
                trim
            };
            self.awning(m, [-end, end], HEADER, cloth, 0.54);
        } else if detailed {
            self.slab(m, [a - 0.27, b + 0.27], 2.71, [0., 0.52], 0x373740);
            self.panel(m, [a - 0.27, 2.71, b + 0.27, 2.84], 0.52, 0xc8c3b2);
        }
    }

    fn shutter(&self, m: &mut Mesh, [l, r]: [f32; 2], depth: f32) {
        let (l, r) = (l + 0.07, r - 0.07);
        // Repeat a short strip of brushed metal for the roll-up slats.
        m.uv_quad(
            [[l, 0.15], [r, 0.15], [r, 2.63], [l, 2.63]]
                .map(|[x, y]| self.at(x, y, depth).to_array()),
            [[0., 7.], [(r - l) / 6., 7.], [(r - l) / 6., 0.], [0., 0.]],
            METAL,
            0x9dacae,
        );
        self.panel(m, [l, 0.18, r, 0.28], depth + 0.025, 0x57616a);
    }

    fn counter(&self, m: &mut Mesh, [l, r]: [f32; 2], trim: u32) {
        self.panel(m, [l, SILL, r, 0.91], -0.07, trim);
        for x in [l, r] {
            self.side(m, x, [SILL, 0.91], [-0.64, -0.07], 0x393c47);
        }
        self.slab(m, [l, r], 0.91, [-0.64, -0.07], 0xcab997);
        // Two tiers of parts drawers and a rack behind the counter.
        for y in [0.18, 0.49] {
            let step = (r - l - 0.10) / 3.;
            for i in 0..3 {
                let x = l + 0.05 + i as f32 * step;
                self.panel(m, [x, y, x + step - 0.04, y + 0.26], -0.045, 0x283443);
                self.panel(
                    m,
                    [x + 0.04, y + 0.08, x + 0.24, y + 0.18],
                    -0.025,
                    if i == 1 { 0xe3e5d6 } else { 0xffcf73 },
                );
            }
        }
        // Crop one shelf from the Studio display for the rack insert.
        let x = l + 0.8;
        self.panel(m, [l, 0.91, x, 1.78], -0.42, FRAME);
        m.uv_quad(
            [
                [l + 0.04, 0.96],
                [x - 0.04, 0.96],
                [x - 0.04, 1.7],
                [l + 0.04, 1.7],
            ]
            .map(|[u, y]| self.at(u, y, -0.39).to_array()),
            [[0.035, 0.87], [0.49, 0.87], [0.49, 0.48], [0.035, 0.48]],
            SHOP_01,
            0xffebae,
        );
        self.panel(m, [l + 0.12, 1.65, x - 0.12, 1.84], -0.36, 0xf0c55c);
    }

    pub(super) fn awning(&self, m: &mut Mesh, [l, r]: [f32; 2], y: f32, tint: u32, depth: f32) {
        let drop = depth * 0.42;
        m.quad(
            [
                [l, y, 0.],
                [r, y, 0.],
                [r, y - drop, depth],
                [l, y - drop, depth],
            ]
            .map(|[x, h, z]| self.at(x, h, z).to_array()),
            tint,
        );
        self.panel(m, [l, y - drop - 0.14, r, y - drop], depth, tint);
        self.panel(m, [l, y - drop - 0.18, r, y - drop - 0.14], depth, 0xffe3b8);
        for x in [l, r] {
            let [a, b, c] = [[y, 0.], [y - drop, 0.], [y - drop, depth]]
                .map(|[h, z]| self.at(x, h, z).to_array());
            m.tri(a, b, c, 0x4b3941);
        }
    }
}
