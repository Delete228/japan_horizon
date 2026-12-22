#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compile and replay a private road and rail network from frozen survey windows."""

import argparse
from collections import Counter
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import time

import authoring
import island
import island_surface
import movements
import network_graph
import network_review
import production
import source_area
import source_inputs
import world_sources
from world_store import encode

SCHEMA = "jh.network.v1"
PILOTS = {"akihabara": "6477408379af0a9b980a", "edobashi": "6c8485d5ad77edb2406e",
          "hachioji": "8a8ce0b39131f4eeb311"}


def base(root):
    return root/"network"/"v1"


def pointer(root, name):
    if not isinstance(name, str) or not production.NAME.fullmatch(name):
        raise ValueError("Use a short lowercase network name")
    return base(root)/"runs"/(name+".json")


def read(root, name):
    record = json.loads(pointer(root, name).read_bytes())
    if record["schema"] != SCHEMA or record["name"] != name:
        raise ValueError("Invalid network pointer")
    return record


def elapsed(start):
    return round(time.perf_counter()-start, 6)


def _union(boxes):
    cuts = sorted(set(v for b in boxes for v in (b[0], b[2])))
    total = 0.
    for x, end in zip(cuts, cuts[1:]):
        north = -math.inf
        for s, n in sorted((s,n) for w,s,e,n in boxes if w <= x and end <= e):
            total += (end-x)*max(0, n-max(s, north))
            north = max(north, n)
    return total


def freeze(root, project, windows, *, include_terrain=True):
    p, manifest, data = world_sources._read(root, project)
    selected = sorted(set(windows or manifest["windows"]))
    if not selected or not set(selected).issubset(manifest["windows"]):
        raise ValueError("Choose at least one window from the project")
    shots, variants, absent = [], {}, []
    selected_ids = set()
    for window in selected:
        item = manifest["windows"][window]
        shot = production.read(world_sources._base(root), item["snapshot"])
        selected_ids.update(f["world_id"] for f in shot["features"])
        shot["features"] = [f for f in shot["features"] if f["kind"] in ("street","railway")]
        shots.append(dict(features=shot["features"], bbox=shot["inventory"]["bbox"],
                          window=window, snapshot=item["snapshot"]))
        expected = shot["sources"].get(movements.SOURCE)
        rows, source = movements.load(root, shot["inventory"]["bbox"], lambda _:None, False)
        if expected is not None and (rows is None or source[movements.SOURCE]["sha256"] != expected["sha256"]):
            raise ValueError("Cannot reproduce turn restrictions for " + window)
        if rows is None:
            absent.append(window)
            continue
        # A previously missing survey may have a later local supplement. Pin it too.
        shots[-1]["turns"] = source[movements.SOURCE]
        shots[-1]["supplement"] = expected is None
        for row in rows:
            variants.setdefault(row["id"], {})[encode(row)] = row
    rules, conflicts = reconcile_turns(variants)
    frame = network_graph.frame_for([s["bbox"] for s in shots])
    boxes = [network_graph.local_box(frame, s["bbox"]) for s in shots]
    objects = {k:f for k,f in data["objects"].items() if k in selected_ids and f["kind"] in
               ("street","railway","water","field","vegetation")}
    return dict(schema="jh.network_inputs.v1", project=project, sources=p["history"][-1],
                terrain=island._current(root) if include_terrain else None, frame=frame,
                boxes=boxes, shots=shots, objects=objects, missing_turns=absent,
                disputed_turns=conflicts, rules=rules)


def reconcile_turns(variants):
    rows, conflicts = [], []
    for rid, items in sorted(variants.items()):
        if len(items) > 1:
            conflicts.append(rid)
        for _, row in sorted(items.items()):
            rows.append(dict(row, qualified=True) if len(items) > 1 else row)
    return rows, conflicts


