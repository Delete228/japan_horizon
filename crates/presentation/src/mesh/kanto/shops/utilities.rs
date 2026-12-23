// SPDX-License-Identifier: GPL-3.0-only
//! Blank fire walls, service fittings and open steel stairs.
use super::{Front, Mesh, Shop};
use glam::Vec3;

impl Front {
    pub(super) fn back(&self, m: &mut Mesh, s: &Shop, reveal: f32) {
        let h = s.height;
        let w = self.half;
        if w < 1. || h - reveal < 1. {
            return;
        }
        let start = reveal + 0.12;
        let seam = if s.id.is_multiple_of(2) {
            0x61686d
        } else {
            0x756959
        };
        self.panel(m, [-w, h - 0.26, w, h], 0.035, seam);
        // Only the roof edge and wall finish show above a neighboring
        // roof in the narrow gaps. Keep the fittings on accessible sides.
        if w < 1.6 || reveal > 0. {
            return;
        }
        let x = if s.id.is_multiple_of(2) {
            0.51 - w
        } else {
            w - 0.51
        };
        self.panel(m, [x - 0.12, start, x + 0.12, h - 0.28], 0.04, seam);
        self.panel(m, [x - 0.06, start, x + 0.06, h - 0.28], 0.07, 0xa6a6a1);
        let joints = (2. * w / 5.5).round() as usize;
        for i in 1..joints {
            let x = -w + 2. * w * i as f32 / joints as f32;
            self.panel(m, [x, start, x + 0.065, h - 0.32], 0.04, seam);
        }
        if h - start > 2.5 {
            self.vent(m, -x, h - 1.41, 0.06);
        }
        self.panel(m, [-w, 0., w, 0.42], 0.035, 0x606366);
        let waterfront = (130..=179).contains(&s.id);
        if w > 2.6 {
            let x = if x > 0. { -w + 1.44 } else { w - 1.44 };
            if s.id % 3 != 1 && !waterfront {
                self.panel(m, [x - 0.58, 0.03, x + 0.58, 2.32], 0.06, 0x38444b);
                self.tile(
                    m,
                    [x - 0.51, 0.06, x + 0.51, 2.24],
                    0.09,
                    jh_art::METAL,
                    0x888984,
                    1.7,
                );
                self.panel(m, [x + 0.17, 1.01, x + 0.42, 1.09], 0.115, 0x373f45);
            }
            if h > 7. && s.id % 3 != 2 {
                self.condenser(m, x, 3.08);
            }
        }
        if w > 4. {
            // Break up the distant wall across the water without opening a
            // storefront onto the quay. Two belts of intake louvers sit on
            // either side of the maintenance shaft.
            if waterfront && w > 5.2 && h > 10. {
                for y in [3.1, h - 4.1] {
                    self.panel(m, [-w, y - 0.22, w, y], 0.055, seam);
                    for sign in [-1., 1.] {
                        let x = sign * w * 0.5;
                        let half = w * 0.5 - 1.48;
                        self.panel(m, [x - half, y, x + half, y + 0.86], 0.06, 0x39464e);
                        for offset in [0.18, 0.38, 0.58] {
                            self.panel(
                                m,
                                [x - half, y + offset, x + half, y + offset + 0.065],
                                0.09,
                                0x8e999b,
                            );
                        }
                    }
                }
            }
            // The larger blind returns have a full-height service riser and
            // a stack of vents. Keep narrow gaps down to the cladding.
            self.tile(
                m,
                [-0.58, 0.56, 0.58, h - 0.46],
                0.085,
                jh_art::METAL,
                0x68747b,
                3.,
            );
            let mut y = 1.65;
            while y < h - 1.3 {
                self.vent(m, 0., y, 0.12);
                y += 5.8;
            }
        }
    }

    pub(super) fn vent(&self, m: &mut Mesh, x: f32, y: f32, d: f32) {
        // High louvers use the same brushed metal as the shutters. Separate
        // slats are only legible in the first two stories from the street.
        if y > 6. {
            self.tile(
                m,
                [x - 0.34, y, x + 0.34, y + 0.4],
                d,
                jh_art::METAL,
                0x545e64,
                0.24,
            );
            return;
        }
        self.panel(m, [x - 0.34, y, x + 0.34, y + 0.4], d, 0x323e45);
        for offset in [0.1, 0.24] {
            self.panel(
                m,
                [x - 0.32, y + offset, x + 0.32, y + offset + 0.055],
                d + 0.03,
                0xa1a6a1,
            );
        }
    }

