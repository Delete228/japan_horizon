//! Debug-only controls shared by the rendered client and the MCP test bench.
mod scenario;
pub mod wire;
use model::{Input, MenuButton};
use serde_json::{Value, json};
use simulation::{Base, Simulation};
use std::{
    sync::mpsc::{self, Sender},
    time::{Duration, Instant},
};
use wire::{Reply, Server};

/// Includes the western pass and room to orbit its summit.
pub const CAMERA_LIMIT_M: f32 = 8_000.;

type Result<T> = std::result::Result<T, &'static str>;

#[derive(Default)]
pub struct MenuState {
    pub row: Option<u8>,
    pub local: bool,
    pub confirming: bool,
    pub lower_panel: bool,
    pub msaa: u8,
    pub af: u8,
    pub sound: bool,
    pub fps_limit: u16,
    pub fov_percent: u16,
    pub chase_percent: u16,
}

pub struct Debug {
    pub menu: MenuState,
    menu_button: Option<MenuButton>,
    server: Option<Server>,
    lease: Option<Instant>,
    first_frame: bool,
    paused: bool,
    scale: f64,
    controls: Option<(Input, u32)>,
    snapshot: Option<Simulation>,
    local: Input,
    fps: f32,
    frame_ms: f32,
    draws: u32,
    triangles: u32,
    physics_ms: f32,
    physics_hz: f32,
    step_ms: Option<f32>,
    render_ms: f32,
    pub camera: u8,
    pub look: [f32; 2],
    last_view: (u8, [f32; 2]),
    audio: (bool, f32),
    pub overlay: bool,
    pub eye: [f32; 3],
    pub target: [f32; 3],
    capture: Option<Sender<Vec<u8>>>,
}

impl Default for Debug {
    fn default() -> Self {
        let server = Server::start()
            .map_err(|e| eprintln!("Debug API disabled: {e}"))
            .ok();
        Self {
            first_frame: server.is_some(),
            server,
            paused: false,
            ..Self::headless()
        }
    }
}

