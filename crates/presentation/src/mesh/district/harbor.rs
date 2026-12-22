//! The east suspension bridge and the red steel arches share the same
//! driving profile. Water, ships and quay walls stay below that surface.
use super::{CREAM, DARK, District, Mesh, Vec3, lettering, quad};

pub(super) fn build(m: &mut Mesh, d: &District) {
    let north = District::BAY_NORTH;
    let south = District::BAY_SOUTH;
    let west = District::BAY_WEST;
    for i in 0..94 {
        let x = west + i as f32 * 50.;
        for j in 0..16 {
            let z = south - j as f32 * 50.;
            m.slab(x, -4., z, 50., 50., 0x38758b);
            for k in 0..3 {
                let seed = (i * 71 + j * 17 + k * 37) as f32;
                m.slab(
                    x + 20. + seed.sin() * 17.,
                    -3.95,
                    z - 24. + (seed * 3.).cos() * 21.,
                    5. + seed.cos() * 3.,
                    0.45,
                    0x83b2ba,
                );
            }
        }
        if x >= District::PACIFIC_WEST {
            continue;
        }
        for z in [north, south] {
            m.tiled_block(
                [x + 25., -2.1, z],
                [50., 4., 0.6],
                0x79757b,
                jh_art::CONCRETE,
                3.,
            );
        }
    }
    m.block(
        [west, -2.1, (north + south) * 0.5],
        [1., 4., south - north],
        0x696678,
    );
    for (i, x) in District::BRIDGES.into_iter().enumerate() {
        let height = |z| District::height(x, z);
        let width = d
            .roads
            .iter()
            .find(|r| r.a == [x, south])
            .unwrap()
            .half_width;
        for side in [-1., 1.] {
            let u = x + side * (width + 1.1);
            let at = |z: f32| Vec3::new(u, height(z), z);
            for j in 0..100 {
                let z = north + j as f32 * 8.;
                let a = at(z);
                let b = at(z + 8.);
                let half = (b - a) * 0.5;
                quad(m, a + half - Vec3::Y * 1.1, half, Vec3::Y * 1.1, 0x465169);
                quad(m, a + half + Vec3::Y * 0.83, half, Vec3::Y * 0.06, CREAM);
                if j % 4 == 0 {
                    m.block([u, height(z) + 3.8, z], [0.19, 7.7, 0.19], DARK);
                    m.block(
                        [u - side * 1.35, height(z) + 7.6, z],
                        [2.9, 0.16, 0.4],
                        CREAM,
                    );
                }
            }
            if i == 0 {
                for z in [south - 200., north + 200.] {
                    let y = height(z) + 75.;
                    m.tiled_block(
                        [u + side * 2., y * 0.5 - 2., z],
                        [4., y + 5., 6.],
                        0xe2e4eb,
                        jh_art::CONCRETE,
                        4.,
                    );
                    if side > 0. {
                        for h in [y - 4., y - 23., y - 60.] {
                            m.block([x, h, z], [2. * width + 6., 3., 4.], 0xe4dfdf);
                            m.block([x, h - 1.4, z], [2. * width + 4., 0.8, 4.2], 0x6e7c98);
                        }
                    }
                    m.block([u + side * 2., y + 1., z], [1., 1., 1.], 0xff5b43);
                }
                let cable = |j: i32| {
                    let z = north + j as f32 * 10.;
                    let distance = (j - 40).abs() as f32 / 20.;
                    let top = height(south - 200.) + 72.;
                    let y = if distance <= 1. {
                        30. + (top - 30.) * distance * distance
                    } else {
                        top * (2. - distance) + 3. * (distance - 1.)
                    };
                    Vec3::new(u + side * 0.6, y, z)
                };
                for j in 0..80 {
                    let a = cable(j);
                    let b = cable(j + 1);
                    beam(m, a, b, 0.45, 0xfff6e7);
                    beam(m, a, at(a.z), 0.10, 0xd6dfef);
                }
            } else {
                for j in 0..4 {
                    let z0 = north + j as f32 * 200.;
                    let rib = |k: i32| {
                        let z = z0 + k as f32 * 10.;
                        let f = k as f32 * 0.1 - 1.;
                        at(z) + Vec3::Y * (0.8 + 34. * (1. - f * f))
                    };
                    for k in 0..20 {
                        let a = rib(k);
                        let b = rib(k + 1);
                        beam(m, a, b, 0.8, 0xd54131);
                        beam(m, a, at(a.z), 0.19, 0x893644);
                        if k % 3 == 0 && k > 2 && k < 18 && side > 0. {
                            m.block([x, a.y, a.z], [2. * width + 1.2, 1., 1.4], 0xc03635);
                        }
                    }
                }
            }
        }
        for j in 1..8 {
            let z = north + j as f32 * 100.;
            let y = height(z);
            m.block([x, y * 0.5 - 3., z], [13., y + 3., 5.], 0x69758a);
            m.block([x, y - 1.95, z], [2. * width, 1., 6.], 0x888692);
        }
    }
    for (x, z) in [(-915., -1830.), (-1550., -2280.), (-2390., -1940.)] {
        m.block([x, -1.9, z], [92., 5., 19.], 0x293a54);
        m.block([x + 34., 5., z], [14., 10., 16.], CREAM);
        m.block([x + 34., 9., z], [15., 2.3, 17.], 0x355371);
        for i in 0..5 {
            for j in 0..3 {
                m.block(
                    [x - 38. + i as f32 * 13., 4., z + 6. * (j as f32 - 1.)],
                    [12.6, 7., 5.7],
                    [0xd85439, 0x385887, 0xe69a46, 0x238778][(i + j) % 4],
                );
            }
        }
    }
    flyover(m, d);
    parking(m, d);
}

