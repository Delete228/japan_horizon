//! Engine-authored chassis and bounded changes to an existing build.
//! Validation runs when loading a car or replacing a setup, never per tick.

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Base {
    Stock,
    B600,
    Supercar,
    Suv,
    Drift,
}

impl Base {
    /// Stock remains available as the development reference outside the player carousel.
    pub const PLAYABLE: [Self; 4] = [Self::B600, Self::Supercar, Self::Suv, Self::Drift];

    pub const fn id(self) -> &'static str {
        match self {
            Self::Stock => "stock",
            Self::B600 => "b600",
            Self::Supercar => "supercar",
            Self::Suv => "suv",
            Self::Drift => "drift",
        }
    }

    pub const fn label(self) -> &'static str {
        match self {
            Self::Stock => "STOCK",
            Self::B600 => "B600 AWD",
            Self::Supercar => "SUPERCAR",
            Self::Suv => "SUV",
            Self::Drift => "DRIFT RWD",
        }
    }

    pub const fn setup(self) -> Setup {
        match self {
            Self::Stock => Setup::stock(),
            Self::B600 => Setup::b600(),
            Self::Supercar => Setup::supercar(),
            Self::Suv => Setup::suv(),
            Self::Drift => Setup::drift(),
        }
    }

    pub fn cycle(self, direction: i8) -> Self {
        if direction == 0 {
            return self;
        }
        let n = Self::PLAYABLE.len();
        let i = Self::PLAYABLE.iter().position(|&base| base == self);
        let next = if direction > 0 {
            i.map_or(0, |index| (index + 1) % n)
        } else {
            (i.unwrap_or(0) + n - 1) % n
        };
        Self::PLAYABLE[next]
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Drive {
    Fwd,
    Rwd,
    Awd,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TorqueCurve {
    Peaked,
    Plateau,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Setup {
    pub version: u8,
    pub base: Base,
    pub mass_kg: f32,
    pub wheelbase_m: f32,
    /// Lateral distance between wheel centres on either axle.
    pub track_m: f32,
    /// Static fraction of weight carried by the front axle.
    pub front_weight: f32,
    pub cg_height_m: f32,
    pub wheel_radius_m: f32,
    pub yaw_inertia_kg_m2: f32,
    pub redline_rpm: f32,
    pub idle_rpm: f32,
    /// Absolute engine speed at full throttle before the clutch engages.
    pub launch_rpm: f32,
    pub torque_curve: TorqueCurve,
    /// Linear closed-throttle drag torque, clamped to zero at low RPM.
    pub engine_drag_base_nm: f32,
    pub engine_drag_nm_per_rpm: f32,

    pub drive: Drive,
    /// Fraction of AWD torque at the front axle. Dormant in two-wheel drive.
    pub front_share: f32,
    pub peak_torque_nm: f32,
    /// Engine power cap, not a guarantee that the torque curve reaches it.
    pub peak_power_kw: f32,
    pub shift_up_rpm: f32,
    pub shift_down_rpm: f32,
    pub shift_time_s: f32,
    pub final_drive: f32,
    pub gears: [f32; 5],
    pub engine_brake: f32,
    pub steering: f32,
    /// Multiplier for steering rack response rates, including unwinding.
    pub steering_response: f32,
    /// Unitless stick curve. One is linear, lower values boost partial inputs.
    pub steering_curve: f32,
    /// Extra steering lock per radian of sideslip when the driver steers into it.
    pub countersteer_gain: f32,
    /// Multiplier on available lock at high road speed.
    pub high_speed_steering: f32,
    /// Transverse tyre force multiplier, independent of straight-line grip.
    pub cornering_grip: f32,
    pub front_grip: f32,
    pub rear_grip: f32,
    pub front_diff: f32,
    pub rear_diff: f32,
    /// Front fraction of service braking.
    pub brake_bias: f32,
    /// Total service brake torque at full pedal before axle bias.
    pub brake_torque_nm: f32,
    /// Longitudinal braking grip relative to rolling tyre grip.
    pub braking_grip: f32,
    /// Spring rates in N/m, damping rates in N·s/m per wheel.
    pub front_spring: f32,
    pub rear_spring: f32,
    pub front_damping: f32,
    pub rear_damping: f32,
    pub camber_deg: f32,
    /// Positive for toe-in.
    pub toe_deg: f32,
    pub caster_deg: f32,
    /// Roll bar stiffness in N/m.
    pub anti_roll: f32,
    /// Aerodynamic drag force divided by squared speed in SI units.
    pub drag: f32,
    pub rolling_n: f32,
}

// Tyres are fixed parts of the base car. Tread bite controls how much
// stiffness is retained and how rapidly the tyre digs through loose gravel.
#[derive(Clone, Copy)]
pub(crate) struct GravelTyre {
    pub retention: f32,
    pub bite: f32,
}

impl GravelTyre {
    pub fn for_setup(setup: &Setup) -> Self {
        let (retention, bite) = match setup.base {
            Base::Supercar => (0.34, 0.05),
            Base::Drift => (0.53, 0.25),
            Base::Stock => (0.60, 0.40),
            Base::B600 => (0.78, 0.65),
            Base::Suv => (0.92, 0.95),
        };
        Self { retention, bite }
    }
}

impl Setup {
    pub const fn stock() -> Self {
        Self {
            version: 1,
            base: Base::Stock,
            mass_kg: 1130.,
            wheelbase_m: 2.52,
            track_m: 1.5,
            front_weight: 0.53,
            cg_height_m: 0.48,
            wheel_radius_m: 0.31,
            yaw_inertia_kg_m2: 1450.,
            redline_rpm: 7600.,
            idle_rpm: 900.,
            launch_rpm: 2600.,
            torque_curve: TorqueCurve::Peaked,
            engine_drag_base_nm: 15.,
            engine_drag_nm_per_rpm: 0.007,
            drive: Drive::Rwd,
            front_share: 0.37,
            peak_torque_nm: 267.,
            peak_power_kw: 220.,
            shift_up_rpm: 7050.,
            shift_down_rpm: 3100.,
            shift_time_s: 0.22,
            final_drive: 4.1,
            gears: [3.05, 2.07, 1.52, 1.17, 0.94],
            engine_brake: 1.,
            steering: 1.,
            steering_response: 1.19,
            steering_curve: 1.,
            countersteer_gain: 0.,
            high_speed_steering: 1.12,
            cornering_grip: 1.,
            front_grip: 1.,
            rear_grip: 1.,
            front_diff: 0.35,
            rear_diff: 0.5,
            brake_bias: 0.62,
            brake_torque_nm: 5000.,
            braking_grip: 1.,
            front_spring: 34000.,
            rear_spring: 34000.,
            front_damping: 3000.,
            rear_damping: 3000.,
            camber_deg: 0.,
            toe_deg: 0.,
            caster_deg: 5.,
            anti_roll: 0.,
            drag: 0.44,
            rolling_n: 240.,
        }
    }

    pub const fn b600() -> Self {
        Self {
            base: Base::B600,
            mass_kg: 1073.,
            yaw_inertia_kg_m2: 1377.,
            redline_rpm: 9000.,
            idle_rpm: 700.,
            launch_rpm: 5100.,
            torque_curve: TorqueCurve::Plateau,
            engine_drag_base_nm: -6.,
            engine_drag_nm_per_rpm: 0.008,
            drive: Drive::Awd,
            front_share: 0.33,
            peak_torque_nm: 533.,
            peak_power_kw: 440.,
            shift_up_rpm: 8100.,
            shift_down_rpm: 4050.,
            shift_time_s: 0.12,
            final_drive: 3.9,
            // At radius 0.31 m these give 66.3, 47.82, 39.13, 34.8 and 31.8 rpm per km/h.
            gears: [1.98674, 1.43297, 1.17257, 1.04282, 0.95292],
            steering: 1.17,
            steering_response: 1.8,
            steering_curve: 0.7,
            countersteer_gain: 0.87,
            high_speed_steering: 2.6,
            cornering_grip: 1.21,
            front_grip: 0.84,
            rear_grip: 0.84,
            brake_bias: 0.655,
            brake_torque_nm: 6600.,
            braking_grip: 1.35,
            rear_diff: 0.6,
            front_spring: 36000.,
            rear_spring: 36000.,
            front_damping: 3100.,
            rear_damping: 3100.,
            camber_deg: -1.,
            anti_roll: 5000.,
            drag: 0.455,
            rolling_n: 235.,
            ..Self::stock()
        }
    }

    /// Low AWD chassis with a rearward static weight bias.
    pub const fn supercar() -> Self {
        Self {
            base: Base::Supercar,
            mass_kg: 1180.,
            front_weight: 0.44,
            cg_height_m: 0.34,
            yaw_inertia_kg_m2: 1480.,
            redline_rpm: 8700.,
            idle_rpm: 1000.,
            launch_rpm: 4700.,
            torque_curve: TorqueCurve::Plateau,
            drive: Drive::Awd,
            front_share: 0.28,
            peak_torque_nm: 850.,
            peak_power_kw: 650.,
            shift_up_rpm: 8200.,
            shift_down_rpm: 4050.,
            shift_time_s: 0.08,
            final_drive: 3.1,
            gears: [2.49, 1.78, 1.39, 1.15, 0.88],
            steering: 1.10,
            steering_response: 1.75,
            steering_curve: 0.83,
            high_speed_steering: 2.25,
            countersteer_gain: 0.55,
            cornering_grip: 1.27,
            front_grip: 1.31,
            rear_grip: 1.31,
            rear_diff: 0.72,
            brake_bias: 0.59,
            brake_torque_nm: 7950.,
            braking_grip: 1.31,
            front_spring: 61000.,
            rear_spring: 73000.,
            front_damping: 4700.,
            rear_damping: 5300.,
            anti_roll: 16500.,
            drag: 0.34,
            rolling_n: 205.,
            ..Self::stock()
        }
    }

    /// Heavy AWD wagon with soft suspension and high load transfer.
    pub const fn suv() -> Self {
        Self {
            base: Base::Suv,
            mass_kg: 2050.,
            front_weight: 0.55,
            cg_height_m: 0.72,
            yaw_inertia_kg_m2: 3900.,
            redline_rpm: 6500.,
            idle_rpm: 700.,
            launch_rpm: 2250.,
            drive: Drive::Awd,
            front_share: 0.46,
            peak_torque_nm: 465.,
            peak_power_kw: 245.,
            shift_up_rpm: 6000.,
            shift_down_rpm: 2700.,
            shift_time_s: 0.32,
            final_drive: 3.55,
            gears: [3.15, 2.05, 1.48, 1.11, 0.91],
            steering: 1.04,
            steering_response: 1.1,
            steering_curve: 0.89,
            high_speed_steering: 1.42,
            cornering_grip: 1.1,
            front_grip: 0.82,
            rear_grip: 0.89,
            brake_bias: 0.68,
            braking_grip: 1.13,
            brake_torque_nm: 7950.,
            front_spring: 43000.,
            rear_spring: 37000.,
            front_damping: 3950.,
            rear_damping: 3650.,
            anti_roll: 4200.,
            drag: 0.68,
            rolling_n: 335.,
            ..Self::stock()
        }
    }

    /// Rear-drive coupe with more steering travel in a slide and a tighter differential.
    pub const fn drift() -> Self {
        Self {
            base: Base::Drift,
            mass_kg: 1080.,
            yaw_inertia_kg_m2: 1440.,
            front_weight: 0.47,
            cg_height_m: 0.43,
            launch_rpm: 5000.,
            peak_torque_nm: 405.,
            peak_power_kw: 300.,
            engine_brake: 0.65,
            shift_time_s: 0.12,
            final_drive: 3.8,
            gears: [2.50, 1.77, 1.36, 1.12, 0.95],
            steering: 1.17,
            steering_response: 1.42,
            steering_curve: 0.95,
            high_speed_steering: 1.55,
            countersteer_gain: 1.15,
            cornering_grip: 1.04,
            front_grip: 1.,
            rear_grip: 0.98,
            rear_diff: 0.85,
            brake_torque_nm: 5850.,
            braking_grip: 1.13,
            front_spring: 42000.,
            rear_spring: 40000.,
            front_damping: 3600.,
            rear_damping: 3500.,
            anti_roll: 7000.,
            ..Self::stock()
        }
    }

    pub const fn front_fraction(&self) -> f32 {
        match self.drive {
            Drive::Fwd => 1.,
            Drive::Rwd => 0.,
            Drive::Awd => self.front_share,
        }
    }

    pub const fn is_b600(&self) -> bool {
        matches!(self.base, Base::B600)
    }
}

impl Setup {
    /// Validate the simulation envelope of a designer's car, independently of
    /// parts points. Inclusive range checks deliberately reject NaN and infinity.
    pub fn validate(&self) -> Result<(), &'static str> {
        if self.version != 1 {
            return Err("unsupported setup version");
        }
        macro_rules! bounds {
            ($($field:ident: $range:expr),+ $(,)?) => {
                $(if !($range).contains(&self.$field) {
                    return Err(concat!(stringify!($field), " out of range"));
                })+
            };
        }
        bounds! {
            mass_kg: 750.0..=2300.,
            wheelbase_m: 2.0..=3.4,
            track_m: 1.3..=1.9,
            front_weight: 0.35..=0.65,
            cg_height_m: 0.3..=0.75,
            wheel_radius_m: 0.26..=0.42,
            yaw_inertia_kg_m2: 750.0..=5000.,
            redline_rpm: 5200.0..=11000.,
            idle_rpm: 500.0..=1400.,
            launch_rpm: self.idle_rpm..=(self.shift_up_rpm - 300.),
            engine_drag_base_nm: -15.0..=40.,
            engine_drag_nm_per_rpm: 0.0..=0.015,
            front_share: 0.15..=0.75,
            peak_torque_nm: 90.0..=850.,
            peak_power_kw: 60.0..=650.,
            shift_time_s: 0.08..=0.5,
            shift_up_rpm: (0.7 * self.redline_rpm)..=(self.redline_rpm - 150.),
            shift_down_rpm: 1500.0..=(0.6 * self.redline_rpm),
            final_drive: 2.5..=5.5,
            engine_brake: 0.3..=1.8,
            steering: 0.65..=1.5,
            steering_response: 0.7..=1.8,
            steering_curve: 0.6..=1.4,
            countersteer_gain: 0.0..=2.,
            high_speed_steering: 0.7..=3.,
            cornering_grip: 0.8..=1.35,
            front_grip: 0.75..=1.35,
            rear_grip: 0.75..=1.35,
            front_diff: 0.0..=1.,
            rear_diff: 0.0..=1.,
            brake_bias: 0.45..=0.8,
            brake_torque_nm: 2500.0..=8000.,
            braking_grip: 0.8..=1.35,
            front_spring: 22000.0..=80000.,
            rear_spring: 22000.0..=80000.,
            front_damping: 1500.0..=6500.,
            rear_damping: 1500.0..=6500.,
            camber_deg: -4.0..=0.5,
            toe_deg: -0.5..=0.5,
            caster_deg: 2.0..=10.,
            anti_roll: 0.0..=25000.,
            drag: 0.25..=0.8,
            rolling_n: 120.0..=450.,
        }
        if self.engine_drag_base_nm + self.redline_rpm * self.engine_drag_nm_per_rpm < 0. {
            return Err("negative drag across the whole engine speed range");
        }
        if self.gears.iter().any(|g| !(0.55..=4.5).contains(g)) {
            return Err("gear ratio out of range");
        }
        for pair in self.gears.windows(2) {
            let step = pair[1] / pair[0];
            // The earliest upshift can occur at rolling rpm = up / 1.10.
            // Even if the tyres lock immediately afterwards, the downshift
            // checks at least 0.90 * rolling rpm. Keep 200 rpm in reserve.
            if !(0.55..=0.96).contains(&step)
                || self.shift_up_rpm / 1.10 * step * 0.90 < self.shift_down_rpm + 200.
            {
                return Err("unsuitable gear spacing or shift thresholds");
            }
        }
        let speed_kmh = self.redline_rpm * self.wheel_radius_m * std::f32::consts::TAU * 0.06
            / self.final_drive;
        if !(35.0..=160.).contains(&(speed_kmh / self.gears[0]))
            || !(135.0..=380.).contains(&(speed_kmh / self.gears[4]))
        {
            return Err("overall gearing out of range");
        }
        Ok(())
    }

    /// Shared allowance for parts above an authored specification.
    pub const fn budget(&self) -> u32 {
        100
    }

    /// Compare against the canonical preset. Custom chassis use cost_against.
    pub fn cost(&self) -> u32 {
        self.cost_against(&self.base.setup())
    }

    /// Power, engine torque and grip cost two points per percent of improvement.
    /// Brake torque, faster shifts and lower resistance cost one per percent.
    /// Downgrades never refund points, and chassis balance adjustments are free.
    pub fn cost_against(&self, original: &Self) -> u32 {
        let gain = |new: f32, old: f32| (new / old - 1.).max(0.);
        let reduction = |new: f32, old: f32| (1. - new / old).max(0.);
        let awd = if self.drive == Drive::Awd && original.drive != Drive::Awd {
            20.
        } else {
            0.
        };
        let parts = gain(self.peak_power_kw, original.peak_power_kw)
            + gain(self.peak_torque_nm, original.peak_torque_nm)
            + gain(self.braking_grip, original.braking_grip)
            + gain(self.cornering_grip, original.cornering_grip)
            + gain(self.front_grip, original.front_grip)
            + gain(self.rear_grip, original.rear_grip);
        let efficiency = reduction(self.shift_time_s, original.shift_time_s)
            + reduction(self.drag, original.drag)
            + reduction(self.rolling_n, original.rolling_n);
        let brakes = gain(self.brake_torque_nm, original.brake_torque_nm);
        (awd + 200. * parts + 100. * (efficiency + brakes)).round() as u32
    }

    /// Compare to the original car on every change, never the last accepted
    /// tune. This keeps successive small changes from bypassing the budget.
    pub fn validate_tune(&self, original: &Self) -> Result<(), &'static str> {
        original.validate()?;
        self.validate()?;
        if self.base != original.base
            || self.mass_kg != original.mass_kg
            || self.wheelbase_m != original.wheelbase_m
            || self.track_m != original.track_m
            || self.front_weight != original.front_weight
            || self.cg_height_m != original.cg_height_m
            || self.wheel_radius_m != original.wheel_radius_m
            || self.yaw_inertia_kg_m2 != original.yaw_inertia_kg_m2
            || self.redline_rpm != original.redline_rpm
            || self.idle_rpm != original.idle_rpm
            || self.launch_rpm != original.launch_rpm
            || self.torque_curve != original.torque_curve
            || self.engine_drag_base_nm != original.engine_drag_base_nm
            || self.engine_drag_nm_per_rpm != original.engine_drag_nm_per_rpm
        {
            return Err("fixed chassis or engine specification changed");
        }
        if self.cost_against(original) > original.budget() {
            return Err("parts budget exceeded");
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn both_presets_support_all_three_drives() {
        for original in [Setup::stock(), Setup::b600()] {
            assert_eq!(original.cost(), 0);
            for (drive, front) in [
                (Drive::Rwd, 0.),
                (Drive::Fwd, 1.),
                (Drive::Awd, original.front_share),
            ] {
                let setup = Setup { drive, ..original };
                assert_eq!(setup.front_fraction(), front);
                setup.validate_tune(&original).unwrap();
            }
        }
    }

    #[test]
    fn b600_gearing_matches_target_rpm_per_kmh() {
        let car = Setup::b600();
        let rpm = car.final_drive / (car.wheel_radius_m * std::f32::consts::TAU * 0.06);
        for (g, expected) in car.gears.into_iter().zip([66.3, 47.82, 39.13, 34.8, 31.8]) {
            assert!((g * rpm - expected).abs() < 0.001);
        }
    }

    #[test]
    fn reject_unsupported_or_nonfinite_setup_and_shift_hunting() {
        let s = Setup::stock();
        for bad in [
            Setup { version: 2, ..s },
            Setup {
                front_share: 0.95,
                ..s
            },
            Setup {
                front_spring: f32::NAN,
                ..s
            },
            Setup {
                rolling_n: f32::INFINITY,
                ..s
            },
            Setup {
                shift_down_rpm: 4400.,
                ..s
            },
            Setup {
                shift_up_rpm: s.redline_rpm,
                ..s
            },
            Setup {
                gears: [1.; 5],
                ..s
            },
            Setup {
                gears: [f32::NAN; 5],
                ..s
            },
        ] {
            assert!(bad.validate().is_err());
        }
    }

    #[test]
    fn custom_geometry_is_valid_for_authoring_but_fixed_for_tuning() {
        let stock = Setup::stock();
        let custom = Setup {
            mass_kg: 1410.,
            wheelbase_m: 2.72,
            yaw_inertia_kg_m2: 1950.,
            peak_power_kw: 350.,
            peak_torque_nm: 410.,
            ..stock
        };
        custom.validate().unwrap();
        assert!(custom.validate_tune(&stock).is_err());
        assert_eq!(custom.cost_against(&custom), 0);
        let tune = Setup {
            rear_grip: 1.1,
            ..custom
        };
        tune.validate_tune(&custom).unwrap();
        for bad in [
            Setup {
                wheel_radius_m: 0.33,
                ..custom
            },
            Setup {
                mass_kg: 1400.,
                ..custom
            },
            Setup {
                base: Base::B600,
                ..custom
            },
            Setup {
                redline_rpm: 7900.,
                ..custom
            },
        ] {
            assert!(bad.validate_tune(&custom).is_err());
        }
    }

    #[test]
    fn engine_characteristics_belong_to_the_authored_car() {
        let stock = Setup::stock();
        for changed in [
            Setup {
                redline_rpm: 8000.,
                ..stock
            },
            Setup {
                idle_rpm: 700.,
                ..stock
            },
            Setup {
                launch_rpm: 3500.,
                ..stock
            },
            Setup {
                torque_curve: TorqueCurve::Plateau,
                ..stock
            },
            Setup {
                engine_drag_base_nm: -5.,
                ..stock
            },
            Setup {
                engine_drag_nm_per_rpm: 0.01,
                ..stock
            },
        ] {
            changed.validate().unwrap();
            assert!(changed.validate_tune(&stock).is_err());
        }
        for bad in [
            Setup {
                idle_rpm: f32::NAN,
                ..stock
            },
            Setup {
                launch_rpm: stock.shift_up_rpm,
                ..stock
            },
            Setup {
                engine_drag_base_nm: -10.,
                engine_drag_nm_per_rpm: 0.001,
                ..stock
            },
        ] {
            assert!(bad.validate().is_err());
        }
    }

    #[test]
    fn steering_adjustments_are_bounded_and_lateral_grip_uses_the_parts_budget() {
        let base = Setup::stock();
        let tune = Setup {
            steering_response: 1.4,
            steering_curve: 0.7,
            cornering_grip: 1.2,
            ..base
        };
        tune.validate_tune(&base).unwrap();
        assert_eq!(tune.cost(), 40);
        let excess = Setup {
            braking_grip: 1.35,
            ..tune
        };
        assert!(excess.validate_tune(&base).is_err());
        for bad in [
            Setup {
                steering_response: f32::NAN,
                ..base
            },
            Setup {
                steering_curve: 0.,
                ..base
            },
            Setup {
                countersteer_gain: -0.1,
                ..base
            },
            Setup {
                high_speed_steering: 3.1,
                ..base
            },
            Setup {
                cornering_grip: 1.36,
                ..base
            },
        ] {
            assert!(bad.validate().is_err());
        }
    }

    #[test]
    fn brake_upgrades_are_bounded_and_compete_for_points() {
        let base = Setup::stock();
        let stronger = Setup {
            brake_torque_nm: 6000.,
            ..base
        };
        assert_eq!(stronger.cost(), 20);
        let grippier = Setup {
            braking_grip: 1.25,
            ..stronger
        };
        assert_eq!(grippier.cost(), 70);
        grippier.validate_tune(&base).unwrap();
        let excess = Setup {
            brake_torque_nm: 8000.,
            ..grippier
        };
        assert_eq!(excess.cost(), 110);
        assert!(excess.validate_tune(&base).is_err());
        for bad in [
            Setup {
                braking_grip: f32::NAN,
                ..base
            },
            Setup {
                brake_torque_nm: f32::INFINITY,
                ..base
            },
            Setup {
                braking_grip: 1.36,
                ..base
            },
            Setup {
                brake_torque_nm: 2499.,
                ..base
            },
        ] {
            assert!(bad.validate().is_err());
        }
    }

    #[test]
    fn upgrades_share_one_budget_without_refunds() {
        let original = Setup::stock();
        let full = Setup {
            front_grip: 1.2,
            rear_grip: 1.2,
            drive: Drive::Awd,
            ..original
        };
        assert_eq!(full.cost(), full.budget());
        full.validate_tune(&original).unwrap();
        let excess = Setup {
            peak_power_kw: 250.,
            peak_torque_nm: 200.,
            ..full
        };
        excess.validate().unwrap();
        assert!(excess.cost() > excess.budget());
        assert!(excess.validate_tune(&original).is_err());
    }
}
