//! The wharf opens onto sand. Keep every obstacle behind the boundary
//! so drivers can leave either pair of tire tracks and cross the beach.
use super::{CREAM, DARK, District, Mesh, TAU, Vec3, quad};

const SHORE: f32 = District::BEACH_NORTH;
const BACK: f32 = District::BEACH_SOUTH;
const WEST: f32 = District::BEACH_WEST;
const EAST: f32 = District::BEACH_EAST;
const VERMILION: u32 = 0xde4939;

pub(super) fn build(m: &mut Mesh, _d: &District) {
    // Short sections keep the fog and the texture scale consistent with
    // the gravel road, which lies two centimeters above the sand.
    let start = m.verts.len();
    for i in 0..38 {
        for j in 0..10 {
            let x = WEST + i as f32 * 60.;
            let z = BACK - j as f32 * 85.;
            m.slab(x, -0.02, z, 60., 85., 0xffdfac);
        }
    }
    m.tile(start, jh_art::GRAVEL, 1.6);
    sea(m);

    // Leave the two entries to the wharf open right to the lane edges.
    let [west, east] = District::BEACH_ENTRIES;
    let r = District::BEACH_HALF_WIDTH;
    for (a, b) in [(WEST, west - r), (west + r, east - r), (east + r, EAST)] {
        fence(m, Vec3::new(a, 0., BACK), Vec3::new(b, 0., BACK));
    }
    for x in [WEST, EAST] {
        fence(m, Vec3::new(x, 0., BACK), Vec3::new(x, 0., SHORE));
    }
    fence(m, Vec3::new(WEST, 0., SHORE), Vec3::new(EAST, 0., SHORE));

    // A red and white light lines up with the eastern beach entrance.
    lighthouse(m, east, SHORE - 97.);
    for (x, z, r) in [
        (-2180., -4100., 23.),
        (-2080., -4142., 14.),
        (-497., -4078., 28.),
        (-565., -4094., 15.),
    ] {
        islet(m, x, z, r);
    }
    gate(m, -2126., -4087.);
    for (x, z, tint) in [
        (-2360., -4190., 0xffbc57),
        (-1790., -4120., VERMILION),
        (-1590., -4210., 0x90d7ee),
        (-1450., -4190., 0xeca759),
        (-840., -4115., 0xef614f),
    ] {
        sailboat(m, Vec3::new(x, 0., z), tint);
    }
}

fn sea(m: &mut Mesh) {
    east_shore(m);
    for i in 0..50 {
        let x = District::SEA_WEST + i as f32 * 100.;
        for j in 0..15 {
            let z = SHORE - j as f32 * 100.;
            m.slab(x, -0.16, z, 100., 100., 0x326e8f);
            if j < 4 {
                for k in 0..2 {
                    let t = (i * 73 + j * 17 + k * 46) as f32;
                    m.slab(
                        x + 40. + t.cos() * 39.,
                        -0.12,
                        z - 50. + t.sin() * 46.,
                        7. + 6. * (t * 3.).cos(),
                        0.55,
                        0x94cad0,
                    );
                }
            }
        }
    }
    // Join wet sand, foam and shallow water across the irregular tide line.
    let section = |i: i32| {
        let x = WEST + i as f32 * 12.;
        let reach = 19. + 8. * (0.012 * x).sin() + 6. * (0.023 * x).cos();
        let foam = 1.5 + (0.11 * x).sin();
        [
            [x, -0.01, SHORE + 2. * reach],
            [x, -0.01, SHORE + reach],
            [x, 0., SHORE + 2. * foam],
            [x, 0., SHORE - foam],
            [x, -0.04, SHORE - 24. - reach],
            [x, -0.10, SHORE - 82. - reach],
        ]
    };
    for i in 0..190 {
        let a = section(i);
        let b = section(i + 1);
        for (j, tint) in [0xe4bf95, 0xc2aa8a, 0xf4f6df, 0x65b9b9, 0x468ca3]
            .into_iter()
            .enumerate()
        {
            let first = m.verts.len();
            m.quad([a[j], b[j], b[j + 1], a[j + 1]], tint);
            if j < 2 {
                m.tile(first, jh_art::GRAVEL, 1.6);
            }
        }
        if i % 4 != 0 {
            m.slab(
                a[0][0],
                -0.02,
                SHORE - 14. + (i as f32 * 0.8).cos() * 4.,
                10.,
                0.85,
                0xc5e6dc,
            );
        }
    }
}

// The ocean floor is four meters below the eastern sea wall. Two
// sloping sandbanks leave the mouth of the harbor open between them.
fn east_shore(m: &mut Mesh) {
    let edge = District::PACIFIC_WEST;
    for (north, south) in [
        (SHORE, District::BAY_NORTH),
        (District::BAY_SOUTH, District::PACIFIC_SOUTH),
    ] {
        let sections = ((south - north) / 32.).ceil() as i32;
        let at = |i: i32| {
            let z = north + (south - north) * i as f32 / sections as f32;
            let width = 24. + 8. * (0.023 * z).sin() + 6. * (0.045 * z).cos();
            let crest = edge + width;
            [
                [edge, -0.25, z],
                [crest - 6., -3.45, z],
                [crest, -3.8, z],
                [crest + 1.8, -3.82, z],
                [crest + 15., -3.9, z],
                [crest + 63., -4., z],
            ]
        };
        for i in 0..sections {
            let a = at(i);
            let b = at(i + 1);
            for (k, tint) in [0xedcb97, 0xc6ae89, 0xe3f8f7, 0x59b4bc, 0x33899d]
                .into_iter()
                .enumerate()
            {
                let start = m.verts.len();
                m.quad([a[k], b[k], b[k + 1], a[k + 1]], tint);
                if k < 2 {
                    m.tile(start, jh_art::GRAVEL, 1.6);
                }
            }
        }
    }
    // A short timber pier and moorings beyond the eastern beach fence.
    let z = -3380.;
    m.block([edge + 36., 0., z], [72., 0.5, 5.], 0xb4855c);
    m.block([edge + 72., 0., z], [6., 0.5, 35.], 0xab7854);
    for i in 1..=5 {
        for sign in [-1., 1.] {
            m.block(
                [edge + i as f32 * 14., -1.8, z + sign * 2.5],
                [0.64, 6.6, 0.64],
                0x695048,
            );
        }
    }
    for (x, d, tint) in [
        (53., -7., VERMILION),
        (53., 7., 0xfaca61),
        (102., -35., 0x73baff),
    ] {
        sailboat(m, Vec3::new(edge + x, -4., z + d), tint);
    }
}

