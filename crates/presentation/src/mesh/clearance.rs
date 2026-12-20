// SPDX-License-Identifier: GPL-3.0-only
//! Subtract the baker's oriented driving passages from Studio triangles.
//! Each plane emits only its outside piece. The remaining polygon moves on
//! to the next plane, so a face crossing a passage keeps both side walls.
use super::Vertex;
use glam::{Vec2, Vec3};

fn split(a: Vertex, b: Vertex, t: f32) -> Vertex {
    let mix = |x: [f32; 3], y| Vec3::from(x).lerp(Vec3::from(y), t).to_array();
    Vertex {
        p: mix(a.p, b.p),
        color: mix(a.color, b.color),
        uv: Vec2::from(a.uv).lerp(Vec2::from(b.uv), t).to_array(),
        ..a
    }
}

fn carve(input: &[Vertex], out: &mut Vec<Vertex>, cut: [f32; 7]) -> Result<(), &'static str> {
    let [x, y, z, w, h, d, yaw] = cut;
    let center = Vec3::new(x, y, z);
    let (s, c) = yaw.sin_cos();
    let right = Vec3::new(c, 0., s);
    let front = Vec3::new(-s, 0., c);
    let planes = [
        (Vec3::Y, h),
        (Vec3::NEG_Y, h),
        (right, w),
        (-right, w),
        (front, d),
        (-front, d),
    ];
    let mut polygon = Vec::with_capacity(10);
    let mut inside = Vec::with_capacity(10);
    let mut outside = Vec::with_capacity(10);
    'triangle: for face in input.as_chunks::<3>().0 {
        if out.len() > 1_000_000 {
            return Err("Excessive clearance geometry");
        }
        if planes
            .iter()
            .any(|&(n, r)| face.iter().all(|v| n.dot(Vec3::from(v.p) - center) > r))
        {
            out.extend_from_slice(face);
            continue;
        }
        polygon.clear();
        polygon.extend_from_slice(face);
        for (normal, radius) in planes {
            inside.clear();
            outside.clear();
            let distance = |v: Vertex| normal.dot(Vec3::from(v.p) - center) - radius;
            let mut prev = *polygon.last().unwrap();
            let mut a = distance(prev);
            for &cur in &polygon {
                let b = distance(cur);
                if (a > 0.) != (b > 0.) {
                    let hit = split(prev, cur, a / (a - b));
                    inside.push(hit);
                    outside.push(hit);
                }
                if b > 0. {
                    outside.push(cur);
                } else {
                    inside.push(cur);
                }
                prev = cur;
                a = b;
            }
            for i in 2..outside.len() {
                out.extend([outside[0], outside[i - 1], outside[i]]);
            }
            if inside.len() < 3 {
                continue 'triangle;
            }
            std::mem::swap(&mut inside, &mut polygon);
        }
    }
    Ok(())
}

pub(super) fn apply(mut data: Vec<Vertex>, cuts: &[[f32; 7]]) -> Result<Vec<Vertex>, &'static str> {
    let mut scratch = Vec::new();
    let mut budget = 24_000_000usize;
    for &cut in cuts {
        budget = budget
            .checked_sub(data.len())
            .ok_or("Excessive clearance work")?;
        scratch.clear();
        carve(&data, &mut scratch, cut)?;
        std::mem::swap(&mut scratch, &mut data);
    }
    Ok(data)
}

#[cfg(test)]
mod tests {
    use super::*;
    use bytemuck::Zeroable;

    #[test]
    fn crossed_wall_keeps_both_sides_lintel_and_uv() {
        let wall = |x: f32, y: f32| Vertex {
            p: [x, y, 0.],
            uv: [x, y],
            material: 3,
            ..Vertex::zeroed()
        };
        let data = vec![wall(-3., 0.), wall(3., 0.), wall(0., 6.)];
        let clipped = apply(data, &[[0., 0., 0., 1., 3., 2., 0.]]).unwrap();
        assert!(clipped.iter().any(|v| v.p[0] < -1.));
        assert!(clipped.iter().any(|v| v.p[0] > 1.));
        assert!(clipped.iter().any(|v| v.p[1] > 3.));
        let mut area = 0.;
        for tri in clipped.as_chunks::<3>().0 {
            let [a, b, c] = tri.map(|v| {
                assert_eq!(v.material, 3);
                assert_eq!(v.uv, [v.p[0], v.p[1]]);
                Vec2::from(v.uv)
            });
            let mid = (a + b + c) / 3.;
            assert!(mid.x.abs() >= 1. || mid.y >= 3.);
            area += (b - a).perp_dot(c - a) * 0.5;
        }
        assert!((area - 12.).abs() < 1e-4);
    }
}
