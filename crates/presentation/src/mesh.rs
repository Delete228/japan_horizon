mod buildings;
mod city;
mod clearance;
pub(super) use city::City;
mod district;
mod material;
mod terrain;
use super::Vertex;
use glam::Vec3;
use simulation::{Base, Car, Track};
use std::ops::Range;
type Point = [f32; 3];
const DARK: u32 = 0x182139;
const CREAM: u32 = 0xfff2d8;
const HOT: u32 = 0xff4537;
#[derive(Default)]
pub(super) struct Mesh {
    pub verts: Vec<Vertex>,
    pub lods: Vec<crate::visibility::Level>,
    pub layer: u32,
}
fn color(n: u32) -> [f32; 3] {
    [16, 8, 0].map(|s| ((n >> s) & 255u32) as f32 / 255.)
}
fn shade(n: u32) -> u32 {
    (n & 0xfefefe) >> 1
}
impl Mesh {
    fn point(&mut self, p: Point, tint: u32) {
        self.verts.push(Vertex {
            p,
            color: color(tint),
            layer: self.layer,
            uv: [0.; 2],
            material: 0,
        });
    }
    pub fn tri(&mut self, a: Point, b: Point, c: Point, tint: u32) {
        for p in [a, b, c] {
            self.point(p, tint);
        }
    }
    pub fn quad(&mut self, points: [Point; 4], tint: u32) {
        let [a, b, c, d] = points;
        self.tri(a, b, c, tint);
        self.tri(a, c, d, tint);
    }
    pub fn panel(&mut self, x: f32, y: f32, z: f32, w: f32, h: f32, tint: u32) {
        self.quad(
            [[x, y, z], [x + w, y, z], [x + w, y + h, z], [x, y + h, z]],
            tint,
        );
    }
    fn slab(&mut self, x: f32, y: f32, z: f32, w: f32, length: f32, tint: u32) {
        self.quad(
            [
                [x, y, z],
                [x + w, y, z],
                [x + w, y, z - length],
                [x, y, z - length],
            ],
            tint,
        );
    }
    pub(super) fn block(&mut self, center: Point, size: Point, tint: u32) {
        let [x, y, z] = center;
        let [w, h, d] = size;
        self.panel(x - w / 2., y - h / 2., z + d / 2., w, h, tint);
        self.panel(x - w / 2., y - h / 2., z - d / 2., w, h, shade(tint));
        self.slab(x - w / 2., y + h / 2., z + d / 2., w, d, tint);
        // Projecting balconies and fixtures can now be seen from below.
        if self.layer == 1 && y - h * 0.5 > 0.05 {
            self.slab(x - w * 0.5, y - h * 0.5, z + d * 0.5, w, d, shade(tint));
        }
        for a in [x - w / 2., x + w / 2.] {
            self.quad(
                [
                    [a, y - h / 2., z + d / 2.],
                    [a, y + h / 2., z + d / 2.],
                    [a, y + h / 2., z - d / 2.],
                    [a, y - h / 2., z - d / 2.],
                ],
                shade(tint),
            );
        }
    }
}

pub(super) struct Vehicles([Range<u32>; Base::PLAYABLE.len()]);

impl Vehicles {
    pub fn range(&self, base: Base) -> Range<u32> {
        // The stock reference and B600 share the original coupe body.
        let index = Base::PLAYABLE.iter().position(|&b| b == base).unwrap_or(0);
        self.0[index].clone()
    }
}

// Art pack slots follow jh_art::VEHICLES independently of the selection order.
fn body_slot(base: Base) -> usize {
    match base {
        Base::Stock | Base::B600 | Base::Rally => 0,
        Base::Supercar => 1,
        Base::Suv => 2,
        Base::Drift => 3,
    }
}

#[cfg(test)]
pub(super) fn build(track: &Track) -> (Mesh, u32, Vehicles) {
    build_with_art(track, &crate::baked())
}

pub(super) fn build_with_art(track: &Track, art: &jh_art::Pack) -> (Mesh, u32, Vehicles) {
    let mut m = Mesh::default();
    // Sky gradient in clip space.
    let a = ([-1., 1., 0.], 0x6587af);
    let b = ([1., 1., 0.], 0x6587af);
    let c = ([1., 0.13, 0.], 0xffbb90);
    let d = ([-1., 0.13, 0.], 0xffbb90);
    for (p, n) in [a, b, c, a, c, d] {
        m.point(p, n);
    }
    m.panel(-1., -1., 0., 2., 1.13, 0xffbb90);
    // Imported districts stream in separate buffers. The sky and cars stay resident.
    if track.map.is_none() {
        practice_sky(&mut m, track);
        m.layer = 1;
        landscape(&mut m, track);
        circuit(&mut m, track);
        delineators(&mut m, track);
        district::build(&mut m, track, art);
    }
    let split = m.verts.len() as u32;
    let vehicles = Vehicles(std::array::from_fn(|index| {
        let start = m.verts.len() as u32;
        let base = Base::PLAYABLE[index];
        vehicle(&mut m, base, &art.bodies[body_slot(base)]);
        start..m.verts.len() as u32
    }));
    (m, split, vehicles)
}

