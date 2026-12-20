//! Loopback by default, opt-in LAN receiver for the 324-byte Horizon 6 Data Out format.
//! https://support.forza.net/hc/en-us/articles/51744149102611
use std::{
    env,
    fs::File,
    io::{self, BufRead, IsTerminal, Write},
    net::{Ipv4Addr, SocketAddr, UdpSocket},
    path::PathBuf,
    process::ExitCode,
    sync::mpsc::{self, Receiver},
    thread,
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

const PORT: u16 = 49000;
const MAX_ROWS: u64 = 450_000; // 15 minutes at 500 samples per second.
const HEADER: &str = "t_ms,speed_mps,rpm,ax_mps2,az_mps2,vx_mps,vz_mps,yaw_rate_rad_s,slip_rl,slip_rr,throttle,brake,handbrake,gear,steer";
const EXTRA_HEADER: &str = ",performance_index,drive_type,max_rpm,power_w,torque_nm,slip_fl,slip_fr,omega_fl_rad_s,omega_fr_rad_s,omega_rl_rad_s,omega_rr_rad_s,slip_angle_fl,slip_angle_fr,slip_angle_rl,slip_angle_rr";
const TRAJECTORY_HEADER: &str = concat!(
    ",position_x_m,position_y_m,position_z_m,yaw_rad,pitch_rad,roll_rad,car_ordinal,smash_dv_mps,received_ms",
    ",suspension_fl_m,suspension_fr_m,suspension_rl_m,suspension_rr_m",
    ",combined_slip_fl,combined_slip_fr,combined_slip_rl,combined_slip_rr,boost_psi,clutch",
    ",puddle_fl,puddle_fr,puddle_rl,puddle_rr,rumble_strip_fl,rumble_strip_fr,rumble_strip_rl,rumble_strip_rr",
);

#[derive(Clone, Copy, PartialEq, Eq)]
enum Columns {
    Basic,
    Dynamics,
    Trajectory,
}

impl Columns {
    fn write_header(self, out: &mut impl Write) -> io::Result<()> {
        match self {
            Self::Basic => writeln!(out, "{HEADER}"),
            Self::Dynamics => writeln!(out, "{HEADER}{EXTRA_HEADER}"),
            Self::Trajectory => writeln!(out, "{HEADER}{EXTRA_HEADER}{TRAJECTORY_HEADER}"),
        }
    }
}

struct Config {
    bind: Ipv4Addr,
    seconds: u64,
    columns: Columns,
}

impl Config {
    fn parse(mut args: impl Iterator<Item = String>) -> Option<Self> {
        let mut bind = None;
        let mut seconds = None;
        let mut dynamics = false;
        let mut trajectory = false;
        while let Some(flag) = args.next() {
            match flag.as_str() {
                "--dynamics" if !dynamics => dynamics = true,
                "--trajectory" if !trajectory => trajectory = true,
                "--bind" if bind.is_none() => {
                    let ip = args.next()?.parse::<Ipv4Addr>().ok()?;
                    if !ip.is_private() {
                        return None;
                    }
                    bind = Some(ip);
                }
                "--seconds" if seconds.is_none() => seconds = Some(args.next()?.parse().ok()?),
                _ => return None,
            }
        }
        let seconds = seconds.unwrap_or(120);
        let limit = if bind.is_some() { 900 } else { 120 };
        (1..=limit).contains(&seconds).then_some(Self {
            bind: bind.unwrap_or(Ipv4Addr::LOCALHOST),
            seconds,
            columns: if trajectory {
                Columns::Trajectory
            } else if dynamics {
                Columns::Dynamics
            } else {
                Columns::Basic
            },
        })
    }

    fn receive(
        &self,
        peer: &mut Option<Ipv4Addr>,
        from: SocketAddr,
        data: &[u8],
    ) -> Option<Sample> {
        let SocketAddr::V4(from) = from else {
            return None;
        };
        let ip = *from.ip();
        let allowed = if self.bind.is_loopback() {
            ip.is_loopback()
        } else {
            ip.is_private()
        };
        if !allowed || peer.is_some_and(|p| p != ip) {
            return None;
        }
        // A malformed datagram must not select the source for the session.
        let sample = Sample::parse(data, self.columns)?;
        *peer = Some(ip);
        Some(sample)
    }
}

struct Sample {
    timestamp: u32,
    dynamics: [f32; 9],
    pedals: [u8; 3],
    gear: u8,
    steer: i8,
    extra: Option<Extra>,
    trajectory: Option<Trajectory>,
}

struct Extra {
    performance_index: i32,
    drive_type: i32,
    values: [f32; 13],
}

struct Trajectory {
    pose: [f32; 6],
    car_ordinal: i32,
    smash_dv_mps: f32,
    suspension_m: [f32; 4],
    combined_slip: [f32; 4],
    boost_psi: f32,
    clutch: u8,
    surface_flags: [i32; 8],
}

fn floats<const N: usize>(packet: &[u8; 324], offsets: [usize; N]) -> Option<[f32; N]> {
    let values = offsets.map(|i| f32::from_le_bytes(packet[i..i + 4].try_into().unwrap()));
    values.iter().all(|x| x.is_finite()).then_some(values)
}

impl Sample {
    fn parse(packet: &[u8], columns: Columns) -> Option<Self> {
        let packet: &[u8; 324] = packet.try_into().ok()?;
        if packet[..4] != 1_i32.to_le_bytes() {
            return None;
        }
        // Local X points right, Z forward.
        let dynamics = floats(packet, [256, 16, 20, 28, 32, 40, 48, 92, 96])?;
        let steer = packet[320] as i8;
        if steer == i8::MIN || dynamics[0] < 0. {
            return None;
        }
        let integer = |i: usize| i32::from_le_bytes(packet[i..i + 4].try_into().unwrap());
        let extra = if columns != Columns::Basic {
            let drive_type = integer(224);
            if !(0..=2).contains(&drive_type) {
                return None;
            }
            Some(Extra {
                performance_index: integer(220),
                drive_type,
                values: floats(
                    packet,
                    [8, 260, 264, 84, 88, 100, 104, 108, 112, 164, 168, 172, 176],
                )?,
            })
        } else {
            None
        };
        let trajectory = if columns == Columns::Trajectory {
            let surface_flags = [132, 136, 140, 144, 116, 120, 124, 128].map(integer);
            if !surface_flags.iter().all(|&x| matches!(x, 0 | 1)) {
                return None;
            }
            Some(Trajectory {
                // FH6 inserts the car group and two smashable fields before world position.
                pose: floats(packet, [244, 248, 252, 56, 60, 64])?,
                car_ordinal: integer(212),
                smash_dv_mps: floats(packet, [236])?[0],
                suspension_m: floats(packet, [196, 200, 204, 208])?,
                combined_slip: floats(packet, [180, 184, 188, 192])?,
                boost_psi: floats(packet, [284])?[0],
                clutch: packet[317],
                surface_flags,
            })
        } else {
            None
        };
        Some(Self {
            extra,
            trajectory,
            timestamp: u32::from_le_bytes(packet[4..8].try_into().unwrap()),
            dynamics,
            pedals: [packet[315], packet[316], packet[318]],
            gear: packet[319],
            steer,
        })
    }

    fn write(&self, out: &mut impl Write, start: u32, received: Duration) -> io::Result<()> {
        let [speed, rpm, ax, az, vx, vz, yaw, rl, rr] = self.dynamics;
        let [gas, brake, hand] = self.pedals;
        let t = self.timestamp.wrapping_sub(start);
        write!(
            out,
            "{t},{speed:.3},{rpm:.1},{ax:.3},{az:.3},{vx:.3},{vz:.3},{yaw:.5},{rl:.4},{rr:.4},{gas},{brake},{hand},{},{}",
            self.gear, self.steer
        )?;
        if let Some(extra) = &self.extra {
            write!(out, ",{},{}", extra.performance_index, extra.drive_type)?;
            for value in extra.values {
                write!(out, ",{value:.5}")?;
            }
        }
        if let Some(path) = &self.trajectory {
            for value in path.pose {
                write!(out, ",{value}")?;
            }
            write!(
                out,
                ",{},{},{}",
                path.car_ordinal,
                path.smash_dv_mps,
                received.as_millis()
            )?;
            for value in path.suspension_m.into_iter().chain(path.combined_slip) {
                write!(out, ",{value}")?;
            }
            write!(out, ",{},{}", path.boost_psi, path.clutch)?;
            for flag in path.surface_flags {
                write!(out, ",{flag}")?;
            }
        }
        writeln!(out)
    }
}

struct Recording {
    out: io::BufWriter<File>,
    path: PathBuf,
    first: u32,
    first_received: Instant,
    rows: u64,
}

impl Recording {
    fn create(first: u32, first_received: Instant, columns: Columns) -> io::Result<Self> {
        let directory = env::current_dir()?;
        let stamp = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_secs();
        for suffix in 0..1000 {
            let path = directory.join(format!("jh-drive-{stamp}-{suffix}.csv"));
            let mut options = File::options();
            options.write(true).create_new(true);
            #[cfg(unix)]
            std::os::unix::fs::OpenOptionsExt::mode(&mut options, 0o600);
            let file = match options.open(&path) {
                Ok(file) => file,
                Err(e) if e.kind() == io::ErrorKind::AlreadyExists => continue,
                Err(e) => return Err(e),
            };
            let mut out = io::BufWriter::new(file);
            columns.write_header(&mut out)?;
            println!("Recording to {}", path.display());
            return Ok(Self {
                out,
                path,
                first,
                first_received,
                rows: 0,
            });
        }
        Err(io::Error::new(
            io::ErrorKind::AlreadyExists,
            "No available CSV filename",
        ))
    }
}

fn record(config: &Config, enter: &Receiver<()>) -> io::Result<()> {
    let socket = UdpSocket::bind((config.bind, PORT))?;
    socket.set_read_timeout(Some(Duration::from_millis(150)))?;
    let wait = if config.bind.is_loopback() { 5 } else { 10 };
    println!(
        "Enable Data Out in Forza Horizon 6. Set the IP address to {} and the port to {PORT}.",
        config.bind
    );
    if config.columns == Columns::Trajectory {
        println!(
            "Trajectory recording includes game coordinates and car model IDs. Keep the CSV private."
        );
    }
    println!(
        "Waiting up to {wait} min for driving to start. Recording will last up to {} s. Press Enter to stop.",
        config.seconds
    );
    let mut deadline = Instant::now() + Duration::from_secs(wait * 60);
    let mut recording: Option<Recording> = None;
    let mut peer = None;
    let mut last_flush = Instant::now();
    let mut last_report = Instant::now();
    // Receive the whole datagram even on Windows so an oversized packet is
    // discarded cleanly rather than truncated to the expected packet size.
    let mut packet = [0; 65536];
    while Instant::now() < deadline && enter.try_recv().is_err() {
        if let Some(log) = &mut recording {
            if last_flush.elapsed() >= Duration::from_millis(500) {
                log.out.flush()?;
                last_flush = Instant::now();
            }
            if last_report.elapsed() >= Duration::from_secs(10) {
                println!("Recorded {} rows.", log.rows);
                last_report = Instant::now();
            }
        }
        let (n, from) = match socket.recv_from(&mut packet) {
            Ok(result) => result,
            Err(e)
                if matches!(
                    e.kind(),
                    io::ErrorKind::WouldBlock
                        | io::ErrorKind::TimedOut
                        | io::ErrorKind::Interrupted
                ) =>
            {
                continue;
            }
            Err(e) => return Err(e),
        };
        let received = Instant::now();
        let Some(sample) = config.receive(&mut peer, from, &packet[..n]) else {
            continue;
        };
        let log = match &mut recording {
            Some(log) => log,
            None => {
                last_report = received;
                deadline = last_report + Duration::from_secs(config.seconds);
                recording.insert(Recording::create(
                    sample.timestamp,
                    received,
                    config.columns,
                )?)
            }
        };
        sample.write(
            &mut log.out,
            log.first,
            received.duration_since(log.first_received),
        )?;
        log.rows += 1;
        if log.rows >= MAX_ROWS {
            println!("Reached the recording limit of {MAX_ROWS} rows.");
            break;
        }
    }
    if let Some(mut log) = recording {
        log.out.flush()?;
        println!(
            "Done. Wrote {} data rows to {}",
            log.rows,
            log.path.display()
        );
    } else {
        println!("No driving data received. No CSV file created.");
    }
    Ok(())
}

fn main() -> ExitCode {
    let Some(config) = Config::parse(env::args().skip(1)) else {
        eprintln!("jh-drive-log [--seconds 1..120] [--dynamics] [--trajectory]");
        eprintln!(
            "jh-drive-log --bind <private IPv4> [--seconds 1..900] [--dynamics] [--trajectory]"
        );
        return ExitCode::from(2);
    };
    let interactive = io::stdin().is_terminal();
    let (send, enter) = mpsc::sync_channel(1);
    thread::spawn(move || {
        for _ in io::stdin().lock().lines().map_while(Result::ok) {
            if send.send(()).is_err() {
                break;
            }
        }
    });
    let status = match record(&config, &enter) {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("Could not record the drive ({}:{PORT}). {e}", config.bind);
            ExitCode::FAILURE
        }
    };
    if interactive {
        println!("Press Enter to close the window.");
        let _ = enter.recv();
    }
    status
}

