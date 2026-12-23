//! Isolated, open-ended driving studies. All geometry is in world meters.
use crate::{Car, District, Point, Simulation, Track, akiba, collision, obstacles, pilot_path};
use std::sync::Arc;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Pilot {
    Akihabara,
    HarunaA,
    HarunaB,
    HarunaB2,
    HarunaB2Wide,
}

impl Pilot {
    /// Center of the downhill-right overlook on the B2 line, in meters.
    pub const TAKANE_M: f32 = 3452.;
    pub const ALL: [Self; 5] = [
        Self::Akihabara,
        Self::HarunaA,
        Self::HarunaB,
        Self::HarunaB2,
        Self::HarunaB2Wide,
    ];

    pub fn id(self) -> &'static str {
        match self {
            Self::Akihabara => "akihabara",
            Self::HarunaA => "haruna-a",
            Self::HarunaB => "haruna-b",
            Self::HarunaB2 => "haruna-b2",
            Self::HarunaB2Wide => "haruna-b2-wide",
        }
    }
}

impl Track {
    pub fn pilot(kind: Pilot) -> Self {
        let points = pilot_path::samples(kind);
        let length = points.last().expect("pilot has a finish").distance;
        let mut district = District::pilot(kind, &points);
        if kind == Pilot::Akihabara {
            let plan = akiba::plan();
            // Only the street-level footprint blocks the car. The train
            // decks and upper stories must stay clear across real streets.
            for site in &plan.buildings {
                let ring = &site.footprint;
                for (&[x, n], &[u, v]) in ring.iter().zip(ring.iter().cycle().skip(1)) {
                    district.walls.push(Wall::new([x, -n], [u, -v], 0.045));
                }
            }
            for &[x, n, u, v] in &plan.barriers {
                district
                    .walls
                    .push(Wall::new([x, -n], [u, -v], akiba::BARRIER_HALF));
            }
            for (positions, size) in [
                (&plan.piers, akiba::PIER_HALF),
                (&plan.bollards, akiba::BOLLARD_HALF),
            ] {
                district
                    .fixtures
                    .extend(positions.iter().map(|&[x, n]| [x, -n, size, size]));
            }
        } else {
            // Leave room beyond both stations for the bumpers and a start
            // in either direction. The side rails continue along the tangent.
            for (p, d) in [(points[0], -5.), (*points.last().unwrap(), 5.)] {
                let (s, c) = p.yaw.sin_cos();
                let end = |w: f32| [p.x + d * s + w * c, p.z - d * c + w * s];
                let width = p.half_width + 0.5;
                district
                    .walls
                    .push(Wall::new(end(-width), end(width), 0.12));
            }
        }
        Self {
            points,
            length,
            district,
            pilot: Some(kind),
        }
    }
}

/// A two-sided solid edge in XZ. Cache its frame for the contact solver.
#[derive(Clone, Copy, Debug)]
pub(crate) struct Wall {
    pub centre: [f32; 2],
    pub tangent: [f32; 2],
    pub half: [f32; 2],
    pub bounds: [f32; 2],
}

impl Wall {
    fn new([x, z]: [f32; 2], [u, v]: [f32; 2], thickness: f32) -> Self {
        let (dx, dz) = (u - x, v - z);
        let length = dx.hypot(dz);
        assert!(length > 0.);
        Self {
            centre: [(x + u) * 0.5, (z + v) * 0.5],
            tangent: [dx / length, dz / length],
            half: [length * 0.5, thickness],
            bounds: [dx.abs() * 0.5 + thickness, dz.abs() * 0.5 + thickness],
        }
    }
}

// The bridge changes height only along north. Keep the road normal fixed
// in world space even if the driver reverses or leaves the suggested path.
pub(crate) fn city_ground(mut p: Point, c: &Car) -> Point {
    let north = -c.z;
    p.x = c.x;
    p.z = c.z;
    p.y = akiba::ground(north);
    p.yaw = 0.;
    p.pitch = (akiba::ground(north + 0.5) - akiba::ground(north - 0.5)).atan();
    p
}

impl Simulation {
    /// Use the same factory car as the desktop and handheld client.
    pub fn with_pilot(kind: Pilot) -> Self {
        Self::on_track(crate::Setup::b600(), Arc::new(Track::pilot(kind)))
    }

