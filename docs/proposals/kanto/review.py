#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Pack the Kanto studies into a standalone local review page."""

import csv
import json
from pathlib import Path
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
SHEETS = ("region/region.svg", "station/station.svg", "exit.svg", "pass/pass.svg",
          "streets/streets.svg", "tokyo_station/station.svg")
LAYERS = {
    "region/region.svg": {"roads", "rail", "labels", "kr-tokyo-station"},
    "station/station.svg": {"under-rail", "rail"},
    "streets/streets.svg": {"side-streets", "buildings", "walk", "drive", "rail"},
    "tokyo_station/station.svg": {"walk", "drive", "rail"},
}


def drawings():
    for sheet in SHEETS:
        drawing = (HERE / sheet).read_text(encoding="utf8")
        svg = ET.fromstring(drawing)
        ids = [e.attrib["id"] for e in svg.iter() if "id" in e.attrib]
        if len(ids) != len(set(ids)) or "viewBox" not in svg.attrib:
            raise ValueError(f"Check IDs and viewBox in {sheet}")
        missing = LAYERS.get(sheet, set()).difference(ids)
        if missing:
            raise ValueError(f"Missing layers in {sheet} {sorted(missing)}")
        for element in svg.iter():
            for key, value in element.attrib.items():
                if key.endswith("href") and not value.startswith("#"):
                    raise ValueError(f"Unexpected external reference in {sheet}")
        yield drawing


def stations():
    # The samples use the same station and height in both trials. The per-sheet
    # transforms below match the editorial plan and two insets in pass/study.py.
    variants = {"A": [], "B": []}
    with (HERE / "pass/centerline.csv").open(encoding="utf8") as stream:
        for row in csv.DictReader(stream):
            variants[row["variant"]].append([float(row[k]) for k in
                ("station_m", "east_m", "north_m", "elevation_m", "grade_pct")])
    if len(variants["A"]) != len(variants["B"]):
        raise ValueError("Mismatched comparison")
    result = []
    for i, (a, b) in enumerate(zip(variants["A"], variants["B"])):
        s, x, y, h, g = b
        if s != i * 4 or a[0] != s or a[3:] != b[3:]:
            raise ValueError(f"Station misalignment at {s}")
        points = [s, h, g, 75 + .193*x, 608 - .193*y, 75 + s*1254/6732, 753 + .32*(1160-h)]
        if 2000 <= s <= 3440:
            for row, origin in [(a, 377), (b, 618)]:
                points.extend([963 + .6*(row[1]-1480), origin - .6*(row[2]-299)])
        result.append([round(value, 2) for value in points])
    if result[-1][0] != 6732:
        raise ValueError("Update the profile scale for the revised alignment")
    return result


if __name__ == "__main__":
    package = json.dumps([list(drawings()), stations()], ensure_ascii=False, separators=(",", ":"))
    template = (HERE / "review.template.html").read_text(encoding="utf8")
    target = HERE.parents[2] / "output" / "kanto-review.html"
    target.parent.mkdir(exist_ok=True)
    target.write_text(template.replace("/*SHEETS*/", package.replace("<", "\\u003c")), encoding="utf8")
    print("Open output/kanto-review.html in a browser.")