fn beam(m: &mut Mesh, a: Vec3, b: Vec3, r: f32, tint: u32) {
    let half = (b - a) * 0.5;
    let across = half.cross(Vec3::X).normalize() * r;
    for axis in [across, Vec3::X * r] {
        quad(m, a + half, half, axis, tint);
    }
}

fn flyover(m: &mut Mesh, d: &District) {
    let road = d.roads.iter().find(|r| r.is_flyover()).unwrap();
    let x = road.a[0];
    let r = road.half_width;
    let at = |z| Vec3::new(x, District::flyover_height(z), z);
    // Three-meter sections keep the vertical chord error below 3 mm.
    for j in 0..170 {
        let a = at(road.a[1] - j as f32 * 3.);
        let b = at(a.z - 3.);
        let mid = (a + b) * 0.5;
        let half = (b - a) * 0.5;
        let start = m.verts.len();
        quad(m, mid + Vec3::Y * 0.016, half, Vec3::X * r, 0x545b70);
        m.tile(start, jh_art::ASPHALT, 5.);
        quad(m, mid - Vec3::Y * 1.2, half, Vec3::X * r, 0x34405b);
        if mid.y > 0.1 {
            quad(m, mid + Vec3::Y * 0.035, half, Vec3::X * 0.13, 0xffbf5f);
        }
        for sign in [-1., 1.] {
            quad(
                m,
                mid + Vec3::X * (sign * r) - Vec3::Y * 0.60,
                half,
                Vec3::Y * 0.60,
                0x4e6380,
            );
        }
    }
    for rail in d.rails.iter().filter(|r| r.flyover) {
        let a = Vec3::new(rail.a[0], District::flyover_height(rail.a[1]), rail.a[1]);
        let b = Vec3::new(rail.b[0], District::flyover_height(rail.b[1]), rail.b[1]);
        quad(
            m,
            (a + b) * 0.5 + Vec3::Y * 0.28,
            (b - a) * 0.5,
            Vec3::Y * 0.37,
            0xd2cbc0,
        );
        let inside = Vec3::X * (x - a.x).signum();
        quad(
            m,
            (a + b) * 0.5 + Vec3::Y * 0.65 - inside * 0.055,
            (b - a) * 0.5,
            inside * 0.055,
            CREAM,
        );
    }
    for distance in [-120., -80., -40., -16., 16., 40., 80., 120.] {
        let p = at(District::CROSSING_Z + distance);
        m.tiled_block(
            [x, p.y * 0.5 - 0.8, p.z],
            [8., p.y - 0.8, 3.],
            0x989394,
            jh_art::CONCRETE,
            3.,
        );
    }
}

