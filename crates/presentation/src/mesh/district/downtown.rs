//! Approaching the five-way crossing, the broad video walls face the
//! diagonal walk rather than the grid of the station district.
use super::{CREAM, DARK, District, Mesh, Vec3, lettering, quad, zebra};
use simulation::Plot;

pub(super) fn screen(m: &mut Mesh, plot: &Plot) {
    let w = plot.width;
    let r = w * 0.5;
    let east = plot.id == 43000;
    let h = if east { 46. } else { 34. };
    let tint = if east { 0xef4569 } else { 0x27bfcd };
    m.tiled_block(
        [0., h * 0.5 - 0.15, 0.],
        [w, h + 0.3, w],
        0x586688,
        jh_art::GLASS,
        4.,
    );
    for y in (4..h as usize).step_by(4) {
        m.block([0., y as f32, 0.], [w + 0.35, 0.45, w + 0.35], 0xacc5cf);
    }
    m.block([0., 20., r + 0.25], [w, 19., 0.9], DARK);
    m.decal(
        Vec3::new(0., 20., r + 0.8),
        Vec3::X * (r - 0.6),
        Vec3::Y * 8.7,
        if east { jh_art::AD_H01 } else { jh_art::AD_H08 },
        0xffffff,
    );
    m.block([0., 7., r + 0.2], [w, 4., 0.5], tint);
    lettering(
        m,
        Vec3::new(0., 7., r + 0.53),
        Vec3::X,
        if east { "CROSSING" } else { "STUDIO 5" },
        0.53,
        CREAM,
    );
    for i in [-1., 1.] {
        m.decal(
            Vec3::new(i * r * 0.5, 2.3, r + 0.09),
            Vec3::X * (r * 0.5 - 0.2),
            Vec3::Y * 2.3,
            jh_art::SHOP_02,
            CREAM,
        );
    }
}

pub(super) fn build(m: &mut Mesh, d: &District) {
    let at = Vec3::new(-610., 0., -840.);
    for dir in [Vec3::X, -Vec3::X, Vec3::Z, -Vec3::Z] {
        zebra(m, at + dir * 19., dir, 10.);
    }
    let v = (Vec3::X - Vec3::Z).normalize();
    for i in -18..=18 {
        quad(
            m,
            at + v * i as f32 + Vec3::Y * 0.049,
            v * 0.3,
            v.cross(Vec3::Y) * 2.8,
            CREAM,
        );
    }
    zebra(
        m,
        at - (Vec3::X + Vec3::Z).normalize() * 24.,
        -(Vec3::X + Vec3::Z).normalize(),
        8.,
    );
    railway(m, d);
    avenue(m, d);
    temple_walk(m, d);
}

