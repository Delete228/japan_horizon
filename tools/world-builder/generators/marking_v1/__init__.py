"""Clip paint in station and right-offset coordinates to each carrier triangle.

SPDX-License-Identifier: GPL-3.0-only
"""

from itertools import pairwise

from records import EPS, require, turn
from scene_geometry import clip
from scene_surroundings_mesh import surface

PARAMS = "run kind s_m t_m length_m width_m"
KINDS = "edge lane stop arrow"


def validate(ctx, p, path):
    run = ctx.runs[p["run"]]
    require(run.network == "road", path + ".run", "markings require a road")
    start = p["s_m"]
    end = start + p["length_m"]
    require(end <= run.length + EPS, path + ".length_m", "extends beyond the road")
    for s in (start, end, *(s for s in run.stations if start < s < end)):
        require(
            abs(p["t_m"]) + p["width_m"] / 2 <= run.width(s) / 2 + EPS,
            path + ".width_m",
            "marking outside the lane strip",
        )


def _shapes(p):
    a, b = p["s_m"], p["s_m"] + p["length_m"]
    center, half = p["t_m"], p["width_m"] / 2
    if p["kind"] == "arrow":
        h = b - 0.4 * p["length_m"]
        yield [(center - half, h), (center + half, h), (center, b)]
        b, half = h, half * 0.32
    yield [(center - half, a), (center + half, a), (center + half, b), (center - half, b)]


def _paint(tri, coords, shape):
    # Interpolate all three ENU coordinates using the physical diagonal.
    # The output has a small visual lift only, never a second contact surface.
    poly = clip([(*ts, *xyz) for ts, xyz in zip(coords, tri)], shape)
    for a, b in pairwise(poly[1:]):
        if turn(poly[0], a, b) > EPS:
            yield [point[2:] for point in (poly[0], a, b)]


def draw(ctx, p, result):
    run = ctx.runs[p["run"]]
    rows = [
        [
            (t * run.width(s), s)
            for t in sorted({i / run.lanes - 0.5 for i in range(run.lanes + 1)} | {0})
        ]
        for s in run.stations
    ]
    carrier = iter(run.triangles)
    paint = []
    for start, end in pairwise(rows):
        for (a, b), (c, d) in zip(pairwise(start), pairwise(end)):
            for uv in ((a, b, d), (a, d, c)):
                tri = next(carrier)
                for shape in _shapes(p):
                    paint.extend(_paint(tri, uv, shape))
    require(paint, result["id"] + ".build.params.width_m", "marking collapsed")
    surface(result, paint, "SOLID", "#FFF5D7", 0.002)