// The ground continues below both elevated ramps at grass level. Match
// landscape's 50 m grid on all four edges, including the low hill to the east.
fn parking(m: &mut Mesh, d: &District) {
    let start = m.verts.len();
    for i in 0..11 {
        for j in 0..12 {
            let x = -2650. + i as f32 * 50.;
            let z = -450. - j as f32 * 50.;
            m.slab(x, -0.14, z, 50., 50., 0x658554);
        }
    }
    m.tile(start, jh_art::GRASS, 5.);
    for v in &mut m.verts[start..] {
        if v.p[0] >= -2100. {
            v.p[1] += District::height(v.p[0], v.p[2]);
        }
    }
    let [x, z] = District::PARKING_AREA;
    let centre = Vec3::new(x, 0., z);
    for [radius, width, _] in District::PARKING_RAMPS {
        // Match the exact polygonal road chords on both elevated quarters.
        let point = |[a, b]: [f32; 2]| Vec3::new(a, 0., b);
        let ramp = d.roads.iter().filter(|r| {
            r.half_width == width
                && r.a[1].min(r.b[1]) >= z
                && (point(r.a).distance(centre) - radius).abs() < 0.5
                && (point(r.b).distance(centre) - radius).abs() < 0.5
        });
        for (i, road) in ramp.enumerate() {
            let [a, b] = [road.a, road.b].map(point);
            let radial = |p: Vec3| (p - centre).normalize();
            let at = |p: Vec3, offset: f32, h: f32| {
                p + radial(p) * offset + Vec3::Y * (District::height(p.x, p.z) + h)
            };
            let strip = |m: &mut Mesh, u, v, h, k, tint| {
                m.quad(
                    [at(a, u, h), at(b, u, h), at(b, v, k), at(a, v, k)].map(|p| p.to_array()),
                    tint,
                );
            };
            // Paired steel edge girders, shadowed soffit and a continuous
            // colored fascia that identifies the parking turn from below.
            let span = width + 0.45;
            let color = if width > 8. { 0x517392 } else { 0x197d78 };
            strip(m, -span, span, -1.75, -1.75, 0x39475d);
            for side in [-span, span] {
                strip(m, side, side, -1.76, 0.30, color);
                strip(m, side, side * 1.001, -0.46, -0.24, CREAM);
                strip(m, side, side * 0.96, -1.72, -1.46, 0x283851);
                strip(m, side, side, 0.42, 0.91, 0xdee2dc);
            }
            let y = District::height(a.x, a.z);
            if i % 2 == 0 && y > 2.0 {
                let u = radial(a);
                let tangent = u.cross(Vec3::Y);
                m.tiled_block(
                    [a.x, y * 0.5 - 0.9, a.z],
                    [3.5, y - 1.35, 3.5],
                    0x93949b,
                    jh_art::CONCRETE,
                    3.,
                );
                let cap = at(a, 0., -1.95);
                for side in [-1., 1.] {
                    quad(
                        m,
                        cap + tangent * side * 1.88,
                        u * width * 0.78,
                        Vec3::Y * 0.61,
                        0xada9ac,
                    );
                    quad(
                        m,
                        cap + u * side * width * 0.78,
                        tangent * 1.88,
                        Vec3::Y * 0.61,
                        0x8d9297,
                    );
                }
                quad(
                    m,
                    cap - Vec3::Y * 0.61,
                    u * width * 0.78,
                    tangent * 1.88,
                    0x767c8a,
                );
            }
            if i % 3 == 1 {
                let base = at(a, span - 0.15, 0.);
                let u = radial(a);
                let head = base + Vec3::Y * 8.1;
                m.block(
                    (base + Vec3::Y * 4.).to_array(),
                    [0.18, 8.2, 0.18],
                    0x3d4b64,
                );
                quad(m, head - u * 1.53, u * 1.6, Vec3::Y * 0.10, DARK);
                m.block((head - u * 3.).to_array(), [0.9, 0.28, 0.9], 0xffe6a3);
            }
        }
    }
    // Evergreen belts follow the concrete loops. Gaps in the inner
    // planting allow views of both decks from the parked cars.
    for (radius, count) in [(118., 80), (190., 113)] {
        for i in 0..count {
            let t = std::f32::consts::TAU * i as f32 / count as f32;
            let phase = ((i * 41 + 3) % 89) as f32 / 89.;
            if (i / 5) % 4 == 2 || (radius < 150. && t.sin() > 0.86) {
                continue;
            }
            let p = centre + Vec3::new(t.cos(), 0., t.sin()) * (radius + 13. * (phase - 0.5));
            if d.clearance(p.x, p.z) < 11. {
                continue;
            }
            let tints = if i % 3 == 0 {
                [0x859754, 0x658049, 0x465e4b]
            } else {
                [0x51795a, 0x3c654d, 0x2f5048]
            };
            super::ridge::tree(m, p, 8. + 6. * phase, 3.7 + phase, phase, tints);
        }
    }
    parking_bays(m, centre);
    service_hall(m, centre);
}

