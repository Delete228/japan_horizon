//! The UI thread reads a copy. The render loop never waits for Android to draw.
use super::{Duration, Instant, Simulation, Stats};
use jni::{
    JNIEnv,
    objects::{JClass, JFloatArray},
    sys::{jboolean, jfloatArray},
};
use std::sync::Mutex;

#[derive(Default)]
struct Panel {
    data: [f32; 12],
    last_draw: Option<Instant>,
}

static PANEL: Mutex<Panel> = Mutex::new(Panel {
    data: [0.; 12],
    last_draw: None,
});

pub(super) fn publish(sim: &Simulation, stats: &Stats, now: Instant) -> bool {
    let Ok(mut panel) = PANEL.try_lock() else {
        return stats.lower_panel;
    };
    let car = &sim.car;
    panel.data = [
        car.x,
        car.z,
        car.yaw,
        stats.fps,
        stats.frame_ms,
        stats.physics_hz,
        stats.step_ms.unwrap_or(-1.),
        stats.input_ms.unwrap_or(-1.),
        car.rpm,
        car.speed.hypot(car.side_speed) * 3.6,
        car.side_speed.atan2(car.speed.abs().max(0.1)).to_degrees(),
        car.steering.to_degrees(),
    ];
    panel
        .last_draw
        .is_some_and(|last| now.saturating_duration_since(last) < Duration::from_millis(500))
}

#[unsafe(no_mangle)]
pub extern "system" fn Java_org_japanhorizon_engine_DriveActivity_readPanel(
    env: JNIEnv,
    _: JClass,
    output: JFloatArray,
) -> jboolean {
    let Ok(mut panel) = PANEL.lock() else {
        return 0;
    };
    if env.set_float_array_region(&output, 0, &panel.data).is_err() {
        return 0;
    }
    panel.last_draw = Some(Instant::now());
    1
}

// The same fixed figure eight as Simulation::with_setup, sampled once per view.
#[unsafe(no_mangle)]
pub extern "system" fn Java_org_japanhorizon_engine_DriveActivity_route(
    env: JNIEnv,
    _: JClass,
) -> jfloatArray {
    let track = simulation::Track::default();
    let path: Vec<_> = track.points.iter().flat_map(|p| [p.x, p.z]).collect();
    let Ok(result) = env.new_float_array(path.len() as i32) else {
        return std::ptr::null_mut();
    };
    if env.set_float_array_region(&result, 0, &path).is_err() {
        return std::ptr::null_mut();
    }
    result.into_raw()
}
