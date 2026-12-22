//! The rice plain gives way to a cedar road and a shrine on the high saddle.
use super::{District, Mesh, RoadKind, TAU, Vec3, lettering, point, quad, terrain};

pub(super) fn build(m: &mut Mesh, d: &District) {
    rice_plain(m);
    overlook(m);
    shrine_approach(m);
    outcrops(m, d);
    woodland(m, d);
    let mut seed = 14693_u32;
    let mut roll = || {
        seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        (seed >> 8) as f32 / 16777216.
    };
    for (i, road) in d.roads.iter().enumerate() {
        let high = road.kind == RoadKind::Summit;
        if !high && road.kind != RoadKind::Pass || road.half_width > 20. {
            continue;
        }
        let a = point(road.a);
        let b = point(road.b);
        let along = (b - a).normalize();
        let right = along.cross(Vec3::Y);
        let inlet = !high && a.x > -4000. && a.z > -1100.;
        if inlet {
            // First climb from the plain cuts into the northern bluff.
            cut_bank(m, d, a, b, right, road.half_width);
        } else if right.x.abs() > 0.64 && (a.z > -1850. || a.z < -2800.) {
            cut_bank(m, d, a, b, -right * right.x.signum(), road.half_width);
        }
        if let Some(next) = d
            .roads
            .get(i + 1)
            .filter(|r| r.a == road.b && r.half_width == road.half_width)
        {
            let turn = (point(next.b) - b).normalize().dot(right);
            if turn.abs() > 0.19 {
                // Mount on the outside of the curve. The physical arrow
                // points to the inside in either direction of travel.
                let inward = right * turn.signum();
                let at = a.lerp(b, 0.5) - inward * (road.half_width + 1.8);
                if d.clearance(at.x, at.z) > 1.1 {
                    chevron(m, at, along, inward);
                }
            }
        }
        // Thickets occupy the open verge opposite the cut. Break the
        // planting into patches and leave an occasional long valley view.
        if !high || road.half_width < 6. || (a.z + 2300.).abs() < 120. {
            let downhill = if inlet {
                -right
            } else {
                right * right.x.signum()
            };
            thicket(m, d, a, b, downhill, road.half_width);
        }
        // Clusters on the uphill side leave windows across the switchbacks.
        for side in [-1., 1.] {
            if right.x * side > 0. && roll() < 0.63 {
                continue;
            }
            let forest = if high && road.half_width >= 6. { 1 } else { 2 };
            for _ in 0..forest {
                let p = a.lerp(b, roll()) + right * side * (11. + 28. * roll());
                let h = 9. + 12. * roll();
                let radius = h * 0.235;
                let base = p + Vec3::Y * District::height(p.x, p.z);
                if obscures_bay(base, radius, h)
                    || (p.x < -7460. && (p.z + 2300.).abs() < 60.)
                    || ((p.x + 6040.).abs() < 46. && (p.z + 895.).abs() < 23.)
                    || d.clearance(p.x, p.z) < radius + 1.
                    || d.plots
                        .iter()
                        .any(|plot| point(plot.centre).distance(p) < radius + 0.71 * plot.width)
                {
                    continue;
                }
                let tint = roll();
                if high && p.z > 800. && tint < 0.4 {
                    // Copper maple crowns distinguish the southern approach.
                    tree(
                        m,
                        base,
                        h * 0.61,
                        radius,
                        tint,
                        [0xce814b, 0xb25a37, 0x853d37],
                    );
                } else {
                    let colors = if tint < 0.18 {
                        [0x829857, 0x6d8754, 0x526949]
                    } else {
                        [0x456951, 0x396255, 0x2b4d48]
                    };
                    tree(m, base, h, radius, tint, colors);
                }
            }
        }
    }
}

