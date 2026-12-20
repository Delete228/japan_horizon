# SPDX-License-Identifier: GPL-3.0-only

from itertools import pairwise
from math import dist

from records import EPS, edges, enum, length, require, turn
from scene_geometry import area, clip, cut, height, surface


def validate(obj, ctx):
    path = obj["id"] + ".build.params"
    p = obj["build"]["params"]
    enum(p["kind"], "zebra level_rail", path + ".kind")
    length(p["width_m"], path + ".width_m", 0.001)
    road = ctx.runs[enum(p["road"], ctx.runs, path + ".road")]
    other = ctx.runs[enum(p["other"], ctx.runs, path + ".other")]
    require(road.network == "road", path + ".road", "expected a road")
    expected = "walk" if p["kind"] == "zebra" else "rail"
    require(other.network == expected, path + ".other", "expected " + expected)
    carrier = ctx.carriers[other.id]["build"]["params"]
    require(
        carrier["kind"] not in ("monorail", "stairs"), path + ".other", "invalid at-grade carrier"
    )
    hits = set()
    for a, b in pairwise(road.samples):
        for j, (c, d) in enumerate(pairwise(other.samples)):
            det = turn(a, b, c) - turn(a, b, d)
            if abs(det) < EPS:
                continue
            t = turn(a, b, c) / det
            u = turn(c, d, a) / (turn(c, d, a) - turn(c, d, b))
            if -EPS <= t <= 1 + EPS and -EPS <= u <= 1 + EPS:
                hits.add(
                    (
                        round(c[0] + t * (d[0] - c[0]), 8),
                        round(c[1] + t * (d[1] - c[1]), 8),
                        round(
                            other.stations[j] + t * (other.stations[j + 1] - other.stations[j]), 8
                        ),
                    )
                )
    require(len(hits) == 1, path + ".other", "expected one interior intersection")
    e, n, s = hits.pop()
    require(
        EPS < s < other.length - EPS
        and all(dist((e, n), v[:2]) > EPS for v in (road.samples[0], road.samples[-1])),
        path + ".other",
        "crossing at endpoint",
    )
    z = road.height(e, n)
    require(abs(z - other.height(e, n)) <= 0.0005, path + ".other", "crossing heights disagree")
    require(p["width_m"] <= other.width(s), path + ".width_m", "crossing wider than carrier")
    for tri in road.triangles:
        for foreign in other.triangles:
            for x, y, z_sample in clip(foreign, tri):
                target = height(tri, x, y)
                require(
                    target is not None and abs(z_sample - target) <= 0.0005,
                    path + ".other",
                    "crossing profiles disagree at the edge",
                )
    links = ctx.crossings.setdefault(other.id, [])
    require(not any(link["road"] == road.id for link in links), path, "duplicate crossing")
    ctx.anchors[obj["id"]] = [e, n, z]
    links.append(
        {"road": road.id, "station": s, "span": max(row[3] for row in road.samples) / 2 + 0.3}
    )


def _fan(poly):
    if len(poly) >= 3:
        for b, c in pairwise(poly[1:]):
            if turn(poly[0], b, c) > EPS:
                yield [poly[0], b, c]


def outside_road(ctx, key, tri):
    """Subtract the road from the crossing carrier so the shared contact has one owner."""
    pieces = [tri]
    for link in ctx.crossings.get(key, []):
        for mask in ctx.runs[link["road"]].triangles:
            new = []
            for piece in pieces:
                if area(clip(piece, mask)) <= EPS:
                    new.append(piece)
                    continue
                for a, b in edges(mask):
                    new.extend(_fan(cut(piece, lambda v, a=a, b=b: -turn(a, b, v))))
                    piece = cut(piece, lambda v, a=a, b=b: turn(a, b, v))
            pieces = new
    return pieces


def draw(obj, ctx, result):
    p = obj["build"]["params"]
    road = ctx.runs[p["road"]]
    run = ctx.runs[p["other"]]
    half = p["width_m"] / 2
    if p["kind"] == "zebra":
        stripes = []
        for a, b in pairwise(run.stations):
            where = next(k for k in ctx.crossings[run.id] if k["road"] == road.id)
            margin = min(500, where["span"] * 4)
            s = max(a, where["station"] - margin)
            b = min(b, where["station"] + margin)
            while s < b - EPS:
                end = min(b, s + 0.4)
                stripes.append(
                    [
                        run.point(s, -half),
                        run.point(s, half),
                        run.point(end, half),
                        run.point(end, -half),
                    ]
                )
                s += 0.8
        mat, color = "SOLID", "#F3F1DF"
    else:
        gauge = ctx.carriers[run.id]["build"]["params"]["gauge_m"] / 2
        stripes = [
            [a, b, d, c]
            for side in (-gauge - 0.07, gauge)
            for (a, b), (c, d) in pairwise(run.ribbon(side, side + 0.07))
        ]
        mat, color = "METAL", "#707277"
    triangles = []
    for mask in stripes:
        for tri in road.triangles:
            for piece in _fan(clip(tri, mask)):
                triangles.append([(x, y, z + 0.002) for x, y, z in piece])
    require(triangles, obj["id"] + ".build.params.width_m", "empty crossing")
    for mesh in result["geometry"].values():
        surface(mesh, result["origin_m"], triangles, mat, color)
