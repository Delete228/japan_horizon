use super::*;
use android_activity::{
    AndroidApp, InputStatus, MainEvent, PollEvent, WindowManagerFlags,
    input::{Axis, InputEvent, KeyAction, Keycode, MotionAction, Source},
};
use controls::mobile::{Controls, Zone, zone};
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

// Android source flags may combine the joystick, keyboard and gamepad bits.
fn from_controller(source: Source) -> bool {
    let bits = u32::from(source);
    [Source::Gamepad, Source::Joystick].into_iter().any(|s| {
        let mask = u32::from(s);
        bits & mask == mask
    })
}

fn input(
    game: &mut Client,
    state: &mut Controls,
    event: &InputEvent<'_>,
    w: f32,
    h: f32,
) -> InputStatus {
    let local = !game.stats.agent_control;
    match event {
        InputEvent::MotionEvent(m) if from_controller(m.source()) => {
            let Some(p) = m.pointers().next() else {
                return InputStatus::Unhandled;
            };
            state.hat_x = p.axis_value(Axis::HatX);
            if local {
                // Android maps the right stick to Z/RZ, positive down.
                game.camera
                    .stick(p.axis_value(Axis::Z), -p.axis_value(Axis::Rz));
            }
            state.x = p.axis_value(Axis::X);
            state
                .gas
                .motion(p.axis_value(Axis::Rtrigger).max(p.axis_value(Axis::Gas)));
            state
                .brake
                .motion(p.axis_value(Axis::Ltrigger).max(p.axis_value(Axis::Brake)));
        }
        InputEvent::MotionEvent(m) if m.source() == Source::Touchscreen => {
            state.touch = Input::default();
            if !matches!(m.action(), MotionAction::Cancel | MotionAction::Up) {
                for p in m.pointers() {
                    let action_pointer = p.pointer_index() == m.pointer_index();
                    if m.action() == MotionAction::PointerUp && action_pointer {
                        continue;
                    }
                    let tap = local
                        && action_pointer
                        && matches!(m.action(), MotionAction::Down | MotionAction::PointerDown);
                    match zone(p.x() / w, p.y() / h) {
                        Zone::Camera if tap => game.camera.cycle(),
                        Zone::Reset if tap => game.sim.reset(),
                        Zone::Skidpad if tap => controls::skidpad(&mut game.sim),
                        Zone::Travel if tap => game.sim.next_destination(),
                        Zone::Compare if tap => controls::compare_steering(&mut game.sim),
                        Zone::Steer(v) => state.touch.steer = v,
                        Zone::Gas => state.touch.gas = 1.,
                        Zone::Brake => state.touch.brake = 1.,
                        Zone::Handbrake => state.touch.handbrake = 1.,
                        _ => {}
                    }
                }
            }
        }
        InputEvent::KeyEvent(k) => {
            let pressed = k.action() == KeyAction::Down;
            let tap = local && pressed && k.repeat_count() == 0;
            match k.key_code() {
                Keycode::DpadLeft | Keycode::DpadRight => {
                    if pressed && k.repeat_count() != 0 {
                        return InputStatus::Handled;
                    }
                    if k.key_code() == Keycode::DpadLeft {
                        state.vehicle_left = pressed;
                    } else {
                        state.vehicle_right = pressed;
                    }
                }
                Keycode::DpadUp => state.up = pressed,
                Keycode::DpadDown => state.down = pressed,
                Keycode::ButtonR2 => state.gas.down = pressed,
                Keycode::ButtonL2 => state.brake.down = pressed,
                Keycode::ButtonA => state.handbrake = pressed,
                // Unhandled B can fall through to Android's Back action. Consume both
                // edges of B, including Back mapped by a gamepad. Keep system Back.
                Keycode::ButtonB => return InputStatus::Handled,
                Keycode::Back if from_controller(k.source()) => {
                    return InputStatus::Handled;
                }
                Keycode::ButtonR1 => {
                    if tap {
                        game.camera.cycle();
                    }
                }
                Keycode::ButtonL1 => {
                    if tap {
                        controls::compare_steering(&mut game.sim);
                    }
                }
                Keycode::ButtonStart => {
                    if tap {
                        game.sim.reset();
                    }
                }
                Keycode::ButtonX => {
                    if tap {
                        controls::skidpad(&mut game.sim);
                    }
                }
                Keycode::ButtonY => {
                    if tap {
                        game.sim.next_destination();
                    }
                }
                _ => return InputStatus::Unhandled,
            }
        }
        _ => return InputStatus::Unhandled,
    }
    game.vehicle_buttons(state.vehicle_left, state.vehicle_right, state.hat_x);
    game.set_input(state.input());
    InputStatus::Handled
}

#[unsafe(no_mangle)]
fn android_main(app: AndroidApp) {
    app.set_window_flags(WindowManagerFlags::FULLSCREEN, WindowManagerFlags::empty());
    let mut game = Client::default();
    let mut state = Controls::default();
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
                    state = Controls::default();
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
                    state = Controls::default();
                }
                MainEvent::Pause => {
                    resumed = false;
                    game.suspend();
                    state = Controls::default();
                }
                MainEvent::InputAvailable => {
                    if let Ok(mut events) = app.input_events_iter() {
                        while events.next(|e| {
                            if focused && resumed && has_window && w > 1 && h > 1 {
                                input(&mut game, &mut state, e, w as f32, h as f32)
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
                state = Controls::default();
            }
            (w, h) = size;
            game.frame(true);
        }
    }
}