fn fence(m: &mut Mesh, a: Vec3, b: Vec3) {
    let span = b - a;
    let n = (span.length() / 16.).ceil() as usize;
    let step = span / n as f32;
    let side = span.normalize().cross(Vec3::Y);
    for i in 0..n {
        let foot = a + step * i as f32;
        let half = step * 0.5;
        let post = foot + step.normalize() * 0.12;
        for axis in [step.normalize(), side] {
            quad(
                m,
                post + Vec3::Y * 0.49,
                axis * 0.11,
                Vec3::Y * 0.63,
                0x705247,
            );
        }
        quad(
            m,
            foot + half + Vec3::Y * 0.68,
            half,
            Vec3::Y * 0.055,
            0xe3ca9f,
        );
        if i % 3 == 0 {
            quad(
                m,
                post + Vec3::Y * 1.12,
                step.normalize() * 0.14,
                Vec3::Y * 0.1,
                VERMILION,
            );
        }
    }
}

fn islet(m: &mut Mesh, x: f32, z: f32, r: f32) {
    let edge = |i: i32| {
        let a = (i % 13) as f32 * TAU / 13.;
        let radius = r * (1. + 0.12 * (a * 5.).cos());
        [x + radius * a.cos(), -0.3, z + radius * a.sin()]
    };
    for i in 0..13 {
        m.tri(
            edge(i),
            edge(i + 1),
            [x, 0.55 * r, z],
            [0x454758, 0x5c5a60, 0x786d68][i as usize % 3],
        );
    }
}

fn lighthouse(m: &mut Mesh, x: f32, z: f32) {
    islet(m, x, z, 33.);
    let profile = [
        (3., 10., 0x74665e),
        (17., 8., 0xfff3da),
        (31., 7., VERMILION),
        (42., 6., 0xfff3da),
        (55., 5., VERMILION),
        (56., 7., DARK),
        (58., 7., 0xffefc8),
        (59., 4., DARK),
        (64., 4., 0xffdd84),
        (68., 0.5, VERMILION),
    ];
    for i in 0..12 {
        let at = |j: i32, (h, r, _): (f32, f32, u32)| {
            let angle = (j % 12) as f32 * TAU / 12.;
            [x + r * angle.cos(), h, z + r * angle.sin()]
        };
        for pair in profile.windows(2) {
            let (a, b) = (pair[0], pair[1]);
            let color = if (3..9).contains(&i) {
                b.2
            } else {
                super::super::shade(b.2)
            };
            m.quad([at(i, a), at(i + 1, a), at(i + 1, b), at(i, b)], color);
        }
    }
    m.block([x, 70., z], [0.55, 5., 0.55], DARK);
}

fn gate(m: &mut Mesh, x: f32, z: f32) {
    for side in [-1., 1.] {
        m.block([x + side * 12., 9., z], [1.7, 21., 1.7], VERMILION);
        m.block([x + side * 12., 1.2, z], [2.3, 3.1, 2.3], DARK);
    }
    m.block([x, 14., z], [31., 1., 1.1], VERMILION);
    m.block([x, 18., z], [38., 1.5, 2.5], VERMILION);
    m.block([x, 19., z], [40., 0.65, 3.5], DARK);
    m.block([x, 16., z], [2.3, 3.4, 1.5], 0x594142);
}

fn sailboat(m: &mut Mesh, p: Vec3, tint: u32) {
    m.block((p + Vec3::Y * 0.6).to_array(), [18., 1.8, 4.], DARK);
    m.block((p + Vec3::Y * 11.).to_array(), [0.2, 21., 0.2], CREAM);
    let sail = |x, y| (p + Vec3::new(x, y, 0.15)).to_array();
    m.tri(sail(0.3, 20.), sail(0.3, 3.), sail(10., 3.), CREAM);
    m.tri(sail(-0.3, 18.), sail(-0.3, 3.), sail(-9., 3.), tint);
}

#[test]
fn beach_scenery_does_not_block_cross_country_driving() {
    let mut m = Mesh {
        layer: 1,
        ..Default::default()
    };
    let d = simulation::Track::default().district;
    build(&mut m, &d);
    assert!(
        m.verts.len() / 3 < 10_000,
        "{} triangles",
        m.verts.len() / 3
    );
    for v in &m.verts {
        let [x, y, z] = v.p;
        if y > 0.05 {
            assert!(
                x <= WEST + 0.2 || x >= EAST - 0.2 || z >= BACK - 0.2 || z <= SHORE + 0.2,
                "{:?}",
                v.p
            );
            assert!(d.clearance(x, z) > -0.2, "{:?}", v.p);
        }
    }
}
