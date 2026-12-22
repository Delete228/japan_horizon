use super::*;
use android_activity::{
    AndroidApp, InputStatus, MainEvent, PollEvent, WindowManagerFlags,
    input::{Axis, InputEvent, KeyAction, Keycode, MotionAction, Source},
};
use controls::mobile::{Controls, Zone, zone};
use jni::{
    JavaVM,
    objects::{JObject, JString, JValue},
};
use ndk::native_window::NativeWindow;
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
            state.pad.x = p.axis_value(Axis::HatX);
            state.pad.y = p.axis_value(Axis::HatY);
            // Android maps the right stick to Z/RZ, positive down.
            state.look = (p.axis_value(Axis::Z), -p.axis_value(Axis::Rz));
            state.x = p.axis_value(Axis::X);
            state.pad.sticks(
                [state.x, p.axis_value(Axis::Y)],
                [state.look.0, -state.look.1],
            );
            state
                .gas
                .motion(p.axis_value(Axis::Rtrigger).max(p.axis_value(Axis::Gas)));
            state
                .brake
                .motion(p.axis_value(Axis::Ltrigger).max(p.axis_value(Axis::Brake)));
        }
        InputEvent::MotionEvent(m) if m.source() == Source::Touchscreen => {
            state.touch = Input::default();
            // Keep a gesture that closed the menu from turning into throttle
            // or steering on its next MOVE (also covers multi-touch).
            if m.action() == MotionAction::Down {
                state.menu_touch = game.paused() || !local;
                if local && let Some(p) = m.pointers().next() {
                    if game.menu.open {
                        if !game.stats.lower_panel
                            && let Some((row, delta)) = presentation::PauseView::hit(
                                p.x() / w,
                                p.y() / h,
                                game.menu.pilot_actions(),
                            )
                        {
                            game.menu_tap(row, delta);
                        }
                    } else if let Some(hit) =
                        presentation::map_hit(&game.sim.atlas, [w, h], [p.x(), p.y()])
                    {
                        state.menu_touch = true;
                        game.map_action(hit);
                    }
                }
            }
            state.menu_touch |= game.paused() || !local;
            if !state.menu_touch && !matches!(m.action(), MotionAction::Cancel | MotionAction::Up) {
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
                        Zone::Pause if tap => {
                            state.touch = Input::default();
                            state.menu_touch = true;
                            game.menu_button(MenuButton::Start);
                            break;
                        }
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
            if pressed && k.repeat_count() != 0 && from_controller(k.source()) {
                return InputStatus::Handled;
            }
            let tap = local && pressed && k.repeat_count() == 0;
            let driving = tap && !game.paused();
            match k.key_code() {
                Keycode::DpadLeft => state.pad.left = pressed,
                Keycode::DpadRight => state.pad.right = pressed,
                Keycode::DpadUp => state.pad.up = pressed,
                Keycode::DpadDown => state.pad.down = pressed,
                Keycode::ButtonR2 => state.gas.down = pressed,
                Keycode::ButtonL2 => state.brake.down = pressed,
                Keycode::ButtonA => {
                    state.handbrake = pressed;
                    state.pad.accept = pressed;
                }
                Keycode::Enter | Keycode::NumpadEnter | Keycode::DpadCenter => {
                    state.pad.accept = pressed
                }
                Keycode::ButtonStart => state.pad.start = pressed,
                Keycode::ButtonSelect | Keycode::M => state.pad.map = pressed,
                Keycode::Equals | Keycode::Plus | Keycode::NumpadAdd => state.pad.zoom_in = pressed,
                Keycode::Minus | Keycode::NumpadSubtract => state.pad.zoom_out = pressed,
                Keycode::X => state.pad.jump = pressed,
                Keycode::Y | Keycode::Del => state.pad.clear = pressed,
                Keycode::ButtonThumbl => state.pad.stick_click = pressed,
                Keycode::Escape if tap => {
                    game.menu_button(if game.paused() {
                        MenuButton::Back
                    } else {
                        MenuButton::Start
                    });
                }
                Keycode::Escape => {}
                // Consume both edges when B is reported as gamepad Back.
                // System Back remains Android's while driving.
                Keycode::ButtonB => state.pad.back = pressed,
                Keycode::Back if from_controller(k.source()) => state.pad.back = pressed,
                Keycode::Back if game.paused() || state.pad.back => state.pad.back = pressed,
                Keycode::ButtonR1 => {
                    state.pad.zoom_in = pressed;
                    if driving {
                        game.camera.cycle();
                    }
                }
                Keycode::ButtonL1 => {
                    state.pad.zoom_out = pressed;
                    if driving {
                        controls::compare_steering(&mut game.sim);
                    }
                }
                Keycode::ButtonX => {
                    state.pad.jump = pressed;
                    if driving {
                        controls::skidpad(&mut game.sim);
                    }
                }
                Keycode::ButtonY => {
                    state.pad.clear = pressed;
                    if driving {
                        game.sim.next_destination();
                    }
                }
                _ => return InputStatus::Unhandled,
            }
        }
        _ => return InputStatus::Unhandled,
    }
    state.menu.route(game, state.pad, true);
    if game.paused() || !local {
        state.menu_touch = true;
        state.touch = Input::default();
    }
    let drive = state.input(game.stick_response);
    state.gate.apply(game, drive, state.look);
    InputStatus::Handled
}