fn rice_plain(m: &mut Mesh) {
    let mut seed = 2573_u32;
    // Each level basin has a flooded floor or planted rows, an irrigation
    // ditch and two sloping grass banks. Neighboring terraces are linked by
    // grass ramps over the same continuous grade used for tire contact.
    // Stop the eastern fields south of the elevated parking ramps.
    for (east, cols, rows) in [(-2700., 12, 28), (-2188., 8, 5)] {
        for i in 1..=cols {
            let x = east - i as f32 * 64.;
            for j in 0..rows {
                let z = -112. - j as f32 * 60.;
                seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
                if District::height(x, z) != District::height(x + 64., z) {
                    let start = m.verts.len();
                    // Split the S-shaped slope before the midpoint-based drape.
                    for k in 0..8 {
                        m.slab(x + k as f32 * 8., -0.04, z, 8., 60., 0x869851);
                    }
                    m.tile(start, jh_art::GRASS, 4.);
                    terrain::drape(m, start, 0.018);
                    continue;
                }
                let y = District::height(x, z);
                let flooded = (seed >> 8).is_multiple_of(4);
                m.slab(x, y - 0.092, z, 64., 2., 0x719ca3);
                let start = m.verts.len();
                let crop = [
                    [0xabbd64, 0x98af5b],
                    [0xc5bf70, 0xb6b26c],
                    [0x90b05f, 0x839e52],
                    [0x759756, 0x84a452],
                ][(seed >> 14) as usize % 4];
                if flooded {
                    m.slab(x + 2., y - 0.082, z - 4., 62., 56., 0x80acb2);
                } else {
                    for row in 0..8 {
                        m.slab(
                            x + 2.,
                            y - 0.053,
                            z - 4. - row as f32 * 7.,
                            62.,
                            7.,
                            crop[row % 2],
                        );
                    }
                    m.tile(start, jh_art::GRASS, 4.);
                }
                // Low bunds stop below the asphalt wherever a lane crosses.
                for (at, span, side) in [
                    (Vec3::new(x + 32., y, z - 3.), Vec3::X * 32., Vec3::Z),
                    (Vec3::new(x + 1., y, z - 32.), Vec3::Z * 28., Vec3::X),
                ] {
                    let cap = at - Vec3::Y * 0.008;
                    quad(m, cap, span, side * 0.47, 0xa49c52);
                    for s in [-1., 1.] {
                        quad(
                            m,
                            cap + side * (s * 0.735) - Vec3::Y * 0.045,
                            span,
                            side * (s * 0.265) - Vec3::Y * 0.045,
                            0x6b7139,
                        );
                    }
                }
            }
        }
    }
}

fn chevron(m: &mut Mesh, at: Vec3, along: Vec3, inward: Vec3) {
    let up = Vec3::Y;
    let center = at + up * (District::height(at.x, at.z) + 1.85);
    quad(m, center - up * 1.25, inward * 0.08, up * 0.71, 0x585568);
    quad(m, center, inward * 0.76, up * 0.54, 0xffc02f);
    for side in [-1., 1.] {
        let arrow = center + along * side * 0.04;
        for half in [-1., 1.] {
            let rise = up * half * 0.24;
            quad(
                m,
                arrow + rise,
                inward * 0.28,
                rise - inward * 0.25,
                0x3c3040,
            );
        }
    }
}

// Leave a window between the north wharf and the downtown skyline.
// Lower crowns can sit below this ray even on the direct descent.
fn obscures_bay(base: Vec3, radius: f32, height: f32) -> bool {
    let east = base.x + 7473. + radius;
    let lateral = base.z + 2300.;
    (0. ..3800.).contains(&east)
        && (-0.16 * east - radius..0.32 * east + radius).contains(&lateral)
        && base.y + height > 519.5 - 0.094 * east
}

