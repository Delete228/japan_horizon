//! The practice district is generated once from the same road union as driving.
use super::{CREAM, DARK, HOT, Mesh, terrain};
use glam::Vec3;
use jh_art::Pack;
use simulation::{District, RoadKind, Track};
use std::f32::consts::TAU;
mod coast;
mod downtown;
mod harbor;
mod kit;
mod lod;
mod proving;
mod ridge;
mod skyline;
mod station;
mod streetlife;

fn point([x, z]: [f32; 2]) -> Vec3 {
    Vec3::new(x, 0., z)
}

fn quad(m: &mut Mesh, centre: Vec3, u: Vec3, v: Vec3, color: u32) {
    m.quad(
        [
            centre - u - v,
            centre + u - v,
            centre + u + v,
            centre - u + v,
        ]
        .map(|p| p.to_array()),
        color,
    );
}

// Hand-drawn seven-pixel shop lettering, with one quad per horizontal run.
const GAME: [[u8; 7]; 3] = [
    [37, 32, 126, 72, 8, 16, 32],
    [0, 0, 0, 127, 0, 0, 0],
    [8, 16, 16, 34, 33, 63, 65],
];
const CAMERA: [[u8; 7]; 3] = [
    [16, 16, 126, 18, 34, 34, 70],
    [2, 2, 36, 24, 28, 36, 64],
    [62, 0, 127, 1, 2, 4, 24],
];
const TV: [[u8; 7]; 3] = [
    [62, 0, 127, 8, 8, 16, 32],
    [32, 32, 32, 34, 36, 40, 48],
    [37, 32, 38, 56, 32, 32, 30],
];
const RADIO: [[u8; 7]; 3] = [
    [62, 0, 127, 1, 2, 4, 24],
    [37, 16, 65, 33, 2, 12, 48],
    [4, 4, 127, 12, 20, 36, 76],
];
const PC: [[u8; 7]; 2] = [[124, 66, 66, 124, 64, 64, 64], [62, 64, 64, 64, 64, 64, 62]];
const BOOKS: [[u8; 7]; 2] = [[8, 127, 8, 62, 34, 34, 62], [8, 127, 28, 42, 73, 28, 8]];
const YAMAMOTO: [[u8; 7]; 2] = [[8, 8, 73, 73, 73, 73, 127], [8, 127, 28, 42, 73, 28, 8]];

fn sign(m: &mut Mesh, at: Vec3, across: Vec3, glyphs: &[[u8; 7]], size: f32, color: u32) {
    let n = across.cross(Vec3::Y);
    let pitch = size / 7.;
    let h = size * glyphs.len() as f32 * 1.25;
    quad(
        m,
        at,
        across * (size * 0.67),
        Vec3::Y * (h * 0.5 + 0.15),
        color,
    );
    for (i, rows) in glyphs.iter().enumerate() {
        for (y, &bits) in rows.iter().enumerate() {
            let mut x = 0;
            while x < 7 {
                if bits & (64 >> x) == 0 {
                    x += 1;
                    continue;
                }
                let start = x;
                while x < 7 && bits & (64 >> x) != 0 {
                    x += 1;
                }
                let pos = at
                    + n * 0.025
                    + across * ((start + x) as f32 * 0.5 - 3.5) * pitch
                    + Vec3::Y
                        * ((glyphs.len() as f32 * 0.5 - i as f32 - 0.5) * size * 1.25
                            + (3. - y as f32) * pitch);
                quad(
                    m,
                    pos,
                    across * ((x - start) as f32 * pitch * 0.5),
                    Vec3::Y * (pitch * 0.51),
                    CREAM,
                );
            }
        }
    }
}

// A thin, closed balcony with a tinted glass guard and solid end panels.
// The local axes also serve rear facades, visible from the courtyards.
fn balcony(m: &mut Mesh, at: Vec3, facing: Vec3, half: f32, light: u32) {
    let u = Vec3::Y.cross(facing) * half;
    let up = Vec3::Y;
    let edge = at + facing * 1.27;
    quad(m, at + facing * 0.63, u, facing * 0.66, 0x675d65);
    quad(m, edge + up * 0.46, u, up * 0.56, light);
    quad(m, edge + up + facing * 0.05, u, up * 0.064, DARK);
    for side in [-1., 1.] {
        quad(
            m,
            at + u * side + up * 0.46 + facing * 0.63,
            facing * 0.64,
            up * 0.56,
            0x48566a,
        );
        quad(
            m,
            edge + u * (0.41 * side) + up * 0.45 + facing * 0.036,
            Vec3::Y.cross(facing) * 0.07,
            up * 0.49,
            DARK,
        );
    }
}

fn backstreet(
    m: &mut Mesh,
    centre: Vec3,
    facing: Vec3,
    w: f32,
    floors: usize,
    style: usize,
    window: u32,
) {
    let rear = centre - facing * (0.5 * w + 0.09);
    let u = Vec3::Y.cross(facing);
    let up = Vec3::Y;
    quad(
        m,
        rear + up * 1.37 - u * (w * 0.21),
        u * 1.13,
        up * 1.40,
        0x3e3d50,
    );
    quad(
        m,
        rear + up * 2.26 - u * (w * 0.21 + 0.49) - facing * 0.07,
        u * 0.36,
        up * 0.35,
        0x91a4a9,
    );
    for j in 0..=floors {
        let y = 1.96 + j as f32 * 3.1;
        for side in [-1., 1.] {
            if j == 0 && side < 0. {
                continue;
            }
            let centre = rear + u * (side * w * 0.22) + up * y;
            let tint = if (j + style).is_multiple_of(5) {
                0xffead1
            } else {
                0xb6c5d4
            };
            m.decal(centre, -u * (w * 0.15), up * 0.79, window, tint);
        }
        if j > 0 && style.is_multiple_of(3) {
            balcony(m, rear + up * (y - 1.), -facing, w * 0.38, 0x849499);
        }
    }
    // Condenser boxes and paired downpipes embedded in the side wall.
    if !style.is_multiple_of(3) {
        for i in 0..=1 {
            let p = centre + u * (w * 0.5 + 0.18) + facing * (1.6 * i as f32 - 2.1) + up * 2.85;
            m.block(
                p.to_array(),
                (facing.abs() * 0.77 + Vec3::splat(0.44) + up * 0.36).to_array(),
                0xa7a7a3,
            );
            quad(m, p + u * 0.25, facing * 0.28, up * 0.29, 0x4b5061);
        }
        quad(
            m,
            centre + u * (w * 0.5 + 0.06) - facing * 3. + up * 1.5,
            facing * 0.15,
            up * 1.6,
            0x766d70,
        );
    }
}

// Small, legible original in-world advertising. Glyphs are built in a
// temporary local XY plane, then placed flush with the oriented side wall.
fn lettering(m: &mut Mesh, at: Vec3, across: Vec3, text: &str, size: f32, tint: u32) {
    let start = m.verts.len();
    let left = -(text.len() as f32 * 4. - 1.) * size * 0.5;
    super::super::hud::label(m, text, [left, size * 2.5, 0.], size, -1., tint);
    for v in &mut m.verts[start..] {
        v.p = (at + across * v.p[0] + Vec3::Y * v.p[1]).to_array();
    }
}

/// The authored mesh has its origin on the ground at the back of the cabinet.
/// Replace just the front art, keeping the same GLB in both shopping districts.
fn vending_machine(m: &mut Mesh, at: Vec3, across: Vec3, front: u32, prop: &[jh_art::Point]) {
    let up = Vec3::Y;
    let out = across.cross(up);
    if prop.is_empty() {
        m.decal(
            at + up * 1.03 + out * 0.02,
            across * 0.72,
            up * 1.03,
            front,
            0xffffff,
        );
    }
    for p in prop {
        let [x, y, z] = p.position;
        let material = match p.material {
            jh_art::VENDING_ELECTRIC => front | crate::CLAMP,
            id => id,
        };
        m.verts.push(super::Vertex {
            p: (at + across * x + up * y + out * z).to_array(),
            color: p.color,
            layer: m.layer,
            uv: p.uv,
            material,
        });
    }
}

