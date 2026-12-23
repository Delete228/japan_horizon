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

fn check_clearance(sim: &Simulation, mesh: &Mesh) {
    let deck = contact_plane(sim);
    let (_, body, _) = View::default().matrices(sim, 1.);
    for i in 0..4 {
        let local = wheel_pose(&sim.car, deck, i).inverse() * body;
        // Include the hub cap as well as the tread in the envelope.
        let half_width = mesh
            .verts
            .iter()
            .filter(|v| v.layer == 7 + i as u32)
            .map(|v| v.p[0].abs())
            .fold(0., f32::max);
        for tri in mesh.verts.as_chunks::<3>().0 {
            if !matches!(tri[0].layer, 2 | 3) {
                continue;
            }
            let p = tri.map(|v| local.transform_point3(v.p.into()));
            if p.iter().all(|q| q.x > half_width)
                || p.iter().all(|q| q.x < -half_width)
                || p.iter()
                    .all(|q| q.z.abs() > Car::WHEEL_RADIUS && q.z * p[0].z > 0.)
                || p.iter().all(|q| q.y > Car::WHEEL_RADIUS)
            {
                continue;
            }
            assert!(
                separates_tire(p, half_width),
                "{:?}, wheel {i}, steer {:.3}, roll {:.3}, pitch {:.3} overlaps {:?}",
                sim.setup().base,
                sim.car.steering,
                sim.car.roll,
                sim.car.pitch,
                tri.map(|v| v.p)
            );
        }
    }
}

#[test]
fn swept_tires_clear_shell_triangles() {
    for base in Base::PLAYABLE {
        let mut sim = Simulation::with_setup(base.setup()).unwrap();
        let mut mesh = Mesh::default();
        vehicle(&mut mesh, base, &[]);
        for (distance, roll, pitch) in [(0., 0., 0.), (64., 0.016, 0.008), (176., -0.016, -0.008)] {
            sim.teleport(distance, 0.);
            sim.car.roll += roll;
            sim.car.pitch += pitch;
            for lock in [-1., -0.5, 0., 0.5, 1.] {
                sim.car.steering = lock * 0.57 * sim.setup().steering;
                check_clearance(&sim, &mesh);
            }
        }
    }
}

#[test]
fn wells_allow_peak_suspension_motion_under_load() {
    for base in Base::PLAYABLE {
        let mut sim = Simulation::with_setup(base.setup()).unwrap();
        let mut mesh = Mesh::default();
        vehicle(&mut mesh, base, &[]);
        for (gas, brake, steer) in [(0., 1., 0.), (0.4, 0., 1.), (0., 0.6, -0.65), (1., 0., 0.)] {
            sim.teleport(sim.track.skidpad_distance() - 12., 20.);
            let mut peak = sim.car;
            let compression = |c: Car| c.wheels.iter().map(|w| w.compression).fold(0., f32::max);
            for _ in 0..120 {
                sim.tick(model::Input {
                    gas,
                    brake,
                    steer,
                    ..Default::default()
                });
                if compression(sim.car) > compression(peak) {
                    peak = sim.car;
                }
            }
            assert_eq!(sim.contacts, 0);
            sim.car = peak;
            check_clearance(&sim, &mesh);
        }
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
        let [nose, tail, width, mirrors, height] = match base {
            // Nose and tail offsets, contact width, mirror half-span and peak
            // including aerials and wings. All distances are millimetres.
            Base::B600 => [1963, 2242, 1625, 955, 1335],
            Base::Supercar => [2650, 2246, 2051, 1124, 1116],
            Base::Suv => [2155, 2745, 1875, 1084, 1900],
            Base::Rally => [2092, 2060, 1770, 981, 1664],
            Base::Drift => [2265, 2205, 1936, 1015, 1480],
            Base::Stock => unreachable!(),
        };
        let mm = |v: f32| (1000. * v).round() as i32;
        assert_eq!(
            [-min.z, max.z, max.x, max.y].map(mm),
            [nose, tail, mirrors, height]
        );
        assert_eq!(mm(min.x), -mirrors);
        // Contact follows the bumpers and lower flares, excluding mirror
        // caps, antennas and wing tips. Allow the 3 mm raised door trim.
        let sim = Simulation::with_setup(base.setup()).unwrap();
        let [rear, front, half] = sim.car.body_bounds();
        assert_eq!([mm(-rear), mm(front)], [mm(max.z), mm(-min.z)]);
        assert_eq!(mm(half * 2.), width);
        let overhangs = [
            mm(-min.z - sim.car.hub_offset(0)[1]),
            mm(max.z + sim.car.hub_offset(2)[1]),
        ];
        match base {
            Base::B600 => assert_eq!(overhangs, [835, 970]),
            Base::Suv => assert_eq!(overhangs, [765, 1355]),
            _ => (),
        }
        let low_half = mesh
            .verts
            .iter()
            .filter(|v| matches!(v.layer, 2 | 3) && v.p[1] < 0.65)
            .map(|v| v.p[0].abs())
            .fold(0., f32::max);
        assert!(
            (low_half - half).abs() <= 0.003,
            "{base:?}: contact {half} vs low body {low_half}"
        );
        for i in 0..4 {
            let tire = mesh.verts.iter().filter(|v| v.layer == 7 + i as u32);
            let span = tire.clone().map(|v| v.p[0].abs()).fold(0., f32::max);
            // The center cap extends 5 mm beyond the sidewall.
            assert!((span - 0.005 - 0.5 * sim.setup().tire_width(i)).abs() < 0.00001);
            let wheel = wheel_pose(&sim.car, glam::Mat4::IDENTITY, i);
            let top = tire
                .map(|v| wheel.transform_point3(v.p.into()).y)
                .fold(0., f32::max);
            assert_eq!(mm(top), mm(2. * sim.setup().tire_radius(i)));
        }
        assert!(triangles <= 6000);
        assert!(shell <= 32000);
        assert!(mesh.verts.iter().any(|v| v.layer == 3 && v.p[2] > 1.));
    }
}