fn practice_sky(m: &mut Mesh, track: &Track) {
    m.layer = 4;
    // Distant landscape is stationary, separate from the cycling road.
    for i in 0..64 {
        let edge = |k: i32| {
            let t = k as f32 * std::f32::consts::TAU / 64.;
            [-84. + t.cos() * 21., 66. + t.sin() * 21., -285.]
        };
        m.tri([-84., 66., -285.], edge(i), edge(i + 1), 0xffebbc);
    }
    for i in 0..5 {
        let x = -124. + i as f32 * 49.;
        m.panel(x, 46. + (i * 17 % 28) as f32, -252., 18., 1.1, 0xffddbb);
    }
    let peak = [13., 50., -225.];
    let start = m.verts.len();
    m.tri([-99., 0., -225.], peak, [139., 0., -225.], 0x786888);
    m.tri(peak, [139., 0., -224.], [31., 1., -224.], 0x64597e);
    for (x, y, u, v) in [
        (-22., 34., -5., 37.),
        (-5., 37., 0., 31.),
        (0., 31., 7., 36.),
        (7., 36., 17., 27.),
        (17., 27., 19., 36.),
        (19., 36., 45., 37.),
    ] {
        m.tri(
            [13., 50., -223.],
            [x, y, -223.],
            [u, v, -223.],
            if x < 7. { 0xffede1 } else { 0xe9bcc1 },
        );
    }
    m.tile(start, jh_art::MOUNTAINS, 96.);
    let turn = glam::Mat3::from_rotation_y(-track.points[0].yaw);
    for v in &mut m.verts {
        if v.layer == 4 {
            v.p = (turn * Vec3::from(v.p) * 4.).to_array();
        }
    }
}

