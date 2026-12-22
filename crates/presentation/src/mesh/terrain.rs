//! Conform the static scene to the simulation's continuous terrain once, at bake time.
use super::{Mesh, Vertex};
use simulation::District;

fn lifted(mut v: Vertex) -> Vertex {
    v.p[1] += District::height(v.p[0], v.p[2]);
    v
}

pub(super) fn raise(m: &mut Mesh, start: usize) {
    for v in &mut m.verts[start..] {
        *v = lifted(*v);
    }
}

pub(super) fn drape(m: &mut Mesh, start: usize, tolerance: f32) {
    let flat = m.verts.split_off(start);
    let (faces, remainder) = flat.as_chunks::<3>();
    debug_assert!(remainder.is_empty());
    for &tri in faces {
        let heights = tri.map(|v| District::height(v.p[0], v.p[2]));
        subdivide(m, tri, heights, tolerance, 0);
    }
}

// Split along the edge with the largest deviation from the hill profile.
// Sharing the same edge test on adjacent faces avoids seams and keeps the
// completely flat test track and long straight at their original cost.
fn subdivide(m: &mut Mesh, tri: [Vertex; 3], h: [f32; 3], tol: f32, depth: u8) {
    let mut worst = tol;
    let mut split = None;
    if depth < 14 {
        for i in 0..3 {
            let j = (i + 1) % 3;
            let mut mid = tri[i];
            mid.p = std::array::from_fn(|k| (tri[i].p[k] + tri[j].p[k]) * 0.5);
            let y = District::height(mid.p[0], mid.p[2]);
            let error = (y - (h[i] + h[j]) * 0.5).abs();
            if error > worst {
                // Reproject road tiles after splitting to avoid cumulative
                // rounding errors in the western mountain passes.
                mid.uv = match mid.material {
                    jh_art::ASPHALT => [mid.p[0] / 5., mid.p[2] / 5.],
                    jh_art::GRAVEL => [mid.p[0] / 3., mid.p[2] / 3.],
                    _ => std::array::from_fn(|k| (tri[i].uv[k] + tri[j].uv[k]) * 0.5),
                };
                worst = error;
                split = Some((i, j, mid, y));
            }
        }
    }
    if let Some((i, j, mid, y)) = split {
        let k = (j + 1) % 3;
        subdivide(m, [tri[i], mid, tri[k]], [h[i], y, h[k]], tol, depth + 1);
        subdivide(m, [mid, tri[j], tri[k]], [y, h[j], h[k]], tol, depth + 1);
    } else {
        for (mut v, y) in tri.into_iter().zip(h) {
            v.p[1] += y;
            m.verts.push(v);
        }
    }
}
