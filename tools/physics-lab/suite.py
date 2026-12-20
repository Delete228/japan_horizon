# SPDX-License-Identifier: GPL-3.0-only
"""Replay a private JSON list of drive windows and link their offline plots."""
import argparse
import csv
from html import escape
import json
from math import isclose
from pathlib import Path
import re
import subprocess

import plot


def read_cases(manifest):
    cases = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(cases, list) or not cases:
        raise ValueError("Expected a nonempty list of cases")
    required = {"name", "file", "car", "start_ms", "end_ms"}
    optional = {"segment", "ordinal", "pi", "surface", "grade"}
    names = set()
    for i, case in enumerate(cases, 1):
        if not isinstance(case, dict) or not required <= case.keys() <= required | optional:
            raise ValueError(f"Missing or unknown fields in case {i}")
        if not all(isinstance(case[k], str) and case[k] for k in ("name", "file", "car")):
            raise ValueError(f"Expected a name, file and car in case {i}")
        name = case["name"]
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", name) or name.lower() in names:
            raise ValueError(f"Unsafe or duplicate name in case {i}")
        names.add(name.lower())
        if case.get("surface", "asphalt") not in ("asphalt", "gravel"):
            raise ValueError(f"Unknown surface for {name}")
        grade = case.get("grade", 0)
        if type(grade) not in (int, float) or not -0.3 <= grade <= 0.3:
            raise ValueError(f"Invalid grade for {name}")
        if any(type(case[k]) is not int for k in case.keys() - {"name", "file", "car", "surface", "grade"}):
            raise ValueError(f"Expected integer times and identifiers for {name}")
        if not 0 <= case["start_ms"] < case["end_ms"] or case.get("segment", 1) < 1:
            raise ValueError(f"Invalid window or segment for {name}")
        path = Path(case["file"])
        if path.is_absolute() or not (manifest.parent / path).is_file():
            raise ValueError(f"Expected a file relative to the manifest for {name}")
    return cases


PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Japan Horizon · Drive comparisons</title>
<style>
body{font:16px/1.5 system-ui;color:#183340;background:#f2f5f5;margin:auto;padding:3%;max-width:1280px}
main{overflow-x:auto}table{background:white;border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{text-align:right;padding:.8rem;border-bottom:1px solid #dce4e6;vertical-align:top}
th:first-child,td:first-child,th:last-child,td:last-child{text-align:left}
td:not(:last-child){white-space:nowrap}td:last-child{min-width:13rem}small{display:block;color:#38535d}
a,b{color:#08646d}strong{color:#b13b14}
</style><h1>Drive comparisons</h1>
<p>Open a drive for its plots. Paired values show <strong>reference</strong> / <b>simulation</b>.
A dash means unavailable. Errors are root mean squares over the replay window.</p>
<main><table><thead><tr><th>Drive</th><th>0–100 km/h<br>(s)</th><th>Peak speed<br>(km/h)</th>
<th>Speed error<br>(km/h)</th><th>Yaw rate error<br>(°/s)</th><th>Path error<br>(m)</th>
<th>Reference path and checks</th></tr></thead><tbody>"""


def row(name, report):
    def pair(key, decimals):
        def value(source):
            x = report[source][key]
            return "—" if x is None else f"{x:.{decimals}f}"
        return f'<strong>{value("reference")}</strong> / <b>{value("local")}</b>'

    errors = report["errors"]
    source = {"recorded": "Recorded positions", "integrated": "Estimated from velocity"}[report["path_source"]]
    notes = [f"{label} {report[key]}" for label, key in (("ID", "ordinal"), ("PI", "pi"))
             if report[key] is not None]
    if report.get("grade"):
        notes.append(f'Grade {report["grade"]:+.3%}')
    checks = " · ".join(escape(note) for note in notes + report["warnings"])
    return f"""<tr><td><a href="{name}/comparison.html">{escape(name)}</a>
<small>{escape(report["car"])} · {escape(report["surface"])} · {report["duration_s"]:.2f} s · <a href="{name}/summary.json">JSON</a></small></td>
<td>{pair("launch_to_100_s", 2)}</td><td>{pair("peak_kmh", 1)}</td>
<td>{errors["speed_rmse_kmh"]:.2f}</td><td>{errors["yaw_rate_rmse_deg_s"]:.2f}</td>
<td>{errors["path_rmse_m"]:.2f}</td><td>{source}<small>{checks}</small></td></tr>"""


def run(manifest, out, binary):
    cases = read_cases(manifest)
    out.mkdir(mode=0o700)
    rows = []
    for case in cases:
        name = case["name"]
        folder = out / name
        cmd = [binary, "replay", manifest.parent / case["file"], "--out", folder,
               "--car", case["car"], "--start-ms", str(case["start_ms"]), "--end-ms", str(case["end_ms"])]
        surface = case.get("surface", "asphalt")
        if surface == "gravel":
            cmd.append("--gravel")
        if "grade" in case:
            cmd.extend(["--grade", str(case["grade"])])
        if "segment" in case:
            cmd.extend(["--segment", str(case["segment"])])
        try:
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
        except subprocess.CalledProcessError as err:
            raise ValueError(f"Replay failed for {name}") from err
        report = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
        if report["surface"] != surface:
            raise ValueError(f"{name} expected {surface} surface")
        if not isclose(report.get("grade", 0), case.get("grade", 0), rel_tol=1e-6):
            raise ValueError(f"{name} grade differs from the request")
        for key in ("ordinal", "pi"):
            if key in case and case[key] != report[key]:
                raise ValueError(f"{name} expected {key} {case[key]}, got {report[key]}")
        plot.render(folder)
        rows.append(row(name, report))
    index = out / "index.html"
    with index.open("x", encoding="utf-8") as page:
        page.write(PAGE + "\n".join(rows) + "</tbody></table></main></html>\n")
    return index


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="New directory")
    parser.add_argument("--bin", default="target/debug/jh-physics-lab")
    args = parser.parse_args()
    try:
        print(run(args.manifest, args.out, args.bin))
    except (OSError, ValueError, csv.Error) as err:
        parser.exit(1, f"Cannot create drive index. {err}\n")
