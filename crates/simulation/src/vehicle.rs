use super::{Point, Tune, wrap};
use model::{Input, STEP};
use std::f32::consts::TAU;

const DT: f32 = STEP as f32;
pub(crate) const MASS: f32 = 1130.;
pub(crate) const YAW_INERTIA: f32 = 1450.;
const WHEELBASE: f32 = 2.52;
const HALF_TRACK: f32 = 0.75;
const FRONT_WEIGHT: f32 = 0.53;
const RADIUS: f32 = 0.31;
const GEARS: [f32; 5] = [3.05, 2.07, 1.52, 1.17, 0.94];
const FINAL_DRIVE: f32 = 4.10;
const G: f32 = 9.81;

// Fixed setup of the light RWD coupe, separate from the runtime Tune multipliers.
struct Tyre {
    friction: f32,
    cornering_stiffness: f32,
    post_peak_loss: f32,
}

struct Handling {
    front: Tyre,
    rear: Tyre,
    peak_torque_nm: f32,
    diff_nm_per_rad_s: f32,
    diff_limit_nm: f32,
    spin_stiffness_loss: f32,
    spin_sensitivity: f32,
    rolling_resistance_n: f32,
}

const COUPE: Handling = Handling {
    front: Tyre {
        friction: 1.12,
        cornering_stiffness: 10.2,
        post_peak_loss: 0.35,
    },
    rear: Tyre {
        friction: 1.21,
        cornering_stiffness: 11.4,
        post_peak_loss: 0.03,
    },
    peak_torque_nm: 267.,
    diff_nm_per_rad_s: 18.,
    diff_limit_nm: 320.,
    spin_stiffness_loss: 0.535,
    spin_sensitivity: 6.1,
    rolling_resistance_n: 240.,
};

#[derive(Clone, Copy, Default, Debug)]
pub struct Wheel {
    pub load: f32,
    /// Lateral slip angle in radians.
    pub slip: f32,
    pub compression: f32,
    pub omega: f32,
    /// Wheel phase, wrapped to ±π. Positive rotation rolls the car forward.
    pub angle_rad: f32,
    pub longitudinal_slip: f32,
    /// Tyre force on the chassis in its forward and right directions, in newtons.
    pub longitudinal_force: f32,
    pub lateral_force: f32,
    spring_speed: f32,
}

#[derive(Clone, Copy, Default, Debug)]
pub struct Car {
    pub x: f32,
    pub y: f32,
    pub z: f32,
    pub yaw: f32,
    pub pitch: f32,
    pub roll: f32,
    pub speed: f32,
    pub side_speed: f32,
    pub yaw_rate: f32,
    pub steering: f32,
    pub rpm: f32,
    pub distance: f32,
    pub gear: i8,
    /// FL, FR, RL, RR in the car frame.
    pub wheels: [Wheel; 4],
    pub forward_accel: f32,
    pub lateral_accel: f32,
    pub(crate) pitch_bias: f32,
    pub(crate) roll_bias: f32,
    shift_time: f32,
    reverse_hold: f32,
}

impl Car {
    pub const WHEEL_RADIUS: f32 = RADIUS;

    /// `[right, forward]` from the centre of mass in metres. FL, FR, RL, RR.
    pub fn wheel_offset(i: usize) -> [f32; 2] {
        let right = if i.is_multiple_of(2) {
            -HALF_TRACK
        } else {
            HALF_TRACK
        };
        let forward = WHEELBASE * (if i < 2 { 1. } else { 0. } - FRONT_WEIGHT);
        [right, forward]
    }

    /// Steering angle in radians, right positive.
    pub fn wheel_steer(&self, i: usize) -> f32 {
        if i < 2 { self.steering } else { 0. }
    }

    pub(crate) fn new(p: Point, speed: f32) -> Self {
        let mut car = Self {
            x: p.x,
            y: p.y,
            z: p.z,
            yaw: p.yaw,
            pitch: p.pitch,
            distance: p.distance,
            speed,
            gear: 1,
            ..Default::default()
        };
        for (i, w) in car.wheels.iter_mut().enumerate() {
            w.omega = speed / RADIUS;
            w.load = MASS * G * 0.5 * axle_weight(i < 2);
            w.compression = w.load / 34000.;
        }
        while car.gear < 5 && car.shaft_rpm() > 6900. {
            car.gear += 1;
        }
        car.rpm = car.shaft_rpm().max(900.);
        car
    }

    fn ratio(&self) -> f32 {
        if self.gear == -1 {
            3.50 * FINAL_DRIVE
        } else {
            GEARS[self.gear as usize - 1] * FINAL_DRIVE
        }
    }

    fn shaft_rpm(&self) -> f32 {
        (self.wheels[2].omega + self.wheels[3].omega).abs() * 0.5 * self.ratio() * 60. / TAU
    }

