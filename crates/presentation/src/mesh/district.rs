//! The practice district is generated once from the same road union as driving.
use super::{CREAM, DARK, HOT, Mesh};
use glam::Vec3;
use simulation::{District, RoadKind, Track};
use std::f32::consts::TAU;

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

fn shop(m: &mut Mesh, centre: Vec3, facing: Vec3, w: f32, id: usize, high: bool) {
    let u = Vec3::Y.cross(facing);
    let floors = if high {
        3 + id % 8
    } else {
        usize::from(!id.is_multiple_of(3))
    };
    let h = 3.9 + floors as f32 * 3.1;
    let wall = if high {
        [0xc8af98, 0xafbac3, 0xe4c8a1, 0xb88770, 0x788598, 0xeadbc3][id % 6]
    } else {
        [0x865345, 0x67423c, 0x81513e, 0x472f33][id % 4]
    };
    let accent = [0xe33d37, 0x137a8d, 0x4244ae, 0xe06629, 0xc83b72][id % 5];
    let front = centre + facing * (w * 0.5);
    let at = |x: f32, y: f32, d: f32| front + u * x + Vec3::Y * y + facing * d;
    // A paved strip fills the gap from the storefront to the public footpath.
    quad(
        m,
        at(0., 0.02, 1.8),
        u * (w * 0.54),
        facing * 1.85,
        0x806c70,
    );
    m.block((centre + Vec3::Y * (h * 0.5)).to_array(), [w, h, w], wall);
    if high {
        // Reflective glass, glowing displays and occasional closed metal shutters.
        let glow = [0xffbd77, 0x75f0ea, 0x9fb1ee, 0xff7ba1, 0xf7eb9c][(id / 9) % 5];
        let closed = id.is_multiple_of(6);
        quad(
            m,
            at(0., 1.85, 0.03),
            u * (w * 0.48),
            Vec3::Y * 1.69,
            if closed { 0x718093 } else { DARK },
        );
        if closed {
            for j in 0..9 {
                quad(
                    m,
                    at(0., 0.28 + 0.32 * j as f32, 0.08),
                    u * (w * 0.48),
                    Vec3::Y * 0.038,
                    0x39455b,
                );
            }
        } else {
            for j in -2..=2 {
                let x = j as f32 * w * 0.178;
                let glass = if j + 1 == (id % 3) as i32 {
                    0x263954
                } else {
                    glow
                };
                quad(m, at(x, 1.6, 0.07), u * (w * 0.08), Vec3::Y * 1.23, glass);
                quad(m, at(x, 0.90, 0.09), u * (w * 0.08), Vec3::Y * 0.16, accent);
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
        let panes = 3 + (id / 5) % 5;
        for j in 0..floors {
            let y = 5.5 + 3.1 * j as f32;
            quad(
                m,
                at(0., y, 0.025),
                u * (w * 0.45),
                Vec3::Y * 1.02,
                0x344667,
            );
            for s in [-1_f32, 1.] {
                quad(
                    m,
                    at(s * (w * 0.5 + 0.02), y, -w * 0.5),
                    facing * (w * 0.34),
                    Vec3::Y * 0.8,
                    0x36455a,
                );
            }
            let pitch = w * 0.87 / panes as f32;
            for k in 0..panes {
                let tint = if (id + j * 11 + k * 3).is_multiple_of(7) {
                    0xffcd91
                } else {
                    [0x6e91a9, 0x567187, 0x415269][id % 3]
                };
                let dx = (k as f32 + 0.5 - panes as f32 * 0.5) * pitch;
                quad(
                    m,
                    at(dx, y + 0.10, 0.05),
                    u * (pitch * 0.44),
                    Vec3::Y * 0.73,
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
        let fabric = [0x293965, 0x8e2433, 0x145c59, 0x492851][(id / 4) % 4];
        for level in 0..=floors {
            let y = 1.62 + level as f32 * 3.15;
            let glow = if (id + level).is_multiple_of(4) {
                0x593942
            } else {
                0xffcb86
            };
            quad(m, at(0., y, 0.05), u * (w * 0.44), Vec3::Y * 1.10, glow);
            for k in -7..=7 {
                quad(
                    m,
                    at(w * 0.06 * k as f32, y, 0.11),
                    u * 0.12,
                    Vec3::Y * 1.25,
                    wall,
                );
            }
            for offset in [-0.42, 0.42] {
                quad(
                    m,
                    at(0., y + offset, 0.12),
                    u * (w * 0.45),
                    Vec3::Y * 0.065,
                    wall,
                );
            }
        }
        quad(m, at(0., 1.5, 0.17), u * 2.35, Vec3::Y * 1.49, 0x241e2a);
        for i in -2..=2 {
            quad(
                m,
                at(i as f32 * 0.93, 2.36, 0.38),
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
        for side in [-1., 1.] {
            let lantern = at(side * 3., 2.24, 1.39);
            let hot = if id.is_multiple_of(3) {
                0xffad42
            } else {
                0xf14229
            };
            m.block(lantern.to_array(), [0.60, 0.97, 0.60], hot);
            m.block(
                (lantern + Vec3::Y * 0.61).to_array(),
                [0.41, 0.27, 0.41],
                DARK,
            );
        }
        for side in [-1., 1.] {
            let e = centre + Vec3::Y * h + facing * (eave * side);
            let ridge = centre + Vec3::Y * (h + 2.7);
            m.quad(
                [
                    e - u * eave,
                    e + u * eave,
                    ridge + u * (w * 0.32),
                    ridge - u * (w * 0.32),
                ]
                .map(|p| p.to_array()),
                if side > 0. { 0x52627e } else { 0x394059 },
            );
            m.tri(
                (centre + Vec3::Y * h + u * (side * eave) + facing * eave).to_array(),
                (centre + Vec3::Y * h + u * (side * eave) - facing * eave).to_array(),
                (ridge + u * (side * w * 0.32)).to_array(),
                0x30344a,
            );
        }
        sign(
            m,
            at(-w * 0.42, 2.01, 1.94),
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

fn roads(m: &mut Mesh, d: &District) {
    use RoadKind::*;
    let up = Vec3::Y;
    for road in &d.roads {
        // Keep asphalt above dirt at junctions, without raising the tyre contact plane.
        let lift = if road.kind == Gravel { 0. } else { 0.016 };
        let mut a = point(road.a) + up * lift;
        let b = point(road.b) + up * lift;
        let r = road.half_width;
        let gravel = road.kind == Gravel;
        let color = if gravel { 0xc28f61 } else { 0x484f62 };
        if road.kind == Mile && a.x > -254. {
            a.x = -254.;
        } else {
            cap(m, a, r, color);
        }
        cap(m, b, r, color);
        let v = b - a;
        let f = v.normalize();
        let u = f.cross(up);
        let n = (v.length() / 18.).ceil() as usize;
        let half = v / (2. * n as f32);
        for i in 0..n {
            let at = a + half * (2. * i as f32 + 1.);
            quad(m, at, u * r, half, color);
            if gravel {
                // Parallel wheel ruts and scattered angular stones, flat against the surface.
                for s in [-1_f32, 1.] {
                    quad(m, at + u * (s * 1.1) + up * 0.006, u * 0.47, half, 0xd6a775);
                }
                for k in 0..25 {
                    let p = at
                        + u * ((k * 17 % 29) as f32 / 15. - 1.) * (r - 0.3)
                        + half * ((k * 13 % 31) as f32 / 16. - 1.)
                        + up * 0.012;
                    m.tri(
                        p.to_array(),
                        (p + u * 0.18).to_array(),
                        (p + f * 0.32).to_array(),
                        if k % 2 == 0 { 0x9b6949 } else { 0xe0b783 },
                    );
                }
            }
        }
        if gravel || r > 20. {
            continue;
        }
        for i in 0..(v.length() / 9.) as usize {
            let p = a + f * (4.5 + i as f32 * 9.) + up * 0.021;
            // Skip painted lane dividers wherever a side road joins.
            let junction = d.roads.iter().any(|other| {
                let w = point(other.b) - point(other.a);
                let q = p - point(other.a);
                let dist = (q - w * (q.dot(w) / w.length_squared()).clamp(0., 1.)).length();
                dist < other.half_width
                    + if matches!(other.kind, Mile | Electric | OldTown) {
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
            if road.kind == Mile {
                for s in [-1_f32, 1.] {
                    quad(m, p + u * (s * 6.), u * 0.09, f * 1.85, CREAM);
                }
            }
        }
    }
}

fn curbs(m: &mut Mesh, d: &District) {
    for (i, rail) in d.rails.iter().enumerate() {
        let a = point(rail.a);
        let b = point(rail.b);
        let half = (b - a) * 0.5;
        let mid = (a + b) * 0.5;
        let up = Vec3::Y;
        let mut out = half.normalize().cross(up);
        let test = mid + out * 0.15;
        if d.clearance(test.x, test.z) < 0. {
            out = -out;
        }
        let city = mid.x >= -975. && !matches!(rail.kind, RoadKind::Gravel | RoadKind::Rural);
        let width = if city { 3.8 } else { 0.48 };
        let h = if city { 0.19 } else { 0.47 };
        let color = match rail.kind {
            RoadKind::Electric => 0x958b90,
            RoadKind::OldTown => 0xb19b8e,
            RoadKind::Gravel => 0x89604d,
            _ => 0x87909e,
        };
        quad(
            m,
            mid + up * (h * 0.5),
            half,
            up * (h * 0.5 + 0.10),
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
        m.quad(
            [a, b, corner(b), corner(a)].map(|p| (p + up * h).to_array()),
            color,
        );
        quad(
            m,
            mid - out * 0.45 + up * 0.032,
            half,
            out * 0.1,
            if rail.kind == RoadKind::Gravel {
                0x9c6540
            } else {
                CREAM
            },
        );
        if half.length() > 2. {
            let pole = mid + out * 0.25;
            if d.clearance(pole.x, pole.z) < 0.1 {
                continue;
            }
            if city && mid.x < -340. && i.is_multiple_of(3) {
                let post = mid + out * 1.45;
                if d.clearance(post.x, post.z) > 0.25 {
                    m.block((post + up * 3.6).to_array(), [0.18, 7.2, 0.18], DARK);
                    let arm = out.abs() * 2.15 + Vec3::splat(0.18);
                    let lamp = post + up * 7. - out;
                    m.block(lamp.to_array(), arm.to_array(), DARK);
                    m.block(
                        (lamp - out * 0.65 - up * 0.18).to_array(),
                        (out.abs() + Vec3::splat(0.26)).to_array(),
                        0xffe799,
                    );
                }
            }
            m.block((pole + up * 0.49).to_array(), [0.15, 1.05, 0.15], DARK);
            m.block((pole + up * 0.94).to_array(), [0.17, 0.20, 0.17], 0xffb347);
        }
    }
}

fn shopping_streets(m: &mut Mesh, d: &District) {
    use RoadKind::*;
    let mut plots: Vec<(Vec3, f32)> = Vec::new();
    for road in &d.roads {
        if !matches!(road.kind, Electric | OldTown | Mile) {
            continue;
        }
        let a = point(road.a);
        let v = point(road.b) - a;
        let u = v.normalize().cross(Vec3::Y);
        for i in 0..(v.length() / 21.) as usize {
            let pos = a + v.normalize() * (10.5 + i as f32 * 21.);
            if !(-965. ..=-340.).contains(&pos.x) {
                continue;
            }
            for s in [-1_f32, 1.] {
                // Hash the plot position so opposite rows do not alternate in lockstep.
                let id = (pos.x.to_bits()
                    ^ pos.z.to_bits().rotate_left(11)
                    ^ s.to_bits().rotate_left(9))
                .wrapping_mul(0x9e3779b1)
                .rotate_left(5) as usize
                    % 10007;
                let w = 15. + (id % 5) as f32;
                let centre = pos + u * s * (road.half_width + w * 0.5 + 5.2);
                if d.clearance(centre.x, centre.z) < w * 0.72
                    || plots.iter().any(|&(other, width)| {
                        (other - centre).abs().max_element() < (width + w) * 0.55
                    })
                {
                    continue;
                }
                let high = road.kind == Electric || road.kind == Mile && centre.x > -730.;
                shop(m, centre, -u * s, w, id, high);
                plots.push((centre, w));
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

// Paint zebra crossings at the mouths of all connected city streets.
// Keep side approaches clear of the mile's wider carriageway.
fn crossings(m: &mut Mesh) {
    for x in [-370., -550., -740., -930.] {
        for z in [-240., -120., 0., 145.] {
            let centre = Vec3::new(x, 0.048, z);
            let mile = z == 0.;
            let south_link = x == -370. || x == -930.;
            if z == 145. && !south_link && x != -550. {
                continue;
            }
            let arms = [
                (-Vec3::X, x > -930. || mile),
                (Vec3::X, x < -370. || mile),
                (-Vec3::Z, z > -240. && (z <= 0. || south_link)),
                (Vec3::Z, z < 0. || (mile && south_link)),
            ];
            for (dir, open) in arms {
                if !open {
                    continue;
                }
                let u = dir.cross(Vec3::Y);
                let stop = if mile && dir.z != 0. { 16. } else { 11.5 };
                let count = if mile && dir.x != 0. { 11 } else { 7 };
                let at = centre + dir * stop;
                for i in -count..=count {
                    quad(m, at + u * i as f32, u * 0.26, dir * 1.62, 0xf4e5cf);
                }
                let half = (count as f32 + 0.42) * 0.5;
                quad(m, at + dir * 2.65 + u * half, u * half, dir * 0.18, CREAM);
            }
        }
    }
}

// Landmarks in the two large courtyards, high enough to navigate by.
fn landmarks(m: &mut Mesh) {
    let up = Vec3::Y;
    let tower = Vec3::new(-455., 0., -63.);
    let pagoda = Vec3::new(-818., 0., 68.);
    for n in 0..5 {
        let w = 13. - n as f32 * 1.3;
        let floor = pagoda + up * (n as f32 * 7.7);
        let roof = floor + up * 5.2;
        m.block((floor + up * 2.7).to_array(), [w, 5.6, w], 0xba3624);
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
                m.quad(
                    [
                        edge - b * w * 0.90,
                        edge + b * w * 0.90,
                        peak + b * w * 0.38,
                        peak - b * w * 0.38,
                    ]
                    .map(|p| p.to_array()),
                    if s < 0. { 0x344055 } else { 0x495876 },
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
    for (y, w) in [(46., 18.), (84., 9.)] {
        m.block((tower + up * y).to_array(), [w, 5., w], CREAM);
        m.block(
            (tower + up * y).to_array(),
            [w + 0.3, 3., w + 0.3],
            0x395270,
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

fn greenery(m: &mut Mesh, d: &District) {
    let mut seed = 55891u32;
    let mut rand = || {
        seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        seed as f32 / u32::MAX as f32
    };
    for _ in 0..3400 {
        let x = -490. - rand() * 1950.;
        let z = rand() * 960. - 430.;
        if x > -975. && z.abs() < 285. {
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
        m.block([x, height * 0.18, z], [0.52, height * 0.44, 0.52], 0x4a3445);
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
    }
}

pub(super) fn build(m: &mut Mesh, track: &Track) {
    let d = &track.district;
    roads(m, d);
    curbs(m, d);
    mile(m);
    crossings(m);
    shopping_streets(m, d);
    landmarks(m);
    greenery(m, d);
}

#[test]
fn district_leaves_a_clear_exit_and_stays_within_scene_budget() {
    let track = Track::default();
    let (scene, split, _) = super::build(&track);
    println!("World triangles {}", split / 3);
    assert!(split / 3 <= 220_000);
    for v in &scene.verts[..split as usize] {
        let [x, y, z] = v.p;
        if v.layer == 1 && x < -254. && y > 0.05 && y < 3. {
            assert!(
                track.district.clearance(x, z) > -0.20,
                "overlapping road at {:?}",
                v.p
            );
        }
        if v.layer == 1 && (-286. ..-236.).contains(&x) && z.abs() < 12.45 {
            assert!(y <= 0.05, "exit obstructed at {:?}", v.p);
        }
    }
}
