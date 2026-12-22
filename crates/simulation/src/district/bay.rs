//! The two shores share a single road height across each bridge.
use super::{District, RoadKind};

impl District {
    pub const BAY_NORTH: f32 = -2450.;
    pub const BAY_SOUTH: f32 = -1650.;
    pub const BAY_WEST: f32 = -2600.;
    pub const BRIDGES: [f32; 2] = [-610., -2080.];
    pub const PARKING_AREA: [f32; 2] = [-2380., -710.];
    /// Radius, lane half-width and peak deck height of the two expressway ramps.
    pub const PARKING_RAMPS: [[f32; 3]; 2] = [[226., 10., 22.], [157., 7.5, 11.]];
}

// Each elevated semicircle climbs with sin²(angle) and meets the level
// viaduct approaches with zero grade. No other road passes below either
// ramp. The ground and the concrete girders are drawn separately.
pub(super) fn parking_deck(x: f32, z: f32) -> Option<[f32; 3]> {
    let x = x - District::PARKING_AREA[0];
    let z = z - District::PARKING_AREA[1];
    if !(0. ..250.).contains(&z) || x.abs() > 250. {
        return None;
    }
    let r2 = x * x + z * z;
    for [radius, width, rise] in District::PARKING_RAMPS {
        let span = width + 4.;
        if ((radius - span).powi(2)..(radius + span).powi(2)).contains(&r2) {
            let grade = 2. * rise * x * z / (r2 * r2);
            return Some([rise * z * z / r2, -grade * z, grade * x]);
        }
    }
    None
}

pub(super) fn deck(x: f32, z: f32) -> [f32; 3] {
    if !District::BRIDGES.iter().any(|b| (x - b).abs() < 20.) {
        return [0.; 3];
    }
    let length = District::BAY_SOUTH - District::BAY_NORTH;
    let t = (z - District::BAY_NORTH) / length;
    let k = 16. * 21.;
    [
        k * (t * (1. - t)).powi(2),
        0.,
        2. * k * t * (1. - t) * (1. - 2. * t) / length,
    ]
}

