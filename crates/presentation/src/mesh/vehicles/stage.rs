//! Three-door gravel car. Rising belt line and tail lamps in the rear pillars.
use super::*;
const BLUE: u32 = 0x194ca8;
const SKY: u32 = 0x469be4;
const RED: u32 = 0xef3439;
const WHITE: u32 = 0xf1f3f4;

pub(super) const BODY: shell::Shell = shell::Shell {
    paint: WHITE,
    flare: 885,
    lip: WHITE,
    rocker: BLUE,
    sections: &[
        [-2002, 587, 637, 668, 259],
        [-1898, 776, 732, 711, 205],
        [-1604, 840, 809, 782, 169],
        [-1239, 844, 861, 832, 171],
        [-922, 844, 864, 892, 172],
        [204, 844, 919, 932, 172],
        [1300, 844, 982, 984, 176],
        [1846, 833, 1012, 1006, 211],
        [2015, 748, 982, 965, 254],
    ],
};

pub(super) fn finish(m: &mut Mesh) {
    cabin::Cabin {
        front: [765, 833, -1051],
        rear: [780, 969, 1952],
        roof: &[
            [604, 1302, -204],
            [642, 1369, 100],
            [664, 1385, 687],
            [678, 1372, 1204],
            [682, 1316, 1630],
        ],
        pillars: &[[28, 53], [488, 387], [521, 427], [923, 930], [1000, 1000]],
        frame: WHITE,
        roof_color: WHITE,
        race: true,
    }
    .build(m);
    mirrors(m, [747, 901, -718], [981, 1006, -711], 110, BLUE);
    // The scoop and dual antenna sit clear of the convex roof.
    brick(m, [0, 1441, 322], [468, 64, 289], BLUE);
    face(m, 176, [-194, 1423, 194, 1460], INK);
    bar(m, [-90, 1417, 683], [-93, 1662, 826], 9, 9, TRIM);
    bar(m, [105, 1407, 927], [110, 1596, 1033], 8, 8, TRIM);

    brick(m, [0, 378, -2016], [1434, 248, 130], BLUE);
    brick(m, [0, 231, -2019], [1502, 56, 146], INK);
    quad(
        m,
        [
            [-353, 272, -2085],
            [353, 272, -2085],
            [423, 465, -2085],
            [-423, 465, -2085],
        ],
        INK,
    );
    for i in 0..5 {
        face(m, -2086, [-343, 288 + i * 35, 343, 302 + i * 35], 0x58667a);
    }
    quad(
        m,
        [
            [-269, 528, -2045],
            [269, 528, -2045],
            [418, 656, -2045],
            [-418, 656, -2045],
        ],
        INK,
    );
    face(m, -2048, [-247, 585, 247, 601], 0x475873);

    for s in SIDES {
        let p = |x, y, z| [s * x, y, z];
        let x = 846 * s;
        // Swept triangular headlamps with separate projector and indicator.
        quad(
            m,
            [
                p(302, 524, -2051),
                p(766, 576, -1980),
                p(782, 763, -1825),
                p(432, 694, -2021),
            ],
            TRIM,
        );
        quad(
            m,
            [
                p(766, 576, -1980),
                p(813, 542, -1889),
                p(830, 708, -1784),
                p(782, 763, -1825),
            ],
            0x778695,
        );
        quad(
            m,
            [
                p(337, 548, -2059),
                p(736, 591, -2003),
                p(758, 752, -1867),
                p(446, 681, -2032),
            ],
            0xbad4e3,
        );
        lens(m, p(500, 610, -2055), 58, 0x7793b1, ICE);
        lens(m, p(640, 627, -2039), 46, CHROME, ICE);
        face(m, -2084, [s * 489, 285, s * 669, 403], INK);
        face(m, -2085, [s * 531, 366, s * 662, 395], AMBER);
        BODY.stripe(m, s, [-2002, 69, 225], [-1048, 187, 403], 9, BLUE);
        BODY.stripe(m, s, [-2002, 28, 58], [-1048, 121, 170], 10, RED);
        for z in [-1550, -1469, -1388] {
            BODY.stripe(m, s, [z, 429, 603], [z + 44, 434, 603], 10, INK);
        }
        // Independent livery, plain race number and arch-mounted mud flaps.
        quad(
            m,
            [
                p(846, 228, -775),
                p(846, 228, 929),
                p(846, 705, 929),
                p(846, 429, -775),
            ],
            BLUE,
        );
        quad(
            m,
            [
                p(848, 391, -775),
                p(848, 669, 929),
                p(848, 723, 929),
                p(848, 436, -775),
            ],
            SKY,
        );
        quad(
            m,
            [
                p(850, 469, -775),
                p(850, 747, 929),
                p(850, 798, 929),
                p(850, 507, -775),
            ],
            RED,
        );
        for z in [-726, 471] {
            side(m, x + 6 * s, [z, 257, z + 10, 817], TRIM);
        }
        side(m, x + 8 * s, [254, 734, 408, 772], TRIM);
        side(m, x + 9 * s, [-544, 336, -80, 782], INK);
        side(m, x + 11 * s, [-532, 348, -92, 725], WHITE);
        race_number(m, [x + 14 * s, 536, -312], "4", 62, INK);
        bar(m, p(782, 839, -954), p(800, 960, 1834), 20, 18, BLUE);
        quad(
            m,
            [
                p(843, 296, -1625),
                p(840, 382, -1625),
                p(791, 479, -1918),
                p(781, 336, -1944),
            ],
            BLUE,
        );
        quad(
            m,
            [
                p(849, 349, 1741),
                p(849, 518, 1741),
                p(840, 518, 1846),
                p(840, 349, 1846),
            ],
            BLUE,
        );
        quad(
            m,
            [
                p(840, 349, 1846),
                p(840, 518, 1846),
                p(766, 576, 2017),
                p(766, 349, 2017),
            ],
            BLUE,
        );
        quad(
            m,
            [
                p(849, 851, 1745),
                p(849, 648, 1745),
                p(840, 648, 1846),
                p(840, 851, 1846),
            ],
            SKY,
        );
        quad(
            m,
            [
                p(840, 851, 1846),
                p(840, 648, 1846),
                p(766, 648, 2017),
                p(766, 804, 2017),
            ],
            SKY,
        );
        // Low, diagonal blue shoulder flashes behind the rear arches.
        quad(
            m,
            [
                p(850, 795, 976),
                p(850, 819, 1402),
                p(849, 902, 1741),
                p(850, 875, 1303),
            ],
            BLUE,
        );
        quad(
            m,
            [
                p(851, 770, 1064),
                p(851, 782, 1384),
                p(850, 836, 1610),
                p(851, 821, 1416),
            ],
            RED,
        );
        face(m, 2059, [s * 544, 479, s * 652, 517], RED);
        for z in [-763, 1755] {
            brick(m, p(749, 182, z), [248, 214, 19], TRIM);
        }
        // Rear lamps run from the belt to the outer tips of the roof spoiler.
        let light = |m: &mut Mesh, y, z, t, w, c| {
            let a = 785 - (y - 961) / 4;
            let b = 785 - (t - 961) / 4;
            quad(
                m,
                [
                    p(a - 65, y, z),
                    p(a + 27, y, z),
                    p(b + 27, t, w),
                    p(b - 65, t, w),
                ],
                c,
            );
            quad(
                m,
                [
                    p(a + 27, y, z),
                    p(a + 30, y, z - 134),
                    p(b + 30, t, w - 133),
                    p(b + 27, t, w),
                ],
                shade(c, 0.78),
            );
        };
        light(m, 949, 1999, 1343, 1683, 0x802735);
        m.layer = 3;
        light(m, 994, 1976, 1169, 1838, STOP);
        light(m, 1241, 1784, 1322, 1720, 0xee2c35);
        m.layer = 2;
        light(m, 1175, 1834, 1232, 1789, ICE);
        brick(m, p(585, 1363, 1649), [55, 93, 108], TRIM);
    }
    bar(m, [-747, 1390, 1752], [747, 1390, 1752], 47, 257, BLUE);
    bar(m, [-274, 1024, 1950], [471, 1054, 1919], 20, 22, TRIM);
    brick(m, [0, 463, 1988], [1517, 342, 140], BLUE);
    face(m, 2059, [-581, 321, 581, 393], TRIM);
    face(m, 2018, [-483, 861, 483, 889], BLUE);
    face(m, 2018, [-214, 839, 214, 858], TRIM);
    face(m, 2060, [-730, 586, 730, 610], SKY);
    plate(m, [0, 750, 2030], "04-19");
    lens(m, [502, 343, 2060], 65, CHROME, INK);
}
