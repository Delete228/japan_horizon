//! Long five-door 4x4. Upright glass, rear-mounted spare, steps and roof rails.
use super::*;
const JADE: u32 = 0x44878a;
const CLADDING: u32 = 0x405662;
pub(super) const BODY: shell::Shell = shell::Shell {
    paint: JADE,
    flare: 938,
    lip: JADE,
    rocker: CLADDING,
    sections: &[
        [-2260, 737, 965, 1002, 384],
        [-2150, 873, 1026, 1081, 289],
        [-1920, 893, 1052, 1104, 262],
        [-1025, 898, 1098, 1143, 253],
        [529, 898, 1109, 1148, 253],
        [1730, 898, 1143, 1160, 275],
        [2079, 889, 1145, 1172, 309],
        [2244, 829, 1127, 1153, 365],
    ],
};

pub(super) fn finish(m: &mut Mesh) {
    cabin::Cabin {
        front: [827, 1085, -1084],
        rear: [849, 1110, 2228],
        roof: &[
            [745, 1753, -489],
            [749, 1798, -202],
            [762, 1809, 1291],
            [751, 1777, 2085],
        ],
        pillars: &[
            [23, 36],
            [357, 288],
            [382, 329],
            [694, 648],
            [732, 706],
            [960, 951],
            [1000, 1000],
        ],
        frame: JADE,
        roof_color: JADE,
        race: false,
    }
    .build(m);
    mirrors(m, [815, 1138, -842], [1084, 1219, -770], 153, 0x98b7bd);
    // Chrome surround and the recessed centre below it.
    brick(m, [0, 838, -2276], [945, 351, 77], CHROME);
    quad(
        m,
        [
            [-348, 685, -2316],
            [348, 685, -2316],
            [438, 987, -2316],
            [-438, 987, -2316],
        ],
        INK,
    );
    for (i, x) in [350, 374, 397, 418].into_iter().enumerate() {
        face(
            m,
            -2318,
            [-x, 706 + i as i32 * 76, x, 742 + i as i32 * 76],
            0xb4c6d0,
        );
    }
    brick(m, [0, 556, -2255], [1624, 214, 118], JADE);
    face(m, -2318, [-402, 430, 402, 604], INK);
    for y in [464, 514, 564] {
        face(m, -2319, [-381, y, 381, y + 12], 0x42505b);
    }
    quad(
        m,
        [
            [-461, 316, -2179],
            [461, 316, -2179],
            [550, 427, -2330],
            [-550, 427, -2330],
        ],
        0x9eafb9,
    );
    for s in SIDES {
        let x = 902 * s;
        let p = |x, y, z| [s * x, y, z];
        quad(
            m,
            [
                p(420, 688, -2300),
                p(845, 700, -2264),
                p(827, 979, -2266),
                p(444, 992, -2300),
            ],
            TRIM,
        );
        quad(
            m,
            [
                p(461, 738, -2310),
                p(830, 741, -2276),
                p(816, 948, -2276),
                p(472, 962, -2310),
            ],
            0xb6ccdc,
        );
        lens(m, p(568, 849, -2311), 99, 0x596478, ICE);
        lens(m, p(739, 848, -2302), 68, CHROME, ICE);
        brick(m, p(652, 500, -2260), [244, 308, 104], CLADDING);
        face(m, -2316, [s * 572, 400, s * 739, 639], INK);
        lens(m, p(656, 519, -2320), 65, CHROME, ICE);
        face(m, -2321, [s * 582, 606, s * 724, 638], ICE);
        bar(m, p(478, 692, -2312), p(558, 387, -2308), 35, 34, CHROME);
        bar(
            m,
            p(750, 1126, -1042),
            p(688, 1070, -2089),
            14,
            26,
            0x72a3a8,
        );
        quad(
            m,
            [
                p(844, 700, -2264),
                p(873, 734, -2151),
                p(873, 971, -2151),
                p(827, 979, -2266),
            ],
            0xb9ccce,
        );
        quad(
            m,
            [
                p(844, 700, -2264),
                p(876, 742, -2151),
                p(876, 800, -2151),
                p(844, 759, -2264),
            ],
            AMBER,
        );
        brick(m, p(802, 552, -2183), [101, 236, 160], JADE);
        BODY.stripe(m, s, [-2104, 510, 564], [-1082, 625, 702], 6, 0x55989b);
        // Two doors per side. The long luggage pane wraps round the D pillar.
        for z in [-920, 115, 889] {
            side(m, x, [z, 346, z + 10, 1074], 0x183446);
        }
        for z in [-121, 669] {
            side(m, x + s, [z, 937, z + 171, 992], TRIM);
            brick(m, [x + 10 * s, 971, z + 85], [21, 32, 162], CHROME);
        }
        side(m, x, [-945, 308, 951, 415], CLADDING);
        side(m, x + s, [-944, 399, 951, 416], 0x92a2ad);
        brick(m, [s * 853, 249, 0], [165, 52, 1904], TRIM);
        bar(m, p(838, 1090, -1011), p(852, 1128, 2160), 23, 20, TRIM);
        for z in [-267, 912, 1908] {
            brick(m, p(655, 1842, z), [72, 81, 144], TRIM);
        }
        bar(m, p(655, 1878, -293), p(655, 1878, 1933), 44, 63, 0xa6b5c0);
        side(m, x + s, [-898, 765, -764, 810], CHROME);
        bar(m, p(902, 803, -896), p(902, 807, 951), 13, 9, 0x61969e);
        bar(m, p(904, 326, -948), p(904, 326, 941), 21, 19, 0x718997);
        for i in 0..3 {
            bar(
                m,
                p(905, 738, -874 + i * 39),
                p(905, 793, -885 + i * 39),
                18,
                8,
                INK,
            );
        }
        side(m, x, [1154, 862, 1373, 1032], CLADDING);
        side(m, x + s, [1163, 872, 1364, 1024], JADE);
        // Lamps flank the hinged tailgate. The low bumper carries reflectors.
        brick(m, p(742, 963, 2220), [203, 589, 109], 0x1e3142);
        face(m, 2277, [s * 660, 697, s * 823, 1237], 0x8e1d34);
        face(m, 2280, [s * 667, 903, s * 816, 1023], ICE);
        face(m, 2282, [s * 667, 986, s * 816, 1030], AMBER);
        m.layer = 3;
        for y in [719, 1051] {
            face(m, 2281, [s * 667, y, s * 816, y + 161], STOP);
        }
        m.layer = 2;
        quad(
            m,
            [
                p(847, 742, 2251),
                p(892, 755, 2059),
                p(892, 1087, 2059),
                p(847, 1135, 2251),
            ],
            0xa22634,
        );
        bar(m, p(639, 636, 2252), p(635, 1112, 2252), 16, 16, INK);
        brick(m, p(718, 497, 2256), [349, 294, 181], CLADDING);
        face(m, 2349, [s * 587, 443, s * 822, 506], 0xbc2236);
    }
    brick(m, [0, 502, 2265], [1494, 271, 145], CLADDING);
    brick(m, [0, 377, 2325], [966, 81, 49], 0x8799a8);
    brick(m, [0, 1787, 2160], [1510, 58, 232], JADE);
    m.layer = 3;
    face(m, 2278, [-231, 1766, 231, 1804], STOP);
    m.layer = 2;
    spare(m);
}

fn spare(m: &mut Mesh) {
    let point = |i: i32, r: i32, z| {
        let a = i as f32 * TAU / 24.;
        [
            (a.cos() * r as f32).round() as i32,
            916 + (a.sin() * r as f32).round() as i32,
            z,
        ]
    };
    for i in 0..24 {
        let f = 0.84 + 0.16 * (i as f32 * TAU / 24.).sin();
        for (r, z, t, w, c) in [
            (355, 2210, 355, 2478, TRIM),
            (355, 2478, 330, 2534, CLADDING),
            (330, 2534, 294, 2551, JADE),
        ] {
            quad(
                m,
                [
                    point(i, r, z),
                    point(i + 1, r, z),
                    point(i + 1, t, w),
                    point(i, t, w),
                ],
                shade(c, f),
            );
        }
        m.tri(
            metres(point(i, 294, 2551)),
            metres(point(i + 1, 294, 2551)),
            metres([0, 916, 2558]),
            JADE,
        );
    }
    brick(m, [0, 773, 2541], [393, 204, 46], CLADDING);
    plate(m, [0, 773, 2567], "20-50");
    face(m, 2560, [-128, 1015, 128, 1052], CHROME);
}
