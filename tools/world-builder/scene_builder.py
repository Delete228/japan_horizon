"""Resolve transport, structural solids, lane movements and scene dependencies offline.

SPDX-License-Identifier: GPL-3.0-only
"""

from itertools import combinations, product
from math import floor

from batch import volume_list
from builder import box_corners
from generators import (
    bridge_v1,
    crossing_v1,
    interchange_v1,
    junction_v1,
    rail_v1,
    road_v1,
    walk_v1,
)
from kit import canonical, digest
from mesh import Mesh
from records import LODS, integer, require
from scene_geometry import FINISH, close_sides, intersects
from scene_records import SURROUNDINGS, prepare

CORE = {
    "road_v1": road_v1,
    "rail_v1": rail_v1,
    "walk_v1": walk_v1,
    "bridge_v1": bridge_v1,
    "crossing_v1": crossing_v1,
    "junction_v1": junction_v1,
    "interchange_v1": interchange_v1,
}


def _owner(point):
    return [floor(v / 250) for v in point[:2]]


def _origin(ctx, key):
    if key in ctx.anchors:
        return ctx.anchors[key]
    p = ctx.objects[key]["build"]["params"]
    if "members" in p:
        return min(_origin(ctx, k) for k in p["members"])
    if "patch" in p:
        return min(ctx.patches[p["patch"]]["vertices_m"])
    if "at_m" in p:
        return p["at_m"]
    return ctx.runs[p.get("run", p.get("carrier"))].start["at_m"]


def _bounds(result, points):
    bounds = [[op(x) for x in zip(*points)] for op in (min, max)]
    result["bounds_m"] = bounds
    a, b = map(_owner, bounds)
    require(
        (b[0] - a[0] + 1) * (b[1] - a[1] + 1) <= 65536, result["id"], "too many cells in one object"
    )
    result["cells"] = [list(c) for c in product(*(range(l, h + 1) for l, h in zip(a, b)))]


def _volume_points(volumes):
    for v in volumes:
        for x, y in v["outer_m"]:
            for u in (v["bottom_m"], v["top_m"]):
                yield [x, y, u]


def _child(ctx, obj, grid):
    key = obj["id"]
    name = obj["build"]["id"]
    p = obj["build"]["params"]
    origin = _origin(ctx, key)
    deps = {k: ctx.kit.hashes[k] for k in ("code", "catalog.toml", f"generators/{name}.toml")}
    for reference in ("run", "carrier", "other", "road"):
        if reference in p:
            run = ctx.runs[p[reference]]
            deps["run/" + run.id] = digest(
                canonical([run.start, run.samples, run.end, ctx.carriers[run.id]])
            )
    if "patch" in p:
        deps["patch/" + p["patch"]] = digest(canonical(ctx.patches[p["patch"]]))
    refs = p.get("ports", [])
    run_id = p.get("run", p.get("carrier"))
    if run_id:
        run = ctx.runs[run_id]
        refs = [run.start["id"], run.end["id"]]
    result = {
        "id": key,
        "grid": grid,
        "producer": {"id": name, "revision": ctx.kit.revision},
        "origin_m": origin,
        "owner": _owner(origin),
        "generation_key": obj["generation_key"],
        "movements": [m for m in ctx.movements if m["owner"] == key],
        "sockets": [ctx.ports[k] for k in refs],
        "geometry": {lod: Mesh() for lod in LODS},
        "obstacles": [],
        "surfaces": [],
        "dependencies": deps,
        "choices": {},
        "diagnostics": [],
        "input_sha256": digest(canonical(obj)),
        "params": p,
    }
    ctx.results[key] = result
    if name in CORE:
        CORE[name].draw(obj, ctx, result)
    else:
        import scene_surroundings

        scene_surroundings.draw(obj, ctx, result)
    close_sides(result)
    points = [origin]
    if "members" in p:
        points.extend(v for k in p["members"] for v in ctx.results[k]["bounds_m"])
        points.extend(_volume_points(ctx.reserves[k] for k in p["reserves"]))
    for mesh in result["geometry"].values():
        require(0 < len(mesh) <= 2000000, key + ".geometry", "empty or oversized geometry")
        points.extend(
            [origin[0] + x, origin[1] - z, origin[2] + y] for x, y, z in box_corners(mesh.bounds())
        )
        for mat, _ in mesh.groups:
            name = "albedo/" + mat
            if name in ctx.kit.hashes:
                deps[name] = ctx.kit.hashes[name]
    points.extend(_volume_points(result["obstacles"]))
    points.extend(_volume_points(result.get("excavation", [])))
    for surface in result["surfaces"]:
        points.extend(point for tri in surface.get("triangles", []) for point in tri)
    _bounds(result, points)