impl Debug {
    pub fn headless() -> Self {
        Self {
            menu: MenuState::default(),
            menu_button: None,
            server: None,
            lease: None,
            first_frame: false,
            paused: true,
            scale: 1.,
            controls: None,
            snapshot: None,
            local: Input::default(),
            fps: 0.,
            frame_ms: 0.,
            draws: 0,
            triangles: 0,
            physics_ms: 0.,
            physics_hz: 0.,
            step_ms: None,
            render_ms: 0.,
            camera: 0,
            look: [0.; 2],
            last_view: (0, [0.; 2]),
            audio: (false, 0.),
            overlay: false,
            eye: [0., 50., 30.],
            target: [0.; 3],
            capture: None,
        }
    }
    pub fn agent_active(&self) -> bool {
        self.lease.is_some_and(|until| until > Instant::now())
    }
    fn acquire(&mut self) {
        self.lease = Some(Instant::now() + Duration::from_secs(15));
    }
    pub fn release(&mut self) {
        self.menu_button = None;
        self.lease = None;
        self.paused = false;
        self.scale = 1.;
        self.camera = 0;
        self.look = [0.; 2];
        self.overlay = false;
        self.controls = None;
        self.local = Input::default();
        self.capture = None;
    }
    pub fn feedback(&mut self, camera: u8, look: [f32; 2], stream: bool, skid: f32) {
        self.last_view = (camera, look);
        self.audio = (stream, skid);
    }
    pub fn speed(&self) -> f64 {
        if self.paused { 0. } else { self.scale }
    }
    pub fn peek(&self, local: Input) -> Input {
        if self.agent_active() {
            self.controls
                .map_or_else(Input::default, |(input, _)| input)
        } else {
            local
        }
    }
    pub fn input(&mut self, local: Input) -> Input {
        self.local = local;
        if !self.agent_active() {
            return local;
        }
        if let Some((input, remaining)) = self.controls {
            self.controls = (remaining > 1).then_some((input, remaining - 1));
            input
        } else {
            Input::default()
        }
    }
    pub fn take_screenshot(&mut self) -> Option<Sender<Vec<u8>>> {
        self.capture.take()
    }
    pub fn take_menu_button(&mut self) -> Option<MenuButton> {
        self.menu_button.take()
    }
    pub fn physics_stats(&mut self, hz: f32, step_ms: Option<f32>) {
        self.physics_hz = hz;
        self.step_ms = step_ms;
    }
    /// Elapsed CPU-side times for the last frame, including presentation waits.
    pub fn frame_stats(&mut self, draws: u32, triangles: u32, physics_ms: f32, render_ms: f32) {
        self.draws = draws;
        self.triangles = triangles;
        self.physics_ms = physics_ms;
        self.render_ms = render_ms;
    }
    pub fn poll(&mut self, sim: &mut Simulation, fps: f32, frame_ms: f32) {
        if std::mem::take(&mut self.first_frame) {
            self.acquire();
        }
        // Called every rendered frame, including while physics is paused.
        if self.lease.is_some() && !self.agent_active() {
            self.release();
        }
        let Some(server) = &self.server else { return };
        let Ok(request) = server.requests.try_recv() else {
            return;
        };
        if Instant::now() >= request.deadline {
            return;
        }
        self.fps = fps;
        self.frame_ms = frame_ms;
        let params = &request.body["params"];
        let reply = if params["name"] == "screenshot" {
            let (tx, rx) = mpsc::channel();
            self.capture = Some(tx);
            Reply::Pending(rx)
        } else {
            Reply::Json(self.command(sim, params))
        };
        let _ = request.reply.send(reply);
    }
    pub fn command(&mut self, sim: &mut Simulation, params: &Value) -> Value {
        let name = params["name"].as_str().unwrap_or_default();
        let args = params
            .get("arguments")
            .cloned()
            .unwrap_or_else(|| json!({}));
        match self.execute(sim, name, &args) {
            Ok(mut v) => {
                if self.server.is_some() {
                    if !matches!(name, "vehicle_state" | "agent_status" | "agent_release") {
                        self.acquire();
                    }
                    v["agent_active"] = json!(self.agent_active());
                    v["lease_ms"] = json!(self.lease.map_or(0, |i| {
                        i.saturating_duration_since(Instant::now()).as_millis()
                    }));
                    v["input"] = axes(self.peek(self.local));
                }
                v
            }
            Err(e) => json!({"error":e}),
        }
    }
    fn execute(&mut self, sim: &mut Simulation, name: &str, args: &Value) -> Result<Value> {
        if !args.is_object() {
            return Err("Expected an object");
        }
        let realtime = self.server.is_some();
        if realtime
            && (self.menu.row.is_some() || sim.atlas.open)
            && !matches!(
                name,
                "vehicle_state" | "agent_claim" | "agent_release" | "agent_status" | "menu_button"
            )
        {
            return Err("Close the pause menu before changing the drive");
        }
        match name {
            "menu_button" if realtime => {
                if !self.agent_active() || self.menu.local || sim.atlas.open {
                    return Err("Claim the game and leave the player's menu untouched");
                }
                self.menu_button = Some(match args["button"].as_str() {
                    Some("start") => MenuButton::Start,
                    Some("back") => MenuButton::Back,
                    Some("up") => MenuButton::Up,
                    Some("down") => MenuButton::Down,
                    Some("left") => MenuButton::Left,
                    Some("right") => MenuButton::Right,
                    Some("accept") => MenuButton::Accept,
                    _ => return Err("Invalid menu button"),
                });
            }
            "vehicle_state" => {}
            "agent_claim" | "agent_status" if realtime => {}
            "agent_release" if realtime => self.release(),
            "simulation_snapshot" => self.snapshot = Some(sim.clone()),
            "simulation_restore" => {
                *sim = self.snapshot.clone().ok_or("No snapshot yet")?;
                self.controls = None;
                self.paused = true;
            }
            "vehicle_reset" => {
                self.controls = None;
                sim.reset();
            }
            "vehicle_select" => {
                if realtime && !self.agent_active() {
                    return Err("Claim the game before switching cars");
                }
                let id = args["base"].as_str().ok_or("Missing vehicle base")?;
                let base = Base::PLAYABLE
                    .into_iter()
                    .find(|base| base.id() == id)
                    .ok_or("Unknown playable vehicle")?;
                self.controls = None;
                sim.select_vehicle(base);
            }
            "vehicle_travel" => {
                if sim.track.pilot.is_some() {
                    return Err("Use vehicle_teleport with a distance along this pilot");
                }
                if realtime && !self.agent_active() {
                    return Err("Claim the game before changing locations");
                }
                let id = args["road"].as_str().ok_or("Missing road")?;
                let road = simulation::RoadKind::ALL
                    .into_iter()
                    .find(|k| k.id() == id)
                    .ok_or("Unknown road")?;
                let speed = optional(args, "speed", 0., 70., 0.)?;
                self.controls = None;
                sim.travel(road, speed);
            }
            "vehicle_teleport" => {
                let distance = number(args, "distance", 0., sim.track.length)?;
                let speed = optional(args, "speed", 0., 70., 0.)?;
                self.controls = None;
                sim.teleport(distance, speed);
            }
            "vehicle_tune" => {
                let t = &mut sim.tune;
                let grip = optional(args, "grip", 0.5, 1.5, t.grip)?;
                let power = optional(args, "power", 0.5, 1.5, t.power)?;
                let steer = optional(args, "steer_gain", 0.5, 1.5, t.steer_gain)?;
                let abs = flag(args, "abs", t.abs)?;
                let stability = flag(args, "stability", t.stability)?;
                let tcs = flag(args, "tcs", t.tcs)?;
                let smooth = flag(args, "smooth_steering", t.smooth_steering)?;
                t.smooth_steering = smooth;
                (t.grip, t.power, t.steer_gain, t.abs, t.stability, t.tcs) =
                    (grip, power, steer, abs, stability, tcs);
            }
            "simulation_pause" => self.paused = true,
            "simulation_step" | "simulation_sequence" => {
                let segments = if name == "simulation_step" {
                    std::slice::from_ref(args)
                } else {
                    args["segments"]
                        .as_array()
                        .ok_or("Missing segments")?
                        .as_slice()
                };
                let max = if realtime { 2400 } else { 43200 };
                if !(1..=64).contains(&segments.len()) {
                    return Err("Expected 1-64 segments");
                }
                let mut commands = Vec::new();
                let mut total = 0;
                for part in segments {
                    let ticks = ticks(part, max)?;
                    total += ticks;
                    if total > max {
                        return Err("Exceeds total tick budget");
                    }
                    let target = part
                        .get("autopilot_mps")
                        .map(|_| number(part, "autopilot_mps", 1., 23.))
                        .transpose()?;
                    commands.push((controls(part)?, ticks, target));
                }
                // Validate the entire sequence before touching live state.
                self.controls = None;
                self.paused = true;
                let mut trace = Vec::new();
                for (input, ticks, target) in commands {
                    for _ in 0..ticks {
                        sim.tick(target.map_or(input, |speed| sim.autopilot(speed)));
                    }
                    trace.push(summary(sim));
                }
                let mut state = self.state(sim);
                state["segments"] = json!(trace);
                return Ok(state);
            }
            "simulation_resume" if realtime => self.paused = false,
            "simulation_speed" if realtime => self.scale = number(args, "factor", 0.1, 4.)? as f64,
            "vehicle_control" if realtime => {
                self.controls = Some((controls(args)?, ticks(args, 2400)?));
                self.paused = false;
            }
            "vehicle_release" if realtime => self.controls = None,
            "camera_set" if realtime => {
                let camera = args["mode"]
                    .as_u64()
                    .filter(|&v| v <= 5)
                    .ok_or("Expected camera mode 0-5")?;
                let overlay = flag(args, "overlay", self.overlay)?;
                let yaw = optional(args, "yaw_deg", -180., 180., 0.)?;
                let pitch = optional(args, "pitch_deg", -12., 18., 0.)?;
                if camera == 4 {
                    let eye = point(&args["eye"])?;
                    let target = point(&args["target"])?;
                    if (eye[0] - target[0]).hypot(eye[2] - target[2]) < 0.01 {
                        return Err("Camera must have a horizontal direction");
                    }
                    self.eye = eye;
                    self.target = target;
                }
                self.look = [yaw.to_radians(), pitch.to_radians()];
                self.camera = camera as u8;
                self.overlay = overlay;
            }
            "benchmark" if !realtime => return scenario::bench(sim, args),
            _ => return Err("Unknown tool or unsupported in this mode"),
        }
        Ok(self.state(sim))
    }