// Local front is +Z. Street corners and through-lanes expose both sides.
fn side_walls(m: &mut Mesh, w: f32, id: usize, high: bool, floors: usize, art: &Pack) {
    let style = &art.styles[usize::from(!high)];
    let up = Vec3::Y;
    for side in [-1., 1.] {
        let out = Vec3::X * side;
        let u = up.cross(out);
        let origin = out * (w * 0.5 + 0.035);
        let at = |z: f32, y: f32, d: f32| origin + Vec3::Z * z + up * y + out * d;
        let design = id / 17 + usize::from(side > 0.) * 3;
        let color = style.accents[design % style.accents.len()];
        let timber = if high { 0x303855 } else { 0x40292a };
        let full = !(high && matches!((id / 13) % 7, 0 | 3));
        let bay = w * if full { 0.20 } else { 0.10 };
        let z = if full { w * 0.21 } else { 0. };
        let lit = if design.is_multiple_of(3) {
            0xffecce
        } else {
            0xdfe4fc
        };
        // Window textures include the frame and mullions. Extra parallel
        // planes in front of or behind the glass fight at driving distances.
        m.decal(
            at(z, 1.97, 0.055),
            u * (bay - 0.11),
            up * 0.68,
            style.window,
            lit,
        );
        quad(
            m,
            at(z, 2.93, 0.16),
            u * (bay + 0.21),
            out * 0.201 - up * 0.09,
            timber,
        );
        if !high {
            for level in 0..=floors {
                let y = 1.7 + level as f32 * 3.18;
                for j in [-0.47, 0.47] {
                    quad(m, at(w * j, y, 0.021), u * 0.12, up * 1.72, timber);
                }
                quad(m, at(0., y + 1.5, 0.011), u * w * 0.5, up * 0.11, timber);
                if level > 0 {
                    for j in [-1., 1.] {
                        m.decal(
                            at(w * 0.15 * j, y, 0.055),
                            u * (w * 0.14),
                            up * 0.65,
                            style.window,
                            lit,
                        );
                    }
                }
            }
        } else {
            let height = if floors > 1 { 6.6 } else { 4.95 };
            let frame = at(-w * 0.055, height, 0.12);
            let title = ["8 BIT", "RADIO", "CINEMA", "HIFI", "RECORD", "ARCADE"][design % 6];
            let px =
                (w * 0.72 / (title.len() as f32 * 4.)).min(if floors > 1 { 0.55 } else { 0.31 });
            quad(m, frame, u * (w * 0.41), up * (px * 4.3), DARK);
            quad(
                m,
                frame + out * 0.028,
                u * (w * 0.40),
                up * (px * 3.9),
                color,
            );
            lettering(m, frame + out * 0.073, u, title, px, CREAM);
            for level in 2..floors {
                let y = 5.5 + 3.1 * level as f32;
                for j in [-1., 1.] {
                    let x = w * j * 0.155;
                    m.decal(
                        at(x, y, 0.055),
                        u * (w * 0.142),
                        up * 0.65,
                        style.window,
                        if (level + design).is_multiple_of(7) {
                            0xffe5b5
                        } else {
                            0xddeeff
                        },
                    );
                }
            }
        }
        let slot = at(-w * 0.31, 0., 0.036);
        if design.is_multiple_of(3) || high && side < 0. {
            vending_machine(m, slot, u, style.vending, &art.prop);
        } else {
            // Enamel poster showing a setting sun above layered peaks.
            let poster = slot + up * 1.37;
            quad(m, poster, u * 0.81, up * 1.02, 0xe8c99e);
            quad(m, poster + out * 0.02, u * 0.73, up * 0.93, color);
            let q = |x: f32, y: f32, d: f32| (poster + u * x + up * y + out * d).to_array();
            for i in 0..10 {
                let circle = |j: usize| {
                    let a = j as f32 * TAU / 10.;
                    q(0.22 + a.cos() * 0.31, 0.35 + a.sin() * 0.31, 0.04)
                };
                m.tri(q(0.22, 0.35, 0.04), circle(i), circle(i + 1), 0xffc45a);
            }
            m.tri(
                q(-0.70, -0.58, 0.06),
                q(-0.21, 0.26, 0.06),
                q(0.63, -0.58, 0.06),
                0x343454,
            );
            quad(
                m,
                poster - up * 0.73 + out * 0.05,
                u * 0.54,
                up * 0.051,
                CREAM,
            );
        }
        if high && floors > 1 {
            let px = if design.is_multiple_of(2) {
                &TV
            } else {
                &RADIO
            };
            sign(
                m,
                at(w * 0.42, 5.6, 0.27),
                u,
                px,
                (w * 0.10).min(1.21),
                0x123657,
            );
        }
    }
}