fn vehicle(m: &mut Mesh, base: Base, body: &[jh_art::Point]) {
    let setup = base.setup();
    let black = 0x10182a;
    let (paint, plate) = match base {
        Base::Supercar => (0xff3338, "06-10"),
        Base::Suv => (0x23b199, "20-50"),
        Base::Rally => (0x3272e5, "04-19"),
        Base::Drift => (0xb259f4, "03-45"),
        Base::Stock | Base::B600 => (0xf3e6d0, "13-86"),
    };
    m.layer = 6;
    m.slab(-1.01, 0.045, 2.08, 2.28, 4.16, 0x27283c);
    // Separate hub-local pieces share the scene draw. The vertex layer indexes
    // the wheel poses in FL, FR, RL, RR order.
    // wheel_pose scales the tread and rim together to the active tire radius.
    let r = Car::WHEEL_RADIUS;
    for wheel in 0..4 {
        m.layer = 7 + wheel;
        let side = if wheel % 2 == 0 { -1. } else { 1. };
        let rim = |i: i32, x: f32, radius: f32| {
            let t = i as f32 * std::f32::consts::TAU / 12.;
            [side * x, radius * t.cos(), radius * t.sin()]
        };
        for i in 0..12 {
            // A whole number of repeats closes the tread without a seam.
            let a = i as f32 * 8. / 12.;
            let b = (i + 1) as f32 * 8. / 12.;
            m.uv_quad(
                [
                    rim(i, -0.115, r),
                    rim(i, 0.115, r),
                    rim(i + 1, 0.115, r),
                    rim(i + 1, -0.115, r),
                ],
                [[0., a], [1., a], [1., b], [0., b]],
                jh_art::RUBBER,
                0x22283b,
            );
            for x in [-0.115, 0.115] {
                m.tri(rim(i, x, r), rim(i + 1, x, r), rim(0, x, 0.), black);
            }
            m.tri(
                rim(i, 0.12, 0.21),
                rim(i + 1, 0.12, 0.21),
                rim(0, 0.12, 0.),
                if i % 2 == 0 { 0xb5b1a9 } else { 0x586277 },
            );
        }
    }
    m.layer = 2;
    if !body.is_empty() {
        for p in body {
            let (layer, material) = match p.material {
                jh_art::BRAKE_LIGHT => (3, 0),
                id => (2, id),
            };
            m.verts.push(Vertex {
                p: p.position,
                color: p.color,
                uv: p.uv,
                layer,
                material,
            });
        }
        return;
    }
    let body_start = m.verts.len();
    for s in [-1., 1.] {
        m.block([s * 1.04, 0.99, -0.31], [0.25, 0.11, 0.14], black);
        m.block([s * 1.08, 1.035, -0.31], [0.2, 0.11, 0.15], paint);
    }
    // Leave clearance for the steering arc, including the inside front tire
    // at full lock. Keep the original roof, bumpers and outer panel dimensions.
    let front = -Car::setup_hub_offset(&setup, 0)[1];
    let rear = -Car::setup_hub_offset(&setup, 2)[1];
    let gap = setup.wheel_radius_m + 0.06;
    for z in [front, rear] {
        m.block([0., 0.47, z], [0.80, 0.45, gap * 2.], black);
    }
    for (start, end) in [
        (-2.01, front - gap),
        (front + gap, rear - gap),
        (rear + gap, 2.01),
    ] {
        let mid = (start + end) * 0.5;
        m.block([0., 0.34, mid], [1.97, 0.17, end - start], DARK);
        let a = start.max(-1.975);
        let b = end.min(1.975);
        m.tiled_block(
            [0., 0.47, (a + b) * 0.5],
            [1.94, 0.44, b - a],
            paint,
            jh_art::PAINT,
            2.,
        );
    }
    m.tiled_block([0., 0.78, 0.], [1.94, 0.18, 3.95], paint, jh_art::PAINT, 2.);
    m.tiled_block([0., 0.81, 0.], [1.85, 0.25, 3.82], paint, jh_art::PAINT, 2.);
    // Recessed grille, running lights and turn indicators visible in rearward orbit.
    m.tiled_block(
        [0., 0.67, -1.982],
        [1.91, 0.21, 0.045],
        black,
        jh_art::METAL,
        0.36,
    );
    for side in [-1., 1.] {
        m.block([0.66 * side, 0.67, -2.01], [0.44, 0.14, 0.02], CREAM);
        m.block([0.79 * side, 0.38, -2.016], [0.23, 0.066, 0.02], 0xffa243);
    }
    m.block([0., 0.60, 1.97], [1.91, 0.31, 0.1], black);
    m.tiled_block(
        [0., 0.45, 2.02],
        [1.96, 0.07, 0.08],
        paint,
        jh_art::PAINT,
        2.,
    );
    if base == Base::Suv {
        // Flat tailgate, wraparound glass, vertical running lights and roof rails.
        m.tiled_block(
            [0., 0.94, 0.40],
            [1.94, 0.42, 3.20],
            paint,
            jh_art::PAINT,
            2.,
        );
        m.tiled_block(
            [0., 1.40, 0.52],
            [1.82, 0.52, 2.88],
            0x22354a,
            jh_art::GLASS,
            1.8,
        );
        m.tiled_block(
            [0., 1.70, 0.52],
            [1.90, 0.10, 3.03],
            CREAM,
            jh_art::PAINT,
            2.,
        );
        m.panel(-0.78, 1.50, 1.97, 1.56, 0.12, 0x37576a);
        for s in [-1., 1.] {
            for z in [-0.86, 0.36, 1.89] {
                m.block([s * 0.86, 1.4, z], [0.14, 0.52, 0.16], paint);
            }
            m.block([s * 0.74, 1.79, 0.52], [0.07, 0.09, 2.68], black);
            m.block([s * 0.80, 0.90, 2.015], [0.24, 0.64, 0.05], black);
            m.layer = 3;
            m.panel(s * 0.80 - 0.08, 0.64, 2.05, 0.16, 0.51, HOT);
            m.layer = 2;
        }
    } else {
        cabin(m, base, paint, black);
    }
    m.block([0., 0.542, 2.068], [0.44, 0.213, 0.01], CREAM);
    super::hud::label(m, plate, [-0.164, 0.588, 2.078], 0.017, -1., DARK);
    m.block([0.60, 0.24, 2.011], [0.19, 0.102, 0.12], 0x89889a);
    m.panel(0.52, 0.205, 2.08, 0.16, 0.07, black);
    if base == Base::Supercar {
        // Lower the beltline and roof while keeping the wheel openings intact.
        for vertex in &mut m.verts[body_start..] {
            vertex.p[1] -= (vertex.p[1] - 0.69).max(0.) * 0.40;
        }
        m.block([0., 0.24, 2.028], [1.94, 0.13, 0.12], black);
        for x in [-0.45, -0.15, 0.15, 0.45] {
            m.block([x, 0.23, 2.09], [0.045, 0.18, 0.08], 0x495065);
        }
    }
}

