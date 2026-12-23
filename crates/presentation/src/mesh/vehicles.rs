//! Hand-authored sections in millimetres. The scene stores metres relative
//! to the ground below the centre of mass. The nose is always at negative Z.
use super::{Mesh, Point, Vertex};
use glam::Vec3;
use simulation::{Base, Car};
use std::f32::consts::TAU;

mod cabin;
mod exotic;
mod rotary;
mod shell;
mod stage;
mod trail;
mod trueno;
mod wheels;

type Mm = [i32; 3];
const INK: u32 = 0x101421;
const TRIM: u32 = 0x222837;
const CHROME: u32 = 0xd2dae2;
const STOP: u32 = 0xd82738;
const AMBER: u32 = 0xff9a32;
const ICE: u32 = 0xecfcff;
const SIDES: [i32; 2] = [-1, 1];

pub(super) fn vehicle(m: &mut Mesh, base: Base, body: &[jh_art::Point]) {
    let shell = match base {
        Base::B600 | Base::Stock => &trueno::BODY,
        Base::Supercar => &exotic::BODY,
        Base::Suv => &trail::BODY,
        Base::Rally => &stage::BODY,
        Base::Drift => &rotary::BODY,
    };
    let begin = m.verts.len();
    m.layer = 6;
    if body.is_empty() {
        shell.shadow(m);
    } else {
        // The supplied GLBs were laid out around the original footprint.
        m.slab(-1.01, 0.045, 2.08, 2.28, 4.16, 0x27283c);
    }
    wheels::build(m, base, !body.is_empty());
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
    // The two road cars have measured overhangs. Move the complete shell
    // and its shadow relative to the mass centre, leaving the hubs in place.
    let offset_mm = match base {
        Base::B600 => 2060 - (1000. * base.setup().nose_m).round() as i32,
        Base::Suv => 2330 - (1000. * base.setup().nose_m).round() as i32,
        _ => 0,
    };
    shell.build(m, base, offset_mm);
    match base {
        Base::B600 | Base::Stock => trueno::finish(m),
        Base::Supercar => exotic::finish(m),
        Base::Suv => trail::finish(m),
        Base::Rally => stage::finish(m),
        Base::Drift => rotary::finish(m),
    }
    if offset_mm != 0 {
        for v in &mut m.verts[begin..] {
            if matches!(v.layer, 2 | 3 | 6) {
                v.p[2] += 0.001 * offset_mm as f32;
            }
        }
    }
}

fn metres(p: Mm) -> Point {
    p.map(|a| a as f32 * 0.001)
}

fn shade(c: u32, factor: f32) -> u32 {
    [16, 8, 0].into_iter().fold(0, |rgb, shift| {
        let band = ((c >> shift) & 255) as f32;
        rgb | ((band * factor).round().min(255.) as u32) << shift
    })
}

fn quad(m: &mut Mesh, p: [Mm; 4], tint: u32) {
    m.quad(p.map(metres), tint);
}

fn gradient(m: &mut Mesh, p: [Mm; 4], colors: [u32; 4]) {
    for i in [0, 1, 2, 0, 2, 3] {
        m.point(metres(p[i]), colors[i]);
    }
}

fn face(m: &mut Mesh, z: i32, [x0, y0, x1, y1]: [i32; 4], c: u32) {
    quad(m, [[x0, y0, z], [x1, y0, z], [x1, y1, z], [x0, y1, z]], c);
}

fn side(m: &mut Mesh, x: i32, [z0, y0, z1, y1]: [i32; 4], c: u32) {
    quad(m, [[x, y0, z0], [x, y0, z1], [x, y1, z1], [x, y1, z0]], c);
}

fn brick(m: &mut Mesh, center: Mm, size: Mm, c: u32) {
    m.block(metres(center), metres(size), c);
}

// A rectangular bar between arbitrary endpoints, including window rubbers,
// blades, wing supports and the thin return on the sill.
fn bar(m: &mut Mesh, start: Mm, end: Mm, width: i32, depth: i32, tint: u32) {
    let a = Vec3::from(metres(start));
    let b = Vec3::from(metres(end));
    let dir = (b - a).normalize();
    let axis = if dir.x.abs() > 0.95 { Vec3::Z } else { Vec3::X };
    let across = dir.cross(axis).normalize();
    let normal = across.cross(dir);
    let w = across * (width as f32 * 0.0005);
    let h = normal * (depth as f32 * 0.0005);
    let ring = [w + h, -w + h, -w - h, w - h];
    for (i, p) in ring.into_iter().enumerate() {
        let q = ring[(i + 1) % 4];
        m.quad(
            [a + p, b + p, b + q, a + q].map(|v| v.to_array()),
            shade(tint, [1., 0.88, 0.76, 0.92][i]),
        );
    }
    for tip in [a, b] {
        m.quad(ring.map(|v| (tip + v).to_array()), tint);
    }
}