    pub(super) fn pilot_contact(&mut self, kind: Pilot, previous: f32) -> Point {
        let c = &mut self.car;
        let hit = obstacles::resolve(
            c,
            &self.track.district,
            &mut self.posts,
            &mut self.touching_building,
        );
        self.contacts += u32::from(hit);
        if kind == Pilot::Akihabara {
            let (p, _) = self.track.project(c.x, c.z, previous);
            city_ground(p, c)
        } else {
            let (p, rail) = collision::resolve(c, &self.track, previous, &mut self.touching);
            self.contacts += u32::from(rail);
            p
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::Base;
    use model::Input;

    fn drive_straight(sim: &mut Simulation, ticks: usize) {
        for _ in 0..ticks {
            sim.tick(Input {
                gas: 0.7,
                ..Input::default()
            });
        }
    }

    #[test]
    fn lane_along_namco_is_open_but_the_station_and_underpass_shops_are_solid() {
        let mut sim = Simulation::with_pilot(Pilot::Akihabara);
        sim.jump_to([155.5, -12.]);
        assert!(sim.car.yaw.abs() < 0.01);
        drive_straight(&mut sim, 500);
        assert_eq!(sim.contacts, 0);
        assert!(sim.car.z < -24.);
        drive_straight(&mut sim, 900);
        assert!(sim.contacts > 0);
        assert!((-110.1..-108.).contains(&sim.car.z));
        sim.jump_to([155.5, -95.]);
        assert!(sim.car.yaw.cos() > 0.99);
        let here = (sim.car.x, sim.car.z, sim.car.yaw);
        sim.select_vehicle(Base::Drift);
        assert_eq!(here, (sim.car.x, sim.car.z, sim.car.yaw));
        // Start between adjacent posts to check the shop itself.
        let start = sim
            .track
            .district_point(155.5, -60.5, std::f32::consts::FRAC_PI_2);
        sim.restart_at(start, 8.);
        drive_straight(&mut sim, 160);
        assert!(sim.contacts > 0 && sim.car.x < 158. && sim.car.x > 157.);
        sim.reset();
        assert_eq!(sim.contacts, 0);
        assert_eq!((sim.car.x, sim.car.z), (-5.25, 65.));
        assert_eq!(sim.atlas.pilot, Some(Pilot::Akihabara));
    }

    #[test]
    fn city_guidance_uses_the_new_frontage_and_all_streets_are_reachable() {
        let mut sim = Simulation::with_pilot(Pilot::Akihabara);
        sim.jump_to([56., -108.]);
        sim.navigate(Some([155.5, -90.]));
        assert!((110.0..126.).contains(&sim.atlas.distance));
        assert!(
            sim.atlas
                .route
                .iter()
                .any(|&[x, _, z]| (95.0..110.).contains(&x) && (z + 108.).abs() < 0.1)
        );
        assert!(
            sim.atlas
                .route
                .iter()
                .all(|&[x, _, z]| x < 160. && z > -112.)
        );
        sim.jump_to([202., -124.]);
        sim.navigate(Some([275., -160.]));
        assert!(
            sim.atlas
                .route
                .iter()
                .any(|&[x, _, z]| x > 238. && (z + 192.).abs() < 0.1)
        );
        for road in &akiba::plan().roads {
            for &[x, n] in &road.points {
                sim.jump_to([x, -n]);
                let c = &sim.car;
                let (a, b) = (c.x, c.z);
                assert!((c.y - akiba::ground(-b)).abs() < 0.001);
                sim.tick(Input::default());
                assert!((sim.car.x - a).hypot(sim.car.z - b) < 0.01);
                sim.navigate(Some([155.5, -90.]));
                if (a - 155.5).hypot(b + 90.) > 15. {
                    assert!(sim.atlas.target.is_some(), "{} {a} {b}", road.id);
                }
            }
        }
    }

    #[test]
    fn body_hits_the_b2_rail_at_the_widening_and_the_taper() {
        let sim = Simulation::with_pilot(Pilot::HarunaB2);
        let [tail, nose, half] = collision::bounds(&sim.car);
        // The opening straight points east. At the widening, the rear
        // reaches the rail first. The nose leads as the shoulder narrows.
        for station in [18., 64., 162., 220.] {
            let p = sim.track.sample(station);
            let limit = [tail, 0., nose]
                .map(|along| sim.track.sample(station + along).half_width)
                .into_iter()
                .fold(f32::INFINITY, f32::min);
            for side in [-1., 1.] {
                for gap in [-0.01, 0.01] {
                    let mut car = sim.car;
                    car.x = p.x;
                    car.z = p.z + side * (limit - half - gap);
                    car.yaw = p.yaw;
                    car.side_speed = side;
                    let (_, hit) = collision::resolve(&mut car, &sim.track, station, &mut false);
                    assert_eq!(hit, gap < 0., "station {station}, side {side}, gap {gap}");
                }
            }
        }
    }

    #[test]
    fn passes_have_two_solid_ends_and_a_return_drive_without_a_shortcut() {
        for pilot in [Pilot::HarunaA, Pilot::HarunaB, Pilot::HarunaB2] {
            let mut sim = Simulation::with_pilot(pilot);
            let end = sim.track.sample(sim.track.length);
            sim.navigate(Some([end.x, end.z]));
            assert!(sim.atlas.distance > sim.track.length);
            assert_eq!(sim.atlas.route.len(), sim.track.points.len());
            sim.teleport(sim.track.length - 2., 15.);
            drive_straight(&mut sim, 150);
            assert!(sim.contacts > 0);
            assert!((sim.car.x - end.x).hypot(sim.car.z - end.z) < 3.);
            assert_eq!(sim.laps, 0);
            sim.jump_to([end.x, end.z]);
            assert!((sim.car.yaw - end.yaw).cos() < -0.99);
            assert!(sim.car.pitch > 0.);
            drive_straight(&mut sim, 320);
            assert!(sim.car.distance < end.distance - 4. && sim.car.y > end.y);
            assert_eq!(sim.contacts, 0);
            let start = sim.track.sample(0.);
            sim.restart_at(
                Point {
                    yaw: start.yaw + std::f32::consts::PI,
                    ..start
                },
                12.,
            );
            drive_straight(&mut sim, 160);
            assert!(sim.contacts > 0);
            assert!((sim.car.x - start.x).hypot(sim.car.z - start.z) < 3.);
            sim.reset();
            assert!(sim.atlas.route.is_empty());
            assert_eq!(sim.atlas.pilot, Some(pilot));
            assert_eq!(sim.car.distance, 0.);
        }
    }
}
