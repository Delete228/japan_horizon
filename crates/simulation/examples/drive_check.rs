// SPDX-License-Identifier: GPL-3.0-only
//! Offline B600 driver. Read files outside the simulation and log the same fixed steps as the game.
use model::Input;
use serde_json::{Value, json};
use simulation::{BakedMap, Base, Simulation};
use std::{
    collections::BTreeMap,
    env, fs,
    io::{self, BufRead, Write},
    path::PathBuf,
    sync::Arc,
};

type Pos = [f32; 3];

fn distance(a: Pos, b: Pos) -> f32 {
    (a[0] - b[0]).hypot(a[2] - b[2])
}
fn direction(a: Pos, b: Pos) -> f32 {
    (b[0] - a[0]).atan2(a[2] - b[2])
}
fn wrap(x: f32) -> f32 {
    x.sin().atan2(x.cos())
}
fn aim(p: &[Pos], mut ahead: f32) -> Pos {
    for pair in p.windows(2) {
        let [a, b] = [pair[0], pair[1]];
        let d = distance(a, b);
        if ahead < d {
            return std::array::from_fn(|i| a[i] + (b[i] - a[i]) * ahead / d);
        }
        ahead -= d;
    }
    *p.last().unwrap()
}

fn driver(sim: &Simulation, path: &[Pos], target: f32, lookahead: Option<f32>) -> Input {
    let c = &sim.car;
    let here = [c.x, c.y, c.z];
    let to = aim(path, lookahead.unwrap_or(2.6 + 0.31 * c.speed));
    let angle = wrap(direction(here, to) - c.yaw);
    let radius = distance(here, to).max(1.);
    let steer = (2. * sim.setup().wheelbase_m * angle.sin() / radius).atan();
    let lock = (0.56 / (1. + 0.0105 * c.speed * c.speed) + 0.01) * sim.setup().steering;
    let mut speed = target;
    for m in [4., 10., 20., 35., 55., 80., 110.] {
        let p = aim(path, m);
        let q = aim(path, m + 6.);
        if distance(p, q) > 1. {
            let change = wrap(direction(p, q) - c.yaw).abs();
            let corner = (26. / change.max(0.01)).sqrt().max(3.);
            speed = speed.min((corner * corner + 10. * (m - 7.0_f32).max(0.)).sqrt());
        }
    }
    let error = speed - c.speed;
    Input {
        steer: (steer * 1.11 / lock).clamp(-1., 1.),
        gas: (0.07 + error * 0.3).clamp(0., 1.),
        brake: (-error * 0.18).clamp(0., 1.),
        handbrake: 0.,
    }
}

