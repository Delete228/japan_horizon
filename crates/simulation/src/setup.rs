//! Engine-authored chassis and bounded changes to an existing build.
//! Validation runs when loading a car or replacing a setup, never per tick.

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Base {
    Stock,
    B600,
    Supercar,
    Suv,
    Rally,
    Drift,
}

impl Base {
    /// Stock remains available as the development reference outside the player carousel.
    pub const PLAYABLE: [Self; 5] = [
        Self::B600,
        Self::Supercar,
        Self::Suv,
        Self::Rally,
        Self::Drift,
    ];

    pub const fn id(self) -> &'static str {
        match self {
            Self::Stock => "stock",
            Self::B600 => "b600",
            Self::Supercar => "supercar",
            Self::Suv => "suv",
            Self::Rally => "rally",
            Self::Drift => "drift",
        }
    }

    pub const fn label(self) -> &'static str {
        match self {
            Self::Stock => "STOCK",
            Self::B600 => "B600 AWD",
            Self::Supercar => "SUPERCAR",
            Self::Suv => "SUV",
            Self::Rally => "RALLY AWD",
            Self::Drift => "DRIFT RWD",
        }
    }

    pub const fn setup(self) -> Setup {
        match self {
            Self::Stock => Setup::stock(),
            Self::B600 => Setup::b600(),
            Self::Supercar => Setup::supercar(),
            Self::Suv => Setup::suv(),
            Self::Rally => Setup::rally(),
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
pub struct GearRatios {
    ratios: [f32; 9],
    count: u8,
}

impl GearRatios {
    /// Store just the active ratios in descending order, with no heap allocation.
    pub const fn new<const N: usize>(ratios: [f32; N]) -> Self {
        const { assert!(N >= 3 && N <= 9) }
        let mut out = Self {
            ratios: [0.; 9],
            count: N as u8,
        };
        let mut i = 0;
        while i < N {
            out.ratios[i] = ratios[i];
            i += 1;
        }
        out
    }

    pub fn as_slice(&self) -> &[f32] {
        &self.ratios[..self.count as usize]
    }

    pub const fn top(&self) -> i8 {
        self.count as i8
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Setup {
    pub version: u8,
    /// Identity for presentation, selection and the original parts budget.
    pub base: Base,
    pub spec: VehicleSpec,
}

impl std::ops::Deref for Setup {
    type Target = VehicleSpec;
    fn deref(&self) -> &VehicleSpec {
        &self.spec
    }
}

impl std::ops::DerefMut for Setup {
    fn deref_mut(&mut self) -> &mut VehicleSpec {
        &mut self.spec
    }
}

/// Physical parameters passed to the integrator. No preset identity is available here.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct VehicleSpec {
    /// Fraction of dry grip retained on loose ground.
    pub gravel_retention: f32,
    /// Tread resistance to shearing loose ground.
    pub gravel_bite: f32,
    /// Braking grip relative to rolling grip on loose ground.
    pub gravel_braking: f32,
    /// Lateral capacity multiplier on loose ground, independent of braking.
    pub gravel_cornering: f32,
    /// Rear tire stiffness multiplier at small slip angles on loose ground.
    pub gravel_rear_stiffness: f32,
    /// Extra steering travel at high stick deflection on loose ground.
    pub gravel_steering: f32,
    /// Fractional reduction in outward steering rate under full braking on gravel.
    pub gravel_brake_damping: f32,
    /// Extra rolling RPM margin for an upshift under straight-line wheelspin.
    pub spin_shift_margin: f32,
    /// High-speed countersteering attenuation as the rear axle starts to recover.
    pub spin_catch: f32,
    /// Maximum rear lateral force reduction at high speed under combined power and slip.
    pub power_rear_loss: f32,
    /// Fractional reduction in outward rack speed under hard braking.
    pub brake_steering_damping: f32,
    /// Maximum loss of rear lateral support under combined slip and braking.
    pub brake_rear_loss: f32,
    /// Fraction of front lateral support lost with the rear wheels locked.
    pub lever_front_loss: f32,
    /// Maximum rear cornering loss during handbrake recovery.
    pub lever_rear_loss: f32,
    /// Extra partial throttle response while both rear tires spin at high RPM.
    pub spin_throttle: f32,
    /// Maximum steering attenuation when yaw follows a correction under wheelspin.
    pub spin_steering_damping: f32,
    /// Extra hydraulic gain at light pedal travel, fading to zero at full travel.
    pub brake_curve: f32,
    pub mass_kg: f32,
    pub wheelbase_m: f32,
    /// Front track. The rear track defaults to the front.
    pub track_m: f32,
    pub rear_track_m: Option<f32>,
    /// Bodywork clearance excluding mirrors and aero. Both distances from
    /// the center of mass are positive. Wheels can enlarge this envelope.
    pub nose_m: f32,
    pub tail_m: f32,
    pub body_width_m: f32,
    /// Tire section width used for collision clearance.
    pub tire_width_m: f32,
    pub rear_tire_width_m: Option<f32>,
    /// Static fraction of weight carried by the front axle.
    pub front_weight: f32,
    pub cg_height_m: f32,
    /// Rear rolling radius is the driveline reference.
    pub wheel_radius_m: f32,
    pub front_radius_m: Option<f32>,
    pub yaw_inertia_kg_m2: f32,
    pub redline_rpm: f32,
    pub idle_rpm: f32,
    /// Absolute engine speed at full throttle before the clutch engages.
    pub launch_rpm: f32,
    /// Time constant of the loaded engine response in seconds.
    pub boost_time_s: f32,
    /// Fraction of the coupled engine torque that requires full boost.
    pub boost_share: f32,
    /// Effective engine inertia reflected through a coupled driveline under load.
    pub engine_inertia_kg_m2: f32,
    /// Permit driven-wheel slip during clutch take-up unless TCS is active.
    pub launch_wheelspin: bool,
    pub torque_curve: TorqueCurve,
    /// Linear closed-throttle drag torque, clamped to zero at low RPM.
    pub engine_drag_base_nm: f32,
    pub engine_drag_nm_per_rpm: f32,

    pub drive: Drive,
    /// Fraction of AWD torque at the front axle. Dormant in two-wheel drive.
    pub front_share: f32,
    /// AWD contribution to shaft speed. None follows the torque split.
    pub shaft_front: Option<f32>,
    /// Center coupling in N·m per rad/s of axle speed difference.
    pub center_coupling: f32,
    /// Fraction of axle locking retained on closed throttle.
    pub coast_lock: f32,
    /// Blend linear and quadratic throttle travel.
    pub pedal_curve: f32,
    /// Signed fraction of launch shaft torque reacted in chassis roll.
    pub launch_roll: f32,
    /// Fraction of longitudinal grip lost at large positive tire slip on asphalt.
    pub spin_loss: f32,
    /// Blend toward the tread slip direction when both driven rear tires spin.
    pub spin_scrub: f32,
    /// Fraction of positive engine torque reaching the driven wheels.
    pub driveline_efficiency: f32,
    pub peak_torque_nm: f32,
    /// Engine power cap, not a guarantee that the torque curve reaches it.
    pub peak_power_kw: f32,
    pub shift_up_rpm: f32,
    pub shift_down_rpm: f32,
    pub shift_time_s: f32,
    pub final_drive: f32,
    pub gears: GearRatios,
    pub engine_brake: f32,
    pub steering: f32,
    /// Multiplier for steering rack response rates, including unwinding.
    pub steering_response: f32,
    /// Unitless stick curve. One is linear, lower values boost partial inputs.
    pub steering_curve: f32,
    /// Extra steering lock per radian of sideslip when the driver steers into it.
    pub countersteer_gain: f32,
    /// Maximum fraction of steering travel removed when scrubbing on lift.
    pub coast_scrub: f32,
    /// Maximum reductions in rolling cornering stiffness after a slide.
    pub front_recovery_loss: f32,
    pub rear_recovery_loss: f32,
    /// Distance to recover roughly 63% of the remaining lateral stiffness.
    pub recovery_length_m: f32,
    /// Automatic steering into a developed slide, in radians per radian.
    pub slide_assist: f32,
    /// Additional steering into a fast slide on loose ground.
    pub gravel_assist: f32,
    /// Maximum torque per rear wheel from the independent lever.
    pub handbrake_nm: f32,
    /// Fraction of rolling grip retained by a locked rear tire.
    pub locked_grip: f32,
    /// Multiplier on available lock at high road speed.
    pub high_speed_steering: f32,
    /// Transverse tire force multiplier, independent of straight-line grip.
    pub cornering_grip: f32,
    pub front_grip: f32,
    pub rear_grip: f32,
    pub front_diff: f32,
    pub rear_diff: f32,
    /// Front fraction of service braking.
    pub brake_bias: f32,
    /// Total service brake torque at full pedal before axle bias.
    pub brake_torque_nm: f32,
    /// Longitudinal braking grip relative to rolling tire grip.
    pub braking_grip: f32,
    /// Additional wheel speed deficit allowed under hard, straight-line ABS braking.
    pub abs_slip_margin: f32,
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
    /// Axle loads in newtons per (m/s)² of forward speed.
    pub front_downforce: f32,
    pub rear_downforce: f32,
    /// Loss of lateral grip at high slip angle on a rolling tire.
    pub front_falloff: f32,
    pub rear_falloff: f32,
    pub rolling_n: f32,
}

impl VehicleSpec {
    /// Wheel index order is front left, front right, rear left, rear right.
    pub fn tire_radius(&self, i: usize) -> f32 {
        if i < 2 {
            self.front_radius_m.unwrap_or(self.wheel_radius_m)
        } else {
            self.wheel_radius_m
        }
    }

    pub fn tire_width(&self, i: usize) -> f32 {
        if i < 2 {
            self.tire_width_m
        } else {
            self.rear_tire_width_m.unwrap_or(self.tire_width_m)
        }
    }

    pub fn axle_track(&self, i: usize) -> f32 {
        if i < 2 {
            self.track_m
        } else {
            self.rear_track_m.unwrap_or(self.track_m)
        }
    }

    pub(crate) fn shift_headroom(&self, first: bool) -> f32 {
        if self.drive == Drive::Fwd {
            1.10
        } else if !first {
            1.10 + self.spin_shift_margin
        } else if self.launch_wheelspin {
            1.205
        } else {
            1.10
        }
    }

    pub const fn front_fraction(&self) -> f32 {
        match self.drive {
            Drive::Fwd => 1.,
            Drive::Rwd => 0.,
            Drive::Awd => self.front_share,
        }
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
            gravel_retention: 0.2..=1.,
            gravel_bite: 0.0..=1.,
            brake_curve: -0.5..=1.,
            gravel_braking: 0.8..=1.35,
            gravel_cornering: 0.75..=1.4,
            gravel_rear_stiffness: 0.7..=1.3,
            gravel_steering: 0.0..=0.4,
            gravel_brake_damping: 0.0..=0.85,
            spin_shift_margin: 0.0..=0.25,
            spin_catch: 0.0..=0.6,
            power_rear_loss: 0.0..=0.25,
            brake_steering_damping: 0.0..=0.85,
            brake_rear_loss: 0.0..=0.3,
            lever_front_loss: 0.0..=0.5,
            lever_rear_loss: 0.0..=0.4,
            spin_throttle: 0.0..=0.35,
            spin_steering_damping: 0.0..=0.85,
            mass_kg: 750.0..=2300.,
            wheelbase_m: 2.0..=3.4,
            track_m: 1.3..=1.9,
            nose_m: 1.0..=3.2,
            tail_m: 1.0..=3.2,
            body_width_m: 1.3..=2.5,
            tire_width_m: 0.12..=0.45,
            front_weight: 0.35..=0.65,
            cg_height_m: 0.3..=0.75,
            wheel_radius_m: 0.26..=0.42,
            yaw_inertia_kg_m2: 750.0..=5000.,
            redline_rpm: 5200.0..=11000.,
            idle_rpm: 500.0..=1400.,
            engine_inertia_kg_m2: 0.0..=0.4,
            boost_share: 0.0..=0.75,
            boost_time_s: 0.0..=0.8,
            launch_rpm: self.idle_rpm..=(self.shift_up_rpm - 300.),
            engine_drag_base_nm: -15.0..=40.,
            engine_drag_nm_per_rpm: 0.0..=0.015,
            front_share: 0.15..=0.75,
            center_coupling: 0.0..=40.,
            coast_lock: 0.0..=1.,
            pedal_curve: 0.0..=1.,
            launch_roll: -0.4..=0.4,
            spin_loss: 0.0..=0.3,
            spin_scrub: 0.0..=1.,
            front_downforce: 0.0..=1.2,
            rear_downforce: 0.0..=1.2,
            front_falloff: 0.0..=0.6,
            rear_falloff: 0.0..=0.6,
            driveline_efficiency: 0.7..=1.,
            peak_torque_nm: 90.0..=1500.0,
            peak_power_kw: 60.0..=1500.0,
            shift_time_s: 0.08..=0.5,
            shift_up_rpm: (0.7 * self.redline_rpm)..=(self.redline_rpm - 150.),
            shift_down_rpm: 1500.0..=(0.6 * self.redline_rpm),
            final_drive: 2.5..=5.5,
            engine_brake: 0.3..=1.8,
            steering: 0.65..=1.5,
            steering_response: 0.7..=1.8,
            steering_curve: 0.6..=1.4,
            countersteer_gain: 0.0..=2.,
            coast_scrub: 0.0..=0.9,
            front_recovery_loss: 0.0..=0.8,
            rear_recovery_loss: 0.0..=0.8,
            recovery_length_m: 0.1..=20.,
            slide_assist: 0.0..=1.,
            gravel_assist: 0.0..=1.,
            handbrake_nm: 1000.0..=5000.,
            locked_grip: 0.5..=1.,
            high_speed_steering: 0.7..=3.,
            cornering_grip: 0.8..=1.5,
            front_grip: 0.75..=1.5,
            rear_grip: 0.75..=1.5,
            front_diff: 0.0..=1.,
            rear_diff: 0.0..=1.,
            brake_bias: 0.45..=0.8,
            brake_torque_nm: 2500.0..=19000.0,
            braking_grip: 0.8..=1.85,
            abs_slip_margin: 0.0..=0.3,
            front_spring: 22000.0..=80000.,
            rear_spring: 22000.0..=80000.,
            front_damping: 1500.0..=6500.,
            rear_damping: 1500.0..=6500.,
            camber_deg: -4.0..=0.5,
            toe_deg: -0.5..=0.5,
            caster_deg: 2.0..=10.,
            anti_roll: 0.0..=25000.,
            drag: 0.25..=0.9,
            rolling_n: 120.0..=450.,
        }
        if !(1.3..=1.9).contains(&self.axle_track(2))
            || !(0.12..=0.45).contains(&self.tire_width(2))
            || !(0.26..=0.42).contains(&self.tire_radius(0))
        {
            return Err("axle dimensions out of range");
        }
        if self.engine_drag_base_nm + self.redline_rpm * self.engine_drag_nm_per_rpm < 0. {
            return Err("negative drag across the whole engine speed range");
        }
        if self.shaft_front.is_some_and(|x| !(0.0..=1.).contains(&x)) {
            return Err("shaft_front out of range");
        }
        let gears = self.gears.as_slice();
        if gears.iter().any(|g| !(0.55..=4.5).contains(g)) {
            return Err("gear ratio out of range");
        }
        for (index, pair) in gears.windows(2).enumerate() {
            let step = pair[1] / pair[0];
            // Use the largest possible slip allowance for this gear.
            let headroom = self.shift_headroom(index == 0);
            // Even if the tires lock immediately afterward, the downshift
            // checks at least 0.90 * rolling rpm. Keep 200 rpm in reserve.
            if !(0.55..=0.96).contains(&step)
                || self.shift_up_rpm / headroom * step * 0.90 < self.shift_down_rpm + 200.
            {
                return Err("unsuitable gear spacing or shift thresholds");
            }
        }
        let speed_kmh = self.redline_rpm * self.wheel_radius_m * std::f32::consts::TAU * 0.06
            / self.final_drive;
        // Geometric speed at the limiter can exceed the drag-limited top speed.
        if !(35.0..=160.).contains(&(speed_kmh / gears[0]))
            || !(135.0..=460.).contains(&(speed_kmh / gears[gears.len() - 1]))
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
            || self.rear_track_m != original.rear_track_m
            || self.front_radius_m != original.front_radius_m
            || self.rear_tire_width_m != original.rear_tire_width_m
            || self.nose_m != original.nose_m
            || self.tail_m != original.tail_m
            || self.body_width_m != original.body_width_m
            || self.tire_width_m != original.tire_width_m
            || self.front_weight != original.front_weight
            || self.cg_height_m != original.cg_height_m
            || self.wheel_radius_m != original.wheel_radius_m
            || self.yaw_inertia_kg_m2 != original.yaw_inertia_kg_m2
            || self.redline_rpm != original.redline_rpm
            || self.idle_rpm != original.idle_rpm
            || self.launch_rpm != original.launch_rpm
            || self.boost_time_s != original.boost_time_s
            || self.boost_share != original.boost_share
            || self.engine_inertia_kg_m2 != original.engine_inertia_kg_m2
            || self.launch_wheelspin != original.launch_wheelspin
            || self.torque_curve != original.torque_curve
            || self.gears.top() != original.gears.top()
            || self.driveline_efficiency != original.driveline_efficiency
            || self.launch_roll != original.launch_roll
            || self.gravel_retention != original.gravel_retention
            || self.gravel_bite != original.gravel_bite
            || self.brake_curve != original.brake_curve
            || self.gravel_braking != original.gravel_braking
            || self.gravel_cornering != original.gravel_cornering
            || self.gravel_rear_stiffness != original.gravel_rear_stiffness
            || self.gravel_steering != original.gravel_steering
            || self.gravel_brake_damping != original.gravel_brake_damping
            || self.spin_shift_margin != original.spin_shift_margin
            || self.spin_catch != original.spin_catch
            || self.power_rear_loss != original.power_rear_loss
            || self.brake_steering_damping != original.brake_steering_damping
            || self.brake_rear_loss != original.brake_rear_loss
            || self.lever_front_loss != original.lever_front_loss
            || self.lever_rear_loss != original.lever_rear_loss
            || self.spin_throttle != original.spin_throttle
            || self.spin_steering_damping != original.spin_steering_damping
            || self.spin_loss != original.spin_loss
            || self.spin_scrub != original.spin_scrub
            || self.slide_assist != original.slide_assist
            || self.gravel_assist != original.gravel_assist
            || self.handbrake_nm != original.handbrake_nm
            || self.locked_grip != original.locked_grip
            || self.abs_slip_margin != original.abs_slip_margin
            || self.shaft_front != original.shaft_front
            || self.front_downforce != original.front_downforce
            || self.rear_downforce != original.rear_downforce
            || self.front_falloff != original.front_falloff
            || self.coast_scrub != original.coast_scrub
            || self.front_recovery_loss != original.front_recovery_loss
            || self.rear_recovery_loss != original.rear_recovery_loss
            || self.recovery_length_m != original.recovery_length_m
            || self.rear_falloff != original.rear_falloff
            || self.engine_drag_base_nm != original.engine_drag_base_nm
            || self.engine_drag_nm_per_rpm != original.engine_drag_nm_per_rpm
        {
            return Err("fixed chassis or engine specification changed");
        }
        // Upgrades use the same limits on every car. A designer can supply
        // a stronger factory part, but its value becomes the new ceiling.
        if self.peak_torque_nm > original.peak_torque_nm.max(850.)
            || self.peak_power_kw > original.peak_power_kw.max(650.)
            || self.cornering_grip > original.cornering_grip.max(1.35)
            || self.front_grip > original.front_grip.max(1.35)
            || self.rear_grip > original.rear_grip.max(1.35)
            || self.brake_torque_nm > original.brake_torque_nm.max(8000.)
            || self.braking_grip > original.braking_grip.max(1.35)
            || self.drag > original.drag.max(0.8)
        {
            return Err("part exceeds tuning range");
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
                let setup = Setup {
                    spec: VehicleSpec {
                        drive,
                        ..original.spec
                    },
                    ..original
                };
                assert_eq!(setup.front_fraction(), front);
                setup.validate_tune(&original).unwrap();
            }
        }
    }

    #[test]
    fn b600_gearing_matches_target_rpm_per_kmh() {
        let car = Setup::b600();
        assert_eq!(car.gears.top(), 8);
        let rpm = car.final_drive / (car.wheel_radius_m * std::f32::consts::TAU * 0.06);
        for (g, expected) in car.gears.as_slice().iter().zip([
            66.636, 48.059, 39.376, 34.933, 32.308, 30.491, 29.233, 28.032,
        ]) {
            assert!((g * rpm - expected).abs() < 0.001);
        }
    }

    #[test]
    fn shift_margin_must_leave_enough_rpm_after_a_second_gear_upshift() {
        let mut setup = Setup::drift();
        setup.gears = GearRatios::new([2.69, 1.985, 1.18, 0.97, 0.85]);
        assert_eq!(
            setup.validate(),
            Err("unsuitable gear spacing or shift thresholds")
        );
        setup.spin_shift_margin = 0.;
        setup.validate().unwrap();
    }

    #[test]
    fn gearbox_length_and_authored_characteristics_belong_to_the_original_car() {
        let s = Setup::stock();
        for gears in [
            GearRatios::new([2.4, 1.6, 1.1]),
            GearRatios::new([3.2, 2.6, 2.1, 1.8, 1.55, 1.35, 1.18, 1.05, 0.94]),
        ] {
            let other = Setup {
                spec: VehicleSpec { gears, ..s.spec },
                ..s
            };
            other.validate().unwrap();
            assert!(other.validate_tune(&s).is_err());
            assert_eq!(gears.top() as usize, gears.as_slice().len());
        }
        for invalid in [
            Setup {
                spec: VehicleSpec {
                    shaft_front: Some(f32::NAN),
                    ..s.spec
                },
                ..s
            },
            Setup {
                spec: VehicleSpec {
                    center_coupling: -1.,
                    ..s.spec
                },
                ..s
            },
            Setup {
                spec: VehicleSpec {
                    coast_lock: 1.1,
                    ..s.spec
                },
                ..s
            },
            Setup {
                spec: VehicleSpec {
                    launch_roll: f32::INFINITY,
                    ..s.spec
                },
                ..s
            },
            Setup {
                spec: VehicleSpec {
                    pedal_curve: 1.01,
                    ..s.spec
                },
                ..s
            },
            Setup {
                spec: VehicleSpec {
                    abs_slip_margin: -0.1,
                    ..s.spec
                },
                ..s
            },
            Setup {
                spec: VehicleSpec {
                    rear_falloff: -0.1,
                    ..s.spec
                },
                ..s
            },
            Setup {
                spec: VehicleSpec {
                    front_downforce: f32::NAN,
                    ..s.spec
                },
                ..s
            },
            // Ordinary shift spacing would pass, but wheelspin can trigger
            // the first shift early enough to lose the 200 RPM reserve.
            Setup {
                spec: VehicleSpec {
                    shift_down_rpm: 4400.,
                    ..Setup::b600().spec
                },
                ..Setup::b600()
            },
        ] {
            assert!(invalid.validate().is_err(), "{invalid:?}");
        }
        for fixed in [
            Setup {
                spec: VehicleSpec {
                    rear_downforce: 0.2,
                    ..s.spec
                },
                ..s
            },
            Setup {
                spec: VehicleSpec {
                    launch_roll: -0.2,
                    ..s.spec
                },
                ..s
            },
            Setup {
                spec: VehicleSpec {
                    shaft_front: Some(0.4),
                    ..s.spec
                },
                ..s
            },
            Setup {
                spec: VehicleSpec {
                    driveline_efficiency: 1.,
                    ..s.spec
                },
                ..s
            },
            Setup {
                spec: VehicleSpec {
                    abs_slip_margin: 0.1,
                    ..s.spec
                },
                ..s
            },
        ] {
            fixed.validate().unwrap();
            assert!(fixed.validate_tune(&s).is_err());
        }
    }

    #[test]
    fn reject_unsupported_or_nonfinite_setup_and_shift_hunting() {
        let s = Setup::stock();
        for bad in [
            Setup { version: 2, ..s },
            Setup {
                spec: VehicleSpec {
                    front_share: 0.95,
                    ..s.spec
                },
                ..s
            },
            Setup {
                spec: VehicleSpec {
                    front_spring: f32::NAN,
                    ..s.spec
                },
                ..s
            },
            Setup {
                spec: VehicleSpec {
                    rolling_n: f32::INFINITY,
                    ..s.spec
                },
                ..s
            },
            Setup {
                spec: VehicleSpec {
                    shift_down_rpm: 4400.,
                    ..s.spec
                },
                ..s
            },
            Setup {
                spec: VehicleSpec {
                    shift_up_rpm: s.redline_rpm,
                    ..s.spec
                },
                ..s
            },
            Setup {
                spec: VehicleSpec {
                    gears: GearRatios::new([1.; 5]),
                    ..s.spec
                },
                ..s
            },
            Setup {
                spec: VehicleSpec {
                    gears: GearRatios::new([f32::NAN; 5]),
                    ..s.spec
                },
                ..s
            },
        ] {
            assert!(bad.validate().is_err());
        }
    }

    #[test]
    fn contact_shape_is_fixed_for_upgrades() {
        let stock = Setup::b600();
        for field in 0..4 {
            let mut adjusted = stock;
            let value = match field {
                0 => &mut adjusted.nose_m,
                1 => &mut adjusted.tail_m,
                2 => &mut adjusted.body_width_m,
                _ => &mut adjusted.tire_width_m,
            };
            *value += 0.01;
            adjusted.validate().unwrap();
            assert!(adjusted.validate_tune(&stock).is_err());
        }
        for size in [f32::NAN, -0.1, 100.] {
            let mut invalid = stock;
            invalid.body_width_m = size;
            assert!(invalid.validate().is_err());
        }
    }

    #[test]
    fn custom_geometry_is_valid_for_authoring_but_fixed_for_tuning() {
        let stock = Setup::stock();
        let custom = Setup {
            spec: VehicleSpec {
                mass_kg: 1410.,
                wheelbase_m: 2.72,
                yaw_inertia_kg_m2: 1950.,
                peak_power_kw: 350.,
                peak_torque_nm: 410.,
                ..stock.spec
            },
            ..stock
        };
        custom.validate().unwrap();
        assert!(custom.validate_tune(&stock).is_err());
        assert_eq!(custom.cost_against(&custom), 0);
        let tune = Setup {
            spec: VehicleSpec {
                rear_grip: 1.1,
                ..custom.spec
            },
            ..custom
        };
        tune.validate_tune(&custom).unwrap();
        for bad in [
            Setup {
                spec: VehicleSpec {
                    wheel_radius_m: 0.33,
                    ..custom.spec
                },
                ..custom
            },
            Setup {
                spec: VehicleSpec {
                    mass_kg: 1400.,
                    ..custom.spec
                },
                ..custom
            },
            Setup {
                base: Base::B600,
                ..custom
            },
            Setup {
                spec: VehicleSpec {
                    redline_rpm: 7900.,
                    ..custom.spec
                },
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
                spec: VehicleSpec {
                    redline_rpm: 8000.,
                    ..stock.spec
                },
                ..stock
            },
            Setup {
                spec: VehicleSpec {
                    idle_rpm: 700.,
                    ..stock.spec
                },
                ..stock
            },
            Setup {
                spec: VehicleSpec {
                    launch_rpm: 3500.,
                    ..stock.spec
                },
                ..stock
            },
            Setup {
                spec: VehicleSpec {
                    torque_curve: TorqueCurve::Plateau,
                    ..stock.spec
                },
                ..stock
            },
            Setup {
                spec: VehicleSpec {
                    engine_drag_base_nm: -5.,
                    ..stock.spec
                },
                ..stock
            },
            Setup {
                spec: VehicleSpec {
                    engine_drag_nm_per_rpm: 0.01,
                    ..stock.spec
                },
                ..stock
            },
        ] {
            changed.validate().unwrap();
            assert!(changed.validate_tune(&stock).is_err());
        }
        for bad in [
            Setup {
                spec: VehicleSpec {
                    idle_rpm: f32::NAN,
                    ..stock.spec
                },
                ..stock
            },
            Setup {
                spec: VehicleSpec {
                    launch_rpm: stock.shift_up_rpm,
                    ..stock.spec
                },
                ..stock
            },
            Setup {
                spec: VehicleSpec {
                    engine_drag_base_nm: -10.,
                    engine_drag_nm_per_rpm: 0.001,
                    ..stock.spec
                },
                ..stock
            },
        ] {
            assert!(bad.validate().is_err());
        }
    }

    #[test]
    fn coast_and_recovery_parameters_are_bounded_and_fixed_for_upgrades() {
        let base = Setup::stock();
        for (valid, invalid) in [
            (
                VehicleSpec {
                    coast_scrub: 0.9,
                    ..base.spec
                },
                VehicleSpec {
                    coast_scrub: 1.,
                    ..base.spec
                },
            ),
            (
                VehicleSpec {
                    front_recovery_loss: 0.8,
                    ..base.spec
                },
                VehicleSpec {
                    front_recovery_loss: -0.1,
                    ..base.spec
                },
            ),
            (
                VehicleSpec {
                    rear_recovery_loss: 0.8,
                    ..base.spec
                },
                VehicleSpec {
                    rear_recovery_loss: 1.,
                    ..base.spec
                },
            ),
            (
                VehicleSpec {
                    recovery_length_m: 0.1,
                    ..base.spec
                },
                VehicleSpec {
                    recovery_length_m: 0.,
                    ..base.spec
                },
            ),
        ] {
            let setup = Setup {
                spec: valid,
                ..base
            };
            setup.validate().unwrap();
            assert!(setup.validate_tune(&base).is_err());
            assert!(
                Setup {
                    spec: invalid,
                    ..base
                }
                .validate()
                .is_err()
            );
        }
    }

    #[test]
    fn steering_adjustments_are_bounded_and_lateral_grip_uses_the_parts_budget() {
        let base = Setup::stock();
        let tune = Setup {
            spec: VehicleSpec {
                steering_response: 1.4,
                steering_curve: 0.7,
                cornering_grip: 1.2,
                ..base.spec
            },
            ..base
        };
        tune.validate_tune(&base).unwrap();
        assert_eq!(tune.cost(), 40);
        let excess = Setup {
            spec: VehicleSpec {
                braking_grip: 1.35,
                ..tune.spec
            },
            ..tune
        };
        assert!(excess.validate_tune(&base).is_err());
        for bad in [
            Setup {
                spec: VehicleSpec {
                    steering_response: f32::NAN,
                    ..base.spec
                },
                ..base
            },
            Setup {
                spec: VehicleSpec {
                    steering_curve: 0.,
                    ..base.spec
                },
                ..base
            },
            Setup {
                spec: VehicleSpec {
                    countersteer_gain: -0.1,
                    ..base.spec
                },
                ..base
            },
            Setup {
                spec: VehicleSpec {
                    high_speed_steering: 3.1,
                    ..base.spec
                },
                ..base
            },
            Setup {
                spec: VehicleSpec {
                    cornering_grip: 1.51,
                    ..base.spec
                },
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
            spec: VehicleSpec {
                brake_torque_nm: 6000.,
                ..base.spec
            },
            ..base
        };
        assert_eq!(stronger.cost(), 20);
        let grippier = Setup {
            spec: VehicleSpec {
                braking_grip: 1.25,
                ..stronger.spec
            },
            ..stronger
        };
        assert_eq!(grippier.cost(), 70);
        grippier.validate_tune(&base).unwrap();
        let excess = Setup {
            spec: VehicleSpec {
                brake_torque_nm: 8000.,
                ..grippier.spec
            },
            ..grippier
        };
        assert_eq!(excess.cost(), 110);
        assert!(excess.validate_tune(&base).is_err());
        for bad in [
            Setup {
                spec: VehicleSpec {
                    braking_grip: f32::NAN,
                    ..base.spec
                },
                ..base
            },
            Setup {
                spec: VehicleSpec {
                    brake_torque_nm: f32::INFINITY,
                    ..base.spec
                },
                ..base
            },
            Setup {
                spec: VehicleSpec {
                    braking_grip: 1.86,
                    ..base.spec
                },
                ..base
            },
            Setup {
                spec: VehicleSpec {
                    brake_torque_nm: 2499.,
                    ..base.spec
                },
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
            spec: VehicleSpec {
                front_grip: 1.2,
                rear_grip: 1.2,
                drive: Drive::Awd,
                ..original.spec
            },
            ..original
        };
        assert_eq!(full.cost(), full.budget());
        full.validate_tune(&original).unwrap();
        let excess = Setup {
            spec: VehicleSpec {
                peak_power_kw: 250.,
                peak_torque_nm: 200.,
                ..full.spec
            },
            ..full
        };
        excess.validate().unwrap();
        assert!(excess.cost() > excess.budget());
        assert!(excess.validate_tune(&original).is_err());
    }
}
