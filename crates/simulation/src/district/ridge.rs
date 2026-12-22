//! A winding ascent past six switchbacks and a faster return through the valley.
use super::RoadKind;

// Northbound, southbound and downhill exits share a level turnout.
// Widths here are half-widths in meters.
const SUMMIT_ROUTES: &[(f32, &[[f32; 4]])] = &[
    // Forest climb. Two sets of tight reversals followed by the long
    // high traverse and a shorter pair below the parking area.
    (
        5.6,
        &[
            [-5920., -500., -105., 0.],
            [-6230., -310., -20., 87.],
            [-6200., 70., 0., 103.],
            [-6340., 505., 0., 115.],
            [-6210., 885., 0., 91.],
            [-6320., 1200., -58., 55.],
            [-6490., 1510., 0., 46.],
            [-6558., 1510., 0., -46.],
            [-6590., 1180., 0., -52.],
            [-6666., 1180., 0., 52.],
            [-6770., 1700., 0., 43.],
            [-6834., 1700., 0., -43.],
            [-6880., 1380., 0., -54.],
            [-6960., 1380., 0., 54.],
            [-6960., 1840., -40., 115.],
            [-7200., 2110., -92., 0.],
            [-7450., 1830., 0., -120.],
            [-7230., 1140., 0., -185.],
            [-7470., 540., 0., -150.],
            [-7170., -270., 0., -66.],
            [-7268., -270., 0., 66.],
            [-7330., 40., 0., 62.],
            [-7422., 40., 0., -62.],
            [-7550., -550., 0., -145.],
            [-7320., -1120., 0., -128.],
            [-7520., -1760., 0., -186.],
            [-7520., -2300., 0., -180.],
        ],
    ),
    // Fast sweepers run around the north face.
    (
        8.,
        &[
            [-7520., -2300., 0., -200.],
            [-7690., -3130., 0., -250.],
            [-7130., -3840., 265., -60.],
            [-6240., -3910., 295., -35.],
            [-5480., -4060., 190., 0.],
            [-4900., -3680., 0., 192.],
            [-5010., -3230., 0., 143.],
            [-4520., -2820., 187., 0.],
            [-3940., -2460., 0., 168.],
            [-4180., -2100., -115., 46.],
            [-4460., -1700., 0., 115.],
        ],
    ),
    // Short descent with a clear sightline over the city.
    (
        7.,
        &[
            [-7505., -2300., 205., 0.],
            [-6740., -2300., 182., 0.],
            [-6240., -2460., 113., 0.],
            [-5960., -2160., 60., 126.],
            [-5680., -2060., 85., 18.],
            [-5420., -1710., 0., 103.],
        ],
    ),
    // The saddle links both sides without going all the way to the top.
    (
        6.,
        &[
            [-6230., -310., -80., -124.],
            [-6510., -880., 0., -150.],
            [-6250., -1400., 0., -133.],
            [-6460., -1970., 0., -127.],
            [-6240., -2460., 0., -125.],
        ],
    ),
    // Follow the low foothills from the first pass to the upper forest.
    (
        6.5,
        &[
            [-4680., -565., 0., 105.],
            [-4560., -100., 62., 145.],
            [-4220., 350., 0., 148.],
            [-4460., 690., -124., 94.],
            [-4650., 1180., 0., 167.],
            [-4460., 1730., 0., 136.],
            [-4780., 2150., -170., 0.],
            [-5340., 1780., -140., 0.],
            [-5800., 1900., -143., 0.],
            [-6120., 1550., -22., -115.],
            [-6320., 1200., -85., -70.],
        ],
    ),
];