    fn state(&self, sim: &Simulation) -> Value {
        let c = &sim.car;
        let t = &sim.tune;
        let mut v = summary(sim);
        let setup = sim.setup();
        v["setup"] = json!({
            "base": setup.base.id(),
            "peak_power_kw": setup.peak_power_kw,
            "mass_kg":setup.mass_kg, "front_fraction":setup.front_fraction(),
            "wheelbase_m":setup.wheelbase_m, "redline_rpm":setup.redline_rpm
        });
        v["vehicle"] = json!({"steering":c.steering,"gear":c.gear,"rpm":c.rpm,
        "forward_accel":c.forward_accel,"lateral_accel":c.lateral_accel,"pitch":c.pitch,"roll":c.roll,"yaw_rate":c.yaw_rate,"side_speed":c.side_speed,
        "wheels": std::array::from_fn::<_,4,_>(|i| {
            let w = c.wheels[i];
            json!({"load":w.load,"slip":w.slip,"compression":w.compression,
                "longitudinal_force":w.longitudinal_force,"lateral_force":w.lateral_force,
                "longitudinal_slip":w.longitudinal_slip,"omega":w.omega,
                "angle_rad":w.angle_rad,"steer_rad":c.wheel_steer(i)})
        })});
        v["tune"] = json!({"grip":t.grip,"power":t.power,"steer_gain":t.steer_gain,"abs":t.abs,"tcs":t.tcs,"stability":t.stability,"smooth_steering":t.smooth_steering});
        v["launch_active"] = json!(c.launch_active(self.peek(self.local).handbrake));
        v["skidpad_distance"] = json!(
            sim.track
                .pilot
                .is_none()
                .then(|| sim.track.skidpad_distance())
        );
        v["track_length"] = json!(sim.track.length);
        v["road"] = json!(sim.track.pilot.map_or_else(
            || sim.road_kind().map_or("circuit", simulation::RoadKind::id),
            simulation::Pilot::id
        ));
        v["posts_down"] = json!(sim.posts.iter().filter(|p| p.is_broken()).count());
        v["loose"] = json!(sim.track.district.wheel_surfaces(c));
        v["off_road"] = json!(if sim.track.pilot.is_some() {
            sim.track.district.clearance(c.x, c.z) > 0.
                && (sim.track.pilot != Some(simulation::Pilot::Akihabara)
                    || !simulation::akiba::plan()
                        .junctions
                        .iter()
                        .any(|&[x, n, r]| (x - c.x).hypot(n + c.z) <= r))
        } else {
            sim.road_kind().is_some() && sim.track.district.deck_clearance(c.x, c.y, c.z) > 0.
        });
        v["paused"] = json!(self.paused || self.menu.row.is_some() || sim.atlas.open);
        if self.server.is_some() {
            v["menu"] = json!({"row":self.menu.row, "confirm":self.menu.confirming,
                "lower_panel":self.menu.lower_panel, "msaa":self.menu.msaa,
                "af":self.menu.af, "sound":self.menu.sound,
                "fps_limit":self.menu.fps_limit, "fov_percent":self.menu.fov_percent, "chase_percent": self.menu.chase_percent});
            v["local_input"] = axes(self.local);
            v["audio"] = json!({"active": self.audio.0, "skid": self.audio.1});
            v["display"] = json!({
                "last_camera": self.last_view.0, "last_look_rad": self.last_view.1,
                "fps":self.fps, "frame_ms":self.frame_ms,
                "physics_hz": self.physics_hz, "step_ms": self.step_ms,
                "camera":self.camera, "overlay":self.overlay,
                "draws":self.draws, "triangles":self.triangles,
                "physics_ms":self.physics_ms, "render_ms":self.render_ms,
            });
            v["override_ticks"] = json!(self.controls.map_or(0, |(_, n)| n));
            v["time_scale"] = json!(self.scale);
        }
        v
    }
}

