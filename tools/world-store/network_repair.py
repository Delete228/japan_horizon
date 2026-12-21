#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Repair published networks in a separate named revision and replay without inference."""

import argparse
from collections import Counter
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import time

import authoring
import island
import network
import network_cases as cases
import network_choices as choices
import network_fit
import production
import source_inputs
from world_store import encode

SCHEMA = "jh.network_repair.v1"
SITES = [*network.PILOTS, "akihabara_5x5"]


def _working(original):
    # The sources, access graph and original Studio scene are inputs. The solvers
    # own vertical samples, crossing diagnostics, supports and a new scene.
    return dict(original,checks=deepcopy(original["checks"]),
                edges=[dict(e,samples=[p[:] for p in e["samples"]],issues=e["issues"][:],
                            basis=e["basis"][:]) for e in original["edges"]])


def _joined_chords(original,data):
    """The sole endpoint exception is a whole inferred rail join translated vertically."""
    degrees = Counter(k for e in original["edges"] for k in (e["a"],e["b"]))
    moved = {}
    if len(original["nodes"])!=len(data["nodes"]):
        raise ValueError("Changed node count")
    for a,b in zip(original["nodes"],data["nodes"]):
        if a==b:
            continue
        if (a["network"]!="rail" or degrees[a["id"]]!=2 or a.get("basis")!="inferred"
                or a!=dict(b,z=a["z"]) or a["z"] is None or b["z"] is None
                or not math.isfinite(b["z"]) or abs(a["z"]-b["z"])>4.+1e-6):
            raise ValueError("Moved a locked join")
        moved[a["id"]] = b["z"]-a["z"]
    for a,b in zip(original["edges"],data["edges"]):
        for side,pair in (("a",(0,1)),("b",(-1,-2))):
            delta = moved.get(a[side])
            if delta is not None and (a["network"]!="rail" or a["structure"] not in ("bridge","tunnel")
                    or any(a["basis"][i]!="inferred" or a["samples"][i][2] is None
                           or b["samples"][i][2] is None or
                           abs((b["samples"][i][2]-a["samples"][i][2])-delta)>1e-6 for i in pair)):
                raise ValueError("Break in the translated terminal chord")
    return moved


def _check_profiles(original, data, *, connected=False):
    network_fit.validate(data["nodes"],data["edges"])
    if len(original["edges"]) != len(data["edges"]):
        raise ValueError("Changed edge count")
    moved = _joined_chords(original,data) if connected else {}
    changed = 0
    for a,b in zip(original["edges"],data["edges"]):
        if any(a[k]!=b[k] for k in ("id","s_m","a","b","attrs","basis","observed","eligible")):
            raise ValueError("Changed alignment identity or evidence")
        if set(b["issues"])-set(a["issues"]):
            raise ValueError("New profile warning")
        if len(a["samples"])!=len(b["samples"]):
            raise ValueError("Changed station count")
        for i,(p,q) in enumerate(zip(a["samples"],b["samples"])):
            if p==q:
                continue
            if (a["basis"][i]!="inferred" or (i<2 and a["a"] not in moved)
                    or (i>=len(a["samples"])-2 and a["b"] not in moved) or p[:2]!=q[:2]
                    or p[3:]!=q[3:] or None in (p[2],q[2]) or not math.isfinite(q[2])):
                raise ValueError("Moved a locked station or end chord")
            changed += 1
    return changed


def _check_clearance(a,b):
    before = {row["id"]:row for row in a["crossings"]}
    if len(before)!=len(a["crossings"]) or len(before)!=len(b["crossings"]):
        raise ValueError("Lost or duplicated a crossing")
    for row in b["crossings"]:
        old = before.pop(row["id"],None)
        if old is None or any(old[k]!=row[k] for k in ("kind","a","b")):
            raise ValueError("Changed crossing identity")
        prior,actual = old["status"],row["status"]
        if actual not in ("clear","repaired","conflict","unresolved","at_grade"):
            raise ValueError("Unknown crossing result")
        if (actual!=prior and actual not in ("clear","repaired")) or (
                prior=="at_grade" and actual!="at_grade"):
            raise ValueError("New clearance warning")
        if actual in ("clear","repaired"):
            gap = row["clearance_m"]
            if gap is None:
                if row["reason"]!="disjoint_strips":
                    raise ValueError("Unverified opening")
            elif not math.isfinite(gap) or gap+1e-6<row["required_m"]:
                raise ValueError("Inadequate opening")
        elif actual=="conflict" and old["clearance_m"] is not None and (
                row["clearance_m"] is None or row["clearance_m"]+1e-6 < old["clearance_m"]):
            raise ValueError("Worse clearance")


