//! B600. Narrow, straight-waisted three-door liftback with raised lamps.
use super::*;
const PEARL: u32 = 0xfff8e8;
const RUBBER: u32 = 0x252938;
pub(super) const BODY: shell::Shell = shell::Shell {
    paint: PEARL,
    flare: 875,
    lip: PEARL,
    rocker: RUBBER,
    sections: &[
        [-2018, 712, 650, 679, 201],
        [-1920, 796, 686, 701, 167],
        [-1660, 810, 766, 736, 151],
        [-1230, 812, 811, 794, 148],
        [-740, 812, 846, 849, 148],
        [860, 812, 888, 903, 148],
        [1610, 812, 918, 936, 160],
        [2024, 785, 900, 924, 201],
        [2090, 734, 858, 883, 256],
    ],
};

pub(super) fn finish(m: &mut Mesh) {
    cabin::Cabin {
        front: [763, 831, -791],
        rear: [766, 891, 1842],
        roof: &[
            [621, 1275, -156],
            [620, 1300, 84],
            [623, 1297, 726],
            [632, 1274, 909],
        ],
        pillars: &[[33, 44], [505, 579], [539, 636], [899, 918], [1000, 1000]],
        frame: PEARL,
        roof_color: PEARL,
        race: false,
    }
    .build(m);
    mirrors(m, [727, 884, -561], [955, 953, -488], 101, RUBBER);

    for s in SIDES {
        // Black skirt, pale inset stripe and two fine belt mouldings.
        for (z, t) in [(-1935, -1588), (-779, 930), (1741, 2049)] {
            let x = 813 * s;
            side(m, x, [z, 196, t, 385], RUBBER);
            side(m, x + s, [z, 362, t, 381], 0x525864);
            side(m, x + s, [z, 410, t, 432], TRIM);
        }
        side(m, 814 * s, [-729, 381, -720, 783], 0x6a6a6e);
        side(m, 814 * s, [524, 381, 536, 835], 0x696871);
        side(m, 814 * s, [325, 718, 482, 758], TRIM);
        side(m, 815 * s, [341, 739, 471, 750], 0x636671);
        bar(m, [s * 779, 826, -757], [s * 778, 889, 1825], 17, 21, INK);
        BODY.stripe(m, s, [-1770, 397, 405], [-802, 469, 480], 5, 0xbab5aa);
        BODY.stripe(m, s, [-1524, 634, 645], [-816, 687, 697], 6, 0xe0dbcf);
        // Folded three-sided bucket, separate silver bezel and reflector.
        let l = s * 380;
        let r = s * 712;
        let bucket = [
            [l, 901, -1861],
            [r, 901, -1861],
            [r, 752, -1530],
            [l, 752, -1530],
        ];
        quad(m, bucket, PEARL);
        for x in [l, r] {
            m.tri(
                metres([x, 901, -1861]),
                metres([x, 677, -1861]),
                metres([x, 752, -1530]),
                TRIM,
            );
        }
        face(m, -1862, [l, 689, r, 900], INK);
        face(m, -1864, [s * 404, 728, s * 685, 882], 0x728497);
        face(m, -1866, [s * 415, 741, s * 674, 873], ICE);
        for i in 0..9 {
            face(
                m,
                -1867,
                [s * (421 + i * 29), 746, s * (424 + i * 29), 863],
                0xc9dbe5,
            );
        }
        face(m, -2027, [s * 402, 535, s * 719, 616], 0xfff3da);
        face(m, -2030, [s * 569, 535, s * 720, 616], AMBER);
        face(m, -2056, [s * 373, 241, s * 628, 316], 0xf4cf69);
    }
    brick(m, [0, 564, -1995], [1494, 155, 55], TRIM);
    for i in 0..3 {
        face(m, -2025, [-337, 522 + i * 38, 337, 537 + i * 38], INK);
    }
    brick(m, [0, 409, -1994], [1580, 164, 114], RUBBER);
    face(m, -2053, [-755, 448, 755, 475], 0x464956);
    brick(m, [0, 250, -1985], [1550, 151, 122], TRIM);
    face(m, -2053, [-338, 198, 338, 305], INK);
    brick(m, [0, 165, -1994], [1606, 49, 132], INK);
    // Black rear garnish spans the hatch and wraps around the quarter panels.
    brick(m, [0, 674, 2083], [1502, 238, 53], INK);
    brick(m, [0, 406, 2042], [1560, 225, 204], RUBBER);
    face(m, 2145, [-747, 477, 747, 502], 0x515664);
    plate(m, [0, 652, 2116], "13-86");
    for s in SIDES {
        face(m, 2112, [s * 219, 572, s * 729, 776], 0x791226);
        face(m, 2114, [s * 239, 696, s * 533, 760], 0xff5746);
        face(m, 2115, [s * 545, 696, s * 709, 760], AMBER);
        face(m, 2114, [s * 244, 606, s * 322, 676], 0xffeee2);
        m.layer = 3;
        for i in 0..2 {
            face(
                m,
                2116,
                [s * (334 + 191 * i), 604, s * (514 + 191 * i), 683],
                STOP,
            );
        }
        m.layer = 2;
        quad(
            m,
            [
                [s * 772, 581, 2108],
                [s * 803, 588, 1910],
                [s * 803, 757, 1910],
                [s * 772, 775, 2108],
            ],
            0xb52330,
        );
        quad(
            m,
            [
                [s * 782, 306, 2115],
                [s * 802, 284, 1920],
                [s * 802, 457, 1920],
                [s * 782, 489, 2115],
            ],
            RUBBER,
        );
        brick(m, [s * 503, 964, 1950], [55, 93, 91], TRIM);
    }
    for x in [-624, -386, 386, 624] {
        face(m, 2145, [x - 58, 359, x + 58, 391], INK);
    }
    bar(m, [-776, 1008, 1975], [776, 1008, 1975], 44, 174, RUBBER);
    brick(m, [510, 239, 2057], [118, 112, 132], TRIM);
    lens(m, [510, 239, 2127], 55, CHROME, INK);
}