pub(super) fn tree(m: &mut Mesh, base: Vec3, h: f32, radius: f32, tint: f32, colors: [u32; 3]) {
    let up = Vec3::Y;
    let broad = h < 3.5 * radius || tint < 0.22;
    let trunk = h * if broad { 0.23 } else { 0.14 };
    for u in [Vec3::X, Vec3::Z] {
        quad(
            m,
            base + up * trunk,
            u * (0.06 * radius),
            up * (trunk + 0.28),
            0x55433b,
        );
    }
    let start = m.verts.len();
    let ring = |i: usize, y: f32, scale: f32, twist: f32| {
        let a = TAU * (i as f32 / 4. + tint + twist);
        base + Vec3::new(a.cos() * radius * scale, h * y, a.sin() * radius * scale)
    };
    let shade = |tint: u32| (tint & 0xfefefe) >> 1;
    if broad {
        // A rotated upper crown and off-center leader give the maple
        // a spreading profile above its longer bare trunk.
        let lower = |i| ring(i, 0.49 + 0.07 * (i % 2) as f32, 1., 0.);
        let upper = |i| ring(i, 0.79 - 0.05 * (i % 2) as f32, 0.88, 0.125);
        for i in 0..4 {
            let (a, b, c, e) = (lower(i), lower(i + 1), upper(i), upper(i + 1));
            m.tri(
                a.to_array(),
                b.to_array(),
                (base + up * trunk * 1.5).to_array(),
                shade(colors[1]),
            );
            m.tri(a.to_array(), b.to_array(), c.to_array(), colors[1 + i % 2]);
            m.tri(b.to_array(), c.to_array(), e.to_array(), colors[i % 2]);
            m.tri(
                c.to_array(),
                e.to_array(),
                ring(0, 0.93, 0.29, 0.3).to_array(),
                colors[0],
            );
        }
    } else {
        // Two overlapping skirts step inward toward the cedar tip.
        // Short saplings have only the lower whorl.
        let skirts = if radius < 2.8 { 1 } else { 2 };
        for tier in 0..skirts {
            let upper = tier == 1;
            let y = if upper { 0.48 + tint * 0.09 } else { 0.24 };
            let tip = if upper || skirts == 1 { 1. } else { 0.71 };
            let edge = |i| {
                ring(
                    i,
                    y + 0.047 * (i % 2) as f32,
                    if upper { 0.78 } else { 1. },
                    if upper { 0.12 } else { 0. },
                )
            };
            for i in 0..4 {
                let a = edge(i).to_array();
                let b = edge(i + 1).to_array();
                m.tri(
                    a,
                    b,
                    ring(0, tip, 0.09, tint).to_array(),
                    colors[(i + tier) % 3],
                );
                m.tri(
                    a,
                    b,
                    (base + up * h * (y - 0.045)).to_array(),
                    shade(colors[0]),
                );
            }
        }
    }
    m.tile(start, jh_art::FOLIAGE, 3.);
}

fn thicket(m: &mut Mesh, d: &District, a: Vec3, b: Vec3, side: Vec3, width: f32) {
    let wave = (a.x * 0.17 + a.z * 0.29).sin();
    if wave < -0.79 {
        return;
    }
    let center = (a + b) * 0.5 + side * (width + 11. + 4. * wave);
    let half = (b - a) * 0.57;
    let depth = side * (4.6 + wave);
    let base = |p: Vec3| p + Vec3::Y * (District::height(p.x, p.z) - 0.6);
    let crown = |p: Vec3, h| base(p) + Vec3::Y * h;
    let p = base(center - half - depth);
    let q = base(center + half - depth);
    let r = base(center + half + depth);
    let s = base(center - half + depth);
    let lo = crown(center - half * 0.7, 2.6 + wave);
    let hi = crown(center + half * 0.34, 5.2 + 2. * wave);
    if [p, q, r, s, lo, hi].iter().any(|v| {
        d.clearance(v.x, v.z) < 1.
            || obscures_bay(*v, 0., 0.)
            || ((v.x + 6040.).abs() < 48. && (v.z + 895.).abs() < 26.)
    }) {
        return;
    }
    let start = m.verts.len();
    for (face, color) in [
        ([p, q, lo], 0x456951),
        ([lo, hi, q], 0x67874d),
        ([q, r, hi], 0x445e42),
        ([r, s, hi], 0x436541),
        ([hi, s, lo], 0x708b56),
        ([p, s, lo], 0x4f7148),
    ] {
        let [a, b, c] = face.map(|v| v.to_array());
        m.tri(a, b, c, color);
    }
    m.tile(start, jh_art::FOLIAGE, 3.);
}

