use super::*;
use crate::{View, contact_plane, wheel_pose};
use glam::Vec3Swizzles;
use simulation::Simulation;

// Clip a shell triangle to the tire sidewalls in hub-local space. The convex
// projection must be separable from the swept disk by a corner or edge normal.
// This also catches panels which cross the tread with all three vertices clear.
fn separates_tire(tri: [Vec3; 3], half_width: f32) -> bool {
    let mut polygon = tri.to_vec();
    for s in [-1., 1.] {
        if polygon.is_empty() {
            return true;
        }
        let mut p = polygon.clone();
        polygon.clear();
        p.push(p[0]);
        for pair in p.windows(2) {
            let [a, b] = [pair[0], pair[1]];
            let inside = |v: Vec3| s * v.x <= half_width;
            if inside(a) {
                polygon.push(a);
            }
            if inside(a) != inside(b) {
                polygon.push(a.lerp(b, (s * half_width - a.x) / (b.x - a.x)));
            }
        }
    }
    if polygon.is_empty() {
        return true;
    }
    let radius = Car::WHEEL_RADIUS;
    let mut prev = polygon.last().unwrap().yz();
    for p in &polygon {
        let a = p.yz();
        for axis in [a, (a - prev).perp()] {
            let extent = axis.length() * radius;
            if polygon.iter().all(|v| v.yz().dot(axis) > extent)
                || polygon.iter().all(|v| v.yz().dot(axis) < -extent)
            {
                return true;
            }
        }
        prev = a;
    }
    false
}

#[test]
fn swept_tires_clear_shell_triangles() {
    for base in Base::PLAYABLE {
        let mut sim = Simulation::with_setup(base.setup()).unwrap();
        let mut mesh = Mesh::default();
        vehicle(&mut mesh, base, &[]);
        let half_width = mesh
            .verts
            .iter()
            .filter(|v| v.layer == 7)
            .map(|v| v.p[0].abs())
            .fold(0., f32::max);
        let mut hits = 0;
        for (distance, roll, pitch) in [(0., 0., 0.), (64., 0.016, 0.008), (176., -0.016, -0.008)] {
            sim.teleport(distance, 0.);
            sim.car.roll += roll;
            sim.car.pitch += pitch;
            let deck = contact_plane(&sim);
            let (_, body, _) = View::default().matrices(&sim, 1.);
            for lock in [-1., -0.5, 0., 0.5, 1.] {
                sim.car.steering = lock * 0.57 * sim.setup().steering;
                for i in 0..4 {
                    let local = wheel_pose(&sim.car, deck, i).inverse() * body;
                    for tri in mesh.verts.as_chunks::<3>().0 {
                        if !matches!(tri[0].layer, 2 | 3) {
                            continue;
                        }
                        let p = tri.map(|v| local.transform_point3(v.p.into()));
                        if p.iter().all(|q| q.x > half_width)
                            || p.iter().all(|q| q.x < -half_width)
                            || p.iter().all(|q| q.z.abs() > 0.34 && q.z * p[0].z > 0.)
                            || p.iter().all(|q| q.y > 0.34)
                        {
                            continue;
                        }
                        if !separates_tire(p, half_width) {
                            if hits < 3 {
                                eprintln!(
                                    "{base:?} axle {i} lock {lock} at {distance}: {:?}",
                                    tri.map(|v| v.p)
                                );
                            }
                            hits += 1;
                        }
                    }
                }
            }
        }
        assert_eq!(hits, 0, "{base:?}");
    }
}

#[test]
fn measure_factory_shells() {
    for base in Base::PLAYABLE {
        let mut mesh = Mesh::default();
        vehicle(&mut mesh, base, &[]);
        let mut min = Vec3::splat(f32::INFINITY);
        let mut max = -min;
        for v in &mesh.verts {
            if matches!(v.layer, 2 | 3) {
                min = min.min(v.p.into());
                max = max.max(v.p.into());
            }
        }
        let triangles = mesh.verts.len() / 3;
        let bytes = size_of_val(mesh.verts.as_slice());
        let shell = mesh
            .verts
            .iter()
            .filter(|v| matches!(v.layer, 2 | 3))
            .count()
            / 3;
        eprintln!(
            "{base:?}: {min:?} {max:?} {shell} shell / {triangles} total triangles / {bytes} B"
        );
        let expected = match base {
            // Nose and tail offsets, half width at the mirrors and peak
            // including aerials and wings. All distances are millimetres.
            Base::B600 => [2060, 2145, 955, 1335],
            Base::Supercar => [2650, 2246, 1124, 1116],
            Base::Suv => [2330, 2570, 1084, 1900],
            Base::Rally => [2092, 2060, 981, 1664],
            Base::Drift => [2265, 2205, 1015, 1480],
            Base::Stock => unreachable!(),
        };
        let mm = |v: f32| (1000. * v).round() as i32;
        assert_eq!([-min.z, max.z, max.x, max.y].map(mm), expected);
        assert_eq!(mm(min.x), -expected[2]);
        assert!(triangles <= 6000);
        assert!(shell <= 32000);
        assert!(mesh.verts.iter().any(|v| v.layer == 3 && v.p[2] > 1.));
    }
}
