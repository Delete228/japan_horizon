use super::*;
use gilrs::{Axis, Button, Gilrs, GilrsBuilder};
use std::{collections::HashSet, sync::Arc};
use winit::{
    application::ApplicationHandler,
    dpi::LogicalSize,
    event::{ElementState, MouseButton, WindowEvent},
    event_loop::{ActiveEventLoop, ControlFlow, EventLoop},
    keyboard::{KeyCode as K, PhysicalKey},
    window::{Window, WindowId},
};

#[derive(Default)]
struct Desktop {
    game: Client,
    pacer: pacing::FramePacer,
    window: Option<Arc<Window>>,
    keys: HashSet<K>,
    pads: Option<Gilrs>,
    active: bool,
    camera_held: bool,
    menu: controls::MenuEdges,
    gate: controls::DriveGate,
    cursor: Option<(f64, f64)>,
    skidpad_held: bool,
    travel_held: bool,
    compare_held: bool,
}

fn buttons(keys: &HashSet<K>, pads: Option<&Gilrs>) -> controls::Pad {
    let mut pad = controls::Pad {
        left: keys.contains(&K::ArrowLeft),
        right: keys.contains(&K::ArrowRight),
        up: keys.contains(&K::ArrowUp),
        down: keys.contains(&K::ArrowDown),
        accept: keys.contains(&K::Enter) || keys.contains(&K::NumpadEnter),
        stick_click: keys.contains(&K::KeyG),
        map: keys.contains(&K::KeyM),
        jump: keys.contains(&K::KeyX),
        clear: keys.contains(&K::KeyY) || keys.contains(&K::Backspace),
        zoom_in: keys.contains(&K::Equal) || keys.contains(&K::NumpadAdd),
        zoom_out: keys.contains(&K::Minus) || keys.contains(&K::NumpadSubtract),
        ..Default::default()
    };
    if let Some((_, p)) = pads.and_then(|p| p.gamepads().next()) {
        pad.left |= p.is_pressed(Button::DPadLeft);
        pad.right |= p.is_pressed(Button::DPadRight);
        pad.up |= p.is_pressed(Button::DPadUp);
        pad.down |= p.is_pressed(Button::DPadDown);
        pad.x = p.value(Axis::DPadX);
        pad.y = -p.value(Axis::DPadY);
        pad.accept |= p.is_pressed(Button::South);
        pad.back = p.is_pressed(Button::East);
        pad.start = p.is_pressed(Button::Start);
        pad.map |= p.is_pressed(Button::Select);
        pad.jump |= p.is_pressed(Button::West);
        pad.clear |= p.is_pressed(Button::North);
        pad.zoom_in |= p.is_pressed(Button::RightTrigger);
        pad.zoom_out |= p.is_pressed(Button::LeftTrigger);
        pad.sticks(
            [p.value(Axis::LeftStickX), -p.value(Axis::LeftStickY)],
            [p.value(Axis::RightStickX), -p.value(Axis::RightStickY)],
        );
        pad.stick_click |= p.is_pressed(Button::LeftThumb);
    }
    pad
}

impl Desktop {
    fn frame_limit(&self) -> u16 {
        // Keep the debug endpoint responsive in the background without spinning.
        let limit = self.game.menu.prefs.fps_limit;
        if !self.active && (limit == 0 || limit > 60) {
            60
        } else {
            limit
        }
    }

