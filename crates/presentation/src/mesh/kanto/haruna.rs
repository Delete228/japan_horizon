// SPDX-License-Identifier: GPL-3.0-only
//! B2 changes the descent and scenery. A and B remain the original comparisons.
use super::Mesh;
use glam::Vec3;
use simulation::{Pilot, Point, Track};

fn quad(m: &mut Mesh, vertices: [Vec3; 4], color: u32) {
    m.quad(vertices.map(|p| p.to_array()), color);
}

#[derive(Clone, Copy)]
struct Section {
    origin: Vec3,
    right: Vec3,
    edge: f32,
    right_rail: f32,
    wide: bool,
    station: f32,
    turn: f32,
    revised: bool,
}

impl Section {
    fn at(self, x: f32, h: f32) -> Vec3 {
        self.origin + self.right * x + Vec3::Y * h
    }

    fn forward(self) -> Vec3 {
        Vec3::Y.cross(self.right)
    }

    fn switchbacks(self) -> f32 {
        let (start, end) = if self.revised {
            (1392., 3122.)
        } else {
            (1800., 3650.)
        };
        ((self.station - start) / 160.)
            .min((end - self.station) / 200.)
            .clamp(0., 1.)
    }

    fn forest(self) -> f32 {
        let (start, end) = if self.revised {
            (252., 5940.)
        } else {
            (450., 6490.)
        };
        ((self.station - start) / 175.)
            .min((end - self.station) / 180.)
            .clamp(0., 1.)
    }

    // Flatten the bank at both terraces. Only the wide Takane apron
    // moves inside the rail, with a separate strip for loose gravel.
    fn terrace(self, side: f32) -> f32 {
        if !self.revised || side < 0. {
            return 0.;
        }
        let s = self.station;
        let apron = |a: f32, b: f32| ((s - a).min(b - s) / 16.).clamp(0., 1.);
        apron(16., 124.).max(apron(3388., 3516.))
    }

    fn lookout(self) -> bool {
        if self.revised {
            (3304.0..=3612.0).contains(&self.station)
        } else {
            (3832.0..=4140.0).contains(&self.station)
        }
    }

    // South is uphill across the switchbacks. Flatten the inside of bends
    // and the east-facing edge at the overlook so the exit remains visible.
    fn bank(self, side: f32) -> f32 {
        let s = self.station;
        let mix = self.switchbacks();
        let uphill = (mix * (self.right.z + 1.) - 1.) * side;
        let inside = (self.turn * side * 2.).clamp(0., 1.);
        let height = 5. + (s * 0.046).sin() + 1.3 * (s * 0.013).cos();
        self.forest()
            * (height * uphill.max(0.) * (1. - inside) + uphill.min(0.) * 1.8)
            * (1. - self.terrace(side))
    }

    fn rail(self, side: f32) -> f32 {
        if side > 0. {
            self.right_rail
        } else {
            self.edge
        }
    }

    fn from_point(track: &Track, p: Point, turn: f32) -> Self {
        let (sin, cos) = p.yaw.sin_cos();
        Self {
            origin: Vec3::new(p.x, p.y, p.z),
            right: Vec3::new(cos, 0., sin),
            edge: p.half_width,
            right_rail: track.edge_width(p, 1.),
            wide: track.pilot == Some(Pilot::HarunaB2Wide),
            station: p.distance,
            turn,
            revised: matches!(track.pilot, Some(Pilot::HarunaB2 | Pilot::HarunaB2Wide)),
        }
    }
}

fn section(track: &Track, i: usize) -> Section {
    let points = &track.points;
    let a = points[i.saturating_sub(5)];
    let b = points[(i + 5).min(points.len() - 1)];
    Section::from_point(track, points[i], (b.yaw - a.yaw).sin())
}

// The solver interpolates heading, not the Cartesian rail endpoints. Limit
// the subarc to 0.04 radians (1 mm sagitta at 5 m) on tight B2 corners.
fn subdivisions(a: Section, b: Section) -> usize {
    if !a.revised {
        return 1;
    }
    // A changing radius also curves the rail within the 4 m sample.
    if (a.right_rail != a.edge || b.right_rail != b.edge) && a.right_rail != b.right_rail {
        return 2;
    }
    (a.right.angle_between(b.right) / 0.04).ceil().max(1.) as usize
}