fn cabin(m: &mut Mesh, base: Base, paint: u32, black: u32) {
    m.tiled_quad(
        [
            [-0.9, 0.91, 1.38],
            [0.9, 0.91, 1.38],
            [0.7, 1.39, 0.49],
            [-0.7, 1.39, 0.49],
        ],
        paint,
        jh_art::PAINT,
        2.,
    );
    m.tiled_quad(
        [
            [-0.834, 0.95, 1.34],
            [0.834, 0.95, 1.34],
            [0.656, 1.36, 0.57],
            [-0.656, 1.36, 0.57],
        ],
        0x394760,
        jh_art::GLASS,
        1.65,
    );
    m.quad(
        [
            [-0.76, 1.12, 0.99],
            [0.666, 1.335, 0.64],
            [0.65, 1.36, 0.59],
            [-0.65, 1.36, 0.59],
        ],
        0x435065,
    );
    m.tiled_quad(
        [
            [-0.9, 0.9, -1.34],
            [0.9, 0.9, -1.34],
            [0.7, 1.39, -0.73],
            [-0.7, 1.39, -0.73],
        ],
        0x39556b,
        jh_art::GLASS,
        1.65,
    );
    m.tiled_block(
        [0., 1.39, -0.12],
        [1.4, 0.05, 1.24],
        paint,
        jh_art::PAINT,
        2.,
    );
    for s in [-1., 1.] {
        m.tiled_quad(
            [
                [s * 0.9, 0.91, 1.38],
                [s * 0.70, 1.39, 0.49],
                [s * 0.70, 1.39, -0.73],
                [s * 0.9, 0.91, -1.34],
            ],
            DARK,
            jh_art::GLASS,
            1.65,
        );
        if base == Base::Supercar {
            m.layer = 3;
            m.panel(s * 0.53 - 0.41, 0.64, 2.04, 0.82, 0.06, 0xff7961);
            m.layer = 2;
            continue;
        }
        let height = if base == Base::Drift { 0.38 } else { 0.10 };
        m.block(
            [s * 0.69, 0.903 + height / 2., 1.7],
            [0.07, height, 0.12],
            black,
        );
        m.block([s * 0.593, 0.63, 2.035], [0.61, 0.19, 0.04], 0x7f293b);
        m.layer = 3;
        for j in 0..3 {
            m.panel(
                s * (0.388 + j as f32 * 0.2) - 0.082,
                0.58,
                2.06,
                0.17,
                0.11,
                HOT,
            );
        }
        m.layer = 2;
    }
    match base {
        Base::Drift => {
            m.block([0., 1.31, 1.71], [2.16, 0.075, 0.34], DARK);
            for s in [-1., 1.] {
                m.block([s * 1.08, 1.31, 1.71], [0.045, 0.20, 0.42], 0xffba44);
            }
        }
        Base::Supercar => {
            for z in [1.43, 1.58, 1.73] {
                m.block([0., 0.95, z], [1.22, 0.045, 0.09], black);
            }
        }
        _ => m.block([0., 1.017, 1.71], [1.9, 0.054, 0.23], DARK),
    }
}

