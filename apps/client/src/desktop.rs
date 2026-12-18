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
}
impl Desktop {
    fn controls(&mut self) {
        let mut input = Input::default();
        let mut camera = false;
        let mut look = (0., 0.);
        let mut reset = false;
        let mut skidpad = false;
        if let Some(pads) = &mut self.pads {
            while pads.next_event().is_some() {}
            if let Some((_, pad)) = pads.gamepads().next() {
                let value = |b| pad.button_data(b).map_or(0., |d| d.value());
                input = controls::gamepad(
                    pad.value(Axis::LeftStickX),
                    value(Button::RightTrigger2),
                    value(Button::LeftTrigger2),
                    value(Button::South),
                );
                skidpad = pad.is_pressed(Button::West);
                reset = pad.is_pressed(Button::Start);
                camera = pad.is_pressed(Button::RightTrigger);
                look = (pad.value(Axis::RightStickX), pad.value(Axis::RightStickY));
            }
        }
        if !self.game.stats.agent_control && reset && !self.reset_held {
            self.game.sim.reset();
        }
        if !self.game.stats.agent_control && skidpad && !self.skidpad_held {
            controls::skidpad(&mut self.game.sim);
        }
        if !self.game.stats.agent_control {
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
        let direction = down(K::KeyD, K::ArrowRight) as i8 - down(K::KeyA, K::ArrowLeft) as i8;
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
            WindowEvent::KeyboardInput { event, .. } => {
                if let PhysicalKey::Code(key) = event.physical_key {
                    if event.state == ElementState::Pressed {
                        match key {
                            K::Escape => events.exit(),
                            K::KeyC if !self.game.stats.agent_control && !event.repeat => {
                                self.game.camera.cycle()
                            }
                            K::KeyR if !self.game.stats.agent_control && !event.repeat => {
                                self.game.sim.reset()
                            }
                            K::KeyT if !self.game.stats.agent_control && !event.repeat => {
                                controls::skidpad(&mut self.game.sim)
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
