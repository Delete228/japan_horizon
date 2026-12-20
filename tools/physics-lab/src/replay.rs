// SPDX-License-Identifier: GPL-3.0-only
//! Compare two time series in the starting vehicle's horizontal frame.
use crate::log::Sample;
use serde_json::{Value, json};
use simulation::{Base, Car, FlatRun, Tune};
use std::io::{self, Write};

const HZ: u64 = (1. / model::STEP) as u64;

#[derive(Debug, Clone, Copy)]
pub struct Run {
    pub car: Base,
    pub tune: Tune,
    pub loose: [f32; 2],
    pub grade: f32,
    pub start_ms: u32,
    pub end_ms: u32,
}

#[derive(Clone, Copy)]
struct Observation {
    speed: f32,
    rpm: f32,
    yaw_rate: f32,
    yaw: Option<f32>,
    vx: f32,
    vz: f32,
    omega: Option<[f32; 4]>,
}

impl Observation {
    fn local(car: &Car) -> Self {
        Self {
            speed: car.speed.hypot(car.side_speed),
            rpm: car.rpm,
            yaw_rate: car.yaw_rate,
            yaw: Some(car.yaw),
            vx: car.side_speed,
            vz: car.speed,
            omega: Some(car.wheels.map(|w| w.omega)),
        }
    }

    fn between(a: Sample, b: Sample, t: f32) -> Self {
        let lerp = |x: f32, y: f32| x + (y - x) * t;
        Self {
            speed: lerp(a.speed, b.speed),
            rpm: lerp(a.rpm, b.rpm),
            yaw_rate: lerp(a.yaw_rate, b.yaw_rate),
            yaw: a.yaw.zip(b.yaw).map(|(x, y)| x + turn(x, y) * t),
            vx: lerp(a.vx, b.vx),
            vz: lerp(a.vz, b.vz),
            omega: a
                .wheel_omega
                .zip(b.wheel_omega)
                .map(|(x, y)| std::array::from_fn(|i| lerp(x[i], y[i]))),
        }
    }

    fn beta(self) -> Option<f32> {
        (self.vx.hypot(self.vz) >= 2.).then(|| self.vx.atan2(self.vz))
    }
}

fn turn(from: f32, to: f32) -> f32 {
    let delta = to - from;
    delta.sin().atan2(delta.cos())
}

// Times are exact integer multiples of 1/(1000*HZ) s. Sensor values
// interpolate to the tick. Only commands from the past may reach the solver.
fn at(samples: &[Sample], cursor: &mut usize, time: u64) -> (Observation, Option<[f32; 3]>) {
    while *cursor + 1 < samples.len() && u64::from(samples[*cursor + 1].ms) * HZ <= time {
        *cursor += 1;
    }
    let a = samples[*cursor];
    let b = samples.get(*cursor + 1).copied().unwrap_or(a);
    let alpha =
        (time - u64::from(a.ms) * HZ) as f32 / (u64::from((b.ms - a.ms).max(1)) * HZ) as f32;
    let position = a
        .position
        .zip(b.position)
        .map(|(x, y)| std::array::from_fn(|i| x[i] + (y[i] - x[i]) * alpha));
    (Observation::between(a, b, alpha), position)
}

#[derive(Default)]
struct Path {
    right: f64,
    forward: f64,
    heading: f64,
}

impl Path {
    fn update(
        &mut self,
        start: Option<[f32; 3]>,
        yaw: f32,
        current: Option<[f32; 3]>,
        prev: Observation,
        obs: Observation,
    ) {
        if let (Some(origin), Some(point)) = (start, current) {
            if let Some((a, b)) = prev.yaw.zip(obs.yaw) {
                self.heading += f64::from(turn(a, b));
            }
            let (s, c) = f64::from(yaw).sin_cos();
            let dx = f64::from(point[0] - origin[0]);
            let dz = f64::from(point[2] - origin[2]);
            self.right = dx * c - dz * s;
            self.forward = dx * s + dz * c;
        } else {
            let turn = f64::from(prev.yaw_rate + obs.yaw_rate) * 0.5 * model::STEP;
            let (s, c) = (self.heading + turn / 2.).sin_cos();
            let lateral = f64::from(prev.vx + obs.vx) * 0.5 * model::STEP;
            let longitudinal = f64::from(prev.vz + obs.vz) * 0.5 * model::STEP;
            self.right += c * lateral + s * longitudinal;
            self.forward += c * longitudinal - s * lateral;
            self.heading += turn;
        }
    }
}

