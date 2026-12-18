#!/usr/bin/env python3
"""Exercise MCP stdio against a fresh simulation, or a running debug client."""
import argparse
import base64
import itertools
import json
from pathlib import Path
import subprocess
import sys


def check(process, live, capture):
    ids = itertools.count(1)

    def send(method, params, notification=False):
        packet = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notification:
            packet["id"] = next(ids)
        print(json.dumps(packet), file=process.stdin, flush=True)
        if notification:
            return
        line = process.stdout.readline()
        if not line:
            raise RuntimeError("Bridge exited without a response")
        response = json.loads(line)
        if response.get("id") != packet["id"] or "error" in response:
            raise RuntimeError(response)
        result = response["result"]
        if result.get("isError"):
            raise RuntimeError(result["content"][0]["text"])
        return result

    def call(name, **arguments):
        result = send("tools/call", {"name": name, "arguments": arguments})
        block = result["content"][0]
        if block["type"] == "image":
            return base64.b64decode(block["data"], validate=True)
        return json.loads(block["text"])

    info = send("initialize", {
        "clientInfo": {"name": "smoke", "version": "1"},
        "protocolVersion": "2025-06-18",
        "capabilities": {},
    })
    send("notifications/initialized", {}, notification=True)
    names = {t["name"] for t in send("tools/list", {})["tools"]}
    print(info["serverInfo"], len(names), "tools")
    if "vehicle_state" not in names:
        raise RuntimeError("Missing vehicle_state")
    if not live:
        for test in ("acceleration", "braking", "lane_change", "slide", "arc", "bridge", "lap"):
            result = call("benchmark", test=test)
            print(test, round(result["seconds"], 3), "s", round(result["path_m"], 2),
                  "m, contacts", result["end"]["contacts"])
            if not result["completed"] or result["end"]["contacts"]:
                raise RuntimeError(result)
        return

    try:
        if not call("agent_claim")["agent_active"]:
            raise RuntimeError("Lease failed")
        call("simulation_pause")
        start = call("vehicle_state")
        call("simulation_snapshot")
        try:
            run = call("simulation_step", ticks=120, autopilot_mps=18)
            if run["ticks"] != start["ticks"] + 120:
                raise RuntimeError("Incorrect tick count")
            print(run["display"], "speed", run["speed"])
            if capture:
                call("camera_set", mode=2, overlay=True)
                png = call("screenshot")
                if not png.startswith(b"\x89PNG\r\n\x1a\n"):
                    raise RuntimeError("Expected PNG")
                with capture.open("xb") as file:
                    file.write(png)
        finally:
            restored = call("simulation_restore")
            if restored["ticks"] != start["ticks"]:
                raise RuntimeError("Restore failed")
    finally:
        if call("agent_release")["agent_active"]:
            raise RuntimeError("Release failed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="takes control and replaces the snapshot")
    parser.add_argument("--port", type=int, default=37421)
    parser.add_argument("--capture", type=Path, help="save the live overhead view to a new PNG file")
    exe = "jh-mcp.exe" if sys.platform == "win32" else "jh-mcp"
    parser.add_argument("--binary", type=Path, default=Path("target/debug") / exe)
    args = parser.parse_args()
    if args.capture and not args.live:
        parser.error("--capture requires --live")
    mode = ["--port", str(args.port)] if args.live else ["--headless"]
    with subprocess.Popen([str(args.binary), *mode], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as process:
        check(process, args.live, args.capture)


if __name__ == "__main__":
    main()