def graph(inputs):
    if inputs.get("schema") != "jh.network_inputs.v1":
        raise ValueError("Invalid network source schema")
    data = network_graph.build(inputs["objects"], inputs["shots"], inputs["rules"],
                               inputs["frame"], inputs["boxes"])
    if not data["edges"]:
        raise ValueError("No transport alignments in this selection")
    data.update(frame=inputs["frame"], boxes=inputs["boxes"],
                missing_turns=inputs["missing_turns"], disputed_turns=inputs["disputed_turns"])
    # Complete approaches extend beyond the surveyed rectangles. Keep their shape
    # but do not grant a turn beyond verified coverage. The focus is display-only.
    surveyed = [network_graph.local_box(inputs["frame"], s["bbox"]) for s in inputs["shots"]
                if "bbox" in s and s.get("window") not in inputs["missing_turns"]]
    if surveyed or inputs["missing_turns"]:
        covered = {n["id"] for n in data["nodes"]
                   if any(w <= n["x"] <= e and s <= n["y"] <= top for w,s,e,top in surveyed)}
        data["outside_turns"] = [m for m in data["movements"] if m[0] not in covered]
        data["movements"] = [m for m in data["movements"] if m[0] in covered]
    data["turns"]["available"] = not bool(inputs["missing_turns"])
    return data


def amend(data, change, revision):
    """Allow station edits and explicit closures. Never turn a missing movement into a shortcut."""
    if change is None:
        return
    if (not isinstance(change, dict) or set(change)-{"schema","input","edges","closed"}
            or change.get("schema") != "jh.network_edit.v1" or change.get("input") != revision):
        raise ValueError("Check edit schema and input digest")
    by_id = {e["id"]:e for e in data["edges"]}
    changes = change.get("edges", {})
    if not isinstance(changes, dict) or set(changes)-set(by_id):
        raise ValueError("Unknown edge in network edit")
    for ident, patch in changes.items():
        if not isinstance(patch, dict) or not patch or set(patch)-{"sections","anchors"}:
            raise ValueError("Supply sections or anchors")
        for field, rows in patch.items():
            if not isinstance(rows, list) or not rows:
                raise ValueError("Expected nonempty station list")
            last = -1.
            for row in rows:
                if (not isinstance(row,list) or len(row) != (2 if field=="anchors" else 3)
                        or not all(source_area._number(v) for v in row)
                        or row[0] <= last or row[0] < 0 or
                        (field=="sections" and (not 0 < row[1] <= 100 or abs(row[2]) > .2))):
                    raise ValueError("Invalid station")
                last = row[0]
        by_id[ident].update(patch)
    if not isinstance(change.get("closed", []), list):
        raise ValueError("Expected a list of turn closures")
    for turn in change.get("closed", []):
        if turn not in data["movements"]:
            raise ValueError("Unknown or already blocked turn")
        data["movements"].remove(turn)
    data["closed"] = change.get("closed", [])


class Terrain:
    """Cache geographic conversion, DEM queries and water evidence for a single local frame."""

    def __init__(self, inputs, atlas):
        self.frame = inputs["frame"]
        if not atlas or atlas.revision != inputs["terrain"]:
            raise ValueError("Prepare the pinned island revision before fitting")
        self.atlas = atlas
        self.layer = island_surface.Layer(inputs["objects"].values(), atlas.manifest.get("extra"),
                                          ground=lambda x,y:atlas.dem.sample(x,y,17)[0])
        self.surface = lru_cache(maxsize=150000)(self._sample)

    def _sample(self, x, y):
        lon, lat, _ = source_area.to_global(self.frame, [x,y,0.])
        z, model, zoom = self.atlas.dem.sample(lon, lat, 17, smooth=True)
        info = self.layer.sample(lon, lat, z)
        self.atlas.cover.apply(lon, lat, z, info, surveyed=model is not None)
        return dict(info, model=model, zoom=zoom, ground_m=None if z is None else z+info["delta_m"])

    def ground(self, x, y):
        return self.surface(x,y)["ground_m"]