    // Signed drive and opposing engine drag at the rear axle, in Nm.
    fn axle_torques(&mut self, gas: f32, power: f32) -> (f32, f32) {
        let shaft = self.shaft_rpm();
        self.shift_time = (self.shift_time - DT).max(0.);
        if self.shift_time == 0. && self.gear > 0 {
            // Require road speed to confirm a shift. A spinning or locked axle
            // can cross the RPM thresholds without the car changing speed.
            let rolling = self.speed.abs() / RADIUS * self.ratio() * 60. / TAU;
            let next = if shaft.min(rolling * 1.10) > 7050. && self.gear < 5 {
                self.gear + 1
            } else if shaft.max(rolling * 0.9) < 3100. && self.gear > 1 {
                self.gear - 1
            } else {
                self.gear
            };
            if self.gear != next {
                self.gear = next;
                self.shift_time = 0.22;
            }
        }
        let target = self.shaft_rpm().max(900. + gas * 1700.);
        self.rpm += (target - self.rpm) * DT * 18.;
        let torque = COUPE.peak_torque_nm - 60. * ((self.rpm - 4900.) / 4000.).powi(2);
        let clutch = (1. - self.shift_time / 0.22).clamp(0., 1.);
        let limiter = ((7600. - self.rpm) / 450.).clamp(0., 1.);
        let ratio = clutch * self.ratio() * 0.91;
        let drive = gas * power.clamp(0.2, 2.5) * torque.max(0.) * limiter * ratio;
        // Fade drag over the first 20% of pedal travel. The clutch releases
        // progressively below 3 m/s so idle RPM cannot drive the car backwards.
        let lift = (1. - gas * 5.).max(0.);
        let engaged = (self.speed.abs() / 3.).min(1.);
        let drag = lift * engaged * (15. + 0.007 * self.rpm.min(7600.)) * ratio;
        (drive * f32::from(self.gear.signum()), drag)
    }

    pub(crate) fn steer_limit(&self, tune: Tune) -> f32 {
        (0.56 / (1. + 0.0105 * self.speed.powi(2)) + 0.010) * tune.steer_gain.clamp(0.5, 1.5)
    }

    // Brake to a stop before engaging reverse. In reverse, the accelerator
    // brakes until it is safe to re-engage first gear.
    fn automatic(&mut self, mut cmd: Input) -> Input {
        if self.gear > 0
            && cmd.brake > 0.2
            && cmd.gas < 0.05
            && self.speed.abs() < 0.3
            && self.side_speed.abs() < 0.3
        {
            self.reverse_hold += DT;
            if self.reverse_hold >= 0.55 {
                self.gear = -1;
                self.shift_time = 0.1;
            }
        } else {
            self.reverse_hold = 0.;
        }
        if self.gear == -1 {
            if cmd.gas > 0.05 && self.speed > -0.3 {
                self.gear = 1;
                self.shift_time = 0.1;
            } else {
                std::mem::swap(&mut cmd.gas, &mut cmd.brake);
                cmd.gas = cmd.gas.min(0.55) * ((12. + self.speed) / 2.).clamp(0., 1.);
            }
        }
        cmd
    }

