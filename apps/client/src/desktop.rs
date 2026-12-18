use super::*;
use gilrs::{Axis, Button, Gilrs};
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
}
impl Desktop {
    fn controls(&mut self) {
        let mut input = Input::default();
        if let Some(pads) = &mut self.pads {
            while pads.next_event().is_some() {}
            if let Some((_, pad)) = pads.gamepads().next() {
                input.steer = pad.value(Axis::LeftStickX);
                let value = |b| pad.button_data(b).map_or(0., |d| d.value());
                input.gas = value(Button::RightTrigger2);
                input.brake = value(Button::LeftTrigger2);
            }
        }
        let down = |a, b| self.keys.contains(&a) || self.keys.contains(&b);
        if down(K::KeyW, K::ArrowUp) {
            input.gas = 1.;
        }
        if down(K::KeyS, K::ArrowDown) || self.keys.contains(&K::Space) {
            input.brake = 1.;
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
                            .with_title("Japan Horizon   /   0.0")
                            .with_inner_size(LogicalSize::new(1120., 630.)),
                    )
                    .expect("Desktop window"),
            )
        });
        self.active = true;
        win.request_redraw();
    }
    fn window_event(&mut self, events: &ActiveEventLoop, _: WindowId, event: WindowEvent) {
        let Some(win) = self.window.clone() else {
            return;
        };
        match event {
            WindowEvent::CloseRequested => events.exit(),
            WindowEvent::Focused(active) => {
                self.active = active;
                self.keys.clear();
                self.game.suspend();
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
                            K::KeyR => self.game.probe = Probe::default(),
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
                self.game.frame();
                if self.active {
                    win.request_redraw();
                }
            }
            _ => {}
        }
    }
}
pub fn run() {
    let mut app = Desktop {
        pads: Gilrs::new().ok(),
        ..Default::default()
    };
    EventLoop::new()
        .unwrap()
        .run_app(&mut app)
        .expect("Event loop");
}