#[cfg(test)]
mod tests {
    use super::*;

    fn config(args: &str) -> Option<Config> {
        Config::parse(args.split_whitespace().map(str::to_owned))
    }

    #[test]
    fn lan_requires_an_explicit_private_address_and_bounded_duration() {
        let local = config("").unwrap();
        assert_eq!(local.bind, Ipv4Addr::LOCALHOST);
        assert_eq!(local.seconds, 120);
        let lan = config("--seconds 900 --bind 192.168.1.42").unwrap();
        assert_eq!(lan.bind, Ipv4Addr::new(192, 168, 1, 42));
        assert_eq!(lan.seconds, 900);
        for args in [
            "--seconds 0",
            "--seconds 121",
            "--bind 0.0.0.0",
            "--bind 8.8.8.8",
            "--bind ::",
            "--bind 10.1.2.3 --seconds 901",
            "--bind 10.1.2.3 --bind 10.1.2.4",
            "--bind",
        ] {
            assert!(config(args).is_none(), "{args}");
        }
    }

    #[test]
    fn only_first_valid_private_sender_is_recorded_across_port_changes() {
        let lan = config("--bind 10.1.2.3").unwrap();
        let mut peer = None;
        let mut packet = [0; 324];
        packet[0] = 1;
        let first = "10.1.2.4:2000".parse().unwrap();
        let second = "10.1.2.5:2000".parse().unwrap();
        for source in ["127.0.0.1:5000", "1.2.3.4:5000", "[::1]:5000"] {
            assert!(
                lan.receive(&mut peer, source.parse().unwrap(), &packet)
                    .is_none()
            );
        }
        assert!(lan.receive(&mut peer, second, &packet[..323]).is_none());
        assert!(
            config("")
                .unwrap()
                .receive(&mut peer, first, &packet)
                .is_none()
        );
        assert_eq!(peer, None);
        assert!(lan.receive(&mut peer, first, &packet).is_some());
        assert!(lan.receive(&mut peer, second, &packet).is_none());
        assert!(
            lan.receive(&mut peer, "10.1.2.4:2001".parse().unwrap(), &packet)
                .is_some()
        );
    }