fn railway(m: &mut Mesh, d: &District) {
    let x = District::RAIL_X;
    for j in 0..48 {
        let z = -350. - j as f32 * 24. - 12.;
        m.tiled_block([x, 9., z], [11., 1.5, 24.], 0x817b79, jh_art::CONCRETE, 3.);
        for side in [-1., 1.] {
            m.block([x + side * 5.3, 10., z], [0.4, 1.5, 24.], 0x627572);
            for offset in [-0.65, 0.65] {
                m.block([x + side * 2.3 + offset, 9.89, z], [0.11, 0.28, 24.], DARK);
            }
            m.block([x + side * 2.3, 15.7, z], [0.07, 0.07, 24.], DARK);
        }
    }
    for z in d.rail_piers() {
        m.tiled_block([x, 3.9, z], [2.6, 9.2, 3.2], 0xb4aaa2, jh_art::CONCRETE, 2.);
        m.block([x, 7.7, z], [9., 1.4, 3.2], 0x686068);
        m.block([x, 13., z], [0.22, 7., 0.22], DARK);
        m.block([x, 16., z], [9., 0.2, 0.2], DARK);
    }
    {
        let z = -590.;
        m.block([x, 10.2, z], [1.9, 0.8, 49.], 0xc3b9ad);
        m.block([x, 15.9, z], [12., 0.6, 50.], 0x325764);
    }
    // Short covered approaches take both tracks into the terminal blocks.
    // The viaduct stays open at street level, including over the quay road.
    for (end, sign) in [(-350., -1.), (-1502., 1.)] {
        let centre = end + sign * 25.;
        m.block([x, 13.4, end + sign], [12., 8., 1.5], 0x172333);
        m.tiled_block(
            [x, 18., centre],
            [13.4, 2.2, 51.],
            0x716f76,
            jh_art::CONCRETE,
            3.,
        );
        for side in [-1., 1.] {
            m.tiled_block(
                [x + side * 5.94, 13., centre],
                [1.1, 8., 50.],
                0x565d6e,
                jh_art::CONCRETE,
                3.,
            );
            for j in 0..7 {
                let z = end + sign * (8. + j as f32 * 7.);
                m.block([x + side * 5.24, 13., z], [0.4, 8., 0.5], 0xb1aba3);
                m.block([x + side * 3., 16.7, z], [0.4, 0.26, 2.7], 0xffe9a2);
                m.block([x + side * 6.5, 18.6, z], [0.48, 1.8, 0.54], 0xebe1ce);
            }
            m.block(
                [x + side * 5.95, 13.3, end + sign * 50.],
                [1.4, 9.2, 1.],
                0xb9b1a0,
            );
            m.block(
                [x + side * 4.85, 15.6, end + sign * 50.],
                [0.28, 0.58, 0.4],
                0x35d984,
            );
        }
        m.block([x, 17.6, end + sign * 50.], [13.9, 1.7, 1.1], 0xe1ddd7);
        for j in 0..4 {
            m.block(
                [x, 20. + j as f32 * 0.58, end + sign * (8. + j as f32 * 9.)],
                [11., 2. + j as f32, 8.5],
                0x4a6367,
            );
        }
    }
}

// A double row of paper lanterns leads into the temple gate. The timber
// columns stand outside the rails, with 6 m of clearance over the approach.
fn temple_walk(m: &mut Mesh, d: &District) {
    let z = -1090.;
    let x = -1538.;
    for sign in [-1., 1.] {
        for offset in [-2., 2.] {
            let at = [x + offset, 4.6, z + sign * 8.7];
            m.tiled_block(at, [1.25, 9.7, 1.25], 0xc64021, jh_art::WOOD, 1.5);
            m.block([at[0], 0.4, at[2]], [1.6, 1.1, 1.6], 0x574954);
        }
        for i in 0..5 {
            let dz = z + sign * (3.8 + i as f32 * 0.85);
            m.block([x, 9., dz], [6.5, 2.1, 0.55], 0xb63522);
        }
        let edge = Vec3::new(x + sign * 5.8, 10., z);
        let peak = Vec3::new(x, 13.6, z);
        m.tiled_quad(
            [
                edge - Vec3::Z * 12.,
                edge + Vec3::Z * 12.,
                peak + Vec3::Z * 10.,
                peak - Vec3::Z * 10.,
            ]
            .map(|v| v.to_array()),
            0x3b4152,
            jh_art::ROOF,
            2.,
        );
        m.block([edge.x, 9.85, z], [0.4, 0.45, 24.], 0x272841);
        for i in 0..30 {
            let p = Vec3::new(-1530. + i as f32 * 11., 0., z + 8.45 * sign);
            if d.clearance(p.x, p.z) < 1. {
                continue;
            }
            m.block([p.x, 1.75, p.z], [0.16, 4., 0.16], 0x503233);
            m.block([p.x, 3.1, p.z], [0.68, 0.94, 0.68], 0xff522d);
            for y in [2.65, 3.56] {
                m.block([p.x, y, p.z], [0.57, 0.13, 0.57], DARK);
            }
        }
    }
    m.block([x, 9.6, z], [11.2, 1., 23.], 0x802920);
    m.block([x, 8., z], [6., 0.7, 21.], 0xd84d29);
    m.block([x, 13.6, z], [0.8, 0.6, 21.], DARK);
    m.block([x, 7.4, z], [2., 1.95, 2.], 0xfd4027);
    for y in [6.39, 8.38] {
        m.block([x, y, z], [1.6, 0.24, 1.6], 0x352738);
    }
    // Groves in courtyards behind the shop rows.
    for i in 0..690 {
        let x = -940. - (i * 431 % 757) as f32;
        let z = -835. - (i * 283 % 691) as f32;
        if d.clearance(x, z) < 4.8
            || d.plots.iter().any(|plot| {
                (x - plot.centre[0]).hypot(z - plot.centre[1]) < plot.width * 0.71 + 3.8
            })
        {
            continue;
        }
        let base = Vec3::new(x, District::height(x, z), z);
        let h = 6. + (i % 6) as f32;
        m.block(
            (base + Vec3::Y * h * 0.24).to_array(),
            [0.37, h * 0.54, 0.37],
            0x654242,
        );
        let top = base + Vec3::Y * h;
        let ring = |j: i32| {
            let a = j as f32 * std::f32::consts::TAU / 6.;
            (top + Vec3::new(a.sin() * 3.8, -h * 0.31, a.cos() * 3.8)).to_array()
        };
        let colors = if i % 5 < 3 {
            [0xffbab5, 0xf4929f, 0xbd647a]
        } else {
            [0x86994e, 0x677f56, 0x365752]
        };
        for j in 0..6 {
            m.tri(
                top.to_array(),
                ring(j),
                ring(j + 1),
                colors[(j % 2) as usize],
            );
            m.tri(
                (base + Vec3::Y * h * 0.39).to_array(),
                ring(j),
                ring(j + 1),
                colors[2],
            );
        }
    }
}

