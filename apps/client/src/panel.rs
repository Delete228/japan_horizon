//! The UI thread reads a copy. The render loop never waits for Android to draw.
use super::{Duration, Instant, Simulation, Stats};
use jni::{
    JNIEnv,
    objects::{JClass, JFloatArray},
    sys::{jboolean, jfloatArray},
};
use simulation::{District, RoadKind, Track};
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
        RoadKind::Proving => 7,
        // Index 8 distinguishes the gravel proving pad when drawing the map.
        RoadKind::Arcade => 9,
        RoadKind::Temple => 10,
        RoadKind::Harbor => 11,
        RoadKind::Fields => 12,
        RoadKind::Trail => 13,
        RoadKind::Pass => 14,
        RoadKind::Summit => 15,
        RoadKind::Beach => 16,
    }
}

// Dashboard.readPanel consumes a fixed header followed by a bounded
// lookahead. The same buffers are reused by both sides of the JNI call.
const HEADER: usize = 28;
const LOOKAHEAD: usize = 256;

struct Panel {
    track: Option<Arc<Track>>,
    data: [f32; HEADER + 2 * LOOKAHEAD],
    last_draw: Option<Instant>,
    tap: Option<(u8, i8)>,
}

static PANEL: Mutex<Panel> = Mutex::new(Panel {
    track: None,
    data: [0.; HEADER + 2 * LOOKAHEAD],
    last_draw: None,
    tap: None,
});

pub(super) fn publish(sim: &Simulation, stats: &Stats, now: Instant) -> bool {
    let Ok(mut panel) = PANEL.try_lock() else {
        return stats.lower_panel;
    };
    // A world change invalidates both the cached lower map and unconsumed
    // touch input. The revision fits exactly in the float snapshot.
    if panel
        .track
        .as_ref()
        .is_none_or(|old| !Arc::ptr_eq(old, &sim.track))
    {
        panel.track = Some(Arc::clone(&sim.track));
        panel.data[23] = (panel.data[23] + 1.) % 65536.;
        panel.last_draw = None;
        panel.tap = None;
    }
    let car = &sim.car;
    let menu = stats.menu;
    if menu.is_none() || stats.agent_control {
        panel.tap = None;
    }
    let revision = panel.data[23];
    let [tx, tz] = sim.atlas.target.unwrap_or_default();
    let mut count = 0;
    let mut last = [car.x, car.z];
    // Route coordinates belong to the bundled world only.
    if sim.track.map.is_none() {
        for &[x, _, z] in &sim.atlas.route {
            if (x - last[0]).hypot(z - last[1]) < 4. && [x, z] != [tx, tz] {
                continue;
            }
            let i = HEADER + 2 * count;
            panel.data[i..i + 2].copy_from_slice(&[x, z]);
            last = [x, z];
            count += 1;
            if count == LOOKAHEAD {
                break;
            }
        }
    }
    let header: [f32; HEADER] = [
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
        match &sim.track.map {
            Some(map) if map.tokyo() => 17.,
            Some(_) => 18.,
            None => sim.road_kind().map_or(0., |kind| f32::from(palette(kind))),
        },
        // Dashboard menu snapshot. Row is one-based (zero shows the map).
        // Zero quality means unavailable, one is the unfiltered setting.
        menu.map_or(0., |m| f32::from(m.row) + 1.),
        menu.filter(|m| m.msaa_supported)
            .map_or(0., |m| f32::from(m.graphics.msaa)),
        menu.filter(|m| m.af_supported)
            .map_or(0., |m| f32::from(m.graphics.af)),
        f32::from(u8::from(menu.is_some_and(|m| m.sound))),
        f32::from(u8::from(menu.is_some_and(|m| m.confirm_reset))),
        f32::from(u8::from(stats.agent_control)),
        menu.map_or(0., |m| f32::from(m.fps_limit)),
        menu.map_or(0., |m| f32::from(m.fov_percent)),
        menu.map_or(0., |m| f32::from(m.chase_percent)),
        match menu.and_then(|m| m.world) {
            Some("TOKYO BAY") => 1.,
            Some("TOKYO") => 2.,
            Some("LOCAL MAP") => 3.,
            Some("INVALID MAP") => 4.,
            _ => 0.,
        },
        revision,
        if count == 0 { 0. } else { sim.atlas.distance },
        tx,
        tz,
        count as f32,
    ];
    panel.data[..HEADER].copy_from_slice(&header);
    panel
        .last_draw
        .is_some_and(|last| now.saturating_duration_since(last) < Duration::from_millis(500))
}

// The lower display never owns the game state. Consume at most one
// completed tap each frame, rechecking pause and ownership in the client.
pub(super) fn take_tap() -> Option<(u8, i8)> {
    PANEL.try_lock().ok()?.tap.take()
}