pub(super) fn roads(add: &mut impl FnMut([f32; 2], [f32; 2], f32, RoadKind)) {
    use RoadKind::*;
    let mut street = |kind, width, points: &[[f32; 2]]| {
        for pair in points.windows(2) {
            add(pair[0], pair[1], width, kind);
        }
    };
    // Follow the electronics avenue from the old shop row to the waterfront.
    street(
        Arcade,
        7.6,
        &[
            [-608., -229.],
            [-610., -440.],
            [-610., -660.],
            [-610., -840.],
            [-610., -904.],
            [-607., -932.],
            [-601., -958.],
            [-585., -1010.],
            [-579., -1046.],
            [-579., -1090.],
            [-586., -1130.],
            [-600., -1175.],
            [-626., -1235.],
            [-639., -1277.],
            [-644., -1320.],
            [-642., -1358.],
            [-629., -1416.],
            [-615., -1467.],
            [-610., -1492.],
            [-610., -1510.],
        ],
    );
    street(
        Arcade,
        4.8,
        &[
            [-388., -214.],
            [-370., -440.],
            [-370., -660.],
            [-390., -840.],
            [-410., -1090.],
            [-355., -1320.],
            [-355., -1510.],
            [-610., -1510.],
        ],
    );
    street(
        Arcade,
        5.2,
        &[
            [-790., -240.],
            [-820., -440.],
            [-820., -660.],
            [-840., -840.],
            [-930., -1090.],
            [-930., -1320.],
        ],
    );
    for (z, e, w) in [
        (-440., -370., -820.),
        (-660., -370., -820.),
        (-840., -390., -840.),
        (-1090., -410., -930.),
        (-1320., -355., -930.),
    ] {
        street(
            Arcade,
            if z == -840. { 6.8 } else { 4.6 },
            &[[e, z], [w, z]],
        );
    }
    street(
        Arcade,
        3.6,
        &[[-488., -440.], [-488., -660.], [-514., -840.]],
    );
    street(Arcade, 3.6, &[[-721., -660.], [-721., -840.]]);
    // The fifth arm of the scramble sweeps past the screens and straightens
    // out into the temple approach. Follow it without a right-angle turn.
    street(
        Arcade,
        6.8,
        &[
            [-610., -840.],
            [-634., -875.],
            [-671., -924.],
            [-715., -973.],
            [-763., -1016.],
            [-818., -1052.],
            [-869., -1076.],
            [-900., -1086.],
            [-930., -1090.],
        ],
    );
    // Flare the intersection so the diagonal zebra lands on the pavement.
    street(Arcade, 21., &[[-610., -840.], [-610., -841.]]);
    // The temple approach ends in a T, with a view straight into the grounds.
    street(
        Temple,
        7.,
        &[
            [-930., -1090.],
            [-1180., -1090.],
            [-1420., -1090.],
            [-1580., -1090.],
        ],
    );
    street(
        Temple,
        6.,
        &[
            [-820., -660.],
            [-1030., -695.],
            [-1220., -820.],
            [-1180., -1090.],
            [-1210., -1320.],
            [-1210., -1560.],
        ],
    );
    street(
        Temple,
        6.,
        &[
            [-840., -840.],
            [-1220., -820.],
            [-1420., -845.],
            [-1580., -845.],
            [-1580., -1090.],
            [-1600., -1320.],
            [-1600., -1560.],
        ],
    );
    street(
        Temple,
        6.,
        &[
            [-930., -1320.],
            [-1210., -1320.],
            [-1420., -1320.],
            [-1600., -1320.],
            [-1820., -1320.],
        ],
    );
    street(Temple, 5., &[[-1420., -845.], [-1420., -1320.]]);
    street(Temple, 5., &[[-1030., -695.], [-1030., -1090.]]);
    street(
        Temple,
        6.,
        &[[-1030., -695.], [-1080., -520.], [-1170., -340.]],
    );
    for x in District::BRIDGES {
        street(
            Harbor,
            11.,
            &[
                [x, -1510.],
                [x, District::BAY_SOUTH],
                [x, District::BAY_NORTH],
                [x, -2600.],
            ],
        );
    }
    street(
        Harbor,
        10.,
        &[
            [-610., -1510.],
            [-950., -1560.],
            [-1600., -1560.],
            [-2080., -1510.],
            [-2400., -1510.],
            [-2700., -1500.],
        ],
    );
    street(
        Harbor,
        8.,
        &[
            [-1580., -845.],
            [-1820., -895.],
            [-2080., -1000.],
            [-2460., -1000.],
            [-2700., -1000.],
        ],
    );
    street(
        Harbor,
        8.,
        &[[-1820., -895.], [-1820., -1320.], [-1820., -1537.]],
    );
    street(
        Harbor,
        8.,
        &[
            [-2430., District::CROSSING_Z],
            [-1820., District::CROSSING_Z],
        ],
    );
    street(Harbor, 7., &[[-2460., -1000.], [-2400., -1510.]]);
    // Outer wharf and the inland express loop.
    street(
        Harbor,
        10.,
        &[
            [-610., -2600.],
            [-1120., -2540.],
            [-1670., -2540.],
            [-2080., -2600.],
        ],
    );
    street(Harbor, 8., &[[-1120., -2540.], [-1120., -2930.]]);
    street(Harbor, 8., &[[-1670., -2540.], [-1670., -2930.]]);
    street(Harbor, 7., &[[-1670., -2730.], [-1120., -2730.]]);
    // Four curving slip roads connect to the ends of the viaduct.
    let mut curve = |a: [f32; 2], b: [f32; 2], c: [f32; 2], d: [f32; 2], width| {
        let mut prev = a;
        for i in 1..=18 {
            let t = i as f32 / 18.;
            let u = 1. - t;
            let next = std::array::from_fn(|k| {
                a[k] * u * u * u + 3. * u * t * (u * b[k] + t * c[k]) + d[k] * t * t * t
            });
            add(prev, next, width, Harbor);
            prev = next;
        }
    };
    for sign in [-1., 1.] {
        for side in [-1., 1.] {
            let x = District::FLYOVER_X;
            let z = District::CROSSING_Z;
            curve(
                [x, z + sign * 235.],
                [x + side * 20., z + sign * 96.],
                [x + side * 90., z + sign * 20.],
                [x + side * 220., z],
                6.,
            );
        }
    }
    curve(
        [-610., -2600.],
        [-610., -2770.],
        [-685., -2930.],
        [-970., -2930.],
        11.,
    );
    curve(
        [-2080., -2600.],
        [-2080., -2820.],
        [-1940., -2930.],
        [-1780., -2930.],
        11.,
    );
    // The southbound flyover splits into an outer express bypass and
    // an inner ramp to the service area. Each turns through 270 degrees.
    let [x, z] = District::PARKING_AREA;
    for [radius, width, _] in District::PARKING_RAMPS {
        let express = radius == District::PARKING_RAMPS[0][0];
        let approach = [District::FLYOVER_X, -1000.];
        let first = if express {
            [-2080., -890.]
        } else {
            [-2110., -887.]
        };
        curve(approach, first, [x + radius, -875.], [x + radius, z], width);
        // Cubic quarters, joined tangentially at the cardinal points.
        let control = radius * 0.552_284_8;
        curve(
            [x + radius, z],
            [x + radius, z + control],
            [x + control, z + radius],
            [x, z + radius],
            width,
        );
        curve(
            [x, z + radius],
            [x - control, z + radius],
            [x - radius, z + control],
            [x - radius, z],
            width,
        );
        curve(
            [x - radius, z],
            [x - radius, z - control],
            [x - control, z - radius],
            [x, z - radius],
            width,
        );
        if express {
            curve(
                [x, z - radius],
                [x + 94., z - radius],
                [-2290., -1000.],
                [-2188., -1000.],
                width,
            );
        } else {
            curve(
                [x, z - radius],
                [x + 77., z - radius],
                [x + 118., -829.],
                [x + 118., -781.],
                width,
            );
            curve(
                [x + 118., -781.],
                [x + 118., -740.],
                [x + 90., z],
                [x + 47., z],
                width,
            );
        }
    }
    // Level landing at the west exit. This arm crosses both loops
    // north of the elevated sections before reaching the farm highway.
    curve(
        [x - 47., z],
        [x - 88., z],
        [x - 118., -737.],
        [x - 118., -779.],
        7.5,
    );
    curve(
        [x - 118., -779.],
        [x - 118., -869.],
        [-2460., -910.],
        [-2460., -1000.],
        7.5,
    );
    add([x + 47., z], [x - 47., z], 53., Harbor);
    add([-970., -2930.], [-1780., -2930.], 11., Harbor);
}