// Beyond the individual roadside trees, a shared canopy closes the
// gaps between wooded spurs. Each footprint stays clear of every lane.
fn woodland(m: &mut Mesh, d: &District) {
    let mut seed = 9049_u32;
    let mut random = || {
        seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        (seed >> 8) as f32 / 16777216.
    };
    for i in 0..18 {
        for j in 0..28 {
            let x = -7750. + (i as f32 + 0.6 * random()) * 230.;
            let z = -4150. + (j as f32 + 0.6 * random()) * 232.;
            let radius = d
                .clearance(x, z)
                .min(110. + random() * 123.)
                .min(-3500. - x)
                - 7.;
            if radius < 34. || (x + 6040.).hypot(z + 895.) < radius + 68. {
                continue;
            }
            let center = Vec3::new(x, District::height(x, z), z);
            let rise = (0.16 + 0.31 * random()) * radius;
            if obscures_bay(center, radius, rise + radius * 0.18 + 8.) {
                continue;
            }
            let phase = random();
            let ground = |k: usize, t: f32| {
                let a = TAU * (k as f32 * 0.125 + phase);
                let r = t * radius * (0.87 + 0.12 * (a * 3.).sin());
                let p = center + Vec3::new(a.cos() * r, 0., a.sin() * r);
                Vec3::new(p.x, District::height(p.x, p.z), p.z)
            };
            let foot = |k| ground(k, 1.) - Vec3::Y * 4.;
            let edge = |k| ground(k, 0.62) + Vec3::Y * rise * 0.61;
            let top = center + Vec3::Y * rise;
            let start = m.verts.len();
            for k in 0..8 {
                let a = edge(k);
                let b = edge(k + 1);
                let tip = (a + b) * 0.5 + Vec3::Y * (4. + rise * 0.31 * random());
                m.quad(
                    [foot(k), foot(k + 1), b, a].map(|v| v.to_array()),
                    [0x45674f, 0x4e7558, 0x476e4f][k % 3],
                );
                for (p, q, tint) in [(a, b, 0x365a4d), (a, top, 0x527451), (b, top, 0x608055)] {
                    m.tri(tip.to_array(), p.to_array(), q.to_array(), tint);
                }
            }
            m.tile(start, jh_art::FOLIAGE, 8.);
        }
    }
}

fn outcrops(m: &mut Mesh, d: &District) {
    // A broken spine of rock between the ascent and the faster return leg.
    // Keep the full skirt beyond the rails, even on the steepest face.
    for (x, z, h) in [
        (-4070., -1080., 95.),
        (-4530., -1050., 147.),
        (-4900., -1100., 188.),
        (-5270., -1060., 154.),
        (-5600., -1020., 105.),
        (-6760., -1300., 188.),
        (-6910., -740., 246.),
        (-6800., 80., 205.),
        (-6540., 430., 135.),
        (-5700., 930., 283.),
        (-5250., 710., 315.),
        (-4980., 1090., 216.),
        (-4560., -3530., 170.),
        (-5590., -3140., 238.),
        (-6470., -3060., 332.),
        (-7060., -3320., 220.),
        (-7490., -3980., 267.),
    ] {
        let radius = d.clearance(x, z).min(460.) - 35.;
        if radius < 65. {
            continue;
        }
        let vertex = |i: usize, scale: f32, rise: f32| {
            let a = TAU * (i % 17) as f32 / 17.;
            let r = radius * scale * (0.88 + 0.11 * (a * 7.).sin());
            let u = x + r * a.cos();
            let v = z + r * a.sin();
            [
                u,
                District::height(u, v) + rise * h * (1. + 0.12 * (a * 5.).cos()) - 6.,
                v,
            ]
        };
        let rock = [0x676c6b, 0x555f63, 0x727876, 0x606665];
        let start = m.verts.len();
        for i in 0..17 {
            let foot = |k| vertex(k, 1., 0.);
            let crest = |k| vertex(k, 0.46, 0.76);
            let shelf = |k| vertex(k, 0.68, 0.42);
            m.quad(
                [foot(i), foot(i + 1), shelf(i + 1), shelf(i)],
                [0x46654e, 0x3b6049, 0x597356][i % 3],
            );
            m.quad(
                [shelf(i), shelf(i + 1), crest(i + 1), crest(i)],
                rock[i % 4],
            );
            let summit = if h > 240. {
                [0xdaceda, 0xe6e1df, 0xbdbed1][i % 3]
            } else {
                rock[(i + 2) % 4]
            };
            m.tri(crest(i), crest(i + 1), vertex(0, 0., 1.), summit);
        }
        m.tile(start, jh_art::MOUNTAINS, 40.);
    }
}

