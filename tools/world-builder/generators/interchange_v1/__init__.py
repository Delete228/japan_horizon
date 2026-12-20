# SPDX-License-Identifier: GPL-3.0-only

from itertools import pairwise

from records import enum, require, sequence
from scene_records import ids


def validate(ctx):
    for key, obj in ctx.objects.items():
        if obj["build"]["id"] != "interchange_v1":
            continue
        p = obj["build"]["params"]
        path = key + ".build.params"
        for member in ids(p["members"], path + ".members"):
            enum(member, ctx.objects, path + ".members")
            require(
                ctx.objects[member]["build"]["id"] != "interchange_v1",
                path + ".members",
                "nested coordinator or cycle",
            )
        for k in ids(p["reserves"], path + ".reserves"):
            enum(k, ctx.reserves, path + ".reserves")
        for route in sequence(p["routes"], path + ".routes", 1, 4096):
            for name in ids(route, path + ".routes", 2):
                enum(name, ctx.runs, path + ".routes")
                require(
                    ctx.runs[name].network == "road" and ctx.carriers[name]["id"] in p["members"],
                    path + ".routes",
                    "expected a member road",
                )
            lanes = set(range(ctx.runs[route[0]].lanes))
            for a, b in pairwise(route):
                lanes = {
                    m["to_lane"]
                    for m in ctx.movements
                    if m["from_run"] == a
                    and m["to_run"] == b
                    and m["from_lane"] in lanes
                    and m["owner"] in p["members"]
                }
                require(lanes, path + ".routes", f"no legal lane transition from {a} to {b}")


def draw(obj, ctx, result):
    result["geometry"] = {}
    result.update(obj["build"]["params"])