pub(super) fn roads(add: &mut impl FnMut([f32; 2], [f32; 2], f32, RoadKind)) {
    // Cubic Bézier knots and their outgoing handles in meters. Reflect each
    // handle for the preceding span so every approach meets its bend smoothly.
    let mut route = |kind, width, knots: &[[f32; 4]]| {
        for pair in knots.windows(2) {
            let [x, z, dx, dz] = pair[0];
            let [u, v, du, dv] = pair[1];
            // Retain enough steps on short spans with opposing tangents.
            let spacing = if kind == RoadKind::Summit { 27. } else { 18. };
            let steps = ((u - x).hypot(v - z) / spacing).ceil().max(12.) as usize;
            let mut prev = [x, z];
            for i in 1..=steps {
                let t = i as f32 / steps as f32;
                let s = 1. - t;
                let at = |a, b, c, d| s * s * s * a + 3. * s * t * (s * b + t * c) + t * t * t * d;
                let next = [at(x, x + dx, u - du, u), at(z, z + dz, v - dv, v)];
                add(prev, next, width, kind);
                prev = next;
            }
        }
    };

    // Two approaches from the waterfront and a west exit from the original hill.
    route(
        RoadKind::Fields,
        7.5,
        &[
            [-2700., -1000., -70., 0.],
            [-2910., -1000., -65., 0.],
            [-3140., -1080., -65., 0.],
            [-3340., -1000., -58., 0.],
            [-3500., -1000., -55., 0.],
        ],
    );
    route(
        RoadKind::Fields,
        7.5,
        &[
            [-3500., -1500., 80., 0.],
            [-3120., -1670., 100., 0.],
            [-2860., -1500., 56., 0.],
            [-2700., -1500., 55., 0.],
        ],
    );
    route(
        RoadKind::Fields,
        7.,
        &[
            [-1920., -325., -105., 0.],
            [-2260., -425., -100., 0.],
            [-2610., -323., -120., 0.],
            [-3070., -443., -98., -43.],
            [-3220., -663., 0., -95.],
            [-3140., -1080., 0., -125.],
        ],
    );

    // A single farm track cuts both paved approaches and rejoins the ascent.
    route(
        RoadKind::Trail,
        5.8,
        &[
            [-3120., -1670., 35., 55.],
            [-3015., -1505., 45., 70.],
            [-2890., -1250., 0., 75.],
            [-2910., -1000., 0., 66.],
            [-2860., -805., 0., 63.],
            [-3070., -443., -72., 96.],
            [-3390., -255., -100., 0.],
            [-3730., -510., -92., 0.],
            [-4030., -420., -90., 0.],
        ],
    );

    route(
        RoadKind::Pass,
        6.,
        &[
            [-3500., -1000., -75., 0.],
            [-3725., -1000., -80., 0.],
            [-3970., -800., 0., 100.],
            [-4030., -420., 0., 55.],
            [-4110., -420., 0., -55.],
            [-4200., -690., 0., -53.],
            [-4278., -690., 0., 53.],
            [-4380., -305., 0., 54.],
            [-4460., -305., 0., -54.],
            [-4500., -630., -62., -42.],
            [-4680., -565., -43., 64.],
            [-4800., -310., 0., 48.],
            [-4870., -310., 0., -48.],
            [-4980., -620., 0., -53.],
            [-5058., -620., 0., 53.],
            [-5100., -370., -59., 44.],
            [-5360., -370., -70., -57.],
            [-5475., -705., 0., -58.],
            [-5560., -705., 0., 58.],
            [-5660., -425., -72., 18.],
            [-5920., -500., -76., -59.],
            // The shrine stands beside the level summit straight.
            [-5990., -760., 0., -100.],
            [-5990., -1030., 0., -90.],
            [-5770., -1300., 90., 0.],
            [-5520., -1400., 55., -76.],
            [-5420., -1710., 45., -68.],
            [-5190., -1830., 78., 0.],
            [-4970., -1640., 0., 82.],
            [-4770., -1470., 84., 0.],
            [-4460., -1700., 72., -68.],
            [-4280., -1720., 48., 48.],
            [-4110., -1470., 58., 0.],
            [-3890., -1570., 65., 0.],
            [-3660., -1500., 61., 0.],
            [-3500., -1500., 58., 0.],
        ],
    );
    for &(width, knots) in SUMMIT_ROUTES {
        route(RoadKind::Summit, width, knots);
    }
    add([-7550., -2300.], [-7505., -2300.], 32., RoadKind::Summit);
}

#[test]
fn farm_track_loses_and_recovers_gravel_at_each_paved_crossing() {
    let mut sim = crate::Simulation::default();
    sim.travel(RoadKind::Trail, 0.);
    let mut paved = false;
    let mut transitions = 0;
    for road in sim
        .track
        .district
        .roads
        .iter()
        .filter(|r| r.kind == RoadKind::Trail)
        .skip(3)
    {
        [sim.car.x, sim.car.z] = road.a;
        sim.car.yaw = (road.b[0] - road.a[0]).atan2(road.a[1] - road.b[1]);
        let loose = sim.track.district.wheel_surfaces(&sim.car);
        if loose == [0.; 4] && !paved {
            transitions += 1;
            paved = true;
        }
        if loose == [1.; 4] {
            paved = false;
        }
    }
    assert_eq!(transitions, 2);
    assert!(!paved);
}