// Back the uphill shoulder with a battered stone wall. Taper each end
// into the hillside and keep the full section away from side roads.
fn cut_bank(m: &mut Mesh, d: &District, a: Vec3, b: Vec3, uphill: Vec3, width: f32) {
    let base = |p: Vec3| {
        let q = p + uphill * (width + 2.);
        q + Vec3::Y * (District::height(q.x, q.z) - 0.35)
    };
    let (a, b) = (base(a), base(b));
    let bank = |p: Vec3| {
        let height = 6. + 2.1 * (p.z * 0.023).sin() + 1.1 * (p.x * 0.045).cos();
        let top = p + Vec3::Y * height + uphill * 1.3;
        let q = p + uphill * 15.;
        let back = q + Vec3::Y * (District::height(q.x, q.z) - 0.55 - q.y);
        [p, top, back]
    };
    let ([a, c, e], [b, f, g]) = (bank(a), bank(b));
    if [a, b, c, f, e, g]
        .iter()
        .any(|v| d.clearance(v.x, v.z) < 0.55)
    {
        return;
    }
    let shape = |v: [Vec3; 4]| v.map(|p| p.to_array());
    // Damp, moss-stained footings occupy the darkest band of the cut.
    let damp =
        |low: Vec3, high: Vec3| low.lerp(high, 0.19 + 0.057 * (low.x * 0.38 + low.z * 0.12).sin());
    let [l, r] = [damp(a, c), damp(b, f)];
    m.tiled_quad(shape([a, b, r, l]), 0x485549, jh_art::CONCRETE, 2.2);
    m.tiled_quad(shape([l, r, f, c]), 0x81817c, jh_art::CONCRETE, 2.2);
    m.tiled_quad(shape([c, f, g, e]), 0x59714c, jh_art::GRASS, 4.);
    for end in [[a, c, e], [b, f, g]] {
        m.tri(
            end[0].to_array(),
            end[1].to_array(),
            end[2].to_array(),
            0x5c5e56,
        );
    }
    // Retaining ribs and a pale coping make the slope legible at speed.
    let count = (a.distance(b) / 4.).ceil() as usize;
    for i in 0..count {
        let t = (i as f32 + 0.5) / count as f32;
        let low = a.lerp(b, t) - uphill * 0.06;
        let high = c.lerp(f, t) - uphill * 0.06;
        quad(
            m,
            (low + high) * 0.5,
            (high - low) * 0.5,
            (a - b).normalize() * 0.105,
            0x636764,
        );
    }
    quad(
        m,
        (c + f) * 0.5 - uphill * 0.09,
        (f - c) * 0.5,
        Vec3::Y * 0.15,
        0xb2ada1,
    );
}

fn overlook(m: &mut Mesh) {
    let y = District::height(-7520., -2300.);
    for side in [-1., 1.] {
        let center = Vec3::new(-7548., y + 0.036, -2300. + side * 22.);
        for i in -5..=5 {
            quad(
                m,
                center + Vec3::X * i as f32 * 3.2,
                Vec3::X * 0.07,
                Vec3::Z * 3.15,
                0xf6edce,
            );
        }
        quad(
            m,
            center + Vec3::Z * side * 3.15,
            Vec3::X * 16.,
            Vec3::Z * 0.07,
            0xf6edce,
        );
    }
    // A cedar kiosk and a striped windsock mark the high point from both roads.
    let hut = Vec3::new(-7593., y, -2300.);
    let up = Vec3::Y;
    m.tiled_block(
        (hut + up * 1.87).to_array(),
        [9., 4.2, 17.],
        0x815b45,
        jh_art::WOOD,
        2.,
    );
    for side in [-1., 1.] {
        let front = hut + Vec3::X * 4.6 + Vec3::Z * side * 4.6;
        m.decal(
            front + up * 1.72,
            Vec3::NEG_Z * 3.08,
            up * 1.17,
            jh_art::RURAL_WINDOW,
            0xfff5d5,
        );
        let edge = hut + Vec3::X * side * 6. + up * 3.5;
        let ridge = hut + up * 6.8;
        let span = Vec3::Z * 9.6;
        m.tiled_quad(
            [edge - span, edge + span, ridge + span, ridge - span].map(|p| p.to_array()),
            0x36405a,
            jh_art::ROOF,
            3.,
        );
        let end = hut + Vec3::Z * side * 8.5;
        m.tri(
            (end + up * 6.8).to_array(),
            (end + up * 3.5 + Vec3::X * 6.).to_array(),
            (end + up * 3.5 - Vec3::X * 6.).to_array(),
            0x5f403a,
        );
    }
    let door = hut + Vec3::X * 4.6;
    m.decal(
        door + up * 1.45,
        Vec3::NEG_Z,
        up * 1.45,
        jh_art::DOOR_01,
        0xffffff,
    );
    m.block((door + up * 3.61).to_array(), [0.52, 1.12, 5.5], 0x263e53);
    lettering(
        m,
        door + up * 3.61 + Vec3::X * 0.34,
        Vec3::NEG_Z,
        "520 M",
        0.18,
        0xffd862,
    );
    let pole = hut + Vec3::Z * 13.;
    m.block((pole + up * 6.).to_array(), [0.21, 12.3, 0.21], 0xe6e1da);
    let sock = |i: usize, j: usize| {
        let t = i as f32 / 7.;
        let a = TAU * j as f32 / 8.;
        let r = 0.78 - 0.47 * t;
        (pole + Vec3::new(t * 5.6, 11.5 + r * a.cos() - 1.35 * t * t, r * a.sin())).to_array()
    };
    for i in 0..7 {
        for j in 0..8 {
            m.quad(
                [
                    sock(i, j),
                    sock(i, j + 1),
                    sock(i + 1, j + 1),
                    sock(i + 1, j),
                ],
                if i % 2 == 0 { 0xf45124 } else { 0xfff4e6 },
            );
        }
    }
}

