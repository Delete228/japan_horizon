//! The UI thread reads a copy. The render loop never waits for Android to draw.
use super::{Duration, Instant, Simulation, Stats};
use jni::{
    JNIEnv,
    objects::{JClass, JFloatArray},
    sys::{jboolean, jfloatArray},
};
use simulation::{RoadKind, Track};
use std::sync::{Arc, Mutex};

// Map palette indices shared with DriveActivity.Dashboard. Zero is the circuit.
fn palette(kind: RoadKind) -> u8 {
    match kind {
        RoadKind::Mile => 1,
        RoadKind::Electric => 2,
        RoadKind::OldTown => 3,
        RoadKind::Rural => 4,
        RoadKind::Gravel => 5,
        RoadKind::Hill => 6,
    }
}

#[derive(Default)]
struct Panel {
    track: Option<Arc<Track>>,
    data: [f32; 13],
    last_draw: Option<Instant>,
}

static PANEL: Mutex<Panel> = Mutex::new(Panel {
    track: None,
    data: [0.; 13],
    last_draw: None,
});

pub(super) fn publish(sim: &Simulation, stats: &Stats, now: Instant) -> bool {
    let Ok(mut panel) = PANEL.try_lock() else {
        return stats.lower_panel;
    };
    // The district is immutable for the life of the session. Reuse it
    // instead of rebuilding track geometry on the Android UI thread.
    panel.track.get_or_insert_with(|| Arc::clone(&sim.track));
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
        sim.road_kind().map_or(0., |kind| f32::from(palette(kind))),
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
    if panel.track.is_none() || env.set_float_array_region(&output, 0, &panel.data).is_err() {
        return 0;
    }
    panel.last_draw = Some(Instant::now());
    1
}

// Decoded once per view. Circuit count, then centre and right-edge offset
// plus elevation for each point, then six floats per district feature.
// Roads (palette) and fences (-2) store width and two endpoints. Buildings
// (-1) store width, centre and facade normal. X/Z in metres, north is -Z.
#[unsafe(no_mangle)]
pub extern "system" fn Java_org_japanhorizon_engine_DriveActivity_route(
    env: JNIEnv,
    _: JClass,
) -> jfloatArray {
    let Some(track) = PANEL.lock().ok().and_then(|p| p.track.clone()) else {
        return std::ptr::null_mut();
    };
    let map = &track.district;
    let features = map.roads.len() + map.plots.len() + map.fences.len();
    let mut path = Vec::with_capacity(1 + track.points.len() * 5 + features * 6);
    path.push(track.points.len() as f32);
    for p in &track.points {
        let (s, c) = p.yaw.sin_cos();
        path.extend([p.x, p.z, p.half_width * c, p.half_width * s, p.y]);
    }
    for road in &map.roads {
        path.extend([
            f32::from(palette(road.kind)),
            2. * road.half_width,
            road.a[0],
            road.a[1],
            road.b[0],
            road.b[1],
        ]);
    }
    for plot in &map.plots {
        path.extend([-1., plot.width]);
        path.extend(plot.centre);
        path.extend(plot.facing);
    }
    for fence in &map.fences {
        path.extend([-2., 0.]);
        path.extend(fence.a);
        path.extend(fence.b);
    }
    let Ok(result) = env.new_float_array(path.len() as i32) else {
        return std::ptr::null_mut();
    };
    if env.set_float_array_region(&result, 0, &path).is_err() {
        return std::ptr::null_mut();
    }
    result.into_raw()
}