fn shop(m: &mut Mesh, w: f32, id: usize, high: bool, art: &Pack) {
    let look = &art.styles[usize::from(!high)];
    let centre = Vec3::ZERO;
    let facing = Vec3::Z;
    let u = Vec3::Y.cross(facing);
    let style = (id / 13) % 7;
    let floors = if high {
        if style == 0 { 1 } else { 3 + id % 8 }
    } else {
        usize::from(!id.is_multiple_of(3))
    };
    let h = 3.9 + floors as f32 * 3.1;
    let wall = look.walls[id % look.walls.len()];
    let accent = look.accents[id % look.accents.len()];
    let front = centre + facing * (w * 0.5);
    let at = |x: f32, y: f32, d: f32| front + u * x + Vec3::Y * y + facing * d;
    m.tiled_block(
        (centre + Vec3::Y * (h * 0.5 - 0.1)).to_array(),
        [w, h + 0.2, w],
        wall,
        look.wall,
        3.1,
    );
    backstreet(m, centre, facing, w, floors, style, look.window);
    side_walls(m, w, id, high, floors, art);

    // A 4:1 hanging sign, just outside the awning. Leave existing vertical
    // signs and names in place so not every store is the same business.
    if id.is_multiple_of(look.sign_every as usize) {
        let (y, offset, width) = if high {
            (
                3.42,
                if matches!(style, 0 | 3) { 1.9 } else { 0.24 },
                (w * 0.48).min(6.0),
            )
        } else {
            (2.84, 1.91, 3.4)
        };
        m.decal(
            at(0., y, offset),
            u * (width * 0.5),
            Vec3::Y * (width * 0.125),
            look.sign,
            0xffffff,
        );
    }

    if high {
        // Reflective glass, glowing displays and occasional closed metal shutters.
        let glow = [0xffbd77, 0x75f0ea, 0x9fb1ee, 0xff7ba1, 0xf7eb9c][(id / 9) % 5];
        let closed = id.is_multiple_of(6) && style != 0;
        if closed {
            quad(
                m,
                at(0., 1.85, 0.07),
                u * (w * 0.48),
                Vec3::Y * 1.69,
                0x718093,
            );
            for j in 0..9 {
                quad(
                    m,
                    at(0., 0.28 + 0.32 * j as f32, 0.14),
                    u * (w * 0.48),
                    Vec3::Y * 0.038,
                    0x39455b,
                );
            }
        } else {
            for j in -2..=2 {
                let x = j as f32 * w * 0.178;
                let tint = if j + 1 == (id % 3) as i32 {
                    0x8092ae
                } else {
                    0xffffff
                };
                m.decal(
                    at(x, 1.6, 0.09),
                    u * (w * 0.08),
                    Vec3::Y * 1.23,
                    look.window,
                    tint,
                );
                quad(m, at(x, 0.22, 0.09), u * (w * 0.08), Vec3::Y * 0.12, accent);
            }
        }
        if style == 0 || style == 3 {
            // Glazed corner and striped shop awning.
            quad(
                m,
                at(0., 3.34, 0.91),
                u * (w * 0.49),
                facing * 0.92 - Vec3::Y * 0.49,
                accent,
            );
            for k in -4..=4 {
                quad(
                    m,
                    at(w * 0.108 * k as f32, 3.39, 0.91),
                    u * (w * 0.022),
                    facing * 0.92 - Vec3::Y * 0.49,
                    CREAM,
                );
            }
            for side in [-1., 1.] {
                m.decal(
                    at(side * (w * 0.50 + 0.09), 1.58, -w * 0.19),
                    -facing * side * (w * 0.16),
                    Vec3::Y * 1.23,
                    look.window,
                    0xffffff,
                );
            }
        }
        let strip = if closed { 0x617088 } else { glow };
        for y in [3.25, 3.9] {
            quad(m, at(0., y, 0.14), u * (w * 0.49), Vec3::Y * 0.10, strip);
        }
        quad(
            m,
            at(0., 3.57, 0.13),
            u * (w * 0.49),
            Vec3::Y * 0.30,
            accent,
        );
        let panes = if style == 1 { 2 } else { 3 + (id / 5) % 5 };
        for j in 0..floors {
            let y = 5.5 + 3.1 * j as f32;
            if j == 0 && matches!(style, 0 | 4) {
                continue; // This floor is covered by the marquee.
            }
            if style == 1 || (style == 5 && j % 2 == 0) {
                balcony(
                    m,
                    at(0., y - 1.27, 0.04),
                    facing,
                    w * 0.46,
                    if style == 1 { 0x8fadbc } else { 0xc4af9c },
                );
            }
            let pitch = w * 0.87 / panes as f32;
            for k in 0..panes {
                let tint = if (id + j * 11 + k * 3).is_multiple_of(7) {
                    0xffddae
                } else {
                    [0xdfeeff, 0xacc1da, 0x96aac9][id % 3]
                };
                let dx = (k as f32 + 0.5 - panes as f32 * 0.5) * pitch;
                m.decal(
                    at(dx, y + 0.10, 0.09),
                    u * (pitch * 0.44),
                    Vec3::Y * 0.73,
                    look.window,
                    tint,
                );
            }
        }
        m.block(
            (centre + Vec3::Y * h).to_array(),
            [w + 0.45, 0.4, w + 0.45],
            0x65728a,
        );
        m.block(
            (centre + Vec3::Y * (h + 1.25)).to_array(),
            [w * 0.37, 2.4, w * 0.50],
            0xaaa9a8,
        );
        if style == 1 || style == 6 {
            // Penthouse setback with an overhanging cornice and rooftop service mast.
            let core = centre + Vec3::Y * (h + 2.55) - facing * (w * 0.10);
            m.tiled_block(
                core.to_array(),
                [w * 0.67, 5.2, w * 0.71],
                wall,
                look.wall,
                3.1,
            );
            m.block(
                (core + Vec3::Y * 2.68).to_array(),
                [w * 0.74, 0.32, w * 0.77],
                DARK,
            );
            quad(
                m,
                core + facing * (w * 0.37),
                u * (w * 0.29),
                Vec3::Y * 1.25,
                0x345674,
            );
            m.block(
                (core + Vec3::Y * 4.9).to_array(),
                [0.16, 4.5, 0.16],
                0x758492,
            );
            return;
        }
        if style == 0 || style == 4 {
            // Horizontal marquee with original local store names.
            let board = at(0., 5.6, 0.37);
            quad(m, board, u * (w * 0.49), Vec3::Y * 1.44, accent);
            let title = ["KITA MART", "NEKO CAFE", "HANA", "RETRO PC", "DISK"][id % 5];
            let px = (w * 0.88) / (title.len() * 4) as f32;
            let start = m.verts.len();
            super::super::hud::label(m, title, [-w * 0.44, px * 2.5, 0.], px, -1., CREAM);
            for v in &mut m.verts[start..] {
                v.p = (board + u * v.p[0] + Vec3::Y * v.p[1] + facing * 0.06).to_array();
            }
            return;
        }
        // A projecting blade sign reads from either direction along the street.
        let size = 1.45 + 0.20 * ((id / 7) % 5) as f32;
        let face = at(w * 0.35, 8.6 + (id % 4) as f32, size * 0.69);
        let glyphs: &[_] = match (id / 3) % 5 {
            0 => &GAME,
            1 => &CAMERA,
            2 => &TV,
            3 => &RADIO,
            _ => &PC,
        };
        for side in [-1., 1.] {
            sign(
                m,
                face + u * (side * 0.10),
                -facing * side,
                glyphs,
                size,
                accent,
            );
        }
        if id.is_multiple_of(3) {
            sign(
                m,
                at(-w * 0.36, h - 5.5, 0.20),
                u,
                if id.is_multiple_of(2) { &BOOKS } else { &PC },
                2.7,
                0x1c4773,
            );
        } else if id.is_multiple_of(2) {
            for s in [-1_f32, 1.] {
                quad(
                    m,
                    at(w * 0.475 * s, h * 0.5, 0.04),
                    u * 0.13,
                    Vec3::Y * (h * 0.5),
                    glow,
                );
            }
        }
    } else {
        // Timber lattice over shoji, a split noren and red paper lanterns.
        let fabric = look.accents[(id / 4) % look.accents.len()];
        for level in 0..=floors {
            let y = 1.62 + level as f32 * 3.15;
            let tint = if (id + level).is_multiple_of(4) {
                0x806569
            } else {
                0xffffff
            };
            for bay in -1..=1 {
                let dx = w * 0.88 / 3.;
                m.decal(
                    at(bay as f32 * dx, y, 0.09),
                    u * (dx * 0.5),
                    Vec3::Y * 1.10,
                    look.window,
                    tint,
                );
            }
        }
        quad(m, at(0., 1.5, 0.17), u * 2.35, Vec3::Y * 1.49, 0x241e2a);
        for i in -2..=2 {
            quad(
                m,
                at(i as f32 * 0.93, 2.36, 0.22),
                u * 0.435,
                Vec3::Y * 0.66,
                fabric,
            );
        }
        let eave = w * 0.54;
        quad(
            m,
            at(0., 3.4, 0.92),
            u * eave,
            facing * 0.95 - Vec3::Y * 0.46,
            0x374056,
        );
        quad(m, at(0., 2.90, 1.87), u * eave, Vec3::Y * 0.09, 0x262839);
        if style == 0 || style == 3 {
            for i in -4..=4 {
                quad(
                    m,
                    at(i as f32 * w * 0.105, 3.44, 0.92),
                    u * (w * 0.022),
                    facing * 0.95 - Vec3::Y * 0.46,
                    0xeac28a,
                );
            }
        } else {
            for side in [-1., 1.] {
                let lantern = at(side * 3., 2.58, 1.34);
                let hot = if id.is_multiple_of(3) {
                    0xffad42
                } else {
                    0xf14229
                };
                m.block(lantern.to_array(), [0.55, 0.78, 0.55], hot);
                m.block(
                    (lantern + Vec3::Y * 0.47).to_array(),
                    [0.41, 0.27, 0.41],
                    DARK,
                );
            }
        }
        let peak = h + if style == 4 {
            3.9
        } else {
            1.8 + 0.3 * (id % 5) as f32
        };
        let ridge_half = if style == 0 || style == 1 {
            eave
        } else {
            w * 0.32
        };
        for side in [-1., 1.] {
            let e = centre + Vec3::Y * h + facing * (eave * side);
            let ridge = centre + Vec3::Y * peak;
            m.tiled_quad(
                [
                    e - u * eave,
                    e + u * eave,
                    ridge + u * ridge_half,
                    ridge - u * ridge_half,
                ]
                .map(|p| p.to_array()),
                if side > 0. {
                    [0x52627e, 0x394059, 0x7f4334, 0x334e54][id % 4]
                } else {
                    0x394059
                },
                jh_art::ROOF,
                2.,
            );
            m.tri(
                (centre + Vec3::Y * h + u * (side * eave) + facing * eave).to_array(),
                (centre + Vec3::Y * h + u * (side * eave) - facing * eave).to_array(),
                (ridge + u * (side * ridge_half)).to_array(),
                0x30344a,
            );
        }
        sign(
            m,
            at(-w * 0.41, 1.84, 0.18),
            u,
            if id.is_multiple_of(2) {
                &BOOKS
            } else {
                &YAMAMOTO
            },
            0.74,
            fabric,
        );
    }
}

fn cap(m: &mut Mesh, at: Vec3, r: f32, tint: u32) {
    let edge = |i: usize| {
        let a = i as f32 * TAU / 24.;
        (at + Vec3::new(a.cos(), 0., a.sin()) * r).to_array()
    };
    for i in 0..24 {
        m.tri(at.to_array(), edge(i), edge(i + 1), tint);
    }
}

// Fill only the outside wedge at a continuous bend. The inside halves
// already overlap. Full circular caps are reserved for open ends.
fn bend(m: &mut Mesh, origin: Vec3, from: Vec3, to: Vec3, r: f32, color: u32) {
    let turn = from.cross(to).y;
    if turn.abs() < 0.0001 {
        return;
    }
    let side = turn.signum();
    let n = (turn.atan2(from.dot(to)).abs() * 5.).ceil() as usize;
    let edge = |i: usize| {
        let heading = from.lerp(to, i as f32 / n as f32).normalize();
        (origin + heading.cross(Vec3::Y) * side * r).to_array()
    };
    for i in 0..n {
        m.tri(origin.to_array(), edge(i), edge(i + 1), color);
    }
}