def _gaps(checks):
    return {(i["edge"],i["s_m"]):i["span_count"] for i in checks["issues"] if i["code"]=="support_review"}


def _check_support(a,b):
    previous = _gaps(a)
    if any(count>previous.get(k,0) for k,count in _gaps(b).items()):
        raise ValueError("New support gap")
    positions = lambda c: Counter((r["edge"],r["x"],r["y"],r["s_m"]) for r in c["supports"])
    if positions(a)-positions(b):
        raise ValueError("Removed an existing support")
    for point in b["supports"]:
        if (not all(math.isfinite(point[k]) for k in ("x","y","foot_m","top_m","width_m"))
                or point["foot_m"]>=point["top_m"] or point["width_m"]<=0):
            raise ValueError("Invalid support proposal")


def _check_junctions(original, data, kit):
    old, current = original["junctions"], data["junctions"]
    if not current["scene"]:
        raise ValueError("No valid Studio scene")
    if data["movements"] != original["movements"]:
        raise ValueError("Changed the target graph")
    if (set(map(tuple,old["movements"]))-set(map(tuple,current["movements"])) or
            {r["id"] for r in old["runs"]}-{r["id"] for r in current["runs"]} or
            {p["node"] for p in old["patches"]}-{p["node"] for p in current["patches"]}):
        raise ValueError("Lost a compiled movement, road strip or junction")
    # Check actual lane connections, independently of the patch summary.
    to_edge = {r["end"]:r["edge"] for r in current["runs"]}
    from_edge = {r["start"]:r["edge"] for r in current["runs"]}
    encoded = {(p["node"],to_edge[a],from_edge[b]) for p in current["patches"] for a,_,b,_ in p["turns"]}
    if encoded != set(map(tuple,current["movements"])):
        raise ValueError("Missing lane connection")
    declared = {p["id"]:sorted(p["turns"]) for p in current["patches"]}
    compiled = {obj["build"]["params"]["patch"]:sorted(obj["build"]["params"]["turns"])
                for obj in current["scene"]["objects"] if obj["build"]["id"]=="junction_v1"}
    if declared != compiled:
        raise ValueError("Lane evidence differs from the Studio export")
    data["audit"] = network.audit(data)
    from scene_records import validate
    validate(current["scene"],kit)


def _recover(original, surface, kit, worker, timings):
    import network_clearance
    import network_rejoin
    import network_support
    data = _working(original)
    log = dict(rejected=[])
    t = time.perf_counter()
    try:
        log["clearance"] = network_clearance.repair(data,surface)
        log["moved_stations"] = _check_profiles(original,data)
        _check_clearance(original["checks"],data["checks"])
    except ValueError as exc:
        log["rejected"].append(dict(stage="clearance",reason=str(exc)))
        data = _working(original)
        log.pop("clearance",None)
        log["moved_stations"] = 0
    timings["clearance"] = network.elapsed(t)
    t = time.perf_counter()
    edits = choices.lane_edits(data,worker)
    timings["lanes"] = network.elapsed(t)
    t = time.perf_counter()
    for attempt in (["ranked","geometry"] if edits else ["geometry"]):
        batch = edits if attempt=="ranked" else []
        try:
            solved,diagnostics = network_rejoin.repair(choices.apply_lanes(data,batch),kit)
            trial = dict(data,junctions=solved)
            _check_junctions(original,trial,kit)
            data = trial
            log.update(junctions=diagnostics,lanes=batch)
            break
        except ValueError as exc:
            log["rejected"].append(dict(stage=attempt,reason=str(exc)))
    else:
        # Reject the entire geometry transaction, including any associated
        # height changes. A support trial can still use the previous network.
        data = _working(original)
        log = dict(rejected=log["rejected"],lanes=[],moved_stations=0)
        _check_junctions(original,data,kit)
    timings["rejoin"] = network.elapsed(t)
    t = time.perf_counter()
    base_checks = deepcopy(data["checks"])
    try:
        log["support"] = network_support.repair(data,surface,worker.support)
        _check_support(base_checks,data["checks"])
        _check_clearance(base_checks,data["checks"])
    except ValueError as exc:
        log["rejected"].append(dict(stage="support",reason=str(exc)))
        data["checks"] = base_checks
        log.pop("support",None)
    timings["support"] = network.elapsed(t)
    return data,log


def accepted_decisions(data,log,decisions):
    emitted = set(map(tuple,data["junctions"]["movements"]))
    accepted = []
    for edit in log["lanes"]:
        if edit["question"] is not None and all(
                (edit["node"],edit["edge"],b) in emitted for b in edit["targets"]):
            accepted.append(edit["question"])
    unresolved = _gaps(data["checks"])
    chosen = {(p["edge"],p["s_m"]):p["method"] for p in log.get("support",{}).get("plans",[])
              if p["basis"]=="review"}
    for i,item in enumerate(decisions):
        if item["kind"]=="support" and item["choice"]!="unknown" and "support" in log:
            site = item["site"]
            key = site["edge"],site["station"]
            if key not in unresolved and chosen.get(key)==item["choice"]:
                accepted.append(i)
    return sorted(set(accepted))