fn parking_bays(m: &mut Mesh, centre: Vec3) {
    let [x, _, z] = centre.to_array();
    // Leave a two-way east-west aisle and a pedestrian spine between
    // blocks. The eastern bank nearest the hall includes teal EV bays.
    let stroke = |m: &mut Mesh, u, v, w, d| {
        quad(
            m,
            Vec3::new(x + u, 0.041, z + v),
            Vec3::X * w * 0.5,
            Vec3::Z * d * 0.5,
            CREAM,
        );
    };
    for side in [-1., 1.] {
        // Three double rows of car stalls, plus a long truck bay
        // on the south side of the outer aisle.
        for (row, count, pitch, depth) in [
            (-39., 18, 3., 5.7),
            (-17., 21, 3., 5.7),
            (17., 21, 3., 5.7),
            (39., 13, 4.2, 6.8),
        ] {
            let base = side * 7.;
            for i in 0..=count {
                let u = base + side * pitch * i as f32;
                if side > 0. && row == -39. && i < 6 {
                    m.slab(x + u, 0.028, z + row + depth, pitch, 2. * depth, 0x358c86);
                }
                stroke(m, u, row, 0.19, depth * 2.);
            }
            let w = pitch * count as f32;
            stroke(
                m,
                base + side * w * 0.5,
                if row > 30. { row + depth } else { row },
                w,
                0.19,
            );
        }
        for i in 0..15 {
            stroke(m, 0., side * (11.6 + i as f32 * 2.7), 5., 1.1);
        }
        // White turn arrows are visible from either parking entrance.
        for (lane, dir) in [(-27.5, 1.), (-3.0, -1.), (3., 1.), (27.5, -1.)] {
            let p = Vec3::new(x + side * 39., 0.041, z + lane);
            quad(m, p, Vec3::X * 1.86, Vec3::Z * 0.19, CREAM);
            for half in [-1., 1.] {
                let rise = Vec3::Z * half * 0.60;
                quad(
                    m,
                    p + Vec3::X * dir * 1.41 + rise,
                    Vec3::X * 0.34,
                    rise - Vec3::X * dir * 0.7,
                    CREAM,
                );
            }
        }
        for i in 0..8 {
            stroke(m, side * (10. + i as f32 * 9.), 0., 4.3, 0.20);
        }
    }
    // Four corner floodlights, with the masts outside the drivable union.
    for side in [-1., 1.] {
        for end in [-1., 1.] {
            let foot = centre + Vec3::new(side * 66., 0., end * 52.);
            m.block(
                (foot + Vec3::Y * 8.).to_array(),
                [0.35, 16.4, 0.35],
                0x495574,
            );
            m.block((foot + Vec3::Y * 16.).to_array(), [4.8, 0.42, 0.56], DARK);
            for j in -2..=2 {
                let head = foot + Vec3::new(j as f32, 16.1, -end * 0.49);
                m.block(head.to_array(), [0.90, 1.4, 0.48], 0x586074);
                quad(
                    m,
                    head - Vec3::Z * end * 0.25,
                    Vec3::X * 0.38,
                    Vec3::Y * 0.61,
                    0xffeba9,
                );
            }
        }
    }
}

