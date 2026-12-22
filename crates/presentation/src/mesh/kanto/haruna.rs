// SPDX-License-Identifier: GPL-3.0-only
//! Both pass layouts use the same landscape rules. All distances are metres.
use super::Mesh;
use glam::Vec3;
use simulation::{Point, Track};

fn quad(m: &mut Mesh, vertices: [Vec3; 4], color: u32) {
    m.quad(vertices.map(|p| p.to_array()), color);
}

#[derive(Clone, Copy)]
struct Section {
    origin: Vec3,
    right: Vec3,
    edge: f32,
    station: f32,
    turn: f32,
}

impl Section {
    fn at(self, x: f32, h: f32) -> Vec3 {
        self.origin + self.right * x + Vec3::Y * h
    }

    fn forward(self) -> Vec3 {
        Vec3::Y.cross(self.right)
    }

    // At the switchbacks south is uphill, independent of travel direction.
    // Flatten the inside of bends and the east-facing valley window.
    fn bank(self, side: f32) -> f32 {
        let s = self.station;
        let mix = ((s - 1800.) / 160.).min((3650. - s) / 200.).clamp(0., 1.);
        let uphill = (mix * (self.right.z + 1.) - 1.) * side;
        let wooded = ((s - 450.) / 175.).min((6490. - s) / 180.).clamp(0., 1.);
        let inside = (self.turn * side * 2.).clamp(0., 1.);
        let height = 5. + (s * 0.046).sin() + 1.3 * (s * 0.013).cos();
        wooded * (height * uphill.max(0.) * (1. - inside) + uphill.min(0.) * 1.8)
    }
}

fn section(points: &[Point], i: usize) -> Section {
    let p = points[i];
    let a = points[i.saturating_sub(5)];
    let b = points[(i + 5).min(points.len() - 1)];
    let (sin, cos) = p.yaw.sin_cos();
    Section {
        origin: Vec3::new(p.x, p.y, p.z),
        right: Vec3::new(cos, 0., sin),
        edge: p.half_width,
        station: p.distance,
        turn: (b.yaw - a.yaw).sin(),
    }
}

pub(super) fn build(m: &mut Mesh, track: &Track) {
    let points = &track.points;
    landscape(m, points);
    let mut a = section(points, 0);
    terminus(m, a, -1.);
    for i in 1..points.len() {
        let b = section(points, i);
        // Transverse ochre patches before sharp turns,
        // visible on the approach in either direction.
        let warning = [i.saturating_sub(18), (i + 18).min(points.len() - 1)]
            .into_iter()
            .any(|j| section(points, j).turn.abs() > 0.54);
        road(
            m,
            a,
            b,
            warning && a.turn.abs() < 0.3 && i.is_multiple_of(3),
        );
        for side in [-1., 1.] {
            verge(m, a, b, side);
            furniture(m, a, i, side);
        }
        a = b;
    }
    terminus(m, a, 1.);
}

// Adjacent faces share their vertices, including the paint on changing grades.
fn road(m: &mut Mesh, a: Section, b: Section, warning: bool) {
    let strip = |l, r| [a.at(l, 0.), a.at(r, 0.), b.at(r, 0.), b.at(l, 0.)];
    quad(m, strip(-0.075, 0.075), 0xf3a340);
    for s in [-1., 1.] {
        let edge = a.edge * s;
        let lane = strip(0.075 * s, edge - 0.57 * s);
        m.tiled_quad(
            lane.map(|v| v.to_array()),
            if warning { 0x9b5d4e } else { 0x535865 },
            jh_art::ASPHALT,
            5.,
        );
        quad(m, strip(edge - 0.57 * s, edge - 0.43 * s), 0xfaf2d9);
        quad(m, strip(edge - 0.43 * s, edge), 0x414956);
        let beam = |p: Section| {
            [
                p.at(edge, 0.43),
                p.at(edge, 0.72),
                p.at(edge + s * 0.16, 0.75),
            ]
        };
        let [l, h, t] = beam(a);
        let [r, k, u] = beam(b);
        quad(m, [l, h, k, r], 0x96a6b0);
        quad(m, [h, t, u, k], 0xf3ecd9);
    }
}

fn terminus(m: &mut Mesh, a: Section, direction: f32) {
    let end = Section {
        origin: a.origin + a.forward() * (direction * 5.),
        ..a
    };
    road(m, a, end, false);
    for s in [-1., 1.] {
        verge(m, a, end, s);
    }
    for i in 0..12 {
        let x = i as f32 * 0.75 - 4.5;
        let c = if (i & 1) == 0 { 0xef583d } else { 0xffefd7 };
        quad(
            m,
            [
                end.at(x, 0.),
                end.at(x + 0.75, 0.),
                end.at(x + 0.75, 1.1),
                end.at(x, 1.1),
            ],
            c,
        );
    }
    // Use the exact final shoulder profile so the end of the embankment
    // also closes when viewed from behind the start.
    for side in [-1., 1.] {
        let mut last = end.origin;
        for v in profile(end, side) {
            m.tri(
                end.at(0., -80.).to_array(),
                last.to_array(),
                v.to_array(),
                0x59684b,
            );
            last = v;
        }
    }
}