pub(super) fn build(m: &mut Mesh, track: &Track) {
    let mut a = section(track, 0);
    landscape(m, track, a.revised);
    terminus(m, a, -1.);
    for i in 1..track.points.len() {
        let b = section(track, i);
        // Transverse ochre patches before sharp turns in either direction.
        let warning = [i.saturating_sub(18), (i + 18).min(track.points.len() - 1)]
            .into_iter()
            .any(|j| section(track, j).turn.abs() > 0.54)
            && a.turn.abs() < 0.3
            && i.is_multiple_of(3);
        let parts = subdivisions(a, b);
        let mut from = a;
        for step in 1..=parts {
            let to = if step == parts {
                b
            } else {
                let t = step as f32 / parts as f32;
                let p = track.sample(a.station + (b.station - a.station) * t);
                Section::from_point(track, p, a.turn + (b.turn - a.turn) * t)
            };
            road(m, from, to, warning);
            for side in [-1., 1.] {
                verge(m, from, to, side);
            }
            from = to;
        }
        for side in [-1., 1.] {
            furniture(m, a, i, side);
        }
        if a.revised {
            landmarks(m, a);
        }
        a = b;
    }
    terminus(m, a, 1.);
}

fn road(m: &mut Mesh, a: Section, b: Section, warning: bool) {
    let start = m.verts.len();
    let strip = |l, r| [a.at(l, 0.), a.at(r, 0.), b.at(r, 0.), b.at(l, 0.)];
    quad(m, strip(-0.075, 0.075), 0xf3a340);
    let (inner, outer) = if a.wide {
        (Pilot::WIDE_LANE_M - 0.07, Pilot::WIDE_LANE_M + 0.07)
    } else {
        (3.43, 3.57)
    };
    for s in [-1., 1.] {
        let lane = strip(0.075 * s, inner * s);
        m.tiled_quad(
            lane.map(|v| v.to_array()),
            if warning { 0x9b5d4e } else { 0x535865 },
            jh_art::ASPHALT,
            5.,
        );
        quad(m, strip(inner * s, outer * s), 0xfaf2d9);
        let shoulder = [
            a.at(outer * s, 0.),
            a.at(s * a.edge, 0.),
            b.at(s * b.edge, 0.),
            b.at(outer * s, 0.),
        ];
        if a.revised {
            m.tiled_quad(
                shoulder.map(|v| v.to_array()),
                0x51535a,
                jh_art::ASPHALT,
                5.,
            );
        } else {
            quad(m, shoulder, 0x414956);
        }
        if s > 0. && (a.right_rail > a.edge || b.right_rail > b.edge) {
            let gravel = [
                a.at(a.edge, 0.),
                a.at(a.right_rail, 0.),
                b.at(b.right_rail, 0.),
                b.at(b.edge, 0.),
            ];
            m.tiled_quad(gravel.map(|v| v.to_array()), 0xb2ac96, jh_art::GRAVEL, 3.);
        }
        let beam = |p: Section| {
            let edge = p.rail(s) * s;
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
    if a.revised {
        // Soft, broken shade across the whole cross-section. Use the
        // station at each shared vertex so it is continuous through bends.
        let daylight = |p: Section| {
            let canopy = if p.lookout() { 0.24 } else { p.forest() };
            let shadow = 0.15 + 0.09 * (p.station * 0.13).sin() + 0.06 * (p.station * 0.37).cos();
            1. - canopy * shadow
        };
        let light = [daylight(a), daylight(b)];
        let forward = a.forward();
        for vertex in &mut m.verts[start..] {
            let along = (Vec3::from(vertex.p) - a.origin).dot(forward);
            let tint = light[usize::from(along > 0.25)];
            for channel in &mut vertex.color {
                *channel *= tint;
            }
        }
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
    let width = a.edge + 0.5;
    let stride = width / 6.;
    for i in 0..12 {
        let x = i as f32 * stride - width;
        let c = if (i & 1) == 0 { 0xef583d } else { 0xffefd7 };
        quad(
            m,
            [
                end.at(x, 0.),
                end.at(x + stride, 0.),
                end.at(x + stride, 1.1),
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
    let apron = p.terrace(s);
    let toe = if p.revised { p.rail(s) + 0.62 } else { 5.25 };
    let cut = if p.revised {
        (h - 1.).clamp(0., 1.)
    } else {
        0.
    };
    let back = 9. + 3. * apron - 1.9 * cut;
    [
        p.at(s * p.rail(s), 0.),
        p.at(s * toe, -0.1),
        p.at(s * back, h),
        p.at(s * 16., h - 0.6),
        p.at(s * 21., -80.),
    ]
}

fn verge(m: &mut Mesh, a: Section, b: Section, s: f32) {
    let left = profile(a, s);
    let right = profile(b, s);
    let strip = |i: usize| [left[i], left[i + 1], right[i + 1], right[i]];
    quad(m, strip(0), 0x888675);
    if a.revised {
        cut_and_fill(m, a, b, s, strip(1), strip(2));
        quad(m, strip(3), 0x415b40);
        return;
    }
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

fn cut_and_fill(m: &mut Mesh, a: Section, b: Section, s: f32, face: [Vec3; 4], slope: [Vec3; 4]) {
    let h = a.bank(s).min(b.bank(s));
    let rock = h > 1.5;
    let apron = a.terrace(s) > 0.;
    let retaining = rock && (a.station * 0.017).cos() > -0.15;
    let (tint, material) = if retaining {
        (0x777a73, jh_art::CONCRETE)
    } else if rock {
        (0x69635b, jh_art::GRAVEL)
    } else if apron {
        (0xb2ac96, jh_art::GRAVEL)
    } else {
        (0x94a458, jh_art::GRASS)
    };
    m.tiled_quad(face.map(|v| v.to_array()), tint, material, 3.);
    let grass = if a.station < 252. {
        0xb1ad57
    } else if rock {
        0x516b40
    } else {
        0x829456
    };
    m.tiled_quad(slope.map(|v| v.to_array()), grass, jh_art::GRASS, 6.);
    if !a.wide && s > 0. && a.lookout() && a.terrace(s) >= 1. && b.terrace(s) >= 1. {
        for lift in [0.48, 0.95] {
            let start = a.at(10.8, lift);
            let end = b.at(10.8, lift);
            quad(
                m,
                [start, end, end + Vec3::Y * 0.10, start + Vec3::Y * 0.10],
                0x875b42,
            );
        }
    }
    if retaining {
        // A concrete cap, a drainage slot and individual buttresses follow
        // both the slope of the road and the changing height of the cut.
        let [l, u, v, r] = face;
        let d = a.right * (-s * 0.075);
        let e = b.right * (-s * 0.075);
        quad(
            m,
            [u + d, u + d - Vec3::Y * 0.17, v + e - Vec3::Y * 0.17, v + e],
            0xb1b4a6,
        );
        quad(
            m,
            [l + d, r + e, r + e + Vec3::Y * 0.26, l + d + Vec3::Y * 0.26],
            0x424d49,
        );
        if a.station % 8. == 0. {
            let toe = l + d * 2.;
            let top = u + d * 2.;
            let w = a.forward() * 0.13;
            quad(m, [toe - w, top - w, top + w, toe + w], 0xa1a292);
            quad(
                m,
                [toe + w, top + w, top + w - d * 2., toe + w - d * 2.],
                0x575b52,
            );
        }
    }
}

fn furniture(m: &mut Mesh, p: Section, i: usize, s: f32) {
    let f = p.forward();
    let post = p.at(s * (p.rail(s) + 0.085), 0.);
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
    let overlook = s > 0. && p.lookout();
    let (forest, town) = if p.revised {
        (252., 5940.)
    } else {
        (450., 6470.)
    };
    if station > town {
        let phase = if s > 0. { 3 } else { 8 };
        if i % 12 == phase {
            inn(m, p, s);
        } else if p.revised && i % 12 == (phase + 4) % 12 {
            maple(m, p.at(s * 11.5, -1.2), i);
        } else if p.revised && i % 12 == (phase + 6) % 12 {
            cedar(m, p.at(s * 13.5, -1.2), 10. + (i % 5) as f32, i % 70);
        }
    } else if station > forest && !overlook && p.turn * s < 0.38 {
        let seed = (i * 173 + if s > 0. { 53 } else { 0 }) % 109;
        if seed < 70 {
            let offset = 9.5 + (seed % 11) as f32 * 0.52;
            let root = p.at(s * offset, p.bank(s) - 1.35);
            if p.revised && (seed + i / 19).is_multiple_of(4) {
                maple(m, root, seed);
            } else {
                cedar(m, root, 9. + (seed % 9) as f32, seed);
            }
        }
    }
}

// Gabled stop at the crest. The guardrail stays continuous in front.
fn shelter(m: &mut Mesh, p: Section) {
    let center = p.at(8.9, 0.);
    let x = p.forward();
    let z = p.right;
    let y = Vec3::Y;
    let post = |m: &mut Mesh, at: Vec3, h: f32| {
        m.block(
            (at + y * (h * 0.5 - 0.15)).to_array(),
            [0.18, h, 0.18],
            0x673e2a,
        );
    };
    for side in [-1., 1.] {
        let end = center + x * side * 3.5;
        for d in [-1.4, 1.4] {
            post(m, end + z * d, 3.15);
        }
        let ridge = center + y * 4.08;
        let eave = center + z * side * 2.22 + y * 2.55;
        m.tiled_quad(
            [ridge - x * 4., ridge + x * 4., eave + x * 4., eave - x * 4.].map(|v| v.to_array()),
            if side > 0. { 0x48494e } else { 0x495f6f },
            jh_art::ROOF,
            2.,
        );
        quad(
            m,
            [
                eave - x * 4.,
                eave + x * 4.,
                eave + x * 4. - y * 0.22,
                eave - x * 4. - y * 0.22,
            ],
            0xd0693c,
        );
        m.tri(
            (end + z * 1.82 + y * 2.8).to_array(),
            (end - z * 1.82 + y * 2.8).to_array(),
            (end + y * 4.08).to_array(),
            0xf0d098,
        );
    }
    let back = center + z * 1.4;
    m.tiled_quad(
        [
            back - x * 3.5 - y * 0.2,
            back + x * 3.5 - y * 0.2,
            back + x * 3.5 + y * 2.96,
            back - x * 3.5 + y * 2.96,
        ]
        .map(|v| v.to_array()),
        0xb48b5e,
        jh_art::WOOD,
        3.,
    );
    m.block(
        (center + z * 0.6 + y * 0.35).to_array(),
        [5.7, 0.66, 0.56],
        0x794e39,
    );
    let pole = center - x * 5.0 - z * 2.35;
    post(m, pole, 3.25);
    m.block((pole + y * 3.2).to_array(), [0.18, 0.96, 1.06], 0xcb4c2b);
    for sign in [-1., 1.] {
        let axis = sign * z;
        let point = pole - x * sign * 0.13 + y * 3.2;
        quad(
            m,
            [
                point - axis * 0.41 - y * 0.1,
                point + axis * 0.41 - y * 0.1,
                point + axis * 0.41 + y * 0.1,
                point - axis * 0.41 + y * 0.1,
            ],
            0xffe7c2,
        );
    }
}

// A tapered roadside mast is a landmark against the open plateau in both
// directions. It is placed on the straight, entirely outside the barriers.
fn mast(m: &mut Mesh, p: Section) {
    let root = p.at(12., -0.55);
    for i in 0..6 {
        let level = root + Vec3::Y * (i as f32 * 3.5);
        let radius = 1.8 - i as f32 * 0.23;
        let tint = if i % 2 == 0 { 0xe9d8b7 } else { 0xb9482c };
        for dir in [Vec3::X, Vec3::Z, -Vec3::X, -Vec3::Z] {
            let run = dir.cross(Vec3::Y);
            let a = level + (dir - run) * radius;
            let b = level + (dir + run) * radius;
            let c = level + (dir + run) * (radius - 0.23) + Vec3::Y * 3.5;
            let d = level + (dir - run) * (radius - 0.23) + Vec3::Y * 3.5;
            quad(m, [a, a + run * 0.14, d + run * 0.14, d], tint);
            quad(m, [a, b, b + Vec3::Y * 0.12, a + Vec3::Y * 0.12], tint);
            quad(m, [a, a + run * 0.1, c, c - run * 0.1], tint);
        }
    }
    m.block(
        (root + Vec3::Y * 21.).to_array(),
        [1.6, 0.55, 1.6],
        0x606871,
    );
    m.block(
        (root + Vec3::Y * 22.2).to_array(),
        [0.35, 2.1, 0.35],
        0xe4e7de,
    );
    m.block(
        (root + Vec3::Y * 23.64).to_array(),
        [0.5, 0.6, 0.5],
        0xdb4f36,
    );
}

fn board(m: &mut Mesh, p: Section, side: f32, word: &str, color: u32) {
    // Keep the entire panel clear of the rock cut even when reversed.
    let shoulder = if p.bank(side) > 0.5 { -side } else { side };
    let base = p.at(shoulder * (p.rail(shoulder) + 2.35), 0.);
    let r = p.right * (-side);
    let front = base + p.forward() * side * 0.1;
    let at = |v: Vec3| [v.x, -v.z];
    let h = base.y + 2.2;
    for d in [-1.05, 1.05] {
        let foot = base + r * d - Vec3::Y * 1.9;
        let top = foot + Vec3::Y * (h - foot.y + 1.);
        m.block(
            ((foot + top) * 0.5).to_array(),
            [0.13, top.y - foot.y, 0.13],
            0x62727b,
        );
    }
    super::sign(
        m,
        at(front - r * 1.8),
        at(front + r * 1.8),
        [h, h + 1.2],
        word,
        0xfffbe3,
        color,
    );
    super::wall(
        m,
        at(base - r * 1.8),
        at(base + r * 1.8),
        [h - 0.07, h + 1.27],
        0x8b9c9c,
    );
}

fn landmarks(m: &mut Mesh, p: Section) {
    let s = p.station as usize;
    // Small stands frame successive glimpses of the summit, then give
    // way to the dense tree line. Keep the sightline along the road open.
    match s {
        24 | 28 | 36 | 144 | 152 | 188 | 208 | 224 | 244 => maple(m, p.at(-13., -1.1), s / 4),
        64 => shelter(m, p),
        92 => mast(m, p),
        124 => board(m, p, -1., "IKAHO", 0x246395),
        212 => board(m, p, 1., "HARUNA", 0x246395),
        2240 | 2488 => board(m, p, if s == 2240 { -1. } else { 1. }, "SLOW", 0xbb442b),
        3384 | 3516 => board(m, p, if s == 3384 { -1. } else { 1. }, "TAKANE", 0x44645d),
        5996 => board(m, p, -1., "IKAHO", 0x246395),
        _ => {}
    }
    if !p.wide && p.terrace(1.) >= 1. && p.lookout() {
        let a = p.at(10.8, -0.2);
        let post = a + Vec3::Y * 0.69;
        m.block(post.to_array(), [0.22, 1.38, 0.22], 0x684335);
    }
}

fn chevron(m: &mut Mesh, p: Section, s: f32) {
    // In a rock cut the full-size chevron would disappear into the
    // retaining wall. Use a narrower plate on a higher shoulder post.
    let cut = p.revised && p.bank(s) > 0.7;
    let foot = p.at(s * (p.rail(s) + if cut { 0.54 } else { 1. }), -0.2);
    let c = foot + Vec3::Y * if cut { 2.78 } else { 1.95 };
    let x = p.right * -s * if cut { 0.57 } else { 1. };
    let y = Vec3::Y * if cut { 0.78 } else { 1. };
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

fn maple(m: &mut Mesh, root: Vec3, seed: usize) {
    let height = 6.6 + (seed % 7) as f32 * 0.56;
    let h = Vec3::Y * height;
    m.block(
        (root + h * 0.25).to_array(),
        [0.36, height * 0.5, 0.36],
        0x695442,
    );
    let colors = match seed % 5 {
        0 => [0x783937, 0xad4930, 0xd86630],
        1 => [0x8c642b, 0xbd8432, 0xe7a23b],
        _ => [0x394e32, 0x677b3d, 0x94a345],
    };
    let center = root + h * 0.63;
    let r = height * 0.32;
    let ring = |i: usize| {
        let (x, z) = (i as f32 * std::f32::consts::FRAC_PI_4 + seed as f32).sin_cos();
        let dir = Vec3::new(x, 0., z) * r;
        let l = 1. - ((seed + i * 3) % 4) as f32 * 0.07;
        [center + dir * l, center + dir * 0.76 + h * (0.32 * l)]
    };
    for i in 0..8 {
        let [a, b] = ring(i);
        let [c, d] = ring((i + 1) % 8);
        m.tri(
            a.to_array(),
            c.to_array(),
            (center - h * 0.25).to_array(),
            colors[0],
        );
        quad(m, [a, b, d, c], colors[usize::from(a.x > center.x) + 1]);
        m.tri(b.to_array(), d.to_array(), (root + h).to_array(), colors[2]);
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
    let variant = if p.revised {
        (p.station as usize / 48 + usize::from(s < 0.) * 2) % 4
    } else {
        0
    };
    let stucco = [0xeac8a1, 0xdad8c2, 0xc58764, 0xe8ceae][variant];
    let timber = [0x9e7457, 0x807363, 0x805445, 0x986550][variant];
    let roof = [0x3c4753, 0x784c3b, 0x424245, 0x345955][variant];
    let centre = p.at(s * 12., 0.);
    let x = p.forward();
    let y = Vec3::Y;
    let z = p.right * s;
    let front = centre - z * 3.;
    let face = |a: Vec3, b: Vec3, h: f32| [a, b, b + y * h, a + y * h];
    let h = [7., 8.25, 6.45, 7.45][variant];
    let ends = front - x * 6.;
    quad(
        m,
        face(ends - y * 2., ends + x * 12. - y * 2., h + 2.),
        stucco,
    );
    for side in [-1., 1.] {
        let end = front + x * (side * 6.);
        quad(m, face(end - y * 2., end + z * 6. - y * 2., h + 2.), timber);
        let peak = centre + y * (h + 1.8);
        let eave = centre + y * (h - 0.3) + z * side * 3.6;
        let roof_face = [
            peak - x * 6.5,
            peak + x * 6.5,
            eave + x * 6.5,
            eave - x * 6.5,
        ];
        if p.revised {
            m.tiled_quad(roof_face.map(|v| v.to_array()), roof, jh_art::ROOF, 4.);
            let gable = end + z * 3. + x * side * 0.065;
            let right = -z * side * s;
            for level in [1.75, h - 1.65] {
                for d in [-1.28, 1.28] {
                    m.decal(
                        gable + right * d + y * level,
                        right * 0.95,
                        y * 0.84,
                        jh_art::OLD_WINDOW,
                        0xffdec4,
                    );
                }
            }
            for level in [0.3, 3.1, h - 0.2] {
                let a = gable + y * level;
                quad(m, face(a - right * 3., a + right * 3., 0.19), 0x523c34);
            }
        } else {
            quad(m, roof_face, roof);
        }
        m.tri(
            (end + y * h).to_array(),
            (end + y * h + z * 6.).to_array(),
            (peak + x * side * 6.).to_array(),
            timber,
        );
    }
    let back = front + z * 6. - y * 2.;
    quad(m, face(back - x * 6., back + x * 6., h + 2.), timber);
    for floor in [0.65, h - 2.9] {
        for i in -2..=2 {
            let a = front + y * floor + x * (i as f32 * 2.2) - z * 0.03;
            if p.revised {
                let material = if i == 0 && floor < 1. {
                    jh_art::DOOR_01
                } else {
                    jh_art::OLD_WINDOW
                };
                m.decal(a + y * 0.85, x * (-s * 0.9), y * 0.85, material, 0xffebc6);
            } else {
                quad(m, face(a - x * 0.9, a + x * 0.9, 1.7), 0x394558);
            }
        }
    }
    if p.revised {
        let eave = front + y * 3.22;
        let low = eave - y * 0.5 - z * 1.2;
        quad(
            m,
            [eave - x * 5.8, eave + x * 5.8, low + x * 5.8, low - x * 5.8],
            roof,
        );
        quad(m, face(low - x * 5.8, low + x * 5.8, 0.2), 0x503628);
        m.decal(
            front + y * 3.55 - z * 0.12,
            x * (-s * 1.8),
            y * 0.38,
            jh_art::OLD_SIGN,
            0xffe7b3,
        );
    }
}

// Stitch the narrow embankments into a single landscape under all traversals.
// A 24 m cell has a 34 m diagonal. A vertex of any cell touching pavement
// is within 48 m of a road sample, even on the short end extensions.
fn landscape(m: &mut Mesh, track: &Track, revised: bool) {
    let points = &track.points;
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
    // Blend the shoulders of adjacent B2 traversals into one hillside. The
    // distance taper vanishes before the search boundary. A separate cap
    // under the lowest local road prevents a high neighbor filling its cut.
    let mut slopes = if revised {
        vec![[0., 0., f32::INFINITY]; ground.len()]
    } else {
        vec![]
    };
    for p in points {
        let section = Section::from_point(track, *p, 0.);
        let switchbacks = section.switchbacks();
        let wooded = section.forest();
        let i = ((p.x - corner.x) / STEP).round() as usize;
        let j = ((p.z - corner.z) / STEP).round() as usize;
        for row in j - PAD..=j + PAD {
            for col in i - PAD..=i + PAD {
                let k = row * width + col;
                let v = &mut ground[k];
                let d = ((v.x - p.x).powi(2) + (v.z - p.z).powi(2)).sqrt();
                if revised {
                    let lateral = (v.x - p.x) * section.right.x + (v.z - p.z) * section.right.z;
                    let up = (v.z - p.z) * switchbacks - lateral * (1. - switchbacks);
                    let weight =
                        (1. - d / (STEP * PAD as f32)).max(0.).powi(2) / (1. + (d / 52.).powi(2));
                    let [sum, total, nearest] = &mut slopes[k];
                    *sum += (p.y + wooded * up * 0.39) * weight;
                    *total += weight;
                    *nearest = nearest.min(d);
                    let cap = p.y - 1.5 + (d - 48.).max(0.) * 0.86;
                    ceilings[k] = ceilings[k].min(cap);
                } else {
                    v.y = v.y.max(p.y - 0.41 * d);
                    if d <= 48. {
                        ceilings[k] = ceilings[k].min(p.y - 1.5);
                    }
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
            if revised {
                let [sum, total, d] = slopes[k];
                if total > 0. {
                    let blend = ((334. - d) / 211.).clamp(0., 1.);
                    let ripple = 8. * (v.x * 0.055).sin() + 13. * (v.z * 0.032).cos();
                    let local = sum / total + ripple * (d / 140.).min(1.);
                    v.y += (local - v.y) * blend;
                    // The summit rises just north of the open meadow.
                    let radius = ((v.x - 222.) * 0.87).hypot(v.z + 210.);
                    v.y += (168. - radius * 0.90).max(0.).min((d - 68.).max(0.) * 0.58);
                }
            }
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
            if revised {
                for [p, q, r] in [[a, b, c], [a, c, d]] {
                    let normal = (r - p).cross(q - p).normalize();
                    let light = normal.dot(Vec3::new(-0.48, 0.74, 0.45));
                    let palette = if a.y > high.y - 65. {
                        [0x3f5942, 0x527243, 0x688045, 0x89984e]
                    } else {
                        [0x314d45, 0x406149, 0x52764b, 0x688651]
                    };
                    let index = ((light * 3.9).clamp(0., 3.)) as usize;
                    m.tri(p.to_array(), q.to_array(), r.to_array(), palette[index]);
                }
                // Small grouped canopies follow the hill, beyond the
                // near cedars. Leave the meadow and valley apron open.
                let distance = slopes[k][2];
                let seed = (i * 7919 + j * 2713 + i * j * 47) % 97;
                if seed < 27 && (52.0..230.).contains(&distance) {
                    let root = (a + c) * 0.5;
                    let size = 7. + (seed % 6) as f32;
                    for center in [root, root.lerp(b, 0.49), root.lerp(d, 0.57)] {
                        let tip = center + Vec3::Y * size;
                        let base = center - Vec3::Y * 5.;
                        let mut arm = Vec3::X * 5.;
                        for tone in [0x496348, 0x314f3e, 0x3b563e, 0x577045] {
                            let next = arm.cross(Vec3::Y);
                            m.tri(
                                (base + arm).to_array(),
                                (base + next).to_array(),
                                tip.to_array(),
                                tone,
                            );
                            arm = next;
                        }
                    }
                }
                continue;
            }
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
    for pilot in [
        Pilot::HarunaA,
        Pilot::HarunaB,
        Pilot::HarunaB2,
        Pilot::HarunaB2Wide,
    ] {
        let track = Track::pilot(pilot);
        let (mesh, _, _) = super::super::build(&track);
        eprintln!("{pilot:?} with vehicles, {} vertices", mesh.verts.len());
        assert!(mesh.verts.len() < 1_100_000);
    }
}

#[test]
fn passes_extend_to_the_terminal_walls() {
    for pilot in [
        Pilot::HarunaA,
        Pilot::HarunaB,
        Pilot::HarunaB2,
        Pilot::HarunaB2Wide,
    ] {
        let track = Track::pilot(pilot);
        for (i, dir) in [(0, -1.), (track.points.len() - 1, 1.)] {
            let mut mesh = Mesh::default();
            terminus(&mut mesh, section(&track, i), dir);
            let p = track.points[i];
            let (sin, cos) = p.yaw.sin_cos();
            let end = Vec3::new(p.x + dir * 5. * sin, p.y, p.z - dir * 5. * cos);
            for side in [-1., 1.] {
                let across = Vec3::new(cos, 0., sin) * side;
                for expected in [
                    end + across * p.half_width,
                    end + across * (p.half_width + 0.5) + Vec3::Y * 1.1,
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

#[test]
fn b2_guardrail_matches_the_interpolated_driving_edge() {
    let track = Track::pilot(Pilot::HarunaB2);
    let mut mesh = Mesh::default();
    for i in 1..track.points.len() {
        let first = section(&track, i - 1);
        let last = section(&track, i);
        let parts = subdivisions(first, last);
        let mut a = first;
        for step in 1..=parts {
            let t = step as f32 / parts as f32;
            let p = track.sample(first.station + (last.station - first.station) * t);
            let b = Section::from_point(&track, p, 0.);
            mesh.verts.clear();
            road(&mut mesh, a, b, false);
            let mid = Section::from_point(&track, track.sample((a.station + b.station) * 0.5), 0.);
            for sign in [-1., 1.] {
                let left = a.at(sign * a.edge, 0.);
                let right = b.at(sign * b.edge, 0.);
                let error = mid.at(sign * mid.edge, 0.).distance((left + right) * 0.5);
                assert!(error < 0.002, "{} m, edge error {error} m", mid.station);
                for expected in [
                    left,
                    right,
                    left + Vec3::Y * 0.43,
                    right + Vec3::Y * 0.43,
                    b.at(sign * 3.57, 0.),
                ] {
                    assert!(mesh.verts.iter().any(|v| v.p == expected.to_array()));
                }
            }
            a = b;
        }
    }
}

#[test]
fn haruna_wide_mesh_follows_each_rail_without_inner_posts() {
    let track = Track::pilot(Pilot::HarunaB2Wide);
    let mut mesh = Mesh::default();
    let mut max_error = 0_f32;
    for i in 1..track.points.len() {
        let first = section(&track, i - 1);
        let last = section(&track, i);
        let parts = subdivisions(first, last);
        let mut a = first;
        for step in 1..=parts {
            let t = step as f32 / parts as f32;
            let b = Section::from_point(
                &track,
                track.sample(first.station + (last.station - first.station) * t),
                0.,
            );
            mesh.verts.clear();
            road(&mut mesh, a, b, false);
            let p = track.sample((a.station + b.station) * 0.5);
            let mid = Section::from_point(&track, p, 0.);
            for side in [-1., 1.] {
                let left = a.at(side * a.rail(side), 0.);
                let right = b.at(side * b.rail(side), 0.);
                let exact = mid.at(side * track.edge_width(p, side), 0.);
                max_error = max_error.max(exact.distance((left + right) * 0.5));
                for expected in [
                    left,
                    right,
                    left + Vec3::Y * 0.43,
                    right + Vec3::Y * 0.43,
                    a.at(side * 4.33, 0.),
                    a.at(side * 4.47, 0.),
                ] {
                    assert!(
                        mesh.verts
                            .iter()
                            .any(|v| Vec3::from(v.p).distance(expected) < 0.001)
                    );
                }
            }
            if mid.right_rail > mid.edge {
                assert!(mesh.verts.iter().any(|v| v.material == jh_art::GRAVEL));
                for end in [a, b] {
                    if end.right_rail > end.edge {
                        let old_face = end.at(end.edge, 0.43);
                        assert!(
                            !mesh
                                .verts
                                .iter()
                                .any(|v| Vec3::from(v.p).distance(old_face) < 0.001)
                        );
                    }
                }
            }
            a = b;
        }
        if first.right_rail > first.edge {
            mesh.verts.clear();
            furniture(&mut mesh, first, i, 1.);
            landmarks(&mut mesh, first);
            for v in &mesh.verts {
                let r = (Vec3::from(v.p) - first.origin).dot(first.right);
                assert!(
                    r >= first.right_rail,
                    "post inside Takane at {} m",
                    first.station
                );
            }
        }
    }
    eprintln!("Wide max midpoint error {max_error:.6} m");
    assert!(max_error < 0.002);
}
