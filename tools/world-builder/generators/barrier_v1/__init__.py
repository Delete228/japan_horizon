"""Continuous roadside protection with openings at reserved approaches. GPL-3.0-only."""

from itertools import pairwise
from math import ceil

from records import EPS, edges, require, turn
from scene_geometry import intersects, lerp
from scene_surroundings_mesh import band, edge_strip, solid

PARAMS = "run side kind height_m post_pitch_m"
KINDS = "guardrail parapet fence noise_screen"
THICKNESS = {"guardrail": 0.16, "parapet": 0.25, "fence": 0.08, "noise_screen": 0.18}


def validate(ctx, p, path):
    require(
        ctx.runs[p["run"]].length / p["post_pitch_m"] <= 4096,
        path + ".post_pitch_m",
        "more than 4096 posts on a single run",
    )


def _intervals(start, end, height, reserves):
    """Cut a strip at entrances on either edge, including oblique approaches."""
    cuts = {0, 1}
    for zone in reserves:
        for a, b in zip(start, end):
            for c, d in edges(zone["outer_m"]):
                u, v = turn(c, d, a), turn(c, d, b)
                if u * v < 0 and turn(a, b, c) * turn(a, b, d) <= EPS:
                    cuts.add(u / (u - v))
            if abs(b[2] - a[2]) > EPS:
                for z in (zone["bottom_m"] - height, zone["top_m"]):
                    t = (z - a[2]) / (b[2] - a[2])
                    if 0 < t < 1:
                        cuts.add(t)

    def section(t):
        return tuple(lerp(a, b, t) for a, b in zip(start, end))

    for lo, hi in pairwise(sorted(cuts)):
        if hi - lo < EPS:
            continue
        a, b = section(lo)
        c, d = section(hi)
        if any(
            intersects(solid(tri, 0, height, "barrier"), zone)
            for tri in ((a, b, d), (a, d, c))
            for zone in reserves
        ):
            continue
        yield lo, hi, section


def draw(ctx, p, result):
    run = ctx.runs[p["run"]]
    kind, h, pitch = p["kind"], p["height_m"], p["post_pitch_m"]
    sign = 1 if p["side"] == "right" else -1
    rows = edge_strip(run, sign, THICKNESS[kind])
    zones = [r for r in ctx.reserves.values() if r["owner"] != result["id"]]
    result["posts_m"] = []
    for (a, b), (s, t) in zip(pairwise(rows), pairwise(run.stations)):
        for lo, hi, section in _intervals(a, b, h, zones):
            ends = [section(lo), section(hi)]
            if kind in ("parapet", "noise_screen"):
                material, color = (
                    ("CONCRETE", "#D2CFC3") if kind == "parapet" else ("METAL", "#748D93")
                )
                band(result, ends, 0, h, material, color, kind, lods=("far",))
                previous = lo
            else:
                # The continuous collision proxy spans the gaps between thin posts.
                (u, v), (w, x) = ends
                result["obstacles"].extend(solid(tri, 0, h, kind) for tri in ((u, v, x), (u, x, w)))
                band(result, ends, h * 0.68, h, "METAL", "#E3E6E5")
                if kind == "fence":
                    band(result, ends, h * 0.2, h * 0.3, "METAL", "#848A8F")
            # Posts start at the global pitch, never restart at a break in the rail.
            left, right = s + (t - s) * lo, s + (t - s) * hi
            for index in range(ceil((left - EPS) / pitch), ceil((right - EPS) / pitch)):
                station = index * pitch
                if station + 0.001 > right:
                    continue
                result["posts_m"].append(round(station, 3))
                stop = min(station + min(0.075, pitch / 2), right)
                start, finish = (max(lo, (at - s) / (t - s)) for at in (station, stop))
                post = [section(start), section(finish)]
                if kind in ("parapet", "noise_screen"):
                    if (start - previous) * (t - s) > 0.0001:
                        band(
                            result,
                            [section(previous), section(start)],
                            0,
                            h,
                            material,
                            color,
                            lods=("near", "mid"),
                        )
                    previous = finish
                    band(result, post, 0, h, "METAL", "#526069", lods=("near", "mid"))
                else:
                    band(result, post, 0, h * 0.68, "METAL", "#586975", lods=("near", "mid"))
            if kind in ("parapet", "noise_screen") and (hi - previous) * (t - s) > 0.0001:
                band(
                    result,
                    [section(previous), section(hi)],
                    0,
                    h,
                    material,
                    color,
                    lods=("near", "mid"),
                )
    require(result["obstacles"], result["id"] + ".build.params.run", "no clear barrier segment")
