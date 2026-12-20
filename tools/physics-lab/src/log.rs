// SPDX-License-Identifier: GPL-3.0-only
//! Bounded reader for numeric jh-drive-log exports. Keep receiver order until
//! we know whether a late datagram belongs to the same continuous drive.
use model::Input;
use std::collections::BTreeMap;
use std::io::{BufRead, Read};

const MAX_ROWS: usize = 450_000;
const MAX_LINE: u64 = 4096;
const REORDER_MS: u32 = 250;
const GAME_GAP_MS: u32 = 100;
// A short network stall can deliver a burst of consecutive game frames.
// Longer pauses still split the capture even when the game clock stood still.
const RECEIVER_GAP_MS: u64 = 500;
const BASE: &str = "t_ms,speed_mps,rpm,ax_mps2,az_mps2,vx_mps,vz_mps,yaw_rate_rad_s,slip_rl,slip_rr,throttle,brake,handbrake,gear,steer";
const DYNAMICS: &str = ",performance_index,drive_type,max_rpm,power_w,torque_nm,slip_fl,slip_fr,omega_fl_rad_s,omega_fr_rad_s,omega_rl_rad_s,omega_rr_rad_s,slip_angle_fl,slip_angle_fr,slip_angle_rl,slip_angle_rr";
const TRAJECTORY: &str = concat!(
    ",position_x_m,position_y_m,position_z_m,yaw_rad,pitch_rad,roll_rad,car_ordinal,smash_dv_mps,received_ms",
    ",suspension_fl_m,suspension_fr_m,suspension_rl_m,suspension_rr_m",
    ",combined_slip_fl,combined_slip_fr,combined_slip_rl,combined_slip_rr,boost_psi,clutch",
    ",puddle_fl,puddle_fr,puddle_rl,puddle_rr,rumble_strip_fl,rumble_strip_fr,rumble_strip_rl,rumble_strip_rr",
);

#[derive(Clone, Copy, Debug, Default)]
pub struct Sample {
    pub ms: u32,
    pub speed: f32,
    pub rpm: f32,
    pub vx: f32,
    pub vz: f32,
    pub yaw_rate: f32,
    pub gear: u8,
    pub input: Input,
    pub position: Option<[f32; 3]>,
    pub yaw: Option<f32>,
    pub ordinal: Option<i32>,
    pub pi: Option<i32>,
    pub drive: Option<i32>,
    pub max_rpm: Option<f32>,
    pub wheel_omega: Option<[f32; 4]>,
    pub smash_dv: f32,
    pub received_ms: Option<u64>,
}

#[derive(Debug)]
pub struct Segment {
    pub samples: Vec<Sample>,
    pub reason: &'static str,
}

#[derive(Default, Debug)]
pub struct Log {
    pub segments: Vec<Segment>,
    pub duplicates: usize,
    pub reordered: usize,
}

fn parse(header: &[&str], line: &str) -> Result<Sample, String> {
    let mut values = line.split(',');
    let mut s = Sample::default();
    let mut position = [0.; 3];
    let mut wheels = [0.; 4];
    for &key in header {
        let raw = values.next().ok_or_else(|| format!("missing {key}"))?;
        let bad = || format!("invalid {key}");
        let byte = || raw.parse::<u8>().map_err(|_| bad());
        let pedal = || byte().map(|v| f32::from(v) / 255.);
        match key {
            "t_ms" => s.ms = raw.parse().map_err(|_| bad())?,
            "received_ms" => s.received_ms = Some(raw.parse().map_err(|_| bad())?),
            "performance_index" => s.pi = Some(raw.parse().map_err(|_| bad())?),
            "car_ordinal" => s.ordinal = Some(raw.parse().map_err(|_| bad())?),
            "drive_type" => {
                s.drive = Some(
                    raw.parse()
                        .ok()
                        .filter(|v| (0..=2).contains(v))
                        .ok_or_else(bad)?,
                )
            }
            "throttle" => s.input.gas = pedal()?,
            "brake" => s.input.brake = pedal()?,
            "handbrake" => s.input.handbrake = pedal()?,
            "gear" => s.gear = byte()?,
            "clutch" => {
                byte()?;
            }
            "steer" => {
                let v = raw.parse::<i8>().map_err(|_| bad())?;
                if v == i8::MIN {
                    return Err(bad());
                }
                s.input.steer = f32::from(v) / 127.;
            }
            _ if key.starts_with("puddle_") || key.starts_with("rumble_strip_") => {
                if byte()? > 1 {
                    return Err(bad());
                }
            }
            _ => {
                // A corrupt unused channel is still a corrupt packet.
                let x = raw.parse::<f32>().map_err(|_| bad())?;
                if !x.is_finite() {
                    return Err(bad());
                }
                match key {
                    "speed_mps" if x < 0. => return Err(bad()),
                    "speed_mps" => s.speed = x,
                    "rpm" => s.rpm = x,
                    "vx_mps" => s.vx = x,
                    "vz_mps" => s.vz = x,
                    "yaw_rate_rad_s" => s.yaw_rate = x,
                    "max_rpm" => s.max_rpm = Some(x),
                    "smash_dv_mps" => s.smash_dv = x,
                    "position_x_m" => position[0] = x,
                    "position_y_m" => position[1] = x,
                    "position_z_m" => position[2] = x,
                    "yaw_rad" => s.yaw = Some(x),
                    "omega_fl_rad_s" => wheels[0] = x,
                    "omega_fr_rad_s" => wheels[1] = x,
                    "omega_rl_rad_s" => wheels[2] = x,
                    "omega_rr_rad_s" => wheels[3] = x,
                    _ => {}
                }
            }
        }
    }
    if values.next().is_some() {
        return Err("extra column".into());
    }
    s.position = s.ordinal.map(|_| position);
    s.wheel_omega = s.pi.map(|_| wheels);
    Ok(s)
}