// Preserve the sampled driving surface, including the second deck at the crossover.
fn circuit(m: &mut Mesh, track: &Track) {
    let points = &track.points;
    for (i, p) in points.iter().enumerate() {
        let q = points[(i + 1) % points.len()];
        let u = Vec3::Y;
        let a = Vec3::new(p.x, p.y, p.z);
        let b = Vec3::new(q.x, q.y, q.z);
        let r = Vec3::new(p.yaw.cos(), 0., p.yaw.sin());
        let t = Vec3::new(q.yaw.cos(), 0., q.yaw.sin());
        let l = r * p.half_width;
        let k = t * q.half_width;
        let shade = if a.y < 1. && a.length() < 10. {
            0x373955
        } else {
            0x54566a
        };
        m.tiled_quad(
            [a - l, a + l, b + k, b - k].map(|v| v.to_array()),
            shade,
            jh_art::ASPHALT,
            5.,
        );
        let mut strip = |x: Vec3, y: Vec3, x2: Vec3, y2: Vec3, color| {
            m.quad([a + x, a + y, b + y2, b + x2].map(|v| v.to_array()), color);
        };
        if a.y > 0. {
            strip(
                -l - u * 0.75,
                l - u * 0.75,
                -k - u * 0.75,
                k - u * 0.75,
                0x373049,
            );
        }
        if i % 6 < 2 {
            strip(
                u * 0.02 - r * 0.065,
                u * 0.02 + r * 0.065,
                u * 0.02 - t * 0.065,
                u * 0.02 + t * 0.065,
                0xffdda1,
            );
        }
        for s in [-1., 1.] {
            let start = a + l * s;
            let end = b + k * s;
            if track.exit_open(start.x, start.z) || track.exit_open(end.x, end.z) {
                continue;
            }
            let edge = |side: Vec3, right: Vec3, x: f32, y: f32| side * s - right * (x * s) + u * y;
            let mut border = |x: f32, y: f32, x2: f32, y2: f32, tint| {
                strip(
                    edge(l, r, x, y),
                    edge(l, r, x2, y2),
                    edge(k, t, x, y),
                    edge(k, t, x2, y2),
                    tint,
                )
            };
            border(0., 0., 1.16, 0.015, 0x3d4554);
            border(1.16, 0.015, 1.32, 0.015, CREAM);
            border(
                0.25,
                0.02,
                0.98,
                0.02,
                if i % 4 < 2 { 0xe65546 } else { 0xefe4cb },
            );
            border(0., -0.75, 0., 0.77, 0x88869b);
            border(0., 0.77, -0.25, 0.77, 0xffdfba);
            border(-0.25, 0.77, -0.25, -0.75, 0x82657a);
            border(
                0.01,
                0.17,
                0.01,
                0.37,
                if i % 10 < 5 { 0xef5d36 } else { CREAM },
            );
        }
        for s in [-1., 1.] {
            let edge = a + l * s;
            if track.exit_open(edge.x, edge.z) {
                continue;
            }
            let outer = (q.yaw - p.yaw).sin() * s < 0.;
            if i % 7 == 0 && outer && (q.yaw - p.yaw).abs() > 0.001 {
                // Arrow on the outside of a bend points back to its apex.
                let along = r.cross(u);
                let at = |x: f32, y: f32, d: f32| {
                    (edge + (r * s + along * 0.36) * x + u * y + along * d + r * s * 0.87)
                        .to_array()
                };
                m.quad(
                    [
                        at(-1., 0.75, 0.),
                        at(1., 0.75, 0.),
                        at(1., 2.04, 0.),
                        at(-1., 2.04, 0.),
                    ],
                    DARK,
                );
                for x in [-0.44, 0.44] {
                    for y in [0.51, -0.51] {
                        m.quad(
                            [
                                at(x - 0.32, 1.4, 0.03),
                                at(x + 0.08, 1.4, 0.03),
                                at(x + 0.35, 1.4 + y, 0.03),
                                at(x - 0.05, 1.4 + y, 0.03),
                            ],
                            0xffbd38,
                        );
                    }
                }
            }
            if i % 15 == 0 && p.y > 1. && (p.distance - 120.).abs() > 18. {
                m.block(
                    (edge - r * s + u * (p.y * -0.5 - 0.36)).to_array(),
                    [1.28, p.y - 0.55, 1.28],
                    0xae95a0,
                );
            }
        }
        if i % 22 == 6 {
            for s in [-1., 1.] {
                let v = (b - a).normalize();
                let arrow = |x: f32, z: f32| (a + u * 0.027 + v * z + r * (s * x)).to_array();
                m.quad(
                    [
                        arrow(0., 0.42),
                        arrow(1.1, -0.72),
                        arrow(1.1, -0.21),
                        arrow(0., 0.99),
                    ],
                    0xf6deb8,
                );
            }
        }
        if i == 0 {
            for j in -16..16 {
                let row = (j & 1) as f32;
                let at = |x: f32, y: f32| {
                    (a + u * 0.036 + r * ((j as f32 + x) * 0.5) + (b - a) * ((row + y) * 0.36))
                        .to_array()
                };
                m.quad([at(0., 0.), at(0., 1.), at(1., 1.), at(1., 0.)], CREAM);
            }
        }
    }
}

// Small reflective posts give the eye a steady beat on the straights and
// inside bends. Measure spacing along the centerline, even across the lap seam.
fn delineators(m: &mut Mesh, track: &Track) {
    let count = (track.length / 10.).round() as usize;
    for i in 0..count {
        let distance = (i as f32 + 0.5) * track.length / count as f32;
        let p = track.sample(distance);
        let turn = (track.sample(distance + 0.5).yaw - p.yaw).sin();
        let right = Vec3::new(p.yaw.cos(), 0., p.yaw.sin());
        for side in [-1., 1.] {
            if turn * side < 0. {
                continue; // The outside rail already carries chevrons.
            }
            let base = Vec3::new(p.x, p.y, p.z) + right * side * (p.half_width + 0.125);
            if track.exit_open(base.x, base.z) {
                continue;
            }
            let mut band = |bottom: f32, top: f32, color| {
                let a = base + Vec3::Y * bottom;
                let b = base + Vec3::Y * top;
                let half = right * 0.085;
                m.quad(
                    [a - half, a + half, b + half, b - half].map(|v| v.to_array()),
                    color,
                );
            };
            band(0.75, 1.14, CREAM);
            band(1.14, 1.26, DARK);
            band(1.26, 1.44, if side < 0. { CREAM } else { 0xffb531 });
        }
    }
}