fn shrine_approach(m: &mut Mesh) {
    // The east-facing hall is a regular generated building. A pair of torii
    // frames its entrance, with stone lanterns beside the walk.
    let path = Vec3::new(-6013., District::height(-6013., -895.), -895.);
    let up = Vec3::Y;
    quad(m, path - up * 0.04, Vec3::X * 16., Vec3::Z * 4.2, 0xd5b58d);
    for offset in [-9., 9.] {
        let gate = path + Vec3::X * offset;
        for side in [-1., 1.] {
            let post = gate + Vec3::Z * side * 3.7;
            m.block((post + up * 3.65).to_array(), [0.64, 7.7, 0.64], 0xd84024);
            m.block((post + up * 0.48).to_array(), [0.82, 1.35, 0.82], 0x393744);
            let lamp = gate + Vec3::Z * side * 5.6 + Vec3::X * 2.;
            m.block((lamp + up * 0.75).to_array(), [0.64, 1.8, 0.64], 0x747370);
            m.block((lamp + up * 1.95).to_array(), [0.97, 0.65, 0.97], 0xffcc7d);
            m.block((lamp + up * 2.4).to_array(), [1.36, 0.26, 1.36], 0x484a53);
        }
        m.block((gate + up * 5.7).to_array(), [0.48, 0.55, 10.3], 0xd84024);
        m.block((gate + up * 6.4).to_array(), [0.57, 1.4, 0.95], 0x4a3632);
        m.block((gate + up * 7.25).to_array(), [0.85, 0.68, 11.7], 0xd84024);
        m.block((gate + up * 7.75).to_array(), [1.1, 0.36, 12.6], 0x33313e);
    }
}

#[test]
fn ridge_scenery_keeps_the_road_and_shrine_approach_clear() {
    let track = simulation::Track::default();
    let mut mesh = Mesh {
        layer: 1,
        ..Default::default()
    };
    build(&mut mesh, &track.district);
    println!("Ridge scenery triangles {}", mesh.verts.len() / 3);
    assert!(mesh.verts.len() / 3 <= 125_000);
    for vertex in &mesh.verts {
        let [x, y, z] = vertex.p;
        if vertex.material == jh_art::FOLIAGE {
            assert!((x + 6040.).abs() > 40. || (z + 895.).abs() > 16.);
            // No crown may reach a ray from the overlook to either
            // side of the city, even on top of the steeper shoulders.
            let east = x + 7473.;
            if (0. ..3500.).contains(&east) && (-0.125 * east..0.29 * east).contains(&(z + 2300.)) {
                assert!(y < 522. - 0.09 * east, "blocked city at {:?}", vertex.p);
            }
        }
        if y > District::height(x, z) + 0.05 {
            assert!(track.district.clearance(x, z) > 0., "{:?}", vertex.p);
        }
    }
}
