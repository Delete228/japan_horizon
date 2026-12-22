#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compile invented road and rail cases through the production network and Studio validator."""

import argparse
from copy import deepcopy
import json
import math
from itertools import permutations
from pathlib import Path

import authoring
import network
import network_graph
import source_area
import source_inputs
from world_store import encode


ROOT = Path(network.__file__).resolve().parents[2]


def _way(name, points, **tags):
    """Synthetic vertices are [east, north, up] in meters. The default is a one-way road."""
    attrs = {} if "railway" in tags else dict(highway="residential", oneway="yes",
                                             lanes="1", width="3.5", surface="asphalt")
    return name, points, {**attrs, **tags}


def _roundabout():
    # Clockwise circulation. Both approach lanes enter without a direct exit-to-entry link.
    ways = []
    for quadrant, name in enumerate(("ne", "es", "sw", "wn")):
        arc = []
        for j in range(5):
            angle = (4*quadrant+j)*math.pi/8
            arc.append([round(24*math.sin(angle), 6), round(24*math.cos(angle), 6), 0.])
        ways.append(_way(name, arc, junction="roundabout"))
    ways.extend([_way("west", [(-72, 0, 0), (-24, 0, 0)]),
                 _way("east", [(72, 0, 0), (24, 0, 0)]),
                 _way("north", [(0, 24, 0), (0, 72, 0)]),
                 _way("south", [(0, -24, 0), (0, -72, 0)])])
    return ways


def _cases():
    """List independent expected movements using readable owner names."""
    o = (0, 0, 0)
    w, e, s = (-48, 0, 0), (48, 0, 0), (0, -48, 0)
    nw, ne = (-32, 32, 0), (32, 32, 0)
    two_way = dict(lanes="2", width="7", oneway="no")
    yield "through", [
        _way("west", [w, o]), _way("east", [o, e])
    ], [("west", "east")]
    yield "tee", [
        _way("west", [w, o], **two_way), _way("east", [o, e], **two_way),
        _way("south", [s, o])
    ], [("west", "east"), ("east", "west"), ("south", "west")]
    yield "split", [
        _way("south", [s, o], lanes="2", width="7", **{"turn:lanes": "left|right"}),
        _way("left", [o, nw]), _way("right", [o, ne])
    ], [("south", "left"), ("south", "right")]
    yield "merge", [
        _way("left", [nw, o]), _way("right", [ne, o]), _way("south", [o, s])
    ], [("left", "south"), ("right", "south")]
    yield "roundabout", _roundabout(), [
        ("ne", "es"), ("es", "sw"), ("sw", "wn"), ("wn", "ne"),
        ("west", "wn"), ("east", "es"), ("wn", "north"), ("es", "south")
    ]
    yield "ramp", [
        _way("enter", [(-160, 0, .4), (-120, 0, 2.)]),
        _way("ramp", [(-120+40*i, 0, 2.+1.6*i) for i in range(5)],
             highway="motorway_link", bridge="yes", layer="1"),
        _way("leave", [(40, 0, 8.4), (80, 0, 10.)], highway="motorway", bridge="yes", layer="1"),
        _way("below", [(0, -48, 0), (0, 48, 0)])
    ], [("enter", "ramp"), ("ramp", "leave")]
    yield "level_rail", [
        _way("west", [w, (-20, 0, 0)]), _way("east", [(-20, 0, 0), e]),
        _way("track", [(0, -48, 0), (0, 48, 0)], railway="level_crossing")
    ], [("west", "east")]


def _inputs(name, ways):
    # No geographic data is imported. Round-trip an arbitrary local metric frame.
    frame = source_area.make_frame([139., 35., 0.])
    refs, objects, features = {}, {}, []
    for index, (owner, points, attrs) in enumerate(ways, 1):
        kind = "railway" if "railway" in attrs else "street"
        ids, path, profile = [], [], []
        for x, y, z in points:
            ids.append(refs.setdefault((kind, x, y), len(refs)+1))
            lon, lat, _ = source_area.to_global(frame, [x, y, 0.])
            path.append([lon, lat])
            profile.append([lon, lat, z])
        objects[owner] = dict(kind=kind, world_id=owner, source_key=f"synthetic/way/{index}/{kind}",
                              attrs=attrs, node_ids=ids, paths=[path])
        features.append(dict(world_id=owner, kind=kind, profile=profile))
    rules = []
    if name == "tee":
        rules.append(dict(id=1, rule="no_right_turn", qualified=False,
                          members=[["way", 3, "from"], ["node", refs["street", 0, 0], "via"],
                                   ["way", 2, "to"]]))
    return dict(schema="jh.network_inputs.v1", project="synthetic", frame=frame,
                boxes=[[-200, -100, 200, 100]], shots=[dict(features=features)],
                objects=objects, missing_turns=[], disputed_turns=[], rules=rules)


def examples():
    return {name: dict(inputs=_inputs(name, ways), allowed=allowed)
            for name, ways, allowed in _cases()}


def _compile(name, inputs, kit):
    data = network.graph(inputs)
    network.compile_geometry(data, lambda x, y: dict(ground_m=0.), kit, name, {})
    return data