fn roads(m: &mut Mesh, d: &District) {
    use RoadKind::*;
    let up = Vec3::Y;
    let mut seed = 158395u32;
    let mut rand = || {
        seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        seed as f32 / u32::MAX as f32
    };
    for (index, road) in d.roads.iter().enumerate() {
        if road.is_flyover() {
            continue;
        }
        // Keep asphalt above dirt at junctions, without raising the tire contact plane.
        let surface = m.verts.len();
        let gravel = road.is_loose();
        let lift = if gravel { 0. } else { 0.016 };
        let mut a = point(road.a) + up * lift;
        let b = point(road.b) + up * lift;
        let r = road.half_width;
        let color = if gravel { 0xdbac7a } else { 0x545b70 };
        if road.is_pad() {
            proving::pad(m, a, b, r, gravel, color);
            continue;
        }
        if road.kind == Mile && a.x > -254. {
            a.x = -254.;
        } else if let Some(prev) = index
            .checked_sub(1)
            .and_then(|i| d.roads.get(i))
            .filter(|p| p.b == road.a && p.half_width == r && p.kind == road.kind)
        {
            bend(
                m,
                a,
                (point(prev.b) - point(prev.a)).normalize(),
                (b - a).normalize(),
                r,
                color,
            );
        } else {
            cap(m, a, r, color);
        }
        if !d
            .roads
            .get(index + 1)
            .is_some_and(|next| next.a == road.b && next.half_width == r && next.kind == road.kind)
        {
            cap(m, b, r, color);
        }
        let (material, scale) = if gravel {
            (jh_art::GRAVEL, 3.)
        } else {
            (jh_art::ASPHALT, 5.)
        };
        m.tile(surface, material, scale);
        let v = b - a;
        let f = v.normalize();
        let u = f.cross(up);
        let n = (v.length() / 18.).ceil() as usize;
        let half = v / (2. * n as f32);
        for i in 0..n {
            let at = a + half * (2. * i as f32 + 1.);
            let section = m.verts.len();
            quad(m, at, u * r, half, color);
            if gravel {
                // Parallel wheel ruts and scattered angular stones, flat against the surface.
                for s in [-1_f32, 1.] {
                    quad(m, at + u * (s * 1.1) + up * 0.006, u * 0.47, half, 0xf7cc93);
                }
            }
            m.tile(section, material, scale);
            if gravel {
                for _ in 0..(half.length() * if road.kind == Beach { 0.35 } else { 3. }) as usize {
                    let w = rand() * 0.10 + 0.032;
                    let depth = rand() * 0.16 + 0.045;
                    let lateral = (2. * rand() - 1.) * (r - 0.30);
                    let p = at + u * lateral + half * (2. * rand() - 1.) + up * 0.012;
                    let shades = if rand() < 0.45 {
                        [0xd9b888, 0xb78861]
                    } else {
                        [0xad7852, 0x906448]
                    };
                    let end = p + f * depth;
                    m.tri(
                        (p - u * w).to_array(),
                        (p + u * w).to_array(),
                        end.to_array(),
                        shades[0],
                    );
                    m.tri(
                        (p - u * w).to_array(),
                        (p + u * w).to_array(),
                        (p - f * depth * 0.5).to_array(),
                        shades[1],
                    );
                }
            }
        }
        if gravel || r > 20. || r < 4.1 {
            continue;
        }
        if road.kind == Proving {
            proving::link(m, a, b);
            continue;
        }
        if matches!(road.kind, Hill | Pass | Summit) {
            // A solid orange centerline, with bands of colored anti-skid
            // surfacing before the sharpest bends. Leave both junctions open.
            let first = index == 0 || d.roads[index - 1].kind != road.kind;
            let last = d
                .roads
                .get(index + 1)
                .is_none_or(|next| next.kind != road.kind);
            if !first && !last {
                quad(m, (a + b) * 0.5 + up * 0.025, u * 0.116, v * 0.5, 0xffad40);
                let next = d.roads[index + 1];
                let tangent = (point(next.b) - point(next.a)).normalize();
                if f.dot(tangent) < 0.977 && v.length() > 6. {
                    for j in 0..4 {
                        let at = a + v * (0.23 + j as f32 * 0.17) + up * 0.023;
                        for side in [-1., 1.] {
                            quad(
                                m,
                                at + u * side * (r * 0.5 - 0.32),
                                u * (r * 0.5 - 0.61),
                                f * 0.41,
                                0xac6552,
                            );
                        }
                    }
                }
            }
            continue;
        }
        for i in 0..(v.length() / 9.) as usize {
            let p = a + f * (4.5 + i as f32 * 9.) + up * 0.021;
            // Skip painted lane dividers wherever a side road joins.
            let junction = d.roads.iter().any(|other| {
                if other.is_flyover() && (p.z - District::CROSSING_Z).abs() < 24. {
                    return false;
                }
                let w = point(other.b) - point(other.a);
                other.gap(p.x, p.z)
                    < if matches!(other.kind, Mile | Electric | OldTown) {
                        9.
                    } else {
                        3.
                    }
                    && (other.half_width > 20. || f.dot(w.normalize()).abs() < 0.75)
            });
            if junction {
                continue;
            }
            quad(m, p, u * 0.13, f * 2.6, 0xffbf5f);
            if road.kind == Mile
                || road.kind == Arcade && r >= 7.5
                || road.kind == Harbor && r >= 9.
            {
                for s in [-1_f32, 1.] {
                    quad(
                        m,
                        p + u * (s * if road.kind == Arcade { 3.72 } else { 6. }),
                        u * 0.09,
                        f * 1.85,
                        CREAM,
                    );
                }
            }
        }
    }
}

fn curbs(m: &mut Mesh, d: &District) {
    for rail in &d.rails {
        if rail.flyover {
            continue;
        }
        let a = point(rail.a);
        let b = point(rail.b);
        let half = (b - a) * 0.5;
        let mid = (a + b) * 0.5;
        if District::open_ground(mid.x, mid.z) {
            continue;
        }
        let up = Vec3::Y;
        let mut out = half.normalize().cross(up);
        let test = mid + out * 0.15;
        if d.clearance(test.x, test.z) < 0. {
            out = -out;
        }
        let shops = matches!(rail.kind, RoadKind::Arcade | RoadKind::Temple);
        let city = District::in_town(mid.x, mid.z) || shops;
        let width = if shops {
            1.3
        } else if city {
            3.8
        } else {
            0.48
        };
        let h = if shops {
            0.105
        } else if city {
            0.038
        } else if rail.kind == RoadKind::Rural {
            0.31
        } else {
            0.47
        };
        let color = match rail.kind {
            RoadKind::Hill => 0xc7c5b2,
            RoadKind::Electric => 0x958b90,
            RoadKind::OldTown => 0xb19b8e,
            RoadKind::Gravel => 0x89604d,
            _ => 0x87909e,
        };
        quad(
            m,
            mid + up * (h - 0.16) * 0.5,
            half,
            up * (h + 0.16) * 0.5,
            0x656677,
        );
        // At acute junctions the outer corners can run into another road.
        let corner = |p: Vec3| {
            let mut step = width;
            while step > 0.05 {
                let q = p + out * step;
                if d.clearance(q.x, q.z) >= -0.05 {
                    return q;
                }
                step *= 0.5;
            }
            p
        };
        let [c, e] = [corner(b), corner(a)];
        let material = if city {
            jh_art::SIDEWALK
        } else {
            jh_art::CONCRETE
        };
        m.tiled_quad(
            [a, b, c, e].map(|p| (p + up * h).to_array()),
            color,
            material,
            2.,
        );
        if !city {
            m.quad(
                [e - up * 0.16, c - up * 0.16, c + up * h, e + up * h].map(|p| p.to_array()),
                color,
            );
        }
        if city {
            for (p, q) in [(a, e), (e, c), (c, b)] {
                m.quad(
                    [p - up * 0.08, q - up * 0.08, q + up * h, p + up * h].map(|v| v.to_array()),
                    0x756a6a,
                );
            }
        }
        quad(
            m,
            mid - out * 0.45 + up * 0.032,
            half,
            out * 0.1,
            if matches!(rail.kind, RoadKind::Gravel | RoadKind::Trail) {
                0x9c6540
            } else {
                CREAM
            },
        );
        if !city
            && half.length() > 2.
            && !matches!(
                rail.kind,
                RoadKind::Temple
                    | RoadKind::Arcade
                    | RoadKind::Harbor
                    | RoadKind::Fields
                    | RoadKind::Trail
            )
        {
            let pole = mid + out * 0.25;
            if District::in_town(pole.x, pole.z) || d.clearance(pole.x, pole.z) < 0.1 {
                continue;
            }
            if matches!(
                rail.kind,
                RoadKind::Hill | RoadKind::Pass | RoadKind::Summit
            ) {
                // White guardrail with paired amber reflectors near the mountain bends.
                quad(m, mid + up * 0.70 + out * 0.12, half, up * 0.11, 0xf5ede0);
                for side in [-1., 1.] {
                    quad(
                        m,
                        mid + half * (side * 0.61) + up * 0.69 + out * 0.10,
                        half.normalize() * 0.37,
                        up * 0.095,
                        0xf58d38,
                    );
                }
            }
            if matches!(rail.kind, RoadKind::Pass | RoadKind::Summit) {
                continue;
            }
            m.block((pole + up * 0.49).to_array(), [0.15, 1.05, 0.15], DARK);
            m.block((pole + up * 0.94).to_array(), [0.17, 0.20, 0.17], 0xffb347);
        }
    }
}

