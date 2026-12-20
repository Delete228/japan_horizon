# SPDX-License-Identifier: GPL-3.0-only
"""Render an offline replay comparison. Run with python3 plot.py OUTPUT_DIR."""
import argparse
from array import array
import csv
import json
import math
from pathlib import Path


CHANNELS = {
    "speed_mps": ("Speed", "km/h", 3.6),
    "rpm": ("Engine speed", "rpm", 1.0),
    "yaw_rate_rad_s": ("Yaw rate", "°/s", 180 / math.pi),
    "beta_rad": ("Body sideslip", "°", 180 / math.pi),
    "right_m": ("Offset from the initial straight", "m", 1.0),
    "heading_rad": ("Body heading change", "°", 180 / math.pi),
}
COMMANDS = ("steer", "gas", "brake", "handbrake")
WHEELS = ("fl_rad_s", "fr_rad_s", "rl_rad_s", "rr_rad_s")
CONTACTS = {
    "load_n": ("Wheel load", "N", 1),
    "slip": ("Longitudinal slip", "ratio", 1),
    "slip_rad": ("Lateral slip angle", "°", 180 / math.pi),
    "forward_n": ("Force along the body", "N", 1),
    "right_n": ("Force to the right", "N", 1),
}
POSITIONS = ("fl", "fr", "rl", "rr")
OPTIONAL = {"sim_beta_rad", "ref_beta_rad"} | {"ref_" + k for k in WHEELS}
LIMIT = 1500
WIDTH, LEFT, TOP = 480, 72, 12


def read_trace(path):
    cols = {"time_s": 1, **dict.fromkeys(COMMANDS, 1)}
    for prefix in ("ref_", "sim_"):
        cols.update({prefix + key: scale for key, (_, _, scale) in CHANNELS.items()})
        cols.update({prefix + key: 1 for key in ("forward_m", *WHEELS)})
    values = {name: array("d") for name in cols}
    with path.open(newline="", encoding="utf-8") as source:
        reader = csv.reader(source, strict=True)
        names = next(reader, [])
        # Older traces carry only the observed wheel speeds.
        if "sim_handbrake_pressure" in names:
            cols["sim_handbrake_pressure"] = 1
            cols["sim_steering_rad"] = 180 / math.pi
            for key, (_, _, factor) in CONTACTS.items():
                for pos in POSITIONS:
                    cols[f"sim_{pos}_{key}"] = factor
            values.update({k: array("d") for k in cols if k not in values})
        if not set(cols).issubset(names) or len(set(names)) != len(names):
            raise ValueError("Missing or repeated trace columns")
        fields = [(names.index(k), k, factor) for k, factor in cols.items()]
        for i, row in enumerate(reader, 1):
            if i > 120_000 or len(row) != len(names):
                raise ValueError("Trace exceeds 120,000 rows or has inconsistent columns")
            for index, key, scale in fields:
                if not row[index] and key in OPTIONAL:
                    values[key].append(math.nan)
                    continue
                v = float(row[index]) * scale
                if not math.isfinite(v) or abs(v) > 1e9:
                    raise ValueError(f"Invalid {key} at sample {i}")
                values[key].append(v)
            times = values["time_s"]
            if i > 1 and times[-1] <= times[-2]:
                raise ValueError("Time must increase strictly")
    if len(values["time_s"]) < 2:
        raise ValueError("Need at least two samples")
    return values


