// SPDX-License-Identifier: GPL-3.0-only
//! Window groups and galleries share story lines with the escape landings.
use super::{Display, Front, Mesh, POSTERS, Shop, Style, ground::HEADER};
use jh_art::{ELECTRIC_WINDOW, LIT_03, RURAL_WINDOW, WINDOW_03};

impl Front {
    pub(super) fn upper(&self, m: &mut Mesh, s: &Shop, detailed: bool, display: Display) {
        use Style::*;
        let h = s.height;
        let w = self.half;
        let (pitch, bay, opening, glass, tint) = match s.style {
            Ribbon => (3.28, 2.1, 1.54_f32, WINDOW_03, 0xc4dddc),
            Curtain => (3.96, 3.3, 3.27, ELECTRIC_WINDOW, 0xa1bcc4),
            Arcade => (3.45, 3.6, 1.93, ELECTRIC_WINDOW, 0xd0dfdf),
            Flats => (3.16, 3.1, 2.18, RURAL_WINDOW, 0xd6d1bc),
            Brick => (3.62, 2.32, 2.16, WINDOW_03, 0xaccad7),
        };
        let floors = ((h - 4.35) / pitch).round() as usize;
        let stairs = detailed
            && w >= 5.4
            && matches!(s.id, 86 | 94 | 111 | 115)
            && self.right.x.abs() < 0.001
            && floors >= 2;
        if stairs {
            // The switchback sits in a cutout. Its outermost rail stays
            // inside the chase camera's 0.70 m clearance.
            let x = -w + 0.28;
            s.cladding(self, m, HEADER, 4.);
            s.cladding(&self.section(-w, x), m, 4., h);
            s.cladding(&self.section(x + 6.05, w), m, 4., h);
            s.cladding(&self.section(x, x + 6.05), m, h - 0.32, h);
            self.rim(m, [x, 4., x + 6.05, h - 0.32], -0.96, 0x494e54);
            self.tile(
                m,
                [x, 4., x + 6.05, h - 0.32],
                -0.96,
                jh_art::CONCRETE,
                0x60656a,
                3.,
            );
        } else {
            s.cladding(self, m, HEADER, h);
        }
        if floors == 0 {
            return;
        }
        let rise = (h - 4.35) / floors as f32;
        let poster = detailed
            && display == Display::Ordinary
            && s.brand < POSTERS.len()
            && !stairs
            && w >= 2.4
            && h > 11.5
            && (s.id == 94
                || (s.style != Flats
                    && (s.id + usize::from(self.right.x.abs() > 0.)).is_multiple_of(3)));
        let mut left = -w + 0.28;
        let mut right = w - 0.28;
        if display == Display::Blade {
            left += 1.36;
        } else if display == (Display::Corner { bridge: false }) {
            if s.id == 14 {
                right -= 3.12;
            } else {
                left += 3.12;
            }
        } else if stairs {
            self.escape(m, left, rise, floors);
            left += 6.26;
        } else if poster {
            let bounds = [left, 4.23, left + 1.66, 10.97];
            self.rim(m, bounds, 0.19, 0x424951);
            self.decal(m, bounds, 0.19, POSTERS[s.brand], 0xffffff);
            left += 1.92;
        }
        let width = right - left;
        let count = (width / bay).round().max(1.) as usize;
        let step = width / count as f32;
        let gap = match s.style {
            Ribbon | Curtain => 0.035,
            Brick => 0.4,
            _ => 0.19,
        };
        if detailed && s.style == Curtain {
            for i in 0..=count {
                let x = left + step * i as f32;
                self.panel(m, [x - 0.055, 4.04, x + 0.055, h - 0.27], 0.12, 0xb4c3c6);
            }
        }
        for floor in 0..floors {
            let y = 4.05 + floor as f32 * rise;
            if matches!(display, Display::Corner { bridge: true })
                && y < if s.id == 14 { 19.14 } else { 15.54 }
            {
                continue;
            }
            let size = opening.min(rise - 0.36);
            let bottom = y + if s.style == Flats {
                0.14
            } else {
                (rise - size) * 0.5
            };
            let top = bottom + size;
            let lit = (s.id + floor * 3).is_multiple_of(7);
            // A single repeated row keeps the texture at bay scale even on
            // a broad wall. Individual lit panes are reserved for the drive.
            let rows = if detailed && s.style != Ribbon && (floor < 4 || lit) {
                count
            } else {
                1
            };
            let cell = (right - left) / rows as f32;
            for i in 0..rows {
                let l = left + i as f32 * cell + gap;
                let r = left + (i + 1) as f32 * cell - gap;
                let rect = [l, bottom, r, top];
                if lit && (s.id + i).is_multiple_of(3) && rows > 1 {
                    self.decal(m, rect, 0.065, LIT_03, 0xffdfa1);
                } else if s.style == Flats && (i + floor + s.id).is_multiple_of(3) && rows > 1 {
                    self.decal(m, rect, 0.065, ELECTRIC_WINDOW, 0xb9c3bd);
                } else {
                    let color = if lit {
                        0xffe2b4
                    } else if (i + floor + s.id).is_multiple_of(4) {
                        0x99b3c0
                    } else {
                        tint
                    };
                    let repeat = (count / rows) as f32;
                    m.uv_quad(
                        [[l, bottom], [r, bottom], [r, top], [l, top]]
                            .map(|[x, y]| self.at(x, y, 0.065).to_array()),
                        [[0., 1.], [repeat, 1.], [repeat, 0.], [0., 0.]],
                        glass,
                        color,
                    );
                }
                if detailed
                    && s.style == Arcade
                    && floor == 1
                    && !matches!(display, Display::Corner { .. })
                {
                    self.awning(m, [l, r], top + 0.12, 0x9f3e42, 0.46);
                }
            }
            if !detailed {
                continue;
            }
            match s.style {
                Flats => self.balcony(m, [left, right], y, s.id),
                Ribbon => {
                    self.panel(
                        m,
                        [left, bottom - 0.18, right, bottom - 0.03],
                        0.10,
                        0x51616c,
                    );
                    if floor % 2 == 0 && rise - size > 1.38 {
                        self.condenser(m, right - 0.62, top + 0.05);
                    }
                }
                Brick => {
                    self.panel(m, [left, bottom - 0.14, right, bottom], 0.09, 0xd5bca2);
                    if floor.is_multiple_of(3) {
                        self.vent(m, left + 0.42, top + 0.09, 0.055);
                    }
                }
                _ => (),
            }
        }
        let cap = match s.style {
            Brick => 0x713d34,
            Curtain => 0x9badb3,
            _ => 0x444b51,
        };
        self.panel(m, [-w, h - 0.33, w, h], 0.04, cap);
    }

    fn balcony(&self, m: &mut Mesh, [l, r]: [f32; 2], y: f32, id: usize) {
        let depth = if y < 6. { 0.52 } else { 0.86 };
        self.slab(m, [l, r], y, [0., depth], 0x44474a);
        self.panel(m, [l, y, r, y + 0.16], depth, 0xaba99e);
        let tint = if id.is_multiple_of(2) {
            0x577584
        } else {
            0x996d5c
        };
        self.panel(m, [l, y + 0.16, r, y + 0.92], depth, tint);
        self.panel(m, [l, y + 1.01, r, y + 1.08], depth, 0x333e49);
        for x in [l, r] {
            self.side(m, x, [y, y + 1.08], [0., depth], 0x6d7171);
        }
        let bays = ((r - l) / 2.8).ceil() as usize;
        for i in 0..=bays {
            let x = l + (r - l - 0.075) * i as f32 / bays as f32;
            self.panel(
                m,
                [x, y + 0.16, x + 0.075, y + 1.08],
                depth + 0.025,
                0x394854,
            );
        }
    }
}