fn farmhouse(m: &mut Mesh, w: f32, id: usize, art: &Pack) {
    let style = &art.styles[2];
    let up = Vec3::Y;
    let z = Vec3::Z;
    let x = Vec3::X;
    let h = if id.is_multiple_of(3) { 3.6 } else { 6.1 };
    let eave = w * 0.59;
    let cedar = style.accents[(id / 5) % style.accents.len()];
    let tile = [0x304457, 0x514853, 0x674439, 0x40545a][id % 4];
    let plaster = style.walls[(id / 4) % style.walls.len()];
    m.tiled_block(
        [0., h * 0.5 - 0.1, 0.],
        [w, h + 0.2, w],
        plaster,
        style.wall,
        2.5,
    );
    m.tiled_block(
        [0., 0.55, 0.],
        [w + 0.11, 1.3, w + 0.11],
        cedar,
        jh_art::WOOD,
        2.,
    );
    let shop = id.is_multiple_of(style.sign_every as usize);
    if shop {
        m.decal(
            z * (w * 0.5 + 0.14) + up * 2.65,
            x * 1.6,
            up * 0.4,
            style.sign,
            0xffffff,
        );
    }
    let roof = up * h;
    let peak = roof + up * (0.24 * w);
    let ridge = x * (if id.is_multiple_of(2) { eave } else { w * 0.27 });
    for side in [-1., 1.] {
        let edge = roof + z * (eave * side);
        m.tiled_quad(
            [edge - x * eave, edge + x * eave, peak + ridge, peak - ridge].map(|p| p.to_array()),
            tile,
            jh_art::ROOF,
            2.,
        );
        m.tri(
            (roof + x * (side * eave) - z * eave).to_array(),
            (roof + x * (side * eave) + z * eave).to_array(),
            (peak + ridge * side).to_array(),
            if id.is_multiple_of(2) {
                plaster
            } else {
                0x242e3e
            },
        );
        quad(m, edge - up * 0.16, x * eave, up * 0.17, 0x232d38);
        for v in [z, x] {
            let u = v.cross(up);
            let face = v * (side * (w * 0.5 + 0.07));
            let tint = if side < 0. { 0xbac8da } else { 0xffffff };
            for i in -1..=1 {
                let bay = face + u * (i as f32 * w * 0.30);
                if shop && i == 0 && v == x && side < 0. {
                    vending_machine(m, bay, z, style.vending, &art.prop);
                    continue;
                }
                let centre = bay + up * 2.05;
                let right = u * (-side * w * 0.12);
                if i == 0 {
                    let start = m.verts.len();
                    quad(m, centre, right, up * 0.82, cedar);
                    m.tile(start, jh_art::WOOD, 2.);
                } else {
                    m.decal(centre, right, up * 0.82, style.window, tint);
                }
            }
            if h > 4. {
                quad(
                    m,
                    face + up * 3.4,
                    u * eave,
                    v * (side * 0.85) - up * 0.32,
                    tile,
                );
                for i in -1..=1 {
                    m.decal(
                        face + up * 4.70 + u * (i as f32 * w * 0.26),
                        u * (-side * w * 0.12),
                        up * 0.8,
                        style.window,
                        tint,
                    );
                }
            }
        }
    }
    m.block(peak.to_array(), [ridge.x * 2.08, 0.25, 0.35], 0x202f40);
    if h > 4. {
        balcony(m, up * 3.7 + z * w * 0.5, z, w * 0.4, cedar);
    }
}

fn building(m: &mut Mesh, plot: &simulation::Plot, art: &Pack) {
    let mut centre = point(plot.centre);
    let w = plot.width;
    let facing = point(plot.facing);
    let right = Vec3::Y.cross(facing);
    let mut low = f32::INFINITY;
    let mut high = f32::NEG_INFINITY;
    for a in [-1., 1.] {
        for b in [-1., 1.] {
            let p = centre + (facing * (a * plot.depth()) + right * (b * w)) * 0.5;
            let y = District::height(p.x, p.z);
            low = low.min(y);
            high = high.max(y);
        }
    }
    // Rigid, level floors. A stone plinth reaches the lowest downhill corner.
    centre.y = high;
    let start = m.verts.len();
    if high - low > 0.02 {
        m.tiled_block(
            [0., (low - high) * 0.5 - 0.12, 0.],
            [w + 0.06, high - low + 0.26, plot.depth() + 0.06],
            0x736955,
            jh_art::CONCRETE,
            2.,
        );
    }
    match plot.kind {
        RoadKind::Arcade if matches!(plot.id, 41000..=41002) => station::building(m, plot, art),
        RoadKind::Arcade if plot.id == 42000 => skyline::building(m, plot),
        RoadKind::Arcade if matches!(plot.id, 43000 | 43001) => downtown::screen(m, plot),
        RoadKind::Arcade | RoadKind::Temple | RoadKind::Harbor | RoadKind::Fields => {
            kit::building(m, plot, art)
        }
        RoadKind::Rural | RoadKind::Gravel | RoadKind::Hill => farmhouse(m, w, plot.id, art),
        _ => {
            let high =
                plot.kind == RoadKind::Electric || plot.kind == RoadKind::Mile && centre.x > -730.;
            shop(m, w, plot.id, high, art);
        }
    }
    // Bake a local +Z storefront into the same oriented plot as collision.
    let [x, z] = plot.facing;
    let rotation = glam::Quat::from_rotation_y(x.atan2(z));
    for vertex in &mut m.verts[start..] {
        vertex.p = (centre + rotation * Vec3::from_array(vertex.p)).to_array();
    }
}

fn courtyards(m: &mut Mesh, d: &District) {
    // Plazas, lanes and paved rear parking aprons sit beneath the street markings.
    let paving = m.verts.len();
    for i in 0..24 {
        for j in 0..18 {
            let x = -980. + i as f32 * 27.4;
            let z = -295. + j as f32 * 26.7;
            let tint = if z < 0. && x > -734. {
                0x868285
            } else {
                0x9c9083
            };
            m.slab(x, -0.06, z + 26.7, 27.4, 26.7, tint);
        }
    }
    m.tile(paving, jh_art::CONCRETE, 3.);
    for plot in &d.plots {
        let centre = point(plot.centre);
        if !District::in_town(centre.x, centre.z) {
            continue;
        }
        let v = point(plot.facing);
        let u = Vec3::Y.cross(v);
        let half = plot.width * 0.5;
        let door = centre - v * half;
        quad(
            m,
            centre - Vec3::Y * 0.038,
            u * (half + 0.76),
            v * (half + 0.86),
            0x726a69,
        );
        let lot = door - v * 3.5;
        if plot.id.is_multiple_of(4)
            && d.clearance(lot.x, lot.z) > 8.
            && !d.plots.iter().any(|p| {
                p.centre != plot.centre && point(p.centre).distance(lot) < p.width * 0.7 + 6.
            })
        {
            let at = lot - Vec3::Y * 0.029;
            let start = m.verts.len();
            quad(m, at, u * 5.8, v * 2.95, 0x656774);
            m.tile(start, jh_art::ASPHALT, 5.);
            for i in -2..=2 {
                quad(
                    m,
                    at + u * (2.65 * i as f32) + Vec3::Y * 0.014,
                    u * 0.062,
                    v * 2.45,
                    0xe1d9c0,
                );
            }
        }
    }
}

fn mile(m: &mut Mesh) {
    // Two lanes of opposing chevrons connect the skidpad and mile in both directions.
    for dir in [-1., 1.] {
        for x in [-220., -231., -242., -253., -264., -275.] {
            let at = Vec3::new(x, 0.04, -dir * 5.);
            for side in [-1., 1.] {
                quad(
                    m,
                    at + Vec3::Z * side,
                    Vec3::X * 0.64,
                    Vec3::Z * side - Vec3::X * dir * 1.6,
                    if dir < 0. { 0x6affa9 } else { 0xffc743 },
                );
            }
        }
    }
    for (x, accent) in [(-310., 0x19c89d), (-1919., HOT)] {
        for side in [-1., 1.] {
            m.block([x, 4.2, side * 13.3], [1., 8.4, 0.9], DARK);
            m.block([x, 3.9, side * 13.3], [1.1, 5.7, 1.], accent);
        }
        m.block([x, 8.2, 0.], [1.1, 1.95, 27.5], DARK);
        m.block([x, 7.24, 0.], [1.2, 0.2, 27.5], accent);
        let name = if x == -310. { "1 MILE" } else { "FINISH" };
        for dir in [-1., 1.] {
            let face = Vec3::X * dir;
            let start = m.verts.len();
            super::super::hud::label(m, name, [-4.6, 9.20, 0.], 0.4, -1., CREAM);
            for v in &mut m.verts[start..] {
                v.p = [x + dir * 0.74, v.p[1], -dir * v.p[0]];
            }
            quad(
                m,
                Vec3::new(x, 8.2, 0.) + face * 0.66,
                Vec3::Z * 5.3,
                Vec3::Y * 1.22,
                DARK,
            );
        }
        for i in 0..30 {
            let z = (i as f32 - 14.5) * 0.8;
            for j in 0..2 {
                let shade = if (i + j) % 2 == 0 { CREAM } else { DARK };
                m.block([x, 7.82 + 0.8 * j as f32, z], [1.2, 0.8, 0.8], shade);
                m.slab(x + (j as f32 - 1.) * 0.8, 0.047, z + 0.4, 0.8, 0.8, shade);
            }
        }
    }
}

