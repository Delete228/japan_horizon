// SPDX-License-Identifier: GPL-3.0-only
//! Replay raw gamepad samples on the same fixed clock as the client.
use model::{STEP, StickResponse};
use simulation::{Base, FlatRun, Tune};
use std::fs::File;
use std::io::{self, BufRead, BufReader, BufWriter, Read, Write};
use std::process::ExitCode;

const USAGE: &str = "jh-pad-lab CAR INPUT.csv OUT.csv [--speed-mps VALUE] [--gravel] [--grade VALUE] [--progressive]
CAR is b600, supercar, suv, rally, drift or stock. OUT.csv must be new.
Input columns are t_us,x,rt,lt,a. Use elapsed microseconds up to 15 minutes.
Stick response is linear by default. Use --progressive for the progressive curve.
Grade is rise/run in -0.3..0.3, positive uphill along the starting direction.";
const HZ: u64 = (1. / STEP) as u64;
const SECOND_US: u64 = 1_000_000;
const MAX_LINE: u64 = 4096;
const KEYS: [&str; 5] = ["t_us", "x", "rt", "lt", "a"];

#[derive(Clone, Copy, Debug, Default, PartialEq)]
struct Pad {
    x: f32,
    rt: f32,
    lt: f32,
    a: bool,
}

// Numeric CSV, one record per line. Ignore commas inside quoted extra fields.
fn fields(line: &str) -> Result<Vec<&str>, &'static str> {
    let mut quoted = false;
    let mut row = Vec::new();
    for value in line.split(|c| {
        if c == '"' {
            quoted = !quoted;
        }
        c == ',' && !quoted
    }) {
        let value = value.trim();
        row.push(if let Some(inner) = value.strip_prefix('"') {
            inner.strip_suffix('"').ok_or("invalid quoted field")?
        } else {
            value
        });
    }
    if quoted {
        return Err("unclosed quote");
    }
    Ok(row)
}

fn sample([time, x, rt, lt, a]: [&str; 5]) -> Result<(u64, Pad), &'static str> {
    let time = time.parse::<u64>().map_err(|_| "invalid t_us")?;
    if time > 900 * SECOND_US {
        return Err("t_us exceeds 15 minutes");
    }
    let axis = |v: &str, min: f32| v.parse::<f32>().ok().filter(|f| (min..=1.).contains(f));
    let pad = Pad {
        x: axis(x, -1.).ok_or("expected x in -1..1")?,
        rt: axis(rt, 0.).ok_or("expected rt in 0..1")?,
        lt: axis(lt, 0.).ok_or("expected lt in 0..1")?,
        a: match a {
            "0" => false,
            "1" => true,
            _ => return Err("expected a to be 0 or 1"),
        },
    };
    Ok((time, pad))
}

fn commands(mut reader: impl BufRead) -> Result<Vec<Pad>, String> {
    let mut line = String::new();
    let mut indices = [0; 5];
    let mut width = 0;
    let mut ticks = Vec::new();
    let mut last = Pad::default();
    let mut last_us = None;
    for n in 1usize.. {
        line.clear();
        let error = |msg: &str| format!("line {n}: {msg}");
        let bytes = reader
            .by_ref()
            .take(MAX_LINE + 1)
            .read_line(&mut line)
            .map_err(|e| error(&e.to_string()))?;
        if bytes == 0 {
            break;
        }
        if bytes as u64 > MAX_LINE {
            return Err(error("row exceeds 4096 bytes"));
        }
        let row = fields(line.trim_start_matches('\u{feff}')).map_err(error)?;
        if n == 1 {
            width = row.len();
            for (index, key) in indices.iter_mut().zip(KEYS) {
                let mut matches = row.iter().enumerate().filter(|(_, field)| **field == key);
                *index = matches
                    .next()
                    .ok_or_else(|| error(&format!("missing {key}")))?
                    .0;
                if matches.next().is_some() {
                    return Err(error(&format!("duplicate {key}")));
                }
            }
            continue;
        }
        if row.len() != width {
            return Err(error("row width differs from header"));
        }
        let (us, pad) = sample(indices.map(|i| row[i])).map_err(error)?;
        if last_us.is_some_and(|t| us < t) {
            return Err(error("t_us went backwards"));
        }
        // Fill only ticks strictly before this sample. Exact ties use the
        // last row at that timestamp. Inputs before the first sample are neutral.
        let next = (us * HZ).div_ceil(SECOND_US);
        ticks.resize(next as usize, last);
        last = pad;
        last_us = Some(us);
    }
    let end = last_us.ok_or("no gamepad samples")? * HZ / SECOND_US;
    ticks.resize(end as usize + 1, last);
    Ok(ticks)
}