#[derive(Default)]
struct Stats {
    distance: f64,
    peak_speed: f32,
    peak_yaw: f32,
    peak_beta: Option<f32>,
    launch: Option<f64>,
    to_100: Option<f64>,
    right: f64,
    heading: f64,
    right_at_100: Option<f64>,
    heading_at_100: Option<f64>,
}

impl Stats {
    fn record(&mut self, i: u64, prev: Observation, obs: Observation, gas: f32, path: &Path) {
        self.peak_speed = self.peak_speed.max(obs.speed);
        self.peak_yaw = self.peak_yaw.max(obs.yaw_rate.abs());
        if let Some(beta) = obs.beta() {
            self.peak_beta = Some(self.peak_beta.unwrap_or(0.).max(beta.abs()));
        }
        let t = i as f64 * model::STEP;
        if obs.speed <= 0.5 && gas <= 0.05 && self.to_100.is_none() {
            self.launch = None;
        }
        if self.launch.is_none() && obs.speed <= 0.5 && gas > 0.05 {
            self.launch = Some(t);
        }
        if i > 0 {
            self.distance += f64::from(prev.speed + obs.speed) * 0.5 * model::STEP;
            let threshold = 100. / 3.6;
            if let Some(start) = self.launch
                && self.to_100.is_none()
                && prev.speed < threshold
                && obs.speed >= threshold
            {
                let fraction = f64::from((threshold - prev.speed) / (obs.speed - prev.speed));
                self.to_100 = Some(t - (1. - fraction) * model::STEP - start);
                self.right_at_100 = Some(self.right + fraction * (path.right - self.right));
                self.heading_at_100 = Some(self.heading + fraction * (path.heading - self.heading));
            }
        }
        self.right = path.right;
        self.heading = path.heading;
    }

    fn summary(&self) -> Value {
        json!({"distance_m": self.distance, "peak_kmh":self.peak_speed*3.6,
            "peak_abs_yaw_deg_s":self.peak_yaw.to_degrees(),
            "peak_abs_beta_deg":self.peak_beta.map(f32::to_degrees),
            "launch_to_100_s":self.to_100, "right_at_100_m":self.right_at_100,
            "heading_at_100_deg":self.heading_at_100.map(f64::to_degrees),
            "end_right_m":self.right,"end_heading_deg":self.heading.to_degrees()})
    }
}

#[derive(Default)]
struct Errors {
    speed_sq: f64,
    yaw_sq: f64,
    rpm_abs: f64,
    path_sq: f64,
    beta_abs: f64,
    beta_count: u64,
    wheels: [f64; 4],
    wheel_count: u64,
}

impl Errors {
    fn add(&mut self, reference: Observation, local: Observation, path_delta: f64) {
        self.speed_sq += f64::from(local.speed - reference.speed).powi(2);
        self.yaw_sq += f64::from(local.yaw_rate - reference.yaw_rate).powi(2);
        self.rpm_abs += f64::from((local.rpm - reference.rpm).abs());
        self.path_sq += path_delta.powi(2);
        if let Some((l, r)) = local.beta().zip(reference.beta()) {
            let d = l - r;
            self.beta_abs += f64::from(d.sin().atan2(d.cos()).abs());
            self.beta_count += 1;
        }
        if let Some((l, r)) = local.omega.zip(reference.omega) {
            for (i, sum) in self.wheels.iter_mut().enumerate() {
                *sum += f64::from((l[i] - r[i]).abs());
            }
            self.wheel_count += 1;
        }
    }

