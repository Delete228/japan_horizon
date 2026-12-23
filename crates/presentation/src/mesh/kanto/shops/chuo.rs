// SPDX-License-Identifier: GPL-3.0-only
//! Shopping sequence north of the Sobu crossing. Choose a small family
//! of tenancies by block, then let the actual lot set the bay widths.
use super::{
    Front, Mesh, POSTERS, Shop,
    ground::{HEADER, Use},
};
use jh_art::{AD_P01, AD_P02, AD_P04, ELECTRIC_WALL, METAL};

#[derive(Clone, Copy, PartialEq)]
enum Block {
    Parts,
    Games,
    Studios,
}

fn block(north: f32) -> Block {
    if north < 330. {
        Block::Parts
    } else if north < 432. {
        Block::Games
    } else {
        Block::Studios
    }
}

pub(super) fn front(m: &mut Mesh, f: &Front, shop: &Shop, gap: f32) {
    let width = f.half * 2.;
    let block = block(-f.centre.z);
    // A broad footprint can house several shopkeepers behind one roof.
    // Narrow shop units need room for both jambs and a clear doorway.
    let bays = (width / 9.5).round().clamp(1., 4.) as usize;
    let pitch = width / bays as f32;
    let row = f.left_origin();
    // Above a retail podium, treat the tower as a single volume on both
    // shopping streets. Do not multiply window columns by its unit count.
    let tower = shop.height >= 55. && width >= 16.;
    let retail = if tower { 13.5 } else { shop.height };
    let mut left = 0.;
    for i in 0..bays {
        let unit = shop.id + i;
        let end = if i + 1 == bays {
            width
        } else {
            pitch * (i + 1) as f32 + if unit.is_multiple_of(2) { 1.1 } else { -1.1 }
        };
        let bay = row.section(left, end);
        let position = bay.centre.dot(bay.right).abs();
        let address = (position / 7.).floor() as usize;
        let address = if bays == 1 {
            address + shop.id % 7
        } else {
            address
        };
        let slot = (address + usize::from(f.centre.x > 0.) * 3) % 7;
        let period = match block {
            Block::Parts => 24.,
            Block::Games => 28.,
            Block::Studios => 42.,
        };
        let offset = if f.centre.x > 0. { 7. } else { period * 0.7 };
        let index = ((position - offset) / period).round();
        let marker = index * period + offset;
        let signed = (position - marker).abs() < bay.half && bay.half >= 2.4 && retail >= 11.;

        let brand = match block {
            Block::Parts if i == 0 && shop.id < 180 => shop.brand,
            Block::Parts => [2, 1, 4, 2, 0, 1, 2][slot],
            Block::Games => [3, 1, 4, 2, 3, 0, 1][slot],
            Block::Studios if signed => {
                // The two banks alternate audio, camera and repair signs.
                (index as usize * 2 + usize::from(f.centre.x < 0.)) % 3
            }
            Block::Studios => [1, 4, 0, 1, 2, 4, 0][slot],
        };
        let (kind, wall) = match brand {
            0 => (Use::Showroom, 0xe5ddce),
            1 => (Use::Showroom, 0x657b8c),
            2 => (Use::Parts, 0xb5b9ad),
            3 => (Use::Upstairs, 0x984539),
            _ => (Use::Diner, 0xc5916f),
        };
        let tenant = Shop {
            id: unit,
            brand,
            wall,
            height: retail,
            ..*shop
        };
        // Stagger the blades across the street. A shop gets a blade only
        // when it actually spans a sign position, even on very narrow lots.
        let leading = if f.centre.x < 0. {
            i == 0
        } else {
            i + 1 == bays
        };
        let blade = signed && brand < POSTERS.len();
        bay.tenant(
            m,
            &tenant,
            kind,
            leading && (brand != 2 || unit.is_multiple_of(3)),
        );
        bay.storeys(m, &tenant, block, blade);
        if blade {
            let height = (tenant.height - 5.2)
                .min(4.7 + 0.9 * (unit % 3) as f32)
                .min((gap - 0.5) * 4.);
            bay.blade(m, brand, height);
        }
        left = end;
    }
    if tower {
        f.tower(m, retail, shop.height);
    }
}

