use model::{Input, MenuButton, STEP, StickResponse};
mod atlas;
mod audio;
mod controls;
mod menu;
mod pacing;
use presentation::{FrameResult, Renderer, Stats};
use simulation::Simulation;
use std::time::{Duration, Instant};

#[cfg(target_os = "android")]
mod android;
#[cfg(not(target_os = "android"))]
mod desktop;
#[cfg(target_os = "android")]
mod panel;
#[cfg(not(target_os = "android"))]
pub use desktop::run;

/// Measures the live loop only. Resets and explicit MCP steps can jump sim.ticks.
#[derive(Default)]
struct PhysicsWindow {
    wall_seconds: f64,
    steps: u32,
    compute: Duration,
}

impl PhysicsWindow {
    fn record(&mut self, cost: Duration) {
        self.steps += 1;
        self.compute += cost;
    }

    fn finish_frame(&mut self, dt: f64, stats: &mut Stats) {
        // Use real elapsed time even when the simulation caps catch-up after a stall.
        self.wall_seconds += dt;
        if self.wall_seconds >= 1. {
            stats.physics_hz = (self.steps as f64 / self.wall_seconds) as f32;
            stats.step_ms =
                (self.steps > 0).then(|| self.compute.as_secs_f32() * 1000. / self.steps as f32);
            *self = Self::default();
        }
    }
}

struct Client {
    menu: menu::Menu,
    pan: atlas::Pan,
    stick_response: StickResponse,
    renderer: Option<Renderer>,
    // A debug snapshot may keep an older map alive after its file was replaced.
    archives: Vec<(
        std::sync::Weak<simulation::BakedMap>,
        std::sync::Arc<presentation::StudioMap>,
    )>,
    sim: Simulation,
    camera: presentation::DriverCamera,
    audio: audio::Audio,
    #[cfg(feature = "debug-api")]
    debug: debug_api::Debug,
    input: Input,
    selector: controls::VehicleSelector,
    previous: Option<Instant>,
    pending: Option<Instant>,
    accumulator: f64,
    samples: u32,
    elapsed: f32,
    physics: PhysicsWindow,
    stats: Stats,
}
impl Default for Client {
    fn default() -> Self {
        let mut sim = Simulation::with_setup(simulation::Setup::b600()).expect("valid B600 design");
        sim.travel(simulation::RoadKind::Arcade, 0.);
        Self {
            menu: menu::Menu::default(),
            pan: atlas::Pan::default(),
            stick_response: StickResponse::default(),
            sim,
            renderer: None,
            archives: Vec::new(),
            camera: Default::default(),
            audio: Default::default(),
            #[cfg(feature = "debug-api")]
            debug: Default::default(),
            input: Default::default(),
            selector: Default::default(),
            previous: None,
            pending: None,
            accumulator: 0.,
            samples: 0,
            elapsed: 0.,
            physics: Default::default(),
            stats: Default::default(),
        }
    }
}

