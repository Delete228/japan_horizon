//! Street-level landmarks along the station-to-quay drive.
use super::{CREAM, DARK, District, Mesh, Vec3, lettering, quad, zebra};

pub(super) fn build(m: &mut Mesh, d: &District) {
    // The narrow yellow line turns toward the station exit where the two
    // boarding islands end. Leave breaks at crossings and side streets.
    for s in [-1., 1.] {
        let x = -610. + 8.55 * s;
        for j in 0..165 {
            let z = -450. - 2. * j as f32;
            if d.clearance(x, z) < 0.55 || (z + 660.).abs() < 11. {
                continue;
            }
            let at = Vec3::new(x, 0.122, z);
            quad(m, at, Vec3::Z, Vec3::X * 0.16, 0xe9b939);
            if j % 5 == 1 && (z + 578.).abs() > 19. {
                // Black curb bollards with a narrow reflective collar.
                let p = at - Vec3::X * s * 0.62;
                if d.clearance(p.x, p.z) < 0.2 {
                    continue;
                }
                m.block([p.x, 0.44, z], [0.13, 0.91, 0.13], 0x364055);
                m.block([p.x, 0.75, z], [0.14, 0.09, 0.14], 0xffb943);
            }
        }
        for (z, r) in [(-660., 7.6), (-526., 7.6)] {
            zebra(m, Vec3::new(-610., 0., z + s * 8.), Vec3::Z * s, r);
        }
        // White direction arrows before the crosswalk and the five-way fork.
        for z in [-638., -803., -879.] {
            let forward = if z < -840. { Vec3::Z } else { -Vec3::Z };
            let p = Vec3::new(-610. + s * 5.45, 0.044, z);
            quad(m, p, Vec3::X * 0.155, forward * 1.7, CREAM);
            m.tri(
                (p + forward * 3.4).to_array(),
                (p + forward * 1.22 + Vec3::X * 0.76).to_array(),
                (p + forward * 1.22 - Vec3::X * 0.76).to_array(),
                CREAM,
            );
        }
    }
    for (z, left, right) in [(-705., "TEMPLE", "BAY"), (-468., "AKIBA", "STN")] {
        for s in [-1., 1.] {
            let x = -610. + 8.5 * s;
            if d.clearance(x, z) > 0.3 {
                m.block([x, 3.75, z], [0.21, 7.7, 0.21], 0x535c68);
            }
            let p = Vec3::new(-610. + s * 3.53, 7.1, z);
            m.block(p.to_array(), [6.72, 2.31, 0.27], 0xdce1d4);
            m.block(
                (p + Vec3::Z * 0.16).to_array(),
                [6.56, 2.15, 0.08],
                0x165089,
            );
            lettering(
                m,
                p + Vec3::Y * 0.34 + Vec3::Z * 0.22,
                Vec3::X,
                if s < 0. { left } else { right },
                0.17,
                CREAM,
            );
            let at = p + Vec3::Z * 0.23 - Vec3::Y * 0.50;
            let axis = if s < 0. {
                (Vec3::Y - Vec3::X).normalize()
            } else {
                Vec3::Y
            };
            let u = axis.cross(Vec3::Z);
            quad(m, at, axis * 0.33, u * 0.066, CREAM);
            m.tri(
                (at + axis * 0.48).to_array(),
                (at + axis * 0.08 + u * 0.26).to_array(),
                (at + axis * 0.08 - u * 0.26).to_array(),
                CREAM,
            );
        }
        for h in [6.5, 7.6] {
            m.block([-610., h, z - 0.25], [17.3, 0.18, 0.28], 0x404b5e);
        }
    }
    // Hachiko-side plaza. The island forms a quiet edge to the scramble
    // and a lower silhouette between the two billboard buildings.
    let [x, z, _, _] = District::PLAZA;
    let at = Vec3::new(x, 0., z);
    m.block([at.x, 0.22, at.z], [6.8, 0.56, 6.8], 0x706369);
    m.block([at.x, 1., at.z], [2.1, 1.2, 2.1], 0x988678);
    let bronze = 0x42655b;
    for (offset, size) in [
        ([0., 2.15, 0.], [0.85, 1.13, 1.42]),
        ([0., 2.9, -0.42], [0.71, 0.99, 0.74]),
        ([0., 3.35, -0.61], [0.84, 0.69, 0.9]),
        ([0., 3.21, -1.1], [0.48, 0.34, 0.41]),
        ([0., 2.31, 0.83], [0.26, 0.68, 0.26]),
    ] {
        m.block((at + Vec3::from(offset)).to_array(), size, bronze);
    }
    for s in [-1., 1.] {
        m.block(
            (at + Vec3::new(0.27 * s, 2.07, -0.57)).to_array(),
            [0.21, 1., 0.31],
            bronze,
        );
        let ear = at + Vec3::new(0.29 * s, 3.65, -0.67);
        for z in [-0.11, 0.11] {
            let root = ear + Vec3::Z * z;
            m.tri(
                (root - Vec3::X * 0.17).to_array(),
                (root + Vec3::X * 0.18).to_array(),
                (ear + Vec3::Y * 0.42 + Vec3::X * s * 0.09).to_array(),
                bronze,
            );
        }
    }
    // Glazed metro stair entrance at the east end of the station square.
    let [x, z, _, _] = District::METRO;
    let centre = Vec3::new(x, 0., z);
    m.block(
        (centre + Vec3::Y * 0.13).to_array(),
        [4.3, 0.36, 10.6],
        0x98999c,
    );
    m.block((centre + Vec3::Y * 0.33).to_array(), [3.7, 0.05, 9.9], DARK);
    for i in 0..9 {
        let z = centre.z + 4.65 - i as f32 * 0.48;
        m.block([centre.x, 0.36, z], [3.7, 0.022, 0.08], 0xced4ce);
    }
    for s in [-1., 1.] {
        let x = centre.x + s * 2.;
        m.block([x, 0.68, centre.z], [0.24, 1.38, 10.8], 0x568385);
        for t in [-1., 0., 1.] {
            m.block([x, 1.8, centre.z + t * 5.2], [0.17, 3.8, 0.18], 0x607781);
        }
    }
    m.block([centre.x, 3.78, centre.z], [4.7, 0.33, 11.4], 0x32747e);
    m.block(
        [centre.x, 3.26, centre.z + 5.5],
        [4.6, 0.93, 0.36],
        0x0b8295,
    );
    lettering(
        m,
        centre + Vec3::new(0., 3.26, 5.72),
        Vec3::X,
        "METRO A2",
        0.112,
        CREAM,
    );
    for i in 0..10 {
        m.block(
            [centre.x, 3.97, centre.z + i as f32 - 4.5],
            [4.5, 0.095, 0.79],
            0x86b1bf,
        );
    }
}
