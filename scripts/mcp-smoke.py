#!/usr/bin/env python3
"""Exercise MCP stdio against a fresh simulation, or a running debug client."""
import argparse
from pathlib import Path
import subprocess
import sys

from mcp_stdio import connect


def check(process, live, capture):
    call = connect(process, "smoke")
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
    parser.add_argument("--b600", action="store_true", help="use the AWD coupe in headless mode")
    exe = "jh-mcp.exe" if sys.platform == "win32" else "jh-mcp"
    parser.add_argument("--binary", type=Path, default=Path("target/debug") / exe)
    args = parser.parse_args()
    if args.capture and not args.live:
        parser.error("--capture requires --live")
    mode = ["--port", str(args.port)] if args.live else ["--headless"]
    if args.b600:
        if args.live:
            parser.error("--b600 only selects the car for a headless process")
        mode.append("--b600")
    with subprocess.Popen([str(args.binary), *mode], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as process:
        check(process, args.live, args.capture)


if __name__ == "__main__":
    main()