impl Sample {
    fn boundary(&self, next: &Self) -> Option<&'static str> {
        if self.ordinal != next.ordinal
            || self.pi != next.pi
            || self.drive != next.drive
            || self.max_rpm.map(f32::round) != next.max_rpm.map(f32::round)
        {
            Some("vehicle change")
        } else if self.ms.saturating_sub(next.ms) > REORDER_MS {
            Some("timestamp reset")
        } else {
            None
        }
    }

    fn gap(&self, next: &Self) -> Option<&'static str> {
        let dt = next.ms - self.ms;
        if dt > GAME_GAP_MS {
            return Some("packet gap");
        }
        if let (Some(a), Some(b)) = (self.position, next.position) {
            let distance = (b[0] - a[0]).hypot(b[1] - a[1]).hypot(b[2] - a[2]);
            // Allow quantization and jitter, but never replay across a teleport.
            let travel = self.speed.max(next.speed) * dt as f32 / 1000.;
            if distance > 2. + 1.5 * travel {
                return Some("position jump");
            }
        }
        None
    }
}

impl Log {
    fn push(&mut self, sample: Sample, boundary: Option<&'static str>) {
        let last = self.segments.last().and_then(|s| s.samples.last());
        if let Some(reason) = boundary.or_else(|| last?.gap(&sample)) {
            self.segments.push(Segment {
                samples: Vec::new(),
                reason,
            });
        }
        self.segments.last_mut().unwrap().samples.push(sample);
    }
}

fn line(reader: &mut impl BufRead, buf: &mut String) -> Result<bool, String> {
    buf.clear();
    let n = reader
        .take(MAX_LINE + 1)
        .read_line(buf)
        .map_err(|e| e.to_string())?;
    if n as u64 > MAX_LINE {
        return Err("CSV line exceeds 4096 bytes".into());
    }
    Ok(n > 0)
}

pub fn read(mut reader: impl BufRead) -> Result<Log, String> {
    let mut header = String::new();
    line(&mut reader, &mut header)?;
    let header = header.trim_end_matches(['\r', '\n']);
    let tail = header.strip_prefix(BASE);
    if !matches!(tail, Some("") | Some(DYNAMICS))
        && tail.and_then(|s| s.strip_prefix(DYNAMICS)) != Some(TRAJECTORY)
    {
        return Err("expected a jh-drive-log CSV header".into());
    }
    let columns = header.split(',').collect::<Vec<_>>();
    let mut log = Log::default();
    let mut pending = BTreeMap::<u32, Sample>::new();
    let mut start = Some("start");
    let mut arrival = None;
    let mut buf = String::new();
    for index in 0..=MAX_ROWS {
        if !line(&mut reader, &mut buf)? {
            break;
        }
        if index == MAX_ROWS {
            return Err("CSV exceeds 450000 data rows".into());
        }
        let s = parse(&columns, buf.trim_end_matches(['\r', '\n']))
            .map_err(|why| format!("line {}: {why}", index + 2))?;
        // Receiver time stays in arrival order even if game time runs backward.
        let boundary = match (arrival, s.received_ms) {
            (Some(a), Some(b)) if b < a || b - a > RECEIVER_GAP_MS => Some("receiver gap"),
            _ => pending
                .last_key_value()
                .and_then(|(_, prev)| prev.boundary(&s)),
        };
        arrival = s.received_ms;
        // Keep at most 251 distinct integer times. A missing packet can still
        // arrive after its successor, so check forward gaps only on emission.
        while pending
            .first_key_value()
            .is_some_and(|(&ms, _)| boundary.is_some() || s.ms.saturating_sub(ms) > REORDER_MS)
        {
            log.push(pending.pop_first().unwrap().1, start.take());
        }
        if boundary.is_some() {
            start = boundary;
        }
        let late = pending.last_key_value().is_some_and(|(&ms, _)| ms > s.ms);
        if pending.insert(s.ms, s).is_some() {
            log.duplicates += 1;
        } else if late {
            log.reordered += 1;
        }
    }
    for s in pending.into_values() {
        log.push(s, start.take());
    }
    if log.segments.is_empty() {
        return Err("CSV contains no samples".into());
    }
    Ok(log)
}