    fn summary(&self, n: f64) -> Value {
        json!({"speed_rmse_kmh":(self.speed_sq/n).sqrt()*3.6,
            "yaw_rate_rmse_deg_s":(self.yaw_sq/n).sqrt().to_degrees(),
            "rpm_mae":self.rpm_abs/n, "path_rmse_m":(self.path_sq/n).sqrt(),
            "beta_mae_deg":(self.beta_count>0).then(||(self.beta_abs/self.beta_count as f64).to_degrees()),
            "beta_samples":self.beta_count,
            "wheel_mae_rad_s":(self.wheel_count>0).then(||self.wheels.map(|v|v/self.wheel_count as f64))})
    }
}

fn optional(out: &mut impl Write, value: Option<f32>) -> io::Result<()> {
    if let Some(v) = value {
        write!(out, "{v:.6}")?;
    }
    Ok(())
}

const HEADER: &str = concat!(
    "time_s,steer,gas,brake,handbrake,ref_speed_mps,sim_speed_mps,ref_rpm,sim_rpm,",
    "ref_yaw_rate_rad_s,sim_yaw_rate_rad_s,ref_beta_rad,sim_beta_rad,",
    "ref_right_m,ref_forward_m,sim_right_m,sim_forward_m,ref_gear,sim_gear,sim_steering_rad,",
    "ref_fl_rad_s,ref_fr_rad_s,ref_rl_rad_s,ref_rr_rad_s,sim_fl_rad_s,sim_fr_rad_s,sim_rl_rad_s,sim_rr_rad_s,",
    "ref_heading_rad,sim_heading_rad"
);