def reduced(xs, ys):
    # Keep both endpoints and both axes' extrema in chronological order.
    # Leave a gap for any bucket containing missing readings.
    size = 1 if len(xs) <= LIMIT else math.ceil(len(xs) / (LIMIT // 6))
    for start in range(0, len(xs), size):
        indices = range(start, min(start + size, len(xs)))
        if any(math.isnan(ys[i]) for i in indices):
            yield None
            continue
        keep = {indices[0], indices[-1]}
        for axis in (xs, ys):
            keep.update((min(indices, key=axis.__getitem__), max(indices, key=axis.__getitem__)))
        for i in sorted(keep):
            yield xs[i], ys[i]


def chart(title, unit, lines, plan=False, limits=None):
    height = 360 if plan else 174
    traces = [(label, list(reduced(x, y))) for label, x, y in lines]
    points = [p for _, trace in traces for p in trace if p is not None]
    if not points:
        return f"<figure><h2>{title}</h2><p>No valid samples.</p></figure>"
    xs, ys = zip(*points)
    xy = "Right (m)" if plan else "Time (s)"
    x0, x1 = min(xs), max(xs)
    if not plan:
        x0, x1 = lines[0][1][0], lines[0][1][-1]
    y0, y1 = min(ys), max(ys)
    if plan:
        scale = 1.08 * max((x1 - x0) / WIDTH, (y1 - y0) / height, 1 / height)
        cx, cy = (x1 + x0) / 2, (y1 + y0) / 2
        x0, x1 = cx - WIDTH * scale / 2, cx + WIDTH * scale / 2
        y0, y1 = cy - height * scale / 2, cy + height * scale / 2
    elif limits:
        y0, y1 = limits
    else:
        pad = max((y1 - y0) * 0.08, 2 if unit == "rpm" else 0.1)
        y0, y1 = y0-pad, y1+pad
    descriptions = []
    for label, trace in traces:
        valid = [p for p in trace if p is not None]
        if not valid:
            descriptions.append(f"{label} unavailable.")
        elif plan:
            right, forward = valid[-1]
            descriptions.append(f"{label} ends at {right:.2f} m right and {forward:.2f} m forward.")
        else:
            levels = [y for _, y in valid]
            descriptions.append(f"{label} range {min(levels):.4g} to {max(levels):.4g}.")
    parts = [f'<figure><h2>{title} <small>{unit}</small></h2>',
             f'<svg viewBox="0 0 584 {height+65}" role="img">',
             f'<title>{title}, {unit} by {xy}</title><desc>{" ".join(descriptions)}</desc>']
    for i in range(5):
        x, y = LEFT + WIDTH * i / 4, TOP + height * i / 4
        parts.append(f'<path class="grid" d="M{x} {TOP}v{height}M{LEFT} {y}h{WIDTH}"/>'
                     f'<text x="{x}" y="{TOP+height+21}">{x0+(x1-x0)*i/4:.4g}</text>'
                     f'<text class="left" x="{LEFT-8}" y="{y+5}">{y1-(y1-y0)*i/4:.4g}</text>')
    parts.append(f'<text x="{LEFT+WIDTH/2}" y="{TOP+height+44}">{xy}</text>')
    legend = []
    for j, (label, trace) in enumerate(traces):
        path, move = [], True
        for point in trace:
            if point is None:
                move = True
                continue
            x = LEFT + WIDTH * (point[0] - x0) / (x1 - x0)
            y = TOP + height * (y1 - point[1]) / (y1 - y0)
            path.append(f'{"M" if move else "L"}{x:.2f} {y:.2f}' + ("h0" if move else ""))
            move = False
        parts.append(f'<path class="line s{j}" d="{"".join(path)}"/>')
        legend.append(f'<span class="s{j}">{label}' + ("" if path else " (unavailable)") + "</span>")
    return "".join(parts) + "</svg><figcaption>" + "".join(legend) + "</figcaption></figure>"


PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Japan Horizon · Relative drive trace</title>
<style>
body{font:16px/1.5 system-ui;color:#183340;background:#f2f5f5;margin:auto;padding:3%;max-width:1280px}
h1,h2,figure{margin:0}h2{font-size:18px}small{font-weight:400}main{display:grid;gap:1rem}
figure{background:white;border:1px solid #dce4e6;border-radius:10px;padding:1rem;break-inside:avoid}
svg{width:100%;display:block;margin:.65rem 0}text{fill:#38535d;text-anchor:middle;font-size:15px}
.left{text-anchor:end}.grid{stroke:#dbe2e4;fill:none}.line{stroke:currentColor;fill:none;stroke-width:3;stroke-linecap:round}
.s0{color:#08646d}.s1{color:#b13b14;stroke-dasharray:7 6}
.s2{color:#523591;stroke-dasharray:1 5}.s3{color:#795200;stroke-dasharray:13 6 1 6}
figcaption{display:flex;justify-content:center;flex-wrap:wrap;gap:1rem;font-size:14px;font-weight:600}
span:before{content:"";display:inline-block;width:24px;margin:0 6px 4px 0;border-top:3px solid}
span.s1:before{border-top-style:dashed}span.s2:before{border-top-style:dotted}
span.s3:before{height:3px;border:0;background:linear-gradient(90deg,currentColor 14px,transparent 14px 19px,currentColor 19px 22px,transparent 22px)}
@media(min-width:850px){main{grid-template-columns:1fr 1fr}figure:first-child{grid-row:span 2}}
</style><h1>Relative drive trace</h1>"""


def render(folder):
    data = read_trace(folder / "trace.csv")
    info = folder / "summary.json"
    meta = json.loads(info.read_text(encoding="utf-8")) if info.exists() else {}
    source = meta.get("path_source") if isinstance(meta, dict) else None
    if source == "integrated":
        note = "Reference path estimated by integrating velocity. Drift can accumulate."
    elif source == "recorded":
        note = "Reference path from recorded positions."
    else:
        note = "Reference path source unknown."
    time = data["time_s"]
    runs = [("Simulation", "sim_"), ("Reference", "ref_")]
    parts = [PAGE, f"<p>{len(time):,} samples · {time[-1]-time[0]:.2f} s · {note}</p>",
             "<p>Right and forward are relative to the start. The path uses equal scales. "
             "Positive offset is to the right. Heading change includes full turns. "
             "Gaps mark unavailable samples. Long traces are condensed for display.</p><main>",
             chart("Relative path", "Forward (m)",
                   [(label, data[k+"right_m"], data[k+"forward_m"]) for label, k in runs], True)]
    for key, (title, unit, _) in CHANNELS.items():
        parts.append(chart(title, unit, [(label, time, data[k+key]) for label, k in runs]))
    for title, commands, limits in [
        ("Pedals", ("gas", "brake"), (0, 1)),
        ("Steering and handbrake", ("steer", "handbrake"), (-1, 1)),
    ]:
        parts.append(chart(title, "normalized", [(k.title(), time, data[k]) for k in commands], limits=limits))
    for axle, title in [("f", "Front wheel speed"), ("r", "Rear wheel speed")]:
        if not any(any(map(math.isfinite, data[f"ref_{axle}{side}_rad_s"])) for side in "lr"):
            continue
        wheels = [(f"{label} {side}", time, data[f"{prefix}{axle}{code}_rad_s"])
                  for code, side in [("l", "left"), ("r", "right")] for label, prefix in runs]
        parts.append(chart(title, "rad/s", wheels))
    if "sim_handbrake_pressure" in data:
        parts.append(chart("Handbrake application", "normalized",
                           [("Command", time, data["handbrake"]),
                            ("Local pressure", time, data["sim_handbrake_pressure"])], limits=(0, 1)))
        parts.append(chart("Local rack angle", "°", [("Rack", time, data["sim_steering_rad"])]))
        for key, (title, unit, _) in CONTACTS.items():
            parts.append(chart(title + " · simulation", unit,
                               [(p.upper(), time, data[f"sim_{p}_{key}"]) for p in POSITIONS]))
    with (folder / "comparison.html").open("x", encoding="utf-8") as out:
        out.write("".join(parts) + "</main></html>\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    try:
        render(parser.parse_args().output_dir)
    except (OSError, ValueError, csv.Error) as err:
        parser.exit(1, f"Cannot generate comparison.html. {err}\n")
    print("Created comparison.html")
