//! Analytic elevation and gradient shared by terrain baking, tire contacts
//! and the camera. Compact supports keep the measured mile and bridge level
//! at their junction, without a discontinuity in slope at a hill's foot.
use super::{District, Point};

// Ease both ends of a constant grade over the given distance. Return
// the gain above the lower road and the signed derivative toward +X.
fn climb(west: f32, run: f32, ease: f32, rise: f32) -> [f32; 2] {
    let grade = rise / (run - ease);
    let end = (run - west).max(0.);
    let ramp = |s: f32| grade * s * s / (2. * ease);
    if west < ease {
        [ramp(west), -grade * west / ease]
    } else if end < ease {
        [rise - ramp(end), -grade * end / ease]
    } else {
        [grade * (west - ease * 0.5), -grade]
    }
}

fn hill([y, dx, dz]: &mut [f32; 3], x: f32, z: f32, [cx, cz, rx, rz, h]: [f32; 5]) {
    let (u, v) = ((x - cx) / rx, (z - cz) / rz);
    let f = 1. - u * u - v * v;
    if f > 0. {
        let k = h * f * f;
        *y += k * f;
        *dx -= 6. * k * u / rx;
        *dz -= 6. * k * v / rz;
    }
}

// Two 2.5 m steps on either side of the high paddies. Ease the
// embankments over a full 64 m parcel to keep the lanes drivable.
fn terraces(x: f32, z: f32) -> [f32; 3] {
    let step = |t: f32| {
        let t = t.clamp(0., 1.);
        (t * t * (3. - 2. * t), 6. * t * (1. - t))
    };
    let inward = x + 3084.;
    let dist = (384. - inward.abs()) / 64.;
    let (a, da) = step(dist - 1.);
    let (b, db) = step(dist - 3.);
    let (end, derivative) = if z > -112. {
        let (k, dk) = step((-20. - z) / 92.);
        (k, -dk / 92.)
    } else {
        let (k, dk) = step((z + 1900.) / 108.);
        (k, dk / 108.)
    };
    [
        2.5 * (a + b) * end,
        -2.5 * (da + db) * end * inward.signum() / 64.,
        2.5 * (a + b) * derivative,
    ]
}

impl District {
    fn relief(x: f32, z: f32) -> [f32; 3] {
        if x >= Self::BAY_WEST && (Self::BAY_NORTH..=Self::BAY_SOUTH).contains(&z) {
            return super::bay::deck(x, z);
        }
        if let Some(profile) = super::bay::parking_deck(x, z) {
            return profile;
        }
        if x < -6080. {
            // A second climb above the shrine tops out at the city overlook.
            let [rise, dx] = climb(-6080. - x, 1393., 32., 220.);
            return [300. + rise, dx, 0.];
        }
        if x < -3500. {
            let [rise, dx] = climb(-3500. - x, 2480., 400., 300.);
            let mut profile = [rise, dx, 0.];
            // Low, rounded shoulders on the two outer routes. The valley
            // between them stays clear of the overlook's view of the bay.
            hill(&mut profile, x, z, [-5100., -3600., 940., 1050., 22.]);
            hill(&mut profile, x, z, [-5070., 1060., 960., 920., 18.]);
            return profile;
        }
        if (-3468. ..=-2700.).contains(&x) && (-1900. ..=-20.).contains(&z) {
            return terraces(x, z);
        }
        if x >= -285. || z.abs() <= 16. {
            return [0.; 3];
        }
        let mut profile = [0.; 3];
        if z < -300. && x > -1750. {
            // The hill streets climb on either side of the level railway.
            // Keep the temple approach, gate and waterfront bridges level.
            for shape in [
                [-916., -1110., 284., 460., 17.],
                [-910., -580., 280., 260., 14.],
                [-400., -710., 110., 220., 4.4],
                [-395., -1220., 105., 298., 6.2],
                [-1320., -810., 230., 188., 10.],
                [-1450., -1310., 250., 176., 9.2],
            ] {
                hill(&mut profile, x, z, shape);
            }
        }
        for shape in [
            [-484., -202., 197., 180., 5.2],
            [-801., -232., 296., 210., 7.5],
            [-517., 154., 213., 136., 4.5],
            [-846., 135., 261., 118., 3.1],
            [-1140., -325., 315., 290., 11.],
            [-1640., -558., 495., 530., 43.],
            [-787., 455., 302., 267., 14.],
            [-1234., 289., 249., 238., 12.],
        ] {
            hill(&mut profile, x, z, shape);
        }
        profile
    }

    /// Meters above the test strip at world X/Z.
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
    fn pass_reaches_a_level_summit_and_matches_the_surface_gradient() {
        assert_eq!(District::relief(-5990., -875.), [300., 0., 0.]);
        let mut previous = 0.;
        for step in 0..=2500 {
            let x = -3500. - step as f32;
            let [height, dx, dz] = District::relief(x, -800.);
            let difference = District::height(x + 0.5, -800.) - District::height(x - 0.5, -800.);
            assert!((dx - difference).abs() < 0.0001);
            assert!(height >= previous && dx.abs() < 0.145 && dz == 0.);
            previous = height;
        }
    }