    fn controls(&mut self) {
        let epoch = self.game.input_epoch();
        let mut input = Input::default();
        let mut camera = false;
        let mut look = (0., 0.);
        let mut skidpad = false;
        let mut travel = false;
        let mut compare = false;
        if let Some(pads) = &mut self.pads {
            // Catch taps whose press and release arrive between two frames.
            while pads.next_event().is_some() {
                self.menu
                    .route(&mut self.game, buttons(&self.keys, Some(pads)), true);
            }
        }
        self.menu.route(
            &mut self.game,
            buttons(&self.keys, self.pads.as_ref()),
            true,
        );
        if let Some((_, pad)) = self.pads.as_ref().and_then(|pads| pads.gamepads().next()) {
            let value = |b| pad.button_data(b).map_or(0., |d| d.value());
            input = self.game.stick_response.gamepad(
                pad.value(Axis::LeftStickX),
                value(Button::RightTrigger2),
                value(Button::LeftTrigger2),
                pad.is_pressed(Button::South),
            );
            skidpad = pad.is_pressed(Button::West);
            travel = pad.is_pressed(Button::North);
            compare = pad.is_pressed(Button::LeftTrigger);
            camera = pad.is_pressed(Button::RightTrigger);
            look = (pad.value(Axis::RightStickX), pad.value(Axis::RightStickY));
        }
        // Select and X can arrive in a single event batch. A map teleport
        // must not also fire the driving shortcut for the skidpad.
        if epoch == self.game.input_epoch() && !self.game.stats.agent_control && !self.game.paused()
        {
            if skidpad && !self.skidpad_held {
                controls::skidpad(&mut self.game.sim);
            }
            if travel && !self.travel_held {
                self.game.sim.next_destination();
            }
            if compare && !self.compare_held {
                controls::compare_steering(&mut self.game.sim);
            }
            if camera && !self.camera_held {
                self.game.camera.cycle();
            }
            let held = |key| self.keys.contains(&key) as i8 as f32;
            let keyboard = (held(K::KeyL) - held(K::KeyJ), held(K::KeyI) - held(K::KeyK));
            if keyboard != (0., 0.) {
                look = keyboard;
            }
        }
        self.camera_held = camera;
        self.travel_held = travel;
        self.compare_held = compare;
        self.skidpad_held = skidpad;
        let down = |a, b| self.keys.contains(&a) || self.keys.contains(&b);
        if down(K::KeyW, K::ArrowUp) {
            input.gas = 1.;
        }
        if down(K::KeyS, K::ArrowDown) {
            input.brake = 1.;
        }
        if self.keys.contains(&K::Space) {
            input.handbrake = 1.;
        }
        let direction = self.keys.contains(&K::KeyD) as i8 - self.keys.contains(&K::KeyA) as i8;
        if direction != 0 {
            input.steer = direction as f32;
        }
        self.gate.apply(&mut self.game, input, look);
    }

    fn key(&mut self, key: K, pressed: bool) {
        if !pressed {
            self.keys.remove(&key);
        } else if self.keys.insert(key) && !self.game.stats.agent_control {
            if key == K::Escape {
                let action = if self.game.paused() {
                    MenuButton::Back
                } else {
                    MenuButton::Start
                };
                self.game.menu_button(action);
            } else if !self.game.paused() {
                match key {
                    K::KeyC => self.game.camera.cycle(),
                    K::KeyV => controls::compare_steering(&mut self.game.sim),
                    K::KeyR => self.game.sim.reset(),
                    K::KeyT => controls::skidpad(&mut self.game.sim),
                    K::KeyY => self.game.sim.next_destination(),
                    _ => {}
                }
            }
        }
        self.controls();
    }
}
impl ApplicationHandler for Desktop {
    fn resumed(&mut self, events: &ActiveEventLoop) {
        let win = self.window.get_or_insert_with(|| {
            Arc::new(
                events
                    .create_window(
                        Window::default_attributes()
                            .with_title(concat!("Japan Horizon   /   ", env!("CARGO_PKG_VERSION")))
                            .with_inner_size(LogicalSize::new(1120., 630.)),
                    )
                    .expect("Desktop window"),
            )
        });
        // A background debug launch can emit an initial Focused(false) without
        // ever gaining focus. Only a real loss should release the startup lease.
        self.active = win.has_focus();
        self.pacer = Default::default();
        win.request_redraw();
    }
    fn about_to_wait(&mut self, events: &ActiveEventLoop) {
        events.set_control_flow(ControlFlow::Wait);
        if (self.active || cfg!(feature = "debug-api"))
            && let Some(win) = &self.window
        {
            let size = win.inner_size();
            if size.width == 0 || size.height == 0 {
                return;
            }
            if let Some(due) = self.pacer.deadline(self.frame_limit())
                && due > Instant::now()
            {
                events.set_control_flow(ControlFlow::WaitUntil(due));
            } else {
                win.request_redraw();
            }
        }
    }
    fn window_event(&mut self, events: &ActiveEventLoop, _: WindowId, event: WindowEvent) {
        let Some(win) = self.window.clone() else {
            return;
        };
        match event {
            WindowEvent::CloseRequested => events.exit(),
            WindowEvent::Focused(active) => {
                if self.active && !active {
                    self.keys.clear();
                    self.cursor = None;
                    self.gate.disarm();
                    self.game.suspend();
                }
                if !self.active
                    && active
                    && let Some(pads) = &mut self.pads
                {
                    // Ignore background taps and wait for a held pad to center.
                    while pads.next_event().is_some() {}
                    self.menu
                        .route(&mut self.game, buttons(&self.keys, Some(pads)), false);
                    if let Some((_, p)) = pads.gamepads().next() {
                        self.skidpad_held = p.is_pressed(Button::West);
                        self.travel_held = p.is_pressed(Button::North);
                        self.compare_held = p.is_pressed(Button::LeftTrigger);
                        self.camera_held = p.is_pressed(Button::RightTrigger);
                    }
                }
                self.active = active;
                self.pacer = Default::default();
                if active {
                    win.request_redraw();
                }
            }
            WindowEvent::Resized(size) => {
                if let Some(r) = &mut self.game.renderer {
                    r.resize(size.width, size.height);
                }
                win.request_redraw();
            }
            WindowEvent::KeyboardInput {
                event,
                is_synthetic,
                ..
            } if self.active => {
                if let PhysicalKey::Code(key) = event.physical_key {
                    let pressed = event.state == ElementState::Pressed;
                    if !pressed || (!event.repeat && !is_synthetic) {
                        self.key(key, pressed);
                    }
                }
            }
            WindowEvent::CursorMoved { position, .. } => {
                self.cursor = Some((position.x, position.y))
            }
            WindowEvent::CursorLeft { .. } => self.cursor = None,
            WindowEvent::MouseInput {
                state: ElementState::Pressed,
                button: MouseButton::Left,
                ..
            } if self.active && !self.game.stats.agent_control => {
                let size = win.inner_size();
                let (w, h) = (size.width as f32, size.height as f32);
                if let Some((x, y)) = self.cursor
                    && w > 0.
                    && h > 0.
                {
                    if self.game.menu.open {
                        if let Some((row, delta)) =
                            presentation::pause_hit(x as f32 / w, y as f32 / h)
                        {
                            self.game.menu_tap(row, delta);
                        }
                    } else if let Some(hit) =
                        presentation::map_hit(&self.game.sim.atlas, [w, h], [x as f32, y as f32])
                    {
                        self.game.map_action(hit);
                    }
                    self.controls();
                }
            }
            WindowEvent::RedrawRequested => {
                let size = win.inner_size();
                if size.width == 0 || size.height == 0 {
                    return;
                }
                if self
                    .pacer
                    .deadline(self.frame_limit())
                    .is_some_and(|due| due > Instant::now())
                {
                    return;
                }
                if self.game.renderer.is_none() {
                    self.game.init(win.clone(), size.width, size.height);
                }
                if self.active {
                    self.controls();
                }
                let start = Instant::now();
                let skipped = self.game.frame(self.active);
                self.pacer.finish(start, self.frame_limit(), skipped);
            }
            _ => {}
        }
    }
}

