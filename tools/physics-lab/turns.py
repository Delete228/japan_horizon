# SPDX-License-Identifier: GPL-3.0-only
"""Measure the first second of each isolated steering input in a trajectory CSV.

The first sample above 5% starts the clock at 36 km/h or faster. Require
250 ms of straight driving, then 25% steering within 250 ms, held for at
least 100 ms. Reject reversals. Pedal summaries cover the next second.
Angles are positive right. Course is the change in travel direction since entry.
Compare turns with similar steering duration, speed, surface and pedal use.
"""
import argparse
import csv
from dataclasses import dataclass
import math
from pathlib import Path
import sys


@dataclass
class Frame:
    ms: int
    received: int
    vehicle: tuple
    position: tuple
    speed: float
    steer: float
    gas: float
    brake: float
    lever: bool
    heading: float
    yaw_rate: float
    beta: float
    usable: bool


def _frame(row):
    def number(field):
        value = float(row[field])
        if not math.isfinite(value):
            raise ValueError(f"Invalid {field}")
        return value

    def control(field, low, high):
        value = int(row[field])
        if not low <= value <= high:
            raise ValueError(f"Invalid {field}")
        return value / high

    vx, vz = number("vx_mps"), number("vz_mps")
    return Frame(
        int(row["t_ms"]), int(row["received_ms"]),
        (int(row["car_ordinal"]), int(row["performance_index"]),
         int(row["drive_type"]), round(number("max_rpm"))),
        tuple(number(f"position_{axis}_m") for axis in "xyz"),
        number("speed_mps"), control("steer", -127, 127),
        control("throttle", 0, 255), control("brake", 0, 255),
        bool(control("handbrake", 0, 255)), number("yaw_rad"),
        math.degrees(number("yaw_rate_rad_s")), math.atan2(vx, vz),
        vz >= 2 and int(row["gear"]) > 0 and number("smash_dv_mps") == 0,
    )


def _ordered(rows):
    # Match the receiver and game clock boundaries in src/log.rs. Keep the
    # last sample for each timestamp. None ends a contiguous arrival block.
    pending = {}
    received = None
    for row in rows:
        frame = _frame(row)
        if pending:
            latest = pending[max(pending)]
            if (frame.vehicle != latest.vehicle or latest.ms - frame.ms > 250
                    or not 0 <= frame.received - received <= 500):
                for ms in sorted(pending):
                    yield pending[ms]
                yield None
                pending.clear()
        received = frame.received
        while pending and frame.ms - min(pending) > 250:
            yield pending.pop(min(pending))
        pending[frame.ms] = frame
    for ms in sorted(pending):
        yield pending[ms]


def _measure(window, segment):
    start = window[0]
    direction = 1 if start.steer > 0 else -1
    report = dict(segment=segment, t_ms=start.ms, car_ordinal=start.vehicle[0], performance_index=start.vehicle[1],
                  side="right" if direction > 0 else "left", entry_kmh=start.speed * 3.6)
    heading = peak = steer_ms = gas = brake = 0.
    handbrake = False
    began = None
    held = 0
    for a, b in zip(window, window[1:]):
        t = a.ms - start.ms
        dt = min(b.ms - a.ms, 1000 - t)
        steer = a.steer * direction
        if steer < -0.05:
            return None
        if steer >= 0.25:
            if began is None:
                began = t
            if t == began + held:
                held += dt
        peak = max(peak, steer)
        steer_ms += abs(steer) * dt
        gas += a.gas * dt
        brake = max(brake, a.brake)
        handbrake |= a.lever
        # Interpolate observations. Stick and pedal commands span [a, b).
        delta = math.remainder(b.heading - a.heading, math.tau)
        for ms in (300, 600, 1000):
            if t < ms <= t + dt:
                f = (ms - t) / (b.ms - a.ms)
                beta = a.beta + f * (b.beta - a.beta)
                course = heading + f * delta + beta - start.beta
                report[f"yaw_{ms}_deg_s"] = a.yaw_rate + f * (b.yaw_rate - a.yaw_rate)
                report[f"beta_{ms}_deg"] = math.degrees(beta)
                report[f"course_{ms}_deg"] = math.degrees(course)
        heading += delta
    if began is None or began > 250 or held < 100:
        return None
    report.update(peak_steer=peak, mean_steer=steer_ms / 1000, held_ms=held, mean_gas=gas / 1000,
                  peak_brake=brake, handbrake=handbrake)
    return report


def detect(rows):
    """Yield candidate turns from arrival-order csv.DictReader trajectory rows."""
    straight_since = previous = None
    segment = 1
    window = []
    for frame in _ordered(rows):
        boundary = frame is None
        if frame and previous:
            dt = frame.ms - previous.ms
            travel = max(frame.speed, previous.speed) * dt / 1000
            boundary = dt > 100 or math.dist(frame.position, previous.position) > 2 + 1.5 * travel
        previous = frame
        if boundary:
            segment += 1
            window.clear()
            straight_since = None
        if not frame or not frame.usable or frame.speed < 2:
            window.clear()
            straight_since = None
            continue
        if window:
            window.append(frame)
            if frame.ms - window[0].ms >= 1000:
                result = _measure(window, segment)
                if result:
                    yield result
                window.clear()
        if abs(frame.steer) > 0.05:
            if straight_since is not None and frame.ms - straight_since >= 250 and frame.speed >= 10:
                # A second clean entry supersedes an unfinished measurement.
                window = [frame]
            straight_since = None
        elif frame.lever or abs(frame.yaw_rate) > 6 or abs(math.degrees(frame.beta)) > 3:
            straight_since = None
        elif straight_since is None:
            straight_since = frame.ms


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trajectory", type=Path)
    args = parser.parse_args()
    try:
        with args.trajectory.open(encoding="utf-8", newline="") as source:
            writer = None
            for turn in detect(csv.DictReader(source)):
                if writer is None:
                    writer = csv.DictWriter(sys.stdout, fieldnames=list(turn), lineterminator="\n")
                    writer.writeheader()
                writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in turn.items()})
            if writer is None:
                print("No qualifying turns.", file=sys.stderr)
    except (OSError, csv.Error, KeyError, ValueError, TypeError) as error:
        parser.exit(1, f"Cannot read drive. {error}\n")