fn avenue(m: &mut Mesh, d: &District) {
    // Keep the gantries clear of the wide diagonal entrance and all turn lanes.
    for s in [-1., 1.] {
        for i in 0..14 {
            let z = -460. - i as f32 * 33.;
            let x = -610. + s * 8.9;
            if d.clearance(x, z) < 1. || (z + 840.).abs() < 35. {
                continue;
            }
            let ground = District::height(x, z);
            m.block([x, ground + 3.4, z], [0.14, 7.2, 0.14], 0x34455a);
            m.block([x - s * 1.25, ground + 6.9, z], [2.6, 0.13, 0.23], 0x444953);
            m.block([x - s * 2.4, ground + 6.8, z], [1., 0.19, 0.44], CREAM);
            if i % 2 == 0 {
                let p = Vec3::new(x + s * 0.55, ground + 4.4, z);
                for dir in [-1., 1.] {
                    m.decal(
                        p + Vec3::Z * dir * 0.01,
                        Vec3::X * dir * 0.47,
                        Vec3::Y * 1.25,
                        if i < 10 {
                            jh_art::AD_V03
                        } else {
                            jh_art::AD_V02
                        },
                        CREAM,
                    );
                }
            }
        }
        for (centre, z, dx) in [
            (-610., -660., 14.),
            (-610., -840., 24.),
            (-579., -1090., 14.),
            (-644., -1320., 14.),
        ] {
            let x = centre + s * 9.2;
            let p = z + s * dx;
            if d.clearance(x, p) < 0.5 {
                continue;
            }
            m.block([x, 3.15, p], [0.27, 6.7, 0.27], 0x354159);
            m.block([x - s * 3., 6.35, p], [6.1, 0.21, 0.21], 0x52637b);
            m.block([x - s * 6., 6., p], [2.9, 1., 0.63], 0x192738);
            for (i, color) in [0x25e6b5, 0x84603c, 0x732b32].into_iter().enumerate() {
                m.block(
                    [x - s * (5.12 + i as f32 * 0.88), 6., p],
                    [0.6, 0.6, 0.7],
                    color,
                );
            }
        }
    }
}