/// All rows belong to one continuous segment. Replay a bounded closed window
/// from a straight rolling or standing start. No state correction after launch.
pub fn replay(samples: &[Sample], cfg: Run, out: &mut impl Write) -> io::Result<Value> {
    let invalid = |msg| io::Error::new(io::ErrorKind::InvalidInput, msg);
    if samples.len() < 2
        || cfg.start_ms < samples[0].ms
        || cfg.end_ms > samples.last().unwrap().ms
        || cfg.end_ms <= cfg.start_ms
        || cfg.end_ms - cfg.start_ms > 900_000
    {
        return Err(invalid(
            "choose a window within one segment, up to 900 seconds",
        ));
    }
    let ticks = u64::from(cfg.end_ms - cfg.start_ms) * HZ / 1000;
    if ticks == 0 {
        return Err(invalid("window shorter than one simulation step"));
    }
    let mut index = samples.partition_point(|r| r.ms <= cfg.start_ms) - 1;
    let begin = index;
    let first = samples[begin];
    let t0 = u64::from(cfg.start_ms) * HZ;
    let (initial, origin) = at(samples, &mut index, t0);
    if initial.vz < -0.5 {
        return Err(invalid("choose a forward or standing start"));
    }
    let yaw = initial.yaw.unwrap_or_default();
    let [left, right] = cfg.loose;
    let surface = match cfg.loose {
        [0., 0.] => "asphalt",
        [1., 1.] => "gravel",
        _ => "mixed",
    };
    let mut sim = FlatRun::with_grade(
        cfg.car.setup(),
        cfg.tune,
        initial.speed,
        [left, right, left, right],
        cfg.grade,
    )
    .map_err(invalid)?;
    let mut prev_ref = initial;
    let mut prev_sim = Observation::local(sim.car());
    let start_gear = sim.car().gear;
    let mut path = Path::default();
    let mut local_path = Path::default();
    let mut reference = Stats::default();
    let mut local = Stats::default();
    let mut errors = Errors::default();
    let mut end_error = 0.;
    let mut rise = 0.;
    write!(
        out,
        "{HEADER},sim_handbrake_pressure,sim_ax_mps2,sim_ay_mps2"
    )?;
    for wheel in ["fl", "fr", "rl", "rr"] {
        write!(
            out,
            ",sim_{wheel}_load_n,sim_{wheel}_slip,sim_{wheel}_slip_rad,sim_{wheel}_forward_n,sim_{wheel}_right_n"
        )?;
    }
    writeln!(out)?;
    for i in 0..=ticks {
        let (r, pos) = at(samples, &mut index, t0 + i * 1000);
        let source = samples[index];
        let cmd = source.input;
        let car = sim.car();
        let l = Observation::local(car);
        if i > 0 {
            path.update(origin, yaw, pos, prev_ref, r);
        }
        if let Some((p, q)) = origin.zip(pos) {
            rise = q[1] - p[1];
        }
        let (right, forward) = (car.x, -car.z);
        local_path.right = f64::from(right);
        local_path.forward = f64::from(forward);
        local_path.heading += f64::from(turn(prev_sim.yaw.unwrap(), car.yaw));
        end_error = (path.right - f64::from(right)).hypot(path.forward - f64::from(forward));
        reference.record(i, prev_ref, r, cmd.gas, &path);
        local.record(i, prev_sim, l, cmd.gas, &local_path);
        errors.add(r, l, end_error);
        write!(
            out,
            "{:.6},{:.6},{:.6},{:.6},{:.6},{:.6},{:.6},{:.2},{:.2},{:.6},{:.6},",
            i as f64 * model::STEP,
            cmd.steer,
            cmd.gas,
            cmd.brake,
            cmd.handbrake,
            r.speed,
            l.speed,
            r.rpm,
            l.rpm,
            r.yaw_rate,
            l.yaw_rate
        )?;
        optional(out, r.beta())?;
        write!(out, ",")?;
        optional(out, l.beta())?;
        write!(
            out,
            ",{:.5},{:.5},{right:.5},{forward:.5},{},{},{:.6}",
            path.right, path.forward, source.gear, car.gear, car.steering
        )?;
        for omega in [r.omega, l.omega] {
            for wheel in 0..4 {
                write!(out, ",")?;
                optional(out, omega.map(|w| w[wheel]))?;
            }
        }
        write!(
            out,
            ",{:.7},{:.7},{:.6},{:.5},{:.5}",
            path.heading,
            local_path.heading,
            car.handbrake_pressure(),
            car.forward_accel,
            car.lateral_accel
        )?;
        for wheel in &car.wheels {
            write!(
                out,
                ",{:.2},{:.6},{:.6},{:.2},{:.2}",
                wheel.load,
                wheel.longitudinal_slip,
                wheel.slip,
                wheel.longitudinal_force,
                wheel.lateral_force
            )?;
        }
        writeln!(out)?;
        prev_ref = r;
        prev_sim = l;
        if i < ticks {
            sim.tick(cmd);
        }
    }
    let last = index + usize::from(u64::from(samples[index].ms) * HZ < t0 + ticks * 1000);
    let used = &samples[begin..=last];
    let mut warnings = Vec::new();
    if initial.vx.abs() > 0.5 || initial.yaw_rate.abs() > 0.1 || first.input.steer.abs() > 0.1 {
        warnings.push("turn in progress at start, initial transient state missing");
    }
    if i32::from(first.gear) != i32::from(start_gear) {
        warnings.push("initial gear mismatch");
    }
    if used.iter().any(|s| s.smash_dv.abs() > 0.) {
        warnings.push("smashable contact reported");
    }
    if used.iter().any(|s| s.vz < -0.5) {
        warnings.push("reverse motion in reference");
    }
    if cfg.grade != 0. {
        warnings.push("simulation uses a constant grade along the starting heading");
    } else if rise.abs() > 1. {
        warnings.push("reference elevation changes, simulation is level");
    }
    let max_gap = used
        .windows(2)
        .map(|w| w[1].ms - w[0].ms)
        .max()
        .unwrap_or(0);
    if max_gap > 50 {
        warnings.push("interpolated a gap above 50 ms");
    }
    out.flush()?;
    Ok(json!({
        "format":1, "car":cfg.car.id(), "surface":surface,"loose_left":left,"loose_right":right,
        "start_ms":cfg.start_ms, "end_ms":cfg.end_ms, "ticks":ticks, "duration_s":ticks as f64*model::STEP,
        "hz":HZ, "max_gap_ms":max_gap,"path_source":if origin.is_some(){"recorded"}else{"integrated"},
        "ordinal":first.ordinal, "pi":first.pi,"drive_type":first.drive,"max_rpm":first.max_rpm,
        "rise_m":origin.map(|_|rise), "grade":cfg.grade, "initial_speed_mps":initial.speed,
        "initial_gear":{"reference":first.gear,"local":start_gear},
        "tune":{"abs":cfg.tune.abs,"tcs":cfg.tune.tcs,"stability":cfg.tune.stability,
            "smooth_steering":cfg.tune.smooth_steering,"steer_gain":cfg.tune.steer_gain,
            "power":cfg.tune.power,"grip":cfg.tune.grip},
        "reference":reference.summary(),"local":local.summary(),"errors":errors.summary((ticks+1) as f64),
        "final_path_error_m":end_error,"warnings":warnings
    }))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::f32::consts::FRAC_PI_2;

    fn run(start_ms: u32, end_ms: u32) -> Run {
        Run {
            car: Base::B600,
            tune: Tune::default(),
            loose: [0.; 2],
            grade: 0.,
            start_ms,
            end_ms,
        }
    }

    fn compare(samples: &[Sample], cfg: Run) -> (Value, String) {
        let mut trace = Vec::new();
        let report = replay(samples, cfg, &mut trace).unwrap();
        (report, String::from_utf8(trace).unwrap())
    }

    fn column(trace: &str, key: &str) -> Vec<f64> {
        let mut lines = trace.lines();
        let col = lines
            .next()
            .unwrap()
            .split(',')
            .position(|k| k == key)
            .unwrap();
        lines
            .map(|line| line.split(',').nth(col).unwrap().parse().unwrap())
            .collect()
    }

    #[test]
    fn contact_trace_reports_the_previous_step_and_separates_lever_pressure() {
        let mut first = Sample {
            gear: 1,
            speed: 25.,
            vz: 25.,
            ..Sample::default()
        };
        first.input.handbrake = 1.;
        let last = Sample { ms: 250, ..first };
        let (_, trace) = compare(&[first, last], run(0, 250));
        let pressure = column(&trace, "sim_handbrake_pressure");
        assert_eq!(pressure[0], 0.);
        assert!(pressure[1] > 0. && pressure[1] < 1.);
        assert_eq!(pressure[30], 1.);
        assert!(column(&trace, "sim_rl_slip")[30] < -0.95);
        assert!(column(&trace, "sim_rr_forward_n")[30] < 0.);
        assert!(column(&trace, "sim_fl_load_n")[30] > 0.);
        let n = trace.lines().next().unwrap().split(',').count();
        assert!(trace.lines().all(|r| r.split(',').count() == n));
    }

    #[test]
    fn commands_do_not_anticipate_samples_and_the_end_is_a_whole_tick() {
        let a = Sample {
            ms: 40,
            gear: 1,
            ..Sample::default()
        };
        let mut b = Sample { ms: 50, ..a };
        b.input.gas = 1.;
        b.input.steer = -1.;
        let c = Sample {
            ms: 120,
            speed: 7.,
            ..b
        };
        let pair = compare(&[a, b, c], run(40, 66));
        assert_eq!(pair, compare(&[a, b, c], run(40, 66)));
        let (report, trace) = pair;
        assert_eq!(report["ticks"], 3);
        assert_eq!(report["max_gap_ms"], 70);
        assert_eq!(column(&trace, "time_s"), [0., 0.008333, 0.016667, 0.025]);
        assert_eq!(column(&trace, "gas"), [0., 0., 1., 1.]);
        assert_eq!(column(&trace, "steer"), [0., 0., -1., -1.]);
        assert_eq!(column(&trace, "ref_speed_mps"), [0., 0., 0.666667, 1.5]);
        assert!(report["errors"]["beta_mae_deg"].is_null());
        assert!(report["errors"]["wheel_mae_rad_s"].is_null());
        assert!(report["reference"]["launch_to_100_s"].is_null());
    }

    #[test]
    fn position_and_heading_use_interpolated_start_and_unwrap_at_pi() {
        let a = Sample {
            ms: 0,
            yaw: Some(FRAC_PI_2),
            position: Some([500., 20., -7.]),
            ..Sample::default()
        };
        let b = Sample {
            ms: 100,
            position: Some([502., 21., -8.]),
            ..a
        };
        let (report, trace) = compare(&[a, b], run(50, 100));
        assert_eq!(report["path_source"], "recorded");
        assert_eq!(report["rise_m"], 0.5);
        for (key, end) in [("ref_right_m", 0.5), ("ref_forward_m", 1.)] {
            let col = column(&trace, key);
            assert_eq!(col[0], 0.);
            assert_eq!(*col.last().unwrap(), end);
        }
        let a = Sample {
            yaw: Some(179f32.to_radians()),
            ..a
        };
        let b = Sample {
            yaw: Some((-179f32).to_radians()),
            ..b
        };
        let (r, _) = compare(&[a, b], run(50, 100));
        assert!((r["reference"]["end_heading_deg"].as_f64().unwrap() - 1.).abs() < 0.001);
    }

    #[test]
    fn legacy_path_uses_velocity_and_yaw_rate_in_the_body_frame() {
        let a = Sample {
            speed: 10.,
            vz: 10.,
            yaw_rate: 1.,
            ..Sample::default()
        };
        let b = Sample { ms: 100, ..a };
        let (r, t) = compare(&[a, b], run(0, 100));
        assert_eq!(r["path_source"], "integrated");
        assert!(r["rise_m"].is_null());
        assert!((column(&t, "ref_right_m")[12] - 0.04996).abs() < 0.0001);
        assert!((column(&t, "ref_forward_m")[12] - 0.99833).abs() < 0.0001);
    }

    #[test]
    fn launch_interpolates_the_crossing_and_compares_each_car_on_its_own_clock() {
        let inputs: Vec<_> = (0..=40)
            .map(|i| Sample {
                ms: i * 100,
                speed: i as f32,
                vz: i as f32,
                gear: 1,
                input: model::Input {
                    gas: 1.,
                    ..Default::default()
                },
                ..Sample::default()
            })
            .collect();
        let baseline = run(0, 4000);
        let (r, _) = compare(&inputs, baseline);
        let timed = |v: &Value| v["launch_to_100_s"].as_f64().unwrap();
        assert!((timed(&r["reference"]) - 10. / 3.6).abs() < 1e-5);
        assert!(timed(&r["local"]) > 3.);
        let center = r["local"]["right_at_100_m"].as_f64().unwrap();
        assert!((-4.4..-3.1).contains(&center));
        let offset = |loose| {
            let (v, _) = compare(&inputs, Run { loose, ..baseline });
            v["local"]["right_at_100_m"].as_f64().unwrap()
        };
        let left = offset([0.1, 0.]);
        assert!(left < center - 0.1);
        assert!(offset([0., 0.1]) > center + 0.1);
    }

    #[test]
    fn invalid_windows_and_reverse_starts_write_nothing() {
        let a = Sample::default();
        let b = Sample { ms: 100, ..a };
        let mut out = Vec::new();
        for cfg in [run(0, 8), run(0, 101), run(77, 0)] {
            assert!(replay(&[a, b], cfg, &mut out).is_err());
        }
        assert!(replay(&[Sample { vz: -2., ..a }, b], run(0, 100), &mut out).is_err());
        assert!(out.is_empty());
    }
}
