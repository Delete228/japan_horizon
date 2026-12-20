# SPDX-License-Identifier: GPL-3.0-only
"""Compare five cars with identical raw gamepad commands on level asphalt."""
import argparse
import csv
import math
from pathlib import Path
import subprocess


CARS = ("b600", "rally", "suv", "supercar", "drift")
TIMES_MS = (300, 600, 1000)
HALF_GAS = 0.525  # Middle of the active trigger range.


def cases():
    """Each row gives microseconds, raw stick X, RT, LT and the A button."""
    for percent in (25, 50, 100):
        for side, sign in (("left", -1), ("right", 1)):
            yield f"step-{percent}-{side}", [(0, sign * percent / 100, 0, 0, 0)]
    yield "reversal", [(0, 1, 0, 0, 0), (500_000, -1, 0, 0, 0)]
    yield "ramp", [(i * 10_000, (i + 1) / 100, 0, 0, 0) for i in range(100)]
    yield "power", [(0, 0.5, HALF_GAS, 0, 0)]
    for name, rt in (("lever-coast", 0), ("lever-power", HALF_GAS)):
        yield name, [(0, 0.5, 0, 0, 1), (300_000, 0, rt, 0, 0)]


def measure(rows):
    """The state at a sample precedes that sample's command, including at release."""
    start = None
    result = []
    for row in rows:
        if start is None:
            if float(row["x"]) == 0:
                continue
            start = row
        ms = TIMES_MS[len(result)]
        elapsed = (float(row["time_s"]) - float(start["time_s"])) * 1000
        if not math.isclose(elapsed, ms, abs_tol=0.001):
            continue
        heading = float(row["heading_rad"]) - float(start["heading_rad"])
        beta = float(row["beta_rad"])
        course = heading + beta - float(start["beta_rad"])
        sample = dict(elapsed_ms=ms, x=float(row["x"]), steer=float(row["steer"]),
                      gas=float(row["gas"]), handbrake=float(row["handbrake"]),
                      rack_deg=math.degrees(float(row["rack_rad"])),
                      yaw_deg_s=math.degrees(float(row["yaw_rate_rad_s"])),
                      heading_deg=math.degrees(heading), beta_deg=math.degrees(beta),
                      course_deg=math.degrees(course), speed_kmh=float(row["speed_mps"]) * 3.6)
        if not all(map(math.isfinite, sample.values())):
            raise ValueError(f"Non-finite measurement at {ms} ms")
        result.append({k: round(v, 5) for k, v in sample.items()})
        if len(result) == len(TIMES_MS):
            return result
    raise ValueError(f"Missing {TIMES_MS[len(result)]} ms after first nonzero stick")


def check_mirrors(results):
    """Coasting on uniform asphalt should give mirrored left and right steps."""
    lookup = {(r["car"], r["scenario"], r["elapsed_ms"]): r for r in results}
    for (car, name, ms), left in lookup.items():
        if not name.endswith("-left"):
            continue
        right = lookup[car, name.removesuffix("-left") + "-right", ms]
        for key in ("rack_deg", "yaw_deg_s", "heading_deg", "beta_deg", "course_deg", "speed_kmh"):
            expected = left[key] if key == "speed_kmh" else -left[key]
            if not math.isclose(right[key], expected, abs_tol=0.001):
                raise ValueError(f"{car} {name} asymmetric {key} at {ms} ms")


def run(out, binary, progressive=False):
    out.mkdir(mode=0o700)
    results = []
    for name, commands in cases():
        source = out / f"{name}.csv"
        with source.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("t_us", "x", "rt", "lt", "a"))
            writer.writerows(commands)
            # The final sample sets the duration of the replay.
            writer.writerow((1_000_000, *commands[-1][1:]))
        for car in CARS:
            trace = out / f"{car}-{name}.csv"
            try:
                cmd = [binary, car, source, trace, "--speed-mps", "25"]
                if progressive:
                    cmd.append("--progressive")
                subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
                with trace.open(encoding="utf-8", newline="") as stream:
                    samples = measure(csv.DictReader(stream))
            except (subprocess.CalledProcessError, KeyError, TypeError, ValueError) as err:
                raise ValueError(f"{car} {name} failed. {err}") from err
            results.extend(dict(car=car, scenario=name, **s) for s in samples)
    check_mirrors(results)
    path = out / "summary.csv"
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin", default="target/debug/jh-pad-lab")
    parser.add_argument("--out", type=Path, required=True, help="New directory")
    parser.add_argument("--progressive", action="store_true",
                        help="Use the progressive stick response. The default is linear.")
    args = parser.parse_args()
    try:
        print(run(args.out, args.bin, progressive=args.progressive))
    except (OSError, ValueError, csv.Error) as err:
        parser.exit(1, f"Cannot run gamepad suite. {err}\n")
