//! Texture coordinates are baked once in metres, before terrain draping and
//! plot rotation. No changes to the shared simulation or collision surfaces.
use super::{Mesh, Point};
use crate::CLAMP;
use glam::Vec3;

impl Mesh {
    /// Apply a repeating material to unwrapped triangles since `start`.
    /// XZ projection on roads gives all road strips, caps and bends identical
    /// texels at shared positions. Vertical faces in a building use local XY
    /// or ZY, keeping horizontal courses level even on a steep plot.
    pub(super) fn tile(&mut self, start: usize, material: u32, metres: f32) {
        let (faces, tail) = self.verts[start..].as_chunks_mut::<3>();
        debug_assert!(tail.is_empty());
        for face in faces {
            let [a, b, c] = face.each_ref().map(|v| Vec3::from(v.p));
            let n = (b - a).cross(c - a).abs();
            let (u, v) = if n.y >= n.x.max(n.z) {
                (Vec3::X, Vec3::Z)
            } else if n.x > n.z {
                (Vec3::Z, Vec3::NEG_Y)
            } else {
                (Vec3::X, Vec3::NEG_Y)
            };
            for point in face {
                let p = Vec3::from(point.p);
                point.material = material;
                point.uv = [p.dot(u) / metres, p.dot(v) / metres];
            }
        }
    }

    pub(super) fn tiled_block(
        &mut self,
        centre: Point,
        size: Point,
        tint: u32,
        material: u32,
        metres: f32,
    ) {
        let start = self.verts.len();
        self.block(centre, size, tint);
        self.tile(start, material, metres);
    }

    pub(super) fn tiled_quad(&mut self, points: [Point; 4], tint: u32, material: u32, metres: f32) {
        let start = self.verts.len();
        self.quad(points, tint);
        self.tile(start, material, metres);
    }

    /// One complete rectangular image viewed from the outside of the wall.
    /// The two span vectors are half-width to the right and half-height up.
    pub(super) fn decal(&mut self, centre: Vec3, right: Vec3, up: Vec3, material: u32, tint: u32) {
        let positions = [
            centre - right - up,
            centre + right - up,
            centre + right + up,
            centre - right + up,
        ]
        .map(|v| v.to_array());
        let uv = [[0., 1.], [1., 1.], [1., 0.], [0., 0.]];
        self.uv_quad(positions, uv, material | CLAMP, tint);
    }

    pub(super) fn uv_quad(
        &mut self,
        positions: [Point; 4],
        uv: [[f32; 2]; 4],
        material: u32,
        tint: u32,
    ) {
        for i in [0, 1, 2, 0, 2, 3] {
            self.verts.push(super::Vertex {
                p: positions[i],
                color: super::color(tint),
                layer: self.layer,
                uv: uv[i],
                material,
            });
        }
    }
}

#[test]
fn decals_are_upright_and_readable_on_both_sides_of_a_shop() {
    for normal in [Vec3::X, Vec3::NEG_X, Vec3::Z, Vec3::NEG_Z] {
        let right = Vec3::Y.cross(normal);
        let mut mesh = Mesh::default();
        mesh.decal(
            Vec3::ZERO,
            right * 2.,
            Vec3::Y * 0.5,
            jh_art::OLD_SIGN,
            0xffffff,
        );
        for v in &mesh.verts {
            let p = Vec3::from(v.p);
            assert_eq!(v.uv, [p.dot(right) / 4. + 0.5, 0.5 - p.y]);
            assert_eq!(v.material, jh_art::OLD_SIGN | CLAMP);
        }
    }
}