// Approach height and grade. Both ends and the crown have level tangents.
fn profile(z: f32) -> (f32, f32) {
    let d = z - District::CROSSING_Z;
    let t = (1. - d.abs() / District::RAMP_RUN).clamp(0., 1.);
    (
        10. * t * t * (3. - 2. * t),
        -60. * d.signum() * t * (1. - t) / District::RAMP_RUN,
    )
}

impl District {
    pub const RAIL_X: f32 = -525.;
    const RAMP_RUN: f32 = 145.;
    pub const CROSSING_Z: f32 = -1250.;
    pub const FLYOVER_X: f32 = Self::BRIDGES[1];
    pub const FLYOVER_HALF_WIDTH: f32 = 9.;

    pub fn flyover_height(z: f32) -> f32 {
        profile(z).0
    }

    // At the crossing the previous contact height identifies the deck, including
    // when stopped, reversing or changing car. The nearest ramp is unambiguous
    // outside this box. Its four exits join level roads before the climb.
    pub(super) fn on_flyover(x: f32, y: f32, z: f32) -> bool {
        (x - Self::FLYOVER_X).abs() < Self::FLYOVER_HALF_WIDTH + 3.
            && (z - Self::CROSSING_Z).abs() < Self::RAMP_RUN
            && ((z - Self::CROSSING_Z).abs() > 24. || y > 5.)
    }