#[cfg(test)]
mod tests {
    use super::*;

    const ROW: &str = ",10,4000,-0.3,0,1,9.95,-0.1,0,0,128,255,17,11,-127";
    const EXTRA: &str = ",600,2,9000,220,30,0,0,1,2,3,4,0,0,0,0";

    fn path(ms: u32, received: u64, x: i32, car: u32) -> String {
        format!(
            "{ms}{ROW}{EXTRA},{x},3,-1,0.5,0,0,{car},2.5,{received},0,0,0,0,0,0,0,0,6,128,0,0,0,1,0,0,1,0"
        )
    }

    fn trajectory(rows: &[String]) -> Log {
        read(format!("{BASE}{DYNAMICS}{TRAJECTORY}\n{}", rows.join("\n")).as_bytes()).unwrap()
    }

    #[test]
    fn legacy_columns_normalize_once_and_preserve_clock() {
        let log = read(format!("{BASE}\r\n400{ROW}\r\n").as_bytes()).unwrap();
        let sample = log.segments[0].samples[0];
        assert_eq!((sample.ms, sample.gear), (400, 11));
        assert_eq!(
            sample.input,
            Input {
                steer: -1.,
                gas: 128. / 255.,
                brake: 1.,
                handbrake: 17. / 255.,
            }
        );
        assert_eq!((sample.position, sample.pi, sample.yaw), (None, None, None));
        let changed = EXTRA.replace(",600,", ",601,");
        let data = format!("{BASE}{DYNAMICS}\n5{ROW}{EXTRA}\n5{ROW}{changed}");
        let log = read(data.as_bytes()).unwrap();
        assert_eq!(log.duplicates, 0);
        assert_eq!(log.segments[1].reason, "vehicle change");
        assert_eq!(
            log.segments[1].samples[0].wheel_omega,
            Some([1., 2., 3., 4.])
        );
    }

    #[test]
    fn reorder_then_check_gaps_and_keep_last_duplicate() {
        let last = ROW.replace("11,-127", "0,127");
        let data = format!(
            "{BASE}\n0{ROW}\n300{ROW}\n50{ROW}\n50{last}\n150{ROW}\n250{ROW}\n401{ROW}\n150{ROW}"
        );
        let log = read(data.as_bytes()).unwrap();
        assert_eq!((log.reordered, log.duplicates), (3, 1));
        assert_eq!(log.segments.len(), 3);
        let first = &log.segments[0].samples;
        assert_eq!(
            first.iter().map(|s| s.ms).collect::<Vec<_>>(),
            [0, 50, 150, 250, 300]
        );
        assert_eq!((first[1].gear, first[1].input.steer), (0, 1.));
        assert_eq!(log.segments[1].reason, "packet gap");
        assert_eq!(log.segments[2].reason, "timestamp reset");
    }

    #[test]
    fn separate_receiver_pauses_before_sorting_and_check_jumps_afterward() {
        let log = trajectory(&[
            path(0, 0, 1, 1),
            path(100, 100, 2, 1),
            path(50, 180, 2, 1),
            path(110, 680, 2, 1),
            path(110, 1181, 2, 1),
            path(120, 1200, 30, 1),
            path(130, 1210, 31, 2),
            path(140, 0, 31, 2),
        ]);
        assert_eq!(log.segments[0].samples.len(), 4);
        let s = log.segments[0].samples[1];
        assert_eq!((s.ms, s.received_ms), (50, Some(180)));
        assert_eq!((s.position, s.yaw), (Some([2., 3., -1.]), Some(0.5)));
        assert_eq!(s.smash_dv, 2.5);
        assert_eq!(
            log.segments.iter().map(|s| s.reason).collect::<Vec<_>>(),
            [
                "start",
                "receiver gap",
                "position jump",
                "vehicle change",
                "receiver gap"
            ]
        );
    }

    #[test]
    fn reject_bad_fields_and_partial_rows() {
        for bad in [
            ROW.replacen(",10,", ",-1,", 1),
            ROW.replace("128,", "256,"),
            ROW.replace("-127", "-128"),
            ROW.replace("-0.3", "NaN"),
            ROW.replace("4000", "1e100"),
            ROW.replace(",-127", ""),
            format!("{ROW},1"),
        ] {
            let error = read(format!("{BASE}\n0{bad}").as_bytes()).unwrap_err();
            assert!(error.starts_with("line 2"));
        }
        assert!(read(format!("{BASE}\n").as_bytes()).is_err());
        assert!(read(format!("{BASE},t_ms\n0{ROW},1").as_bytes()).is_err());
        let oversized = format!("{BASE}\n{}", "1".repeat(MAX_LINE as usize + 1));
        assert!(read(oversized.as_bytes()).unwrap_err().contains("4096"));
    }
}