impl Client {
    fn init(&mut self, target: impl Into<wgpu::SurfaceTarget<'static>>, w: u32, h: u32) {
        #[cfg(not(target_os = "android"))]
        if self.menu.file.is_none()
            && let Some(path) = menu::settings_folder()
        {
            self.load_settings(path);
        }
        self.renderer = Some(
            pollster::block_on(Renderer::new(target, w, h, &self.sim.track))
                .expect("Graphics initialization"),
        );
        self.attach_buildings();
        self.suspend();
    }
    fn attach_buildings(&mut self) {
        self.archives.retain(|(key, _)| key.strong_count() > 0);
        if let (Some(renderer), Some(map)) = (&mut self.renderer, &self.sim.track.map)
            && let Some((_, files)) = self
                .archives
                .iter()
                .find(|(key, _)| std::ptr::eq(key.as_ptr(), &**map))
        {
            renderer.attach_buildings(files.clone());
        }
    }
    fn suspend(&mut self) {
        self.audio.suspend();
        self.pan = Default::default();
        self.camera.center();
        self.input = Input::default();
        self.selector = Default::default();
        #[cfg(feature = "debug-api")]
        {
            self.debug.release();
            self.agent_menu();
        }
        #[cfg(target_os = "android")]
        let _ = panel::take_tap();
        self.menu.cancel_confirmation();
        self.previous = None;
        self.pending = None;
        self.accumulator = 0.;
        self.samples = 0;
        self.elapsed = 0.;
        self.physics = PhysicsWindow::default();
        self.stats = Stats::default();
    }
    fn set_input(&mut self, input: Input) {
        if self.paused() {
            return;
        }
        if input != self.input {
            self.pending = Some(Instant::now());
            self.input = input;
        }
    }
    fn toggle_stick_response(&mut self) {
        if self.paused() || self.stats.agent_control {
            return;
        }
        #[cfg(feature = "debug-api")]
        if self.debug.agent_active() {
            return;
        }
        self.stick_response = match self.stick_response {
            StickResponse::Progressive => StickResponse::Linear,
            StickResponse::Linear => StickResponse::Progressive,
        };
    }
    fn vehicle_buttons(&mut self, left: bool, right: bool, hat: f32) {
        let direction = self.selector.edge(left, right, hat);
        if self.paused() || direction == 0 || self.stats.agent_control {
            return;
        }
        #[cfg(feature = "debug-api")]
        if self.debug.agent_active() {
            return;
        }
        self.sim
            .select_vehicle(self.sim.setup().base.cycle(direction));
        self.camera.center();
        // Start the first frame at rest, without stepping the new car for
        // time that belonged to the previous one.
        self.previous = None;
        self.pending = None;
        self.accumulator = 0.;
    }
    /// A skipped surface can return immediately. Let the event loop wait for it.
    fn frame(&mut self, foreground: bool) -> bool {
        if self.renderer.is_none() {
            return false;
        }
        #[cfg(target_os = "android")]
        if let Some((row, delta)) = panel::take_tap()
            && self.stats.lower_panel
            && foreground
        {
            self.menu_tap(row, delta);
        }
        #[cfg(feature = "debug-api")]
        {
            self.debug
                .physics_stats(self.stats.physics_hz, self.stats.step_ms);
            self.debug.menu = self.menu.debug_state(self.stats.lower_panel);
            let previous_track = std::sync::Arc::as_ptr(&self.sim.track);
            self.debug
                .poll(&mut self.sim, self.stats.fps, self.stats.frame_ms);
            // Restoring a diagnostic snapshot can bring back a different world.
            if previous_track != std::sync::Arc::as_ptr(&self.sim.track) {
                self.sync_track();
            }
            self.stats.agent_control = self.debug.agent_active();
            self.agent_menu();
        }
        let paused = self.paused();
        let renderer = self.renderer.as_mut().expect("active surface");
        self.stats.stick_response = self.stick_response;
        renderer.view.fov_percent = self.menu.prefs.fov_percent;
        renderer.view.chase_percent = self.menu.prefs.chase_percent;
        self.menu.prefs.graphics = renderer.set_graphics(self.menu.prefs.graphics);
        self.stats.menu = self
            .menu
            .view(renderer.msaa_supported(), renderer.af_supported());
        let now = Instant::now();
        let dt = self
            .previous
            .replace(now)
            .map_or(0., |t| now.duration_since(t).as_secs_f64());
        if self.sim.atlas.open && foreground && !self.stats.agent_control {
            self.pan.advance(&mut self.sim, dt.min(0.1) as f32);
        }
        if !paused {
            self.camera.update(&mut renderer.view, dt.min(0.1) as f32);
        }
        #[cfg(feature = "debug-api")]
        let (rate, input) = {
            if self.stats.agent_control {
                self.camera.center();
                renderer.view.camera = self.debug.camera;
                renderer.view.look = self.debug.look;
            }
            renderer.view.overlay = self.debug.overlay;
            renderer.view.eye = self.debug.eye;
            renderer.view.target = self.debug.target;
            if let Some(tx) = self.debug.take_screenshot() {
                renderer.request_screenshot(tx);
            }
            (self.debug.speed(), self.debug.peek(self.input))
        };
        #[cfg(not(feature = "debug-api"))]
        let (rate, input) = (1., self.input);
        #[cfg(feature = "debug-api")]
        let physics_start = Instant::now();
        let running = foreground || self.stats.agent_control;
        if running && !paused {
            self.accumulator += dt.min(0.1) * rate;
        }
        while !paused && self.accumulator >= STEP {
            #[cfg(feature = "debug-api")]
            let input = self.debug.input(self.input);
            let tick_start = Instant::now();
            self.sim.tick(input);
            self.physics.record(tick_start.elapsed());
            self.accumulator -= STEP;
            if let Some(t) = self.pending.take() {
                self.stats.input_ms = Some(now.duration_since(t).as_secs_f32() * 1000.);
            }
        }
        self.physics.finish_frame(dt, &mut self.stats);
        #[cfg(target_os = "android")]
        {
            self.stats.lower_panel = panel::publish(&self.sim, &self.stats, now);
        }
        #[cfg(feature = "debug-api")]
        let render_start = Instant::now();
        self.audio.update(
            &self.sim,
            input,
            foreground && rate > 0. && !paused && self.menu.prefs.sound,
        );
        #[cfg(feature = "debug-api")]
        {
            let (stream, skid) = self.audio.status();
            self.debug
                .feedback(renderer.view.camera, renderer.view.look, stream, skid);
        }
        let result = renderer.draw(&self.sim, input, &self.stats);
        let skipped = matches!(&result, FrameResult::Skipped);
        self.elapsed += dt as f32;
        match result {
            FrameResult::Presented => {
                self.samples += 1;
                #[cfg(feature = "debug-api")]
                {
                    let (draws, triangles) = renderer.geometry_stats();
                    self.debug.frame_stats(
                        draws,
                        triangles,
                        (render_start - physics_start).as_secs_f32() * 1000.,
                        render_start.elapsed().as_secs_f32() * 1000.,
                    );
                }
            }
            FrameResult::Lost => self.renderer = None,
            FrameResult::Skipped => {}
        }
        if self.elapsed >= 0.5 {
            self.stats.fps = self.samples as f32 / self.elapsed;
            self.stats.frame_ms = if self.samples > 0 {
                1000. / self.stats.fps
            } else {
                0.
            };
            self.samples = 0;
            self.elapsed = 0.;
        }
        skipped
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use simulation::Base;

    #[test]
    fn switching_cars_stops_at_the_same_track_distance_and_respects_ownership() {
        let mut game = Client::default();
        game.sim.teleport(720., 18.);
        game.previous = Some(Instant::now());
        game.accumulator = STEP / 2.;
        game.stats.agent_control = true;
        game.vehicle_buttons(false, true, 0.);
        game.stats.agent_control = false;
        game.vehicle_buttons(false, true, 1.);
        assert_eq!(game.sim.setup().base, Base::B600);
        assert_eq!(game.sim.car.speed, 18.);
        game.vehicle_buttons(false, false, 0.);
        game.vehicle_buttons(false, true, 0.);
        assert_eq!(game.sim.setup().base, Base::Supercar);
        assert_eq!(game.sim.car.distance, 720.);
        assert_eq!(game.sim.car.speed, 0.);
        assert!(game.previous.is_none() && game.accumulator == 0.);
        game.suspend();
        game.vehicle_buttons(false, false, -1.);
        assert_eq!(game.sim.setup().base, Base::B600);
    }

    #[test]
    fn physics_counts_steps_not_frames_and_weights_cost_per_step() {
        let mut meter = PhysicsWindow::default();
        let mut stats = Stats::default();
        for _ in 0..90 {
            meter.record(Duration::from_micros(2));
        }
        meter.finish_frame(0.75, &mut stats);
        assert!(stats.step_ms.is_none());
        for _ in 0..30 {
            meter.record(Duration::from_micros(6));
        }
        meter.finish_frame(0.25, &mut stats);
        assert_eq!(stats.physics_hz, 120.);
        assert!((stats.step_ms.unwrap() - 0.003).abs() < 1e-7);
        meter.record(Duration::from_micros(3));
        meter.finish_frame(2., &mut stats);
        assert_eq!(stats.physics_hz, 0.5);
        meter.finish_frame(1., &mut stats);
        assert_eq!(stats.physics_hz, 0.);
        assert!(stats.step_ms.is_none());
    }

    #[test]
    fn suspend_releases_controls_and_preserves_motion() {
        let mut game = Client::default();
        game.set_input(Input {
            gas: 1.,
            steer: -0.7,
            ..Input::default()
        });
        for _ in 0..30 {
            game.sim.tick(game.input);
        }
        let speed = game.sim.car.speed;
        assert!(speed > 0.);
        game.previous = Some(Instant::now());
        game.accumulator = STEP / 2.;
        game.physics.record(Duration::from_micros(4));
        game.suspend();
        assert_eq!(game.physics.steps, 0);
        assert_eq!(game.sim.car.speed, speed);
        assert_eq!(game.input, Input::default());
        assert!(game.pending.is_none() && game.previous.is_none());
        assert_eq!(game.accumulator, 0.);
    }
}