fn pilot_from_args(
    mut args: impl Iterator<Item = std::ffi::OsString>,
) -> Result<Option<simulation::Pilot>, &'static str> {
    use simulation::Pilot;
    if !args.any(|arg| arg == "--pilot") {
        return Ok(None);
    }
    let id = args.next();
    Pilot::ALL
        .into_iter()
        .find(|p| Some(std::ffi::OsStr::new(p.id())) == id.as_deref())
        .map(Some)
        .ok_or("Expected --pilot with akihabara, haruna-a, haruna-b, haruna-b2 or haruna-b2-wide")
}

pub fn run() {
    let pilot = pilot_from_args(std::env::args_os().skip(1)).unwrap_or_else(|error| {
        eprintln!("{error}");
        std::process::exit(2)
    });
    let mut app = Desktop {
        pads: GilrsBuilder::new().with_default_filters(false).build().ok(),
        ..Default::default()
    };
    if let Some(kind) = pilot {
        app.game.sim = Simulation::with_pilot(kind);
    }
    EventLoop::new()
        .unwrap()
        .run_app(&mut app)
        .expect("Event loop");
}

#[cfg(test)]
mod tests {
    use super::*;
    use simulation::Base;

    #[test]
    fn only_explicit_known_pilots_replace_the_default() {
        let parse = |values: &[&str]| pilot_from_args(values.iter().map(std::ffi::OsString::from));
        assert_eq!(parse(&[]), Ok(None));
        for pilot in simulation::Pilot::ALL {
            assert_eq!(parse(&["--pilot", pilot.id()]), Ok(Some(pilot)));
        }
        assert_eq!(
            parse(&["--pilot", "haruna-b2-wide"]),
            Ok(Some(simulation::Pilot::HarunaB2Wide))
        );
        assert!(parse(&["--pilot"]).is_err());
        assert!(parse(&["--pilot", "akihabara2"]).is_err());
    }

