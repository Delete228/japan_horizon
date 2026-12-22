//! Bay 310, an original waterfront observation tower for the practice map.
//! Three broad feet twist into a round shaft above the station concourse.
use super::{Mesh, TAU, Vec3, lettering};
use simulation::Plot;

const PEARL: u32 = 0xfaf1e1;
const SILVER: u32 = 0xb5c8d8;
const SHADOW: u32 = 0x78849d;
const INK: u32 = 0x273554;
const BLUE: u32 = 0x4373a0;
const SKY: u32 = 0x8fcadd;
const GOLD: u32 = 0xffbc58;

pub(super) fn building(m: &mut Mesh, plot: &Plot) {
    podium(m, plot.width);
    // The elevator core is visible through the bracing.
    rings(
        m,
        &[(10., 6., SHADOW), (150., 4.3, SILVER), (233., 3.5, PEARL)],
    );
    // Leave breaks in the trusses where the two galleries interrupt the shaft.
    for (base, height, count) in [(11., 147., 12), (178., 33., 4), (228., 10., 1)] {
        for level in 0..count {
            let row = |step| base + height * step as f32 / count as f32;
            let (lo, hi) = (row(level), row(level + 1));
            for i in 0..9 {
                let a = node(i, lo);
                let b = node(i + 1, lo);
                let c = node(i, hi);
                let d = node(i + 1, hi);
                beam(m, a, c, 1.2 - lo * 0.003);
                beam(m, a, b, 0.43);
                if level % 2 == 0 {
                    beam(m, a, d, 0.67);
                } else {
                    beam(m, b, c, 0.67);
                }
            }
        }
    }

    // A wide lower viewing deck, then a narrower one with a helical walkway.
    rings(
        m,
        &[
            (156., 5., SHADOW),
            (158., 10., SILVER),
            (164., 16., BLUE),
            (167., 17., PEARL),
            (168., 18., INK),
            (169., 18., SKY),
            (174., 20., GOLD),
            (175., 20., PEARL),
            (176., 20., SHADOW),
            (178., 9., SILVER),
            (178.5, 3.7, SILVER),
        ],
    );
    rings(
        m,
        &[
            (209., 3.9, SILVER),
            (211., 9., SHADOW),
            (216., 12., BLUE),
            (224., 12., PEARL),
            (226., 13., SHADOW),
            (228., 8., SILVER),
            (228.5, 3.5, SILVER),
        ],
    );
    for i in 0..18 {
        let angle = TAU * i as f32 / 18.;
        let spoke = |radius, height| Vec3::new(angle.sin() * radius, height, angle.cos() * radius);
        beam(m, spoke(18., 169.), spoke(20., 174.), 0.34);
        if i % 3 == 0 {
            beam(m, spoke(5., 245.), spoke(4., 261.), 0.48);
        }
    }
    for i in 0..36 {
        let gallery = |step: usize| {
            let t = step as f32 / 36.;
            let a = TAU * t;
            Vec3::new(a.sin() * 12.7, 215.5 + 7. * t, a.cos() * 12.7)
        };
        let a = gallery(i);
        let b = gallery(i + 1);
        let roof = Vec3::Y * 2.3;
        m.quad([a, b, b + roof, a + roof].map(|p| p.to_array()), SKY);
        for edge in [Vec3::ZERO, roof] {
            let inner = Vec3::new(0.89, 1., 0.89);
            m.quad(
                [a + edge, b + edge, b * inner + edge, a * inner + edge].map(|p| p.to_array()),
                SILVER,
            );
        }
        beam(m, a, b, 0.42);
        beam(m, a + roof, b + roof, 0.34);
        beam(m, a, a + roof, 0.14);
    }
    // Collars and a red beacon break up the silhouette against the sky.
    rings(
        m,
        &[
            (236., 3., SHADOW),
            (238., 8., PEARL),
            (243., 8., SHADOW),
            (245., 5., SILVER),
            (261., 4., INK),
            (263., 4., PEARL),
            (264., 3.3, SILVER),
            (280., 2.9, SHADOW),
            (282., 2.9, PEARL),
            (283., 1.9, PEARL),
            (298., 1.7, SHADOW),
            (299., 0.72, SILVER),
            (308., 0.72, 0xff4631),
            (310., 0.8, 0xff4631),
        ],
    );
}

