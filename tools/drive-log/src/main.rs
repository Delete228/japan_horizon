//! Loopback-only receiver for the 324-byte Horizon 6 Data Out format.
//! https://support.forza.net/hc/en-us/articles/51744149102611
use std::{
    env,
    fs::File,
    io::{self, BufRead, IsTerminal, Write},
    net::UdpSocket,
    path::PathBuf,
    process::ExitCode,
    sync::mpsc::{self, Receiver},
    thread,
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

const ADDRESS: &str = "127.0.0.1:49000";
const HEADER: &str = "t_ms,speed_mps,rpm,ax_mps2,az_mps2,vx_mps,vz_mps,yaw_rate_rad_s,slip_rl,slip_rr,throttle,brake,handbrake,gear,steer";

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

fn record(seconds: u64, enter: &Receiver<()>) -> io::Result<()> {
    let socket = UdpSocket::bind(ADDRESS)?;
    socket.set_read_timeout(Some(Duration::from_millis(150)))?;
    println!("Включи Data Out в Forza Horizon 6 на этом ПК. IP 127.0.0.1, порт 49000.");
    println!("Жду начала езды до 5 минут. Запишу {seconds} с. Enter остановит запись.");
    let mut deadline = Instant::now() + Duration::from_secs(300);
    let mut recording = None;
    // Receive the whole datagram even on Windows so an oversized packet is
    // discarded cleanly rather than truncated to the expected packet size.
    let mut packet = [0; 65536];
    while Instant::now() < deadline && enter.try_recv().is_err() {
        let n = match socket.recv(&mut packet) {
            Ok(n) => n,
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
        let Some(sample) = Sample::parse(&packet[..n]) else {
            continue;
        };
        let log = match &mut recording {
            Some(log) => log,
            None => {
                deadline = Instant::now() + Duration::from_secs(seconds);
                recording.insert(Recording::create(sample.timestamp)?)
            }
        };
        sample.write(&mut log.out, log.first)?;
        log.rows += 1;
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
    let args: Vec<_> = env::args().skip(1).collect();
    let seconds = match args.as_slice() {
        [] => 120,
        [flag, value]
            if flag == "--seconds"
                && let Ok(n @ 1..=120) = value.parse::<u64>() =>
        {
            n
        }
        _ => {
            eprintln!("jh-drive-log [--seconds 1..120]");
            return ExitCode::from(2);
        }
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
    let status = match record(seconds, &enter) {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("Не удалось записать поездку ({ADDRESS}). {e}");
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