fn landscape(m: &mut Mesh, track: &Track) {
    use std::f32::consts::TAU;
    // Fog is evaluated per vertex, so use a grid even on a level infield.
    let start = m.verts.len();
    use simulation::District;
    // The land stops at the quay. Leave an open channel under both decks.
    for i in -175..42 {
        let x = i as f32 * 50.;
        for j in -98..60 {
            let z = j as f32 * 50.;
            if (-2650. ..-2100.).contains(&x) && (-1000. ..=-450.).contains(&z) {
                continue;
            }
            if (x >= District::SEA_WEST && z <= District::BEACH_NORTH) || (x >= -300. && z <= -550.)
            {
                continue;
            }
            if x >= District::BAY_WEST && z > District::BAY_NORTH && z <= District::BAY_SOUTH {
                continue;
            }
            let urban = ((-1675. ..-250.).contains(&x)
                && z <= -300.
                && z > District::BAY_SOUTH
                && (z <= -800. || x >= -1000.))
                || ((-2250. ..-400.).contains(&x) && z <= District::BAY_NORTH && z > -3100.);
            let tint = if urban {
                0x928d89
            } else if x < -3500. || x < -1024. && z < -448. {
                0x658554
            } else {
                0x8ea659
            };
            let tile = m.verts.len();
            if (-3500. ..-2700.).contains(&x) && (-1900. ..=0.).contains(&z) {
                for dx in [0., 25.] {
                    for dz in [0., -25.] {
                        m.slab(x + dx, -0.14, z + dz, 25., 25., tint);
                    }
                }
            } else {
                m.slab(x, -0.14, z, 50., 50., tint);
            }
            m.tile(
                tile,
                if urban {
                    jh_art::CONCRETE
                } else {
                    jh_art::GRASS
                },
                5.,
            );
        }
    }
    terrain::drape(m, start, 0.042);
    // Outer sea and a receding headland. The near quays retain their own
    // deeper water plane and the surf uses a separate foamy shoreline.
    for i in 0..48 {
        let x = -300. + i as f32 * 200.;
        for j in 0..18 {
            let z = -550. - j as f32 * 200.;

            m.slab(x, -4.05, z, 200., 200., 0x236789);
        }
    }
    for i in 0..81 {
        m.slab(
            -3000. + i as f32 * 150.,
            -4.2,
            -4000.,
            150.,
            5500.,
            0x25678a,
        );
    }
    for j in 0..69 {
        m.block(
            [-300., -2.1, -575. - 50. * j as f32],
            [1.5, 4., 50.],
            0x6a7785,
        );
    }
    group_static(m, start);
    race_flags(m, track);
    let mut seed = 317u32;
    let mut random = || {
        seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        seed as f32 / u32::MAX as f32
    };
    // Continuous ridgelines in the haze, progressively lower toward the
    // camera. Integer frequencies make the panorama meet at its seam.
    m.layer = 4;
    for (radius, base, phase, tint) in [
        (1310., 0.078, 0.13, 0xc79797),
        (1020., 0.051, 0.63, 0x9c8193),
        (775., 0.030, 0.32, 0x766f87),
    ] {
        let at = |k: usize| {
            let a = TAU * (k % 224) as f32 / 224.;
            let t = a + phase;
            // Sparse headlands in the east, open ocean to the north.
            let coast = ((a.sin() + 0.68) * 1.25).clamp(0., 1.);
            let h = base
                * coast
                * (1. - 0.79 * a.cos().max(0.))
                * (1.
                    + 0.28 * (3. * t).sin()
                    + 0.19 * (7. * t).cos()
                    + 0.14 * (13. * t).sin()
                    + 0.07 * (31. * t).cos()
                    + 0.032 * (67. * t).sin());
            [a.cos() * radius, h * radius, a.sin() * radius]
        };
        for i in 0..224 {
            let a = at(i);
            let b = at(i + 1);
            let floor = |v: Point| [v[0], -0.20 * radius, v[2]];
            for (p, col, u) in [
                (a, tint, i),
                (b, tint, i + 1),
                (floor(b), 0x5485a0, i + 1),
                (a, tint, i),
                (floor(b), 0x5485a0, i + 1),
                (floor(a), 0x5485a0, i),
            ] {
                // The last column is a whole number of repeats around the horizon.
                m.verts.push(Vertex {
                    p,
                    color: color(col),
                    layer: m.layer,
                    uv: [u as f32 / 28., 1. - p[1] / (radius * 0.23)],
                    material: jh_art::MOUNTAINS,
                });
            }
        }
    }
    m.layer = 1;
    let start = m.verts.len();
    for i in 0..1100 {
        let x = random() * 650. - 290.;
        let z = random() * 410. - 205.;
        if x < -240.
            || track.district.clearance(x, z) < 6.
            || track
                .points
                .iter()
                .any(|p| (p.x - x).powi(2) + (p.z - z).powi(2) < (p.half_width + 5.).powi(2))
        {
            continue;
        }
        let h = 3.5 + random() * 8.;
        if i % 25 == 0 {
            m.tiled_block(
                [x, h * 0.45, z],
                [8., h, 7.],
                0xc19a7f,
                jh_art::RURAL_WALL,
                2.5,
            );
            m.block([x, h * 0.95, z], [8.7, 0.6, 7.7], 0x404358);
            let low = h * 0.95 + 0.3;
            for side in [-1., 1.] {
                m.tiled_quad(
                    [
                        [x - 4.35, low, z + 3.85 * side],
                        [x + 4.35, low, z + 3.85 * side],
                        [x + 3., low + 1.85, z],
                        [x - 3., low + 1.85, z],
                    ],
                    if side < 0. { 0x464e6e } else { 0x657388 },
                    jh_art::ROOF,
                    2.,
                );
                m.tri(
                    [x + 4.35 * side, low, z - 3.85],
                    [x + 4.35 * side, low, z + 3.85],
                    [x + 3. * side, low + 1.85, z],
                    0x303b50,
                );
            }
            for n in [-1., 1.] {
                m.tiled_block(
                    [x + n * 4., h * 0.61, z],
                    [0.15, 1.55, 6.],
                    0x445671,
                    jh_art::GLASS,
                    1.5,
                );
                m.tiled_block(
                    [x, h * 0.61, z + n * 3.5],
                    [6., 1.55, 0.15],
                    0x445671,
                    jh_art::GLASS,
                    1.5,
                );
            }
            continue;
        }
        let pink = i % 4 == 1;
        let radius = if pink { 3.4 } else { h * 0.26 };
        m.tiled_block(
            [x, h * 0.2, z],
            [0.52, h * 0.52, 0.52],
            0x4f3946,
            jh_art::BARK,
            1.4,
        );
        m.slab(x - 1., -0.11, z + 2., radius * 1.4, 3., 0x547752);
        let ring = |k: i32| {
            let a = k as f32 * TAU / 6.;
            [x + a.cos() * radius, h * 0.47, z + a.sin() * radius]
        };
        let top = if pink { h * 0.47 + 2.3 } else { h };
        let tones = if pink {
            [0xffbac2, 0xe2879e, 0xf5a1b6]
        } else if i % 2 == 0 {
            [0x467f63, 0x275760, 0x3a6559]
        } else {
            [0x79944e, 0x406b4f, 0x56874c]
        };
        let crown = m.verts.len();
        for j in 0..6 {
            m.tri(ring(j), ring(j + 1), [x, top, z], tones[j as usize / 2]);
            m.tri(
                ring(j),
                ring(j + 1),
                [x, h * 0.28, z],
                if pink { 0xb96487 } else { 0x265359 },
            );
        }
        m.tile(crown, jh_art::FOLIAGE, 3.);
    }
    group_static(m, start);
}

