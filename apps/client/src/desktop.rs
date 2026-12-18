use super::*;
use gilrs::{Axis, Button, Gilrs, GilrsBuilder};
use std::{collections::HashSet, sync::Arc};
use winit::{
    application::ApplicationHandler,
    dpi::LogicalSize,
    event::{ElementState, WindowEvent},
    event_loop::{ActiveEventLoop, EventLoop},
    keyboard::{KeyCode as K, PhysicalKey},
    window::{Window, WindowId},
};

#[derive(Default)]
struct Desktop {
    game: Client,
    window: Option<Arc<Window>>,
    keys: HashSet<K>,
    pads: Option<Gilrs>,
    active: bool,
    camera_held: bool,
    reset_held: bool,
    skidpad_held: bool,
    travel_held: bool,
    compare_held: bool,
}

fn vehicle_buttons(keys: &HashSet<K>, pads: Option<&Gilrs>) -> (bool, bool, f32) {
    let mut left = keys.contains(&K::ArrowLeft);
    let mut right = keys.contains(&K::ArrowRight);
    let mut hat = 0.;
    if let Some((_, pad)) = pads.and_then(|p| p.gamepads().next()) {
        left |= pad.is_pressed(Button::DPadLeft);
        right |= pad.is_pressed(Button::DPadRight);
        hat = pad.value(Axis::DPadX);
    }
    (left, right, hat)
}

impl Desktop {
    fn controls(&mut self) {
        let mut input = Input::default();
        let mut camera = false;
        let mut look = (0., 0.);
        let mut reset = false;
        let mut skidpad = false;
        let mut travel = false;
        let mut compare = false;
        if let Some(pads) = &mut self.pads {
            // Catch taps whose press and release arrive between two frames.
            while pads.next_event().is_some() {
                let (left, right, hat) = vehicle_buttons(&self.keys, Some(pads));
                self.game.vehicle_buttons(left, right, hat);
            }
            if let Some((_, pad)) = pads.gamepads().next() {
                let value = |b| pad.button_data(b).map_or(0., |d| d.value());
                input = controls::gamepad(
                    pad.value(Axis::LeftStickX),
                    value(Button::RightTrigger2),
                    value(Button::LeftTrigger2),
                    value(Button::South),
                );
                skidpad = pad.is_pressed(Button::West);
                travel = pad.is_pressed(Button::North);
                compare = pad.is_pressed(Button::LeftTrigger);
                reset = pad.is_pressed(Button::Start);
                camera = pad.is_pressed(Button::RightTrigger);
                look = (pad.value(Axis::RightStickX), pad.value(Axis::RightStickY));
            }
        }
        let (left, right, hat) = vehicle_buttons(&self.keys, self.pads.as_ref());
        self.game.vehicle_buttons(left, right, hat);
        if !self.game.stats.agent_control && reset && !self.reset_held {
            self.game.sim.reset();
        }
        if !self.game.stats.agent_control && skidpad && !self.skidpad_held {
            controls::skidpad(&mut self.game.sim);
        }
        if !self.game.stats.agent_control {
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
            self.game.camera.stick(look.0, look.1);
        }
        self.camera_held = camera;
        self.travel_held = travel;
        self.compare_held = compare;
        self.skidpad_held = skidpad;
        self.reset_held = reset;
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
        self.game.set_input(input);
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
        win.request_redraw();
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
                    self.game.suspend();
                }
                if !self.active
                    && active
                    && let Some(pads) = &mut self.pads
                {
                    // Ignore background taps and wait for a held pad to centre.
                    while pads.next_event().is_some() {}
                    let (left, right, hat) = vehicle_buttons(&self.keys, Some(pads));
                    self.game.selector.edge(left, right, hat);
                }
                self.active = active;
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
                    if event.state == ElementState::Pressed {
                        match key {
                            K::Escape => events.exit(),
                            K::ArrowLeft | K::ArrowRight if event.repeat || is_synthetic => return,
                            K::KeyC if !self.game.stats.agent_control && !event.repeat => {
                                self.game.camera.cycle()
                            }
                            K::KeyV
                                if !self.game.stats.agent_control
                                    && !event.repeat
                                    && !is_synthetic =>
                            {
                                controls::compare_steering(&mut self.game.sim)
                            }
                            K::KeyR if !self.game.stats.agent_control && !event.repeat => {
                                self.game.sim.reset()
                            }
                            K::KeyT if !self.game.stats.agent_control && !event.repeat => {
                                controls::skidpad(&mut self.game.sim)
                            }
                            K::KeyY
                                if !self.game.stats.agent_control
                                    && !event.repeat
                                    && !is_synthetic =>
                            {
                                self.game.sim.next_destination()
                            }
                            _ => {
                                self.keys.insert(key);
                            }
                        }
                    } else {
                        self.keys.remove(&key);
                    }
                    if self.active {
                        self.controls();
                    }
                }
            }
            WindowEvent::RedrawRequested => {
                let size = win.inner_size();
                if size.width == 0 || size.height == 0 {
                    return;
                }
                if self.game.renderer.is_none() {
                    self.game.init(win.clone(), size.width, size.height);
                }
                if self.active {
                    self.controls();
                }
                #[cfg(feature = "debug-api")]
                let start = Instant::now();
                self.game.frame(self.active);
                #[cfg(feature = "debug-api")]
                if !self.active {
                    // Keep the MCP endpoint responsive without spinning in the background.
                    let period = std::time::Duration::from_millis(16);
                    std::thread::sleep(period.saturating_sub(start.elapsed()));
                }
                if self.active || cfg!(feature = "debug-api") {
                    win.request_redraw();
                }
            }
            _ => {}
        }
    }
}

pub fn run() {
    let mut app = Desktop {
        pads: GilrsBuilder::new().with_default_filters(false).build().ok(),
        ..Default::default()
    };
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