fn profile(p: Section, s: f32) -> [Vec3; 5] {
    let h = p.bank(s);
    [
        p.at(s * p.edge, 0.),
        p.at(s * 5.25, -0.1),
        p.at(s * 9., h),
        p.at(s * 16., h - 0.6),
        p.at(s * 21., -80.),
    ]
}

fn verge(m: &mut Mesh, a: Section, b: Section, s: f32) {
    let left = profile(a, s);
    let right = profile(b, s);
    let strip = |i: usize| [left[i], left[i + 1], right[i + 1], right[i]];
    quad(m, strip(0), 0x888675);
    let rock = left[2].y > left[0].y + 1.;
    let (color, material) = if rock {
        (0x76756b, jh_art::CONCRETE)
    } else {
        (0x829351, jh_art::GRASS)
    };
    m.tiled_quad(strip(1).map(|p| p.to_array()), color, material, 4.);
    quad(m, strip(2), if rock { 0x4a6b49 } else { 0x758849 });
    quad(m, strip(3), 0x46644c);
}

fn furniture(m: &mut Mesh, p: Section, i: usize, s: f32) {
    let f = p.forward();
    let post = p.at(s * (p.edge + 0.085), 0.);
    let w = f * 0.08;
    quad(
        m,
        [
            post - w - Vec3::Y * 0.04,
            post + w - Vec3::Y * 0.04,
            post + w + Vec3::Y * 0.72,
            post - w + Vec3::Y * 0.72,
        ],
        0x697784,
    );
    if i.is_multiple_of(5) {
        let top = post + Vec3::Y * 0.97;
        let w = p.right * 0.08;
        quad(
            m,
            [
                top - w,
                top + w,
                top + w - Vec3::Y * 0.23,
                top - w - Vec3::Y * 0.23,
            ],
            0xffcd57,
        );
    }
    if p.turn * s < -0.38 && i.is_multiple_of(5) {
        chevron(m, p, s);
    }
    let station = p.station;
    let overlook = s > 0. && (3832.0..=4140.0).contains(&station);
    if station > 6470. {
        let phase = if s > 0. { 3 } else { 8 };
        if i % 12 == phase {
            inn(m, p, s);
        }
    } else if station > 450. && !overlook && p.turn * s < 0.38 {
        let seed = (i * 173 + if s > 0. { 53 } else { 0 }) % 109;
        if seed < 70 {
            let offset = 9.5 + (seed % 11) as f32 * 0.52;
            let root = p.at(s * offset, p.bank(s) - 1.35);
            cedar(m, root, 9. + (seed % 9) as f32, seed);
        }
    }
}

fn chevron(m: &mut Mesh, p: Section, s: f32) {
    let foot = p.at(s * 5., -0.2);
    let c = foot + Vec3::Y * 1.95;
    let x = p.right * -s;
    let y = Vec3::Y;
    quad(
        m,
        [
            foot - x * 0.055,
            foot + x * 0.055,
            c + x * 0.055,
            c - x * 0.055,
        ],
        0x606a68,
    );
    quad(
        m,
        [
            c - x * 0.85 - y * 0.51,
            c + x * 0.85 - y * 0.51,
            c + x * 0.85 + y * 0.51,
            c - x * 0.85 + y * 0.51,
        ],
        0xffba35,
    );
    // Seen from behind the same arrow reads as the opposite turn.
    for dir in [-1., 1.] {
        let a = c + p.forward() * (dir * 0.025);
        for h in [-0.47, 0.47] {
            quad(
                m,
                [a + x * 0.05, a + x * 0.6, a + y * h, a + y * h - x * 0.55],
                0x352e35,
            );
        }
    }
}