def _load(root, parent):
    result = production.read(network.base(root),parent["result"])
    if (result["graph_only"] or result.get("repair") or result["input"]!=parent["input"]
            or result["name"]!=parent["name"] or not result["junctions"]["scene"]):
        raise ValueError("Use an original full network with a validated scene")
    return result


def run(root, name, target, *, limit=0, fresh=False, verify=False, rules=True, snapshot=None):
    started = time.perf_counter()
    timings = {}
    path = network.pointer(root,target)
    replay = None
    if verify:
        current = snapshot or network.read(root,target)
        saved = production.read(network.base(root),current["result"])["repair"]
        if saved["schema"]!=SCHEMA:
            raise ValueError("Unknown repair schema")
        parent = saved["parent"]
        replay = saved["decisions"]
        if parent["input"]!=current["input"]:
            raise ValueError("Wrong source for replay")
    else:
        if name==target:
            raise ValueError("Choose a separate result name")
        if path.exists() and network.read(root,target).get("repair",{}).get("base")!=name:
            raise ValueError("Choose a new name or rebuild this repair from its original parent")
        base_row = network.read(root,name)
        parent = {k:base_row[k] for k in ("name","project","input","result","terrain","source_revision")}
    original = _load(root,parent)
    inputs = production.read(network.base(root),parent["input"])
    if inputs["terrain"]!=parent["terrain"] or inputs["sources"]!=parent["source_revision"]:
        raise ValueError("Source pointer does not match input")
    studio = authoring.open_studio(Path(network.__file__).resolve().parents[2])
    if studio[4]!=original["kit"]:
        raise ValueError("Restore the source Studio kit or regenerate the original network")
    atlas = island.Island(root,inputs["terrain"])
    terrain = network.Terrain(inputs,atlas)
    timings["load"] = network.elapsed(started)
    if fresh:
        t = time.perf_counter()
        rebuilt,_ = network.assemble(root,inputs,parent["name"],original["edits"],0,{},atlas=atlas,
                                     studio=studio,replay=original["answers"])
        if source_inputs.digest(rebuilt)!=parent["result"]:
            raise ValueError("Fresh source solve diverged from the published baseline")
        del rebuilt
        timings["regenerate"] = network.elapsed(t)
    worker = choices.Review(root,original,limit,replay=replay,rules=rules)
    data,log = _recover(original,terrain.surface,studio[3],worker,timings)
    terrain.surface.cache_clear()
    if verify and len(worker.log)!=len(replay):
        raise ValueError("Not all saved questions replayed")
    accepted = accepted_decisions(data,log,worker.log)
    diff = cases.compare(original,data)
    if any(diff["after"][kind]>diff["before"][kind] for kind in cases.KINDS):
        raise ValueError("More open issues after repair")
    data.update(name=target,repair=dict(schema=SCHEMA,parent=parent,decisions=worker.log,
                                      accepted=accepted,log=log,**diff))
    if verify:
        if source_inputs.digest(data)!=current["result"]:
            raise ValueError("Repair replay differs from the saved network")
        return dict(name=target,verified=True,seconds=network.elapsed(started),calls=0)
    t = time.perf_counter()
    result = production.pin(network.base(root),data)
    summary = {k:diff[k] for k in ("before","after")}
    summary.update(base=name,parent=parent["result"],accepted=len(accepted),rejected=log["rejected"],
                   accepted_by_kind=dict(Counter(worker.log[i]["kind"] for i in accepted)),
                   accepted_by_origin=dict(Counter(worker.log[i]["origin"] for i in accepted)))
    entry = dict(parent,schema=network.SCHEMA,name=target,result=result,graph_only=False,
                 stats=network.summary(data),review=worker.info,timings=timings,repair=summary,
                 bytes=(network.base(root)/"objects"/(result+".json.gz")).stat().st_size)
    if path.exists():
        prior = network.read(root,target)
        entry["previous"] = production.pin(network.base(root),prior)
    timings["publish"] = network.elapsed(t)
    entry["seconds"] = network.elapsed(started)
    summary["new_rules"] = worker.promote(accepted)
    production.atomic(path,encode(entry).encode())
    return entry


def verify_run(root,target,snapshot=None):
    return run(root,None,target,verify=True,snapshot=snapshot)


