use super::*;
use android_activity::{
    AndroidApp, InputStatus, MainEvent, PollEvent, WindowManagerFlags,
    input::{Axis, InputEvent, KeyAction, Keycode, MotionAction, Source},
};
use ndk::native_window::NativeWindow;
use std::time::Duration;
use wgpu::rwh::{DisplayHandle, HandleError, HasDisplayHandle, HasWindowHandle, WindowHandle};

struct Window(NativeWindow);
impl HasDisplayHandle for Window {
    fn display_handle(&self) -> Result<DisplayHandle<'_>, HandleError> {
        Ok(DisplayHandle::android())
    }
}
impl HasWindowHandle for Window {
    fn window_handle(&self) -> Result<WindowHandle<'_>, HandleError> {
        self.0.window_handle()
    }
}

fn input(game: &mut Client, event: &InputEvent<'_>, w: f32, h: f32) -> InputStatus {
    let mut state = game.input;
    match event {
        InputEvent::MotionEvent(m) if matches!(m.source(), Source::Joystick | Source::Gamepad) => {
            let Some(p) = m.pointers().next() else {
                return InputStatus::Unhandled;
            };
            state.steer = p.axis_value(Axis::X);
            state.gas = p.axis_value(Axis::Rtrigger).max(p.axis_value(Axis::Gas));
            state.brake = p.axis_value(Axis::Ltrigger).max(p.axis_value(Axis::Brake));
        }
        InputEvent::MotionEvent(m) if m.source() == Source::Touchscreen => {
            state = Input::default();
            if !matches!(m.action(), MotionAction::Cancel | MotionAction::Up) {
                for p in m.pointers() {
                    if m.action() == MotionAction::PointerUp
                        && p.pointer_index() == m.pointer_index()
                    {
                        continue;
                    }
                    let (x, y) = (p.x() / w, p.y() / h);
                    if x < 0.5 {
                        state.steer = ((x - 0.25) * 4.).clamp(-1., 1.);
                    } else if y < 0.5 {
                        state.brake = 1.;
                    } else {
                        state.gas = 1.;
                    }
                }
            }
        }
        InputEvent::KeyEvent(k) => {
            let pressed = k.action() == KeyAction::Down;
            let v = pressed as u8 as f32;
            match k.key_code() {
                Keycode::DpadLeft => state.steer = -v,
                Keycode::DpadRight => state.steer = v,
                Keycode::DpadUp | Keycode::ButtonA | Keycode::ButtonR2 => state.gas = v,
                Keycode::DpadDown | Keycode::ButtonB | Keycode::ButtonL2 => state.brake = v,
                Keycode::ButtonStart => {
                    if pressed {
                        game.probe = Probe::default();
                    }
                }
                _ => return InputStatus::Unhandled,
            }
        }
        _ => return InputStatus::Unhandled,
    }
    game.set_input(state);
    InputStatus::Handled
}

#[unsafe(no_mangle)]
fn android_main(app: AndroidApp) {
    app.set_window_flags(WindowManagerFlags::FULLSCREEN, WindowManagerFlags::empty());
    let mut game = Client::default();
    let (mut resumed, mut focused, mut alive, mut has_window) = (false, false, true, false);
    let (mut w, mut h) = (1, 1);
    while alive {
        let active = resumed && focused && has_window;
        app.poll_events(active.then_some(Duration::ZERO), |event| {
            let PollEvent::Main(event) = event else {
                return;
            };
            match event {
                MainEvent::InitWindow { .. } => has_window = true,
                MainEvent::TerminateWindow { .. } | MainEvent::Destroy => {
                    game.renderer = None;
                    game.suspend();
                    has_window = false;
                    if matches!(event, MainEvent::Destroy) {
                        alive = false;
                    }
                }
                MainEvent::Resume { .. } => resumed = true,
                MainEvent::GainedFocus => focused = true,
                MainEvent::LostFocus => {
                    focused = false;
                    game.suspend();
                }
                MainEvent::Pause => {
                    resumed = false;
                    game.suspend();
                }
                MainEvent::InputAvailable => {
                    if let Ok(mut events) = app.input_events_iter() {
                        while events.next(|e| {
                            if focused && resumed {
                                input(&mut game, e, w as f32, h as f32)
                            } else {
                                InputStatus::Unhandled
                            }
                        }) {}
                    }
                }
                _ => {}
            }
        });
        if alive
            && has_window
            && resumed
            && focused
            && let Some(window) = app.native_window()
        {
            let size = (window.width() as u32, window.height() as u32);
            if size.0 == 0 || size.1 == 0 {
                std::thread::sleep(Duration::from_millis(16));
                continue;
            }
            if let Some(r) = &mut game.renderer {
                if (w, h) != size {
                    r.resize(size.0, size.1);
                }
            } else {
                game.init(Window(window), size.0, size.1);
            }
            (w, h) = size;
            game.frame();
        }
    }
}