fn zebra(m: &mut Mesh, centre: Vec3, dir: Vec3, r: f32) {
    let u = dir.cross(Vec3::Y);
    let count = (r - 0.95) as i32;
    let at = centre + Vec3::Y * 0.048;
    for i in -count..=count {
        quad(m, at + u * i as f32, u * 0.26, dir * 1.52, 0xf4e5cf);
    }
    let half = (count as f32 + 0.42) * 0.5;
    quad(m, at + dir * 2.65 + u * half, u * half, dir * 0.18, CREAM);
}

// Orient paint along each actual street, including angled intersections.
fn crossings(m: &mut Mesh, d: &District) {
    let mut mile = Vec::<f32>::new();
    for r in &d.roads {
        if !matches!(r.kind, RoadKind::Electric | RoadKind::OldTown) {
            continue;
        }
        let a = point(r.a);
        let b = point(r.b);
        let len = a.distance(b);
        for (p, dir) in [(a, (b - a) / len), (b, (a - b) / len)] {
            let mut distance = 0_f32;
            for other in &d.roads {
                let w = point(other.b) - point(other.a);
                let q = p - point(other.a);
                if (q - w * (q.dot(w) / w.length_squared()).clamp(0., 1.)).length() > 0.1 {
                    continue;
                }
                let angle = dir.cross(w.normalize()).length();
                if angle > 0.70 {
                    distance = distance.max((other.half_width + 2.8) / angle);
                }
            }
            if distance > 0. && len > distance + 6. {
                zebra(m, p + dir * distance, dir, r.half_width);
            }
            if p.z == 0. && r.half_width > 6. && mile.iter().all(|x| (x - p.x).abs() > 30.) {
                mile.push(p.x);
                for side in [-1., 1.] {
                    let v = Vec3::X * side;
                    zebra(m, p + v * 14., v, 12.5);
                }
            }
        }
    }
}

fn fences(m: &mut Mesh, d: &District) {
    for f in &d.fences {
        let a = point(f.a);
        let b = point(f.b);
        let at = (a + b) * 0.5;
        let arm = (a - b) * 0.5;
        let up = Vec3::Y;
        if f.kind == RoadKind::Fields {
            for h in [0.35, 0.8] {
                quad(m, at + up * h, arm, up * 0.09, 0x857965);
            }
            quad(m, at + up * 0.45, arm.normalize() * 0.14, up * 0.55, DARK);
            continue;
        }
        for (y, h, color) in [
            (0.45, 0.61, 0xa39d94),
            (1.17, 0.11, 0x56626d),
            (1.50, 0.06, 0x75858c),
        ] {
            quad(m, at + up * y, arm, up * h, color);
        }
        let n = (arm.length() / 1.8).ceil() as usize;
        for j in 0..n {
            let p = a.lerp(b, (j as f32 + 0.5) / n as f32);
            m.block((p + up * 0.76).to_array(), [0.20, 1.77, 0.20], 0x545b64);
        }
    }
}

// Cast the plinth from the actual uphill edge. Its bottom reaches below
// the lowest corner so neither landmark floats when seen from downslope.
const SITES: [(f32, f32, f32); 2] = [(-450., -321., 32.), (-818., 208., 26.)];
fn foundation(m: &mut Mesh, (x, z, w): (f32, f32, f32)) -> Vec3 {
    let mut high = f32::NEG_INFINITY;
    let mut low = f32::INFINITY;
    for a in [-0.5, 0., 0.5] {
        for b in [-0.5, 0., 0.5] {
            let y = District::height(x + a * w, z + b * w);
            high = high.max(y + 0.12);
            low = low.min(y - 0.26);
        }
    }
    m.tiled_block(
        [x, (high + low) * 0.5, z],
        [w, high - low, w],
        0x796e65,
        jh_art::CONCRETE,
        3.,
    );
    Vec3::new(x, high, z)
}

// Landmarks beyond the perimeter, high enough to navigate by.
fn landmarks(m: &mut Mesh) {
    let up = Vec3::Y;
    let [tower, pagoda] = SITES.map(|site| foundation(m, site));
    for n in 0..5 {
        let w = 13. - n as f32 * 1.3;
        let floor = pagoda + up * (n as f32 * 7.7);
        let roof = floor + up * 5.2;
        m.tiled_block(
            (floor + up * 2.7).to_array(),
            [w, 5.6, w],
            0xba3624,
            jh_art::WOOD,
            3.,
        );
        m.block(
            (floor + up * 3.4).to_array(),
            [w + 0.2, 2.5, w + 0.2],
            0xffcf8c,
        );
        for s in [-1_f32, 1.] {
            for a in [Vec3::X, Vec3::Z] {
                let b = a.cross(up);
                let edge = roof + a * s * w * 0.90;
                let peak = roof + a * s * w * 0.38 + up * 3.;
                m.tiled_quad(
                    [
                        edge - b * w * 0.90,
                        edge + b * w * 0.90,
                        peak + b * w * 0.38,
                        peak - b * w * 0.38,
                    ]
                    .map(|p| p.to_array()),
                    if s < 0. { 0x344055 } else { 0x495876 },
                    jh_art::ROOF,
                    2.,
                );
                quad(m, edge - up * 0.27, b * w * 0.9, up * 0.28, 0xa03225);
                for i in -2..=2 {
                    quad(
                        m,
                        floor + a * s * (w * 0.5 + 0.15) + b * w * i as f32 * 0.24 + up * 2.6,
                        b * 0.19,
                        up * 2.6,
                        0x9e2926,
                    );
                }
            }
        }
    }
    m.block((pagoda + up * 42.).to_array(), [0.7, 11., 0.7], 0xffbb51);

    let mast = m.verts.len();
    // Tapering radio mast with open lattice, two observation decks and striped aerial.
    for n in 0..14 {
        let tint = if n < 5 || n % 4 < 2 { 0xf54b26 } else { CREAM };
        let at = |j: usize, a: Vec3, b: Vec3| {
            let t = j as f32 / 14.;
            tower + up * (t * 106.) + (a + b) * (0.9 + 14. * (1. - t).powi(3))
        };
        for dir in [Vec3::X, Vec3::Z, -Vec3::X, -Vec3::Z] {
            let u = dir.cross(up);
            for side in [-1., 1.] {
                let a = at(n, dir, u * side);
                let b = at(n + 1, dir, u * side);
                let c = at(n + 1, dir, -u * side);
                quad(m, (a + b) * 0.5, (b - a) * 0.5, u * 0.45, tint);
                quad(m, (a + c) * 0.5, (c - a) * 0.5, up * 0.39, tint);
            }
        }
    }
    m.tile(mast, jh_art::METAL, 4.);
    for (y, w) in [(46., 18.), (84., 9.)] {
        m.block((tower + up * y).to_array(), [w, 5., w], CREAM);
        m.tiled_block(
            (tower + up * y).to_array(),
            [w + 0.3, 3., w + 0.3],
            0x395270,
            jh_art::GLASS,
            3.,
        );
    }
    for i in 0..6 {
        m.block(
            (tower + up * (107. + 3. * i as f32)).to_array(),
            [1.2, 3., 1.2],
            if i % 2 == 0 { HOT } else { CREAM },
        );
    }
}