// Mixed workshops on the quieter streets. A loading door and a small
// walk-in shop flank a blind service core on deep through-lots.
pub(super) fn side_street(m: &mut Mesh, f: &Front, s: &Shop) {
    let w = f.half;
    let left = s.id.is_multiple_of(2);
    let shop_width = (w * 0.9).min(7. + (s.id % 5) as f32);
    let loading_width = (2. * w - shop_width).min(10.);
    let split = if left { shop_width - w } else { w - shop_width };
    let (a, b) = if 2. * w - shop_width - loading_width < 4. {
        (split, split)
    } else if left {
        (split, w - loading_width)
    } else {
        (loading_width - w, split)
    };
    let entry = match s.brand {
        0 => Use::Showroom,
        1 | 2 => Use::Parts,
        3 => Use::Lobby,
        _ => Use::Diner,
    };
    for (l, r, public) in [(-w, a, left), (b, w, !left)] {
        let bay = f.section(l, r);
        bay.tenant(m, s, if public { entry } else { Use::Workshop }, false);
        s.cladding(&bay, m, HEADER, s.height);
        let levels = ((s.height - 4.5) / 3.6).round() as usize;
        let pitch = (s.height - 4.5) / levels as f32;
        for i in 0..levels {
            let y = 4.2 + pitch * i as f32;
            if public {
                let tint = if s.brand == 4 && i == 0 {
                    0xffd094
                } else {
                    0x99b8ca
                };
                f.ribbon(
                    m,
                    [l + 0.48, y, r - 0.48, y + (pitch - 0.6).min(2.55)],
                    0.09,
                    tint,
                );
            } else {
                f.ribbon(m, [l + 1.35, y + 0.61, r - 1.35, y + 1.73], 0.07, 0x889ca6);
            }
        }
    }
    f.panel(m, [-w, s.height - 0.26, w, s.height], 0.04, 0x646c72);
    if b > a {
        let core = f.section(a, b);
        s.cladding(&core, m, super::FOOT, s.height);
        core.panel(m, [-core.half, 0., core.half, 0.36], 0.06, 0x59636a);
        core.tile(
            m,
            [-0.83, 0.4, 0.83, s.height - 0.39],
            0.055,
            METAL,
            0x64737c,
            2.2,
        );
        core.vent(m, 0., 2., 0.09);
        for side in [-1., 1.] {
            let x = side * (core.half - 0.5);
            core.panel(
                m,
                [x - 0.06, 0.3, x + 0.06, s.height - 0.3],
                0.085,
                0x58656c,
            );
        }
        if s.id.is_multiple_of(3) {
            core.condenser(m, 0., 3.28);
        }
    }
}

impl Front {
    fn tower(&self, m: &mut Mesh, b: f32, h: f32) {
        let w = self.half;
        let top = h - 8.;
        self.tile(m, [-w, b, w, top], 0., METAL, 0x375367, 3.1);
        let levels = ((top - b) / 3.86).round() as usize;
        let pitch = (top - b) / levels as f32;
        // A tall, off-center service core carries the record mark down to
        // the first floor visible from the far side of the crossing.
        let core = if self.right.x.abs() > 0.5 {
            -w * 0.42
        } else {
            w * 0.42
        };
        for i in 0..levels {
            let y = b + pitch * i as f32;
            let tint = if (i / 4) % 2 == 0 { 0xb6dce0 } else { 0x8bb3cf };
            for (l, r) in [(-w + 0.38, core - 3.32), (core + 3.32, w - 0.38)] {
                self.ribbon(m, [l, y + 0.26, r, y + pitch - 0.59], 0.1, tint);
            }
            if i % 4 == 0 {
                self.panel(m, [-w, y, w, y + 0.21], 0.14, 0xb3d6dc);
            }
        }
        self.casing(m, [core - 3.15, b, core + 3.15, top], 0.44, 0x176d77);
        self.record(m, core, b + 4., 2.58, 0.5);
        for x in [-1.96, -1., 0., 1., 1.96] {
            self.panel(
                m,
                [core + x - 0.15, b + 7., core + x + 0.15, top - 1.],
                0.5,
                0x5598a0,
            );
        }
        self.crown(m, top, h);
    }

    fn crown(&self, m: &mut Mesh, b: f32, t: f32) {
        let w = self.half;
        self.casing(m, [-w, b, w, t], 0.48, 0x183950);
        self.panel(m, [-w, b + 0.33, w, b + 0.58], 0.54, 0x5ccbc4);
        self.panel(m, [-w, t - 0.62, w, t - 0.34], 0.54, 0x5ccbc4);
        let h = (t - b) * 0.5;
        let scale = (h * 0.64).min(w * 0.64);
        self.record(m, 0., b + h, scale, 0.55);
        if w > scale * 1.65 {
            for side in [-1., 1.] {
                for i in 0..5 {
                    let u = (i as f32 + 0.45) / 5.;
                    let x = side * ((scale + 0.2) * (1. - u) + (w - 0.23) * u);
                    let height = scale * [0.34, 0.63, 0.85, 0.54, 0.31][i];
                    self.panel(
                        m,
                        [x - 0.11, b + h - height, x + 0.11, b + h + height],
                        0.59,
                        0xe9b867,
                    );
                }
            }
        }
    }

