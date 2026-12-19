#!/usr/bin/env python3
"""Compare tire and body slip through the headless MCP bridge on the skidpad."""
import argparse
import math
from pathlib import Path
import subprocess
import sys

from mcp_stdio import connect


def coast(call):
    # Stay on the flat lower straight even if a build rolls almost indefinitely.
    start = 660.
    print("Coast from 60 km/h on level ground")
    call("vehicle_teleport", distance=start, speed=60 / 3.6)
    for tick in range(1, 120 * 60 + 1):
        state = call("simulation_step", ticks=1)
        if state["contacts"]:
            raise RuntimeError("Guardrail contact invalidated the coast test")
        stopped = abs(state["speed"]) < 0.05
        limit = state["distance"] >= 900 or tick == 120 * 60
        if tick in (600, 1200) or stopped or limit:
            label = " (still rolling at cutoff)" if limit and not stopped else ""
            print(f"{tick / 120:5.2f}s   {state['speed'] * 3.6:5.1f} km/h   "
                  f"{state['distance'] - start:6.1f} m{label}")
        if stopped or limit:
            break


def rail_push(call):
    """Hold input for eight seconds. Measure body motion independently of camera and hit count."""
    print("Rail push at 60 samples/s. Reversals of yaw acceleration after initial impact.")
    for distance, speed, steer, gas in [
        (1100, 14, 0.5, 1), (0, 23, 1, 1), (720, 11, 0.7, 0.6),
        (660, 16, 0.5, 1), (660, 16, -0.5, 1),
    ]:
        call("vehicle_teleport", distance=distance, speed=speed)
        first = None
        last_rate = last_delta = peak = 0.
        reversals = 0
        for frame in range(480):
            state = call("simulation_step", ticks=2, gas=gas, steer=steer)
            rate = math.degrees(state["vehicle"]["yaw_rate"])
            delta = rate - last_rate
            if state["contacts"] and first is None:
                first = frame
            if first is not None:
                peak = max(peak, abs(rate))
                # Skip the first half-second and ignore variations under 0.5 deg/s.
                if frame > first + 30 and delta * last_delta < 0 and min(abs(delta), abs(last_delta)) > 0.5:
                    reversals += 1
            last_rate, last_delta = rate, delta
        if first is None:
            raise RuntimeError(f"No impact in the {distance} m scenario")
        print(f"{distance:4} m  {speed:2} m/s  steer {steer:+.1f}  contacts {state['contacts']:3d}"
              f"  peak {peak:5.1f} deg/s  reversals {reversals:3d}")


def response(call):
    """Measure the direction of travel separately from body rotation at 120 Hz."""
    start = call("vehicle_state")["skidpad_distance"]
    print("Skidpad response (+ right). Course change since entry, signed values at sample time.")
    print("km/h in | input                  | time  | course deg | yaw deg/s | slip deg | km/h out")

    def run(kph, phases):
        # Teleport starts with zero lateral velocity, so initial course equals yaw.
        previous = call("vehicle_teleport", distance=start, speed=kph / 3.6)["yaw"]
        change = 0.
        elapsed = 0
        for label, ticks, axes in phases:
            for _ in range(ticks):
                state = call("simulation_step", ticks=1, **axes)
                car = state["vehicle"]
                speed = math.hypot(car["side_speed"], state["speed"])
                if state["contacts"] or speed < 0.1:
                    raise RuntimeError(f"Contact or stop invalidated {kph} km/h {label}")
                slip = math.atan2(car["side_speed"], state["speed"])
                course = state["yaw"] + slip
                change += math.remainder(course - previous, math.tau)
                previous = course
            elapsed += ticks
            print(f"{kph:7d} | {label:22} | {elapsed / 120:4.2f}s | {math.degrees(change):+10.2f} |"
                  f" {math.degrees(car['yaw_rate']):+9.2f} | {math.degrees(slip):+8.2f} | {speed * 3.6:8.1f}")

    for kph in (60, 90, 130):
        for steer in (0.5, 1.0):
            # Two samples on one uninterrupted steering input.
            run(kph, [(f"R {steer:.0%}, 35% gas", 36, dict(steer=steer, gas=0.35))] * 2)
    for ticks in (24, 84):
        run(60, [
            (f"L 50%, handbrake {ticks / 120:.1f}s", ticks, dict(steer=-0.5, handbrake=1)),
            ("  > R 35%, 40% gas", 72, dict(steer=0.35, gas=0.4)),
        ])


