//! The UI thread reads a copy. The render loop never waits for Android to draw.
use super::{Duration, Instant, Simulation, Stats};
use jni::{
    JNIEnv,
    objects::{JClass, JFloatArray},
    sys::{jboolean, jfloatArray},
};
use simulation::{District, Pilot, RoadKind, Track, akiba};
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
const HEADER: usize = 26;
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
    // The Java activity may reopen in the same process with a new track.
    if !panel
        .track
        .as_ref()
        .is_some_and(|t| Arc::ptr_eq(t, &sim.track))
    {
        panel.track = Some(Arc::clone(&sim.track));
        panel.last_draw = None;
        panel.tap = None;
    }
    let car = &sim.car;
    let menu = stats.menu;
    if menu.is_none() || stats.agent_control {
        panel.tap = None;
    }
    let [tx, tz] = sim.atlas.target.unwrap_or_default();
    let mut count = 0;
    let mut last = [car.x, car.z];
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
    panel.data[..HEADER].copy_from_slice(&[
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
        match sim.track.pilot {
            Some(Pilot::Akihabara) => 17.,
            Some(Pilot::HarunaA) => 18.,
            Some(Pilot::HarunaB) => 19.,
            Some(Pilot::HarunaB2) => 20.,
            Some(Pilot::HarunaB2Wide) => 21.,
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
        f32::from(u8::from(menu.is_some_and(|m| m.confirming))),
        f32::from(u8::from(stats.agent_control)),
        menu.map_or(0., |m| f32::from(m.fps_limit)),
        menu.map_or(0., |m| f32::from(m.fov_percent)),
        menu.map_or(0., |m| f32::from(m.chase_percent)),
        sim.atlas.distance,
        tx,
        tz,
        count as f32,
    ]);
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
) {
    if !(0..i32::from(presentation::PauseView::PILOT_ROWS)).contains(&row)
        || !(-1..=1).contains(&delta)
    {
        return;
    }
    if let Ok(mut panel) = PANEL.lock()
        && panel.data[13] > 0.
        && panel.data[18] == 0.
    {
        panel.tap = Some((row as u8, delta as i8));
    }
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
    let used = HEADER + 2 * panel.data[HEADER - 1] as usize;
    if panel.track.is_none()
        || env
            .set_float_array_region(&output, 0, &panel.data[..used])
            .is_err()
    {
        return 0;
    }
    panel.last_draw = Some(Instant::now());
    1
}

// Decoded once per view. Circuit count, then center and right-edge offset
// plus elevation for each point, then six floats per district feature.
// Roads (palette), flyovers (-4) and fences (-2) store width and two endpoints.
// Buildings (-1) and landmarks (-5) store width, center and the full
// depth vector normal to the facade.
// Water (-3) and sand (-6) store opposite corners. X/Z in meters, north is -Z.
#[unsafe(no_mangle)]
pub extern "system" fn Java_org_japanhorizon_engine_DriveActivity_route(
    env: JNIEnv,
    _: JClass,
) -> jfloatArray {
    let Some(track) = PANEL.lock().ok().and_then(|p| p.track.clone()) else {
        return std::ptr::null_mut();
    };
    let path = map_path(&track);
    let Ok(result) = env.new_float_array(path.len() as i32) else {
        return std::ptr::null_mut();
    };
    if env.set_float_array_region(&result, 0, &path).is_err() {
        return std::ptr::null_mut();
    }
    result.into_raw()
}

// Positive counts wrap the circuit. Negative counts trace both edges of
// an open descent, including shoulder tapers. City streets use segments.
fn map_path(track: &Track) -> Vec<f32> {
    let map = &track.district;
    let features = map.roads.len() + map.plots.len() + map.fences.len() + 5;
    let mut path = Vec::with_capacity(1 + track.points.len() * 5 + features * 6);
    if track.pilot == Some(Pilot::Akihabara) {
        path.push(0.);
        city_features(&mut path);
    } else {
        let count = track.points.len() as f32;
        path.push(if track.pilot.is_some() { -count } else { count });
        for &p in &track.points {
            let (s, c) = p.yaw.sin_cos();
            // The canvas reconstructs both edges as midpoint ± offset.
            // Shift only the strip midpoint at a one-sided pullout. The
            // player and route still use the original world coordinates.
            let left = track.edge_width(p, -1.);
            let right = track.edge_width(p, 1.);
            let shift = (right - left) * 0.5;
            let half = (right + left) * 0.5;
            path.extend([p.x + shift * c, p.z + shift * s, half * c, half * s, p.y]);
        }
        if track.pilot.is_some() {
            return path;
        }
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
    }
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
    path
}

// Each edge keeps the same six-float stride as a street. Positive and
// negative flags open and close a contour in the Android canvas.
fn polygon(path: &mut Vec<f32>, tag: f32, ring: &[[f32; 2]]) {
    for (i, edge) in ring.windows(2).enumerate() {
        let [[x, n], [u, v]] = [edge[0], edge[1]];
        let flag = if i == 0 {
            1.
        } else if i + 2 == ring.len() {
            -1.
        } else {
            0.
        };
        path.extend([tag, flag, x, -n, u, -v]);
    }
}

fn city_features(path: &mut Vec<f32>) {
    let city = akiba::plan();
    // The Kanda's north bank slopes. Code -7 adds the opposite bank Z
    // to a pair of north-bank points so the water follows each segment.
    for pair in city.north_bank.windows(2) {
        let [[x, n], [u, v]] = [pair[0], pair[1]];
        path.extend([-7., 42., x, -n, u, -v]);
    }
    polygon(path, -11., &city.loading_bay);
    for building in &city.buildings {
        let ring = &building.footprint;
        polygon(path, -9., ring);
        let landmark = matches!(
            building.id,
            "station" | "radio_kaikan" | "yodobashi" | "namco"
        );
        if landmark {
            let center = |axis: usize| {
                let coordinates = ring.iter().map(|p| p[axis]);
                (coordinates.clone().fold(f32::INFINITY, f32::min)
                    + coordinates.fold(f32::NEG_INFINITY, f32::max))
                    * 0.5
            };
            path.extend([-10., 0., center(0), -center(1), 0., 0.]);
        }
    }
    for &[x, n, u, v] in &city.barriers {
        path.extend([-2., 0., x, -n, u, -v]);
    }
    // Code -8 is the suggested station drive, separate from navigation.
    for pair in city.drive.windows(2) {
        let [[x, n], [u, v]] = [pair[0], pair[1]];
        path.extend([-8., 0., x, -n, u, -v]);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn haruna_wide_panel_reconstructs_both_rails_in_world_meters() {
        let track = Track::pilot(Pilot::HarunaB2Wide);
        let path = map_path(&track);
        assert_eq!(path[0], -(track.points.len() as f32));
        assert_eq!(path.len(), 1 + track.points.len() * 5);
        for (&p, record) in track.points.iter().zip(path[1..].chunks_exact(5)) {
            let (s, c) = p.yaw.sin_cos();
            assert_eq!(record[4], p.y);
            for side in [-1., 1.] {
                // Decode the five-float strip as Dashboard.buildMap does.
                let x = record[0] + side * record[2];
                let z = record[1] + side * record[3];
                let offset = side * track.edge_width(p, side);
                assert!((x - p.x - c * offset).hypot(z - p.z - s * offset) < 0.001);
            }
        }
    }
}
