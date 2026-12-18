//! Analytic elevation and gradient shared by terrain baking, tyre contacts
//! and the camera. Compact supports keep the measured mile and bridge level
//! at their junction, without a discontinuity in slope at a hill's foot.
use super::{District, Point};

impl District {
    fn relief(x: f32, z: f32) -> [f32; 3] {
        if x >= -285. || z.abs() <= 16. {
            return [0.; 3];
        }
        let mut y = 0.;
        let mut dx = 0.;
        let mut dz = 0.;
        for (cx, cz, rx, rz, h) in [
            (-484., -202., 197., 180., 5.2),
            (-801., -232., 296., 210., 7.5),
            (-517., 154., 213., 136., 4.5),
            (-846., 135., 261., 118., 3.1),
            (-1140., -325., 315., 290., 11.),
            (-1670., -558., 520., 530., 43.),
            (-787., 455., 302., 267., 14.),
            (-1234., 289., 249., 238., 12.),
        ] {
            let (u, v) = ((x - cx) / rx, (z - cz) / rz);
            let f = 1. - u * u - v * v;
            if f > 0. {
                let k = h * f * f;
                y += k * f;
                dx -= 6. * k * u / rx;
                dz -= 6. * k * v / rz;
            }
        }
        [y, dx, dz]
    }

    /// Metres above the test strip at world X/Z.
    pub fn height(x: f32, z: f32) -> f32 {
        Self::relief(x, z)[0]
    }

    /// Point.yaw describes the uphill direction, not the car heading.
    pub(crate) fn slope(mut p: Point, x: f32, z: f32) -> Point {
        let [y, dx, dz] = Self::relief(x, z);
        p.x = x;
        p.z = z;
        p.y = y;
        p.yaw = dx.atan2(-dz);
        p.pitch = dx.hypot(dz).atan();
        p
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{RoadKind, Simulation};
    use model::Input;

    #[test]
    fn mile_is_level_and_the_hill_is_smooth_in_all_directions() {
        for x in -2386..=-250 {
            for z in [-12.5, 0., 12.5] {
                assert_eq!(District::relief(x as f32, z), [0.; 3]);
            }
        }
        let mut sim = Simulation::default();
        for (kind, climb) in [
            (RoadKind::OldTown, 4.),
            (RoadKind::Gravel, 10.),
            (RoadKind::Hill, 35.),
        ] {
            let mut peak = 0_f32;
            for road in sim.track.district.roads.iter().filter(|r| r.kind == kind) {
                let [x, z] = road.a;
                let [y, dx, dz] = District::relief(x, z);
                peak = peak.max(y);
                assert!(dx.hypot(dz) < 0.15);
                assert!(
                    (District::height(x + 0.5, z) - District::height(x - 0.5, z) - dx).abs()
                        < 0.0001
                );
                assert!(
                    (District::height(x, z + 0.5) - District::height(x, z - 0.5) - dz).abs()
                        < 0.0001
                );
            }
            assert!(peak > climb, "{kind:?} {peak}");
            sim.travel(kind, 10.);
            for _ in 0..180 {
                let c = &sim.car;
                assert_eq!(c.y, District::height(c.x, c.z));
                assert!(c.pitch.is_finite() && c.roll.is_finite());
                sim.tick(Input::default());
            }
        }
    }
}

#[cfg(test)]
mod drives {
    use crate::{RoadKind, Setup, Simulation, track::wrap};
    use model::Input;

    #[test]
    fn b600_follows_both_hills_and_the_gravel_road_on_player_inputs() {
        let mut sim = Simulation::with_setup(Setup::b600()).unwrap();
        for (kind, speed) in [
            (RoadKind::Rural, 18.),
            (RoadKind::Gravel, 16.),
            (RoadKind::Hill, 14.),
        ] {
            sim.travel(kind, speed);
            let mut path: Vec<[f32; 2]> = Vec::new();
            for road in sim.track.district.roads.iter().filter(|r| r.kind == kind) {
                for j in 0..12 {
                    let t = j as f32 / 12.;
                    path.push(std::array::from_fn(|i| {
                        road.a[i] + (road.b[i] - road.a[i]) * t
                    }));
                }
            }
            let mut at = 0;
            for _ in 0..4000 {
                let c = &sim.car;
                let dist = |p: [f32; 2]| (p[0] - c.x).hypot(p[1] - c.z);
                while at + 1 < path.len() && dist(path[at + 1]) < dist(path[at]) {
                    at += 1;
                }
                if dist(*path.last().unwrap()) < 5. {
                    break;
                }
                let mut look = at;
                while look + 1 < path.len() && dist(path[look]) < 14. {
                    look += 1;
                }
                let [x, z] = path[look];
                let error = wrap((x - c.x).atan2(c.z - z) - c.yaw);
                let steering =
                    (2. * sim.setup().wheelbase_m * error.sin() / dist(path[look])).atan();
                let limit = 0.56 / (1. + 0.0105 * c.speed * c.speed) + 0.01;
                let cmd = Input {
                    gas: (0.08 + (speed - c.speed) * 0.25).clamp(0., 0.55),
                    brake: ((c.speed - speed) * 0.17).clamp(0., 0.4),
                    steer: (1.24 * steering / limit).clamp(-1., 1.),
                    handbrake: 0.,
                };
                for _ in 0..6 {
                    sim.tick(cmd);
                }
            }
            assert!(at + 24 >= path.len(), "{kind:?} {at}/{}", path.len());
            assert_eq!(sim.contacts, 0, "{kind:?}");
            assert_eq!(sim.laps, 0);
        }
    }
}