    pub fn surface_height(x: f32, y: f32, z: f32) -> f32 {
        if Self::on_flyover(x, y, z) {
            Self::flyover_height(z)
        } else {
            Self::height(x, z)
        }
    }

    pub(crate) fn contact(mut p: super::Point, car: &super::Car) -> super::Point {
        if !Self::on_flyover(car.x, car.y, car.z) {
            return Self::slope(p, car.x, car.z);
        }
        let (height, grade) = profile(car.z);
        p.x = car.x;
        p.z = car.z;
        p.y = height;
        p.yaw = 0.;
        p.pitch = (-grade).atan();
        p
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{Base, Simulation};
    use model::Input;
    use std::f32::consts::FRAC_PI_2;

    #[test]
    fn crossing_keeps_both_levels_and_their_own_barriers() {
        let mut sim = Simulation::default();
        let (x, z) = (District::FLYOVER_X, District::CROSSING_Z);
        let map = &sim.track.district;
        assert!(map.deck_clearance(x + 10., 10., z) > 0.);
        assert!(map.deck_clearance(x + 10., 0., z) < 0.);
        assert!(map.deck_clearance(x, 10., z + 10.) < 0.);
        assert!(map.deck_clearance(x, 0., z + 10.) > 0.);
        for above in [true, false] {
            for sign in [-1., 1.] {
                let p = if above {
                    sim.track
                        .district_point(x, z + sign * 204., (1. - sign) * FRAC_PI_2)
                } else {
                    sim.track
                        .district_point(x - sign * 204., z, sign * FRAC_PI_2)
                };
                sim.restart_at(p, 25.);
                let mut crossed = false;
                for _ in 0..2700 {
                    let last = sim.car.y;
                    sim.tick(Input {
                        gas: 0.35,
                        ..Default::default()
                    });
                    let c = sim.car;
                    let along = if above { z - c.z } else { c.x - x } * sign;
                    if along.abs() < 1. {
                        assert!((c.y - if above { 10. } else { 0. }).abs() < 0.01);
                        if !crossed {
                            sim.select_vehicle(Base::B600);
                            assert_eq!(sim.car.y, c.y);
                            sim.car.speed = c.speed;
                            crossed = true;
                        }
                    }
                    assert!((c.y - last).abs() < 0.08);
                    if along > 201. {
                        break;
                    }
                }
                assert!(crossed);
                assert_eq!(sim.contacts, 0);
                assert_eq!(sim.car.y, 0.);
            }
        }
    }

    #[test]
    fn both_bridges_have_smooth_level_joins_and_a_drivable_crest() {
        let mut sim = Simulation::default();
        for x in District::BRIDGES {
            for z in [District::BAY_NORTH, District::BAY_SOUTH] {
                assert_eq!(deck(x, z), [0.; 3]);
            }
            sim.restart_at(
                sim.track.district_point(x, District::BAY_SOUTH + 25., 0.),
                30.,
            );
            let mut peak = 0_f32;
            for _ in 0..4800 {
                sim.tick(Input {
                    gas: 0.55,
                    ..Default::default()
                });
                peak = peak.max(sim.car.y);
                if sim.car.z < District::BAY_NORTH - 10. {
                    break;
                }
            }
            assert!(sim.car.z < District::BAY_NORTH);
            assert!((peak - 21.).abs() < 0.01);
            assert_eq!((sim.contacts, sim.laps), (0, 0));
        }
    }
}
