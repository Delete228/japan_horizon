// SPDX-License-Identifier: GPL-3.0-only
//! Fixed-step vehicle comparisons on an unbounded plane.
use super::{Car, Point, Setup, Tune, VehicleSpec};
use model::Input;

const LEVEL: Point = Point {
    x: 0.,
    y: 0.,
    z: 0.,
    yaw: 0.,
    pitch: 0.,
    distance: 0.,
    half_width: 0.,
};

/// One car with constant surface coverage and no track, obstacles or lap logic.
/// The car starts at the origin facing −Z. Right is +X and positive yaw turns
/// right. Track distance stays zero. Use the position to measure displacement.
#[derive(Clone, Debug)]
pub struct FlatRun {
    car: Car,
    spec: VehicleSpec,
    tune: Tune,
    loose: [f32; 4],
    grade: f32,
    pitch: f32,
}

impl FlatRun {
    /// Start at 0–150 m/s with straight wheels rolling at road speed.
    /// The setup and speed determine the initial gear, RPM and wheel loads.
    /// Loose fractions range from 0 (asphalt) to 1 (gravel), in front left,
    /// front right, rear left, rear right order. The fractions stay fixed
    /// under the tires. Diagnostic multipliers use the driver tools' 0.5–1.5 range.
    pub fn new(
        setup: Setup,
        tune: Tune,
        forward_mps: f32,
        loose: [f32; 4],
    ) -> Result<Self, &'static str> {
        Self::with_grade(setup, tune, forward_mps, loose, 0.)
    }

    /// Like [Self::new], with a fixed rise per meter of horizontal travel
    /// along the initial forward direction (−Z). A grade of 0.008 is 0.8%
    /// uphill. Gravity acts down the same plane after the car turns around.
    pub fn with_grade(
        setup: Setup,
        tune: Tune,
        forward_mps: f32,
        loose: [f32; 4],
        grade: f32,
    ) -> Result<Self, &'static str> {
        setup.validate()?;
        if !(-0.3..=0.3).contains(&grade) {
            return Err("grade must be in -0.3..0.3");
        }
        if !(0.0..=150.).contains(&forward_mps) {
            return Err("initial forward speed must be in 0–150 m/s");
        }
        if !loose.iter().all(|v| (0.0..=1.).contains(v)) {
            return Err("loose surface fraction must be in 0–1");
        }
        if [tune.grip, tune.power, tune.steer_gain]
            .into_iter()
            .any(|v| !(0.5..=1.5).contains(&v))
        {
            return Err("diagnostic multipliers must be in 0.5–1.5");
        }
        let pitch = if grade == 0. { 0. } else { grade.atan() };
        Ok(Self {
            car: Car::with_setup(Point { pitch, ..LEVEL }, forward_mps, &setup),
            spec: setup.spec,
            tune,
            loose,
            grade,
            pitch,
        })
    }

    /// Advance by exactly one [model::STEP] with a command in simulation units.
    pub fn tick(&mut self, input: Input) {
        let ground = Point {
            pitch: self.pitch,
            ..LEVEL
        };
        let car = &mut self.car;
        car.integrate_surface(
            input.normalized(),
            self.tune,
            ground,
            &self.spec,
            self.loose,
        );
        car.pitch = car.pitch_bias;
        car.roll = car.roll_bias;
        if self.grade != 0. {
            let (sin, cos) = car.yaw.sin_cos();
            car.y = -car.z * self.grade;
            car.pitch += self.pitch * cos;
            car.roll += self.pitch * sin;
        }
    }

    pub fn car(&self) -> &Car {
        &self.car
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    use crate::Simulation;

    #[test]
    fn agrees_with_the_practice_car_on_the_level_bridge_deck() {
        let setup = Setup::b600();
        let tune = Tune {
            power: 0.8,
            smooth_steering: true,
            ..Tune::default()
        };
        let mut practice = Simulation::with_setup(setup).unwrap();
        practice.teleport(120., 15.);
        practice.tune = tune;
        let mut run = FlatRun::new(setup, tune, 15., [0.; 4]).unwrap();
        assert_eq!((run.car().x, run.car().z, run.car().yaw), (0., 0., 0.));
        for _ in 0..60 {
            let input = Input {
                gas: 0.35,
                steer: 0.4,
                ..Input::default()
            };
            practice.tick(input);
            run.tick(input);
            let a = &practice.car;
            let b = run.car();
            assert_eq!(
                (a.speed, a.side_speed, a.rpm),
                (b.speed, b.side_speed, b.rpm)
            );
            assert_eq!((a.yaw_rate, a.pitch, a.roll), (b.yaw_rate, b.pitch, b.roll));
        }
        let car = run.car();
        assert!(car.z < 0. && car.x > 0. && car.yaw > 0.);
        assert_eq!(practice.contacts, 0);
    }

    #[test]
    fn keeps_the_surface_and_normalizes_inputs_each_step() {
        let setup = Setup::suv();
        let tune = Tune::default();
        let mut run = FlatRun::new(setup, tune, 0., [0.7; 4]).unwrap();
        let mut expected = Car::with_setup(LEVEL, 0., &setup);
        for _ in 0..120 {
            let raw = Input {
                steer: f32::NAN,
                gas: 1.2,
                brake: -0.1,
                handbrake: f32::INFINITY,
            };
            run.tick(raw);
            expected.integrate_surface(raw.normalized(), tune, LEVEL, &setup, [0.7; 4]);
            expected.pitch = expected.pitch_bias;
            expected.roll = expected.roll_bias;
            assert_eq!(*run.car(), expected);
        }
        assert!(run.car().z < 0.);
    }

    #[test]
    fn signed_grade_stays_fixed_in_world_space_when_the_car_turns() {
        use std::f32::consts::{FRAC_PI_2, PI};
        let setup = Setup::stock();
        for grade in [-0.008f32, 0.008] {
            let pitch = grade.atan();
            for yaw in [0., FRAC_PI_2, -FRAC_PI_2, PI] {
                let mut slope =
                    FlatRun::with_grade(setup, Tune::default(), 18., [0.; 4], grade).unwrap();
                let mut flat = FlatRun::new(setup, Tune::default(), 18., [0.; 4]).unwrap();
                assert_eq!(slope.car.pitch, pitch);
                for run in [&mut flat, &mut slope] {
                    run.car.yaw = yaw;
                    run.tick(Input::default());
                }
                let a = flat.car();
                let b = slope.car();
                let drop = 9.81 * pitch.sin() * model::STEP as f32;
                assert!((b.speed - a.speed + drop * yaw.cos()).abs() < 3e-6);
                assert!((b.side_speed - a.side_speed - drop * yaw.sin()).abs() < 3e-6);
                assert_eq!(b.y, -b.z * grade);
                assert!((b.pitch - b.pitch_bias - pitch * b.yaw.cos()).abs() < 1e-6);
                assert!((b.roll - b.roll_bias - pitch * b.yaw.sin()).abs() < 1e-6);
            }
        }
    }

    #[test]
    fn rejects_invalid_conditions_before_the_first_tick() {
        let car = Setup::stock();
        let tune = Tune::default();
        assert!(FlatRun::new(car, tune, 150., [1.; 4]).is_ok());
        for grade in [-0.3, 0., 0.3] {
            assert!(FlatRun::with_grade(car, tune, 0., [0.; 4], grade).is_ok());
        }
        for grade in [-0.301, 0.301, f32::NAN, f32::INFINITY] {
            assert!(FlatRun::with_grade(car, tune, 0., [0.; 4], grade).is_err());
        }
        for speed in [-1., 151., f32::NAN] {
            assert!(FlatRun::new(car, tune, speed, [0.; 4]).is_err());
        }
        for loose in [-0.1, 1.1, f32::INFINITY] {
            assert!(FlatRun::new(car, tune, 0., [0., 0., loose, 0.]).is_err());
        }
        for invalid in [
            Tune { power: 1.6, ..tune },
            Tune { grip: 0.4, ..tune },
            Tune {
                steer_gain: f32::NAN,
                ..tune
            },
        ] {
            assert!(FlatRun::new(car, invalid, 0., [0.; 4]).is_err());
        }
        let invalid = Setup {
            spec: VehicleSpec {
                mass_kg: f32::NAN,
                ..car.spec
            },
            ..car
        };
        assert!(FlatRun::new(invalid, tune, 0., [0.; 4]).is_err());
    }
}