fn with_activity<T>(
    app: &AndroidApp,
    call: impl FnOnce(&mut jni::JNIEnv<'_>, &JObject<'_>) -> jni::errors::Result<T>,
) -> jni::errors::Result<T> {
    // SAFETY: AndroidApp owns both the VM handle and the activity global
    // reference. Borrow the latter as a transparent JObject for this call.
    let vm = unsafe { JavaVM::from_raw(app.vm_as_ptr().cast()) }?;
    let mut env = vm.attach_current_thread()?;
    let raw = app.activity_as_ptr() as jni::sys::jobject;
    let activity = unsafe { &*std::ptr::from_ref(&raw).cast::<JObject<'_>>() };
    let result = call(&mut env, activity);
    if result.is_err() {
        env.exception_clear()?;
    }
    result
}

// A hint for the main window only. The frame cap remains active even if the
// system cannot switch modes or the secondary display is absent.
fn request_refresh(app: &AndroidApp, limit: u16) -> jni::errors::Result<()> {
    with_activity(app, |env, activity| {
        env.call_method(
            activity,
            "setFrameLimit",
            "(I)V",
            &[JValue::Int(i32::from(limit))],
        )?;
        Ok(())
    })
}

fn leave_drive(app: &AndroidApp, request: menu::LeaveDrive) -> jni::errors::Result<()> {
    with_activity(app, |env, activity| {
        env.call_method(
            activity,
            "finishPilot",
            "(Z)V",
            &[JValue::Bool(u8::from(
                request == menu::LeaveDrive::ExitGame,
            ))],
        )?;
        Ok(())
    })
}

fn selected_pilot(app: &AndroidApp) -> jni::errors::Result<Option<simulation::Pilot>> {
    use simulation::Pilot;
    with_activity(app, |env, activity| {
        let id = env
            .call_method(activity, "pilotId", "()Ljava/lang/String;", &[])?
            .l()?;
        if id.is_null() {
            return Ok(None);
        }
        let id = JString::from(id);
        let name: String = env.get_string(&id)?.into();
        Ok([Pilot::Akihabara, Pilot::HarunaA, Pilot::HarunaB]
            .into_iter()
            .find(|p| p.id() == name))
    })
}

#[unsafe(no_mangle)]
fn android_main(app: AndroidApp) {
    app.set_window_flags(WindowManagerFlags::FULLSCREEN, WindowManagerFlags::empty());
    let mut game = match selected_pilot(&app) {
        Ok(Some(pilot)) => Client::from_simulation(Simulation::with_pilot(pilot)),
        Ok(None) => Client::default(),
        Err(error) => {
            eprintln!("Japan Horizon | Cannot read pilot selection {error}");
            Client::default()
        }
    };
    game.menu.pilot = game.sim.track.pilot.is_some();
    if let Some(path) = app.internal_data_path() {
        game.load_settings(path);
    }
    let mut state = Controls::default();
    let mut pacer = pacing::FramePacer::default();
    let mut requested_fps = 0;
    let (mut resumed, mut focused, mut alive, mut has_window) = (false, false, true, false);
    let (mut w, mut h) = (1, 1);
    while alive {
        let active = resumed && focused && has_window;
        let timeout = active.then(|| {
            // The native looper truncates to whole milliseconds. Round up so
            // the last fraction does not turn into a busy loop.
            let Some(due) = pacer.deadline(game.menu.prefs.fps_limit) else {
                return Duration::ZERO;
            };
            let wait = due.saturating_duration_since(Instant::now());
            Duration::from_millis(wait.as_nanos().div_ceil(1_000_000) as u64)
        });
        app.poll_events(timeout, |event| {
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
                MainEvent::GainedFocus => {
                    focused = true;
                    state.gate = controls::DriveGate::fresh(game.input_epoch());
                }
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
        if !(alive && has_window && resumed && focused) {
            pacer = Default::default();
            continue;
        }
        // Input can wake the looper early. Keep accepting events until due.
        let limit = game.menu.prefs.fps_limit;
        if pacer
            .deadline(limit)
            .is_some_and(|due| due > Instant::now())
        {
            continue;
        }
        if let Some(window) = app.native_window() {
            let size = (window.width() as u32, window.height() as u32);
            if size.0 == 0 || size.1 == 0 {
                pacer.finish(Instant::now(), limit, true);
                continue;
            }
            if let Some(r) = &mut game.renderer {
                if (w, h) != size {
                    r.resize(size.0, size.1);
                }
            } else {
                game.init(Window(window), size.0, size.1);
                state = Controls {
                    gate: controls::DriveGate::fresh(game.input_epoch()),
                    ..Default::default()
                };
            }
            (w, h) = size;
            let epoch = game.input_epoch();
            let agent = game.stats.agent_control;
            let started = Instant::now();
            let skipped = game.frame(true);
            // Finish on the UI thread and keep polling until Android destroys
            // the native activity, including window teardown and focus loss.
            if let Some(request) = game.take_leave_drive()
                && let Err(e) = leave_drive(&app, request)
            {
                eprintln!("Japan Horizon | Cannot close the current drive: {e}");
            }
            let limit = game.menu.prefs.fps_limit;
            pacer.finish(started, limit, skipped);
            if limit != requested_fps {
                requested_fps = limit;
                if let Err(e) = request_refresh(&app, limit) {
                    eprintln!("Japan Horizon | Cannot request display refresh rate: {e}");
                }
            }
            // A lower-screen tap or MCP action bypasses the native event queue.
            if epoch != game.input_epoch() || agent != game.stats.agent_control {
                state.menu_touch = true;
                state.touch = Input::default();
                let drive = state.input(game.stick_response);
                state.gate.apply(&mut game, drive, state.look);
            }
        }
    }
}