fn cedar(m: &mut Mesh, root: Vec3, size: f32, seed: usize) {
    // A closed, tapered trunk reads the same on the climb and descent.
    let radius = size * 0.015;
    for side in [Vec3::X, Vec3::Z, -Vec3::X, -Vec3::Z] {
        let a = side * radius;
        let b = side.cross(Vec3::Y) * radius;
        let tip = root + Vec3::Y * (size * 0.46);
        let bark = if side.x + side.z > 0. {
            0x604e3e
        } else {
            0x403635
        };
        quad(
            m,
            [root + a, root + b, tip + b * 0.55, tip + a * 0.55],
            bark,
        );
    }

    // Drooping outer boughs overlap a darker skirt. Stagger their tips so
    // neighboring silhouettes break up even at a low viewing angle.
    let greens = match seed % 7 {
        0 => [0x314631, 0x435b34, 0x546c3d, 0x698346, 0x86994f],
        1 | 2 => [0x1e3834, 0x29483c, 0x385f48, 0x4e7250, 0x648758],
        3 => [0x243d3b, 0x30514a, 0x416355, 0x4e7862, 0x63906d],
        _ => [0x21392f, 0x2c4a36, 0x3a5b40, 0x50734a, 0x6c8c52],
    };
    let tiers = 3 + seed % 3;
    let base = 0.24 + 0.015 * (seed % 5) as f32;
    let spread = size * (0.162 + 0.008 * (seed % 7) as f32);
    let step = (1. - base) / (tiers as f32 + 0.63);
    for tier in 0..tiers {
        let fraction = tier as f32 / (tiers - 1) as f32;
        let centre = root + Vec3::Y * (size * (base + tier as f32 * step));
        let width = spread * (1. - 0.51 * fraction);
        let top = centre + Vec3::Y * (size * step * 1.63);
        let shade = centre + Vec3::Y * (size * 0.037);
        let phase = seed as f32 * 2.4 + tier as f32 * 0.57;
        let ring: [Vec3; 7] = std::array::from_fn(|i| {
            let (x, z) = (phase + i as f32 * std::f32::consts::TAU / 7.).sin_cos();
            let length = 1. - ((seed + i * 5 + tier * 3) % 9) as f32 * 0.035;
            centre + Vec3::new(x, 0.71 - length, z) * (width * length)
        });
        for i in 0..ring.len() {
            let a = ring[i];
            let b = ring[(i + 1) % ring.len()];
            let facing = (a + b - 2. * centre).dot(Vec3::new(0.49, 0., 0.27)) / width;
            let light = (2.1 + facing + 1.3 * fraction) as usize;
            m.tri(a.to_array(), b.to_array(), top.to_array(), greens[light]);
            m.tri(b.to_array(), a.to_array(), shade.to_array(), greens[0]);
        }
    }
}

fn inn(m: &mut Mesh, p: Section, s: f32) {
    let centre = p.at(s * 12., 0.);
    let x = p.forward();
    let y = Vec3::Y;
    let z = p.right * s;
    let front = centre - z * 3.;
    let face = |a: Vec3, b: Vec3, h: f32| [a, b, b + y * h, a + y * h];
    quad(
        m,
        face(front - x * 6. - y * 2., front + x * 6. - y * 2., 9.),
        0xeac8a1,
    );
    for side in [-1., 1.] {
        let end = front + x * (side * 6.);
        quad(m, face(end - y * 2., end + z * 6. - y * 2., 9.), 0x9e7457);
        let peak = centre + y * 8.8;
        let eave = centre + y * 6.7 + z * side * 3.6;
        quad(
            m,
            [
                peak - x * 6.5,
                peak + x * 6.5,
                eave + x * 6.5,
                eave - x * 6.5,
            ],
            0x3c4753,
        );
        m.tri(
            (end + y * 7.).to_array(),
            (end + y * 7. + z * 6.).to_array(),
            (peak + x * side * 6.).to_array(),
            0x9e7457,
        );
    }
    let back = front + z * 6. - y * 2.;
    quad(m, face(back - x * 6., back + x * 6., 9.), 0x9e7457);
    for floor in [0.65, 4.1] {
        for i in -2..=2 {
            let a = front + y * floor + x * (i as f32 * 2.2) - z * 0.03;
            quad(m, face(a - x * 0.9, a + x * 0.9, 1.7), 0x394558);
        }
    }
}