fn axes(i: Input) -> Value {
    json!({"steer":i.steer,"gas":i.gas,"brake":i.brake,"handbrake":i.handbrake})
}

fn summary(s: &Simulation) -> Value {
    let c = &s.car;
    json!({"ticks":s.ticks,"contacts":s.contacts,"laps":s.laps,"position":[c.x,c.y,c.z],"yaw":c.yaw,"speed":c.speed,"distance":c.distance})
}

fn flag(args: &Value, key: &str, default: bool) -> Result<bool> {
    args.get(key)
        .map_or(Ok(default), |v| v.as_bool().ok_or("Expected a boolean"))
}
fn point(v: &Value) -> Result<[f32; 3]> {
    let mut p = [0.; 3];
    if v.as_array().map(Vec::len) != Some(3) {
        return Err("Expected [x,y,z]");
    }
    for i in 0..3 {
        p[i] = v[i]
            .as_f64()
            .filter(|x| x.abs() <= f64::from(CAMERA_LIMIT_M))
            .ok_or("Invalid camera coordinate")? as f32;
    }
    Ok(p)
}
fn number(args: &Value, key: &str, min: f32, max: f32) -> Result<f32> {
    args[key]
        .as_f64()
        .map(|n| n as f32)
        .filter(|n| (min..=max).contains(n))
        .ok_or("Missing or out-of-range number")
}
fn optional(args: &Value, key: &str, min: f32, max: f32, default: f32) -> Result<f32> {
    if args.get(key).is_none() {
        Ok(default)
    } else {
        number(args, key, min, max)
    }
}
fn ticks(args: &Value, max: u32) -> Result<u32> {
    args["ticks"]
        .as_u64()
        .filter(|&n| n > 0 && n <= max as u64)
        .map(|n| n as u32)
        .ok_or("Missing or invalid ticks")
}
fn controls(args: &Value) -> Result<Input> {
    Ok(Input {
        gas: optional(args, "gas", 0., 1., 0.)?,
        steer: optional(args, "steer", -1., 1., 0.)?,
        brake: optional(args, "brake", 0., 1., 0.)?,
        handbrake: optional(args, "handbrake", 0., 1., 0.)?,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pilot_telemetry_excludes_practice_destinations() {
        let mut sim = Simulation::with_pilot(simulation::Pilot::HarunaB);
        let mut debug = Debug::headless();
        let state = debug.state(&sim);
        assert_eq!(state["road"], "haruna-b");
        assert_eq!(state["off_road"], false);
        assert!(state["skidpad_distance"].is_null());
        assert!(
            debug
                .execute(&mut sim, "vehicle_travel", &json!({"road":"mile"}))
                .is_err()
        );
    }

    #[test]
    fn menu_requires_claim_and_guards_against_advancing_a_paused_car() {
        let mut debug = Debug {
            server: Some(Server::disconnected()),
            ..Debug::headless()
        };
        let mut sim = Simulation::default();
        let press = json!({"button":"start"});
        assert!(debug.execute(&mut sim, "menu_button", &press).is_err());
        debug.acquire();
        debug.execute(&mut sim, "menu_button", &press).unwrap();
        assert_eq!(debug.take_menu_button(), Some(MenuButton::Start));
        assert!(debug.take_menu_button().is_none());
        sim.atlas.open = true;
        assert!(debug.execute(&mut sim, "menu_button", &press).is_err());
        assert!(
            debug
                .execute(&mut sim, "simulation_step", &json!({"ticks":1}))
                .is_err()
        );
        sim.atlas.open = false;
        debug.menu.row = Some(0);
        assert!(
            debug
                .execute(&mut sim, "simulation_step", &json!({"ticks":1}))
                .is_err()
        );
        debug.menu.local = true;
        assert!(debug.execute(&mut sim, "menu_button", &press).is_err());
        debug.release();
        assert!(debug.take_menu_button().is_none());
    }

    #[test]
    fn travel_requires_claim_and_preserves_the_comparison_until_car_change() {
        let mut debug = Debug {
            server: Some(Server::disconnected()),
            ..Debug::headless()
        };
        let mut sim = Simulation::default();
        let args = json!({"road":"gravel","speed":12.});
        assert!(debug.execute(&mut sim, "vehicle_travel", &args).is_err());
        debug.acquire();
        debug
            .execute(&mut sim, "vehicle_tune", &json!({"smooth_steering":true}))
            .unwrap();
        let s = debug.execute(&mut sim, "vehicle_travel", &args).unwrap();
        assert_eq!(s["road"], "gravel");
        assert_eq!(s["tune"]["smooth_steering"], true);
        assert_eq!(s["speed"], 12.);
        assert!(
            debug
                .execute(&mut sim, "vehicle_travel", &json!({"road":"unknown"}))
                .is_err()
        );
        assert_eq!(debug.state(&sim), s);
        sim.select_vehicle(Base::Supercar);
        assert!(!sim.tune.smooth_steering);
    }

    #[test]
    fn invalid_segment_or_tune_never_partially_applied() {
        let mut debugger = Debug::headless();
        let mut sim = Simulation::default();
        let initial = debugger.state(&sim);
        for bad in [
            json!({"segments":[{"ticks":120,"gas":1.},{"ticks":2,"brake":1.1}]}),
            json!({"segments":[{"ticks":43200},{"ticks":1}]}),
            json!({"segments":[{"ticks":-1}]}),
        ] {
            assert!(
                debugger
                    .execute(&mut sim, "simulation_sequence", &bad)
                    .is_err()
            );
        }
        assert!(
            debugger
                .execute(&mut sim, "vehicle_tune", &json!({"grip":0.7,"tcs":2}))
                .is_err()
        );
        assert_eq!(debugger.state(&sim), initial);
    }

    #[test]
    fn selecting_a_car_requires_a_live_claim_and_preserves_the_snapshot() {
        let mut debug = Debug {
            server: Some(Server::disconnected()),
            ..Debug::headless()
        };
        let mut sim = Simulation::with_setup(Base::B600.setup()).unwrap();
        let request = json!({"base":"drift"});
        assert!(debug.execute(&mut sim, "vehicle_select", &request).is_err());
        assert!(!debug.agent_active());
        debug.acquire();
        sim.teleport(670., 19.);
        debug
            .execute(&mut sim, "simulation_snapshot", &json!({}))
            .unwrap();
        debug.controls = Some((Input::default(), 10));
        assert!(
            debug
                .execute(&mut sim, "vehicle_select", &json!({"base":"bogus"}))
                .is_err()
        );
        assert!(debug.controls.is_some());
        assert_eq!(sim.car.speed, 19.);
        for base in Base::PLAYABLE {
            let state = debug
                .execute(&mut sim, "vehicle_select", &json!({"base":base.id()}))
                .unwrap();
            assert_eq!(state["setup"]["base"], base.id());
            assert_eq!(state["override_ticks"], 0);
            assert_eq!(sim.car.speed, 0.);
            assert_eq!(sim.car.distance, 670.);
        }
        debug
            .execute(&mut sim, "simulation_restore", &json!({}))
            .unwrap();
        assert_eq!(sim.setup().base, Base::B600);
        assert_eq!(sim.car.speed, 19.);
    }

    #[test]
    fn snapshot_replays_commands_and_car_setup() {
        let mut debug = Debug::headless();
        let mut sim = Simulation::default();
        let mut call = |name, args: Value| debug.execute(&mut sim, name, &args).unwrap();
        call("vehicle_teleport", json!({"distance":110.,"speed":12.}));
        call("vehicle_tune", json!({"power":0.9,"abs":false}));
        call("simulation_snapshot", json!({}));
        let inputs =
            json!({"segments":[{"ticks":120,"gas":0.7},{"ticks":13,"steer":-0.2,"brake":1.}]});
        let first = call("simulation_sequence", inputs.clone());
        assert_eq!(first["ticks"], 133);
        assert_eq!(first["segments"][0]["ticks"], 120);
        call("vehicle_tune", json!({"abs":true}));
        call("simulation_restore", json!({}));
        assert_eq!(first, call("simulation_sequence", inputs));
    }

    #[test]
    fn review_camera_reaches_the_summit_but_rejects_out_of_range_points() {
        assert!(point(&json!([-6040., 130., -895.])).is_ok());
        assert!(point(&json!([-8001., 0., 0.])).is_err());
    }

    #[test]
    fn camera_override_is_atomic_and_reports_the_last_frame() {
        let mut debug = Debug {
            server: Some(Server::disconnected()),
            ..Debug::headless()
        };
        let mut sim = Simulation::default();
        debug.acquire();
        debug
            .execute(
                &mut sim,
                "camera_set",
                &json!({"mode":5,"yaw_deg":90,"pitch_deg":-10}),
            )
            .unwrap();
        assert_eq!(debug.camera, 5);
        let look = debug.look;
        assert!((look[0] - std::f32::consts::FRAC_PI_2).abs() < 1e-5);
        assert!((look[1] + 10f32.to_radians()).abs() < 1e-5);
        for bad in [
            json!({"mode":0,"yaw_deg":181}),
            json!({"mode":3,"pitch_deg":-13}),
            json!({"mode":6}),
        ] {
            assert!(debug.execute(&mut sim, "camera_set", &bad).is_err());
            assert_eq!((debug.camera, debug.look), (5, look));
        }
        debug.feedback(5, look, true, 0.75);
        debug.release();
        assert_eq!(debug.look, [0.; 2]);
        let state = debug.state(&sim);
        assert_eq!(state["display"]["last_camera"], 5);
        assert_eq!(state["display"]["last_look_rad"], json!(look));
        assert_eq!(state["audio"], json!({"active":true,"skid":0.75}));
    }

    #[test]
    fn lease_renewal_expiry_and_explicit_release() {
        let mut debug = Debug {
            server: Some(Server::disconnected()),
            first_frame: true,
            ..Debug::headless()
        };
        let mut sim = Simulation::default();
        debug.release(); // During graphics setup.
        debug.poll(&mut sim, 60., 16.67);
        debug.frame_stats(3, 3000, 0.125, 16.);
        debug.physics_stats(120., Some(0.03125));
        let display = debug.state(&sim)["display"].clone();
        assert_eq!(display["draws"], 3);
        assert_eq!(display["triangles"], 3000);
        assert_eq!(display["physics_ms"], 0.125);
        assert_eq!(display["physics_hz"], 120.);
        assert_eq!(display["step_ms"], 0.03125);
        assert_eq!(display["render_ms"], 16.);
        let boot = debug.lease.unwrap();
        assert!(debug.agent_active());
        for name in ["vehicle_state", "agent_status", "invalid"] {
            debug.command(&mut sim, &json!({"name":name}));
            assert_eq!(debug.lease, Some(boot));
        }
        debug.command(&mut sim, &json!({"name":"simulation_pause"}));
        assert_eq!(debug.speed(), 0.);
        debug.command(
            &mut sim,
            &json!({"name":"camera_set","arguments":{"mode":2,"overlay":true}}),
        );
        assert!(debug.overlay);
        let driver = Input {
            brake: 0.75,
            ..Input::default()
        };
        debug.controls = Some((
            Input {
                gas: 1.,
                ..Default::default()
            },
            30,
        ));
        debug.scale = 0.25;
        assert_eq!(debug.peek(driver).gas, 1.);
        debug.lease = Some(Instant::now());
        debug.poll(&mut sim, 60., 16.67);
        assert!(!debug.agent_active());
        assert!(!debug.overlay && debug.camera == 0);
        assert!(debug.controls.is_none());
        assert_eq!(debug.peek(driver), driver);
        assert_eq!(debug.speed(), 1.);
        debug.command(&mut sim, &json!({"name":"agent_claim"}));
        assert!(debug.agent_active());
        debug.command(&mut sim, &json!({"name":"agent_release"}));
        assert!(!debug.agent_active());
        debug.command(
            &mut sim,
            &json!({"name":"vehicle_control","arguments":{"ticks":2,"gas":1.}}),
        );
        assert!(debug.agent_active());
        debug.release();
        debug.poll(&mut sim, 60., 16.67);
        assert!(!debug.agent_active());
        assert!(debug.controls.is_none());
    }

    #[test]
    fn bounded_override_returns_to_driver() {
        let mut debug = Debug::headless();
        let driver = Input {
            brake: 0.8,
            ..Default::default()
        };
        debug.acquire();
        let gas = Input { gas: 1., ..driver };
        debug.controls = Some((gas, 2));
        assert_eq!(debug.peek(driver), gas);
        assert_eq!(debug.input(driver), gas);
        assert_eq!(debug.input(driver), gas);
        assert_eq!(debug.input(driver), Input::default());
        debug.controls = Some((gas, 10));
        debug.release();
        assert_eq!(debug.input(driver), driver);
    }

    #[test]
    fn benchmark_leaves_session_untouched() {
        let mut sim = Simulation::default();
        let mut debug = Debug::headless();
        let result = debug
            .execute(&mut sim, "benchmark", &json!({"test":"braking"}))
            .unwrap();
        assert_eq!(result["completed"], true);
        assert!(result["path_m"].as_f64().unwrap() > 0.);
        assert_eq!(sim.ticks, 0);
    }
}