    pub(crate) fn integrate(&mut self, cmd: Input, tune: Tune, road: Point) {
        let cmd = self.automatic(cmd);
        let desired = self.steer_limit(tune) * cmd.steer;
        // Unwind quickly even when the driver crosses centre in one tick.
        let rate = if desired.abs() < self.steering.abs() || self.steering * desired < 0. {
            12.
        } else {
            7.5
        };
        self.steering += (desired - self.steering) * rate * DT;
        let (torque, drag) = self.axle_torques(cmd.gas, tune.power);
        // Launch control caps torque while the clutch engages, leaving TCS
        // independent once the car has accelerated beyond walking speed.
        let launch = self.gear == 1 && self.speed.abs() < 7. && cmd.handbrake == 0.;
        let tire_tune = Tune {
            tcs: launch || tune.tcs,
            ..tune
        };
        let mut fx = 0.;
        let mut fy = 0.;
        let mut moment = 0.;
        let (s, c) = (self.yaw - road.yaw).sin_cos();
        let gravity = G * road.pitch.sin();
        // Viscous limited-slip differential. Transfer torque from the spinning
        // inside wheel to the loaded outside wheel with equal and opposite torques.
        let diff = ((self.wheels[3].omega - self.wheels[2].omega) * COUPE.diff_nm_per_rad_s)
            .clamp(-COUPE.diff_limit_nm, COUPE.diff_limit_nm);
        for (i, w) in self.wheels.iter_mut().enumerate() {
            let front = i < 2;
            let sign = if i.is_multiple_of(2) { -1. } else { 1. };
            let [across, along] = Self::wheel_offset(i);
            let share = axle_weight(front);
            let transfer = MASS * 0.48 * self.forward_accel / (2. * WHEELBASE);
            let lateral = MASS * 0.48 * share * self.lateral_accel / (2. * HALF_TRACK);
            let load =
                MASS * G * share * 0.5 + if front { -transfer } else { transfer } - sign * lateral;
            w.suspend(load.clamp(200., 6300.));
            let (sin, cos) = if front {
                self.steering.sin_cos()
            } else {
                (0., 1.)
            };
            let u = self.speed - self.yaw_rate * across;
            let v = self.side_speed + self.yaw_rate * along;
            let forward = u * cos + v * sin;
            let side = v * cos - u * sin;
            let drive = if front {
                0.
            } else {
                0.5 * torque - sign * diff
            };
            let brake = if front {
                cmd.brake * 1500.
            } else {
                cmd.brake * 1000. + drag * 0.5
            };
            let handbrake = if front { 0. } else { cmd.handbrake };
            let (traction, cornering) =
                w.forces((forward, side), drive, brake, handbrake, tire_tune, front);
            let f = traction * cos - cornering * sin;
            let l = traction * sin + cornering * cos;
            w.longitudinal_force = f;
            w.lateral_force = l;
            fx += f;
            fy += l;
            moment += along * l - across * f;
        }
        let w = self.wheels;
        self.pitch_bias =
            (w[2].compression + w[3].compression - w[0].compression - w[1].compression) * 0.5
                / WHEELBASE
                + 0.004;
        self.roll_bias =
            (w[1].compression + w[3].compression - w[0].compression - w[2].compression) * 0.25
                / HALF_TRACK;
        fx -= self.speed * self.speed.abs() * 0.44
            + (self.speed * 10.).clamp(-1., 1.) * COUPE.rolling_resistance_n;
        self.forward_accel = fx / MASS;
        self.lateral_accel = fy / MASS;
        let u = self.speed;
        let v = self.side_speed;
        self.speed += DT * (self.forward_accel - gravity * c + self.yaw_rate * v);
        self.side_speed += DT * (self.lateral_accel + gravity * s - self.yaw_rate * u);
        if tune.stability && u > 4. {
            let target = (u * self.steering.tan() / WHEELBASE).clamp(-10. / u, 10. / u);
            let limit = 0.7 * (1. - cmd.handbrake);
            moment += ((target - self.yaw_rate) * 2100. + v * 440.).clamp(-3100., 3100.) * limit;
        }
        self.yaw_rate = (self.yaw_rate + DT * moment / YAW_INERTIA).clamp(-4., 4.);
        self.yaw = wrap(self.yaw + self.yaw_rate * DT);
        // Stop cleanly when rolling resistance can hold the car. Steeper
        // grades still roll after the driver releases the brakes.
        let can_hold = gravity.abs() * MASS <= COUPE.rolling_resistance_n
            || cmd.brake > 0.2
            || cmd.handbrake > 0.2;
        if self.speed.hypot(self.side_speed) < 0.1 && cmd.gas == 0. && can_hold {
            self.speed = 0.;
            self.side_speed = 0.;
            self.yaw_rate = 0.;
            for wheel in &mut self.wheels {
                wheel.omega = 0.;
            }
        }
        let (sin, cos) = self.yaw.sin_cos();
        self.x += DT * (self.speed * sin + self.side_speed * cos);
        self.z += DT * (-self.speed * cos + self.side_speed * sin);
    }
}

fn axle_weight(front: bool) -> f32 {
    if front {
        FRONT_WEIGHT
    } else {
        1. - FRONT_WEIGHT
    }
}

impl Wheel {
    // Sprung quarter mass driven by longitudinal and lateral weight transfer.
    fn suspend(&mut self, target: f32) {
        let reaction = self.compression * 34000. + self.spring_speed * 3000.;
        self.spring_speed += DT * (target - reaction) / (MASS / 4.);
        self.compression = (self.compression + DT * self.spring_speed).clamp(0., 0.20);
        self.load = reaction.clamp(0., 6800.);
    }