    #[test]
    fn background_frames_respect_lower_caps_and_restore_the_foreground_limit() {
        let mut app = Desktop::default();
        assert_eq!(app.frame_limit(), 60);
        app.game.menu.prefs.fps_limit = 30;
        assert_eq!(app.frame_limit(), 30);
        app.game.menu.prefs.fps_limit = 120;
        assert_eq!(app.frame_limit(), 60);
        app.active = true;
        assert_eq!(app.frame_limit(), 120);
    }

    #[test]
    fn stick_curve_is_independent_of_smoothing_and_car_selection() {
        let mut app = Desktop::default();
        app.key(K::KeyV, true);
        assert!(app.game.sim.tune.smooth_steering);
        assert_eq!(app.game.stick_response, StickResponse::Progressive);
        app.key(K::KeyG, true);
        app.key(K::KeyG, true);
        app.key(K::KeyG, false);
        assert!(app.game.sim.tune.smooth_steering);
        assert_eq!(app.game.stick_response, StickResponse::Linear);
        app.key(K::ArrowRight, true);
        assert_eq!(app.game.sim.setup().base, Base::Supercar);
        assert_eq!(app.game.stick_response, StickResponse::Linear);
        app.game.suspend();
        assert_eq!(app.game.stick_response, StickResponse::Linear);
        app.key(K::KeyG, true);
        assert_eq!(app.game.stick_response, StickResponse::Progressive);
    }

    #[test]
    fn pause_routes_arrows_and_preserves_position_until_a_fresh_drive_press() {
        let mut app = Desktop::default();
        app.game.sim.next_destination();
        let position = (app.game.sim.car.x, app.game.sim.car.z);
        app.key(K::KeyW, true);
        app.key(K::Escape, true);
        app.key(K::Escape, true);
        app.key(K::Escape, false);
        assert!(app.game.paused());
        assert_eq!(app.game.input, Input::default());
        for key in [K::KeyY, K::KeyR, K::KeyT, K::ArrowDown] {
            app.key(key, true);
            app.key(key, false);
        }
        app.key(K::ArrowRight, true);
        app.key(K::Escape, true);
        assert!(!app.game.paused());
        assert_eq!((app.game.sim.car.x, app.game.sim.car.z), position);
        assert_eq!(app.game.sim.setup().base, Base::B600);
        assert_eq!(app.game.input, Input::default());
        app.key(K::KeyW, false);
        app.key(K::KeyW, true);
        assert_eq!(app.game.input.gas, 1.);
    }

    #[test]
    fn keyboard_map_controls_do_not_drive_or_change_the_selected_car() {
        let mut app = Desktop::default();
        let base = app.game.sim.setup().base;
        app.key(K::KeyM, true);
        app.key(K::KeyM, false);
        let centre = app.game.sim.atlas.centre;
        app.key(K::ArrowRight, true);
        app.game.pan.advance(&mut app.game.sim, 0.1);
        app.key(K::ArrowRight, false);
        let selected = app.game.sim.atlas.centre;
        assert!(selected[0] > centre[0]);
        app.key(K::Equal, true);
        assert_eq!(app.game.sim.atlas.zoom, 2.);
        assert_eq!(app.game.sim.atlas.centre, selected);
        app.key(K::Enter, true);
        assert!(app.game.sim.atlas.target.is_some());
        app.key(K::Backspace, true);
        assert!(app.game.sim.atlas.target.is_none());
        app.key(K::Escape, true);
        assert!(!app.game.paused());
        assert_eq!(app.game.sim.setup().base, base);
        assert_eq!([app.game.sim.car.x, app.game.sim.car.z], centre);
    }

    #[test]
    fn arrows_cycle_without_steering_and_wasd_still_drives() {
        let mut app = Desktop::default();
        app.keys.insert(K::ArrowLeft);
        app.controls();
        app.controls();
        assert_eq!(app.game.sim.setup().base, Base::Drift);
        assert_eq!(app.game.input.steer, 0.);
        app.keys.clear();
        app.controls();
        app.keys.extend([K::ArrowRight, K::KeyA, K::KeyW]);
        app.controls();
        assert_eq!(app.game.sim.setup().base, Base::B600);
        assert_eq!(app.game.input.steer, -1.);
        assert_eq!(app.game.input.gas, 1.);
        app.keys.clear();
        app.keys.extend([K::KeyD, K::KeyS]);
        app.controls();
        assert_eq!(app.game.input.steer, 1.);
        assert_eq!(app.game.input.brake, 1.);
    }
}