def _contact(tri):
    lower = [p[2] for p in tri]
    return {
        "outer_m": [p[:2] for p in tri],
        "lower_m": lower,
        "bottom_m": min(lower),
        "upper_m": [z + 0.001 for z in lower],
        "top_m": max(lower) + 0.001,
    }


def check_clearance(groups, buildings, extra=()):
    """Validate a common frame before allowing the district to be published."""
    protected = [*extra, *(v for g in groups for v in g["reserves"])]
    children = [r for g in groups for r in g["objects"].values()]
    solids = [(r["id"], v) for r in children for v in r["obstacles"]]
    neighbors = [(k, v) for k, r in sorted(buildings.items()) for v in volume_list(r)]
    tunnels = [r for r in children if r.get("excavation")]
    for tunnel in tunnels:
        for volume in tunnel["excavation"]:
            for owner, vol in solids + neighbors:
                if owner not in (tunnel["id"], tunnel.get("carrier_id")):
                    require(
                        not intersects(volume, vol),
                        owner + ".obstacles",
                        "inside " + tunnel["id"] + " excavation",
                    )
    for owner, vol in solids + neighbors:
        for res in protected:
            if res.get("owner") != owner:
                field = (
                    ".build.params.piers"
                    if vol.get("kind") == "pier"
                    else ".obstacles." + vol.get("kind", "building")
                )
                require(
                    not intersects(vol, res),
                    owner + field,
                    "intrudes into reserve " + res.get("id", "external"),
                )
    for left, right in combinations([r for r in children if r["producer"]["id"] == "bridge_v1"], 2):
        for v in left["obstacles"]:
            require(
                not any(intersects(v, w) for w in right["obstacles"]),
                left["id"] + ".obstacles",
                "shared structural volume with " + right["id"],
            )
    for i, v in solids:
        for j, w in neighbors:
            require(not intersects(v, w), i + ".obstacles", "intersects building " + j)
    road_volumes = {}
    # Run IDs are local to each scene. A crossing only covers the two named
    # carriers there. A zebra crossing must already have trimmed its walk.
    rail_crossings = set()
    for group in groups:
        carriers = {
            r["params"]["run"]: r["id"]
            for r in group["objects"].values()
            if r["producer"]["id"] in ("road_v1", "rail_v1")
        }
        for obj in group["objects"].values():
            if obj["producer"]["id"] == "crossing_v1" and obj["params"]["kind"] == "level_rail":
                p = obj["params"]
                rail_crossings.add((carriers[p["road"]], carriers[p["other"]]))
    paths = [
        (r["id"], surface["network"], [_contact(t) for t in surface["triangles"]])
        for r in children
        for surface in r["surfaces"]
        if surface.get("network") in ("walk", "rail")
    ]
    for result in children:
        for surface in result["surfaces"]:
            network = surface.get("network")
            for tri in surface["triangles"]:
                plane = _contact(tri)
                # A contact sheet has no thickness for reserve checks. A decal
                # or a coincident reserve floor must not add a millimeter.
                sheet = dict(plane, upper_m=plane["lower_m"], top_m=max(plane["lower_m"]))
                for res in protected:
                    if res.get("owner") != result["id"]:
                        require(
                            not intersects(sheet, res),
                            result["id"] + ".surfaces",
                            "intrudes into reserve " + res.get("id", "external"),
                        )
                # Terrain and plazas also own physical surfaces. Only the tunnel's
                # carrier can pass through its excavation, even across scene edges.
                for tunnel in tunnels:
                    if result["id"] != tunnel["carrier_id"]:
                        require(
                            not any(intersects(sheet, v) for v in tunnel["excavation"]),
                            result["id"] + ".surfaces",
                            "inside " + tunnel["id"] + " excavation",
                        )
                if network not in ("road", "walk", "rail"):
                    continue
                if network == "road":
                    for key, other_network, volumes in paths:
                        if (result["id"], key) not in rail_crossings:
                            require(
                                not any(intersects(plane, v) for v in volumes),
                                key + ".surfaces",
                                f"unresolved {other_network} crossing with " + result["id"],
                            )
                    for key, other in road_volumes.items():
                        if key != result["id"]:
                            require(
                                not any(intersects(plane, v) for v in other),
                                result["id"] + ".surfaces",
                                "overlapping road with " + key,
                            )
                    road_volumes.setdefault(result["id"], []).append(plane)
                for owner, vol in neighbors + solids:
                    if owner == result["id"]:
                        continue
                    require(
                        not intersects(plane, vol),
                        owner + ".obstacles",
                        "blocks " + result["id"] + " surface",
                    )