def rollback(root,name):
    """Switch only the repaired pointer. A second rollback reverses this switch."""
    row = network.read(root,name)
    if not row.get("repair") or not row.get("previous"):
        raise ValueError("No previous repair. The original is unchanged.")
    previous = production.read(network.base(root),row["previous"])
    if previous.get("name")!=name or previous.get("repair",{}).get("base")!=row["repair"]["base"]:
        raise ValueError("Unrelated repair revision")
    verify_run(root,name,previous)
    previous["previous"] = production.pin(network.base(root),row)
    production.atomic(network.pointer(root,name),encode(previous).encode())
    return dict(name=name,result=previous["result"])

def estimate(root, target, graph):
    """Serial warm-source estimate. Replay and geographic acquisition stay separate."""
    import network_bench
    row = network.read(root,target)
    full = network.read(root,row["repair"]["base"])
    if row["repair"]["parent"]!=full["result"] or row["input"]!=full["input"]:
        raise ValueError("Estimate needs the matching original result")
    base = network_bench.estimate(root,full["name"],graph,density=[.5])
    sample = base["sample"]
    regen = row["timings"].get("regenerate",0.)
    repair = row["seconds"]-row["review"]["seconds"]-regen
    if repair<=0:
        raise ValueError("Invalid repair duration")
    area = sample["area_km2"]
    for item in base["tokyo_full"]:
        extra = repair*item["area_km2"]/area
        item["repair_seconds"] = round(extra,3)
        item["with_repair_hours"] = round((item["local_seconds"]+extra)/3600,3)
    factor = network_bench.JAPAN_ROAD_KM/sample["road_km"]
    return dict(schema="jh.network_cost.v1",result=row["result"],seconds=row["seconds"],
                repair_local_seconds=round(repair,4),fresh_baseline_seconds=regen,review=row["review"],
                before=row["repair"]["before"],after=row["repair"]["after"],
                tokyo=base["tokyo_full"],japan_graph_only=base["japan_graph_only"],
                japan_dense_proxy_hours=round((sample["full_local_seconds"]+repair)*factor/3600,2),
                assumptions=base["assumptions"]+[
                    "Repair costs scale by area in both Tokyo scenarios.",
                    "The Japan full proxy scales the dense sample by road km. It is not a national schedule.",
                    "Additional review calls, source preparation and verification are outside local time."])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store",type=Path,default=os.getenv("JH_WORLD_STORE"))
    commands = parser.add_subparsers(dest="command",required=True)
    for action in ("build","pilots","verify","rollback","cases","inspect","estimate"):
        cmd = commands.add_parser(action)
        if action!="pilots":
            cmd.add_argument("name")
        if action=="build":
            cmd.add_argument("target")
        if action=="inspect":
            cmd.add_argument("case")
        if action=="estimate":
            cmd.add_argument("graph")
        if action in ("build","pilots"):
            cmd.add_argument("--qwen",type=int,default=0,metavar="MAX_CALLS")
            cmd.add_argument("--fresh",action="store_true",help="Regenerate the baseline from pinned evidence")
            cmd.add_argument("--no-rules",action="store_true",help="Use exact answers only and skip promotion")
    args = parser.parse_args(argv)
    if not args.store:
        parser.error("Set JH_WORLD_STORE or pass --store")
    root = args.store.expanduser().resolve()
    if not root.is_dir() or root.is_relative_to(Path(__file__).resolve().parents[2]):
        parser.error("Use a private store outside the repository")
    try:
        if args.command in ("build","pilots"):
            limit = args.qwen
            if not 0<=limit<=10000:
                raise ValueError("Expected a nonnegative review budget up to 10000 calls")
            jobs = ([(name,name+"_fixed") for name in SITES] if args.command=="pilots"
                    else [(args.name,args.target)])
            with production.lock(root,"network"):
                for name,target in jobs:
                    record = run(root,name,target,limit=limit,fresh=args.fresh,rules=not args.no_rules)
                    limit -= record["review"]["calls"]
                    print(encode(record),flush=True)
        elif args.command=="verify":
            print(encode(verify_run(root,args.name)))
        elif args.command=="rollback":
            with production.lock(root,"network"):
                print(encode(rollback(root,args.name)))
        elif args.command=="estimate":
            print(encode(estimate(root,args.name,args.graph)))
        else:
            rec = network.read(root,args.name)
            if rec["graph_only"]:
                raise ValueError("Use a full network for diagnostics")
            data = production.read(network.base(root),rec["result"])
            if args.command=="cases":
                print(encode(dict(result=rec["result"],summary=cases.measures(data),cases=cases.group(data))))
            else:
                print(encode(cases.inspect(data,args.case)))
    except production.ERRORS + (KeyError,TypeError) as exc:
        parser.error(str(exc))


if __name__=="__main__":
    main()
