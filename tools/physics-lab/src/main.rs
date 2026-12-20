// SPDX-License-Identifier: GPL-3.0-only
//! Offline replay of numeric drive logs. No graphics, game process or network.
mod log;
mod replay;

use log::{Log, Sample};
use replay::Run;
use simulation::{Base, Tune};
use std::fs::{self, File};
use std::io::{BufReader, BufWriter, Write};
use std::path::PathBuf;
use std::process::ExitCode;

const USAGE: &str = "jh-physics-lab inspect FILE
jh-physics-lab replay FILE --out NEW_DIR [--segment N] [--start-ms T] [--end-ms T]
    [--car b600|supercar|drift|suv|rally|stock] [--smooth] [--tcs]
    [--gravel | --loose-left X --loose-right X] [--grade RISE_OVER_RUN]
    [--grip X] [--power X] [--steer-gain X]
Times use the file clock. Segment numbers start at 1. Defaults are B600 and dry level asphalt.";

fn inspect(log: &Log, out: &mut impl Write) -> std::io::Result<()> {
    writeln!(
        out,
        "{} segments, {} duplicates, {} late packets restored",
        log.segments.len(),
        log.duplicates,
        log.reordered
    )?;
    writeln!(
        out,
        "segment  start_ms    end_ms  samples  ordinal    PI  peak_kmh  path        reason"
    )?;
    for (i, segment) in log.segments.iter().enumerate() {
        let s = &segment.samples;
        let f = s[0];
        let label = |n: Option<i32>| n.map_or_else(|| "-".to_string(), |v| v.to_string());
        let path = if f.position.is_some() {
            "recorded"
        } else {
            "integrated"
        };
        let peak = s.iter().map(|r| r.speed).fold(0f32, f32::max);
        writeln!(
            out,
            "{:7} {:9} {:9} {:8} {:8} {:5} {:9.1}  {path:10}  {}",
            i + 1,
            f.ms,
            s.last().unwrap().ms,
            s.len(),
            label(f.ordinal),
            label(f.pi),
            peak * 3.6,
            segment.reason
        )?;
        for (name, active) in [
            (
                "gas",
                (|s: &Sample| s.input.gas > 0.05) as fn(&Sample) -> bool,
            ),
            ("brake", |s| s.input.brake > 0.05),
            ("handbrake", |s| s.input.handbrake > 0.05),
        ] {
            let mut events = s
                .split(|r| !active(r))
                .filter(|rows| {
                    rows.len() > 1
                        && rows.last().unwrap().ms - rows[0].ms
                            >= if name == "handbrake" { 50 } else { 500 }
                })
                .peekable();
            if events.peek().is_some() {
                write!(out, "         {name} (ms)")?;
                for rows in events {
                    write!(out, "  {}–{}", rows[0].ms, rows.last().unwrap().ms)?;
                }
                writeln!(out)?;
            }
        }
    }
    out.flush()
}

fn displayed(result: std::io::Result<()>) -> Result<(), String> {
    match result {
        Ok(()) => Ok(()),
        Err(e) if e.kind() == std::io::ErrorKind::BrokenPipe => Ok(()),
        Err(e) => Err(format!("cannot write to stdout: {e}")),
    }
}

fn number<T: std::str::FromStr>(v: Option<String>, flag: &str) -> Result<T, String> {
    v.and_then(|x| x.parse().ok())
        .ok_or_else(|| format!("expected a number for {flag}"))
}

#[derive(Debug)]
struct Options {
    out: PathBuf,
    segment: usize,
    config: Run,
}

fn options(mut args: impl Iterator<Item = String>, log: &Log) -> Result<Options, String> {
    let (mut segment, mut start, mut end, mut out) = (None, None, None, None);
    let mut car = Base::B600;
    let mut tune = Tune::default();
    let mut loose = [0.; 2];
    let mut grade = 0.;
    let mut seen = std::collections::HashSet::new();
    while let Some(flag) = args.next() {
        if !seen.insert(flag.clone()) {
            return Err(format!("duplicate flag {flag}"));
        }
        match flag.as_str() {
            "--out" => {
                out = args
                    .next()
                    .filter(|p| !p.starts_with("--"))
                    .map(PathBuf::from)
            }
            "--segment" => segment = Some(number::<usize>(args.next(), &flag)?),
            "--start-ms" => start = Some(number::<u32>(args.next(), &flag)?),
            "--end-ms" => end = Some(number::<u32>(args.next(), &flag)?),
            "--gravel" => loose = [1.; 2],
            "--grade" => {
                grade = number::<f32>(args.next(), &flag)?;
                if !(-0.3..=0.3).contains(&grade) {
                    return Err("--grade must be in -0.3 to 0.3".into());
                }
            }
            "--loose-left" | "--loose-right" => {
                let value = number::<f32>(args.next(), &flag)?;
                if !(0.0..=1.).contains(&value) {
                    return Err(format!("{flag} must be in 0–1"));
                }
                loose[usize::from(flag == "--loose-right")] = value;
            }
            "--tcs" => tune.tcs = true,
            "--smooth" => tune.smooth_steering = true,
            "--power" | "--grip" | "--steer-gain" => {
                let value = number::<f32>(args.next(), &flag)?;
                if !(0.5..=1.5).contains(&value) {
                    return Err(format!("{flag} must be in 0.5–1.5"));
                }
                match flag.as_str() {
                    "--grip" => tune.grip = value,
                    "--power" => tune.power = value,
                    _ => tune.steer_gain = value,
                }
            }
            "--car" => {
                let id = args.next().ok_or("missing car")?;
                car = Base::PLAYABLE
                    .into_iter()
                    .chain([Base::Stock])
                    .find(|b| b.id() == id)
                    .ok_or_else(|| format!("unknown car {id}"))?;
            }
            _ => return Err(format!("unknown option {flag}")),
        }
    }
    if seen.contains("--gravel")
        && (seen.contains("--loose-left") || seen.contains("--loose-right"))
    {
        return Err("choose --gravel or individual loose fractions".into());
    }
    let out = out
        .filter(|p| p.file_name().is_some())
        .ok_or("--out needs a new directory name")?;
    let mut matching = log.segments.iter().enumerate().filter(|(idx, s)| {
        let (first, last) = (s.samples[0].ms, s.samples.last().unwrap().ms);
        segment.is_none_or(|n| *idx + 1 == n)
            && [start, end]
                .into_iter()
                .flatten()
                .all(|ms| (first..=last).contains(&ms))
    });
    let (index, s) = matching
        .next()
        .ok_or("no single segment contains this window, run inspect")?;
    if matching.next().is_some() {
        return Err("choose a segment with --segment N or a unique time range".into());
    }
    let start_ms = start.unwrap_or(s.samples[0].ms);
    let end_ms = end.unwrap_or(s.samples.last().unwrap().ms);
    if end_ms <= start_ms || !(9..=900000).contains(&(end_ms - start_ms)) {
        return Err("choose a window of 9–900000 ms".into());
    }
    Ok(Options {
        out,
        segment: index,
        config: Run {
            start_ms,
            end_ms,
            car,
            loose,
            grade,
            tune,
        },
    })
}

