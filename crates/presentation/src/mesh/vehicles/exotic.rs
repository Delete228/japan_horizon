//! Track special. The wheel humps sit above a sunken nose and black canopy.
use super::*;
const ALLOY: u32 = 0xd3dde8;
const SCARLET: u32 = 0xf33039;
const CARBON: u32 = 0x222937;

pub(super) const BODY: shell::Shell = shell::Shell {
    paint: ALLOY,
    flare: 1025,
    lip: ALLOY,
    rocker: INK,
    sections: &[
        [-2598, 351, 309, 398, 154],
        [-2456, 812, 488, 439, 132],
        [-2190, 937, 644, 483, 120],
        [-1944, 953, 755, 572, 120],
        [-1680, 958, 842, 672, 119],
        [-1510, 958, 859, 693, 112],
        [-1195, 920, 795, 717, 107],
        [-945, 882, 762, 777, 107],
        [290, 861, 778, 779, 107],
        [772, 964, 834, 708, 107],
        [1220, 985, 919, 762, 114],
        [1750, 943, 859, 750, 166],
        [2021, 913, 813, 764, 210],
        [2150, 851, 757, 720, 237],
    ],
};

pub(super) fn finish(m: &mut Mesh) {
    cabin::Cabin {
        front: [701, 736, -1290],
        rear: [722, 764, 1400],
        roof: &[
            [482, 1027, -364],
            [503, 1081, -135],
            [516, 1075, 278],
            [501, 1016, 593],
        ],
        pillars: &[[57, 46], [670, 788], [1000, 1000]],
        frame: TRIM,
        roof_color: 0x303a4a,
        race: false,
    }
    .build(m);
    mirrors(m, [721, 695, -956], [1124, 900, -768], 88, SCARLET);
    for s in SIDES {
        let shape =
            |m: &mut Mesh, p: [Mm; 4], tint| quad(m, p.map(|[x, y, z]| [x * s, y, z]), tint);
        // Curved splitter and separate flicks, behind a silver central beak.
        shape(
            m,
            [
                [0, 94, -2650],
                [634, 105, -2563],
                [978, 126, -2290],
                [0, 97, -2134],
            ],
            INK,
        );
        shape(
            m,
            [
                [0, 94, -2650],
                [634, 105, -2563],
                [600, 146, -2498],
                [0, 133, -2579],
            ],
            TRIM,
        );
        shape(
            m,
            [
                [342, 143, -2607],
                [842, 161, -2462],
                [834, 423, -2465],
                [361, 369, -2606],
            ],
            INK,
        );
        shape(
            m,
            [
                [356, 366, -2609],
                [834, 422, -2466],
                [813, 462, -2462],
                [328, 390, -2600],
            ],
            ALLOY,
        );
        shape(
            m,
            [
                [0, 152, -2613],
                [240, 164, -2613],
                [371, 362, -2600],
                [0, 407, -2600],
            ],
            ALLOY,
        );
        for y in [215, 289] {
            shape(
                m,
                [
                    [655, y, -2500],
                    [985, y + 36, -2300],
                    [965, y + 86, -2060],
                    [695, y + 30, -2340],
                ],
                CARBON,
            );
        }
        // Long black projector pockets and a thin LED blade on the fender.
        BODY.stripe(m, s, [-2390, 615, 810], [-1720, 822, 874], 13, INK);
        BODY.stripe(m, s, [-2360, 642, 799], [-2301, 663, 802], 20, ICE);
        BODY.stripe(m, s, [-2301, 772, 803], [-1820, 853, 861], 21, ICE);
        BODY.stripe(m, s, [-2180, 351, 578], [-1590, 161, 405], 9, CARBON);
        BODY.stripe(m, s, [-1970, 285, 506], [-1935, 274, 495], 14, 0x596479);
        BODY.stripe(m, s, [-2598, 0, 71], [-1300, 0, 86], 7, SCARLET);
        // The mouth of the intake returns into the waist behind the door.
        shape(
            m,
            [
                [891, 223, -816],
                [985, 254, 666],
                [998, 813, 826],
                [873, 583, -22],
            ],
            INK,
        );
        shape(
            m,
            [
                [865, 276, -835],
                [979, 270, 628],
                [977, 425, 727],
                [879, 387, -371],
            ],
            0x484e60,
        );
        shape(
            m,
            [
                [881, 577, -68],
                [998, 800, 800],
                [975, 854, 828],
                [883, 656, -166],
            ],
            ALLOY,
        );
        shape(
            m,
            [
                [870, 146, -1080],
                [991, 142, 840],
                [1009, 260, 781],
                [875, 191, -983],
            ],
            SCARLET,
        );
        bar(m, [s * 938, 108, -1106], [s * 960, 104, 824], 42, 127, INK);
        bar(m, [s * 880, 687, -545], [s * 872, 715, 107], 13, 21, TRIM);

        // A hollow tail panel above the diffuser, circular lights and pipes.
        face(m, 2152, [s * 33, 296, s * 844, 674], INK);
        face(m, 2154, [s * 118, 520, s * 794, 573], CARBON);
        lens(m, [s * 662, 628, 2161], 103, 0x7f2634, TRIM);
        m.layer = 3;
        lens(m, [s * 662, 628, 2163], 85, 0xff4741, 0xb91b35);
        m.layer = 2;
        lens(m, [s * 662, 628, 2166], 50, 0x491932, INK);
        lens(m, [s * 420, 417, 2156], 75, CHROME, INK);
        shape(
            m,
            [
                [0, 165, 2246],
                [913, 143, 2181],
                [874, 301, 2146],
                [0, 330, 2156],
            ],
            CARBON,
        );
        for x in [165, 370, 615, 822] {
            bar(m, [s * x, 195, 1860], [s * x, 209, 2224], 194, 24, INK);
        }
        shape(
            m,
            [
                [498, 842, 1372],
                [803, 900, 1428],
                [841, 1083, 2087],
                [587, 1014, 1920],
            ],
            TRIM,
        );
        bar(m, [s * 706, 775, 1551], [s * 725, 1019, 2101], 112, 53, INK);
        shape(
            m,
            [
                [969, 958, 1830],
                [969, 945, 2176],
                [969, 1104, 2145],
                [969, 1082, 1885],
            ],
            SCARLET,
        );
        shape(
            m,
            [
                [0, 1003, 1845],
                [957, 990, 1845],
                [957, 1040, 2126],
                [0, 1040, 2126],
            ],
            CARBON,
        );
        shape(
            m,
            [
                [0, 1054, 2021],
                [957, 1066, 2021],
                [957, 1091, 2200],
                [0, 1097, 2200],
            ],
            ALLOY,
        );
        bar(m, [0, 1090, 2200], [s * 957, 1087, 2200], 24, 23, SCARLET);
    }
    // Spine and exposed heat extraction slots between the flying buttresses.
    for s in SIDES {
        quad(
            m,
            [
                [s * 18, 1040, 546],
                [s * 21, 726, 1189],
                [s * 21, 716, 1934],
                [s * 18, 1037, 2077],
            ],
            0x475266,
        );
    }
    bar(m, [0, 1040, 536], [0, 1036, 2076], 30, 41, SCARLET);
    brick(m, [0, 775, 1525], [993, 78, 818], 0x363d49);
    for j in 0..5 {
        let z = 1214 + 136 * j;
        bar(m, [-465, 824, z], [465, 824, z], 34, 86, INK);
    }
    m.layer = 3;
    face(m, 2160, [-61, 575, 61, 632], STOP);
    m.layer = 2;
}
