use super::{District, Mesh, Simulation, Vec3};

// Follow the next stretch, including the correct deck at an overpass.
// Blend neighboring tangents at corners and warn before the apex.
pub(super) fn guidance(mesh: &mut Mesh, sim: &Simulation) {
    let line = &sim.atlas.route;
    if line.len() < 2 {
        return;
    }
    let sample = |i: usize| Vec3::from(line[i.min(line.len() - 1)]);
    let mut last = sample(0);
    for i in 1..line.len().min(75) {
        let p = sample(i);
        if p.distance_squared(last) < 22. && i + 1 != line.len() {
            continue;
        }
        let tangent = (sample(i + 1) - sample(i.saturating_sub(1))).normalize_or_zero();
        let side = tangent.cross(Vec3::Y).normalize_or_zero();
        if side == Vec3::ZERO {
            continue;
        }
        let look = (sim.car.speed.abs() * 0.34 + 3.) as usize;
        let next = (sample(i + look + 2) - sample(i + look)).normalize_or(tangent);
        let turn = next.dot(tangent);
        let color = if turn < 0.68 && sim.car.speed.abs() > 12. {
            0xff5329
        } else if turn < 0.91 {
            0xffbe35
        } else {
            0x35f5e4
        };
        // Short arrows remain visible on crowned bridges and sloping roads.
        let base = p + Vec3::Y * 0.12;
        for s in [-1., 1.] {
            let wing = side * s * 0.84;
            mesh.quad(
                [
                    base + tangent * 0.68,
                    base + wing - tangent * 0.15,
                    base + wing - tangent * 0.64,
                    base + tangent * 0.19,
                ]
                .map(|v| v.to_array()),
                color,
            );
        }
        last = p;
    }
}

// Two independent consists. Clip the cars in the covered sections at each
// end so no carriage pops into existence outside the portals.
pub(super) fn trains(m: &mut Mesh, sim: &Simulation) {
    let rail = District::RAIL_X;
    if (sim.car.x - rail).abs() > 550. || !(-1850. ..-195.).contains(&sim.car.z) {
        return;
    }
    for (dir, tint, phase) in [(-1., 0x89bb40, 390.), (1., 0xf18c34, 980.)] {
        let x = rail + dir * 2.76;
        let distance = (sim.ticks % 9600) as f32 * 0.15;
        for i in 0..8 {
            let z = -926. + dir * ((phase + distance).rem_euclid(1440.) - 720. - i as f32 * 19.);
            let (lo, hi) = ((z - 9.3).max(-1500.), (z + 9.3).min(-352.));
            if hi <= lo || (z - sim.car.z).abs() > 660. {
                continue;
            }
            let centre = (lo + hi) * 0.5;
            for (h, w, height, color) in [
                (10.5, 2.5, 0.92, 0x34404b),
                (12.2, 3., 3.25, 0xd9e1e4),
                (12.63, 3.08, 1.32, 0x283b51),
                (11.52, 3.16, 0.48, tint),
                (13.94, 2.6, 0.26, 0x788492),
            ] {
                m.block([x, h, centre], [w, height, hi - lo], color);
            }
            for k in -4..=4 {
                let at = z + 2. * k as f32;
                if at > lo && at < hi {
                    m.block(
                        [x, 12.6, at],
                        [3.16, 1.4, if k % 3 == 0 { 0.56 } else { 0.16 }],
                        0xc3ced3,
                    );
                }
            }
            if i == 0 {
                for side in [-1., 1.] {
                    m.block(
                        [x + side, 11.2, centre + dir * (hi - lo) * 0.5],
                        [0.42, 0.23, 0.12],
                        0xfff4b5,
                    );
                }
            }
        }
    }
}

