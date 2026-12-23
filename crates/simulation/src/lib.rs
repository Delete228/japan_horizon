//! Fixed-step driving simulation. All public telemetry uses SI units except rpm and gear.
pub mod akiba;
mod collision;
mod pilot;
mod pilot_path;
pub use pilot::Pilot;
mod district;
mod flat;
mod navigation;
pub use navigation::Atlas;
mod obstacles;
pub use district::{District, Impact, Plot, Prop, Rail, Road, RoadKind};
pub use flat::FlatRun;
pub use obstacles::PostState;
mod presets;
mod setup;
mod track;
mod vehicle;

use model::Input;
pub use setup::{Base, Drive, GearRatios, Setup, TorqueCurve, VehicleSpec};
use std::sync::Arc;
use track::wrap;
pub use track::{Point, Track};
pub use vehicle::{Car, Wheel};

/// Diagnostic multipliers and assists, separate from the validated parts setup.
#[derive(Clone, Copy, Debug)]
pub struct Tune {
    pub grip: f32,
    pub power: f32,
    pub steer_gain: f32,
    pub abs: bool,
    pub tcs: bool,
    pub stability: bool,
    /// B variant for the on-device steering comparison.
    pub smooth_steering: bool,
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
            smooth_steering: false,
        }
    }
}

#[derive(Clone, Debug)]
pub struct Simulation {
    pub track: Arc<Track>,
    pub atlas: Atlas,
    pub posts: Vec<PostState>,
    pub impacts: Vec<Impact>,
    touching_building: bool,
    pub car: Car,
    pub ticks: u64,
    pub laps: u32,
    pub tune: Tune,
    original: Setup,
    setup: Setup,
    /// Distinct guardrail and building impacts, excluding continuous scrapes.
    pub contacts: u32,
    touching: bool,
    progress: f32,
}

impl Default for Simulation {
    fn default() -> Self {
        Self::with_setup(Setup::stock()).expect("valid stock design")
    }
}

