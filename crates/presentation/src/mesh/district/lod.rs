//! Emit one detailed batch per city block, then the same blocks in two
//! cheaper representations. Distant blocks form long contiguous draw ranges.
use super::{District, Mesh, Pack, RoadKind, Vec3, building, point, quad};
use crate::visibility::{Detail, Level};
use simulation::Plot;
use std::collections::BTreeMap;

const CELL: f32 = 84.;

pub(super) fn blocks(m: &mut Mesh, d: &District, art: &Pack) {
    let mut cells = BTreeMap::<[i32; 2], Vec<(&Plot, f32, f32)>>::new();
    for plot in d.plots.iter().filter(|p| !p.is_landmark()) {
        let cell = plot.centre.map(|v| (v / CELL).floor() as i32);
        cells
            .entry(cell)
            .or_default()
            .push((plot, f32::INFINITY, f32::NEG_INFINITY));
    }
    for detail in [Detail::Full, Detail::Trim, Detail::Shell] {
        for (&cell, lots) in &mut cells {
            let start = m.verts.len() as u32;
            for (plot, low, high) in lots {
                if detail == Detail::Full {
                    let at = m.verts.len();
                    building(m, plot, art);
                    for v in &m.verts[at..] {
                        *low = low.min(v.p[1]);
                        *high = high.max(v.p[1]);
                    }
                } else {
                    proxy(m, plot, *low, *high, detail == Detail::Trim);
                }
            }
            m.lods.push(Level {
                vertices: start..m.verts.len() as u32,
                centre: cell.map(|v| (v as f32 + 0.5) * CELL),
                detail,
            });
        }
    }
}

fn proxy(m: &mut Mesh, p: &Plot, bottom: f32, top: f32, windows: bool) {
    let f = point(p.facing);
    let r = Vec3::Y.cross(f);
    let half = p.width * 0.498;
    let deep = p.depth() * 0.498;
    let centre = point(p.centre) + Vec3::Y * (top + bottom) * 0.5;
    let up = Vec3::Y * ((top - bottom) * 0.5);
    let urban = matches!(
        p.kind,
        RoadKind::Harbor | RoadKind::Arcade | RoadKind::Electric
    );
    let palette = if urban {
        [0xb4b9c6, 0xaeb6be, 0x6d829c, 0xd2cabb, 0xa29192, 0x8c9aaf]
    } else {
        [0x947361, 0xaf9e89, 0xa59889, 0xceb89b, 0x997267, 0xaba59d]
    };
    let tint = palette[(p.id / 7) % 6];
    if windows {
        // These strips share the far shell. Drop only the trim at distance.
        let facade = centre + f * (deep + 0.055);
        let rows = ((top - bottom) / 4.).round().clamp(1., 9.) as usize;
        for i in 0..rows {
            let at = facade + up * ((2. * i as f32 + 1.) / rows as f32 - 1.);
            quad(
                m,
                at,
                r * (half * 0.86),
                up * (0.5 / rows as f32),
                if urban { 0x465977 } else { 0x7a6356 },
            );
        }
        if urban {
            quad(
                m,
                facade + f * 0.045 + r * (half * 0.63),
                r * (half * 0.16),
                up * 0.81,
                [0xdd5252, 0xe6b844, 0x4885ac, 0xede5cf][p.id % 4],
            );
        }
        return;
    }
    for (axis, along, across) in [
        (f, deep, half),
        (-f, deep, half),
        (r, half, deep),
        (-r, half, deep),
    ] {
        let u = Vec3::Y.cross(axis) * across;
        let face = centre + axis * along;
        let color = if axis.x.abs() > 0.65 {
            tint - 0x201b17
        } else {
            tint
        };
        quad(m, face, u, up, color);
    }
    quad(
        m,
        centre + up,
        r * half,
        f * deep,
        if urban { 0x95949a } else { 0x53566a },
    );
}

// Railings, curb stones and yard fences are smaller than a pixel at the
// distant lookout. Keep full road surfaces, bridge decks and terrain.
pub(super) fn roadside(m: &mut Mesh, start: usize) {
    super::super::group_static(m, start);
    let mut cursor = start;
    for chunk in m.verts[start..].chunks(3 * 384) {
        let mut lo = Vec3::splat(f32::INFINITY);
        let mut hi = Vec3::splat(f32::NEG_INFINITY);
        for v in chunk {
            let p = Vec3::from(v.p);
            lo = lo.min(p);
            hi = hi.max(p);
        }
        let centre = (lo + hi) * 0.5;
        m.lods.push(Level {
            vertices: cursor as u32..(cursor + chunk.len()) as u32,
            centre: [centre.x, centre.z],
            detail: Detail::Roadside,
        });
        cursor += chunk.len();
    }
}