fn podium(m: &mut Mesh, width: f32) {
    let half = width * 0.5;
    m.tiled_block(
        [0., 5.7, 0.],
        [width, 11.8, width],
        0xddd3bc,
        jh_art::CONCRETE,
        4.,
    );
    m.block([0., 11.8, 0.], [width + 0.2, 0.45, width + 0.2], INK);
    for normal in [Vec3::Z, Vec3::X, Vec3::NEG_Z, Vec3::NEG_X] {
        let across = Vec3::Y.cross(normal);
        let wall = normal * (half + 0.08);
        let at = |u: f32, y: f32| wall + across * u + Vec3::Y * y;
        for i in -5..=5 {
            let offset = i as f32 * width / 11.;
            m.decal(
                at(offset, 8.9),
                across * 2.8,
                Vec3::Y * 1.96,
                jh_art::WINDOW_03,
                0xc5dfee,
            );
            let material = if i % 4 == 0 {
                jh_art::DOOR_01
            } else {
                jh_art::SHOP_02
            };
            m.decal(
                at(offset, 2.28),
                across * 2.78,
                Vec3::Y * 2.28,
                material,
                0xffffff,
            );
        }
        super::quad(m, at(0., 5.72), across * half, Vec3::Y * 1.16, INK);
        lettering(
            m,
            at(0., 5.72) + normal * 0.05,
            across,
            "BAY 310",
            0.32,
            GOLD,
        );
    }
}

fn node(i: usize, y: f32) -> Vec3 {
    let t = y / 238.;
    let angle = TAU * ((i % 9) as f32 / 9. + t * 0.125);
    let foot = if i.is_multiple_of(3) { 23. } else { 13. };
    let r = 6.6 + foot * (1. - t).powi(2);
    Vec3::new(angle.sin() * r, y, angle.cos() * r)
}

// Triangular beams keep their width even when seen edge-on.
fn beam(m: &mut Mesh, a: Vec3, b: Vec3, r: f32) {
    let axis = (b - a).normalize();
    let tangent = axis.cross((a + b).with_y(0.)).normalize();
    let out = tangent.cross(axis);
    let section = [
        out,
        tangent * 0.866 - out * 0.5,
        -tangent * 0.866 - out * 0.5,
    ];
    for (i, tint) in [PEARL, SHADOW, SILVER].into_iter().enumerate() {
        let u = section[i] * r;
        let v = section[(i + 1) % 3] * r;
        m.quad([a + u, a + v, b + v, b + u].map(|p| p.to_array()), tint);
    }
}

// Each ring gives the height and radius in meters and the color up to the next.
fn rings(m: &mut Mesh, profile: &[(f32, f32, u32)]) {
    for i in 0..18 {
        let point = |j, (y, r, _): (f32, f32, u32)| {
            let a = TAU * (j % 18) as f32 / 18.;
            [a.sin() * r, y, a.cos() * r]
        };
        for band in profile.windows(2) {
            let lo = band[0];
            let hi = band[1];
            let color = if lo.2 == SKY && i % 5 < 2 { BLUE } else { lo.2 };
            m.quad(
                [
                    point(i, lo),
                    point(i + 1, lo),
                    point(i + 1, hi),
                    point(i, hi),
                ],
                color,
            );
        }
        for end in [profile[0], *profile.last().unwrap()] {
            m.tri([0., end.0, 0.], point(i, end), point(i + 1, end), end.2);
        }
    }
}

#[test]
fn observation_tower_keeps_the_shoreline_silhouette_on_its_lot() {
    let track = simulation::Track::default();
    let site = track
        .district
        .plots
        .iter()
        .find(|plot| plot.id == 42000)
        .unwrap();
    let mut mesh = Mesh {
        layer: 1,
        ..Default::default()
    };
    building(&mut mesh, site);
    let mut top = 0_f32;
    for v in &mesh.verts {
        let [x, y, z] = v.p;
        assert!(y.is_finite() && x.abs().max(z.abs()) < site.width * 0.5 + 0.15);
        top = top.max(y);
    }
    assert_eq!(top, 310.);
    println!("Observation tower triangles {}", mesh.verts.len() / 3);
    assert!(mesh.verts.len() / 3 < 6000);
}
