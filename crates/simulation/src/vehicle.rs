use super::{Point, Tune, wrap};
use model::{Input, STEP};
use std::f32::consts::TAU;

const DT: f32 = STEP as f32;
const MASS: f32 = 1130.;
const WHEELBASE: f32 = 2.52;
const HALF_TRACK: f32 = 0.75;
const FRONT_WEIGHT: f32 = 0.53;
const RADIUS: f32 = 0.31;
const GEARS: [f32; 5] = [3.05, 2.07, 1.52, 1.17, 0.94];
const FINAL_DRIVE: f32 = 4.10;
const G: f32 = 9.81;

#[derive(Clone, Copy, Default, Debug)]
pub struct Wheel {
    pub load: f32,
    /// Lateral slip angle in radians.
    pub slip: f32,
    pub compression: f32,
    pub omega: f32,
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

    fn drive_torque(&mut self, gas: f32, power: f32) -> f32 {
        let shaft = self.shaft_rpm();
        self.shift_time = (self.shift_time - DT).max(0.);
        if self.shift_time == 0. && self.gear > 0 {
            let next = if shaft > 7050. && self.gear < 5 {
                self.gear + 1
            } else if shaft < 3100. && self.gear > 1 {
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
        let torque = 206. - 55. * ((self.rpm - 4900.) / 4000.).powi(2);
        let clutch = (1. - self.shift_time / 0.22).clamp(0., 1.);
        let limiter = ((7600. - self.rpm) / 450.).clamp(0., 1.);
        gas * power.clamp(0.2, 2.5) * torque.max(0.) * limiter * clutch * self.ratio() * 0.91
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
        let torque = self.drive_torque(cmd.gas, tune.power) * f32::from(self.gear.signum());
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
        let diff = (self.wheels[3].omega - self.wheels[2].omega) * 4.;
        for (i, w) in self.wheels.iter_mut().enumerate() {
            let front = i < 2;
            let sign = if i % 2 == 0 { -1. } else { 1. };
            let across = HALF_TRACK * sign;
            let along = WHEELBASE * (if front { 1. } else { 0. } - FRONT_WEIGHT);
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
                0.5 * torque - sign * diff.clamp(-140., 140.)
            };
            let brake = cmd.brake * if front { 1500. } else { 1000. };
            let lock = if front { 0. } else { cmd.handbrake };
            let (traction, cornering) =
                w.forces((forward, side), drive, brake, lock, tire_tune, front);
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
        fx -= self.speed * self.speed.abs() * 0.44 + self.speed.clamp(-1., 1.) * 145.;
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
        self.yaw_rate = (self.yaw_rate + DT * moment / 1450.).clamp(-4., 4.);
        self.yaw = wrap(self.yaw + self.yaw_rate * DT);
        // Static brake at rest. Avoid forward creep or tiny brake-induced
        // reversals on the ramp while the driver holds a pedal.
        if self.speed.hypot(self.side_speed) < 0.1
            && cmd.gas < 0.05
            && (cmd.brake > 0.2 || cmd.handbrake > 0.2)
        {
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
        lock: f32,
        tune: Tune,
        front: bool,
    ) -> (f32, f32) {
        let (forward, side) = velocity;
        let scale = forward.abs().max(4.);
        self.slip = side.atan2(scale);
        // The front washes wide first. Rear tyres retain more lateral grip past the peak.
        let grip = self.load * (if front { 1.12 } else { 1.19 }) * tune.grip.clamp(0.5, 1.8);
        let stiffness = if front { 10.2 } else { 11.5 };
        let beyond = (self.slip.abs() - 0.16).max(0.);
        let falloff = 1. - (if front { 0.35 } else { 0.07 }) * (beyond * 3.).tanh();
        // A locked tyre drags against its travel direction instead of tracking the rim.
        let side_demand =
            -(self.slip * stiffness).tanh() * falloff * (1. - lock) - self.slip.sin() * lock;
        // Reserve 83% of the requested lateral force even during wheelspin.
        // After integrating torque, allocate the remaining friction circle to cornering.
        let longitudinal = grip * (1. - (0.83 * side_demand).powi(2)).sqrt();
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
            self.omega =
                omega.signum() * (omega.abs() - (brake + lock * 2600.) * SUB / 1.65).max(0.);
        }
        let remaining = (grip * grip - force * force).max(0.).sqrt();
        (force, (grip * side_demand).clamp(-remaining, remaining))
    }
}
