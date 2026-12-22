// SPDX-License-Identifier: GPL-3.0-only
//! Triangles shared by the transport compiler and simulation.

use super::{City, Mesh};
use glam::{Vec2, Vec3};
use simulation::{MapTriangle, Terrain};

/// The baker partitions each wet terrain triangle into water and clipped
/// bank faces. Its water fragments lie in exactly one half-cell. The
/// centroid stays inside that half even on a shared diagonal.
pub(super) fn water_mask(t: &Terrain, faces: &[MapTriangle]) -> Vec<u8> {
    let mut mask = vec![0; t.heights.len()];
    for face in faces.iter().filter(|face| face.kind == 6) {
        let center = |axis: usize, origin: f32| {
            face.points
                .iter()
                .map(|p| f64::from(p[axis]) - f64::from(origin))
                .sum::<f64>()
                / (3. * f64::from(t.step))
        };
        let u = center(0, t.x);
        let v = center(2, t.z);
        if (0.0..(t.cols - 1) as f64).contains(&u) && (0.0..(t.rows - 1) as f64).contains(&v) {
            let index = v as usize * t.cols + u as usize;
            mask[index] |= if u.fract() + v.fract() <= 1. { 1 } else { 2 };
        }
    }
    mask
}

pub(super) fn bounds(face: &MapTriangle) -> (Vec2, f32) {
    let [a, b, c] = face.points.map(|[x, _, z]| Vec2::new(x, z));
    let lo = a.min(b).min(c);
    let hi = a.max(b).max(c);
    ((lo + hi) * 0.5, lo.distance(hi) * 0.5)
}

// Paint and individual rails can disappear at distance. The track bed,
// sidewalks and every paved surface remain in the structural mesh.
pub(super) fn fine(kind: u32) -> bool {
    matches!(kind, 5 | 11 | 12 | 19)
}

pub(super) fn occluder(kind: u32) -> bool {
    matches!(kind, 1 | 4 | 7 | 8 | 13 | 15..=17)
}

pub(super) fn draw(mesh: &mut Mesh, face: &MapTriangle) {
    use jh_art::{ASPHALT, CONCRETE, GLASS, GRASS, GRAVEL, METAL, SIDEWALK};
    let (tint, material, meters) = match face.kind {
        0 | 1 => (0x585d71, ASPHALT, 4.),
        2 => (0x404355, ASPHALT, 4.),
        3 => (0xd2b490, GRAVEL, 4.),
        4 => (0x826d66, GRAVEL, 4.),
        5 => (0xc2bfc4, METAL, 2.),
        6 => (0x63a3b5, GLASS, 5.),
        7 => (0xb0acaa, CONCRETE, 3.),
        8 => (0x55556a, CONCRETE, 3.),
        9 => (0xd5cfc6, CONCRETE, 2.),
        10 => (0xb3afa9, SIDEWALK, 3.),
        11 => (0xe2e3d9, 0, 1.),
        12 => (0xf0a440, 0, 1.),
        13 => (0xd0d3d5, METAL, 2.),
        14 => (0xa5ab72, GRASS, 4.),
        15 => (0x918e91, CONCRETE, 3.),
        16 => (0x666570, CONCRETE, 3.),
        17 => (0xc1bcaf, CONCRETE, 3.),
        18 => (0x9d998c, CONCRETE, 3.),
        19 => (0x3b3843, METAL, 2.),
        _ => unreachable!("validated map triangle"),
    };
    // The scene pipeline draws both sides. Preserve the exact vertices and
    // winding, including banked roads, openings and the underside of a deck.
    let [a, b, c] = face.points;
    let start = mesh.verts.len();
    mesh.tri(a, b, c, tint);
    if material != 0 {
        mesh.tile(start, material, meters);
    }
}

impl City {
    /// Lower a high chase camera under a roof before bringing it closer.
    /// Recheck the lowered path for walls and other overhead obstructions.
    pub(crate) fn camera_boom(&self, pivot: Vec3, mut motion: Vec3) -> Vec3 {
        if self.map.triangles.is_empty() {
            return motion;
        }
        let (reach, roof) = self.sweep(pivot, motion);
        if roof && motion.y > 0.5 {
            motion.y = (motion.y * reach - 0.05).max(0.5);
            motion * self.sweep(pivot, motion).0
        } else {
            motion * reach
        }
    }

    /// Query the resident CPU shapes, independent of GPU visibility and LOD.
    /// Raise the end of the test ray for ceilings. Pulling a nearly horizontal
    /// boom forward alone leaves the near clip plane inside the ceiling.
    fn sweep(&self, pivot: Vec3, motion: Vec3) -> (f32, bool) {
        let mut reach = f32::INFINITY;
        let mut roof = false;
        let raised = motion + Vec3::Y * 0.25;
        let eye = pivot + motion;
        let horizontal = Vec2::new(pivot.x, pivot.z);
        let radius = Vec2::new(motion.x, motion.z).length();
        let lo = pivot.min(eye);
        let hi = pivot.max(pivot + raised);
        for chunk in &self.chunks {
            if chunk.occluders.is_empty()
                || horizontal.distance_squared(chunk.center) > (chunk.radius + radius).powi(2)
            {
                continue;
            }
            for &i in &chunk.occluders {
                let [a, b, c] = self.map.triangles[i as usize].points.map(Vec3::from);
                if a.max(b).max(c).cmplt(lo).any() || a.min(b).min(c).cmpgt(hi).any() {
                    continue;
                }
                let normal = (b - a).cross(c - a);
                let overhead = normal.y * normal.y > 0.6 * normal.length_squared()
                    && normal.y * normal.dot(raised) > 0.;
                let ray = if overhead { raised } else { motion };
                if let Some(hit) = intersection(pivot, ray, a, b, c)
                    && hit < reach
                {
                    reach = hit;
                    roof = overhead;
                }
            }
        }
        if reach <= 1. {
            // Leave room for the near clip plane. A minimum boom length keeps
            // turn input and the direction to the car defined against a wall.
            ((reach - 0.3 / motion.length()).max(0.12), roof)
        } else {
            (1., false)
        }
    }
}

/// Two-sided segment/triangle intersection, including a shared diagonal.
fn intersection(origin: Vec3, motion: Vec3, a: Vec3, b: Vec3, c: Vec3) -> Option<f32> {
    let e1 = b - a;
    let e2 = c - a;
    let h = motion.cross(e2);
    let det = e1.dot(h);
    if det.abs() < 1e-7 {
        return None;
    }
    let s = origin - a;
    let q = s.cross(e1);
    let u = s.dot(h) / det;
    let v = motion.dot(q) / det;
    let t = e2.dot(q) / det;
    (u >= -1e-5 && v >= -1e-5 && u + v <= 1.00001 && (0.0..=1.0).contains(&t)).then_some(t)
}