def classify(data, inputs):
    fields = sum(f["kind"] == "field" for f in inputs["objects"].values())
    # Count evidence only in this project's selected extent. Never send names or coordinates.
    density = sum(e["core_m"] for e in data["edges"] if e["network"]=="road")*1000/_union(data["boxes"])
    return "dense" if density > 24 else "mixed" if not fields else "mixed_with_fields"


def compile_geometry(data, surface, kit, grid, timings):
    import network_fit
    import network_cross
    import network_junction
    nodes, edges = data["nodes"], data["edges"]
    t = time.perf_counter()
    network_fit.fit(nodes, edges, lambda x,y:surface(x,y)["ground_m"])
    timings["fit"] = elapsed(t)
    fixed = {(e["id"],i):p[2] for e in edges for i,p in enumerate(e["samples"])
             if e["basis"][i] in ("observed","authored")}
    t = time.perf_counter()
    checks = network_cross.solve(nodes, edges, surface)
    network_fit.validate(nodes, edges)
    if any(fixed.get((e["id"],i), p[2]) != p[2]
           for e in edges for i,p in enumerate(e["samples"])):
        raise ValueError("Clearance trial changed an observed or authored height")
    timings["cross"] = elapsed(t)
    data["checks"] = checks
    t = time.perf_counter()
    data["junctions"] = network_junction.solve(nodes, edges, data["movements"], grid=grid,
                                               kit=kit, crossings=checks["crossings"])
    timings["junctions"] = elapsed(t)
    data["audit"] = audit(data)


def audit(data):
    edges = {e["id"]:e for e in data["edges"]}
    nodes = {n["id"]:n for n in data["nodes"]}
    if len(edges) != len(data["edges"]) or len(nodes) != len(data["nodes"]):
        raise ValueError("Duplicate owner")
    for edge in edges.values():
        if len(edge["samples"]) != len(edge["basis"]) or len(edge["samples"]) != len(edge["s_m"]):
            raise ValueError("Inconsistent profile length")
        for side, p in (("a",edge["samples"][0]),("b",edge["samples"][-1])):
            n = nodes[edge[side]]
            if (math.dist(p[:2], [n["x"],n["y"]]) > .002 or n["network"] != edge["network"]
                    or p[2] != n["z"] and (None in (p[2], n["z"]) or abs(p[2]-n["z"]) > .002)):
                raise ValueError("Mismatched shared endpoint " + edge["id"])
    expected = set(map(tuple,data["movements"]))
    actual = set(map(tuple,data["junctions"]["movements"]))
    for node, before, after in expected:
        a,b = edges[before],edges[after]
        if (not a["eligible"] or not b["eligible"] or before == after or
                node not in (a["a"],a["b"]) or node not in (b["a"],b["b"]) or
                (a["direction"]!="both" and node != a["b" if a["direction"]=="forward" else "a"]) or
                (b["direction"]!="both" and node != b["a" if b["direction"]=="forward" else "b"])):
            raise ValueError("Invalid directed movement")
    denied = {tuple(row[:3]) for row in data["turns"]["blocked"]} | set(map(tuple,data.get("closed", [])))
    outside = set(map(tuple, data.get("outside_turns", [])))
    if actual-expected or (denied | outside).intersection(expected):
        raise ValueError("A forbidden movement escaped screening")
    return dict(missing=[list(t) for t in sorted(expected-actual)], forbidden=0,
                blocked=len(denied), expected=len(expected), compiled=len(actual))