// Face-on projector, tail lamp or exhaust with a recessed centre.
fn lens(m: &mut Mesh, [x, y, z]: Mm, radius: i32, rim: u32, glass: u32) {
    let ring = |i: i32, r: i32| {
        let angle = i as f32 * TAU / 16.;
        [
            x + (angle.cos() * r as f32).round() as i32,
            y + (angle.sin() * r as f32).round() as i32,
            z,
        ]
    };
    let inner = radius * 3 / 4;
    for i in 0..16 {
        quad(
            m,
            [
                ring(i, radius),
                ring(i + 1, radius),
                ring(i + 1, inner),
                ring(i, inner),
            ],
            shade(rim, if i < 8 { 1. } else { 0.67 }),
        );
        m.tri(
            metres(ring(i, inner)),
            metres(ring(i + 1, inner)),
            metres([x, y, z]),
            glass,
        );
    }
}

fn plate(m: &mut Mesh, [x, y, z]: Mm, text: &str) {
    brick(m, [x, y, z - 6], [368, 190, 12], TRIM);
    face(m, z + 1, [x - 169, y - 83, x + 169, y + 83], 0xf9f6e9);
    face(m, z + 2, [x - 54, y + 48, x + 54, y + 61], 0x52706c);
    for s in SIDES {
        face(
            m,
            z + 2,
            [x + s * 133 - 7, y + 48, x + s * 133 + 7, y + 62],
            0x819298,
        );
    }
    crate::hud::label(
        m,
        text,
        metres([x - 133, y + 20, z + 3]),
        0.014,
        -1.,
        0x224745,
    );
}

fn mirrors(m: &mut Mesh, mount: Mm, [outer, y, z]: Mm, h: i32, c: u32) {
    for s in SIDES {
        let x = outer - h * 3 / 2;
        bar(
            m,
            [s * mount[0], mount[1], mount[2]],
            [s * (x + 35), y - 18, z],
            32,
            38,
            TRIM,
        );
        let profile = [
            [x, y - h / 3],
            [x + h / 4, y + h / 2],
            [outer - 22, y + h / 2],
            [outer, y + h / 5],
            [outer - 7, y - h / 3],
            [x + 34, y - h / 2],
        ];
        for i in 0..6 {
            let [a, b] = profile[i];
            let [u, v] = profile[(i + 1) % 6];
            let center = x + (outer - x) / 2;
            let front = |l, t| [s * ((l + center) / 2), (t + y) / 2, z - h * 2 / 3];
            let back = |l, t| [s * l, t, z + h / 3];
            quad(
                m,
                [front(a, b), front(u, v), back(u, v), back(a, b)],
                shade(c, [0.77, 1.09, 0.95, 0.77, 0.58, 0.63][i]),
            );
            m.tri(
                metres(front(a, b)),
                metres(front(u, v)),
                metres([s * center, y, z - h * 3 / 4]),
                c,
            );
            let glass = |l, t| back((4 * l + center) / 5, (4 * t + y) / 5);
            quad(m, [back(a, b), back(u, v), glass(u, v), glass(a, b)], INK);
            m.tri(
                metres(glass(a, b)),
                metres(glass(u, v)),
                metres(back(center, y)),
                if i < 3 { 0x91abba } else { 0x667d94 },
            );
        }
    }
}

// Stencil racing numbers on both doors. Reverse the baseline on the left
// flank so the numerals read correctly looking in from either side.
fn race_number(m: &mut Mesh, [x, y, z]: Mm, digits: &str, scale: i32, tint: u32) {
    let s = x.signum();
    let width = digits.len() as i32 * 4 - 1;
    for (i, digit) in digits.chars().enumerate() {
        let bits = match digit {
            '4' => 0o55711,
            '9' => 0o75717,
            _ => unreachable!(),
        };
        for j in 0..15 {
            if bits & (1 << (14 - j)) != 0 {
                let origin = z + s * (width * scale / 2 - (4 * i as i32 + j % 3) * scale);
                let top = y + scale * 5 / 2 - j / 3 * scale;
                side(m, x, [origin, top, origin - s * scale, top - scale], tint);
            }
        }
    }
}

#[cfg(test)]
mod tests;