    #[test]
    fn decodes_signed_steering_and_wraps_elapsed_milliseconds() {
        let mut packet = [0u8; 324];
        packet[0] = 1;
        packet[4..8].copy_from_slice(&8u32.to_le_bytes());
        for (i, value) in [
            (16, 3500_f32),
            (20, -2.),
            (28, 3.),
            (32, -4.),
            (40, 5.),
            (48, -0.25),
            (92, -1.25),
            (96, 2.5),
            (256, 6.5),
        ] {
            packet[i..i + 4].copy_from_slice(&value.to_le_bytes());
        }
        packet[315..321].copy_from_slice(&[240, 10, 77, 33, 3, 129]);
        let mut csv = Vec::new();
        Sample::parse(&packet, Columns::Basic)
            .unwrap()
            .write(&mut csv, u32::MAX - 7, Duration::ZERO)
            .unwrap();
        assert_eq!(
            csv,
            b"16,6.500,3500.0,-2.000,3.000,-4.000,5.000,-0.25000,-1.2500,2.5000,240,10,33,3,-127\n"
        );
    }

    #[test]
    fn optional_dynamics_are_appended_in_header_order() {
        let config = config("--dynamics --seconds 15").unwrap();
        let mut packet = [0; 324];
        packet[0] = 1;
        packet[220..224].copy_from_slice(&540_i32.to_le_bytes());
        packet[224..228].copy_from_slice(&1_i32.to_le_bytes());
        for (index, offset) in [8, 260, 264, 84, 88, 100, 104, 108, 112, 164, 168, 172, 176]
            .into_iter()
            .enumerate()
        {
            packet[offset..offset + 4].copy_from_slice(&(index as f32 + 1.).to_le_bytes());
        }
        let mut row = Vec::new();
        Sample::parse(&packet, config.columns)
            .unwrap()
            .write(&mut row, 0, Duration::ZERO)
            .unwrap();
        let csv = String::from_utf8(row).unwrap();
        let columns: Vec<_> = csv.trim().split(',').collect();
        assert_eq!(
            columns.len(),
            format!("{HEADER}{EXTRA_HEADER}").split(',').count()
        );
        assert_eq!(&columns[15..17], &["540", "1"]);
        let values: Vec<_> = columns[17..]
            .iter()
            .map(|s| s.parse::<f32>().unwrap())
            .collect();
        assert_eq!(
            values,
            [1., 2., 3., 4., 5., 6., 7., 8., 9., 10., 11., 12., 13.]
        );
        packet[176..180].copy_from_slice(&f32::NAN.to_le_bytes());
        assert!(Sample::parse(&packet, Columns::Dynamics).is_none());
        assert!(Sample::parse(&packet, Columns::Basic).is_some());
    }