fn execute(mut args: impl Iterator<Item = String>) -> Result<(), String> {
    let command = args.next().unwrap_or_default();
    if matches!(command.as_str(), "--help" | "-h") {
        return displayed(writeln!(std::io::stdout().lock(), "{USAGE}"));
    }
    if !matches!(command.as_str(), "inspect" | "replay") {
        return Err(USAGE.into());
    }
    let path = args.next().ok_or(USAGE)?;
    let file = File::open(&path).map_err(|e| format!("cannot open input: {e}"))?;
    let log = log::read(BufReader::new(file))?;
    if command == "inspect" {
        if args.next().is_some() {
            return Err(USAGE.into());
        }
        return displayed(inspect(&log, &mut std::io::stdout().lock()));
    }
    let opts = options(args, &log)?;
    let samples = &log.segments[opts.segment].samples;
    // Refuse an existing directory, including a previous run with the same name.
    let out = &opts.out;
    let mut directory = fs::DirBuilder::new();
    #[cfg(unix)]
    std::os::unix::fs::DirBuilderExt::mode(&mut directory, 0o700);
    directory
        .create(out)
        .map_err(|e| format!("cannot create {}: {e}", out.display()))?;
    let write_run = || -> std::io::Result<String> {
        let mut trace = BufWriter::new(File::create_new(out.join("trace.csv"))?);
        let mut summary = replay::replay(samples, opts.config, &mut trace)?;
        summary["segment"] = (opts.segment + 1).into();
        summary["source_duplicates"] = log.duplicates.into();
        summary["source_reordered"] = log.reordered.into();
        let mut report = File::create_new(out.join("summary.json"))?;
        let text = format!("{summary:#}");
        writeln!(report, "{text}")?;
        Ok(text)
    };
    let summary = write_run()
        .map_err(|e| format!("replay failed, discard incomplete {}: {e}", out.display()))?;
    displayed(writeln!(std::io::stdout().lock(), "{summary}"))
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
    use log::Segment;

    #[test]
    fn windows_cannot_cross_breaks_or_silently_choose_one_of_two_overlapping_drives() {
        let segment = |a, b| Segment {
            reason: "test",
            samples: [a, b]
                .map(|ms| Sample {
                    ms,
                    ..Sample::default()
                })
                .to_vec(),
        };
        let log = Log {
            segments: vec![segment(0, 80), segment(60, 120)],
            ..Log::default()
        };
        let parse = |s: &str| options(s.split_whitespace().map(str::to_string), &log);
        for args in [
            "--out comparison",
            "--out comparison --start-ms 0 --end-ms 120",
            "--out comparison --start-ms 60 --end-ms 80",
            "--out comparison --segment 0",
            "--out comparison --segment 1 --power NaN",
            "--out comparison --segment 1 --grade NaN",
            "--out comparison --segment 1 --grade -0.301",
            "--out comparison --segment 1 --loose-left 0.1 --gravel",
            "--out comparison --segment 1 --tcs --tcs",
            "--segment 1 --out --gravel",
        ] {
            assert!(parse(args).is_err(), "{args}");
        }
        let opts =
            parse("--out first --car drift --start-ms 90 --loose-right 0.1 --tcs --grade -0.008")
                .unwrap();
        assert_eq!(opts.config.grade, -0.008);
        assert_eq!(opts.segment, 1);
        assert_eq!(opts.config.end_ms, 120);
        assert_eq!(opts.config.car.id(), "drift");
        assert_eq!(opts.config.loose, [0., 0.1]);
        assert!(opts.config.tune.tcs);
    }
}