// Stitch the narrow embankments into a single landscape under all traversals.
// A 24 m cell has a 34 m diagonal. A vertex of any cell touching pavement
// is within 48 m of a road sample, even on the short end extensions.
fn landscape(m: &mut Mesh, points: &[Point]) {
    const STEP: f32 = 24.;
    const PAD: usize = 15;
    let mut low = Vec3::splat(f32::INFINITY);
    let mut high = Vec3::splat(f32::NEG_INFINITY);
    for p in points {
        let v = Vec3::new(p.x, p.y, p.z);
        low = low.min(v);
        high = high.max(v);
    }
    let centre = (low + high) * 0.5;
    let width = ((high.x - low.x) / STEP).ceil() as usize + 2 * PAD + 1;
    let depth = ((high.z - low.z) / STEP).ceil() as usize + 2 * PAD + 1;
    let corner = low - Vec3::splat(STEP * PAD as f32);
    let mut ground = Vec::with_capacity(width * depth);
    let mut ceilings = vec![f32::INFINITY; width * depth];
    for j in 0..depth {
        for i in 0..width {
            let x = corner.x + i as f32 * STEP;
            let z = corner.z + j as f32 * STEP;
            let base = centre.y - 147. - (x - centre.x) * 0.056 + (z - centre.z) * 0.09;
            let waves = 33. * (x * 0.021 + z * 0.012).cos() + 25. * (z * 0.036).sin();
            ground.push(Vec3::new(x, base + waves, z));
        }
    }
    // Combine sloping supports by maximum, then cut for the lowest nearby leg.
    for p in points {
        let i = ((p.x - corner.x) / STEP).round() as usize;
        let j = ((p.z - corner.z) / STEP).round() as usize;
        for row in j - PAD..=j + PAD {
            for col in i - PAD..=i + PAD {
                let k = row * width + col;
                let v = &mut ground[k];
                let d = ((v.x - p.x).powi(2) + (v.z - p.z).powi(2)).sqrt();
                v.y = v.y.max(p.y - 0.41 * d);
                if d <= 48. {
                    ceilings[k] = ceilings[k].min(p.y - 1.5);
                }
            }
        }
    }
    let foot = low.y - 325.;
    for (k, v) in ground.iter_mut().enumerate() {
        let (i, j) = (k % width, k / width);
        if i == 0 || j == 0 || i + 1 == width || j + 1 == depth {
            v.y = foot;
        } else {
            v.y = v.y.min(ceilings[k]);
        }
    }
    let start = m.verts.len();
    for j in 0..depth - 1 {
        for i in 0..width - 1 {
            let k = j * width + i;
            let a = ground[k];
            let b = ground[k + 1];
            let c = ground[k + 1 + width];
            let d = ground[k + width];
            let green = if a.y > high.y - 95. {
                0x708655
            } else {
                0x476a53
            };
            quad(
                m,
                [a, b, c, d],
                if a.y > c.y + 10. { 0x39564b } else { green },
            );
        }
    }
    super::super::group_static(m, start);
    let origin = Vec3::new(centre.x, foot, centre.z);
    for i in 0..128 {
        let ridge = |k: usize| {
            let t = k as f32 * std::f32::consts::TAU / 128.;
            let ray = Vec3::new(t.cos(), 0., t.sin());
            let crest = 80. * (7. * t).sin() + 65. * (19. * t).cos() + 27. * (43. * t).cos();
            [
                origin + ray * 2900.,
                centre + ray * 3700. + Vec3::Y * (75. + crest),
                centre + ray * 5400. + Vec3::Y * (410. + crest * 1.7),
            ]
        };
        let [a, b, c] = ridge(i);
        let [d, e, f] = ridge((i + 1) % 128);
        m.tri(origin.to_array(), a.to_array(), d.to_array(), 0x577868);
        quad(m, [a, b, e, d], if b.y > e.y { 0x536d67 } else { 0x627e72 });
        quad(m, [b, c, f, e], if c.y > f.y { 0x6c7884 } else { 0x7f8794 });
    }
}

#[test]
fn cedar_crowns_keep_the_existing_sightline_envelope() {
    for seed in 0..70 {
        let size = 9. + (seed % 9) as f32;
        let mut mesh = Mesh::default();
        cedar(&mut mesh, Vec3::ZERO, size, seed);
        for v in &mesh.verts {
            let [x, y, z] = v.p;
            assert!(x.hypot(z) <= size * 0.211 && (0.0..=size + 0.001).contains(&y));
        }
    }
}

#[test]
fn pass_mesh_stays_under_the_pilot_vertex_budget() {
    use simulation::Pilot;
    for pilot in [Pilot::HarunaA, Pilot::HarunaB] {
        let track = Track::pilot(pilot);
        let (mesh, _, _) = super::super::build(&track);
        eprintln!("{pilot:?} with vehicles, {} vertices", mesh.verts.len());
        assert!(mesh.verts.len() < 1_100_000);
    }
}

#[test]
fn both_passes_extend_to_the_terminal_walls() {
    use simulation::Pilot;
    for pilot in [Pilot::HarunaA, Pilot::HarunaB] {
        let track = Track::pilot(pilot);
        for (i, dir) in [(0, -1.), (track.points.len() - 1, 1.)] {
            let mut mesh = Mesh::default();
            terminus(&mut mesh, section(&track.points, i), dir);
            let p = track.points[i];
            let (sin, cos) = p.yaw.sin_cos();
            let end = Vec3::new(p.x + dir * 5. * sin, p.y, p.z - dir * 5. * cos);
            for side in [-1., 1.] {
                let across = Vec3::new(cos, 0., sin) * side;
                for expected in [
                    end + across * p.half_width,
                    end + across * 4.5 + Vec3::Y * 1.1,
                ] {
                    assert!(
                        mesh.verts
                            .iter()
                            .any(|v| Vec3::from(v.p).distance(expected) < 0.001)
                    );
                }
            }
        }
    }
}