fn replay(
    mut run: FlatRun,
    response: StickResponse,
    ticks: &[Pad],
    mut out: impl Write,
) -> io::Result<()> {
    write!(
        out,
        "time_s,x,rt,lt,a,steer,gas,brake,handbrake,speed_mps,vx_mps,vz_mps,yaw_rate_rad_s,beta_rad,heading_rad,right_m,forward_m,rack_rad,ax_mps2,az_mps2,rpm,gear"
    )?;
    for w in ["fl", "fr", "rl", "rr"] {
        write!(
            out,
            ",omega_{w}_rad_s,slip_{w},slip_angle_{w}_rad,load_{w}_n,compression_{w}_m,lateral_{w}_n,longitudinal_{w}_n"
        )?;
    }
    writeln!(out)?;
    let mut heading = 0f64;
    for (i, pad) in ticks.iter().enumerate() {
        let cmd = response.gamepad(pad.x, pad.rt, pad.lt, pad.a);
        // State at t precedes this row's command. X is right, Z is forward
        // in the local trace. The simulation faces world -Z at the start.
        let car = run.car();
        write!(
            out,
            "{},{},{},{},{},{},{},{},{}",
            i as f64 * STEP,
            pad.x,
            pad.rt,
            pad.lt,
            u8::from(pad.a),
            cmd.steer,
            cmd.gas,
            cmd.brake,
            cmd.handbrake
        )?;
        write!(
            out,
            ",{},{},{},{},{},{},{},{},{},{},{},{},{}",
            car.speed.hypot(car.side_speed),
            car.side_speed,
            car.speed,
            car.yaw_rate,
            car.side_speed.atan2(car.speed),
            heading,
            car.x,
            -car.z,
            car.steering,
            car.lateral_accel,
            car.forward_accel,
            car.rpm,
            car.gear
        )?;
        for w in &car.wheels {
            write!(
                out,
                ",{},{},{},{},{},{},{}",
                w.omega,
                w.longitudinal_slip,
                w.slip,
                w.load,
                w.compression,
                w.lateral_force,
                w.longitudinal_force
            )?;
        }
        writeln!(out)?;
        let previous = car.yaw;
        run.tick(cmd);
        let delta = f64::from(run.car().yaw) - f64::from(previous);
        heading += delta.sin().atan2(delta.cos());
    }
    out.flush()
}

fn scenario(
    car: Base,
    mut args: impl Iterator<Item = String>,
) -> Result<(FlatRun, StickResponse), String> {
    let mut speed = None;
    let mut grade = None;
    let mut gravel = false;
    let mut response = StickResponse::Linear;
    while let Some(flag) = args.next() {
        match flag.as_str() {
            "--speed-mps" if speed.is_none() => {
                speed = Some(
                    args.next()
                        .and_then(|s| s.parse().ok())
                        .ok_or("expected a speed in m/s")?,
                );
            }
            "--gravel" if !gravel => gravel = true,
            "--progressive" if response == StickResponse::Linear => {
                response = StickResponse::Progressive;
            }
            "--grade" if grade.is_none() => {
                grade = Some(
                    args.next()
                        .and_then(|s| s.parse().ok())
                        .ok_or("expected a grade as rise/run")?,
                );
            }
            _ => return Err(format!("unknown or repeated flag {flag}")),
        }
    }
    let surface = if gravel { [1.; 4] } else { [0.; 4] };
    let run = FlatRun::with_grade(
        car.setup(),
        Tune::default(),
        speed.unwrap_or(0.),
        surface,
        grade.unwrap_or(0.),
    )
    .map_err(String::from)?;
    Ok((run, response))
}