// Scatter is random, while visibility batches are contiguous. Keep nearby
// geometry together, preserving the draw order within each 64 m square.
fn group_static(m: &mut Mesh, start: usize) {
    fn interleave(v: u32) -> u32 {
        let v = (v | v << 4) & 0x0f0f;
        let v = (v | v << 2) & 0x3333;
        (v | v << 1) & 0x5555
    }
    let (triangles, tail) = m.verts[start..].as_chunks_mut::<3>();
    debug_assert!(tail.is_empty());
    triangles.sort_by_cached_key(|tri| {
        let [x, _, z] = tri[0].p;
        let cell = |p: f32| interleave(((p + 8192.) / 64.) as u32);
        cell(x) | (cell(z) << 1)
    });
}

// Pairs of red and teal nobori (日本) mark the start/finish straight.
fn race_flags(m: &mut Mesh, track: &Track) {
    const PRINT: [u8; 15] = [127, 65, 65, 127, 65, 65, 127, 0, 8, 127, 28, 42, 73, 28, 8];
    for d in [6., 18., 32., 46., 60., 204., 218., 232.] {
        let p = track.sample(d);
        let right = Vec3::new(p.yaw.cos(), 0., p.yaw.sin());
        for side in [-1., 1.] {
            let pole = Vec3::new(p.x, p.y, p.z) + right * side * (p.half_width + 0.18);
            m.block((pole + Vec3::Y * 2.67).to_array(), [0.09, 5.42, 0.09], DARK);
            let at = |x: f32, y: f32| pole + right * (x + side * 0.74) + Vec3::Y * y;
            let mut rect = |x: f32, y: f32, w: f32, h: f32, depth: f32, color: u32| {
                let a = at(x, y) + right.cross(Vec3::Y) * depth;
                let b = a + right * w;
                m.quad(
                    [a, b, b + Vec3::Y * h, a + Vec3::Y * h].map(|v| v.to_array()),
                    color,
                );
            };
            rect(
                -0.74,
                1.55,
                1.48,
                3.64,
                0.,
                if side < 0. { 0xee4937 } else { 0x058b92 },
            );
            for (i, row) in PRINT.iter().enumerate() {
                for x in 0..7 {
                    if row & (64 >> x) != 0 {
                        rect(
                            (x as f32 - 3.5) * 0.145,
                            4.32 - i as f32 * 0.145,
                            0.145,
                            0.145,
                            0.015,
                            CREAM,
                        );
                    }
                }
            }
        }
    }
}