def summary(data):
    edges = data["edges"]
    info = dict(area_km2=round(_union(data["boxes"])/1e6,6), nodes=len(data["nodes"]),
                edges=len(edges), core_edges=sum(e["core_m"] > 0 for e in edges),
                movements=len(data["movements"]), blocked=len(data["turns"]["blocked"]),
                missing_turn_windows=len(data.get("missing_turns", [])),
                outside_turns=len(data.get("outside_turns", [])),
                disputed_turns=len(data.get("disputed_turns", [])),
                unresolved_turns=len(data["turns"]["unresolved"]), omitted=len(data["omitted"]),
                ends=dict(Counter(n["end"] for n in data["nodes"] if "end" in n)),
                uncertain_edges=sum(not e["verified"] for e in edges),
                road_km=round(sum(e["core_m"] for e in edges if e["network"]=="road")/1000,3),
                rail_km=round(sum(e["core_m"] for e in edges if e["network"]=="rail")/1000,3))
    if "audit" in data:
        j, c = data["junctions"], data["checks"]
        info.update(heights=dict(Counter(b for e in edges for b in e["basis"])),
                    issues=dict(Counter(code for e in edges for code in set(e["issues"]))),
                    materials=dict(Counter(e.get("material_basis") for e in edges if e["network"]=="road")),
                    crossings=dict(Counter(x["status"] for x in c["crossings"])),
                    rail_groups=len(c["rail_groups"]), supports=len(c["supports"]), repairs=len(c["repairs"]),
                    scene=bool(j["scene"]), patches=len(j["patches"]), runs=len(j["runs"]),
                    junction_issues=dict(Counter(i["code"] for i in j["issues"])),
                    compiled=data["audit"]["compiled"], forbidden=data["audit"]["forbidden"],
                    lost=len(data["audit"]["missing"]), questions=len(data["tasks"]),
                    answered=len(data["answers"]))
    return info


def assemble(root, inputs, name, edits, limit, timings, atlas=None, studio=None,
             replay=None, graph_only=False):
    digest = source_inputs.digest(inputs)
    t = time.perf_counter()
    data = graph(inputs)
    amend(data, edits, digest)
    timings["graph"] = elapsed(t)
    data.update(schema=SCHEMA, input=digest, edits=edits, name=name, graph_only=graph_only)
    if graph_only:
        return data, dict(calls=0, seconds=0)
    tasks = network_review.questions(data["edges"], classify(data,inputs))
    if replay is None:
        answers, review = network_review.answer(root, tasks, limit)
    else:
        answers, review = replay, dict(calls=0, seconds=0)
    data.update(tasks=tasks, answers=answers)
    network_review.apply(data["edges"], tasks, answers)
    t = time.perf_counter()
    if atlas is None:
        atlas = island.Island(root, inputs["terrain"])
    terrain = Terrain(inputs, atlas)
    if studio is None:
        studio = authoring.open_studio(Path(__file__).resolve().parents[2])
    data["kit"] = studio[4]
    timings["setup"] = elapsed(t)
    compile_geometry(data, terrain.surface, studio[3], name, timings)
    terrain.surface.cache_clear()
    return data, review


