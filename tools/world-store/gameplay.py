#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Reassess a pinned transport run for the passenger car game. No dispatch mutations."""

import argparse
from contextlib import nullcontext
from hashlib import sha256
import os
from pathlib import Path
import sys
import time

import game_impact as impact
import game_mcp
import game_review
import game_site
import network
import network_cases
import network_evidence
import production
import reconstruction
import review_worker
from world_store import encode


PILOTS = tuple(s.removesuffix("_fixed")+"_deep" for s in reconstruction.PILOTS)
SCHEMA = "jh.driving_review.v1"


def target(name):
    return name.removesuffix("_deep")+"_play"


def prepare(root,record,original):
    assignment = game_site.owners(root,record,original)
    rows = impact.inventory(original,assignment)
    if len(rows)!=network_cases.measures(original)["total"]:
        raise ValueError("Unaccounted observation")
    return rows


def automatic(world,rows,advice):
    adjusted,bank = game_site.fit_banks(world.original,world.surface,rows.values(),advice)
    data,changes = game_site.solve(adjusted,world.surface,world.kit,list(rows.values()))
    edits = bank+changes
    world.data = game_site.validate(world.original,data,world.kit)
    impact.ledger(rows,world.data,edits)
    return game_mcp.Trial(world,rows,edits)


def audit_sample(trial,review):
    """Show one automatic change and one waiver per run to the independent reviewer."""
    before = trial.world.original
    groups = {g["id"]:g for g in network_cases.group(before)}
    rows = impact.ledger(trial.rows,trial.before,trial.edits)
    for action in ("repaired","accept"):
        example = next((r for r in rows if r["action"]==action),None)
        if not example:
            continue
        site = game_site.Site(example["job"],[example],groups)
        image = game_mcp.comparison(trial.snapshot(site,data=before),trial.snapshot(site))
        info = dict(site.brief(),action=action,rule=example["reason"],method=example.get("method"),
                    validation=dict(forbidden=trial.before["audit"]["forbidden"]))
        try:
            result = review.ask(game_review.INSPECT,info,image)
        except game_review.Offline:
            return
        review.records.append(dict(sample=example["id"],action=action,
             outcome="keep" if result.get("decision")=="keep" else "inspect"))


def result(world,rows,trial,plan):
    data,supports = game_site.supports(trial.before,world.surface)
    ledger = impact.ledger(rows,data,trial.edits)
    after = network_cases.measures(data)
    supplemental = impact.secondary(world.original)
    after_extra = impact.secondary(data)
    for r in ledger:
        if r["job"] in plan["advice"] and r["impact"]=="uncertain":
            r["check"] = plan["advice"][r["job"]]["check"]
    rec = dict(schema=SCHEMA,policy=impact.VERSION,parent=plan["parent"],plan=plan,
        observations=ledger,summary=impact.summary(ledger),edits=trial.edits,supports=supports,
        secondary=supplemental,after_secondary=after_extra,after=after,
        pending=list(game_site.by_job(ledger)))
    data = dict(data,name=target(world.row["name"]),gameplay=rec)
    # The original membership, repair and diagnosis remain in the parent, not in this overlay.
    data.pop("reconstruction",None)
    data.pop("repair",None)
    return data


def source(row):
    return {k:row[k] for k in ("name","result","input","source_revision","terrain","project")}


def pending(root,record):
    """List only the unresolved sites in this overlay. The original queue stays available."""
    layer = production.read(network.base(root),record["result"])["gameplay"]
    jobs = game_site.by_job(layer["observations"])
    if list(jobs)!=layer["pending"]:
        raise ValueError("Unexpected pending site list")
    return dict(name=record["name"],result=record["result"],sites=[
        dict(id=key,count=len(rows),point=rows[0]["point"],
             causes=sorted({r["rule"] for r in rows}),observations=[r["id"] for r in rows])
        for key,rows in jobs.items()])


def replay(root,record,*,mcp=False,photos=False):
    start = time.monotonic()
    saved = production.read(network.base(root),record["result"])["gameplay"]
    plan,base = saved["plan"],saved["parent"]
    if (saved["schema"]!=SCHEMA or saved["policy"]!=impact.VERSION or
        record["name"]!=target(base["name"]) or plan["parent"]!=base or base["input"]!=record["input"]):
        raise ValueError("Inconsistent driving revision")
    world = reconstruction.World(root,base)
    try:
        rows = prepare(root,base,world.original)
        trial = automatic(world,rows,plan["advice"])
        for p in plan["sites"]:
            site = trial.open()[p["site"]]
            trial.validate(site,p["settings"])
            trial.commit(site)
        data = result(world,rows,trial,plan)
        if sha256(encode(data).encode()).hexdigest()!=record["result"]:
            raise ValueError("Offline game revision differs")
        if mcp:
            review_worker.serve(game_mcp.Session(trial,photos),sys.stdin.buffer,sys.stdout.buffer)
            return
        return dict(name=record["name"],verified=True,calls=0,seconds=round(time.monotonic()-start,3))
    finally:
        world.close()


