"""Closed surroundings dispatch. A scene can name only registered implementations.

SPDX-License-Identifier: GPL-3.0-only
"""

from generators import (
    barrier_v1,
    field_v1,
    furniture_v1,
    marking_v1,
    plaza_v1,
    retaining_v1,
    terrain_v1,
    tunnel_v1,
    vegetation_v1,
    water_v1,
)
from records import closed, enum, ident, length, require
from scene_geometry import FINISH, intersects
from scene_surroundings_mesh import solid, triangles

# Order matters. Roads are solved before their fittings, then patches before trees.
GENERATORS = {
    "tunnel_v1": tunnel_v1,
    "retaining_v1": retaining_v1,
    "barrier_v1": barrier_v1,
    "marking_v1": marking_v1,
    "plaza_v1": plaza_v1,
    "terrain_v1": terrain_v1,
    "water_v1": water_v1,
    "field_v1": field_v1,
    "furniture_v1": furniture_v1,
    "vegetation_v1": vegetation_v1,
}


def validate(obj, ctx):
    gen = GENERATORS[obj["build"]["id"]]
    p = obj["build"]["params"]
    path = obj["id"] + ".build.params"
    closed(p, path, gen.PARAMS, "variant" if gen is furniture_v1 else "")
    for key in ("carrier", "run", "patch"):
        if key in p:
            table = ctx.patches if key == "patch" else ctx.runs
            require(ident(p[key], path + "." + key) in table, path + "." + key, "missing geometry")
    if "kind" in p:
        enum(p["kind"], gen.KINDS, path + ".kind")
    if "side" in p:
        enum(p["side"], "left right", path + ".side")
    if "surface" in p:
        enum(p["surface"], FINISH, path + ".surface")
    for key in p:
        if key.endswith("_m") and key != "at_m":
            limit = ctx.runs[p["run"]].length if key in ("s_m", "length_m") else 10000
            length(p[key], path + "." + key, {"s_m": 0, "t_m": -10000}.get(key, 0.001), limit)
    if hasattr(gen, "validate"):
        gen.validate(ctx, p, path)


def draw(obj, ctx, result):
    build = obj["build"]
    result["params"] = build["params"]
    GENERATORS[build["id"]].draw(ctx, build["params"], result)


def check(ctx):
    """Check openings and land use after all contributing geometry exists."""
    for key, obj in ctx.objects.items():
        which = obj["build"]["id"]
        if which not in ("tunnel_v1", "vegetation_v1", "furniture_v1"):
            continue
        path = key + ".build.params"
        result = ctx.results[key]
        tunnel = which == "tunnel_v1"
        if tunnel:
            path += ".carrier"
        elif which == "vegetation_v1":
            path += ".slots"
        else:
            path += ".at_m"
        volumes = result["excavation"] if tunnel else result["obstacles"]
        if not volumes:
            continue
        for other, other_obj in ctx.objects.items():
            if key == other:
                continue
            kind = other_obj["build"]["id"]
            params = other_obj["build"]["params"]
            if tunnel and result["carrier_id"] == other:
                continue
            obstacles = ctx.results[other]["obstacles"]
            if kind == "water_v1" and which == "vegetation_v1":
                obstacles = [
                    solid(t, -10000, 0.001, "water")
                    for t in triangles(ctx.patches[params["patch"]])
                ]
            if kind in ("road_v1", "rail_v1", "walk_v1"):
                # Test the surface itself. Additional airspace comes from the map reserves.
                obstacles = [
                    *obstacles,
                    *(solid(t, 0, 0.001, "carrier") for t in ctx.runs[params["run"]].triangles),
                ]
            require(
                not any(intersects(a, b) for a in volumes for b in obstacles),
                path,
                f"intersects {other}",
            )
