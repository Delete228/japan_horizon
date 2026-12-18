//! One authenticated command per loopback connection. Never touch game state
//! on the socket thread. Expire requests if the game is backgrounded.
use serde_json::{Value, json};
use std::{
    io::{self, Read, Write},
    net::{Ipv4Addr, TcpListener, TcpStream},
    sync::{
        Arc,
        atomic::{AtomicBool, Ordering},
        mpsc::{self, Receiver, Sender},
    },
    thread,
    time::{Duration, Instant},
};

pub const PORT: u16 = 37421;
const WAIT: Duration = Duration::from_secs(3);
const CAPTURE_WAIT: Duration = Duration::from_secs(8);
const MAX_RESPONSE: usize = 16 << 20;
type Result<T> = io::Result<T>;

pub enum Response {
    Png(Vec<u8>),
    Json(Value),
}
pub(crate) enum Reply {
    Json(Value),
    Pending(Receiver<Vec<u8>>),
}
pub(crate) struct Request {
    pub body: Value,
    pub deadline: Instant,
    pub reply: Sender<Reply>,
}

fn validate(token: &str) -> Result<()> {
    if !(32..=128).contains(&token.len()) || !token.bytes().all(|b| b.is_ascii_hexdigit()) {
        return Err(io::Error::other("Set JH_DEBUG_TOKEN to 32-128 hex digits"));
    }
    Ok(())
}

pub(crate) struct Server {
    pub requests: Receiver<Request>,
    alive: Arc<AtomicBool>,
}
impl Drop for Server {
    fn drop(&mut self) {
        self.alive.store(false, Ordering::Release);
    }
}

impl Server {
    #[cfg(test)]
    pub(crate) fn disconnected() -> Self {
        Self {
            requests: mpsc::channel().1,
            alive: Arc::new(AtomicBool::new(false)),
        }
    }
    pub fn start() -> Result<Self> {
        let token = option_env!("JH_DEBUG_TOKEN").unwrap_or_default();
        validate(token)?;
        let listener = TcpListener::bind((Ipv4Addr::LOCALHOST, PORT))?;
        listener.set_nonblocking(true)?;
        let (tx, requests) = mpsc::sync_channel(1);
        let alive = Arc::new(AtomicBool::new(true));
        let running = alive.clone();
        thread::Builder::new()
            .name("jh-debug".into())
            .spawn(move || {
                while running.load(Ordering::Acquire) {
                    match listener.accept() {
                        Ok((mut stream, _)) => {
                            if let Err(e) = serve(&mut stream, token, &tx) {
                                eprintln!("Debug API transport: {:?}", e.kind());
                            }
                        }
                        Err(e) if e.kind() == io::ErrorKind::WouldBlock => {
                            thread::sleep(Duration::from_millis(15))
                        }
                        Err(_) => break,
                    }
                }
            })?;
        Ok(Self { requests, alive })
    }
}

fn write(stream: &mut TcpStream, data: &[u8]) -> Result<()> {
    stream.set_write_timeout(Some(WAIT))?;
    stream.write_all(&(data.len() as u32).to_be_bytes())?;
    stream.write_all(data)
}

fn read(stream: &mut TcpStream, max: usize, timeout: Duration) -> Result<Vec<u8>> {
    stream.set_read_timeout(Some(timeout))?;
    let mut size = [0; 4];
    stream.read_exact(&mut size)?;
    let len = u32::from_be_bytes(size) as usize;
    if len == 0 || len > max {
        return Err(io::Error::other("Invalid message size"));
    }
    let mut bytes = vec![0; len];
    stream.read_exact(&mut bytes)?;
    Ok(bytes)
}

fn serve(stream: &mut TcpStream, token: &str, tx: &mpsc::SyncSender<Request>) -> Result<()> {
    // Darwin may inherit nonblocking mode from the listening socket.
    stream.set_nonblocking(false)?;
    let mut body: Value = serde_json::from_slice(&read(stream, 65536, WAIT)?)?;
    if body["token"] != token {
        return write(stream, br#"{"error":"JH_DEBUG_TOKEN mismatch"}"#);
    }
    // Never forward credentials to tools, logs, the render loop or snapshots.
    body["token"].take();
    let (reply, rx) = mpsc::channel();
    tx.try_send(Request {
        body,
        deadline: Instant::now() + WAIT,
        reply,
    })
    .map_err(|_| io::Error::other("Debug API busy"))?;
    let value = match rx.recv_timeout(WAIT) {
        Ok(Reply::Pending(png)) => match png.recv_timeout(CAPTURE_WAIT) {
            Ok(data) if !data.is_empty() && data.len() <= MAX_RESPONSE => {
                return write(stream, &data);
            }
            Err(mpsc::RecvTimeoutError::Timeout) => json!({"error":"No PNG within 8 seconds"}),
            _ => json!({"error":"Frame capture unavailable or too large"}),
        },
        Ok(Reply::Json(json)) => json,
        Err(_) => json!({"error":"No active game frame within 3 seconds"}),
    };
    write(stream, &serde_json::to_vec(&value)?)
}

pub fn call(port: u16, token: &str, params: &Value) -> Result<Response> {
    validate(token)?;
    let mut stream = TcpStream::connect_timeout(&(Ipv4Addr::LOCALHOST, port).into(), WAIT)?;
    let request = json!({"token":token, "params":params});
    write(&mut stream, &serde_json::to_vec(&request)?)?;
    let data = read(&mut stream, MAX_RESPONSE, WAIT * 2 + CAPTURE_WAIT)?;
    if data.starts_with(b"\x89PNG\r\n\x1a\n") {
        Ok(Response::Png(data))
    } else {
        Ok(Response::Json(serde_json::from_slice(&data)?))
    }
}