// A two-story rest stop facing south. The deep arcade shelters the shop
// entrances. The pylon and the roof lettering read above both guardrails.
fn service_hall(m: &mut Mesh, centre: Vec3) {
    let [x, _, z] = centre.to_array();
    let up = Vec3::Y;
    let at = |u, y, v| Vec3::new(x + u, y, z + v);
    let glass = 0x446984;
    let jade = 0x097762;
    m.tiled_block(
        at(0., 0., -73.).to_array(),
        [104., 0.55, 38.],
        0xb8b3a8,
        jh_art::CONCRETE,
        3.,
    );
    m.tiled_block(
        at(0., 4.8, -76.).to_array(),
        [75., 9.4, 24.],
        0xe6dacc,
        jh_art::CONCRETE,
        3.,
    );
    m.block(at(0., 4.19, -73.).to_array(), [77., 0.7, 28.], jade);
    m.block(at(0., 4.54, -73.).to_array(), [77.4, 0.19, 28.5], 0xf5bb49);
    m.block(at(0., 9.64, -76.).to_array(), [79., 0.63, 27.], DARK);
    m.block(at(0., 10.02, -76.).to_array(), [79.2, 0.21, 27.2], CREAM);
    for j in -8..=8 {
        let u = j as f32 * 4.25;
        for y in [2.15, 6.84] {
            m.block(at(u, y, -63.83).to_array(), [4.11, 3.15, 0.38], glass);
            quad(
                m,
                at(u, y + 0.56, -63.61),
                Vec3::X * 2.04,
                up * 0.13,
                0x8fc5cf,
            );
            quad(m, at(u, y, -63.59), Vec3::X * 0.06, up * 1.58, 0xa6b7bc);
        }
        if j % 2 == 0 {
            m.block(at(u, 2.1, -60.).to_array(), [0.48, 4., 0.48], 0xf0e3c8);
        }
    }
    for (u, text) in [(-23., "MARKET"), (0., "BAY PA"), (23., "CAFE")] {
        m.block(at(u, 4.45, -58.8).to_array(), [14., 2.16, 0.49], jade);
        lettering(m, at(u, 4.45, -58.50), Vec3::X, text, 0.31, CREAM);
    }
    // A steel frame carries large letters above the open parking aisles.
    for u in [-15., -5., 5., 15.] {
        m.block(at(u, 12.7, -66.).to_array(), [0.42, 6., 0.42], DARK);
    }
    m.block(at(0., 14.5, -65.6).to_array(), [37., 6., 0.62], jade);
    lettering(m, at(0., 14.5, -65.24), Vec3::X, "BAY PA", 0.97, CREAM);
    for u in [-26., -12., 12., 26.] {
        m.block(at(u, 10.92, -80.).to_array(), [8., 1.86, 5.], 0x929597);
        for n in -2..=2 {
            quad(
                m,
                at(u, 11.89, -80. + n as f32 * 0.79),
                Vec3::X * 3.65,
                Vec3::Z * 0.18,
                DARK,
            );
        }
    }
    // Pylon with two readable faces beside the eastern entrance.
    m.block(at(47., 11., -61.).to_array(), [2.1, 22., 2.1], 0x42576a);
    m.block(at(47., 19.8, -61.).to_array(), [9., 9., 2.3], CREAM);
    for side in [-1., 1.] {
        quad(
            m,
            at(47., 19.8, -61. + side * 1.19),
            Vec3::X * 4.21,
            up * 4.21,
            0x2c579b,
        );
        lettering(
            m,
            at(47., 19.8, -61. + side * 1.23),
            Vec3::X * side,
            "P",
            1.33,
            CREAM,
        );
    }
    // Green overhead guide to the two lanes at the southbound fork.
    for u in [-2095., -2065.] {
        m.block([u, 4.5, -1022.], [0.44, 9.4, 0.44], 0x697982);
    }
    m.block([-2080., 8.85, -1022.], [30.3, 0.69, 0.50], DARK);
    for (u, text) in [(-2086.3, "BAY PA"), (-2073.7, "LOOP")] {
        m.block([u, 8.17, -1022.45], [12., 4.08, 0.55], jade);
        lettering(m, Vec3::new(u, 8.73, -1022.78), -Vec3::X, text, 0.28, CREAM);
        let tip = Vec3::new(u, 6.63, -1022.78);
        for dir in [-1., 1.] {
            let arm = Vec3::X * dir * 0.55 + up * 0.4;
            quad(m, tip + arm, arm, up * 0.18, CREAM);
        }
    }
}
