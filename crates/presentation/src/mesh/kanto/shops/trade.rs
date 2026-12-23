// SPDX-License-Identifier: GPL-3.0-only
//! Larger floor plates, display cases and light boxes shared by the
//! station landmarks and the multi-tenant stores along Chuo-dori.
use super::{Front, Mesh};
use jh_art::{ELECTRIC_WINDOW, WINDOW_03};

impl Front {
    // Set the left jamb to zero. This also works on the diagonal corner.
    pub(super) fn left_origin(&self) -> Self {
        Self {
            centre: self.at(-self.half, 0., 0.),
            ..*self
        }
    }

    pub(super) fn casing(&self, m: &mut Mesh, rect: [f32; 4], d: f32, color: u32) {
        self.rim(m, rect, d, 0x36414a);
        self.panel(m, rect, d, color);
    }

    // Repeat at the scale of a paired window without a quad per mullion.
    pub(super) fn ribbon(&self, m: &mut Mesh, [l, b, r, t]: [f32; 4], d: f32, color: u32) {
        let tall = t - b > 2.35;
        let n = ((r - l) / if tall { 3.4 } else { 2.55 }).round().max(1.);
        m.uv_quad(
            [[l, b], [r, b], [r, t], [l, t]].map(|[x, y]| self.at(x, y, d).to_array()),
            [[0., 1.], [n, 1.], [n, 0.], [0., 0.]],
            if tall { ELECTRIC_WINDOW } else { WINDOW_03 },
            color,
        );
    }

    // A stepped surround catches the light at an oblique angle.
    pub(super) fn light_box(&self, m: &mut Mesh, [l, b, r, t]: [f32; 4], d: f32, art: u32) {
        self.casing(m, [l, b, r, t], d, 0x25313e);
        self.decal(
            m,
            [l + 0.12, b + 0.12, r - 0.12, t - 0.12],
            d + 0.055,
            art,
            0xfff9ef,
        );
    }

    // Record label shared between the station corner and the record store
    // near the north crossing. Retain its shape in the unlettered study.
    pub(super) fn record(&self, m: &mut Mesh, x: f32, y: f32, radius: f32, d: f32) {
        for (scale, depth, color) in [
            (1., d, 0xffebc4),
            (0.76, d + 0.04, 0x253143),
            (0.29, d + 0.08, 0xe97940),
        ] {
            let r = radius * scale;
            for (a, b, left, right) in [
                (-1., -0.42, 0.42, 1.),
                (-0.42, 0.42, 1., 1.),
                (0.42, 1., 1., 0.42),
            ] {
                m.quad(
                    [[-left, a], [left, a], [right, b], [-right, b]]
                        .map(|[u, v]| self.at(x + u * r, y + v * r, depth).to_array()),
                    color,
                );
            }
        }
    }
}