pub(super) fn scenery(m: &mut Mesh, sim: &Simulation) {
    let driver = &sim.car;
    for (i, (prop, impact)) in sim
        .track
        .district
        .props
        .iter()
        .zip(&sim.impacts)
        .enumerate()
    {
        let [x, z] = prop.centre;
        let tree = prop.half == [0.; 2];
        let d2 = (driver.x - x).powi(2) + (driver.z - z).powi(2);
        if d2 > if tree { 420. * 420. } else { 210. * 210. } {
            continue;
        }
        let age = impact.tick.map_or(0., |t| {
            sim.ticks.saturating_sub(t) as f32 * model::STEP as f32
        });
        if age >= 2. {
            continue;
        }
        let direction = Vec3::new(impact.direction[0], 0., impact.direction[1]);
        let t = (age / 0.64).min(1.);
        let (s, c) = (t * t * std::f32::consts::FRAC_PI_2).sin_cos();
        let mut base = Vec3::new(x, District::height(x, z) - 0.09, z);
        let up = Vec3::Y * c + direction * s;
        base += direction * t * 1.7 - Vec3::Y * (age - 1.5).max(0.) * 5.;
        if tree {
            let h = 4. + (i % 9) as f32 * 0.58;
            let (light, dark) = match i % 7 {
                0 => (0xf19995, 0xc46267),
                1 | 2 => (0x99b556, 0x587d35),
                3 => (0x567f53, 0x375742),
                _ => (0x55876d, 0x2c5957),
            };
            let axis = up.cross(Vec3::Z).try_normalize().unwrap_or(Vec3::X);
            let across = axis.cross(up);
            for r in [axis, across] {
                let arm = r * 0.18;
                let top = base + up * h * 0.62;
                m.quad(
                    [base + arm, base - arm, top - arm, top + arm].map(|v| v.to_array()),
                    0x654438,
                );
            }
            let crown = base + up * h * 0.58;
            let ring = |k: usize| {
                let (s, c) = (k as f32 * std::f32::consts::TAU / 6.).sin_cos();
                (crown + (axis * c + across * s) * h * 0.32).to_array()
            };
            for j in 0..6 {
                m.tri(
                    ring(j),
                    ring(j + 1),
                    (base + up * h).to_array(),
                    if j % 2 == 0 { light } else { dark },
                );
                m.tri(
                    ring(j),
                    ring(j + 1),
                    (base + up * h * 0.36).to_array(),
                    dark,
                );
            }
        } else {
            let [dx, dz] = prop.half;
            let span = Vec3::new(
                dx,
                0.5 * (District::height(x + dx, z + dz) - District::height(x - dx, z - dz)),
                dz,
            );
            let lift = (t * (1. - t) * 3.5) * Vec3::Y;
            for (low, high, color) in [(0.51, 0.72, 0x9da8ab), (0.72, 0.91, 0xfaf2e3)] {
                let a = base + up * low + lift;
                let b = base + up * high + lift;
                m.quad(
                    [a - span, a + span, b + span, b - span].map(|v| v.to_array()),
                    color,
                );
            }
            let w = span.normalize() * 0.10;
            m.quad(
                [base - w, base + w, base + w + up, base - w + up].map(|v| v.to_array()),
                0x65697d,
            );
            m.block(
                (base + up * 0.96 + lift).to_array(),
                [0.2, 0.15, 0.2],
                0xf9a636,
            );
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use simulation::RoadKind;
    #[test]
    fn guidance_follows_grades_and_expired_debris_does_not_draw() {
        let mut s = Simulation::default();
        s.travel(RoadKind::Harbor, 0.);
        s.navigate(Some([-610., -2600.]));
        let mut m = Mesh::default();
        guidance(&mut m, &s);
        assert!(m.verts.len() > 180);
        for v in &m.verts {
            let [x, y, z] = v.p;
            assert!((y - District::height(x, z)).abs() < 0.24);
        }
        s.travel(RoadKind::Fields, 0.);
        m.verts.clear();
        scenery(&mut m, &s);
        assert!(!m.verts.is_empty());
        for state in &mut s.impacts {
            state.tick = Some(0);
        }
        s.ticks = 240;
        m.verts.clear();
        scenery(&mut m, &s);
        assert!(m.verts.is_empty());
    }
}