    #[test]
    fn summit_turnout_frames_the_city_above_the_road_edges() {
        let mut sim = Simulation::default();
        sim.travel(RoadKind::Summit, 0.);
        let c = &sim.car;
        assert_eq!(District::relief(c.x, c.z), [520., 0., 0.]);
        for [x, z] in [[-2080., -2930.], [-1350., -1495.], [-610., -440.]] {
            for step in 0..4000 {
                let t = step as f32 / (x - c.x);
                let y = (1. - t) * (c.y + 2.);
                let ground = District::height(c.x + step as f32, c.z + (z - c.z) * t);
                assert!(y > ground + 0.8, "blocked sightline at {step} m");
            }
        }
    }

    #[test]
    fn expressway_ramps_are_level_across_both_lanes_and_join_the_parking_area() {
        let [x, z] = District::PARKING_AREA;
        let sim = Simulation::default();
        for [radius, width, peak] in District::PARKING_RAMPS {
            for i in 0..=270 {
                let t = (i as f32).to_radians();
                let reference = District::height(x + radius * t.cos(), z + radius * t.sin());
                if i == 90 {
                    assert!((reference - peak).abs() < 0.001);
                }
                if i >= 180 || i == 0 {
                    assert!(reference.abs() < 0.001);
                }
                for r in [radius - width + 1., radius + width - 1.] {
                    let (u, v) = (x + r * t.cos(), z + r * t.sin());
                    let [y, dx, dz] = District::relief(u, v);
                    assert!((y - reference).abs() < 0.001 && dx.hypot(dz) < 0.103);
                    assert!(sim.track.district.clearance(u, v) < -0.4);
                }
            }
        }
        for dx in [-60., 0., 60.] {
            for dz in [-45., 0., 45.] {
                assert!(sim.track.district.clearance(x + dx, z + dz) < -4.);
                assert_eq!(District::relief(x + dx, z + dz), [0.; 3]);
            }
        }
    }

    #[test]
    fn stepped_rice_plain_and_city_hills_keep_the_landings_level() {
        for (x, y) in [
            (-2720., 0.),
            (-2860., 2.5),
            (-3100., 5.),
            (-3300., 2.5),
            (-3440., 0.),
        ] {
            assert_eq!(District::relief(x, -1030.), [y, 0., 0.]);
        }
        assert!(District::height(-930., -1090.) > 16.);
        for [x, z] in [
            [-610., -840.],
            [-1538., -1090.],
            [-1350., -1495.],
            [-525., -600.],
        ] {
            assert_eq!(District::relief(x, z), [0.; 3]);
        }
    }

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
    fn b600_follows_hills_gravel_and_elevated_ramps_on_player_inputs() {
        let mut sim = Simulation::with_setup(Setup::b600()).unwrap();
        for (kind, speed, reverse, half_width) in [
            (RoadKind::Rural, 18., false, None),
            (RoadKind::Gravel, 16., false, None),
            (RoadKind::Hill, 14., false, None),
            (RoadKind::Trail, 14., false, None),
            (RoadKind::Pass, 13., false, None),
            (RoadKind::Pass, 13., true, None),
            (RoadKind::Harbor, 24., false, Some(10.)),
            (RoadKind::Harbor, 16., false, Some(7.5)),
            // Five independent paved lanes share a single destination.
            (RoadKind::Summit, 13., false, Some(5.6)),
            (RoadKind::Summit, 26., false, Some(8.)),
            (RoadKind::Summit, 23., false, Some(7.)),
            (RoadKind::Summit, 20., false, Some(6.)),
            (RoadKind::Summit, 20., false, Some(6.5)),
        ] {
            let mut path: Vec<[f32; 2]> = Vec::new();
            let mut append = |road: &crate::Road| {
                for j in 0..12 {
                    let t = j as f32 / 12.;
                    path.push(std::array::from_fn(|i| {
                        road.a[i] + (road.b[i] - road.a[i]) * t
                    }));
                }
            };
            for road in sim
                .track
                .district
                .roads
                .iter()
                .filter(|r| r.kind == kind && half_width.is_none_or(|w| r.half_width == w))
                .filter(|r| kind != RoadKind::Harbor || r.a[1].min(r.b[1]) >= -1000.)
            {
                // The wide apron connects the inner loop to the west exit.
                if kind == RoadKind::Harbor
                    && let Some(apron) = sim
                        .track
                        .district
                        .roads
                        .iter()
                        .find(|r| r.half_width > 20. && r.b == road.a)
                {
                    append(apron);
                }
                append(road);
            }
            if reverse {
                // Descend the same switchbacks, starting from the return leg.
                path.reverse();
            }
            if reverse || half_width.is_some() {
                let [x, z] = path[0];
                let [u, v] = path[1];
                sim.restart_at(sim.track.district_point(x, z, (u - x).atan2(z - v)), speed);
            } else {
                sim.travel(kind, speed);
            }
            let mut at = 0;
            // One control update per 50 ms. Allow 30% extra time on climbs.
            let length: f32 = path
                .windows(2)
                .map(|p| (p[1][0] - p[0][0]).hypot(p[1][1] - p[0][1]))
                .sum();
            let updates = (length / speed * 20. * 1.3).ceil() as usize;
            for _ in 0..updates {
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
            assert!(
                at + 24 >= path.len(),
                "{kind:?} {half_width:?} reverse={reverse} {at}/{}",
                path.len()
            );
            assert_eq!(sim.contacts, 0, "{kind:?} {half_width:?} reverse={reverse}");
            assert_eq!(sim.laps, 0);
        }
    }
}