#[unsafe(no_mangle)]
pub extern "system" fn Java_org_japanhorizon_engine_DriveActivity_menuTap(
    _: JNIEnv,
    _: JClass,
    row: i32,
    delta: i32,
    revision: i32,
) {
    let world = i32::from(presentation::PauseView::WORLD_ROW);
    if !(0..=world).contains(&row) || !(-1..=1).contains(&delta) {
        return;
    }
    if let Ok(mut panel) = PANEL.lock()
        && panel.data[13] > 0.
        && panel.data[18] == 0.
        && panel.data[23] as i32 == revision
        && (row != world || panel.data[22] != 0.)
    {
        panel.tap = Some((row as u8, delta as i8));
    }
}

#[unsafe(no_mangle)]
pub extern "system" fn Java_org_japanhorizon_engine_DriveActivity_readPanel(
    env: JNIEnv,
    _: JClass,
    output: JFloatArray,
    displayed: i32,
) -> jboolean {
    let Ok(mut panel) = PANEL.lock() else {
        return 0;
    };
    let used = HEADER + 2 * panel.data[HEADER - 1] as usize;
    if panel.track.is_none()
        || env
            .set_float_array_region(&output, 0, &panel.data[..used])
            .is_err()
    {
        return 0;
    }
    // Keep the upper HUD while the lower display is missing its new map.
    panel.last_draw =
        (panel.data[13] > 0. || displayed == panel.data[23] as i32).then(Instant::now);
    1
}

// Decoded once per world revision. Circuit count, then center and right-edge offset
// plus elevation for each point, then six floats per district feature.
// Roads (palette), flyovers (-4) and fences (-2) store width and two endpoints.
// Buildings (-1) and landmarks (-5) store width, center and the full
// depth vector normal to the facade.
// Water (-3) and sand (-6) store opposite corners. X/Z in meters, north is -Z.
#[unsafe(no_mangle)]
pub extern "system" fn Java_org_japanhorizon_engine_DriveActivity_route(
    env: JNIEnv,
    _: JClass,
    revision: i32,
) -> jfloatArray {
    let Some(track) = PANEL
        .lock()
        .ok()
        .filter(|p| p.data[23] as i32 == revision)
        .and_then(|p| p.track.clone())
    else {
        return std::ptr::null_mut();
    };
    let map = &track.district;
    let features = map.roads.len() + map.plots.len() + map.fences.len() + 5;
    let mut path = Vec::with_capacity(1 + track.points.len() * 5 + features * 6);
    path.push(track.points.len() as f32);
    for p in &track.points {
        let (s, c) = p.yaw.sin_cos();
        path.extend([p.x, p.z, p.half_width * c, p.half_width * s, p.y]);
    }
    if let Some(world) = &track.map {
        // The lower map omits decorative geometry, water and railways.
        path.reserve(world.spans.len() * 6);
        for road in &world.spans {
            let color = match road.kind {
                0 => 0.,
                1 => 2.,
                3 => 5.,
                _ => continue,
            };
            path.extend([
                color,
                2. * road.half_width,
                road.a[0],
                road.a[2],
                road.b[0],
                road.b[2],
            ]);
        }
    } else {
        path.extend([
            -3.,
            0.,
            District::BAY_WEST,
            District::BAY_NORTH,
            2000.,
            District::BAY_SOUTH,
        ]);
        path.extend([
            -3.,
            0.,
            District::SEA_WEST,
            -5500.,
            2000.,
            District::BEACH_NORTH,
        ]);
        path.extend([
            -3.,
            0.,
            District::PACIFIC_WEST,
            District::BEACH_NORTH,
            2000.,
            District::PACIFIC_SOUTH,
        ]);
        path.extend([
            -6.,
            0.,
            District::BEACH_WEST,
            District::BEACH_NORTH,
            District::BEACH_EAST,
            District::BEACH_SOUTH,
        ]);
        for road in &map.roads {
            path.extend([
                if road.is_pad() && road.is_loose() {
                    8.
                } else {
                    f32::from(palette(road.kind))
                },
                // A negative width marks a rectangular pad with square ends.
                (if road.is_pad() { -2. } else { 2. }) * road.half_width,
                road.a[0],
                road.a[1],
                road.b[0],
                road.b[1],
            ]);
            if road.is_flyover() {
                // Outline the raised crossing only. Ramp joins stay visibly open.
                path.extend([
                    -4.,
                    2. * road.half_width,
                    road.a[0],
                    District::CROSSING_Z - 90.,
                    road.b[0],
                    District::CROSSING_Z + 90.,
                ]);
            }
        }
        for plot in &map.plots {
            path.extend([if plot.is_landmark() { -5. } else { -1. }, plot.width]);
            path.extend(plot.centre);
            path.extend(plot.facing.map(|a| a * plot.depth()));
        }
        for fence in &map.fences {
            path.extend([-2., 0.]);
            path.extend(fence.a);
            path.extend(fence.b);
        }
    }
    let Ok(result) = env.new_float_array(path.len() as i32) else {
        return std::ptr::null_mut();
    };
    if env.set_float_array_region(&result, 0, &path).is_err() {
        return std::ptr::null_mut();
    }
    result.into_raw()
}
