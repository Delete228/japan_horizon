# SPDX-License-Identifier: GPL-3.0-only

from itertools import pairwise

from generators.crossing_v1 import outside_road
from records import require
from scene_geometry import extrude, local


def validate(obj, ctx):
    p = obj["build"]["params"]
    run = ctx.runs[p["run"]]
    width = p["gauge_m"] + (0 if p["kind"] == "monorail" else 0.14)
    require(
        width <= min(row[3] for row in run.samples),
        obj["id"] + ".build.params.gauge_m",
        "rails extend outside carrier",
    )


def draw(obj, ctx, result):
    p = obj["build"]["params"]
    run = ctx.runs[p["run"]]
    bed = p["bed_m"]
    result["surfaces"].append(
        {
            "run": run.id,
            "network": "rail",
            "material": "rail",
            "triangles": run.triangles,
            "bed_m": bed,
            "gauge_m": p["gauge_m"],
        }
    )
    mono = p["kind"] == "monorail"
    r = p["gauge_m"] / 2
    gap = min(0.16, bed * 0.4)

    def prism(tri, drop, depth, mat, tint):
        for clipped in outside_road(ctx, run.id, tri):
            top = [(e, n, u - drop) for e, n, u in clipped]
            base = [(e, n, u - depth) for e, n, u in clipped]
            extrude(result, top, base, mat, tint, "track")

    if not mono:
        for tri in run.triangles:
            prism(tri, gap, bed, "GRAVEL", "#807873")
        for i in range(min(16384, int(run.length / 0.7))):
            s = (i + 0.5) * 0.7
            if any(abs(s - c["station"]) < c["span"] for c in ctx.crossings.get(run.id, [])):
                continue
            x = min(r + 0.35, run.width(s) / 2 - 0.08)
            a, b = run.point(s, -x), run.point(s, x)

            def tie(point):
                e, n, u = point
                return local(result["origin_m"], (e, n, u - gap * 0.76))

            result["geometry"]["near"].beam(
                tie(a), tie(b), min(gap * 0.45, 0.12), "WOOD", "#866F60"
            )
    for l, h in [(-r, r)] if mono else [(-r - 0.07, -r), (r, r + 0.07)]:
        for (a, b), (c, d) in pairwise(run.ribbon(l, h)):
            for tri in ([a, b, d], [a, d, c]):
                prism(tri, 0, bed if mono else gap, "METAL", "#C1C6CA")
