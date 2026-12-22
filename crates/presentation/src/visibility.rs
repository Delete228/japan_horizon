//! Conservative visibility for the immutable, non-indexed world buffer.
//! Preserve triangle order and coalesce adjacent draws without allocating.
use super::Vertex;
use glam::{Mat4, Vec3, Vec4};
use std::ops::Range;

const BATCH_TRIANGLES: usize = 384;

#[derive(Clone, Copy, PartialEq)]
pub(crate) enum Detail {
    Full,
    Trim,
    Shell,
    Roadside,
}

impl Detail {
    fn visible(self, d2: f32) -> bool {
        const NEAR: f32 = 215. * 215.;
        const MID: f32 = 780. * 780.;
        match self {
            Self::Full => d2 < NEAR,
            Self::Trim => (NEAR..MID).contains(&d2),
            Self::Shell => d2 >= NEAR,
            Self::Roadside => d2 < 1100. * 1100.,
        }
    }
}

pub(crate) struct Level {
    pub vertices: Range<u32>,
    pub centre: [f32; 2],
    pub detail: Detail,
}

struct Batch {
    level: Option<([f32; 2], Detail)>,
    vertices: Range<u32>,
    // Homogeneous AABB center and half-size. A zero half-size is a point.
    bounds: Option<(Vec4, Vec4)>,
}

pub(super) struct Visibility {
    batches: Vec<Batch>,
}

impl Visibility {
    pub(super) fn new(vertices: &[Vertex]) -> Self {
        let (triangles, tail) = vertices.as_chunks::<3>();
        assert!(tail.is_empty() && u32::try_from(vertices.len()).is_ok());
        let mut batches = Vec::with_capacity(triangles.len().div_ceil(BATCH_TRIANGLES));
        let mut start = 0;
        // Only layer 1 is fixed in world space. The clip-space gradient
        // and eye-relative mountains may recur between pieces of terrain.
        let fixed = |t: &[Vertex; 3]| t.iter().all(|v| v.layer == 1);
        for section in triangles.chunk_by(|a, b| fixed(a) == fixed(b)) {
            for chunk in section.chunks(BATCH_TRIANGLES) {
                let end = start + chunk.len() as u32 * 3;
                let bounds = fixed(&chunk[0]).then(|| {
                    let mut min = Vec3::splat(f32::INFINITY);
                    let mut max = Vec3::splat(f32::NEG_INFINITY);
                    for vertex in chunk.as_flattened() {
                        let p = Vec3::from(vertex.p);
                        min = min.min(p);
                        max = max.max(p);
                    }
                    (
                        ((min + max) * 0.5).extend(1.),
                        ((max - min) * 0.5).extend(0.),
                    )
                });
                batches.push(Batch {
                    level: None,
                    vertices: start..end,
                    bounds,
                });
                start = end;
            }
        }
        Self { batches }
    }

    pub(super) fn compile(world: &[Vertex], levels: &[Level]) -> Self {
        let mut cursor = levels
            .first()
            .map_or(world.len(), |l| l.vertices.start as usize);
        let mut result = Self::new(&world[..cursor]);
        for level in levels {
            assert_eq!(cursor, level.vertices.start as usize);
            let vertices = &world[cursor..level.vertices.end as usize];
            let (mut lo, mut hi) = (Vec3::splat(f32::INFINITY), Vec3::splat(f32::NEG_INFINITY));
            for v in vertices {
                let p = Vec3::from(v.p);
                lo = lo.min(p);
                hi = hi.max(p);
            }
            result.batches.push(Batch {
                level: Some((level.centre, level.detail)),
                vertices: level.vertices.clone(),
                bounds: Some((((lo + hi) * 0.5).extend(1.), ((hi - lo) * 0.5).extend(0.))),
            });
            cursor = level.vertices.end as usize;
        }
        assert_eq!(cursor, world.len());
        result
    }

