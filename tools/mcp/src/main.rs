//! MCP stdio transport. stdout is reserved for one JSON-RPC message per line.
mod schema;

use base64::{Engine, engine::general_purpose::STANDARD};
use debug_api::{
    Debug,
    wire::{self, Response},
};
use serde_json::{Value, json};
use simulation::Simulation;
use std::{
    env,
    io::{self, BufRead, Read, Write},
};

enum Mode {
    Headless(Box<(Debug, Simulation)>),
    Live(u16),
}
impl Mode {
    fn headless(sim: Simulation) -> Self {
        Self::Headless(Box::new((Debug::headless(), sim)))
    }
    fn call(&mut self, params: &Value) -> Value {
        let response = match self {
            Self::Headless(state) => Response::Json(state.0.command(&mut state.1, params)),
            Self::Live(port) => wire::call(
                *port,
                &env::var("JH_DEBUG_TOKEN").unwrap_or_default(),
                params,
            )
            .unwrap_or_else(|e| Response::Json(json!({"error":e.to_string()}))),
        };
        match response {
            Response::Json(v) => {
                json!({"content":[{"type":"text","text":v.to_string()}],"isError":v.get("error").is_some()})
            }
            Response::Png(data) => {
                json!({"content":[{"type":"image","mimeType":"image/png","data":STANDARD.encode(data)}]})
            }
        }
    }
    fn rpc(&mut self, req: Value) -> Option<Value> {
        let id = &req["id"];
        if req["jsonrpc"] != "2.0"
            || !req["method"].is_string()
            || !(id.is_null() || id.is_string() || id.is_number())
        {
            return Some(error(Value::Null, -32600, "Invalid request"));
        }
        req.get("id")?; // Notifications never have a response.
        let params = &req["params"];
        let result = match req["method"].as_str()? {
            "initialize" => json!({"protocolVersion":"2025-06-18","capabilities":{"tools":{}},
                "serverInfo":{"name":"jh-mcp","version":env!("CARGO_PKG_VERSION")}}),
            "ping" => json!({}),
            "tools/list" => schema::tools(matches!(self, Self::Headless(_))),
            "tools/call" if params["name"].is_string() => self.call(params),
            "tools/call" => return Some(error(id.clone(), -32602, "Missing tool name")),
            _ => return Some(error(id.clone(), -32601, "Unknown method")),
        };
        Some(json!({"jsonrpc":"2.0","id":id,"result":result}))
    }
}

fn error(id: Value, code: i32, message: &str) -> Value {
    json!({"jsonrpc":"2.0","id":id,"error":{"code":code,"message":message}})
}

fn main() -> io::Result<()> {
    let args: Vec<_> = env::args().skip(1).collect();
    let mut mode = match args.as_slice() {
        [] => Mode::Live(wire::PORT),
        [flag] if flag == "--headless" => Mode::headless(Simulation::default()),
        [mode, preset] if mode == "--headless" && preset == "--b600" => Mode::headless(
            Simulation::with_setup(simulation::Setup::b600()).expect("valid B600 design"),
        ),
        [flag, port] if flag == "--port" => Mode::Live(
            port.parse()
                .map_err(|_| io::Error::other("Expected port number"))?,
        ),
        _ => {
            return Err(io::Error::other(
                "Usage: jh-mcp [--headless [--b600] | --port PORT]",
            ));
        }
    };
    let mut input = io::stdin().lock();
    let mut out = io::stdout().lock();
    loop {
        let mut line = Vec::new();
        let n = input.by_ref().take(61441).read_until(b'\n', &mut line)?;
        if n == 0 {
            break;
        }
        if n > 61440 {
            return Err(io::Error::other("Request exceeds 60 KiB"));
        }
        let response = match serde_json::from_slice(&line) {
            Ok(req) => mode.rpc(req),
            Err(_) => Some(error(Value::Null, -32700, "Parse error")),
        };
        if let Some(v) = response {
            writeln!(out, "{v}")?;
            out.flush()?;
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn handshake_and_calls_use_stdio_protocol() {
        let mut mode = Mode::headless(Simulation::default());
        let mut request = |method, params: Value| {
            mode.rpc(json!({"jsonrpc":"2.0","method":method,"id":"test","params":params}))
                .unwrap()
        };
        let init = request("initialize", json!({}));
        assert_eq!(init["result"]["protocolVersion"], "2025-06-18");
        assert_eq!(init["id"], "test");
        let listed = request("tools/list", json!({}));
        let tools = listed["result"]["tools"].as_array().unwrap();
        assert!(tools.iter().any(|t| t["name"] == "benchmark"));
        assert!(tools.iter().all(|t| t["name"] != "screenshot"));
        let bad = request(
            "tools/call",
            json!({"name":"simulation_step","arguments":{"ticks":0}}),
        );
        assert_eq!(bad["result"]["isError"], true);
        let good = request(
            "tools/call",
            json!({"name":"simulation_step","arguments":{"ticks":60,"gas":1.}}),
        );
        let state: Value =
            serde_json::from_str(good["result"]["content"][0]["text"].as_str().unwrap()).unwrap();
        assert_eq!(state["ticks"], 60);
        assert!(
            mode.rpc(json!({"jsonrpc":"2.0","method":"notifications/initialized"}))
                .is_none()
        );
    }
}
