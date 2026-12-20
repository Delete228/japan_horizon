# SPDX-License-Identifier: GPL-3.0-only
"""Compare a gamepad capture and game telemetry sharing one receive clock."""
import argparse
from bisect import bisect_right
import csv
import json
from math import atan2, degrees, isfinite, remainder, sqrt, tau
from pathlib import Path
from statistics import mean, median
import subprocess


def quantile(xs, fraction):
    values = sorted(xs)
    return values[int((len(values) - 1) * fraction)]


def load(path):
    with path.open(newline="", encoding="utf-8-sig") as source:
        return list(csv.DictReader(source))


def align(rows, source, receive, scale):
    """Restore small network reorders. Use the early arrivals to estimate the clock offset."""
    seen = {}
    offsets = []
    latest = -1
    for row in rows:
        t, arrival = int(row[source]) * scale, int(row[receive]) * scale
        if min(t, arrival) < 0 or t < latest - 250000:
            raise ValueError("Clock reset or severe reordering. Select one uninterrupted take.")
        latest = max(latest, t)
        offsets.append(arrival - t)
        seen[t] = row
    if len(seen) < 3:
        raise ValueError("Insufficient source timestamps")
    start = quantile(offsets, 0.02)
    times = sorted(seen)
    gaps = [b - a for a, b in zip(times, times[1:])]
    # Keep a stopped game clock or a pause from looking like steering delay.
    edge = max(1, len(rows) // 4)
    shift = quantile(offsets[-edge:], 0.02) - quantile(offsets[:edge], 0.02)
    quality = dict(samples=len(times), duplicates=len(rows) - len(times),
                   offset_us=start, offset_change_us=shift,
                   median_gap_us=median(gaps), max_gap_us=max(gaps),
                   p95_delivery_spread_us=quantile(offsets, 0.95) - start)
    return [t + start for t in times], [seen[t] for t in times], quality


def clip(ts, rows, start, end):
    """Seed the sample-and-hold from the last actual state before the window."""
    index = bisect_right(ts, start) - 1
    if index < 0 or end > ts[-1] or end <= start:
        raise ValueError("Window outside gamepad capture")
    cut = bisect_right(ts, end)
    result = [dict(rows[index], t_us=0)]
    result.extend(dict(rows[i], t_us=ts[i]-start) for i in range(index+1, cut))
    if result[-1]["t_us"] != end - start:
        result.append(dict(result[-1], t_us=end-start))
    return result


def write_csv(path, rows):
    with path.open("x", newline="", encoding="utf-8") as f:
        out = csv.DictWriter(f, fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)


def pair(pad, game, start_ms=None, end_ms=None):
    pts, pads, pq = align(pad, "win_us", "t_us", 1)
    gts, frames, gq = align(game, "t_ms", "received_ms", 1000)
    lower = pts[0] if start_ms is None else start_ms * 1000
    upper = pts[-1] if end_ms is None else end_ms * 1000
    if ((start_ms is not None and lower < max(pts[0], gts[0]))
            or (end_ms is not None and upper > min(pts[-1], gts[-1]))):
        raise ValueError("Requested interval exceeds the common capture")
    selection = [(t, f) for t, f in zip(gts, frames) if lower <= t <= upper]
    if len(selection) < 3:
        raise ValueError("No usable overlap")
    identities = {(f["car_ordinal"], f["performance_index"], f["drive_type"],
                   round(float(f["max_rpm"]))) for _, f in selection}
    if len(identities) != 1:
        raise ValueError("Car or tune changed within the selected take")
    start, end = selection[0][0], selection[-1][0]
    if end - start > 900000000:
        raise ValueError("Select at most 15 minutes")
    samples = clip(pts, pads, start, end)
    intervals = [b[0] - a[0] for a, b in zip(selection, selection[1:])]
    # Include the entire interval across either cut. A fabricated boundary
    # sample must not disguise a stale command after a dropout.
    first = bisect_right(pts, start) - 1
    last = bisect_right(pts, end - 1)
    pad_gap = max(pts[i+1] - pts[i] for i in range(first, last))
    if max(intervals) > 250000 or pad_gap > 100000:
        raise ValueError("Sample gap in selected window. Use a continuous part of the recording.")
    warnings = []
    if max(intervals) > 50000 or pad_gap > 20000:
        warnings.append("Timing gaps. Inspect individual pulses before comparing delays.")
    if max(abs(pq["offset_change_us"]), abs(gq["offset_change_us"])) > 16000:
        warnings.append("Receive clocks drifted or the game paused. Split the source captures.")
    if any(float(f["smash_dv_mps"]) != 0 for _, f in selection):
        warnings.append("Impact reported. Shorten the window before comparing dynamics.")
    oid, pi, _, _ = identities.pop()
    meta = dict(ordinal=int(oid), pi=int(pi), start_us=start, end_us=end,
                game_clock=gq, pad_clock=pq, warnings=warnings)
    return samples, [(t-start, f) for t, f in selection], meta


def compare(selection, local):
    """Compare the last available simulation state, without fitting a time shift."""
    out = []
    steps = iter(local)
    tick = -1
    previous = float(selection[0][1]["yaw_rad"])
    heading = 0.
    for us, frame in selection:
        while tick < us * 120 // 1000000:
            step = next(steps, None)
            if step is None:
                raise ValueError("Short simulation trace")
            tick += 1
        row = {k: float(step[k]) for k in ["time_s", "x", "rt", "lt", "a", "steer", "gas",
                                           "brake", "handbrake", "rack_rad", "speed_mps",
                                           "heading_rad", "yaw_rate_rad_s", "beta_rad"]}
        yaw = float(frame["yaw_rad"])
        heading += remainder(yaw - previous, tau)
        previous = yaw
        row.update(reference_s=us/1e6, ref_heading_rad=heading, ref_steer=int(frame["steer"])/127,
                   ref_gas=int(frame["throttle"])/255, ref_brake=int(frame["brake"])/255,
                   ref_handbrake=int(frame["handbrake"])/255,
                   ref_speed_mps=float(frame["speed_mps"]),
                   ref_yaw_rate_rad_s=float(frame["yaw_rate_rad_s"]),
                   ref_beta_rad=atan2(float(frame["vx_mps"]), float(frame["vz_mps"])))
        if not all(map(isfinite, row.values())):
            raise ValueError("Non-finite measurement")
        if abs(row["ref_steer"]) > 1 or any(not 0 <= row[k] <= 1 for k in
                                          ("ref_gas", "ref_brake", "ref_handbrake")):
            raise ValueError("Out-of-range reference control")
        for prefix in ("", "ref_"):
            # Direction relative to starting body heading. Skip crawl and rest.
            row[prefix+"course_rad"] = (row[prefix+"heading_rad"] + row[prefix+"beta_rad"]
                                        if row[prefix+"speed_mps"] >= 2 else None)
        out.append(row)
    return out


def summary(rows):
    def rmse(field):
        return sqrt(mean((r[field]-r["ref_"+field])**2 for r in rows))
    data = dict(frames=len(rows), speed_rmse_kmh=rmse("speed_mps") * 3.6,
                yaw_rate_rmse_deg_s=degrees(rmse("yaw_rate_rad_s")))
    errors = [remainder(r["course_rad"]-r["ref_course_rad"], tau) for r in rows
              if r["course_rad"] is not None and r["ref_course_rad"] is not None]
    data["course_mae_deg"] = degrees(mean(map(abs, errors))) if errors else None
    for control in ("steer", "gas", "brake", "handbrake"):
        active = [r for r in rows if max(abs(r[control]), abs(r["ref_"+control])) > 0.01]
        data[control] = dict(
            active_frames=len(active),
            local_frames=sum(abs(r[control]) > 0.01 for r in rows),
            reference_frames=sum(abs(r["ref_"+control]) > 0.01 for r in rows),
            active_mae=(mean(abs(r[control]-r["ref_"+control]) for r in active) if active else None))
    return data


def rising_edges(rows, time_key, prefix=""):
    """Bracket 50% command crossings. Rearm below 25% to ignore chatter."""
    channels = (("left", "steer", -1), ("right", "steer", 1), ("gas", "gas", 1),
                ("brake", "brake", 1), ("handbrake", "handbrake", 1))
    events = {name: [] for name, _, _ in channels}
    armed = set()
    previous = None
    for row in rows:
        now = float(row[time_key])
        for name, field, sign in channels:
            value = sign * float(row[prefix+field])
            if value <= 0.25:
                armed.add(name)
            elif value >= 0.5 and name in armed:
                events[name].append((previous, now))
                armed.remove(name)
        previous = now
    return events


def pulse_timing(local, reference):
    """Pair isolated crossings only. Clock offset error remains in these bounds."""
    out = {}
    for name, edges in local.items():
        observed = reference[name]
        matches = []
        left = right = 0
        for i, (start, end) in enumerate(edges):
            while left < len(observed) and observed[left][1] < end - 0.25:
                left += 1
            right = max(left, right)
            while right < len(observed) and observed[right][1] <= end + 0.25:
                right += 1
            if right - left != 1:
                continue
            before, after = observed[left]
            if any(abs(edges[j][1] - after) <= 0.25
                   for j in (i-1, i+1) if 0 <= j < len(edges)):
                continue
            matches.append(dict(local_s=end, reference_s=after,
                                min_ms=(before-end)*1000, max_ms=(after-start)*1000))
        out[name] = dict(local=len(edges), reference=len(observed), matches=matches)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pad", type=Path)
    parser.add_argument("game", type=Path)
    parser.add_argument("--car", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--bin", type=Path, default=Path("target/debug/jh-pad-lab"))
    parser.add_argument("--start-ms", type=int)
    parser.add_argument("--end-ms", type=int)
    parser.add_argument("--ordinal", type=int)
    parser.add_argument("--pi", type=int)
    parser.add_argument("--grade", type=float, default=0.)
    parser.add_argument("--gravel", action="store_true")
    parser.add_argument("--progressive", action="store_true",
                        help="Use the progressive stick response. The default is linear.")
    args = parser.parse_args()
    samples, selection, meta = pair(load(args.pad), load(args.game), args.start_ms, args.end_ms)
    for field in ("ordinal", "pi"):
        if getattr(args, field) not in (None, meta[field]):
            raise ValueError(f"Unexpected {field}")
    replay(samples, selection, meta, args.car, args.out, args.bin, args.grade, args.gravel,
           progressive=args.progressive)
    print(args.out/"summary.json")


def replay(samples, selection, meta, car, dest, binary, grade=0., gravel=False, progressive=False):
    first = selection[0][1]
    if float(first["vz_mps"]) < -0.5:
        raise ValueError("Start in forward motion or at rest")
    if abs(float(first["vx_mps"])) > 0.5 or abs(float(first["yaw_rate_rad_s"])) > 0.1:
        meta["warnings"].append("Car already turning at start. The local run starts straight.")
    dest.mkdir(mode=0o700)
    src, trace = dest/"input.csv", dest/"local.csv"
    write_csv(src, samples)
    cmd = [binary, car, src, trace, "--speed-mps", first["speed_mps"], "--grade", str(grade)]
    if gravel:
        cmd.append("--gravel")
    if progressive:
        cmd.append("--progressive")
    subprocess.run(cmd, check=True)
    with trace.open(encoding="utf-8", newline="") as source:
        rows = compare(selection, csv.DictReader(source))
    with trace.open(encoding="utf-8", newline="") as source:
        local = rising_edges(csv.DictReader(source), "time_s")
    meta["pulses"] = pulse_timing(local, rising_edges(rows, "reference_s", "ref_"))
    write_csv(dest/"paired.csv", rows)
    meta.update(car=car, grade=grade, gravel=gravel,
                stick_response="progressive" if progressive else "linear", **summary(rows))
    if not meta["steer"]["active_frames"]:
        meta["warnings"].append("No steering activity. No response measurement.")
    elif not min(meta["steer"]["local_frames"], meta["steer"]["reference_frames"]):
        meta["warnings"].append("Only one steering signal is active. Verify the controller and bindings.")
    (dest/"summary.json").write_text(json.dumps(meta, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    return meta


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Pairing failed. {exc}")