fn run(
    sim: &mut Simulation,
    map: &BakedMap,
    path: &[Pos],
    ids: &[u32],
    target: f32,
    lookahead: Option<f32>,
) -> Value {
    let full = lookahead.is_none();
    sim.teleport(0., target);
    let [x, y, z] = path[0];
    let Some((first, h, [dx, dz])) = map.support_at(x, y, z, Some(ids[0])) else {
        return json!({"status":"start","owners":ids});
    };
    sim.car.x = x;
    sim.car.y = h;
    sim.car.z = z;
    sim.car.yaw = direction(path[0], path[1]);
    sim.car.support = Some(first);
    let (s, c) = sim.car.yaw.sin_cos();
    sim.car.pitch = (dx * s - dz * c).atan();
    sim.car.roll = (dx * c + dz * s).atan();
    let mut next = 1;
    let mut status = "timeout";
    let mut motion = [0f32; 4];
    let mut log = Vec::new();
    let mut transitions = 0;
    let mut last_grade: Option<f32> = None;
    let mut length = 0.;
    let mut near = 0;
    let mut previous = None;
    let budget = path.windows(2).map(|p| distance(p[0], p[1])).sum::<f32>();
    let ticks = (120. * (budget / 2.5 + 2.)) as usize;
    for _ in 0..ticks {
        let car = &sim.car;
        let here = [car.x, car.y, car.z];
        while next + 1 < path.len()
            && (distance(here, path[next]) < 0.65
                || (here[0] - path[next][0]) * (path[next][0] - path[next - 1][0])
                    + (here[2] - path[next][2]) * (path[next][2] - path[next - 1][2])
                    >= 0.)
        {
            next += 1;
        }
        if next + 1 == path.len()
            && distance(here, path[next]) < 1.1
            && (car.support == ids.last().copied() || full || distance(here, path[next]) < 0.05)
        {
            status = if full || car.support == ids.last().copied() {
                "ok"
            } else {
                "exit"
            };
            break;
        }
        let (pitch, roll, support) = (car.pitch, car.roll, car.support);
        let input = driver(sim, &path[next..], target, lookahead);
        sim.tick(input);
        let car = &sim.car;
        let moved = distance(here, [car.x, car.y, car.z]);
        let rise = car.y - here[1];
        if ![moved, rise, car.pitch, car.roll, car.speed]
            .into_iter()
            .all(f32::is_finite)
        {
            status = "invalid";
            break;
        }
        length += moved;
        let grade = rise / moved.max(0.001);
        let delta = (grade - last_grade.unwrap_or(grade)).abs();
        last_grade = Some(grade);
        let mut values = [
            rise.abs(),
            delta,
            (car.pitch - pitch).abs(),
            (car.roll - roll).abs(),
        ];
        if sim.ticks <= 2 {
            values[2] = 0.;
            values[3] = 0.;
        }
        for (v, n) in motion.iter_mut().zip(values) {
            *v = v.max(n);
        }
        if full {
            let row = json!({"tick":sim.ticks,"support":car.support,"xyz":[car.x,car.y,car.z],
            "speed":car.speed,"pitch":car.pitch,"roll":car.roll,"grade":grade,"grade_delta":delta,
            "wheel_heights":std::array::from_fn::<_,4,_>(|i|{
                let [right,along]=car.hub_offset(i);
                let (s,c)=car.yaw.sin_cos();
                map.support_at(car.x+along*s+right*c,car.y,car.z-along*c+right*s,car.support).map(|v|v.1)
            })});
            if support != car.support
                && near == 0
                && let Some(prev) = previous.take()
            {
                log.push(prev);
            }
            if support != car.support {
                near = 2;
            }
            if near > 0 {
                log.push(row);
                near -= 1;
            } else {
                previous = Some(row);
            }
        }
        if support != car.support {
            transitions += 1;
        }
        if car.support.is_none() {
            status = "off_pavement";
            break;
        }
        if sim.contacts > 0 {
            status = "contact";
            break;
        }
        if rise.abs() > 0.15 * moved + 0.02 {
            status = "step";
            break;
        }
        if car.speed < 0.1 {
            status = "stop";
            break;
        }
        if (car.y - path[next][1]).abs() > 2. + distance([car.x, car.y, car.z], path[next]) * 0.2 {
            status = "level";
            break;
        }
    }
    json!({"status":status,"owners":ids,"speed_mps":target,"ticks":sim.ticks,"distance_m":length,
       "seams":transitions,"end":[sim.car.x,sim.car.y,sim.car.z],"max_dy_m":motion[0],
       "max_grade_delta":motion[1],"max_pitch_delta_rad":motion[2],"max_roll_delta_rad":motion[3],
       "samples":log})
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let file = PathBuf::from(
        env::args_os()
            .nth(1)
            .ok_or("Specify the private .jhmap path")?,
    );
    let bytes = fs::read(&file)?;
    let map = Arc::new(BakedMap::decode(&bytes)?);
    let mut sim = Simulation::with_setup(Base::B600.setup())?;
    sim.set_world(Some(map.clone()));
    let mut lines =
        io::BufReader::new(fs::File::open(file.with_extension("routes.jsonl"))?).lines();
    let header: Value = serde_json::from_str(&lines.next().ok_or("Missing route header")??)?;
    if header["schema"] != "jh.driving_routes.v1" || header["crc32"] != crc32fast::hash(&bytes) {
        return Err("Mismatched map and driving routes".into());
    }
    let mut first_pass = BTreeMap::<String, usize>::new();
    let mut branches = BTreeMap::<String, usize>::new();
    let mut corridor = BTreeMap::<String, usize>::new();
    let mut boundary = 0;
    let mut retried_ok = 0;
    let mut out = io::BufWriter::new(io::stdout().lock());
    for line in lines {
        let mut route: Value = serde_json::from_str(&line?)?;
        let full = route["mode"] == "corridor";
        if route["mode"] == "boundary" {
            boundary += 1;
            continue;
        }
        let ids: Vec<u32> = serde_json::from_value(route["owners"].take())?;
        let points: Vec<Pos> = serde_json::from_value(route["points"].take())?;
        if (!full && route["mode"] != "branch")
            || points.len() < 2
            || points.len() > 8192
            || ids.is_empty()
            || points
                .iter()
                .flatten()
                .any(|v| !v.is_finite() || v.abs() > 10000.)
        {
            return Err("Invalid route".into());
        }
        let speeds: &[f32] = if full { &[8., 16., 25.] } else { &[5.] };
        for &speed in speeds {
            let mut row = run(
                &mut sim,
                &map,
                &points,
                &ids,
                speed,
                (!full).then_some(1.55),
            );
            let state = row["status"].as_str().unwrap().to_owned();
            if full {
                *corridor.entry(state).or_default() += 1;
                writeln!(out, "{row}")?;
                continue;
            }
            *first_pass.entry(state.clone()).or_default() += 1;
            let mut result = state.clone();
            if matches!(
                state.as_str(),
                "off_pavement" | "timeout" | "contact" | "stop" | "exit"
            ) {
                // Distinguish a driver cutting a corner from an impassable turn.
                // Keep the entire first failure even when a slower drive succeeds.
                for look in [2.4, 0.8, 3.6] {
                    let retry = run(&mut sim, &map, &points, &ids, 3.2, Some(look));
                    if retry["status"] == "ok" {
                        result = "ok".into();
                        row["retry"] = retry;
                        row["retry_lookahead_m"] = json!(look);
                        retried_ok += 1;
                        break;
                    }
                }
            }
            *branches.entry(result).or_default() += 1;
            if state != "ok" {
                writeln!(out, "{row}")?;
            }
        }
    }
    if corridor.is_empty() {
        return Err("No corridor probe".into());
    }
    writeln!(
        out,
        "{}",
        json!({"corridor":corridor,"boundary":boundary,"first_pass":first_pass,"branches":branches,"retry_ok":retried_ok})
    )?;
    Ok(())
}