// Raised paths, irrigation channels and flooded rows sit beneath the swept
// asphalt. The field grid is independent of the bends of the embankment.
fn paddies(m: &mut Mesh, d: &District) {
    let mut seed = 64793u32;
    for i in 0..21 {
        for j in 0..13 {
            let x = -985. - i as f32 * 31.;
            let z = -38. - j as f32 * 34.;
            seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
            let id = (seed >> 8) as usize;
            let tint = [0x83995d, 0xa8ae69, 0x718f56, 0x98ab60, 0xb8b66e, 0x87aaa1][id % 6];
            let crop = [0xa2b456, 0xc5bf6d, 0x8eab52, 0xb1bf57, 0xd0c579, 0x759851][id % 6];
            // Adjacent ribbons use the same endpoints on hills. Layered
            // coplanar quads here would fight at grazing angles.
            let y = -0.056;
            m.slab(x - 31., y, z, 31., 0.75, 0x6c8050);
            m.slab(x - 31., y, z - 32.8, 31., 1.2, 0x74999a);
            m.slab(
                x - 31.,
                y,
                z - 0.75,
                1.,
                32.05,
                if i % 3 == 0 { 0x8daaaa } else { 0x738744 },
            );
            let along = if id.is_multiple_of(3) {
                Vec3::Z
            } else {
                Vec3::X
            };
            let span = if along == Vec3::Z { 32.05 } else { 30. };
            let half = if along == Vec3::Z { 15. } else { 16.025 };
            let centre = Vec3::new(x - 15., y, z - 16.775);
            let width = span / 15.;
            let field = m.verts.len();
            for row in -7..=7 {
                let at = centre + along * (width * row as f32);
                quad(
                    m,
                    at,
                    along * (width * 0.5),
                    along.cross(Vec3::Y) * half,
                    if row % 2 == 0 { crop } else { tint },
                );
            }
            m.tile(field, jh_art::GRASS, 4.);
        }
    }
    // Low bunds and canals alongside the roadside settlements.
    for plot in &d.plots {
        if plot.kind != RoadKind::Rural {
            continue;
        }
        let centre = point(plot.centre);
        let v = point(plot.facing);
        let u = Vec3::Y.cross(v);
        let r = plot.width * 0.70;
        quad(m, centre - Vec3::Y * 0.034, u * r, v * r, 0xaa986d);
        quad(
            m,
            centre + v * r - Vec3::Y * 0.022,
            u * r,
            v * 0.67,
            0x749fa8,
        );
        quad(
            m,
            centre + v * r - Vec3::Y * 0.012,
            u * 1.56,
            v * 1.93,
            0xb6a08a,
        );
    }
    // Wooden distribution poles follow the farm lane with drooping wires.
    let mut last: Option<(Vec3, Vec3)> = None;
    for road in &d.roads {
        if road.kind != RoadKind::Rural {
            continue;
        }
        let a = point(road.a);
        let b = point(road.b);
        let u = (b - a).normalize().cross(Vec3::Y);
        let p = a + u * 11.4;
        if p.x > -990.
            || d.clearance(p.x, p.z) < 1.8
            || last.is_some_and(|(q, _)| q.distance(p) < 29.)
            || d.plots
                .iter()
                .any(|lot| point(lot.centre).distance(p) < lot.width * 0.72 + 0.6)
        {
            continue;
        }
        let top = p + Vec3::Y * 9.6;
        m.block(
            (p + Vec3::Y * 4.89).to_array(),
            [0.28, 10.1, 0.28],
            0x594f49,
        );
        quad(m, top, u * 1.66, Vec3::Y * 0.12, 0x3c3d49);
        if let Some((prev, old_axis)) = last {
            for side in [-1., 1.] {
                let at = |f: f32| {
                    prev.lerp(p, f)
                        + old_axis.lerp(u, f) * side
                        + Vec3::Y * (9.6 - f * (1. - f) * 3.3)
                };
                for i in 0..4 {
                    let start = at(i as f32 / 4.);
                    let end = at((i + 1) as f32 / 4.);
                    quad(
                        m,
                        (start + end) * 0.5,
                        (start - end) * 0.5,
                        Vec3::Y * 0.037,
                        0x353745,
                    );
                }
            }
        }
        last = Some((p, u));
    }
}

fn roadside_planting(m: &mut Mesh, d: &District) {
    // Irregular clusters of roadside sakura and windbreaks. Keep the paddies
    // and farmhouses visible through the gaps between the trees.
    for (i, road) in d.roads.iter().enumerate() {
        let farm = road.kind == RoadKind::Rural;
        if !farm && !matches!(road.kind, RoadKind::Gravel | RoadKind::Hill) {
            continue;
        }
        let a = point(road.a);
        let u = (point(road.b) - a).normalize().cross(Vec3::Y);
        let v = u.cross(Vec3::Y);
        for side in [-1., 1.] {
            let id = if side > 0. { i * 133 + 35 } else { i * 47 + 16 };
            if (farm && id % 9 < 5) || (road.kind == RoadKind::Hill && !id.is_multiple_of(5)) {
                continue;
            }
            let p = a + u * side * (road.half_width + 4. + (id % 6) as f32);
            if District::in_town(p.x, p.z)
                || d.clearance(p.x, p.z) < 4.5
                || d.plots
                    .iter()
                    .any(|lot| point(lot.centre).distance(p) < lot.width * 0.71 + 4.)
            {
                continue;
            }
            let up = Vec3::Y;
            let pink = id.is_multiple_of(5) && road.kind != RoadKind::Hill;
            let tints = if pink {
                [0xffc5b8, 0xe99591, 0xc6707c]
            } else if id.is_multiple_of(3) {
                [0xafba59, 0x82994e, 0x566f4b]
            } else {
                [0x759b65, 0x528061, 0x34504e]
            };
            let h = 2.2 + 0.31 * (id % 8) as f32;
            m.tiled_block(
                (p + up * (h * 0.5)).to_array(),
                [0.45, h + 0.34, 0.45],
                0x574646,
                jh_art::BARK,
                1.4,
            );
            quad(m, p + u * 0.84 - up * 0.025, u * 2.7, v * 1.44, 0x637345);
            for j in -1..=1 {
                let arm = v * (1.48 * j as f32) + u * (j as f32 * 0.73);
                let base = p + up * h;
                let b = base + arm + up * if j == 0 { 2.7 } else { 1.35 };
                quad(m, (base + b) * 0.5, (b - base) * 0.5, u * 0.18, 0x59463c);
                let ring = |k: usize| {
                    let angle = k as f32 * TAU / 6.;
                    (b + Vec3::new(angle.sin(), 0., angle.cos()) * 2.06).to_array()
                };
                let crown = m.verts.len();
                for k in 0..6 {
                    m.tri(
                        ring(k),
                        ring(k + 1),
                        (b + up * 1.52).to_array(),
                        tints[k / 3],
                    );
                    m.tri(ring(k), ring(k + 1), (b - up * 1.22).to_array(), tints[2]);
                }
                m.tile(crown, jh_art::FOLIAGE, 3.);
            }
        }
    }
}

fn mountain_forest(m: &mut Mesh, d: &District) {
    // Stagger the groves so bends alternate between wooded stretches and
    // open views over the southern valley. Keep tall branches off the road.
    let mut seed = 157913_u32;
    let mut random = || {
        seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        seed as f32 / u32::MAX as f32
    };
    for _ in 0..195 {
        let cx = -1305. - random() * 760.;
        let cz = -338. - random() * 495.;
        for _ in 0..10 {
            let x = cx + (random() - 0.5) * 65.;
            let z = cz + (random() - 0.5) * 65.;
            let h = 6.4 + 10. * random();
            let radius = 2.25 + random() * 1.5;
            if d.clearance(x, z) < radius + 0.8
                || d.plots.iter().any(|lot| {
                    (lot.centre[0] - x).hypot(lot.centre[1] - z) < lot.width * 0.71 + radius
                })
            {
                continue;
            }
            let shades = if random() < 0.23 {
                [0x809f61, 0x668456, 0x446a4f]
            } else {
                [0x426c54, 0x3b6355, 0x294f44]
            };
            let up = Vec3::Y;
            let p = Vec3::new(x, 0., z);
            // Two overlapping cedar whorls over a narrow trunk.
            m.tiled_block(
                (p + up * (h * 0.20)).to_array(),
                [0.45, h * 0.49, 0.45],
                0x523f3a,
                jh_art::BARK,
                1.4,
            );
            let crown = m.verts.len();
            for (bottom, top, scale) in [(0.29, 0.83, 1.), (0.54, 1., 0.75)] {
                let ring = |k: usize| {
                    let a = k as f32 * TAU / 5.;
                    [
                        x + a.cos() * scale * radius,
                        bottom * h,
                        z + a.sin() * scale * radius,
                    ]
                };
                for i in 0..5 {
                    m.tri(ring(i), ring(i + 1), [x, h * top, z], shades[i / 2]);
                }
                for i in 1..4 {
                    m.tri(ring(0), ring(i), ring(i + 1), 0x263e3e);
                }
            }
            m.tile(crown, jh_art::FOLIAGE, 3.);
        }
    }
}

fn greenery(m: &mut Mesh, d: &District) {
    let mut seed = 55891u32;
    let mut rand = || {
        seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        seed as f32 / u32::MAX as f32
    };
    for _ in 0..3400 {
        let x = -490. - rand() * 1950.;
        let z = rand() * 960. - 430.;
        if District::in_town(x, z)
            || (x > -985. && z.abs() < 275.)
            || (x <= -985. && x > -1640. && z < 0. && rand() < 0.84)
            || d.plots
                .iter()
                .any(|p| (x - p.centre[0]).hypot(z - p.centre[1]) < p.width * 0.71 + 4.)
        {
            continue;
        }
        let gap = d.clearance(x, z);
        if !(5. ..125.).contains(&gap) {
            continue;
        }
        let height = 4.8 + rand() * 8.;
        let radius = height * 0.29;
        let ring = |i: usize| {
            let a = i as f32 * TAU / 5.;
            [x + a.cos() * radius, height * 0.41, z + a.sin() * radius]
        };
        m.slab(
            x - radius * 0.5,
            -0.10,
            z + radius * 0.5,
            radius * 1.5,
            radius * 1.3,
            0x637f4d,
        );
        m.tiled_block(
            [x, height * 0.18, z],
            [0.52, height * 0.44, 0.52],
            0x4a3445,
            jh_art::BARK,
            1.4,
        );
        let crown = m.verts.len();
        let shades = if rand() < 0.16 {
            [0xf0adbb, 0xce788f]
        } else if rand() < 0.5 {
            [0x719451, 0x4d784d]
        } else {
            [0x427266, 0x25595b]
        };
        for i in 0..5 {
            m.tri(ring(i), ring(i + 1), [x, height, z], shades[i % 2]);
            m.tri(ring(i), ring(i + 1), [x, height * 0.25, z], 0x394d50);
        }
        m.tile(crown, jh_art::FOLIAGE, 3.);
    }
}