    pub(super) fn visible(&self, vp: Mat4, eye: Vec3) -> impl Iterator<Item = Range<u32>> + '_ {
        // In wgpu clip space -w <= x,y <= w and 0 <= z <= w.
        let [x, y, z, w] = vp.transpose().to_cols_array_2d().map(Vec4::from);
        let planes = [w + x, w - x, w + y, w - y, z, w - z].map(|p| (p, p.abs()));
        let mut spans = self
            .batches
            .iter()
            .filter_map(move |batch| {
                if let Some(([x, z], detail)) = batch.level {
                    let d2 = if detail == Detail::Roadside
                        && let Some((_, radius)) = batch.bounds
                    {
                        ((x - eye.x).abs() - radius.x).max(0.).powi(2)
                            + ((z - eye.z).abs() - radius.z).max(0.).powi(2)
                    } else {
                        (x - eye.x).powi(2) + (z - eye.z).powi(2)
                    };
                    if !detail.visible(d2) {
                        return None;
                    }
                }
                if let Some((center, extent)) = batch.bounds {
                    // Reject only when even the farthest corner along a plane
                    // normal is outside. Allow for float rounding at km scales.
                    if planes
                        .iter()
                        .any(|(n, abs)| n.dot(center) + abs.dot(extent) < -0.001)
                    {
                        return None;
                    }
                }
                Some(batch.vertices.clone())
            })
            .peekable();
        std::iter::from_fn(move || {
            let mut run = spans.next()?;
            while let Some(next) = spans.next_if(|next| next.start == run.end) {
                run.end = next.end;
            }
            Some(run)
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn triangle(p: [f32; 3], layer: u32) -> [Vertex; 3] {
        [Vertex {
            p,
            layer,
            color: [0.; 3],
            uv: [0.; 2],
            material: 0,
        }; 3]
    }

    #[test]
    fn clip_volume_uses_zero_to_one_depth_and_keeps_straddling_triangles() {
        let shown = |tri: [Vertex; 3]| {
            Visibility::new(&tri)
                .visible(Mat4::IDENTITY, Vec3::ZERO)
                .next()
                .is_some()
        };
        for p in [
            [0., 0., -0.2],
            [0., 0., 1.1],
            [-1.1, 0., 0.5],
            [1.1, 0., 0.5],
            [0., 1.1, 0.5],
            [0., -1.1, 0.5],
        ] {
            assert!(!shown(triangle(p, 1)));
        }
        assert!(shown(triangle([1., -1., 0.], 1)));
        assert!(shown(triangle([-1., 1., 1.], 1)));
        let mut crossing = triangle([0., 0., -1.], 1);
        crossing[0].p = [0., 2., 0.5];
        crossing[1].p = [0., -2., 0.5];
        assert!(shown(crossing));
        assert!(
            Visibility::new(&[])
                .visible(Mat4::IDENTITY, Vec3::ZERO)
                .next()
                .is_none()
        );
    }

    #[test]
    fn middle_and_far_views_share_one_shell_across_thresholds() {
        let world = triangle([0., 0., 0.5], 1).repeat(3);
        let levels: [Level; 3] = std::array::from_fn(|i| Level {
            vertices: (3 * i) as u32..(3 * i + 3) as u32,
            centre: [0.; 2],
            detail: [Detail::Full, Detail::Trim, Detail::Shell][i],
        });
        let v = Visibility::compile(&world, &levels);
        for (d, span) in [
            (0., 0..3),
            (214., 0..3),
            (215., 3..9),
            (779., 3..9),
            (780., 6..9),
            (7300., 6..9),
        ] {
            assert!(
                v.visible(Mat4::IDENTITY, Vec3::X * d)
                    .eq(std::iter::once(span))
            );
        }
    }

    #[test]
    fn moving_camera_keeps_sky_and_merges_adjacent_visible_ranges() {
        let vp = Mat4::perspective_rh(1., 1., 0.16, 100.)
            * Mat4::look_to_rh(Vec3::X * 100., Vec3::X, Vec3::Y);
        let mut scene = Vec::new();
        scene.extend(triangle([0.; 3], 0));
        scene.extend(triangle([101., 0., 0.], 1).repeat(BATCH_TRIANGLES + 1));
        scene.extend(triangle([0.; 3], 4));
        let cut = scene.len() as u32;
        scene.extend(triangle([90., 0., 0.], 1));
        scene.extend(triangle([0.; 3], 4));
        scene.extend(triangle([250., 0., 0.], 1));
        let ranges: Vec<_> = Visibility::new(&scene).visible(vp, Vec3::ZERO).collect();
        assert_eq!(ranges, [0..cut, cut + 3..cut + 6]);
    }

    #[test]
    fn every_discarded_world_triangle_is_fully_outside_a_clip_plane() {
        let sim = simulation::Simulation::default();
        let (mesh, split, _) = super::super::mesh::build(&sim.track);
        let world = &mesh.verts[..split as usize];
        let visibility = Visibility::new(world);
        for (x, dx) in [
            (0., 1.),
            (-500., -1.),
            (-500., 1.),
            (-1800., -1.),
            (-1800., 1.),
        ] {
            let vp = crate::camera::reversed_perspective(1., 16. / 9.)
                * Mat4::look_to_rh(Vec3::new(x, 4., 0.), Vec3::X * dx, Vec3::Y);
            let spans: Vec<_> = visibility.visible(vp, Vec3::ZERO).collect();
            let count: usize = spans.iter().map(|s| s.len()).sum();
            println!(
                "eye {x} dir {dx}: batches {}, draws {}, triangles {}/{}",
                visibility.batches.len(),
                spans.len(),
                count / 3,
                world.len() / 3
            );
            assert!(count < world.len());
            assert!(spans.windows(2).all(|pair| pair[0].end < pair[1].start));
            let mut cursor = 0;
            for span in spans.into_iter().chain(std::iter::once(split..split)) {
                assert!(span.start % 3 == 0 && span.end % 3 == 0 && span.end <= split);
                // Independently transform every rejected triangle as in the vertex shader.
                let rejected = &world[cursor as usize..span.start as usize];
                for triangle in rejected.as_chunks::<3>().0 {
                    let clip = triangle.map(|v| {
                        assert_eq!(v.layer, 1);
                        vp * Vec3::from(v.p).extend(1.)
                    });
                    assert!(
                        clip.iter().all(|p| p.x < -p.w)
                            || clip.iter().all(|p| p.x > p.w)
                            || clip.iter().all(|p| p.y < -p.w)
                            || clip.iter().all(|p| p.y > p.w)
                            || clip.iter().all(|p| p.z < 0.)
                            || clip.iter().all(|p| p.z > p.w)
                    );
                }
                cursor = span.end;
            }
        }
    }
}
