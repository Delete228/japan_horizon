use super::*;

pub(super) fn build(m: &mut Mesh, base: Base, imported: bool) {
    // Rim diameter in inches, spoke count and alloy color.
    let setup = base.setup();
    let (inches, spokes, alloy) = match base {
        Base::Stock | Base::B600 => ([13., 13.], 8, 0x7f8897),
        Base::Supercar => ([19., 20.], 5, 0x9ba4b1),
        Base::Suv => ([18., 18.], 6, 0xc5cdd5),
        Base::Rally => ([15., 15.], 12, 0xf3f5fa),
        Base::Drift => ([18., 18.], 7, 0xe7b361),
    };
    for wheel in 0..4usize {
        let radius = setup.tire_radius(wheel);
        let rim = inches[wheel / 2] * 0.0127 / radius;
        let width = setup.tire_width(wheel) * 0.5;
        // Legacy artists' GLBs reserve 115 mm per side plus the hub cap.
        let width = if imported { width.min(0.115) } else { width };
        m.layer = 7 + wheel as u32;
        let s = if wheel % 2 == 0 { -1. } else { 1. };
        // Only the circular section is scaled by wheel_pose. The outside
        // edge of the bead stays fixed even on the larger diameter profiles.
        let point = |a: f32, x: f32, r: f32| {
            [
                s * x,
                r * Car::WHEEL_RADIUS * a.cos(),
                r * Car::WHEEL_RADIUS * a.sin(),
            ]
        };
        let face = width + 0.002;
        let disc = width - 0.013;
        for i in 0..24 {
            let a = TAU * i as f32 / 24.;
            let b = TAU * (i + 1) as f32 / 24.;
            let hoop = |x, r, y, t| {
                [
                    point(a, x, r),
                    point(b, x, r),
                    point(b, y, t),
                    point(a, y, t),
                ]
            };
            let v = i as f32 / 3.;
            m.uv_quad(
                hoop(-width + 0.014, 1., width - 0.014, 1.),
                [[0., v], [0., v + 1. / 3.], [1., v + 1. / 3.], [1., v]],
                jh_art::RUBBER,
                0x222534,
            );
            m.tri(
                point(a, -width, 0.94),
                point(b, -width, 0.94),
                point(0., -width, 0.),
                0x11141c,
            );
            for (p, c) in [
                (hoop(-width, 0.94, -width + 0.014, 1.), 0x20202a),
                (hoop(width - 0.014, 1., width, 0.94), 0x303343),
                (hoop(width, 0.94, width, rim), 0x191b25),
                (hoop(width, rim, face, rim - 0.033), CHROME),
                (hoop(face, rim - 0.033, disc, rim - 0.062), 0x545d73),
                (hoop(disc, rim - 0.062, disc, rim - 0.15), INK),
                (hoop(disc, rim - 0.15, disc, 0.10), 0x343744),
            ] {
                m.quad(p, c);
            }
            m.quad(
                hoop(face + 0.001, 0.17, face + 0.002, 0.094),
                if i % 4 == 0 { TRIM } else { alloy },
            );
            m.tri(
                point(a, face + 0.002, 0.094),
                point(b, face + 0.002, 0.094),
                point(0., face + 0.003, 0.),
                TRIM,
            );
        }
        for j in 0..spokes {
            let a = j as f32 * TAU / spokes as f32;
            let half = 0.87 / spokes as f32;
            let root = point(a - 2.4 * half, face, 0.145);
            let tip = point(a - half, width, rim - 0.022);
            let other = point(a + half, width, rim - 0.022);
            let last = point(a + 2.4 * half, face, 0.145);
            let ridge = point(a + half * 0.33, face + 0.002, rim - 0.053);
            m.tri(root, tip, ridge, shade(alloy, 0.86));
            m.tri(tip, other, ridge, alloy);
            m.quad([root, ridge, other, last], alloy);
            m.quad(
                [
                    root,
                    tip,
                    point(a - half, disc, rim - 0.022),
                    point(a - 2.4 * half, disc, 0.145),
                ],
                shade(alloy, 0.52),
            );
        }
    }
}