def _write(root,parent,data,seconds,review):
    base = network.base(root)
    pin = production.pin(base,data)
    entry = data["gameplay"]
    meta = dict(name=data["name"],schema=network.SCHEMA,result=pin,stats=network.summary(data),
        graph_only=False,seconds=seconds,bytes=(base/"objects"/(pin+".json.gz")).stat().st_size,
        gameplay=dict(parent=parent["result"],base=parent["name"],version=impact.VERSION,
                      summary=entry["summary"],calls=review.stats["calls"],reviews=review.records),
        **{k:parent[k] for k in ("project","input","source_revision","terrain")})
    path = network.pointer(root,data["name"])
    with production.lock(root,"network"):
        if source(network.read(root,parent["name"]))!=source(parent):
            raise ValueError("Source changed during game review")
        if path.exists() and network.read(root,data["name"]).get("gameplay",{}).get("base")!=parent["name"]:
            raise ValueError("Unrelated game run")
        # Retain the previous immutable pointer for audit and rollback.
        if path.exists():
            previous = network.read(root,data["name"])
            production.atomic(base/"play"/"history"/(previous["result"]+".json"),encode(previous).encode())
        production.atomic(path,encode(meta).encode())
    return meta


def run(root,name,*,calls=0,max_sites=0,attempts=2,photos=False,sample=False,mcp=False):
    start = time.monotonic()
    parent = network.read(root,name)
    if mcp and parent.get("gameplay"):
        return replay(root,parent,mcp=True,photos=photos)
    if parent["graph_only"] or "gameplay" in parent:
        raise ValueError("Use a full network or deep reconstruction as input")
    world = reconstruction.World(root,parent)
    try:
        rows = prepare(root,parent,world.original)
        review = game_review.Reviewer(root,calls,photos=photos)
        plan = dict(parent=source(parent),sites=[],advice={})
        if calls:
            view = network_evidence.Evidence(root,world.original)
            for site in game_site.sites(world.original,rows.values(),("inspect",)):
                try:
                    hints = game_site.survey_hint(site.rows,world.engine)
                    suggestion = review.triage(site,view,hints)
                except game_review.Offline:
                    review.stats["interrupted"] += 1
                    break
                review.records.append(dict(site=site.job,outcome=suggestion["check"]))
                plan["advice"][site.job] = {k:suggestion[k] for k in ("check","radius_m")}
        trial = automatic(world,rows,plan["advice"])
        if mcp:
            review_worker.serve(game_mcp.Session(trial,photos),sys.stdin.buffer,sys.stdout.buffer)
            return
        if calls and not review.stats["interrupted"]:
            plan["sites"] = review.improve(trial,max_sites,attempts)
            if sample:
                audit_sample(trial,review)
        data = result(world,rows,trial,plan)
        seconds = round(time.monotonic()-start,4)
        meta = _write(root,parent,data,seconds,review)
        rec = data["gameplay"]
        return dict(name=name,output=data["name"],result=meta["result"],seconds=round(time.monotonic()-start,4),
                    build_seconds=parent["seconds"],road_km=parent["stats"]["road_km"],
                    area_km2=parent["stats"]["area_km2"],calls=review.stats["calls"],
                    inference_ms=review.stats["inference_ms"],review=dict(review.stats),
                    pending_jobs=rec["pending"],profile_warnings=rec["after"]["profile_edges"],
                    turn_relations=rec["after"]["unresolved_rules"],post_risks=len(rec["supports"]["remaining"]),
                    **rec["summary"])
    finally:
        world.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("run","verify","status","pending","mcp"))
    parser.add_argument("name",help="Network name, pilots or regions")
    parser.add_argument("--store",type=Path,default=os.getenv("JH_WORLD_STORE"))
    parser.add_argument("--calls",type=int,default=0,help="Maximum live Qwen requests per area")
    parser.add_argument("--max-sites",type=int,default=0,help="Limit additional site retries per area (0 means all)")
    parser.add_argument("--attempts",type=int,default=2)
    parser.add_argument("--photos",action="store_true")
    parser.add_argument("--sample",action="store_true")
    args = parser.parse_args(argv)
    if not args.store or not 0<=args.calls<=10000 or args.max_sites<0 or not 1<=args.attempts<=6:
        parser.error("Use a private store, 0–10000 calls and 1–6 attempts")
    root = args.store.expanduser().resolve()
    if not root.is_dir() or root.is_relative_to(Path(__file__).resolve().parents[2]):
        parser.error("Use a private store outside the repository")
    if args.action=="mcp" and (args.name in ("pilots","regions") or args.calls):
        parser.error("Select a single network and no live worker")
    names = PILOTS if args.name=="pilots" else (args.name,)
    if args.name=="regions":
        import game_regions
        names = tuple(game_regions.SITES)
    for name in names:
        if args.action in ("verify","status","pending"):
            row = network.read(root,name if name.endswith("_play") else target(name))
            value = {"verify":replay,"pending":pending,"status":lambda _,r:r["gameplay"]}[args.action](root,row)
        else:
            with production.lock(root,"inference") if args.calls else nullcontext():
                value = run(root,name,calls=args.calls,max_sites=args.max_sites,attempts=args.attempts,
                            photos=args.photos,sample=args.sample,mcp=args.action=="mcp")
        if value is not None:
            print(encode(value),flush=True)


if __name__=="__main__":
    main()
