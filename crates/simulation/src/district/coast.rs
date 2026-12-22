//! Open sand beyond the north wharf. The marked tire tracks are a route
//! suggestion. The beach itself has a single loose surface up to the surf.
use super::{District, RoadKind, rectangle};

impl District {
    pub const SEA_WEST: f32 = -3000.;
    pub const PACIFIC_WEST: f32 = -300.;
    pub const PACIFIC_SOUTH: f32 = -550.;
    pub const BEACH_WEST: f32 = -2600.;
    pub const BEACH_EAST: f32 = -320.;
    pub const BEACH_NORTH: f32 = -4000.;
    pub const BEACH_SOUTH: f32 = -3150.;
    pub const BEACH_ENTRIES: [f32; 2] = [-1670., -1120.];
    pub const BEACH_HALF_WIDTH: f32 = 8.;

    pub(super) fn beach_bounds(x: f32, z: f32) -> (f32, [f32; 2]) {
        rectangle(
            x,
            z,
            Self::BEACH_WEST,
            Self::BEACH_EAST,
            Self::BEACH_NORTH,
            Self::BEACH_SOUTH,
        )
    }
}

pub(super) fn roads(add: &mut impl FnMut([f32; 2], [f32; 2], f32, RoadKind)) {
    let [west, east] = District::BEACH_ENTRIES;
    let mut lane = |a, b| add(a, b, District::BEACH_HALF_WIDTH, RoadKind::Beach);
    for x in [west, east] {
        lane([x, -2930.], [x, -3520.]);
    }
    lane([east, -3520.], [east, -3850.]);

    // Each quadratic runs midpoint to midpoint. The wharf spurs meet
    // the circuit at three exact midpoints, including the beach shortcut.
    let bends = [
        [-1830., -3460.],
        [-1510., -3580.],
        [-1260., -3560.],
        [-980., -3480.],
        [-720., -3340.],
        [-430., -3560.],
        [-450., -3890.],
        [-900., -3900.],
        [-1340., -3800.],
        [-1720., -3970.],
        [-2020., -3820.],
        [-2340., -3960.],
        [-2540., -3760.],
        [-2430., -3420.],
        [-2110., -3370.],
    ];
    for (i, &control) in bends.iter().enumerate() {
        let midpoint = |j: usize| -> [f32; 2] {
            std::array::from_fn(|k| (control[k] + bends[j % bends.len()][k]) * 0.5)
        };
        let a = midpoint(i + bends.len() - 1);
        let b = midpoint(i + 1);
        let steps = ((a[0] - b[0]).hypot(a[1] - b[1]) / 22.).ceil() as usize;
        let mut prev = a;
        for step in 1..=steps {
            let t = step as f32 / steps as f32;
            let u = 1. - t;
            let next =
                std::array::from_fn(|k| u * u * a[k] + 2. * t * u * control[k] + t * t * b[k]);
            lane(prev, next);
            prev = next;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{Setup, Simulation};
    use model::Input;

    #[test]
    fn both_wharf_exits_lead_to_uninterrupted_loose_sand() {
        let mut sim = Simulation::with_setup(Setup::b600()).unwrap();
        let track = sim.track.clone();
        for x in District::BEACH_ENTRIES {
            sim.restart_at(track.district_point(x, -2930., 0.), 22.);
            let mut left_tracks = false;
            for _ in 0..3600 {
                let c = &sim.car;
                if c.z < -2950. {
                    assert_eq!(track.district.wheel_surfaces(c), [1.; 4]);
                    left_tracks |= track.district.clearance(c.x, c.z) > 20.;
                }
                if c.z < -3730. {
                    break;
                }
                sim.tick(Input {
                    gas: 0.55,
                    ..Input::default()
                });
            }
            assert!(sim.car.z < -3730.);
            assert_eq!(sim.contacts, 0);
            if x == District::BEACH_ENTRIES[0] {
                assert!(left_tracks);
            }
        }
    }
}