fn execute(mut args: impl Iterator<Item = String>) -> Result<(), String> {
    let id = args.next().ok_or(USAGE)?;
    if matches!(id.as_str(), "--help" | "-h") {
        println!("{USAGE}");
        return Ok(());
    }
    let car = Base::PLAYABLE
        .into_iter()
        .chain([Base::Stock])
        .find(|base| base.id() == id)
        .ok_or_else(|| format!("unknown car {id}"))?;
    let input = args.next().filter(|v| !v.starts_with("--")).ok_or(USAGE)?;
    let output = args.next().filter(|v| !v.starts_with("--")).ok_or(USAGE)?;
    let (run, response) = scenario(car, args)?;
    let source = File::open(&input).map_err(|e| format!("cannot open {input}: {e}"))?;
    let ticks = commands(BufReader::new(source))?;
    let mut options = File::options();
    #[cfg(unix)]
    std::os::unix::fs::OpenOptionsExt::mode(&mut options, 0o600);
    let file = options
        .write(true)
        .create_new(true)
        .open(&output)
        .map_err(|e| format!("cannot create {output}: {e}"))?;
    replay(run, response, &ticks, BufWriter::new(file))
        .map_err(|e| format!("incomplete trace in {output}: {e}"))
}

fn main() -> ExitCode {
    match execute(std::env::args().skip(1)) {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("{e}");
            ExitCode::FAILURE
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use model::Input;

    #[test]
    fn grade_is_a_signed_fraction_on_either_surface() {
        let parse = |args: &str| scenario(Base::Rally, args.split_whitespace().map(String::from));
        assert_eq!(parse("").unwrap().0.car().pitch, 0.);
        for options in ["--speed-mps 20", "--speed-mps 20 --gravel"] {
            let coast = |grade| {
                let (mut run, _) = parse(&format!("{options} --grade {grade}")).unwrap();
                run.tick(Input::default());
                run.car().speed
            };
            assert!(coast(-0.008) > coast(0.) && coast(0.) > coast(0.008));
        }
        for options in [
            "--grade",
            "--grade NaN",
            "--grade 0.8",
            "--grade -0.301",
            "--grade 0 --grade 0",
        ] {
            assert!(parse(options).is_err(), "{options}");
        }
    }

    #[test]
    fn holds_the_latest_sample_without_rounding_timestamps_to_ticks() {
        let csv = "\u{feff}lt,extra,a,t_us,rt,x\r\n\
                   0,\"a,b\",0,8333,0.5,-0.8\r\n\
                   0,x,0,8334,1,0.2\r\n\
                   1,x,0,25000,0,0.5\r\n\
                   1,x,1,25000,0,0.5\r\n\
                   0,x,0,41667,0,0\r\n";
        let samples = commands(csv.as_bytes()).unwrap();
        assert_eq!(samples.len(), 6);
        assert_eq!(samples[0], Pad::default());
        assert_eq!((samples[1].x, samples[1].rt), (-0.8, 0.5));
        assert_eq!(samples[2].x, 0.2);
        assert!(samples[3].a);
        assert_eq!(samples[3].lt, 1.);
        assert_eq!(samples[3..], [samples[3]; 3]);
        assert_eq!(
            commands(b"t_us,x,rt,lt,a\n0,0,0,0,0\n25000,0,1,0,0".as_slice()).unwrap()[3].rt,
            1.
        );
    }

    #[test]
    fn rejects_malformed_or_unbounded_input() {
        for csv in [
            "",
            "t_us,x,rt,lt,a",
            "t_us,x,rt,lt\n0,1,0,0",
            "t_us,x,rt,lt,a,x\n0,1,0,0,0,0",
        ] {
            assert!(commands(csv.as_bytes()).is_err(), "{csv}");
        }
        for row in [
            "-1,0,0,0,0",
            "18446744073709551615,0,0,0,0",
            "900000001,0,0,0,0",
            "0,-1.1,0,0,0",
            "0,0,-0.01,0,0",
            "0,0,0,2,0",
            "0,0,0,0,2",
            "0,NaN,0,0,0",
            "0,0,inf,0,0",
            "0,0,0,NaN,0",
            "0,0,0,0",
            "0,0,0,0,0,0",
            "0,0,0,0,\"0",
            "500,0,0,0,0\n499,0,0,0,0",
        ] {
            let csv = format!("t_us,x,rt,lt,a\n{row}");
            assert!(commands(csv.as_bytes()).is_err(), "{row}");
        }
        let long = "x".repeat(MAX_LINE as usize + 1);
        assert!(commands(long.as_bytes()).unwrap_err().contains("4096"));
    }

    #[test]
    fn trace_pairs_raw_and_client_inputs_with_state_before_each_tick() {
        let parse = |args: &str| scenario(Base::Rally, args.split_whitespace().map(String::from));
        assert!(parse("--progressive --progressive").is_err());
        for (flags, expected) in [
            ("", StickResponse::Linear),
            ("--progressive", StickResponse::Progressive),
        ] {
            let (run, response) = parse(&format!("--speed-mps 20 {flags} --gravel")).unwrap();
            assert_eq!(response, expected);
            check_trace(run, response);
        }
    }

    fn check_trace(mut run: FlatRun, response: StickResponse) {
        let pad = Pad {
            x: 0.5,
            rt: 0.5,
            lt: 0.5,
            a: true,
        };
        let mut out = Vec::new();
        replay(run.clone(), response, &[pad, Pad::default()], &mut out).unwrap();
        let text = String::from_utf8(out).unwrap();
        let mut lines = text.lines();
        let header = lines.next().unwrap().split(',').collect::<Vec<_>>();
        let rows = lines
            .map(|line| {
                line.split(',')
                    .map(|v| v.parse::<f32>().unwrap())
                    .collect::<Vec<_>>()
            })
            .collect::<Vec<_>>();
        assert_eq!(rows.len(), 2);
        assert_eq!(header.len(), 22 + 7 * 4);
        assert!(rows.iter().all(|row| row.len() == header.len()));
        let at = |tick: usize, name: &str| {
            rows[tick][header.iter().position(|&field| field == name).unwrap()]
        };
        assert_eq!(&rows[0][..5], &[0., 0.5, 0.5, 0.5, 1.]);
        let cmd = response.gamepad(0.5, 0.5, 0.5, true);
        assert_eq!(
            &rows[0][5..9],
            &[cmd.steer, cmd.gas, cmd.brake, cmd.handbrake]
        );
        assert_eq!(at(0, "speed_mps"), 20.);
        assert_eq!(at(0, "rack_rad"), 0.);
        assert_eq!(at(1, "time_s"), STEP as f32);
        assert_eq!(at(1, "steer"), 0.);
        run.tick(cmd);
        let car = run.car();
        assert!(car.steering > 0. && car.z < 0.);
        assert_eq!(at(1, "rack_rad"), car.steering);
        assert_eq!(at(1, "vx_mps"), car.side_speed);
        assert_eq!(at(1, "vz_mps"), car.speed);
        assert_eq!(at(1, "right_m"), car.x);
        assert_eq!(at(1, "forward_m"), -car.z);
        assert_eq!(at(1, "omega_rl_rad_s"), car.wheels[2].omega);
        assert_eq!(at(1, "load_rr_n"), car.wheels[3].load);
    }
}