def _routes(name, allowed, data):
    # Through the roundabout, each entrance or arc can reach every arc and both exits.
    expected = set(allowed)
    if name == "roundabout":
        arcs = ["ne", "es", "sw", "wn"]
        expected = {(start, end) for start in arcs+["west", "east"]
                    for end in arcs+["north", "south"] if start != end}
    if name == "ramp":
        expected.add(("enter", "leave"))
    owners = {e["id"]: e["owner"] for e in data["edges"]}
    if len(set(owners.values())) != len(owners):
        raise ValueError(f"{name} needs a single edge per named approach or arc")
    pairs = list(permutations(owners, 2))
    for layer, turns in (("logical", data["movements"]), ("solved", data["junctions"]["movements"])):
        direct = {(owners[a], owners[b]) for node, a, b in turns}
        if direct != set(allowed) or len(turns) != len(allowed):
            raise ValueError(f"{name} {layer} direct movements differ from the example")
        reached = {(owners[a], owners[b]) for a, b in pairs
                   if network_graph.route(data["edges"], turns, a, b)}
        if reached != expected:
            raise ValueError(f"{name} {layer} route mismatch {sorted(reached ^ expected)}")
    return len(expected), len(pairs)-len(expected)


def _crossings(name, data):
    crossings = [x for x in data["checks"]["crossings"] if x["kind"] != "terrain"]
    kinds = [obj["build"]["id"] for obj in data["junctions"]["scene"]["objects"]]
    if name == "ramp":
        owners = {e["id"]: e["owner"] for e in data["edges"]}
        if (len(crossings) != 1 or crossings[0]["status"] != "clear"
                or owners[crossings[0]["upper"]] != "ramp" or owners[crossings[0]["lower"]] != "below"
                or crossings[0]["clearance_m"] < crossings[0]["required_m"] or "bridge_v1" not in kinds):
            raise ValueError("Ramp and lower road must stay separated with a clear bridge opening")
    elif name == "level_rail":
        if (len(crossings) != 1 or crossings[0]["status"] != "at_grade"
                or crossings[0]["kind"] != "road_rail" or kinds.count("crossing_v1") != 1):
            raise ValueError("Expected one marked level crossing")
    elif crossings:
        raise ValueError(f"Unexpected crossing in {name}")
    return [x["status"] for x in crossings]


def check(name, example, kit):
    """Solve twice with the same evidence, moving only the selection boundary."""
    from scene_records import validate

    inputs = example["inputs"]
    if not isinstance(inputs, dict) or inputs.get("project") != "synthetic":
        raise ValueError("Expected editable synthetic inputs")
    data = _compile(name, inputs, kit)
    junctions = data["junctions"]
    scene = junctions["scene"]
    if (not scene or junctions["issues"] or data["checks"]["issues"] or data["audit"]["missing"]
            or {e["owner"] for e in data["edges"]} != set(inputs["objects"])
            or data["omitted"] or any(e["issues"] for e in data["edges"])):
        raise ValueError(f"{name} did not compile cleanly")
    validate(scene, kit)
    reachable, forbidden = _routes(name, example["allowed"], data)
    crossings = _crossings(name, data)

    shifted = deepcopy(inputs)
    shifted["boxes"] = [[1., -50., 54., 50.]]
    other = _compile(name, shifted, kit)
    if sum(e["core_m"] for e in other["edges"]) == sum(e["core_m"] for e in data["edges"]):
        raise ValueError(f"{name} boundary test did not change the selected length")
    if (other["junctions"] != junctions or other["movements"] != data["movements"]
            or other["audit"] != data["audit"]):
        raise ValueError(f"{name} selection changed the solved junction or its movements")
    info = dict(movements=data["audit"]["compiled"], reachable=reachable, forbidden=forbidden,
                crossings=crossings, patches=len(scene["patches"]), runs=len(scene["runs"]),
                boundary_stable=True, scene_sha256=source_inputs.digest(scene))
    return info, scene


def run(cases, kit, output=None):
    if output:
        output = output.resolve()
        if output == ROOT or ROOT in output.parents:
            raise ValueError("Choose a new output directory outside this checkout")
    results = {name: check(name, example, kit) for name, example in cases.items()}
    summary = {name: info for name, (info, scene) in results.items()}
    if output:
        output.mkdir(parents=True, exist_ok=False)
        for name, (info, scene) in results.items():
            for suffix, value in (("inputs", cases[name]["inputs"]), ("scene", scene)):
                (output/f"{name}.{suffix}.json").write_text(encode(value)+"\n", encoding="utf-8")
        (output/"summary.json").write_text(encode(summary)+"\n", encoding="utf-8")
    return summary


def main():
    cases = examples()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=sorted(cases), help="Run just one fixture")
    parser.add_argument("--input", type=Path, help="Retest edited synthetic inputs for --case")
    parser.add_argument("--output", type=Path, help="Write inputs and scenes to a new private directory")
    args = parser.parse_args()
    if args.input and not args.case:
        parser.error("--input requires --case")
    if args.case:
        cases = {args.case: cases[args.case]}
    try:
        if args.input:
            cases[args.case]["inputs"] = json.loads(args.input.read_bytes())
        print(encode(run(cases, authoring.open_studio(ROOT)[3], args.output)))
    except (OSError, ValueError, KeyError, TypeError, ImportError) as err:
        parser.error(str(err))


if __name__ == "__main__":
    main()