pub(super) fn build(m: &mut Mesh, track: &Track, art: &Pack) {
    let d = &track.district;
    let start = m.verts.len();
    let district_start = start;
    roads(m, d);
    terrain::drape(m, start, 0.006);
    let start = m.verts.len();
    courtyards(m, d);
    terrain::drape(m, start, 0.014);
    coast::build(m, d);
    harbor::build(m, d);
    downtown::build(m, d);
    streetlife::build(m, d);
    mile(m);
    for plot in d.plots.iter().filter(|p| p.is_landmark()) {
        building(m, plot, art);
    }
    landmarks(m);
    ridge::build(m, d);
    let start = m.verts.len();
    paddies(m, d);
    terrain::drape(m, start, 0.032);
    let start = m.verts.len();
    roadside_planting(m, d);
    greenery(m, d);
    mountain_forest(m, d);
    terrain::raise(m, start);
    super::group_static(m, district_start);
    let start = m.verts.len();
    curbs(m, d);
    crossings(m, d);
    fences(m, d);
    terrain::drape(m, start, 0.014);
    lod::roadside(m, start);
    lod::blocks(m, d, art);
}

#[test]
fn district_leaves_a_clear_exit_and_stays_within_scene_budget() {
    let track = Track::default();
    let (scene, split, _) = super::build(&track);
    println!("World triangles {}", split / 3);
    // Keep the immutable scene below 192 MiB in the single world buffer.
    assert!(split as usize * std::mem::size_of::<crate::Vertex>() <= 192 * 1024 * 1024);
    for v in &scene.verts[..split as usize] {
        let [x, y, z] = v.p;
        let deck = District::surface_height(x, y, z);
        let y = y - deck;
        if v.layer == 1 && x < -254. && y > 0.05 && y < 3. {
            assert!(
                track.district.deck_clearance(x, v.p[1], z) > -0.20,
                "overlapping road at {:?}",
                v.p
            );
        }
        if v.layer == 1 && (-286. ..-236.).contains(&x) && z.abs() < 12.45 {
            assert!(y <= 0.05, "exit obstructed at {:?}", v.p);
        }
    }
}

#[test]
fn every_building_has_four_grounded_collision_corners() {
    let track = Track::default();
    let mut mesh = Mesh::default();
    let art = crate::baked();
    for plot in &track.district.plots {
        mesh.verts.clear();
        building(&mut mesh, plot, &art);
        let normal = point(plot.facing);
        let tangent = Vec3::Y.cross(normal);
        let mut corners = [false; 4];
        for v in &mesh.verts {
            let relative = Vec3::from(v.p) - point(plot.centre);
            let x = relative.dot(tangent);
            let z = relative.dot(normal);
            let half = plot.width * 0.5;
            if relative.y < District::height(v.p[0], v.p[2]) + 0.02
                && (x.abs() - half).abs() < 0.04
                && (z.abs() - plot.depth() * 0.5).abs() < 0.04
            {
                corners[usize::from(x > 0.) * 2 + usize::from(z > 0.)] = true;
            }
            if (0.05..2.).contains(&(relative.y - District::height(v.p[0], v.p[2]))) {
                assert!(
                    x.abs() < half + 0.26 && z.abs() < plot.depth() * 0.5 + 0.26,
                    "obstruction outside {:?} at {:?}",
                    plot,
                    v.p
                );
            }
        }
        assert!(corners.into_iter().all(|c| c), "missing base at {:?}", plot);
    }
}

#[test]
fn asphalt_and_paint_follow_the_driving_surface() {
    let track = Track::default();
    let mut mesh = Mesh::default();
    roads(&mut mesh, &track.district);
    terrain::drape(&mut mesh, 0, 0.006);
    let mut error = 0_f32;
    let mut surfaces = [false; 2];
    // In particular, catch flat faces cutting through the mountain outside
    // a hairpin even when their three vertices are correctly elevated.
    for face in mesh.verts.as_chunks::<3>().0 {
        let mut centre = Vec3::ZERO;
        let mut lift = 0.;
        for v in face {
            let [x, y, z] = v.p;
            let metres = match v.material {
                jh_art::ASPHALT => {
                    surfaces[0] = true;
                    5.
                }
                jh_art::GRAVEL => {
                    surfaces[1] = true;
                    3.
                }
                _ => 0.,
            };
            if metres > 0. {
                assert!((v.uv[0] - x / metres).abs() < 0.0002);
                assert!((v.uv[1] - z / metres).abs() < 0.0002);
            }
            centre += Vec3::from(v.p) / 3.;
            lift += (y - District::height(x, z)) / 3.;
        }
        error = error.max((centre.y - lift - District::height(centre.x, centre.z)).abs());
    }
    assert!(error < 0.009, "road height error {error} m");
    assert_eq!(surfaces, [true; 2]);
}

#[test]
fn framed_windows_clear_the_wall_and_have_no_close_backing_planes() {
    let art = crate::baked();
    let mut mesh = Mesh::default();
    let width = 12.;
    for (district, style) in art.styles.iter().enumerate() {
        for id in [1, 14, 27, 41, 55, 68, 80] {
            mesh.verts.clear();
            if district == 2 {
                farmhouse(&mut mesh, width, id, &art);
            } else {
                shop(&mut mesh, width, id, district == 0, &art);
            }
            let triangles = mesh.verts.as_chunks::<3>().0;
            let window = style.window | crate::CLAMP;
            let mut count = 0;
            for pane in triangles.iter().filter(|f| f[0].material == window) {
                count += 1;
                let axis = if pane.iter().all(|v| v.p[0] == pane[0].p[0]) {
                    0
                } else {
                    2
                };
                let depth = pane[0].p[axis];
                assert!(depth.abs() - width * 0.5 >= 0.06);
                // Depth conflicts also occur between panes and decorative strips.
                // Probe the center of each rectangular pane in local space.
                let [a, b, c] = pane.map(|v| Vec3::from(v.p));
                let centre = (a.min(b).min(c) + a.max(b).max(c)) * 0.5;
                let covers = triangles
                    .iter()
                    .filter(|face| {
                        face.iter().all(|v| (v.p[axis] - depth).abs() < 0.04)
                            && [1, 2 - axis].into_iter().all(|i| {
                                face.iter().any(|v| v.p[i] < centre[i])
                                    && face.iter().any(|v| v.p[i] > centre[i])
                            })
                    })
                    .count();
                // Exactly two bounding boxes, corresponding to the pane's two triangles.
                assert_eq!(
                    covers, 2,
                    "overlap in district {district}, style {id} at {centre:?}"
                );
            }
            assert!(count >= 8);
        }
    }
}

#[test]
fn district_style_replaces_shop_sign_and_vending_front_in_place() {
    let mut art = crate::baked();
    let mut mesh = Mesh::default();
    let mut style = art.styles[0];
    style.sign = jh_art::OLD_SIGN;
    style.sign_every = 1;
    style.window = jh_art::OLD_WINDOW;
    style.wall = jh_art::OLD_WALL;
    style.vending = jh_art::VENDING_OLD;
    art.styles[0] = style;
    shop(&mut mesh, 14., 5, true, &art);
    for id in [style.sign, style.window, style.vending] {
        assert!(mesh.verts.iter().any(|v| v.material == id | crate::CLAMP));
    }
    assert!(mesh.verts.iter().any(|v| v.material == style.wall));
    art.styles[0].sign_every = 2;
    mesh.verts.clear();
    shop(&mut mesh, 14., 5, true, &art);
    assert!(
        !mesh
            .verts
            .iter()
            .any(|v| v.material == style.sign | crate::CLAMP)
    );
}

#[test]
fn landmarks_clear_the_playable_ground_and_stand_above_the_slope() {
    let track = Track::default();
    let mut mesh = Mesh::default();
    for site in SITES {
        let (x, z, w) = site;
        let top = foundation(&mut mesh, site).y;
        assert!(track.district.clearance(x, z) > w * 0.71);
        for dx in -(w as i32 / 2)..=(w as i32 / 2) {
            for dz in -(w as i32 / 2)..=(w as i32 / 2) {
                let (px, pz) = (x + dx as f32, z + dz as f32);
                assert!(!District::in_town(px, pz));
                assert!((0.08..1.95).contains(&(top - District::height(px, pz))));
            }
        }
    }
}