    fn forces(
        &mut self,
        velocity: (f32, f32),
        drive: f32,
        brake: f32,
        handbrake: f32,
        tune: Tune,
        front: bool,
    ) -> (f32, f32) {
        let (forward, side) = velocity;
        let scale = forward.abs().max(4.);
        self.slip = side.atan2(scale);
        let tyre = if front { &COUPE.front } else { &COUPE.rear };
        let grip = self.load * tyre.friction * tune.grip.clamp(0.5, 1.8);
        let beyond = (self.slip.abs() - 0.16).max(0.);
        let falloff = 1. - tyre.post_peak_loss * (beyond * 3.).tanh();
        // A locked tyre drags against its travel direction. Blend according to
        // tread speed at the start of this tick, including when a brake has just
        // been released. Magnitudes work in reverse and exclude a spinning rim.
        // The same 4 m/s floor as slip suppresses false lock near a standstill.
        let deficit = (forward.abs() - self.omega.abs() * RADIUS) / scale;
        let t = ((deficit - 0.3) / 0.7).clamp(0., 1.);
        let lock = t * t * (3. - 2. * t);
        let lateral = |stiffness: f32| {
            -(self.slip * stiffness).tanh() * falloff * (1. - lock) - self.slip.sin() * lock
        };
        // Budget for 84% of free-rolling lateral demand before solving wheelspin.
        let side_demand = lateral(tyre.cornering_stiffness);
        let longitudinal = grip * (1. - (0.84 * side_demand).powi(2)).sqrt();
        let drive = if tune.tcs {
            drive.signum() * drive.abs().min(longitudinal * RADIUS * 0.87)
        } else {
            drive
        };
        let brake = if tune.abs {
            brake.min(longitudinal * RADIUS * 0.94)
        } else {
            brake
        };
        let mut force = 0.;
        // Angular dynamics are stiffer than chassis dynamics. Four substeps
        // resolve brake locking and spinning tyres without a low-speed flip.
        const SUB: f32 = DT / 4.;
        for _ in 0..4 {
            self.longitudinal_slip = (self.omega * RADIUS - forward) / scale;
            let f = longitudinal * (self.longitudinal_slip * 11.).tanh();
            force += f * 0.25;
            let omega = self.omega + (drive - f * RADIUS) * SUB / 1.65;
            let start = self.omega;
            self.omega =
                omega.signum() * (omega.abs() - (brake + handbrake * 2600.) * SUB / 1.65).max(0.);
            self.angle_rad += (start + self.omega) * 0.5 * SUB;
        }
        self.angle_rad = wrap(self.angle_rad);
        // Power slip softens lateral response progressively. Keep some
        // cornering stiffness at full spin and restore it as the tyre hooks up.
        // In reverse, driven slip and forward speed are both negative.
        let side_demand = if !front && forward * self.longitudinal_slip > 0. {
            let spin = (self.longitudinal_slip * COUPE.spin_sensitivity).tanh();
            let loss = COUPE.spin_stiffness_loss * spin.powi(2);
            lateral(tyre.cornering_stiffness * (1. - loss))
        } else {
            side_demand
        };
        let remaining = (grip * grip - force * force).max(0.).sqrt();
        (force, (grip * side_demand).clamp(-remaining, remaining))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn releasing_the_handbrake_does_not_instantly_restore_cornering() {
        let road = crate::Track::default().sample(720.);
        let mut car = Car::new(road, 17.);
        let entry = Input {
            steer: 0.45,
            handbrake: 1.,
            ..Input::default()
        };
        for _ in 0..66 {
            car.integrate(entry, Tune::default(), road);
        }
        let before = car.wheels[2];
        car.integrate(Input::default(), Tune::default(), road);
        let after = car.wheels[2];
        assert_eq!(before.omega, 0.);
        assert!(after.omega > 0. && after.longitudinal_slip < -0.9);
        assert!(
            (after.lateral_force - before.lateral_force).abs() < 300.,
            "Release Fy changed from {} to {} N",
            before.lateral_force,
            after.lateral_force
        );
    }

    #[test]
    fn reversing_or_creeping_does_not_make_a_wheel_drag_sideways_as_if_locked() {
        for (speed, tread_speed) in [(0.3, 0.), (-0.3, 0.), (-8., 10.), (8., -10.)] {
            let mut wheel = Wheel {
                load: 3000.,
                omega: tread_speed / RADIUS,
                ..Wheel::default()
            };
            let (_, lateral) = wheel.forces((speed, 1.), 0., 0., 0., Tune::default(), true);
            assert!(lateral < -2000.);
        }
    }

    #[test]
    fn service_brake_lock_reduces_cornering_in_either_direction() {
        for speed in [-17., 17.] {
            let brake = |abs| {
                let tune = Tune {
                    abs,
                    ..Tune::default()
                };
                let mut wheel = Wheel {
                    load: 3000.,
                    omega: speed / RADIUS,
                    ..Wheel::default()
                };
                for _ in 0..36 {
                    wheel.forces((speed, 2.5), 0., 1500., 0., tune, true);
                }
                let (_, lateral) = wheel.forces((speed, 2.5), 0., 1500., 0., tune, true);
                (wheel, lateral.abs())
            };
            let (locked, drag) = brake(false);
            let (rolling, cornering) = brake(true);
            assert_eq!(locked.omega, 0.);
            assert!(rolling.omega * RADIUS / speed > 0.7);
            assert!(drag < 0.35 * cornering);
        }
    }
}