impl Simulation {
    /// Load an engine-authored car with its own parts budget baseline.
    pub fn with_setup(setup: Setup) -> Result<Self, &'static str> {
        setup.validate()?;
        static PRACTICE: std::sync::OnceLock<Arc<Track>> = std::sync::OnceLock::new();
        let track = Arc::clone(PRACTICE.get_or_init(|| Arc::new(Track::default())));
        Ok(Self::on_track(setup, track))
    }

    fn on_track(setup: Setup, track: Arc<Track>) -> Self {
        Self {
            atlas: Atlas::for_track(&track),
            posts: vec![PostState::default(); track.district.posts.len()],
            impacts: vec![Impact::default(); track.district.props.len()],
            touching_building: false,
            car: Car::with_setup(track.sample(0.), 0., &setup),
            original: setup,
            setup,
            track,
            ticks: 0,
            laps: 0,
            tune: Tune::default(),
            contacts: 0,
            touching: false,
            progress: 0.,
        }
    }

    pub fn setup(&self) -> &Setup {
        &self.setup
    }

    /// Start a fresh run on the same stretch of road with the selected factory setup.
    pub fn select_vehicle(&mut self, base: Base) {
        self.original = base.setup();
        self.setup = self.original;
        self.tune = Tune::default();
        if self.track.pilot.is_some() || self.car.x < district::JOIN {
            let c = &self.car;
            let mut point = self.track.district_point(c.x, c.z, c.yaw);
            point.y = c.y;
            point.distance = c.distance;
            self.restart_at(point, 0.);
        } else {
            self.teleport(self.car.distance, 0.);
        }
    }

    /// Compare every change to the original chassis, never to the last upgrade.
    /// Installation starts a new run so wheel and suspension state cannot leak.
    pub fn apply_tune(&mut self, candidate: Setup) -> Result<(), &'static str> {
        candidate.validate_tune(&self.original)?;
        self.setup = candidate;
        self.tune = Tune::default();
        self.reset();
        Ok(())
    }

    pub fn reset(&mut self) {
        self.teleport(0., 0.);
    }

    /// Start a fresh run. Never credit a lap for a teleport or crossing backward.
    pub fn teleport(&mut self, distance: f32, speed: f32) {
        if !distance.is_finite() || !speed.is_finite() {
            return;
        }
        self.restart_at(self.track.sample(distance), speed);
    }

    fn restart_at(&mut self, point: Point, speed: f32) {
        self.car = Car::with_setup(point, speed.clamp(0., 70.), &self.setup);
        if self.track.pilot.is_some() || point.x < district::JOIN {
            let ground = self.ground();
            self.car.y = ground.y;
            let (s, c) = (point.yaw - ground.yaw).sin_cos();
            self.car.pitch = ground.pitch * c;
            self.car.roll = ground.pitch * s;
        }
        self.atlas.clear();
        self.ticks = 0;
        self.contacts = 0;
        self.touching = false;
        self.touching_building = false;
        self.posts.fill(PostState::default());
        self.impacts.fill(Impact::default());
        self.laps = 0;
        self.progress = 0.;
    }

    pub fn tick(&mut self, input: Input) {
        self.ticks += 1;
        if self.ticks.is_multiple_of(12) && self.atlas.target.is_some() {
            self.atlas.update(&self.car);
        }
        let on_street = self.car.x < district::JOIN;
        let last = self.ground();
        let c = &mut self.car;
        let loose = self.track.district.wheel_surfaces(c);
        c.integrate_surface(input.normalized(), self.tune, last, &self.setup, loose);
        if let Some(kind) = self.track.pilot {
            let point = self.pilot_contact(kind, last.distance);
            self.align_to(point);
            return;
        }
        if c.x < district::JOIN {
            let impact = self.track.district.resolve(c, &mut self.touching);
            let hit = obstacles::resolve(
                c,
                &self.track.district,
                &mut self.posts,
                &mut self.touching_building,
            );
            self.track
                .district
                .break_away(c, self.ticks, &mut self.impacts);
            self.contacts += u32::from(impact || hit);
            // Pin the circuit coordinate at the exit. No distance driven in
            // the district is lap credit, including a return through the pad.
            c.distance = self.track.skidpad_distance();
            let ground = District::contact(last, c);
            let (sin, cos) = (c.yaw - ground.yaw).sin_cos();
            c.y = ground.y;
            c.pitch = ground.pitch * cos + c.pitch_bias;
            c.roll = ground.pitch * sin + c.roll_bias;
            self.progress = 0.;
            return;
        }
        let (point, impact) = collision::resolve(c, &self.track, last.distance, &mut self.touching);
        self.contacts += u32::from(impact);
        let delta = point.distance - last.distance;
        let length = self.track.length;
        if !on_street {
            self.progress += delta - (delta / length).round() * length;
        }
        if self.progress >= length - 0.001 {
            self.laps += 1;
            self.progress -= length;
        }
        self.align_to(point);
    }

    fn align_to(&mut self, point: Point) {
        let c = &mut self.car;
        c.distance = point.distance;
        c.y = point.y;
        let angle = wrap(c.yaw - point.yaw);
        c.pitch = point.pitch * angle.cos() + c.pitch_bias;
        c.roll = point.pitch * angle.sin() + c.roll_bias;
    }

    /// A simple pure-pursuit driver for regression runs. Controls are ordinary player axes.
    pub fn autopilot(&self, target_mps: f32) -> Input {
        let c = &self.car;
        let aim = self.track.sample(c.distance + 8. + 0.55 * c.speed.max(0.));
        let dx = aim.x - c.x;
        let dz = aim.z - c.z;
        let err = wrap(dx.atan2(-dz) - c.yaw);
        let desired = (2. * self.setup.wheelbase_m * err.sin() / dx.hypot(dz).max(1.)).atan();
        // Compensate for mild understeer relative to the geometric steering angle.
        let stick = desired * 1.28 / c.steer_limit(self.tune, &self.setup);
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
mod profiles;
#[cfg(test)]
mod tests;