    #[test]
    fn trajectory_is_opt_in_and_keeps_both_existing_csv_prefixes() {
        for flags in [
            "--trajectory",
            "--trajectory --dynamics",
            "--dynamics --trajectory",
        ] {
            assert!(matches!(
                config(flags).unwrap().columns,
                Columns::Trajectory
            ));
        }
        assert!(config("--trajectory --trajectory").is_none());
        assert!(config("--dynamics --dynamics").is_none());

        let mut packet = [0; 324];
        packet[0] = 1;
        packet[4..8].copy_from_slice(&73u32.to_le_bytes());
        packet[212..216].copy_from_slice(&1234i32.to_le_bytes());
        packet[317] = 37;
        for (offset, value) in [
            (56, -0.5_f32),
            (60, 0.25),
            (64, -0.125),
            (180, 1.5),
            (184, 2.5),
            (188, 3.5),
            (192, 4.5),
            (196, 0.1),
            (200, 0.2),
            (204, 0.3),
            (208, 0.4),
            (236, 2.),
            (244, 9.125),
            (248, -22.),
            (252, 73.),
            (284, 7.5),
        ] {
            packet[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
        }
        for offset in [120, 124, 132, 144] {
            packet[offset] = 1;
        }
        let csv = |args| {
            let columns = config(args).unwrap().columns;
            let mut data = Vec::new();
            columns.write_header(&mut data).unwrap();
            Sample::parse(&packet, columns)
                .unwrap()
                .write(&mut data, 53, Duration::from_millis(44))
                .unwrap();
            let text = String::from_utf8(data).unwrap();
            let (header, row) = text.trim().split_once('\n').unwrap();
            assert_eq!(header.split(',').count(), row.split(',').count());
            (header.to_owned(), row.to_owned())
        };
        let (header, row) = csv("");
        assert_eq!(header, HEADER);
        assert!(row.starts_with("20,"));
        let (dynamic_header, dynamic) = csv("--dynamics");
        assert_eq!(dynamic_header, format!("{HEADER}{EXTRA_HEADER}"));
        assert!(dynamic.starts_with(&format!("{row},")));
        let (full_header, full) = csv("--trajectory");
        assert_eq!(full_header, format!("{dynamic_header}{TRAJECTORY_HEADER}"));
        assert_eq!(
            full,
            format!(
                "{dynamic},9.125,-22,73,-0.5,0.25,-0.125,1234,2,44,0.1,0.2,0.3,0.4,1.5,2.5,3.5,4.5,7.5,37,1,0,0,1,0,1,1,0"
            )
        );
    }

    #[test]
    fn malformed_trajectory_cannot_set_the_sender_or_break_legacy_capture() {
        let trajectory = config("--bind 10.1.1.1 --trajectory").unwrap();
        let from = "10.1.1.2:1234".parse().unwrap();
        let mut peer = None;
        for offset in [
            56, 60, 64, 180, 184, 188, 192, 196, 200, 204, 208, 236, 244, 248, 252, 284,
        ] {
            let mut packet = [0; 324];
            packet[0] = 1;
            packet[offset..offset + 4].copy_from_slice(&f32::INFINITY.to_le_bytes());
            assert!(trajectory.receive(&mut peer, from, &packet).is_none());
            assert!(Sample::parse(&packet, Columns::Dynamics).is_some());
        }
        let mut packet = [0; 324];
        packet[0] = 1;
        packet[132..136].copy_from_slice(&256_i32.to_le_bytes());
        assert!(trajectory.receive(&mut peer, from, &packet).is_none());
        packet[132..136].fill(0);
        packet[224] = 3;
        assert!(trajectory.receive(&mut peer, from, &packet).is_none());
        packet[224] = 2;
        packet[256..260].copy_from_slice(&(-2_f32).to_le_bytes());
        assert!(trajectory.receive(&mut peer, from, &packet).is_none());
        assert_eq!(peer, None);
    }

    #[test]
    fn ignores_inactive_malformed_and_nonfinite_packets() {
        let mut packet = [0u8; 325];
        assert!(Sample::parse(&packet[..324], Columns::Basic).is_none());
        packet[0] = 1;
        assert!(Sample::parse(&packet[..323], Columns::Basic).is_none());
        assert!(Sample::parse(&packet, Columns::Basic).is_none());
        packet[48..52].copy_from_slice(&f32::NAN.to_le_bytes());
        assert!(Sample::parse(&packet[..324], Columns::Basic).is_none());
    }
}