def run(root, name, project, windows=(), *, edit=None, limit=0, graph_only=False, replay=False,
        atlas=None, studio=None):
    path = pointer(root, name)
    start = time.perf_counter()
    timings = {}
    if replay:
        old = read(root,name)
        inputs = production.read(base(root), old["input"])
        result = production.read(base(root), old["result"])
        edit, graph_only = result["edits"], result["graph_only"]
        answers = result.get("answers", [])
    else:
        inputs = freeze(root, project, windows, include_terrain=not graph_only)
        answers = None
    timings["sources"] = elapsed(start)
    data, review = assemble(root, inputs, name, edit, limit, timings, atlas, studio, answers, graph_only)
    info = summary(data)
    if replay:
        if source_inputs.digest(data) != old["result"]:
            raise ValueError("Replay differs from the published network")
        return dict(name=name, verified=True, result=old["result"], seconds=elapsed(start))
    t = time.perf_counter()
    source = production.pin(base(root), inputs)
    revision = production.pin(base(root), data)
    timings["publish"] = elapsed(t)
    record = dict(schema=SCHEMA, name=name, project=project, input=source, result=revision,
                  source_revision=inputs["sources"], terrain=inputs["terrain"], graph_only=graph_only,
                  stats=info, timings=timings, review=review, seconds=elapsed(start),
                  bytes=(base(root)/"objects"/(revision+".json.gz")).stat().st_size)
    production.atomic(path, encode(record).encode())
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=os.getenv("JH_WORLD_STORE"))
    commands = parser.add_subparsers(dest="command",required=True)
    for name in ("build","pilots"):
        cmd = commands.add_parser(name)
        if name == "build":
            cmd.add_argument("name")
            cmd.add_argument("--project", required=True)
            cmd.add_argument("--window", action="append", default=[])
            cmd.add_argument("--edit", type=Path)
        cmd.add_argument("--graph-only",action="store_true")
        cmd.add_argument("--qwen",type=int,default=0,metavar="MAX_CALLS")
    for name in ("status","verify","route","export"):
        cmd = commands.add_parser(name)
        cmd.add_argument("name")
        if name == "route":
            cmd.add_argument("start")
            cmd.add_argument("end")
            cmd.add_argument("--compiled",action="store_true")
        if name == "export":
            cmd.add_argument("--output",type=Path,required=True)
            cmd.add_argument("--scene",action="store_true")
    args = parser.parse_args(argv)
    if not args.store:
        parser.error("Set JH_WORLD_STORE or pass --store")
    root = args.store.expanduser().resolve()
    repo = Path(__file__).resolve().parents[2]
    if not root.is_dir() or root.is_relative_to(repo):
        parser.error("Choose a private store outside the repository")
    try:
        if args.command in ("build","pilots"):
            limit = args.qwen
            if not 0 <= limit <= 100 or (limit and args.graph_only):
                raise ValueError("Choose 0 to 100 calls for a full solve only")
            with production.lock(root,"network"):
                if args.command == "pilots":
                    for name, window in PILOTS.items():
                        item = run(root,name+("_graph" if args.graph_only else ""), "pilot_sources",
                                   [window],limit=limit,graph_only=args.graph_only)
                        limit -= item["review"]["calls"]
                        print(encode(item),flush=True)
                else:
                    edits = json.loads(args.edit.read_bytes()) if args.edit else None
                    print(encode(run(root,args.name,args.project,args.window,edit=edits,
                                     limit=limit,graph_only=args.graph_only)))
        elif args.command == "verify":
            rec = read(root,args.name)
            if rec.get("gameplay"):
                import gameplay
                print(encode(gameplay.replay(root,rec)))
            elif rec.get("reconstruction"):
                import reconstruction
                print(encode(reconstruction.snapshot(root,args.name,None,verify=True)))
            elif rec.get("repair"):
                import network_repair
                print(encode(network_repair.verify_run(root,args.name)))
            else:
                print(encode(run(root,args.name,None,replay=True)))
        else:
            record = read(root, args.name)
            if args.command == "status":
                print(encode(record))
                return
            result = production.read(base(root), record["result"])
            if args.command == "route":
                if args.compiled and not result.get("junctions", {}).get("scene"):
                    raise ValueError("No validated scene for this revision")
                turns = result["junctions"]["movements"] if args.compiled else result["movements"]
                edges = result["edges"]
                if args.compiled:
                    available = {r["edge"] for r in result["junctions"]["runs"]}
                    edges = [e for e in edges if e["id"] in available]
                print(encode(dict(edges=network_graph.route(edges,turns,args.start,args.end))))
            else:
                destination = args.output.expanduser().resolve()
                if destination.is_relative_to(repo) or destination.exists():
                    raise ValueError("Choose a new private output path")
                payload = result.get("junctions",{}).get("scene") if args.scene else result
                if not payload:
                    raise ValueError("No validated scene for this revision")
                with destination.open("x",encoding="utf-8") as f:
                    f.write(encode(payload))
    except production.ERRORS + (KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
