//! Fixed-step driving simulation. All public telemetry uses SI units except rpm and gear.
mod track;
mod vehicle;

use model::{Input, STEP};
use std::sync::Arc;
use track::wrap;
pub use track::{Point, Track};
pub use vehicle::{Car, Wheel};

#[derive(Clone, Copy, Debug)]
pub struct Tune {
    pub grip: f32,
    pub power: f32,
    pub steer_gain: f32,
    pub abs: bool,
    pub tcs: bool,
    pub stability: bool,
}

impl Default for Tune {
    fn default() -> Self {
        Self {
            grip: 1.,
            power: 1.,
            steer_gain: 1.,
            abs: true,
            tcs: false,
            stability: false,
        }
    }
}

#[derive(Clone, Debug)]
pub struct Simulation {
    pub track: Arc<Track>,
    pub car: Car,
    pub ticks: u64,
    pub laps: u32,
    pub tune: Tune,
    pub contacts: u32,
    progress: f32,
}

impl Default for Simulation {
    fn default() -> Self {
        let track = Arc::new(Track::default());
        Self {
            car: Car::new(track.sample(0.), 0.),
            track,
            ticks: 0,
            laps: 0,
            tune: Tune::default(),
            contacts: 0,
            progress: 0.,
        }
    }
}

impl Simulation {
    pub fn reset(&mut self) {
        self.teleport(0., 0.);
    }

    /// Start a fresh run. Never credit a lap for a teleport or crossing backwards.
    pub fn teleport(&mut self, distance: f32, speed: f32) {
        if !distance.is_finite() || !speed.is_finite() {
            return;
        }
        self.car = Car::new(self.track.sample(distance), speed.clamp(0., 70.));
        self.ticks = 0;
        self.contacts = 0;
        self.laps = 0;
        self.progress = 0.;
    }

    pub fn tick(&mut self, input: Input) {
        self.ticks += 1;
        let c = &mut self.car;
        let last = self.track.sample(c.distance);
        c.integrate(input.normalized(), self.tune, last);
        let (point, offset) = self.track.project(c.x, c.z, last.distance);
        let delta = point.distance - last.distance;
        let length = self.track.length;
        self.progress += delta - (delta / length).round() * length;
        if self.progress >= length - 0.001 {
            self.laps += 1;
            self.progress -= length;
        }
        c.distance = point.distance;
        c.y = point.y;
        let angle = wrap(c.yaw - point.yaw);
        c.pitch = point.pitch * angle.cos() + c.pitch_bias;
        c.roll = point.pitch * angle.sin() + c.roll_bias;
        // Project the oriented coupe onto the rail normal. Resolve only outward
        // velocity, preserving motion parallel to a rail during a grazing contact.
        let (s, co) = angle.sin_cos();
        let extent = 0.89 * co.abs() + 2.1 * s.abs();
        let overlap = offset.abs() + extent - point.half_width;
        if overlap > 0. {
            let side = offset.signum();
            c.x -= overlap * side * point.yaw.cos();
            c.z -= overlap * side * point.yaw.sin();
            let normal = (c.speed * s + c.side_speed * co) * side;
            if normal > 0. {
                if normal > 0.5 {
                    self.contacts += 1;
                }
                c.speed -= 1.08 * normal * side * s;
                c.side_speed -= 1.08 * normal * side * co;
                c.yaw_rate -= side * normal * 0.08 * co;
            }
            c.yaw_rate -= angle.sin() * angle.cos() * 8. * STEP as f32;
        }
    }

    /// A simple pure-pursuit driver for regression runs. Controls are ordinary player axes.
    pub fn autopilot(&self, target_mps: f32) -> Input {
        let c = &self.car;
        let aim = self.track.sample(c.distance + 8. + 0.55 * c.speed.max(0.));
        let dx = aim.x - c.x;
        let dz = aim.z - c.z;
        let err = wrap(dx.atan2(-dz) - c.yaw);
        let desired = (5.04 * err.sin() / dx.hypot(dz).max(1.)).atan();
        // Compensate for mild understeer relative to the geometric steering angle.
        let stick = desired * 1.28 / c.steer_limit(self.tune);
        let delta = target_mps.clamp(0., 23.) - c.speed;
        Input {
            steer: stick.clamp(-1., 1.),
            gas: (0.07 + delta * 0.28).clamp(0., 1.),
            brake: (-delta * 0.14).clamp(0., 1.),
            handbrake: 0.,
        }
    }
}

#[cfg(test)]
mod tests;