    fn storeys(&self, m: &mut Mesh, s: &Shop, block: Block, blade: bool) {
        let w = self.half;
        let h = s.height;
        let accent = match block {
            Block::Parts => {
                if s.brand == 0 {
                    0xb44131
                } else {
                    0x21688a
                }
            }
            Block::Games => {
                if s.brand == 1 {
                    0x304a90
                } else {
                    0xa8353e
                }
            }
            Block::Studios => {
                if s.brand == 4 {
                    0x8c503f
                } else {
                    0x2b777e
                }
            }
        };
        self.tile(
            m,
            [-w, HEADER, w, h],
            0.,
            if s.brand == 1 { METAL } else { ELECTRIC_WALL },
            s.wall,
            3.1,
        );
        let mut l = 0.35 - w;
        let mut r = w - 0.35;
        let mut bottom = 4.18;
        let mut top = h - 0.65;
        if blade {
            self.panel(m, [-w + 0.08, 4.12, l + 1.18, h - 0.47], 0.07, accent);
            l += 1.28;
        }
        // Reserve the large karaoke display for the first group on the
        // east and the middle group opposite. Smaller venues get a floor
        // directory. Adjacent software counters share one large poster.
        let poster = match s.brand {
            0 => Some(AD_P01),
            1 if s.id.is_multiple_of(2) => Some(AD_P02),
            3 if (-self.centre.z - 330.) as usize / 34 == usize::from(self.centre.x < 0.) => {
                Some(AD_P04)
            }
            _ => None,
        };
        match block {
            Block::Parts if s.brand != 2 || blade => {
                // Glazed component counters below the workshops.
                self.casing(m, [l, bottom, r, 8.06], 0.25, 0x253946);
                self.ribbon(m, [l + 0.14, 4.39, r - 0.14, 7.34], 0.32, 0xbad4e1);
                self.panel(m, [l, 7.45, r, 7.91], 0.35, accent);
                bottom = 8.3;
                if !blade && r - l > 4.8 && h > 14. {
                    self.light_box(
                        m,
                        [r - 2.1, 8.4, r, 16.7_f32.min(h - 0.8)],
                        0.21,
                        POSTERS[s.brand % 4],
                    );
                    r -= 2.42;
                }
            }
            Block::Games
                if h > 12.
                    && r - l > 3.4
                    && !blade
                    && let Some(art) = poster =>
            {
                // Two floors of enclosed game rooms share a lacquered panel.
                let size = ((r - l) * 1.28).min(h - 5.2).min(11.8);
                self.light_box(m, [l, bottom, r, bottom + size], 0.36, art);
                bottom += size + 0.48;
                if h - bottom > 4.3 {
                    self.panel(m, [l, bottom, r, bottom + 0.73], 0.065, accent);
                    bottom += 1.05;
                }
            }
            Block::Games if s.brand == 3 && h > 11. => {
                // A floor directory facing the pavement under the blade.
                self.casing(m, [l, bottom, r, 10.5], 0.27, 0x432d46);
                let half = ((r - l) * 0.5 - 0.12).min(3.5);
                let mid = (l + r) * 0.5;
                for (i, art) in [jh_art::AD_H04, jh_art::AD_H02, jh_art::AD_H03]
                    .into_iter()
                    .enumerate()
                {
                    let y = bottom + 0.34 + i as f32 * 1.97;
                    self.decal(
                        m,
                        [mid - half, y, mid + half, y + 1.71],
                        0.34,
                        art,
                        0xfff3de,
                    );
                }
                bottom = 10.83;
            }
            Block::Parts if r - l > 3.4 && h >= 12. => {
                self.light_box(m, [l, 4.21, l + 1.86, 11.54], 0.29, POSTERS[2]);
                l += 2.05;
            }
            Block::Studios if h > 13. && r - l > 4.1 && s.brand != 4 => {
                // Let the upper floors take over near the large crossing.
                // One vertical fin, a frosted stair and a deep cornice.
                let x = r - 1.48;
                self.casing(m, [x, 4.18, x + 0.26, h - 0.64], 0.4, accent);
                self.tile(m, [x + 0.34, 4.4, r, h - 0.94], 0.09, METAL, 0x9ca7a7, 0.6);
                r = x - 0.26;
                self.casing(m, [l, h - 1.77, r, h - 0.62], 0.31, accent);
                top = h - 2.04;
            }
            _ => (),
        }
        let tall = s.brand == 1 || (block == Block::Studios && s.brand != 4);
        let floors = ((top - bottom) / if tall { 4.08 } else { 3.6 })
            .round()
            .max(0.) as usize;
        if floors > 0 {
            let pitch = (top - bottom) / floors as f32;
            for i in 0..floors {
                let y = bottom + pitch * i as f32;
                let height = (pitch - 0.5).min(if tall { 3.48 } else { 1.96 });
                let lit = (s.brand == 4 && i < 2) || (s.id + i * 3).is_multiple_of(11);
                let glass = if lit {
                    0xffd99e
                } else if tall {
                    0x98c1d4
                } else {
                    0xa6bec6
                };
                self.ribbon(m, [l, y + 0.22, r, y + 0.22 + height], 0.095, glass);
                if s.brand == 4 && i == 1 && pitch - height > 1.04 && r - l > 2.63 {
                    self.condenser(m, r - 0.62, y + height + 0.29);
                }
                if block == Block::Games || (i == 0 && s.brand == 4) {
                    self.panel(m, [l, y - 0.06, r, y + 0.18], 0.12, accent);
                }
                if i == 0 && s.brand == 4 {
                    self.awning(m, [l, r], y + height + 0.29, accent, 0.47);
                }
            }
        }
        self.panel(m, [-w, h - 0.39, w, h], 0.065, accent);
    }
}
