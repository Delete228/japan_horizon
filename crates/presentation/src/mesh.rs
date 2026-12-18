use super::Vertex;
use model::BLOCK;
type Point = [f32; 3];
const DARK: u32 = 0x182139;
const CREAM: u32 = 0xfff2d8;
const HOT: u32 = 0xff4537;
#[derive(Default)]
pub(super) struct Mesh {
    pub verts: Vec<Vertex>,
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
        });
    }
    fn tri(&mut self, a: Point, b: Point, c: Point, tint: u32) {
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
    fn block(&mut self, center: Point, size: Point, tint: u32) {
        let [x, y, z] = center;
        let [w, h, d] = size;
        self.panel(x - w / 2., y - h / 2., z + d / 2., w, h, tint);
        self.slab(x - w / 2., y + h / 2., z + d / 2., w, d, tint);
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

pub(super) fn build() -> (Mesh, u32) {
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
    for i in -10..10 {
        let x = i as f32 * 19.;
        let height = 9. + (i * i % 12) as f32;
        m.tri(
            [x - 19., -3., -170.],
            [x, height, -170.],
            [x + 32., -3., -170.],
            0x716082,
        );
    }
    coupe(&mut m);
    let split = m.verts.len() as u32;
    m.layer = 1;
    // Tile from +12 to -84, drawn in three consecutive instances.
    m.slab(-80., -0.2, 12., 160., BLOCK, 0x514763);
    m.slab(-5., 0., 12., 10., BLOCK, 0x41445b);
    for side in [-1., 1.] {
        m.slab(side * 4.35 - 0.06, 0.008, 12., 0.12, BLOCK, CREAM);
        m.slab(side * 1.68 - 0.045, 0.008, 12., 0.09, BLOCK, 0xe1ac72);
        for i in 0..16 {
            let z = 12. - i as f32 * 6.;
            m.slab(side * 1.68 - 0.055, 0.012, z, 0.11, 3., CREAM);
            m.block([side * 4.91, 0.33, z - 3.], [0.35, 0.66, 6.], 0x9293a4);
            m.block([side * 4.91, 0.98, z - 3.], [0.13, 0.11, 6.], 0xd6bead);
            m.block([side * 4.91, 0.81, z], [0.14, 0.32, 0.15], 0xa9a6b3);
            m.block([side * 4.78, 0.77, z], [0.14, 0.15, 0.09], 0xffb24b);
        }
        for i in 0..4 {
            let z = -3. - i as f32 * 24. + side * 3.;
            m.block([side * 5.15, 3.4, z], [0.11, 6.8, 0.11], DARK);
            m.block([side * 4.35, 6.8, z], [1.7, 0.115, 0.22], DARK);
            m.block([side * 3.89, 6.73, z], [0.8, 0.07, 0.24], 0xffda83);
        }
        for i in 0..12 {
            let z = 10. - i as f32 * 8.;
            let seed = (i * 7 + if side > 0. { 3 } else { 5 }) % 13;
            let floors = 3 + seed % 6;
            let x = side * (11.5 + (seed % 4) as f32);
            let h = floors as f32 * 2.7;
            let base = [0xb2949b, 0xa6a2b0, 0x766c89, 0xd5b398][seed as usize % 4];
            m.block([x, h / 2. - 3., z - 3.8], [6.4, h + 6., 7.6], base);
            m.block([x, h + 0.4, z - 4.], [3., 1., 3.], 0x8a8097);
            for j in 0..floors {
                let y = 1. + j as f32 * 2.7;
                for k in 0..4 {
                    let window = if (j * 3 + k + seed) % 7 == 0 {
                        0xffce87
                    } else {
                        0x484660
                    };
                    m.panel(x - 2.95 + k as f32 * 1.54, y, z + 0.01, 1.24, 1.36, window);
                    let a = x - side * 3.21;
                    let q = z - 0.38 - k as f32 * 1.8;
                    m.quad(
                        [
                            [a, y, q],
                            [a, y + 1.37, q],
                            [a, y + 1.37, q - 1.35],
                            [a, y, q - 1.35],
                        ],
                        window,
                    );
                }
                m.block([x, y - 0.29, z - 3.8], [6.7, 0.18, 7.8], 0x95869a);
            }
            if seed % 2 == 0 {
                let sx = x - side * 2.7;
                let sign = [0xec5948, 0x198b91, 0x394670][(seed % 3) as usize];
                m.block([sx, 5.7, z + 0.4], [1.35, 7.8, 0.45], sign);
                // A vertical sign with the Japanese characters for Japan.
                for j in 0..2 {
                    let y = 6.5 + j as f32 * 1.32;
                    m.panel(sx - 0.45, y, z + 0.65, 0.90, 0.11, CREAM);
                }
                for k in [-1., 1.] {
                    m.panel(sx + k * 0.4 - 0.05, 6.5, z + 0.65, 0.1, 1.35, CREAM);
                    m.quad(
                        [
                            [sx, 5.93, z + 0.65],
                            [sx, 5.69, z + 0.65],
                            [sx + k * 0.51, 5.04, z + 0.65],
                            [sx + k * 0.51, 5.27, z + 0.65],
                        ],
                        CREAM,
                    );
                }
                for (y, w) in [(7.15, 0.85), (5.91, 1.09), (5.07, 0.67)] {
                    m.panel(sx - w / 2., y, z + 0.66, w, 0.11, CREAM);
                }
                m.panel(sx - 0.06, 4.72, z + 0.66, 0.12, 1.53, CREAM);
            }
        }
    }
    (m, split)
}

fn coupe(m: &mut Mesh) {
    m.layer = 2;
    let black = 0x10182a;
    let paint = 0xf3e6d0;
    m.slab(-1.07, 0.018, 2.07, 2.32, 4.21, 0x27283c);
    for s in [-1., 1.] {
        for z in [-1.3, 1.32] {
            m.block([s * 0.823, 0.31, z], [0.25, 0.62, 0.65], black);
        }
        m.block([s * 1.04, 0.99, -0.31], [0.25, 0.11, 0.14], black);
        m.block([s * 1.08, 1.035, -0.31], [0.2, 0.11, 0.15], paint);
    }
    m.block([0., 0.56, 0.], [1.94, 0.62, 3.95], paint);
    m.block([0., 0.34, 0.02], [1.97, 0.17, 4.02], DARK);
    m.block([0., 0.81, 0.], [1.85, 0.25, 3.82], paint);
    m.block([0., 0.60, 1.97], [1.91, 0.31, 0.1], black);
    m.block([0., 0.45, 2.02], [1.96, 0.07, 0.08], paint);
    m.quad(
        [
            [-0.9, 0.91, 1.38],
            [0.9, 0.91, 1.38],
            [0.7, 1.39, 0.49],
            [-0.7, 1.39, 0.49],
        ],
        paint,
    );
    m.quad(
        [
            [-0.834, 0.95, 1.34],
            [0.834, 0.95, 1.34],
            [0.656, 1.36, 0.57],
            [-0.656, 1.36, 0.57],
        ],
        0x26354b,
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
    m.block([0., 1.39, -0.12], [1.4, 0.05, 1.24], paint);
    for s in [-1., 1.] {
        m.quad(
            [
                [s * 0.9, 0.91, 1.38],
                [s * 0.70, 1.39, 0.49],
                [s * 0.70, 1.39, -0.73],
                [s * 0.9, 0.91, -1.34],
            ],
            DARK,
        );
        m.block([s * 0.69, 0.953, 1.7], [0.07, 0.10, 0.12], black);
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
    m.block([0., 1.017, 1.71], [1.9, 0.054, 0.23], DARK);
    m.block([0., 0.542, 2.068], [0.44, 0.213, 0.01], CREAM);
    super::hud::label(m, "13-86", [-0.164, 0.588, 2.078], 0.017, -1., DARK);
    m.block([0.60, 0.24, 2.011], [0.19, 0.102, 0.12], 0x89889a);
    m.panel(0.52, 0.205, 2.08, 0.16, 0.07, black);
}
