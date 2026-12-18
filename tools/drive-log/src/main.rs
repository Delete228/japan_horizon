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

struct Config {
    bind: Ipv4Addr,
    seconds: u64,
}

impl Config {
    fn parse(mut args: impl Iterator<Item = String>) -> Option<Self> {
        let mut bind = None;
        let mut seconds = None;
        while let Some(flag) = args.next() {
            let value = args.next()?;
            match flag.as_str() {
                "--bind" if bind.is_none() => {
                    let ip = value.parse::<Ipv4Addr>().ok()?;
                    if !ip.is_private() {
                        return None;
                    }
                    bind = Some(ip);
                }
                "--seconds" if seconds.is_none() => seconds = Some(value.parse().ok()?),
                _ => return None,
            }
        }
        let seconds = seconds.unwrap_or(120);
        let limit = if bind.is_some() { 900 } else { 120 };
        (1..=limit).contains(&seconds).then_some(Self {
            bind: bind.unwrap_or(Ipv4Addr::LOCALHOST),
            seconds,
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
        let sample = Sample::parse(data)?;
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
}

impl Sample {
    fn parse(packet: &[u8]) -> Option<Self> {
        if packet.len() != 324 || packet[..4] != 1_i32.to_le_bytes() {
            return None;
        }
        // Local X points right, Z forward. Keep only the fields in HEADER.
        let dynamics = [256, 16, 20, 28, 32, 40, 48, 92, 96]
            .map(|i| f32::from_le_bytes(packet[i..i + 4].try_into().unwrap()));
        let steer = packet[320] as i8;
        if !dynamics.iter().all(|x| x.is_finite()) || steer == i8::MIN {
            return None;
        }
        Some(Self {
            timestamp: u32::from_le_bytes(packet[4..8].try_into().unwrap()),
            dynamics,
            pedals: [packet[315], packet[316], packet[318]],
            gear: packet[319],
            steer,
        })
    }

    fn write(&self, out: &mut impl Write, start: u32) -> io::Result<()> {
        let [speed, rpm, ax, az, vx, vz, yaw, rl, rr] = self.dynamics;
        let [gas, brake, hand] = self.pedals;
        let t = self.timestamp.wrapping_sub(start);
        writeln!(
            out,
            "{t},{speed:.3},{rpm:.1},{ax:.3},{az:.3},{vx:.3},{vz:.3},{yaw:.5},{rl:.4},{rr:.4},{gas},{brake},{hand},{},{}",
            self.gear, self.steer
        )
    }
}

struct Recording {
    out: io::BufWriter<File>,
    path: PathBuf,
    first: u32,
    rows: u64,
}

impl Recording {
    fn create(first: u32) -> io::Result<Self> {
        let directory = env::current_dir()?;
        let stamp = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_secs();
        for suffix in 0..1000 {
            let path = directory.join(format!("jh-drive-{stamp}-{suffix}.csv"));
            let file = match File::create_new(&path) {
                Ok(file) => file,
                Err(e) if e.kind() == io::ErrorKind::AlreadyExists => continue,
                Err(e) => return Err(e),
            };
            let mut out = io::BufWriter::new(file);
            writeln!(out, "{HEADER}")?;
            println!("Идёт запись в {}", path.display());
            return Ok(Self {
                out,
                path,
                first,
                rows: 0,
            });
        }
        Err(io::Error::new(
            io::ErrorKind::AlreadyExists,
            "Нет свободного имени CSV",
        ))
    }
}

fn record(config: &Config, enter: &Receiver<()>) -> io::Result<()> {
    let socket = UdpSocket::bind((config.bind, PORT))?;
    socket.set_read_timeout(Some(Duration::from_millis(150)))?;
    let wait = if config.bind.is_loopback() { 5 } else { 10 };
    println!(
        "Включи Data Out в Forza Horizon 6. IP {}, порт {PORT}.",
        config.bind
    );
    println!(
        "Жду начала езды до {wait} мин. Запишу до {} с. Enter остановит запись.",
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
                println!("Записано строк — {}.", log.rows);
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
        let Some(sample) = config.receive(&mut peer, from, &packet[..n]) else {
            continue;
        };
        let log = match &mut recording {
            Some(log) => log,
            None => {
                last_report = Instant::now();
                deadline = last_report + Duration::from_secs(config.seconds);
                recording.insert(Recording::create(sample.timestamp)?)
            }
        };
        sample.write(&mut log.out, log.first)?;
        log.rows += 1;
        if log.rows >= MAX_ROWS {
            println!("Достигнут предел записи в {MAX_ROWS} строк.");
            break;
        }
    }
    if let Some(mut log) = recording {
        log.out.flush()?;
        println!(
            "Готово. Строк данных — {}. Файл {}",
            log.rows,
            log.path.display()
        );
    } else {
        println!("Нет данных поездки. CSV не создан.");
    }
    Ok(())
}

fn main() -> ExitCode {
    let Some(config) = Config::parse(env::args().skip(1)) else {
        eprintln!("jh-drive-log [--seconds 1..120]");
        eprintln!("jh-drive-log --bind <частный IPv4> [--seconds 1..900]");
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
            eprintln!("Не удалось записать поездку ({}:{PORT}). {e}", config.bind);
            ExitCode::FAILURE
        }
    };
    if interactive {
        println!("Нажми Enter, чтобы закрыть окно.");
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
        Sample::parse(&packet)
            .unwrap()
            .write(&mut csv, u32::MAX - 7)
            .unwrap();
        assert_eq!(
            csv,
            b"16,6.500,3500.0,-2.000,3.000,-4.000,5.000,-0.25000,-1.2500,2.5000,240,10,33,3,-127\n"
        );
    }

    #[test]
    fn ignores_inactive_malformed_and_nonfinite_packets() {
        let mut packet = [0u8; 325];
        assert!(Sample::parse(&packet[..324]).is_none());
        packet[0] = 1;
        assert!(Sample::parse(&packet[..323]).is_none());
        assert!(Sample::parse(&packet).is_none());
        packet[48..52].copy_from_slice(&f32::NAN.to_le_bytes());
        assert!(Sample::parse(&packet[..324]).is_none());
    }
}
