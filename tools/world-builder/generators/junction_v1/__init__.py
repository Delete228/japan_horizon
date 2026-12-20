# SPDX-License-Identifier: GPL-3.0-only

from collections import defaultdict
from itertools import pairwise

from records import edges, enum, integer, require, sequence
from scene_geometry import surface
from scene_records import ids


def _movement(a, i, b, j, owner):
    return {
        "network": a.network,
        "from_run": a.id,
        "from_lane": i,
        "to_run": b.id,
        "to_lane": j,
        "level": a.end["level"],
        "owner": owner,
    }


def _junction_border(patch, path):
    # A common corner cannot carry a lane. Only a shared edge joins two faces.
    owners = defaultdict(list)
    for i, tri in enumerate(patch["triangles"]):
        for a, b in edges(tri):
            owners[tuple(sorted((a, b)))].append(i)
    links = defaultdict(set)
    points = patch["vertices_m"]
    border = set()
    for (a, b), triangles in owners.items():
        if len(triangles) == 1:
            border.add(frozenset((tuple(points[a]), tuple(points[b]))))
        else:
            require(len(triangles) == 2, path, "non-manifold junction edge")
            i, j = triangles
            links[i].add(j)
            links[j].add(i)
    visited = {0}
    stack = [0]
    while stack:
        for neighbor in links[stack.pop()] - visited:
            visited.add(neighbor)
            stack.append(neighbor)
    require(
        len(visited) == len(patch["triangles"]),
        path,
        "disconnected junction triangles in " + patch["id"],
    )
    return border


def connect(ctx):
    arrival = defaultdict(list)
    departure = defaultdict(list)
    claimed = set()
    for run in ctx.runs.values():
        arrival[run.end["id"]].append(run)
        departure[run.start["id"]].append(run)
    for key, obj in ctx.objects.items():
        if obj["build"]["id"] != "junction_v1":
            continue
        p = obj["build"]["params"]
        path = key + ".build.params"
        patch = ctx.patches[enum(p["patch"], ctx.patches, path + ".patch")]
        border = _junction_border(patch, path + ".patch")
        levels = set()
        for name in ids(p["ports"], path + ".ports", 2):
            links = arrival[name] + departure[name]
            require(
                name not in claimed and len(links) == 1 and links[0].network == "road",
                path + ".ports",
                "ambiguous or missing road port " + name,
            )
            levels.add(ctx.ports[name]["level"])
            claimed.add(name)
            segment = links[0].sections[-1 if arrival[name] else 0]
            require(
                frozenset((segment[0], segment[-1])) in border
                or all(frozenset((a, b)) in border for a, b in pairwise(segment)),
                path + ".ports",
                "unmatched boundary at " + name,
            )
        require(len(levels) == 1, path + ".ports", "junction spans multiple levels")
        seen = set()
        for turn in sequence(p["turns"], path + ".turns", 0, 16384):
            a, i, b, j = sequence(turn, path + ".turns", 4, 4)
            for name in (a, b):
                enum(name, p["ports"], path + ".turns")
            require(arrival[a] and departure[b], path + ".turns", "reversed turn")
            before, after = arrival[a][0], departure[b][0]
            integer(i, path + ".turns", 0, before.lanes - 1)
            integer(j, path + ".turns", 0, after.lanes - 1)
            require(tuple(turn) not in seen, path + ".turns", "duplicate turn")
            seen.add(tuple(turn))
            ctx.movements.append(_movement(before, i, after, j, key))
    for key in ctx.ports:
        if key in claimed:
            continue
        require(max(len(arrival[key]), len(departure[key])) <= 1, key, "ambiguous run join")
        if arrival[key] and departure[key]:
            a, b = arrival[key][0], departure[key][0]
            require(a.lanes == b.lanes, key, "lane layout changes outside a junction")
            ctx.movements.extend(
                _movement(a, i, b, i, ctx.carriers[a.id]["id"]) for i in range(a.lanes)
            )
        elif arrival[key] or departure[key]:
            run = (arrival[key] or departure[key])[0]
            obj = ctx.carriers[run.id]
            require(
                obj["build"]["params"].get("class") != "ramp",
                obj["id"] + ".build.params.run",
                "missing ramp connection at " + key,
            )
    ctx.movements.sort(key=lambda m: (m["from_run"], m["from_lane"], m["to_run"], m["to_lane"]))


def draw(obj, ctx, result):
    p = obj["build"]["params"]
    patch = ctx.patches[p["patch"]]
    triangles = [[patch["vertices_m"][i] for i in tri] for tri in patch["triangles"]]
    result["surfaces"].append({"network": "road", "material": "asphalt", "triangles": triangles})
    for mesh in result["geometry"].values():
        surface(mesh, result["origin_m"], triangles, "ASPHALT", "#B7B7C1")