def compare(call):
    print("17 m/s entry on the skidpad, sampled at 120 Hz")
    start = call("vehicle_state")["skidpad_distance"] - 12
    print("Absolute peaks, signed ends. Each > row starts at handbrake release and lasts 1 s.")
    print("Rear spin = peak positive longitudinal slip, single wheel / load-weighted rear pair.")
    print("Turn / phase          | slip deg peak/end | yaw deg/s peak/end | rear spin max/pair | km/h end | rail hits")

    def phase(label, ticks, **axes):
        peak_slip = peak_yaw = spin = pair_spin = 0.
        for _ in range(ticks):
            state = call("simulation_step", ticks=1, **axes)
            car = state["vehicle"]
            slip = math.degrees(math.atan2(car["side_speed"], state["speed"]))
            yaw = math.degrees(car["yaw_rate"])
            peak_slip = max(peak_slip, abs(slip))
            peak_yaw = max(peak_yaw, abs(yaw))
            rear = car["wheels"][2:]
            load = sum(w["load"] for w in rear)
            weighted = 0.
            for wheel in rear:
                ratio = max(0., wheel["longitudinal_slip"])
                spin = max(spin, ratio)
                weighted += ratio * wheel["load"]
            if load > 0:
                pair_spin = max(pair_spin, weighted / load)
        speed = math.hypot(car["side_speed"], state["speed"]) * 3.6
        print(f"{label:21} | {peak_slip:7.2f} {slip:+9.2f} | {peak_yaw:8.2f} {yaw:+9.2f} |"
              f" {spin:8.1%} {pair_spin:9.1%} | {speed:8.1f} | {state['contacts']:9d}")

    for side, sign in [("R", 1), ("L", -1)]:
        at_rest = call("vehicle_teleport", distance=start, speed=0)
        turned = call("simulation_step", ticks=120, steer=sign)
        wheels = turned["vehicle"]["wheels"]
        if (abs(turned["yaw"] - at_rest["yaw"]) > 0.001
                or math.dist(turned["position"], at_rest["position"]) > 0.001):
            raise RuntimeError("Steering rotated or moved a stationary car")
        if "steer_rad" in wheels[0]:
            if any(sign * w["steer_rad"] <= 0 for w in wheels[:2]) or any(
                    w["steer_rad"] != 0 for w in wheels[2:]):
                raise RuntimeError("Incorrect road wheel steering")

        call("vehicle_teleport", distance=start, speed=17)
        phase(side + " turn in 0.5s", 60, steer=sign * 0.4, gas=0.1)
        phase(side + " full gas 1.5s", 180, steer=sign * 0.4, gas=1)
        phase(side + " release 1s", 120)

        call("vehicle_teleport", distance=start, speed=14)
        call("simulation_step", ticks=60, gas=1)
        phase(side + " turn on gas 1.5s", 180, steer=sign * 0.65, gas=1)

        call("vehicle_teleport", distance=start, speed=17)
        phase(side + " handbrake 0.55s", 66, steer=sign * 0.45, handbrake=1)
        call("simulation_snapshot")
        # Isolate pedal response with centered steering, then change only the stick.
        for label, axes in [
            ("coast", {}),
            ("40% gas", dict(gas=0.4)),
            ("full gas", dict(gas=1)),
            ("40% brake", dict(brake=0.4)),
            ("40% gas + counter", dict(gas=0.4, steer=-sign * 0.35)),
        ]:
            call("simulation_restore")
            phase(side + " > " + label, 120, **axes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--b600", action="store_true", help="use the AWD coupe in headless mode")
    exe = "jh-mcp.exe" if sys.platform == "win32" else "jh-mcp"
    parser.add_argument("--binary", type=Path, default=Path("target/debug") / exe)
    args = parser.parse_args()
    command = [str(args.binary), "--headless"]
    if args.b600:
        command.append("--b600")
    with subprocess.Popen(command,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as bridge:
        call = connect(bridge, "drift-check")
        coast(call)
        response(call)
        compare(call)
        rail_push(call)