    pub(super) fn condenser(&self, m: &mut Mesh, x: f32, y: f32) {
        let bounds = [x - 0.4, y, x + 0.4, y + 0.58];
        self.rim(m, bounds, 0.36, 0x72797b);
        self.tile(m, bounds, 0.36, jh_art::METAL, 0xe0ded1, 1.2);
        // A dark octagonal fan and a split service panel distinguish a
        // condenser from the flat slatted wall vents.
        let hub = self.at(x - 0.1, y + 0.29, 0.385);
        let rim = |i: usize| {
            let (v, u) = (i as f32 * std::f32::consts::FRAC_PI_4).sin_cos();
            (hub + (self.right * u + Vec3::Y * v) * 0.235).to_array()
        };
        for i in 1..7 {
            m.tri(rim(0), rim(i), rim(i + 1), 0x414a4e);
        }
        self.panel(m, [x - 0.16, y + 0.24, x - 0.04, y + 0.34], 0.405, 0x818785);
        self.panel(m, [x + 0.19, y + 0.06, x + 0.22, y + 0.52], 0.385, 0x717a7c);
        self.panel(m, [x + 0.24, y + 0.38, x + 0.35, y + 0.44], 0.385, 0x52768a);
    }

    pub(super) fn escape(&self, m: &mut Mesh, x: f32, rise: f32, floors: usize) {
        let end = x + 6.05;
        for post in [x, end - 0.12] {
            self.panel(
                m,
                [
                    post,
                    4.,
                    post + 0.12,
                    4.05 + rise * (floors - 1) as f32 + 1.07,
                ],
                0.54,
                0x545761,
            );
        }
        for i in 0..floors {
            let y = 4.05 + rise * i as f32;
            let (a, b) = if i % 2 == 0 {
                (x + 0.88, end - 0.88)
            } else {
                (end - 0.88, x + 0.88)
            };
            let door = if a < b { x + 0.49 } else { end - 0.49 };
            self.decal(
                m,
                [door - 0.43, y, door + 0.43, y + 2.08],
                -0.92,
                jh_art::DOOR_01,
                0x9eaba9,
            );
            self.panel(
                m,
                [door - 0.32, y + 2.16, door + 0.32, y + 2.26],
                -0.91,
                0xffdfa3,
            );
            self.slab(m, [door - 0.49, door + 0.49], y, [-0.96, 0.5], 0x4b5054);
            self.panel(m, [door - 0.49, y, door + 0.49, y + 0.85], 0.5, 0x74787a);
            self.panel(
                m,
                [door - 0.49, y + 0.98, door + 0.49, y + 1.06],
                0.5,
                0x404751,
            );
            if i + 1 == floors {
                break;
            }
            // Sixteen visible treads over a continuous shaded underside. Front
            // and rear flights alternate so the rails clear each other.
            let depth = if i % 2 == 0 { 0.48 } else { -0.24 };
            let point =
                |t: f32, h: f32, d: f32| self.at(a + (b - a) * t, y + rise * t + h, d).to_array();
            m.quad(
                [
                    point(0., 0., depth),
                    point(1., 0., depth),
                    point(1., 0., depth - 0.66),
                    point(0., 0., depth - 0.66),
                ],
                0x353d44,
            );
            for (low, high, ink) in [
                (-0.115, 0.03, 0x242d37),
                (0.55, 0.61, 0x909699),
                (0.93, 1.02, 0xc6c4bd),
            ] {
                m.quad(
                    [
                        point(0., low, depth),
                        point(1., low, depth),
                        point(1., high, depth),
                        point(0., high, depth),
                    ],
                    ink,
                );
            }
            for k in 0..=5 {
                let u = k as f32 / 5.;
                let px = a + (b - a) * u;
                let py = y + rise * u;
                self.panel(
                    m,
                    [px - 0.037, py, px + 0.037, py + 1.02],
                    depth + 0.023,
                    0xb7b7b1,
                );
            }
            for n in 0..16 {
                let t = n as f32 / 16.;
                let z = depth - 0.66;
                m.tri(
                    point(t, 0., depth),
                    point(t, rise / 16., depth),
                    point(t + 0.0625, 0., depth),
                    0x989a97,
                );
                m.quad(
                    [
                        point(t, rise / 16., depth),
                        point(t + 0.0625, 0., depth),
                        point(t + 0.0625, 0., z),
                        point(t, rise / 16., z),
                    ],
                    0xbdbaae,
                );
            }
        }
    }
}