#[test]
fn unspun_tread_touches_the_road_for_each_profile() {
    for base in Base::PLAYABLE {
        let sim = simulation::Simulation::with_setup(base.setup()).unwrap();
        let mut mesh = Mesh::default();
        vehicle(&mut mesh, base, &[]);
        for i in 0..4 {
            let pose = super::wheel_pose(&sim.car, glam::Mat4::IDENTITY, i);
            let bottom = mesh
                .verts
                .iter()
                .filter(|v| v.layer == 7 + i as u32 && v.material == jh_art::RUBBER)
                .map(|v| pose.transform_point3(v.p.into()).y)
                .fold(f32::INFINITY, f32::min);
            assert!(
                bottom.abs() < 0.0001,
                "{base:?} wheel {i} tread at {bottom} m"
            );
        }
    }
}

#[test]
fn glb_body_replaces_only_the_shell_and_keeps_brakes_and_wheels_dynamic() {
    let triangle = |material| {
        [[0., 0.6, 1.], [0.5, 0.6, 1.], [0., 1., 1.]].map(|position| jh_art::Point {
            position,
            material,
            uv: [0.25, 0.5],
            color: [0.9, 0.4, 0.3],
        })
    };
    let body = [triangle(jh_art::PAINT), triangle(jh_art::BRAKE_LIGHT)].concat();
    let mut m = Mesh::default();
    vehicle(&mut m, Base::B600, &body);
    assert_eq!(
        m.verts.iter().filter(|v| matches!(v.layer, 2 | 3)).count(),
        body.len()
    );
    for (v, p) in m.verts.last_chunk::<6>().unwrap().iter().zip(&body) {
        assert_eq!((v.p, v.color, v.uv), (p.position, p.color, p.uv));
        let expected = if p.material == jh_art::BRAKE_LIGHT {
            (3, 0)
        } else {
            (2, jh_art::PAINT)
        };
        assert_eq!((v.layer, v.material), expected);
    }
    for layer in 7..=10 {
        assert!(
            m.verts
                .iter()
                .any(|v| v.layer == layer && v.material == jh_art::RUBBER)
        );
    }
}

#[test]
fn rally_shares_the_coupe_shell_without_displacing_other_body_slots() {
    for base in Base::PLAYABLE {
        let expected = if base == Base::Rally {
            Base::B600
        } else {
            base
        };
        assert_eq!(jh_art::VEHICLES[body_slot(base)], expected.id());
    }
    let paint = |base| {
        let mut mesh = Mesh::default();
        vehicle(&mut mesh, base, &[]);
        mesh.verts
            .into_iter()
            .find(|v| v.material == jh_art::PAINT)
            .unwrap()
            .color
    };
    assert_ne!(paint(Base::Rally), paint(Base::B600));
}

#[cfg(all(test, feature = "art-dev"))]
#[test]
fn editable_templates_import_with_paint_and_brake_lights_for_every_car() {
    let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../art/vehicles");
    for base in Base::PLAYABLE {
        let name = jh_art::VEHICLES[body_slot(base)];
        let path = root.join(name).join("template.glb");
        let body = jh_art::load_glb(&path, false).unwrap();
        let mut mesh = Mesh::default();
        vehicle(&mut mesh, base, &body);
        assert!(
            mesh.verts
                .iter()
                .any(|v| v.layer == 2 && v.material == jh_art::PAINT)
        );
        assert!(mesh.verts.iter().any(|v| v.layer == 3 && v.p[2] > 1.));
    }
}
