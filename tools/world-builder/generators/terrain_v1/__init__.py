"""Clip coplanar road tops from terrain while retaining ground below spans.

SPDX-License-Identifier: GPL-3.0-only
"""

from itertools import pairwise

from records import EPS, edges, enum, require, turn
from scene_geometry import area, clip, cut, height
from scene_surroundings_mesh import surface, triangles

PARAMS = "patch material"
MATERIALS = {
    "soil": ("GRAVEL", "#A68964"),
    "grass": ("GRASS", "#DBE9BF"),
    "rock": ("GRAVEL", "#A4A39A"),
    "urban": ("CONCRETE", "#CCCEC6"),
}


def validate(ctx, p, path):
    enum(p["material"], MATERIALS, path + ".material")


def _subtract(poly, road, owner, other, kind):
    common = clip(poly, road)
    if area(common) <= EPS or any(abs(u - height(road, e, n)) > EPS for e, n, u in common):
        return [poly]
    require(
        kind not in ("plaza_v1", "terrain_v1"),
        owner + ".build.params.patch",
        f"duplicate contact surface with {other}",
    )
    pieces = []
    for a, b in edges(road):
        part = cut(poly, lambda p, a=a, b=b: turn(b, a, p))
        if area(part) > EPS:
            pieces.append(part)
        poly = cut(poly, lambda p, a=a, b=b: turn(a, b, p))
    return pieces


def draw(ctx, p, result):
    pieces = triangles(ctx.patches[p["patch"]])
    # Supplied triangulation owns portal openings. Never carve the whole tunnel.
    for key, other in sorted(ctx.results.items()):
        kind = ctx.objects[key]["build"]["id"]
        if key == result["id"] or kind not in (
            "plaza_v1",
            "terrain_v1",
            "road_v1",
            "junction_v1",
            "walk_v1",
        ):
            continue
        for patch in other["surfaces"]:
            for tri in patch["triangles"]:
                pieces = [
                    part
                    for poly in pieces
                    for part in _subtract(poly, tri, result["id"], key, kind)
                ]
    tris = [
        [poly[0], a, b]
        for poly in pieces
        for a, b in pairwise(poly[1:])
        if turn(poly[0], a, b) > EPS
    ]
    if tris:
        result["surfaces"].append({"material": p["material"], "triangles": tris})
        surface(result, tris, *MATERIALS[p["material"]])
    else:
        result["geometry"].clear()