def generate_scene(scene, context=None):
    """Context may include a pinned kit, world_key and resolved buildings by ID."""
    context = {} if context is None else context
    integer(context.get("workers", 1), "workers", 1, 1024)
    data, ctx = prepare(scene, context.get("kit"), context.get("world_key", "world_demo"))
    buildings = context.get("buildings", {})
    for key in data["buildings"]:
        require(key in buildings, data["id"] + ".buildings", "missing building " + key)
    for key, result in buildings.items():
        require(key not in ctx.objects, key, "building and scene object share an ID")
        require(
            result["id"] == key and result["grid"] == data["grid"],
            key + ".grid",
            "expected scene grid",
        )
    for name in (*[x for x in CORE if x != "interchange_v1"], *SURROUNDINGS, "interchange_v1"):
        for obj in ctx.objects.values():
            if obj["build"]["id"] == name:
                _child(ctx, obj, data["grid"])
    if any(obj["build"]["id"] in SURROUNDINGS for obj in ctx.objects.values()):
        import scene_surroundings

        scene_surroundings.check(ctx)
    objects = dict(sorted(ctx.results.items()))
    mapping = context.get("surface_mapping", {k: k for k in FINISH})
    require(
        isinstance(mapping, dict)
        and mapping.keys() == FINISH.keys()
        and all(isinstance(v, str) and v for v in mapping.values()),
        "surface_mapping",
        "expected one code per physical surface",
    )
    anchor = min(r["origin_m"] for r in objects.values())
    result = {
        "id": data["id"],
        "grid": data["grid"],
        "world_key": ctx.world_key,
        "producer": {"id": "scene_v1", "revision": ctx.kit.revision},
        "input_sha256": digest(canonical(data)),
        "origin_m": anchor,
        "owner": _owner(anchor),
        "objects": objects,
        "buildings": data["buildings"],
        "ports": data["ports"],
        "reserves": data["reserves"],
        "movements": ctx.movements,
        "dependencies": {
            key: value for r in objects.values() for key, value in r["dependencies"].items()
        },
        "choices": {k: r["choices"] for k, r in objects.items() if r["choices"]},
        "diagnostics": [d for r in objects.values() for d in r["diagnostics"]],
        "finish": FINISH.copy(),
        "surface_mapping": dict(mapping),
    }
    _bounds(
        result,
        [
            *(v for r in objects.values() for v in r["bounds_m"]),
            *_volume_points(result["reserves"]),
        ],
    )
    check_clearance([result], buildings, context.get("reserves", ()))
    return result
