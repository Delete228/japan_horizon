use super::setup::GravelTyre;
use super::{Drive, Point, Setup, TorqueCurve, Tune, wrap};
use model::{Input, STEP};
use std::f32::consts::TAU;

const DT: f32 = STEP as f32;
#[cfg(test)]
pub(crate) const MASS: f32 = Setup::stock().mass_kg;
#[cfg(test)]
pub(crate) const YAW_INERTIA: f32 = Setup::stock().yaw_inertia_kg_m2;
const RADIUS: f32 = Setup::stock().wheel_radius_m;
const G: f32 = 9.81;

fn transition(value: f32, low: f32, high: f32) -> f32 {
    let t = ((value - low) / (high - low)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}

// Base tyre parameters. Axle grip and alignment come from the car setup.
struct Tyre {
    friction: f32,
    cornering_stiffness: f32,
    post_peak_loss: f32,
}

const FRONT: Tyre = Tyre {
    friction: 1.12,
    cornering_stiffness: 10.2,
    post_peak_loss: 0.35,
};
const REAR: Tyre = Tyre {
    friction: 1.21,
    cornering_stiffness: 11.4,
    post_peak_loss: 0.03,
};

struct Axle {
    gravel: GravelTyre,
    front: bool,
    fraction: f32,
    spring: f32,
    damping: f32,
    differential: f32,
    roll_force: f32,
    brake_bias: f32,
    grip: f32,
    cornering_grip: f32,
    radius: f32,
}

impl Axle {
    fn new(s: &Setup, front: bool, wheels: &[Wheel]) -> Self {
        let f = s.front_fraction();
        let fraction = if front { f } else { 1. - f };
        let lock = if front { s.front_diff } else { s.rear_diff };
        // Transfer equal and opposite torques to the two driven wheels.
        let limit = 640. * lock;
        let differential = if fraction > 0. {
            ((wheels[1].omega - wheels[0].omega) * (36. * lock)).clamp(-limit, limit)
        } else {
            0.
        };
        Self {
            gravel: GravelTyre::for_setup(s),
            front,
            fraction,
            differential,
            spring: if front { s.front_spring } else { s.rear_spring },
            damping: if front {
                s.front_damping
            } else {
                s.rear_damping
            },
            roll_force: s.anti_roll * (wheels[1].compression - wheels[0].compression),
            brake_bias: if front {
                s.brake_bias
            } else {
                1. - s.brake_bias
            },
            radius: s.wheel_radius_m,
            grip: if front { s.front_grip } else { s.rear_grip },
            cornering_grip: s.cornering_grip,
        }
    }
}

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

#[derive(Clone, Copy, Debug)]
struct Geometry {
    wheelbase: f32,
    half_track: f32,
    radius: f32,
    front_weight: f32,
    mass_to_inertia: f32,
}

impl Geometry {
    fn new(setup: &Setup) -> Self {
        Self {
            wheelbase: setup.wheelbase_m,
            half_track: setup.track_m * 0.5,
            radius: setup.wheel_radius_m,
            front_weight: setup.front_weight,
            mass_to_inertia: setup.mass_kg / setup.yaw_inertia_kg_m2,
        }
    }

    fn hub(&self, i: usize) -> [f32; 2] {
        let right = if i.is_multiple_of(2) {
            -self.half_track
        } else {
            self.half_track
        };
        let forward = self.wheelbase * (if i < 2 { 1. } else { 0. } - self.front_weight);
        [right, forward]
    }
}

impl Default for Geometry {
    fn default() -> Self {
        Self::new(&Setup::stock())
    }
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
    reverse_progress: f32,
    parking_hold: f32,
    launch_slip: f32,
    redline: f32,
    toe: f32,
    geometry: Geometry,
}

impl Car {
    pub const WHEEL_RADIUS: f32 = RADIUS;

    /// Stock wheel centres for the fixed body mesh.
    pub fn wheel_offset(i: usize) -> [f32; 2] {
        Geometry::default().hub(i)
    }

    /// Mounts for prebuilding the bodywork around a vehicle's wheel wells.
    pub fn setup_hub_offset(setup: &Setup, i: usize) -> [f32; 2] {
        Geometry::new(setup).hub(i)
    }

    /// `[right, forward]` from the centre of mass in metres.
    pub fn hub_offset(&self, i: usize) -> [f32; 2] {
        self.geometry.hub(i)
    }

    pub fn radius_m(&self) -> f32 {
        self.geometry.radius
    }

    pub(super) fn mass_to_inertia(&self) -> f32 {
        self.geometry.mass_to_inertia
    }

    /// Steering angle in radians, right positive.
    pub fn wheel_steer(&self, i: usize) -> f32 {
        let steering = if i < 2 { self.steering } else { 0. };
        steering
            + if i.is_multiple_of(2) {
                self.toe
            } else {
                -self.toe
            }
    }

    pub fn redline_rpm(&self) -> f32 {
        self.redline
    }

    /// A light pull on the lever must not abruptly bypass launch control.
    pub fn launch_active(&self, handbrake: f32) -> bool {
        self.gear == 1 && (self.speed.abs() < 7. || self.launch_slip > 0.) && handbrake < 1.
    }

    #[cfg(test)]
    pub(crate) fn new(p: Point, speed: f32) -> Self {
        Self::with_setup(p, speed, &Setup::stock())
    }

    pub(crate) fn with_setup(p: Point, speed: f32, setup: &Setup) -> Self {
        let mut car = Self {
            x: p.x,
            y: p.y,
            z: p.z,
            yaw: p.yaw,
            pitch: p.pitch,
            distance: p.distance,
            speed,
            gear: 1,
            geometry: Geometry::new(setup),
            redline: setup.redline_rpm,
            toe: setup.toe_deg.to_radians(),
            ..Default::default()
        };
        for (i, w) in car.wheels.iter_mut().enumerate() {
            w.omega = speed / setup.wheel_radius_m;
            w.load = setup.mass_kg * G * 0.5 * axle_weight(i < 2, setup);
            w.compression = w.load
                / if i < 2 {
                    setup.front_spring
                } else {
                    setup.rear_spring
                };
        }
        while car.gear < 5 && car.shaft_rpm(setup) > setup.shift_up_rpm - 150. {
            car.gear += 1;
        }
        car.rpm = car.shaft_rpm(setup).max(setup.idle_rpm);
        car
    }

    fn ratio(&self, setup: &Setup) -> f32 {
        let gear = if self.gear < 0 {
            3.5
        } else {
            setup.gears[self.gear as usize - 1]
        };
        gear * setup.final_drive
    }

    fn shaft_rpm(&self, setup: &Setup) -> f32 {
        let front = setup.front_fraction();
        let [fl, fr, rl, rr] = &self.wheels;
        let sum = front * (fl.omega + fr.omega) + (1. - front) * (rl.omega + rr.omega);
        sum.abs() * 0.5 * self.ratio(setup) * 60. / TAU
    }

    // Signed output torque and opposing drag at the final drive, in Nm.
    fn axle_torques(&mut self, gas: f32, power: f32, setup: &Setup) -> (f32, f32) {
        let shaft = self.shaft_rpm(setup);
        self.shift_time = (self.shift_time - DT).max(0.);
        if self.shift_time == 0. && self.gear > 0 {
            // Require road speed to confirm a shift. A spinning or locked axle
            // can cross the RPM thresholds without the car changing speed.
            let rolling = self.speed.abs() / setup.wheel_radius_m * self.ratio(setup) * 60. / TAU;
            let next = if shaft.min(rolling * 1.10) > setup.shift_up_rpm && self.gear < 5 {
                self.gear + 1
            } else if shaft.max(rolling * 0.9) < setup.shift_down_rpm && self.gear > 1 {
                self.gear - 1
            } else {
                self.gear
            };
            if self.gear != next {
                self.gear = next;
                self.shift_time = setup.shift_time_s;
                self.launch_slip = 0.;
            }
        }
        let launch = setup.idle_rpm + gas * (setup.launch_rpm - setup.idle_rpm);
        let target = self.shaft_rpm(setup).max(launch);
        // A high-stall launch builds RPM before transmitting torque. As
        // wheel speed catches the engine, converter multiplication fades.
        let stall = self.launch_slip * (1. - shaft / launch).max(0.);
        self.rpm += (target - self.rpm) * DT * (18. - 7. * stall);
        let curve = match setup.torque_curve {
            TorqueCurve::Plateau => {
                let deficit = (1. - self.rpm / (0.80 * self.redline)).abs();
                setup.peak_torque_nm * (1. - 0.90 * deficit.powi(3))
            }
            TorqueCurve::Peaked => {
                let speed = self.rpm * (7600. / self.redline);
                setup.peak_torque_nm - 60. * ((speed - 4900.) / 4000.).powi(2)
            }
        };
        let torque = curve.min(setup.peak_power_kw * 60000. / (self.rpm.max(1.) * TAU));
        let clutch = (1. - self.shift_time / setup.shift_time_s.max(DT)).clamp(0., 1.);
        let limiter = ((self.redline - self.rpm) / 450.).clamp(0., 1.);
        let ratio = clutch * self.ratio(setup) * 0.91;
        let engagement = 1. - self.launch_slip * (1. - transition(self.rpm / launch, 0.9, 1.));
        let drive = gas
            * power.clamp(0.2, 2.5)
            * torque.max(0.)
            * limiter
            * ratio
            * engagement
            * (1. + 0.18 * stall);
        // Fade drag over the first 20% of pedal travel. The clutch releases
        // progressively below 3 m/s so idle RPM cannot drive the car backwards.
        let lift = (1. - gas * 5.).max(0.);
        let engaged = (self.speed.abs() / 3.).min(1.);
        let rpm = self.rpm.min(self.redline);
        let loss = (setup.engine_drag_base_nm + setup.engine_drag_nm_per_rpm * rpm).max(0.);
        let drag = lift * engaged * loss * ratio * setup.engine_brake;
        (drive * f32::from(self.gear.signum()), drag)
    }

    // Steering travel in radians. Blend in the extra high-speed range between
    // 17 and 37 m/s. A sliding tyre already has slip angle, so adding more
    // lock in that direction would make it scrub instead of changing course.
    fn steering_range(&self, tune: Tune, setup: &Setup, authority: f32) -> f32 {
        let blend = transition(self.speed.abs(), 17., 37.);
        let base = (0.56 / (1. + 0.0105 * self.speed.powi(2)) + 0.010)
            * tune.steer_gain.clamp(0.5, 1.5)
            * setup.steering;
        let high = base * (1. + blend * (setup.high_speed_steering - 1.));
        base + (high - base) * authority
    }

    pub(crate) fn steer_limit(&self, tune: Tune, setup: &Setup) -> f32 {
        self.steering_range(tune, setup, 1.)
    }

    fn steer(&mut self, cmd: Input, tune: Tune, setup: &Setup) {
        let stick = cmd.steer * (1. + (1. - setup.steering_curve) * (1. - cmd.steer.abs()));
        let slip = self.side_speed.atan2(self.speed.max(6.));
        // At about four degrees of sideslip, halve the extra high-speed
        // travel and make half the countersteering range available.
        let aligned = 1. / (1. + (slip * 14.).powi(2));
        let limit = self.steering_range(tune, setup, aligned * (1. - cmd.handbrake));
        // Let the driver steer along a slide. No extra angle at centre, in
        // reverse or when steering further into the turn.
        let countersteering = stick * self.side_speed > 0. && self.speed > 0. && self.gear > 0;
        let extra = if countersteering {
            slip.abs() * setup.countersteer_gain * (1. - aligned) * (self.speed / 6.).min(1.)
        } else {
            0.
        };
        let full_lock = 0.57 * tune.steer_gain.clamp(0.5, 1.5) * setup.steering;
        let desired = (limit + extra).min(full_lock) * stick;
        // Unwind quickly even when the driver crosses centre in one tick.
        let crossing = self.steering * desired < 0.;
        let unwinding = desired.abs() < self.steering.abs() || crossing;
        let rate = if unwinding { 12. } else { 7.5 };
        let speed = ((self.speed - 17.) / 16.).clamp(0., 1.);
        let response =
            1. + (setup.steering_response - 1.) * (0.3 + speed * 0.7) * (1. - cmd.handbrake);
        let delta = (desired - self.steering) * rate * response * DT;
        let mut next = self.steering + delta;
        // Soften only the part of rack travel away from centre. On a
        // reversal the wheel can cross zero within this step. Return to
        // full response when the driver is catching a developed slide.
        if tune.smooth_steering && (!unwinding || crossing && next * desired > 0.) {
            let catch = if countersteering {
                transition(slip.abs(), 0.035, 0.10)
            } else {
                0.
            };
            let outward = if crossing { next } else { delta };
            next -= outward * 0.36 * (1. - catch);
        }
        self.steering = next;
    }

    // Brake to a stop before engaging reverse. In reverse, the accelerator
    // brakes until it is safe to re-engage first gear.
    fn automatic(&mut self, mut cmd: Input) -> Input {
        if self.gear > 0
            && cmd.brake > 0.2
            && cmd.gas < 0.05
            && cmd.handbrake < 0.05
            && self.speed.hypot(self.side_speed) < 0.1
            && self.yaw_rate.abs() < 0.3
        {
            // The brake also commands reverse. Give light pressure more
            // time to hold a stop. Integrate progress rather than comparing
            // elapsed time with a moving threshold as pressure changes.
            let pressure = transition(cmd.brake, 0.2, 0.6);
            let delay = 0.125 + (1. - pressure) * (0.55 - 0.125);
            self.reverse_progress += DT / delay;
            if self.reverse_progress >= 1. {
                self.reverse_progress = 0.;
                self.gear = -1;
                // The selection delay already covers clutch engagement.
                self.shift_time = 0.;
            }
        } else {
            self.reverse_progress = 0.;
        }
        if self.gear == -1 {
            if cmd.gas > 0.05 && self.speed > -0.1 {
                self.gear = 1;
                self.shift_time = 0.;
            } else {
                std::mem::swap(&mut cmd.gas, &mut cmd.brake);
                cmd.gas = cmd.gas.min(0.55) * ((12. + self.speed) / 2.).clamp(0., 1.);
            }
        }
        cmd
    }

    #[cfg(test)]
    pub(crate) fn integrate(&mut self, cmd: Input, tune: Tune, road: Point) {
        self.integrate_setup(cmd, tune, road, &Setup::stock());
    }

    #[cfg(test)]
    pub(crate) fn integrate_setup(&mut self, cmd: Input, tune: Tune, road: Point, setup: &Setup) {
        self.integrate_surface(cmd, tune, road, setup, [0.; 4]);
    }

    /// Loose surface coverage of each tyre in FL, FR, RL, RR order (0–1).
    pub(crate) fn integrate_surface(
        &mut self,
        cmd: Input,
        tune: Tune,
        road: Point,
        setup: &Setup,
        loose: [f32; 4],
    ) {
        let mass = setup.mass_kg;
        let mut cmd = self.automatic(cmd);
        // At parking speed, give the rear brake priority over all driven
        // wheels. Restore throttle over 350 ms so repeated button taps do
        // not relaunch the car. At speed the front axle can pull through.
        let speed = self.speed.hypot(self.side_speed);
        let parking = 1. - transition(speed, 8.5, 14.);
        self.parking_hold = (cmd.handbrake * parking).max(self.parking_hold - DT / 0.35);
        cmd.gas *= (1. - self.parking_hold).powi(2);
        // Arm only from rest. AWD needs straight wheels to launch. RWD
        // can spin the rear wheels without losing front steering grip.
        // Releasing the parking brake must not restart the stall phase.
        if self.gear != 1
            || cmd.handbrake > 0.
            || cmd.brake > 0.
            || tune.tcs
            || self.parking_hold > 0.
        {
            self.launch_slip = 0.;
        } else if self.launch_slip > 0. || (speed < 0.3 && setup.drive != Drive::Fwd) {
            let mut demand = transition(cmd.gas, 0.7, 1.);
            if setup.drive == Drive::Awd {
                demand *= 1. - transition(cmd.steer.abs(), 0.05, 0.4);
            }
            self.launch_slip = if speed < 0.3 {
                transition(setup.launch_rpm, 4500., 5000.) * demand
            } else {
                self.launch_slip.min(demand)
            };
        }
        self.steer(cmd, tune, setup);
        let (torque, drag) = self.axle_torques(cmd.gas, tune.power, setup);
        // Ordinary starts limit slip until walking speed. The high-stall
        // launch intentionally spins the wheels unless the driver uses TCS.
        let launch = self.launch_active(cmd.handbrake) && self.speed.abs() < 7.;
        // On a high-stall RWD car the driver can also break traction by
        // rolling onto the throttle after moving off, without rearming stall.
        let free_spin =
            self.launch_slip >= 0.5 || (setup.drive == Drive::Rwd && setup.launch_rpm >= 5000.);
        let launch_assist = launch && !free_spin && !tune.tcs;
        let mut fx = 0.;
        let mut fy = 0.;
        let mut moment = 0.;
        let (s, c) = (self.yaw - road.yaw).sin_cos();
        let gravity = G * road.pitch.sin();
        // Split total service torque over both wheels of each axle. Only
        // service pedal travel changes the braking side of the tyre ellipse.
        // Progressive hydraulic assist, with travel left for modulation.
        let pressure = cmd.brake * (1. + 0.55 * (1. - cmd.brake));
        let service = pressure * (0.5 * setup.brake_torque_nm);
        let braking_grip = 1. + pressure * (setup.braking_grip - 1.);
        let axles = [
            Axle::new(setup, true, &self.wheels[..2]),
            Axle::new(setup, false, &self.wheels[2..]),
        ];
        let [fl, fr, rl, rr] = &self.wheels;
        // A limited-slip centre coupling transfers equal and opposite
        // torque between axles to spin both pairs under load.
        let centre = if setup.drive == Drive::Awd {
            ((rl.omega + rr.omega - fl.omega - fr.omega) * 7.).clamp(-200., 200.) * self.launch_slip
        } else {
            0.
        };
        for (i, w) in self.wheels.iter_mut().enumerate() {
            let axle = &axles[i / 2];
            let front = axle.front;
            let sign = if i.is_multiple_of(2) { -1. } else { 1. };
            let [across, along] = self.geometry.hub(i);
            let share = axle_weight(front, setup);
            let drive_transfer = if front { centre } else { -centre };
            let transfer = mass * setup.cg_height_m * self.forward_accel / (2. * setup.wheelbase_m);
            let lateral = mass * setup.cg_height_m * share * self.lateral_accel / (setup.track_m);
            let load =
                mass * G * share * 0.5 + if front { -transfer } else { transfer } - sign * lateral;
            w.suspend(
                load.clamp(200., 6300. * (mass / Setup::stock().mass_kg)),
                axle,
                mass,
                sign,
            );
            let angle = if front { self.steering } else { 0. } - sign * self.toe;
            let (sin, cos) = angle.sin_cos();
            let u = self.speed - self.yaw_rate * across;
            let v = self.side_speed + self.yaw_rate * along;
            let forward = u * cos + v * sin;
            let side = v * cos - u * sin;
            let handbrake = if front { 0. } else { cmd.handbrake };
            // Decouple the driven rear axle progressively under handbrake.
            // The front axle of an AWD car can still pull it out of the slide.
            let coupled = 0.5 * axle.fraction * (1. - handbrake);
            let drive = torque * coupled - sign * axle.differential + drive_transfer;
            let brake = service * axle.brake_bias + drag * coupled;
            // Negative camber helps the loaded outside tyre in a turn. Excess
            // static camber reduces contact on straights. Caster adds camber
            // as the front wheels turn, relative to the standard 5° geometry.
            let caster = if front {
                (setup.caster_deg - 5.).to_radians() * sin
            } else {
                0.
            };
            let camber = setup.camber_deg.to_radians() + sign * caster;
            let loose = loose[i].clamp(0., 1.);
            let wheel = ContactPatch {
                axle,
                camber,
                sign,
                loose,
                launch_assist,
                pressure,
                braking_grip: braking_grip + loose * (1. - braking_grip),
            };
            let (traction, cornering) =
                w.forces((forward, side), drive, brake, handbrake, tune, wheel);
            let f = traction * cos - cornering * sin;
            let l = traction * sin + cornering * cos;
            w.longitudinal_force = f;
            w.lateral_force = l;
            fx += f;
            fy += l;
            moment += along * l - across * f;
        }
        let w = &self.wheels;
        self.pitch_bias =
            (w[2].compression + w[3].compression - w[0].compression - w[1].compression) * 0.5
                / setup.wheelbase_m
                + 0.004;
        self.roll_bias =
            (w[1].compression + w[3].compression - w[0].compression - w[2].compression) * 0.25
                / self.geometry.half_track;
        fx -= self.speed * self.speed.abs() * setup.drag
            + (self.speed * 10.).clamp(-1., 1.) * setup.rolling_n;
        self.forward_accel = fx / mass;
        self.lateral_accel = fy / mass;
        let u = self.speed;
        let v = self.side_speed;
        self.speed += DT * (self.forward_accel - gravity * c + self.yaw_rate * v);
        self.side_speed += DT * (self.lateral_accel + gravity * s - self.yaw_rate * u);
        if tune.stability && u > 4. {
            let target = (u * self.steering.tan() / setup.wheelbase_m).clamp(-10. / u, 10. / u);
            let limit = 0.7 * (1. - cmd.handbrake);
            moment += ((target - self.yaw_rate) * 2100. + v * 440.).clamp(-3100., 3100.) * limit;
        }
        self.yaw_rate = (self.yaw_rate + DT * moment / setup.yaw_inertia_kg_m2).clamp(-4., 4.);
        self.yaw = wrap(self.yaw + self.yaw_rate * DT);
        // Stop cleanly when rolling resistance can hold the car. Steeper
        // grades still roll after the driver releases the brakes.
        let can_hold =
            gravity.abs() * mass <= setup.rolling_n || cmd.brake > 0.2 || cmd.handbrake > 0.2;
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

struct ContactPatch<'a> {
    axle: &'a Axle,
    camber: f32,
    sign: f32,
    loose: f32,
    launch_assist: bool,
    pressure: f32,
    braking_grip: f32,
}

fn axle_weight(front: bool, setup: &Setup) -> f32 {
    if front {
        setup.front_weight
    } else {
        1. - setup.front_weight
    }
}

impl Wheel {
    // Sprung quarter mass driven by longitudinal and lateral weight transfer.
    fn suspend(&mut self, target: f32, axle: &Axle, mass: f32, sign: f32) {
        let reaction = self.compression * axle.spring
            + self.spring_speed * axle.damping
            + sign * axle.roll_force;
        self.spring_speed += DT * (target - reaction) / (mass / 4.);
        let travel = 0.20 * (mass / Setup::stock().mass_kg) * (34000. / axle.spring);
        self.compression = (self.compression + DT * self.spring_speed).clamp(0., travel);
        self.load = reaction.clamp(0., 6800. * (mass / Setup::stock().mass_kg));
    }

    fn forces(
        &mut self,
        velocity: (f32, f32),
        drive: f32,
        brake: f32,
        handbrake: f32,
        tune: Tune,
        patch: ContactPatch<'_>,
    ) -> (f32, f32) {
        let (forward, side) = velocity;
        let scale = forward.abs().max(4.);
        self.slip = side.atan2(scale);
        let tyre = if patch.axle.front { &FRONT } else { &REAR };
        let loose = patch.loose;
        let gravel = patch.axle.gravel;
        let churn = loose * (1. - gravel.bite);
        // Soft ground shears before it transmits the full tread load. A
        // slick needs much more slip to reach its lower peak than a lugged tyre.
        let stiffness = 1. - 0.12 * loose - 0.32 * churn;
        let cornering = tyre.cornering_stiffness * stiffness;
        let grip = self.load
            * (1. - loose * (1. - gravel.retention))
            * tyre.friction
            * tune.grip.clamp(0.5, 1.8)
            * patch.axle.grip
            * patch.camber.cos();
        let beyond = (self.slip.abs() - 0.16 - loose * 0.04).max(0.);
        let loss = tyre.post_peak_loss + churn * 0.12;
        let falloff = 1. - loss * (beyond * 3.).tanh();
        // A locked tyre drags against its travel direction. Blend according to
        // tread speed at the start of this tick, including when a brake has just
        // been released. Magnitudes work in reverse and exclude a spinning rim.
        // The same 4 m/s floor as slip suppresses false lock near a standstill.
        let deficit = (forward.abs() - self.omega.abs() * patch.axle.radius) / scale;
        // Blend back to static lateral support for a tyre nearly at rest.
        // Use the patch speed so a fast sideways slide still scrubs.
        let lock = if deficit > 0.3 {
            transition(deficit, 0.3, 1.) * transition(forward.hypot(side), 4., 12.)
        } else {
            0.
        };
        // Camber thrust points towards the leaning side of a rolling tyre.
        // Suppress the static bias at zero speed, especially with toe-in.
        let camber_slip = patch.sign * patch.camber * 0.14 * (forward.abs() / scale);
        let lateral = |stiffness: f32| {
            -((self.slip - camber_slip) * stiffness).tanh() * falloff * (1. - lock)
                - self.slip.sin() * lock
        };
        // A locked tyre slides along its velocity vector. Reserve its full
        // transverse component so longitudinal drag cannot consume it.
        let side_demand = lateral(cornering);
        // Reserve more lateral capacity as rear drive torque increases.
        // Fade the extra reserve out when the tyre locks.
        let rear_reserve = if !patch.axle.front && drive * forward > 0. {
            let demand = drive.abs() / (patch.axle.radius * grip).max(1.);
            (patch.axle.cornering_grip - 1.).clamp(0., 0.16) * 0.5 * demand.min(1.)
        } else {
            0.
        };
        let reserve = 0.84 + 0.16 * lock + rear_reserve * (1. - lock);
        let longitudinal = grip * (1. - (reserve * side_demand).powi(2)).max(0.).sqrt();
        let drive = if tune.tcs || patch.launch_assist {
            let limit = drive.signum() * drive.abs().min(longitudinal * patch.axle.radius * 0.87);
            // A slick can overwhelm the normal launch limiter on gravel.
            // Explicit traction control still caps the entire excess.
            if tune.tcs {
                limit
            } else {
                limit + churn * (drive - limit)
            }
        } else {
            drive
        };
        let brake = if tune.abs {
            // Reserve more room for cornering on the steered axle during trail braking.
            let target = if patch.axle.front {
                0.97 - 0.15 * transition(self.slip.abs(), 0.012, 0.115)
            } else {
                0.97
            };
            // Loose ground would otherwise saturate ABS at low pedal travel.
            let target = target * (1. - loose * 0.45 * (1. - patch.pressure));
            brake.min(longitudinal * patch.braking_grip * patch.axle.radius * target)
        } else {
            brake
        };
        let mut force = 0.;
        // Angular dynamics are stiffer than chassis dynamics. Four substeps
        // resolve brake locking and spinning tyres without a low-speed flip.
        const SUB: f32 = DT / 4.;
        for _ in 0..4 {
            self.longitudinal_slip = (self.omega * patch.axle.radius - forward) / scale;
            // Only expand the axis opposing travel, including in reverse.
            // Preserve the small-slip slope when changing its peak force.
            let axis = if forward * self.longitudinal_slip < 0. {
                patch.braking_grip
            } else {
                1.
            };
            // A tyre spinning through gravel excavates the contact patch.
            // Locked tyres meet the same loss when sliding over loose stones.
            let shear = if loose > 0. {
                1. - (0.06 * loose + 0.21 * churn)
                    * transition(self.longitudinal_slip.abs(), 0.38, 1.)
            } else {
                1.
            };
            let f = longitudinal
                * axis
                * (self.longitudinal_slip * 11. * stiffness / axis).tanh()
                * shear;
            force += f * 0.25;
            let omega = self.omega + (drive - f * patch.axle.radius) * SUB / 1.65;
            let start = self.omega;
            self.omega =
                omega.signum() * (omega.abs() - (brake + handbrake * 2600.) * SUB / 1.65).max(0.);
            self.angle_rad += (start + self.omega) * 0.5 * SUB;
        }
        self.angle_rad = wrap(self.angle_rad);
        // Power slip softens lateral response progressively. Keep some
        // cornering stiffness at full spin and restore it as the tyre hooks up.
        // In reverse, driven slip and forward speed are both negative.
        let side_demand = if patch.axle.fraction > 0. && forward * self.longitudinal_slip > 0. {
            let spin = (self.longitudinal_slip * 6.1).tanh();
            let loss = (0.535 + 0.18 * churn) * spin.powi(2);
            lateral(cornering * (1. - loss))
        } else {
            side_demand
        };
        // Project the signed longitudinal force back onto the base circle.
        // Lateral capacity at zero longitudinal force stays unchanged.
        let used = if forward * force < 0. {
            force / patch.braking_grip
        } else {
            force
        };
        let remaining = (grip * grip - used * used).max(0.).sqrt();
        let lateral = (grip * side_demand).clamp(-remaining, remaining);
        // Displacing stones consumes energy even while coasting. Resolve
        // this drag per contact so a shoulder can pull on just one side.
        let rolling = self.load * 0.035 * loose * forward.clamp(-1., 1.);
        let cornering_grip = patch.axle.cornering_grip;
        (
            force - rolling,
            lateral * (cornering_grip + loose * (1. - cornering_grip)),
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn stock_front(axle: &Axle) -> ContactPatch<'_> {
        ContactPatch {
            axle,
            camber: 0.,
            sign: -1.,
            loose: 0.,
            launch_assist: false,
            pressure: 0.,
            braking_grip: 1.,
        }
    }

    #[test]
    fn spinning_a_slick_on_gravel_sheds_thrust_and_tcs_prevents_digging_in() {
        let setup = Setup::supercar();
        let axle = Axle::new(&setup, true, &[Wheel::default(); 2]);
        let thrust = |loose, slip: f32| {
            let mut wheel = Wheel {
                load: 3000.,
                omega: 20. * (1. + slip) / axle.radius,
                ..Wheel::default()
            };
            let contact = ContactPatch {
                loose,
                ..stock_front(&axle)
            };
            wheel
                .forces((20., 0.), 0., 0., 0., Tune::default(), contact)
                .0
        };
        assert!(thrust(0., 1.5) > thrust(0., 0.36));
        assert!(thrust(1., 1.5) < 0.82 * thrust(1., 0.36));

        let road = crate::Track::default().sample(720.);
        let launch = |tcs| {
            let mut car = Car::with_setup(road, 0., &setup);
            let gas = Input {
                gas: 1.,
                ..Input::default()
            };
            for _ in 0..120 {
                car.integrate_surface(
                    gas,
                    Tune {
                        tcs,
                        ..Tune::default()
                    },
                    road,
                    &setup,
                    [1.; 4],
                );
            }
            car.wheels[2].longitudinal_slip
        };
        assert!(launch(false) > 1. && launch(true) < 0.3);
    }

    #[test]
    fn slow_locked_wheel_resists_sideways_creep_in_both_directions() {
        let mut wheel = Wheel {
            load: 3000.,
            ..Wheel::default()
        };
        let axle = Axle::new(&Setup::stock(), false, &[wheel; 2]);
        for forward in [-5., 5.] {
            let (drag, lateral) = wheel.forces(
                (forward, 0.5),
                0.,
                0.,
                1.,
                Tune::default(),
                ContactPatch {
                    axle: &axle,
                    camber: 0.,
                    sign: 1.,
                    loose: 0.,
                    launch_assist: false,
                    pressure: 0.,
                    braking_grip: 1.,
                },
            );
            assert_eq!(wheel.omega, 0.);
            assert!(drag * forward < 0. && lateral < -1500.);
            assert!(drag.hypot(lateral) <= wheel.load * REAR.friction + 0.01);
        }
    }

    #[test]
    fn locked_tire_resists_both_components_of_a_diagonal_slide() {
        let mut wheel = Wheel {
            load: 3000.,
            ..Wheel::default()
        };
        let axle = Axle::new(&Setup::stock(), false, &[wheel; 2]);
        let grip = wheel.load * REAR.friction;
        for speed in [-12., 12.] {
            let (fx, fy) = wheel.forces(
                (speed, 9.),
                0.,
                0.,
                1.,
                Tune::default(),
                ContactPatch {
                    axle: &axle,
                    camber: 0.,
                    sign: 1.,
                    loose: 0.,
                    launch_assist: false,
                    pressure: 0.,
                    braking_grip: 1.,
                },
            );
            assert_eq!(wheel.omega, 0.);
            // The opposing vector has the same 4:3 ratio as the velocity.
            assert!((fx / grip + 0.8 * speed.signum()).abs() < 0.001);
            assert!((fy / grip + 0.6).abs() < 0.001);
        }
    }

    #[test]
    fn brake_axis_only_changes_opposing_force_and_keeps_the_ellipse_bounded() {
        let wheel = Wheel {
            load: 3000.,
            ..Wheel::default()
        };
        let axle = Axle::new(&Setup::stock(), true, &[wheel; 2]);
        for speed in [-20., 20.] {
            let forces = |spin, braking_grip| {
                let mut tire = Wheel {
                    omega: speed * spin / RADIUS,
                    ..wheel
                };
                let patch = ContactPatch {
                    braking_grip,
                    ..stock_front(&axle)
                };
                tire.forces((speed, 3.), 0., 100., 0., Tune::default(), patch)
            };
            // Pressing the brake during wheelspin cannot grant extra traction.
            assert_eq!(forces(1.5, 1.), forces(1.5, 1.3));
            let (fx, fy) = forces(0.75, 1.3);
            assert!(fx * speed < 0. && fx.abs() > forces(0.75, 1.).0.abs());
            assert!((fx / 1.3).hypot(fy) <= wheel.load * FRONT.friction + 0.01);
        }
    }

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
            let axle = Axle::new(&Setup::stock(), true, &[wheel; 2]);
            let (_, lateral) =
                wheel.forces((speed, 1.), 0., 0., 0., Tune::default(), stock_front(&axle));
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
                let axle = Axle::new(&Setup::stock(), true, &[wheel; 2]);
                for _ in 0..36 {
                    wheel.forces((speed, 2.5), 0., 1500., 0., tune, stock_front(&axle));
                }
                let axle = Axle::new(&Setup::stock(), true, &[wheel; 2]);
                let (_, lateral) =
                    wheel.forces((speed, 2.5), 0., 1500., 0., tune, stock_front(&axle));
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

#[cfg(test)]
mod setup_tests {
    use super::*;
    use crate::Track;

    #[test]
    fn supercar_finishes_the_standing_mile_in_fifth() {
        let mut sim = crate::Simulation::with_setup(Setup::supercar()).unwrap();
        sim.travel(crate::RoadKind::Mile, 0.);
        for _ in 0..(24 * 120) {
            sim.tick(Input {
                gas: 1.,
                ..Default::default()
            });
            if sim.car.x <= -1919. {
                break;
            }
        }
        assert!(sim.car.x <= -1919. && sim.contacts == 0);
        assert_eq!(sim.car.gear, 5);
        assert!((350.0..360.).contains(&(sim.car.speed * 3.6)));
    }

    #[test]
    fn smooth_steering_softens_short_pulses_and_the_opposite_lock() {
        let road = Track::default().sample(720.);
        for setup in [Setup::b600(), Setup::drift()] {
            for speed in [17., 30.] {
                for sign in [-1., 1.] {
                    let mut direct = Car::with_setup(road, speed, &setup);
                    let mut smooth = direct;
                    for steer in [sign, -sign] {
                        let cmd = Input {
                            steer,
                            gas: 0.45,
                            ..Input::default()
                        };
                        // Each direction is held for 100 ms at 120 Hz.
                        for _ in 0..12 {
                            direct.integrate_setup(cmd, Tune::default(), road, &setup);
                            smooth.integrate_setup(
                                cmd,
                                Tune {
                                    smooth_steering: true,
                                    ..Tune::default()
                                },
                                road,
                                &setup,
                            );
                        }
                        assert!(direct.steering * steer > 0.);
                        assert!((0.69..0.82).contains(&(smooth.steering / direct.steering)));
                    }
                }
            }
        }
    }

    #[test]
    fn smooth_steering_preserves_lock_release_and_slide_recovery() {
        let road = Track::default().sample(720.);
        let direct = Tune::default();
        assert!(!direct.smooth_steering);
        let smooth = Tune {
            smooth_steering: true,
            ..direct
        };
        for setup in [Setup::b600(), Setup::drift()] {
            let mut car = Car::with_setup(road, 25., &setup);
            // Isolate the rack from changing vehicle speed and tyre slip.
            for _ in 0..360 {
                car.steer(
                    Input {
                        steer: 1.,
                        ..Input::default()
                    },
                    smooth,
                    &setup,
                );
            }
            assert!((car.steering - car.steer_limit(direct, &setup)).abs() < 1e-5);
            car.side_speed = -5.;
            for steer in [0., -1.] {
                let cmd = Input {
                    steer,
                    ..Input::default()
                };
                let (mut a, mut b) = (car, car);
                for _ in 0..24 {
                    a.steer(cmd, direct, &setup);
                    b.steer(cmd, smooth, &setup);
                    assert_eq!(a.steering, b.steering);
                }
                if steer < 0. {
                    assert!(a.steering < 0.);
                }
            }
        }
    }

    #[test]
    fn firm_braking_selects_reverse_shortly_after_stopping_then_gas_reengages_drive() {
        let road = Track::default().sample(720.);
        let brake = Input {
            brake: 1.,
            ..Input::default()
        };
        let gas = Input {
            gas: 1.,
            ..Input::default()
        };
        for setup in [
            Setup::stock(),
            Setup::b600(),
            Setup::supercar(),
            Setup::suv(),
            Setup::drift(),
        ] {
            let mut car = Car::with_setup(road, 100. / 3.6, &setup);
            let step =
                |car: &mut Car, input| car.integrate_setup(input, Tune::default(), road, &setup);
            // Allow normal downshifts, but never start reversing in motion.
            for _ in 0..720 {
                step(&mut car, brake);
                assert!(car.gear > 0);
                if car.speed == 0. {
                    break;
                }
            }
            assert_eq!(car.speed, 0.);
            for tick in 1..=24 {
                step(&mut car, brake);
                if tick <= 12 {
                    assert!(car.gear > 0 && car.speed == 0.);
                } else if tick >= 18 {
                    assert!(car.gear == -1 && car.speed < 0.);
                }
            }
            assert!(car.speed < -1. / 3.6);
            for _ in 0..90 {
                step(&mut car, brake);
            }
            assert!(car.speed < -2.);
            for _ in 0..150 {
                step(&mut car, gas);
                if car.speed < -0.3 {
                    assert_eq!(car.gear, -1);
                }
            }
            assert!(car.gear == 1 && car.speed > 1.);
        }
    }

    #[test]
    fn reverse_requires_uninterrupted_braking_without_sliding_or_parking() {
        let road = Track::default().sample(720.);
        let setup = Setup::b600();
        let brake = Input {
            brake: 1.,
            ..Input::default()
        };
        let mut car = Car::with_setup(road, 0., &setup);
        for (input, lateral, yaw) in [
            (Input::default(), 0., 0.),
            (Input { gas: 0.08, ..brake }, 0., 0.),
            (
                Input {
                    handbrake: 1.,
                    ..brake
                },
                0.,
                0.,
            ),
            (brake, -3., 0.),
            (brake, 0., 1.),
        ] {
            // Isolate the selector from the vehicle settling after a skid.
            for _ in 0..12 {
                car.automatic(brake);
            }
            assert_eq!(car.gear, 1);
            car.side_speed = lateral;
            car.yaw_rate = yaw;
            for _ in 0..90 {
                car.automatic(input);
            }
            assert_eq!(car.gear, 1);
            car.side_speed = 0.;
            car.yaw_rate = 0.;
        }
        for _ in 0..15 {
            car.automatic(brake);
        }
        assert_eq!(car.gear, -1);
        car.automatic(Input::default());
        assert_eq!(car.gear, -1);
        let creep = Input {
            gas: 0.08,
            ..Input::default()
        };
        for _ in 0..24 {
            car.integrate_setup(creep, Tune::default(), road, &setup);
            assert!(car.forward_accel.abs() < 1.);
        }
        assert!(car.gear == 1 && car.speed > 0.);
    }

    fn run(s: Setup, speed: f32, input: Input, ticks: usize) -> Car {
        let road = Track::default().sample(720.);
        let mut c = Car::with_setup(road, speed, &s);
        for _ in 0..ticks {
            c.integrate_setup(input, Tune::default(), road, &s);
        }
        c
    }

    #[test]
    fn partial_steer_turns_the_trajectory_at_speed_and_full_lock_stays_controllable() {
        let setup = Setup::b600();
        for speed in [90., 120., 180.] {
            let speed = speed / 3.6;
            for steer in [-1., -0.5, 0.5, 1.] {
                let input = Input {
                    steer,
                    gas: 0.25,
                    ..Input::default()
                };
                let c = run(setup, speed, input, 120);
                // Actual course includes sideslip. Spinning the body in place
                // must not satisfy this turn-in check.
                let initial = Track::default().sample(720.).yaw;
                let course = wrap(c.yaw - initial + c.side_speed.atan2(c.speed));
                assert!(course * steer.signum() * speed > 5.);
                assert!(c.lateral_accel * steer.signum() > 7.);
                let end = run(setup, speed, input, 240);
                assert!(end.side_speed.atan2(end.speed).abs() < 0.15);
                assert!(end.lateral_accel * steer.signum() > 6.);
            }
        }
    }

    #[test]
    fn countersteering_needs_driver_input_and_forward_motion() {
        let setup = Setup::b600();
        let plain = Setup {
            countersteer_gain: 0.,
            ..setup
        };
        let wheel = |speed, steer, setup: Setup| {
            let mut c = run(setup, speed, Input::default(), 0);
            c.side_speed = 9.;
            c.steer(
                Input {
                    steer,
                    ..Input::default()
                },
                Tune::default(),
                &setup,
            );
            c.steering
        };
        assert_eq!(wheel(30., 0., setup), 0.);
        assert_eq!(wheel(30., -0.5, setup), wheel(30., -0.5, plain));
        assert!(wheel(30., 0.5, setup) > wheel(30., 0.5, plain));
        for speed in [-10., 0.] {
            assert_eq!(wheel(speed, 0.5, setup), wheel(speed, 0.5, plain));
        }
    }

    #[test]
    fn extreme_steering_and_load_keep_contact_forces_finite() {
        let setup = Setup {
            cornering_grip: 1.35,
            steering: 1.5,
            steering_response: 1.8,
            countersteer_gain: 2.,
            high_speed_steering: 3.,
            ..Setup::b600()
        };
        let road = Track::default().sample(720.);
        let tune = Tune {
            steer_gain: 1.5,
            grip: 1.5,
            ..Tune::default()
        };
        for steer in [-1., 1.] {
            let mut c = Car::with_setup(road, 40., &setup);
            c.side_speed = 35. * steer;
            let input = Input {
                steer,
                gas: 1.,
                brake: 0.,
                handbrake: 1.,
            };
            for _ in 0..240 {
                c.integrate_setup(input, tune, road, &setup);
                assert!(c.steering.abs() < 1.3 && c.yaw_rate.is_finite());
                for w in &c.wheels {
                    assert!(w.longitudinal_force.is_finite() && w.lateral_force.is_finite());
                }
            }
        }
    }

    #[test]
    fn low_speed_handbrake_stops_even_with_throttle_and_repeated_taps() {
        let s = Setup::b600();
        let road = Track::default().sample(720.);
        for (kmh, turn_limit) in [(5., 10.), (19., 70.), (30., 125.)] {
            for direction in [-1., 1.] {
                for ramp in [false, true] {
                    // Continuous hold and alternating 50/100/200 ms pulses.
                    for period in [0, 6, 12, 24] {
                        let mut car = Car::with_setup(road, kmh / 3.6, &s);
                        let mut turn = 0.;
                        for tick in 0..360 {
                            let held = period == 0 || tick / period % 2 == 0;
                            let input = Input {
                                gas: 1.,
                                brake: 0.,
                                handbrake: if held { 1. } else { 0. },
                                steer: direction
                                    * if ramp {
                                        (tick as f32 / 30.).min(1.)
                                    } else {
                                        1.
                                    },
                            };
                            car.integrate_setup(input, Tune::default(), road, &s);
                            turn += car.yaw_rate.abs().to_degrees() * DT;
                        }
                        let speed = car.speed.hypot(car.side_speed);
                        assert!(
                            turn < turn_limit && speed < 0.6,
                            "{kmh} km/h, period {period}, turn {turn}, speed {speed}"
                        );
                        if period == 0 {
                            assert_eq!(speed, 0.);
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn high_stall_rwd_spins_only_the_rear_axle_even_with_gradual_throttle() {
        let s = Setup::drift();
        let road = Track::default().sample(720.);
        let gas = Input {
            gas: 1.,
            ..Default::default()
        };
        let stall = run(s, 0., gas, 24);
        assert!(stall.speed < 0.4 && (4200.0..5000.).contains(&stall.rpm));
        for ramp in [1., 30.] {
            for tcs in [false, true] {
                let mut car = Car::with_setup(road, 0., &s);
                for tick in 1..=90 {
                    car.integrate_setup(
                        Input {
                            gas: (tick as f32 / ramp).min(1.),
                            ..gas
                        },
                        Tune {
                            tcs,
                            ..Default::default()
                        },
                        road,
                        &s,
                    );
                }
                assert!(car.speed > 2. && car.speed < 7.);
                assert!(
                    car.wheels[..2]
                        .iter()
                        .all(|w| (w.omega * s.wheel_radius_m - car.speed).abs() < 0.15)
                );
                if tcs {
                    assert!(
                        car.wheels[2..]
                            .iter()
                            .all(|w| w.longitudinal_slip.abs() < 0.2)
                    );
                } else {
                    assert!(car.rpm > 6500. && car.rpm < 8000.);
                    assert!(car.wheels[2..].iter().all(|w| w.longitudinal_slip > 1.));
                }
            }
        }
    }

    #[test]
    fn drift_throttle_can_hold_a_long_slide_or_regain_traction() {
        let s = Setup::drift();
        let road = Track::default().sample(720.);
        for sign in [-1., 1.] {
            let mut car = Car::with_setup(road, 17., &s);
            let step = |car: &mut Car, gas, steer| {
                car.integrate_setup(
                    Input {
                        gas,
                        steer,
                        ..Default::default()
                    },
                    Tune::default(),
                    road,
                    &s,
                );
            };
            for t in 0..240 {
                step(&mut car, if t < 60 { 0.1 } else { 1. }, sign * 0.4);
            }
            let mut recover = car;
            let slip = |car: &Car| -sign * car.side_speed.atan2(car.speed).to_degrees();
            for t in 0..360 {
                step(&mut car, 0.5, -sign * 0.4);
                assert!((12.0..40.).contains(&slip(&car)));
                if t < 180 {
                    step(&mut recover, 0.3, -sign * 0.4);
                }
            }
            assert!(slip(&recover).abs() < 5.);
        }
    }

    #[test]
    fn awd_launch_builds_engine_speed_before_all_four_wheels_spin() {
        let s = Setup::b600();
        let gas = Input {
            gas: 1.,
            ..Default::default()
        };
        let stall = run(s, 0., gas, 24);
        assert!(stall.speed < 0.4 && (4300.0..5000.).contains(&stall.rpm));
        let middle = run(s, 0., gas, 144);
        assert!((5900.0..7000.).contains(&middle.rpm));
        assert!((29.0..36.).contains(&(middle.speed * 3.6)));
        for wheel in middle.wheels {
            assert!(wheel.omega * s.wheel_radius_m > middle.speed * 2.);
        }
        let mut fast = run(s, 0., gas, 240);
        assert!((8100.0..8900.).contains(&fast.rpm));
        assert!((fast.shaft_rpm(&s) - fast.rpm).abs() < 150.);
        let road = Track::default().sample(720.);
        fast.integrate_setup(
            Input {
                handbrake: 1.,
                ..gas
            },
            Tune::default(),
            road,
            &s,
        );
        assert_eq!(fast.launch_slip, 0.);
        fast.integrate_setup(gas, Tune::default(), road, &s);
        assert_eq!(fast.launch_slip, 0.);
        assert_eq!(run(Setup::suv(), 0., gas, 60).launch_slip, 0.);
    }

    #[test]
    fn parking_hold_releases_progressively_and_never_cuts_power_at_speed() {
        let s = Setup::b600();
        let road = Track::default().sample(720.);
        let gas = Input {
            gas: 1.,
            ..Input::default()
        };
        let held = Input {
            handbrake: 1.,
            ..gas
        };
        let mut car = run(s, 0., held, 60);
        assert_eq!(car.speed, 0.);
        assert!(!car.launch_active(1.) && car.launch_active(0.5));
        car.integrate_setup(gas, Tune::default(), road, &s);
        assert!(car.parking_hold > 0.9 && car.speed < 0.01);
        for _ in 0..120 {
            car.integrate_setup(gas, Tune::default(), road, &s);
        }
        assert_eq!(car.parking_hold, 0.);
        assert!(car.speed > 4.);

        let fast = run(s, 60. / 3.6, held, 24);
        assert_eq!(fast.parking_hold, 0.);
        assert!(fast.wheels[..2].iter().all(|w| w.longitudinal_force > 100.));
        assert!(fast.wheels[2..].iter().all(|w| w.omega == 0.));
    }

    #[test]
    fn awd_handbrake_locks_only_the_rear_and_countersteering_catches_the_slide() {
        let setup = Setup::b600();
        let road = Track::default().sample(720.);
        for gas in [0., 1.] {
            let input = Input {
                gas,
                steer: 0.45,
                handbrake: 1.,
                brake: 0.,
            };
            let slip = |c: &Car| c.side_speed.atan2(c.speed).abs().to_degrees();
            let short = run(setup, 17., input, 44);
            let mut slide = run(setup, 17., input, 66);
            assert!(slip(&slide) > slip(&short) + 3.);
            assert!(slide.wheels[..2].iter().all(|w| w.omega > 0.));
            assert!(slide.wheels[2..].iter().all(|w| w.omega == 0.));
            let exit = Input {
                gas: 0.4,
                steer: -0.35,
                ..Input::default()
            };
            for _ in 0..120 {
                slide.integrate_setup(exit, Tune::default(), road, &setup);
            }
            assert!(slide.wheels.iter().all(|w| w.omega > 0.));
            assert!(slip(&slide) < 5.);
        }
    }

    #[test]
    fn b600_abs_tracks_straight_line_braking_down_to_walking_speed() {
        let setup = Setup::b600();
        let road = Track::default().sample(720.);
        let mut car = Car::with_setup(road, 69., &setup);
        let input = Input {
            brake: 1.,
            ..Input::default()
        };
        // Sustained full-pedal targets on level ground in m/s and m/s².
        let mut bands = [(50., 13.0), (25., 12.), (12.5, 11.8)]
            .into_iter()
            .peekable();
        for _ in 0..840 {
            let initial = car.speed;
            car.integrate_setup(input, Tune::default(), road, &setup);
            assert!(car.speed <= initial && car.yaw_rate.abs() < 0.001);
            if let Some(&(speed, target)) = bands.peek()
                && car.speed <= speed
            {
                assert!((car.forward_accel + target).abs() < 0.7);
                assert!(car.wheels.iter().all(|w| w.omega > 0.));
                bands.next();
            }
            if car.speed == 0. {
                break;
            }
        }
        assert_eq!(bands.len(), 0);
        assert_eq!(car.speed, 0.);
    }

    #[test]
    fn pedal_modulates_torque_and_retains_steering_while_braking() {
        let s = Setup::b600();
        let brake = |setup, brake, steer| {
            run(
                setup,
                25.,
                Input {
                    brake,
                    steer,
                    ..Input::default()
                },
                60,
            )
        };
        let speeds = [0., 0.2, 0.5, 0.8, 1.].map(|pedal| brake(s, pedal, 0.).speed);
        assert!(
            speeds.windows(2).all(|pair| pair[0] > pair[1] + 0.1),
            "{speeds:?}"
        );
        let weak = Setup {
            brake_torque_nm: 2500.,
            ..s
        };
        assert!(brake(weak, 0.5, 0.).speed > speeds[2] + 0.5);
        let baseline = Setup {
            braking_grip: 1.,
            ..s
        };
        assert!(brake(baseline, 1., 0.).speed > speeds[4] + 0.5);
        for steer in [-0.5, 0.5] {
            let car = brake(s, 0.7, steer);
            assert!(car.speed < speeds[1] && car.yaw_rate * steer > 0.01);
        }
    }

    #[test]
    fn brake_upgrade_cannot_boost_drive_coasting_or_handbrake() {
        let setup = Setup::b600();
        let upgraded = Setup {
            brake_torque_nm: 6500.,
            braking_grip: 1.3,
            ..setup
        };
        for (gas, handbrake) in [(1., 0.), (0., 0.), (0., 1.)] {
            let input = Input {
                gas,
                handbrake,
                steer: 0.4,
                ..Input::default()
            };
            let a = run(setup, 20., input, 60);
            let b = run(upgraded, 20., input, 60);
            assert_eq!(
                (a.speed, a.side_speed, a.yaw_rate),
                (b.speed, b.side_speed, b.yaw_rate)
            );
        }
    }

    #[test]
    fn driven_axles_pull_and_free_axles_roll() {
        for drive in [Drive::Fwd, Drive::Rwd, Drive::Awd] {
            let s = Setup {
                drive,
                ..Setup::b600()
            };
            let c = run(
                s,
                10.,
                Input {
                    gas: 0.4,
                    ..Default::default()
                },
                30,
            );
            assert!(c.speed > 10. && c.yaw_rate.abs() < 0.001);
            for (i, w) in c.wheels.iter().enumerate() {
                let powered = match drive {
                    Drive::Fwd => i < 2,
                    Drive::Rwd => i >= 2,
                    Drive::Awd => true,
                };
                assert_eq!(w.longitudinal_force > 100., powered, "{drive:?} wheel {i}");
            }
        }
    }

    #[test]
    fn heavy_soft_suspension_supports_static_weight_and_offsets_follow_chassis() {
        let s = Setup {
            mass_kg: 2300.,
            front_weight: 0.65,
            track_m: 1.8,
            wheelbase_m: 3.2,
            wheel_radius_m: 0.39,
            front_spring: 22000.,
            rear_spring: 22000.,
            toe_deg: 0.3,
            ..Setup::stock()
        };
        let c = run(s, 0., Input::default(), 240);
        assert!((c.hub_offset(0)[1] - c.hub_offset(2)[1] - s.wheelbase_m).abs() < 1e-5);
        assert_eq!(c.hub_offset(1)[0] - c.hub_offset(0)[0], s.track_m);
        assert_eq!(c.radius_m(), s.wheel_radius_m);
        assert!(c.wheel_steer(0) > 0. && c.wheel_steer(1) < 0.);
        assert!(c.wheels[0].compression > 0.3);
        let weight: f32 = c.wheels.iter().map(|w| w.load).sum();
        assert!((weight - s.mass_kg * G).abs() < 1.);
    }

    #[test]
    fn awd_launch_coast_and_handbrake() {
        let s = Setup::b600();
        let gas = Input {
            gas: 1.,
            ..Default::default()
        };
        let launch = run(s, 0., gas, 390);
        assert!((23.0..34.).contains(&launch.speed));
        assert!(launch.yaw_rate.abs() < 0.001);
        let low = run(s, 9., Input::default(), 240);
        let high = run(s, 55., Input::default(), 180);
        assert!((7.5..8.7).contains(&low.speed));
        assert!((51.0..53.5).contains(&high.speed));
        let mut c = run(
            s,
            18.,
            Input {
                handbrake: 1.,
                steer: 0.35,
                ..Default::default()
            },
            44,
        );
        for w in &c.wheels[..2] {
            assert!(w.omega > 20.);
        }
        for w in &c.wheels[2..] {
            assert_eq!(w.omega, 0.);
        }
        let road = Track::default().sample(720.);
        for _ in 0..120 {
            c.integrate_setup(Input::default(), Tune::default(), road, &s);
        }
        assert!(c.wheels.iter().all(|w| w.omega > 10.));
        assert!(c.yaw_rate.abs() < 0.4 && c.side_speed.abs() < 2.);
    }

    #[test]
    fn wheel_radius_power_cap_and_steering_affect_dynamics() {
        let s = Setup::b600();
        let gas = Input {
            gas: 1.,
            ..Default::default()
        };
        let baseline = run(s, 20., gas, 60);
        let capped = run(
            Setup {
                peak_power_kw: 65.,
                ..s
            },
            20.,
            gas,
            60,
        );
        assert!(baseline.speed > capped.speed + 1.);
        let tall = run(
            Setup {
                wheel_radius_m: 0.4,
                ..s
            },
            20.,
            Input::default(),
            0,
        );
        let standard = run(s, 20., Input::default(), 0);
        assert!(tall.rpm < standard.rpm && tall.wheels[0].omega < standard.wheels[0].omega);
        let input = Input {
            steer: 0.4,
            ..Default::default()
        };
        let c = run(s, 17., input, 30);
        let gentle = run(Setup { steering: 0.7, ..s }, 17., input, 30);
        assert!(c.steering > gentle.steering && c.yaw_rate > gentle.yaw_rate);
    }
}
