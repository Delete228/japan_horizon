// SPDX-License-Identifier: GPL-3.0-only
//! Scenery for the independent Kanto pilots. Simulation owns all drive surfaces.
mod haruna;
mod landmarks;
mod shops;
mod streets;
mod transit;

use super::Mesh;
use simulation::{Pilot, Track, akiba};

pub(super) fn build(m: &mut Mesh, track: &Track) {
    let Some(pilot) = track.pilot else { return };
    m.layer = 1;
    match pilot {
        Pilot::Akihabara => city(m, akiba::plan()),
        Pilot::HarunaA | Pilot::HarunaB | Pilot::HarunaB2 | Pilot::HarunaB2Wide => {
            haruna::build(m, track)
        }
    }
}

fn city(m: &mut Mesh, plan: &akiba::Plan) {
    let start = m.verts.len();
    streets::build(m, plan);
    for site in &plan.buildings {
        match site.id {
            "namco" | "sofmap" | "radio_kaikan" => landmarks::build(m, site),
            id if id.starts_with("shop_") => shops::build(m, site),
            _ => (), // The station, market and rail tenants share a single assembly.
        }
    }
    transit::build(m, plan);
    super::group_static(m, start);
}

// Keep authored [east, north, elevation] throughout Akihabara. Only convert
// at the mesh boundary. Haruna already arrives in engine coordinates.
fn world([east, north, up]: [f32; 3]) -> [f32; 3] {
    [east, up, -north]
}

fn quad(m: &mut Mesh, points: [[f32; 3]; 4], tint: u32) {
    m.quad(points.map(world), tint);
}

fn wall(m: &mut Mesh, [x, y]: [f32; 2], [u, v]: [f32; 2], [lo, hi]: [f32; 2], tint: u32) {
    quad(m, [[x, y, lo], [u, v, lo], [u, v, hi], [x, y, hi]], tint);
}

// The pilot's sites are convex and ordered counterclockwise. Give the west
// and north elevations enough reflected light to read from the plaza.
fn prism(m: &mut Mesh, corners: &[[f32; 2]], heights: [f32; 2], tint: u32) {
    let [lo, hi] = heights;
    let dim = super::shade(tint);
    let side = dim + super::shade(dim);
    for (i, &a) in corners.iter().enumerate() {
        let b = corners[(i + 1) % corners.len()];
        let face = if b[0] - a[0] > b[1] - a[1] {
            tint
        } else {
            side
        };
        wall(m, a, b, heights, face);
        if i > 0 && i + 1 < corners.len() {
            let tri = |h| [corners[0], a, b].map(|[x, y]| world([x, y, h]));
            let [p, q, r] = tri(hi);
            m.tri(p, q, r, tint);
            if lo > 0.05 {
                let [p, q, r] = tri(lo);
                m.tri(p, r, q, dim);
            }
        }
    }
}

fn shell(m: &mut Mesh, b: &akiba::Building, tint: u32) {
    // A shallow plinth covers the step down from grade to the paving.
    // Elevated floors and viaducts keep their exact clearances.
    let base = if b.base <= akiba::ground(b.footprint[2][1]) + 0.001 {
        b.base - 0.07
    } else {
        b.base
    };
    prism(m, &b.footprint, [base, b.base + b.height], tint);
}

fn cuboid(m: &mut Mesh, a: [f32; 3], b: [f32; 3], tint: u32) {
    let [x, y, z] = std::array::from_fn(|i| a[i].min(b[i]));
    let [u, v, w] = std::array::from_fn(|i| a[i].max(b[i]));
    prism(m, &[[x, y], [u, y], [u, v], [x, v]], [z, w], tint);
}

// Reuse the number plate alphabet. The endpoints are left and right as
// viewed from the street, including on the chamfer of the arcade.
fn sign(m: &mut Mesh, a: [f32; 2], b: [f32; 2], heights: [f32; 2], text: &str, fg: u32, bg: u32) {
    wall(m, a, b, heights, bg);
    let [lo, hi] = heights;
    let [dx, dy] = [b[0] - a[0], b[1] - a[1]];
    let width = dx.hypot(dy);
    let [rx, ry] = [dx / width, dy / width];
    let columns = text.chars().count() as f32 * 4. - 1.;
    let pitch = (0.9 * width / columns).min(0.21 * (hi - lo));
    let rise = (0.15 * (hi - lo)).min(1.5 * pitch);
    let start = m.verts.len();
    crate::hud::label(m, text, [0.; 3], 1., -1., fg);
    for v in &mut m.verts[start..] {
        let along = width * 0.5 + (v.p[0] - columns * 0.5) * pitch;
        let up = (lo + hi) * 0.5 + (v.p[1] + 2.5) * rise;
        v.p = world([
            a[0] + rx * along + ry * 0.018,
            a[1] + ry * along - rx * 0.018,
            up,
        ]);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn plaza_sign_faces_north_with_letters_in_front() {
        let mut mesh = Mesh::default();
        sign(
            &mut mesh,
            [150., 95.],
            [132., 95.],
            [4., 7.],
            "NAMCO",
            0xffffff,
            0,
        );
        let letters = &mesh.verts[6..];
        assert!(!letters.is_empty());
        assert!(letters.iter().all(|v| {
            let [x, y, z] = v.p;
            (132.0..150.0).contains(&x) && (4.0..7.0).contains(&y) && z < -95.
        }));
    }

    #[test]
    fn city_is_finite_static_geometry() {
        let mut mesh = Mesh {
            layer: 1,
            ..Mesh::default()
        };
        city(&mut mesh, akiba::plan());
        assert!(!mesh.verts.is_empty());
        assert_eq!(mesh.verts.len() % 3, 0);
        assert!(
            mesh.verts
                .iter()
                .all(|v| v.layer == 1 && v.p.iter().all(|x| x.is_finite()))
        );
    }
}
