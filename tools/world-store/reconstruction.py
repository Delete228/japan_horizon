# SPDX-License-Identifier: GPL-3.0-only
"""Pinned network work orders and a replayable journal of accepted local patches."""

from collections import Counter
from copy import copy
import math
from pathlib import Path
import time

import authoring
import island
import network
import network_cases
import network_graph
import network_repair
import production
import source_inputs
from world_store import encode


SCHEMA = "jh.world_patch.v1"
PILOTS = tuple(name+"_fixed" for name in network_repair.SITES)


def tasks(revision, groups):
    """Keep a bounded neighborhood around each seed. Never form a city-wide chain."""
    pending = {g["id"]:g for g in groups}
    for case in groups:
        if case["id"] not in pending:
            continue
        seed = pending.pop(case["id"])
        edges = set(seed["edges"])
        cluster = [seed]
        near = sorted((math.dist(seed["point"],g["point"]),k) for k,g in pending.items())
        for distance,k in near:
            if distance > 75 or len(cluster) >= 6:
                break
            if distance <= 30 or edges.intersection(pending[k]["edges"]):
                item = pending.pop(k)
                cluster.append(item)
                edges.update(item["edges"])
        ids = [c["id"] for c in cluster]
        count = sum(len(c["items"]) for c in cluster)
        yield dict(id=network_graph.key("job",SCHEMA,revision,ids),kind=seed["kind"],
                   priority=(100 if seed["kind"]=="turn" else 0)+count*2+len(edges),
                   cases=ids,point=seed["point"],observations=count,
                   causes=dict(sum((Counter(c["causes"]) for c in cluster),Counter())))


def parent(root, run):
    row = network.read(root,run)
    if not row.get("repair") or row.get("reconstruction") or row.get("graph_only"):
        raise ValueError("Use a full stage 9.19 repaired run as the parent")
    return row


def prepare(root, run, queue):
    row = parent(root,run)
    original = production.read(network.base(root),row["result"])
    work = list(tasks(row["result"],network_cases.group(original)))
    count = queue.seed(run,row["result"],work)
    return dict(run=run,jobs=len(work),created=count,observations=sum(t["observations"] for t in work))


def progress(rows):
    return dict(jobs=len(rows),states=dict(Counter(r["state"] for r in rows)),
                patches=sum(e.get("event")=="accepted" for r in rows for e in r["history"]),
                calls=sum(e.get("event")=="inference" for r in rows for e in r["history"]))


def accepted(rows):
    edits = [e["edit"] for r in rows for e in r["history"] if e.get("event")=="accepted"]
    edits.sort(key=lambda e:e["seq"])
    if any(e["seq"]!=i for i,e in enumerate(edits)):
        raise ValueError("Missing or duplicate approved patch")
    return edits


class World:
    """Replay edits from disk on demand. No worker publishes a stale preview."""

    def __init__(self,root,record):
        import network_patch
        self.root = root
        self.row = record
        self.rev = record["result"]
        self.original = production.read(network.base(root),self.rev)
        inputs = production.read(network.base(root),record["input"])
        studio = authoring.open_studio(Path(network.__file__).resolve().parents[2])
        if (self.original["kit"]!=studio[4] or self.original["input"]!=record["input"]
                or self.original["name"]!=record["name"] or inputs["terrain"]!=record["terrain"]
                or inputs["sources"]!=record["source_revision"]):
            raise ValueError("Pinned scene, kit or source mismatch")
        terrain = network.Terrain(inputs,island.Island(root,inputs["terrain"]))
        self.engine_type = network_patch.Engine
        self.surface, self.kit = terrain.surface,studio[3]
        self.edits = []
        self.install(self.original)
        self.jobs = {t["id"]:t for t in tasks(self.rev,self.groups.values())}

    def install(self,data):
        self.data = data
        self.groups = {g["id"]:g for g in network_cases.group(data)}
        self.engine = self.engine_type(data,self.surface,self.kit)
        self.evidence = None

    def warm(self,queue):
        """Load the last checked prefix for an interactive worker only."""
        target = self.row["name"].removesuffix("_fixed")+"_deep"
        if not network.pointer(self.root,target).exists():
            return
        latest = network.read(self.root,target)
        info = latest.get("reconstruction",{})
        if info.get("parent")!=self.rev or not info["patches"]:
            return
        edits = accepted(queue.list(run=self.row["name"],revision=self.rev))
        cached = production.read(network.base(self.root),latest["result"])
        rec = cached.pop("reconstruction")
        if (rec["schema"]==SCHEMA and rec["parent"]["result"]==self.rev
                and rec["edits"]==edits[:len(rec["edits"])] and cached["kit"]==self.original["kit"]):
            cached["name"] = self.row["name"]
            self.install(cached)
            self.edits = rec["edits"]

    def close(self):
        self.surface.cache_clear()

    def trial(self,case_id,patch):
        case = self.groups.get(case_id)
        if not case or not isinstance(patch,dict) or len(encode(patch))>4096:
            raise ValueError("Expected a bounded edit for an open case")
        updated,detail = self.engine.trial(case,patch)
        # A count reduction alone could conceal a new gap on a neighboring deck.
        current = {c["id"]:c["items"] for c in network_cases.group(updated)}
        for k,items in current.items():
            if k not in self.groups or any(i not in self.groups[k]["items"] for i in items):
                raise ValueError("Edit created another open observation")
        if len(current.get(case_id,[]))>=len(case["items"]):
            raise ValueError("No improvement at the requested site")
        return updated,detail

    def sync(self,edits):
        if self.edits!=edits[:len(self.edits)]:
            raise ValueError("Accepted history changed. Reopen the network.")
        for edit in edits[len(self.edits):]:
            if (edit["seq"]!=len(self.edits) or edit["schema"]!=SCHEMA
                    or edit["case"] not in self.jobs[edit["task"]]["cases"]):
                raise ValueError("Edit outside the pinned assignment")
            updated,detail = self.trial(edit["case"],edit["patch"])
            if encode(detail)!=encode(edit["result"]):
                raise ValueError("Patch outcome changed on replay")
            self.install(updated)
            self.edits.append(edit)

    def evidence_call(self,case_id,name,args):
        import network_evidence
        if not self.evidence:
            self.evidence = network_evidence.Evidence(self.root,self.data)
        return self.evidence.call(self.groups[case_id],name,args)

    def result(self,target):
        base, data = self.original,dict(self.data)
        # The fit checker appends diagnostics. Do not let a trial mutate pinned edges.
        data["edges"] = [dict(e,issues=e["issues"][:]) for e in data["edges"]]
        network_repair._check_profiles(base,data,connected=True)
        network_repair._check_support(base["checks"],data["checks"])
        network_repair._check_clearance(base["checks"],data["checks"])
        network_repair._check_junctions(base,data,self.kit)
        diff = network_cases.compare(base,data)
        data.update(name=target,reconstruction=dict(schema=SCHEMA,edits=self.edits,
                    parent={k:self.row[k] for k in ("name","result","input","source_revision","terrain","project")},
                    **diff))
        return data


def snapshot(root,run,queue,verify=False):
    started = time.perf_counter()
    if verify:
        record = network.read(root,run)
        saved = production.read(network.base(root),record["result"])["reconstruction"]
        if saved["schema"]!=SCHEMA or saved["parent"]["input"]!=record["input"]:
            raise ValueError("Inconsistent reconstruction")
        target, base_row, edits = run,saved["parent"],saved["edits"]
    else:
        base_row = parent(root,run)
        target = run.removesuffix("_fixed")+"_deep"
        dest = network.pointer(root,target)
        if dest.exists() and network.read(root,target).get("reconstruction",{}).get("base")!=run:
            raise ValueError("Unrelated target run")
        rows = queue.list(run=run,revision=base_row["result"])
        edits = accepted(rows)
    world = World(root,base_row)
    try:
        if not verify and {r["id"] for r in rows}!=set(world.jobs):
            raise ValueError("Seed all work orders first")
        world.sync(edits)
        data = world.result(target)
        if verify:
            if source_inputs.digest(data)!=record["result"]:
                raise ValueError("Reconstruction replay differs")
            return dict(name=run,verified=True,seconds=network.elapsed(started),calls=0)
        result = production.pin(network.base(root),data)
        rec = data["reconstruction"]
        meter = progress(rows)
        summary = dict(parent=base_row["result"],base=run,before=rec["before"],after=rec["after"],**meter)
        new = dict(name=target,result=result,schema=network.SCHEMA,graph_only=False,stats=network.summary(data),
                   reconstruction=summary,seconds=network.elapsed(started),
                   bytes=(network.base(root)/"objects"/(result+".json.gz")).stat().st_size,
                   **{k:base_row[k] for k in ("project","input","terrain","source_revision")})
        # Keep the writer lock short. A large replay can run while other
        # tasks are being inspected. Never overwrite a newer journal.
        with production.lock(root,"network"):
            if (parent(root,run)["result"]!=base_row["result"] or
                    accepted(queue.list(run=run,revision=base_row["result"]))!=edits):
                raise ValueError("New edits arrived. Repeat publication from the current journal.")
            if dest.exists() and network.read(root,target).get("reconstruction",{}).get("base")!=run:
                raise ValueError("Unrelated target run")
            production.atomic(dest,encode(new).encode())
        return dict(name=target,seconds=new["seconds"],**summary)
    finally:
        world.close()


class Assignment:
    """Hold one private capability. Clients can address local case numbers only."""

    def __init__(self,world,queue,claim):
        self.world,self.queue,self.row = world,queue,claim
        self.id,self.token = claim["id"],claim["token"]
        if (claim["revision"]!=world.rev or claim["run"]!=world.row["name"]
                or claim["payload"]!=world.jobs[self.id]):
            raise ValueError("Wrong assignment revision")
        self.ids = claim["payload"]["cases"]
        self.refresh()

    def refresh(self):
        self.queue.renew(self.id,self.token)
        if parent(self.world.root,self.row["run"])["result"]!=self.world.rev:
            raise ValueError("Parent changed. Seed a new generation.")
        self.world.sync(accepted(self.queue.list(run=self.row["run"],revision=self.world.rev)))

    def note(self,event,**fields):
        self.queue.note(self.id,self.token,dict(event=event,**fields))

    def open_cases(self):
        return {i:self.world.groups[c] for i,c in enumerate(self.ids) if c in self.world.groups}

    def brief(self):
        current = self.open_cases()
        anchor = self.row["payload"]["point"]
        return dict(goal="Restore this transport node and preserve every neighboring route.",
                    cases=[dict(case=i,kind=c["kind"],east_north_m=[round(a-b,1) for a,b in zip(c["point"],anchor)],
                                observations=len(c["items"]),causes=c["causes"]) for i,c in current.items()])

    def case_id(self,index):
        if type(index) is not int or index not in self.open_cases():
            raise ValueError("Select an open local case number")
        return self.ids[index]

    def submit(self,index,patch,reason):
        return self.batch([dict(case=index,patch=patch,reason=reason)],commit=True)[0]

    def batch(self,changes,*,commit):
        """Stage an ordered site edit on a private branch. Publish every step or none."""
        if type(changes) is not list or not 1<=len(changes)<=12:
            raise ValueError("Give one to twelve scoped edits")
        for item in changes:
            if not isinstance(item,dict) or set(item)!={"case","patch","reason"}:
                raise ValueError("Each entry needs a case number, patch and reason")
            if not isinstance(item["reason"],str) or not 1<=len(item["reason"].strip())<=320:
                raise ValueError("Include a short reason")
        current = self.world
        before = [current.groups[self.case_id(item["case"])] for item in changes]
        self.refresh()
        if before!=[current.groups[self.case_id(item["case"])] for item in changes]:
            raise ValueError("Case changed. Inspect the remaining items again.")
        trial = copy(current)
        trial.edits = list(current.edits)
        events = []
        for item in changes:
            case_id = self.ids[item["case"]]
            data,detail = trial.trial(case_id,item["patch"])
            edit = dict(schema=SCHEMA,seq=len(trial.edits),case=case_id,task=self.id,
                        actor=self.row["lane"],patch=item["patch"],reason=item["reason"],result=detail)
            events.append(dict(event="accepted",edit=edit))
            trial.install(data)
            trial.edits.append(edit)
        if commit:
            with production.lock(current.root,"network"):
                # Geometry can take several seconds to compile. No lock is held
                # during the trial, so reject rather than applying stale output.
                previous = len(current.edits)
                self.refresh()
                if len(current.edits)!=previous:
                    raise ValueError("Network changed during validation. Recheck current evidence.")
                self.queue.note_many(self.id,self.token,events)
                current.install(trial.data)
                current.edits = trial.edits
        return [e["edit"]["result"] for e in events]

    def finish(self,reason):
        with production.lock(self.world.root,"network"):
            self.refresh()
            count = sum(len(g["items"]) for g in self.open_cases().values())
            state = ("codex" if self.row["lane"]=="qwen" else "blocked") if count else "solved"
            self.queue.finish(self.id,self.token,state,dict(event="handoff" if count else "complete",
                              remaining=count,reason=reason[:400]))
        return dict(state=state,remaining=count)

def report(root,run):
    """Audit one queue against its latest publication. Do not claim work."""
    from network_dispatch import Queue
    row = parent(root,run)
    rows = Queue.snapshot(root,run,row["result"])
    events = [e for job in rows for e in job["history"]]
    calls = [e for e in events if e["event"]=="inference"]
    edits = accepted(rows)
    operations = Counter()
    cleared = Counter()
    for edit in edits:
        kind = edit["result"]["op"]
        operations[kind] += 1
        cleared[kind] += edit["result"]["cleared"]
    target = run.removesuffix("_fixed")+"_deep"
    publication = None
    if network.pointer(root,target).exists():
        latest = network.read(root,target)
        rec = latest.get("reconstruction",{})
        if rec.get("parent")==row["result"]:
            publication = dict(name=target,result=latest["result"],before=rec["before"],after=rec["after"],
                               seconds=latest["seconds"],pending=len(edits)-rec["patches"])
    return dict(run=run,revision=row["result"],**progress(rows),publication=publication,
                proposals=dict(operations),cleared=dict(cleared),
                tokens=sum(c["tokens"] for c in calls),inference_seconds=round(sum(c["seconds"] for c in calls),3),
                tools=dict(Counter(e["name"] for e in events if e["event"]=="tool")),
                reused=sum(e["event"]=="reused" for e in events),
                rejections=dict(Counter(e["error"] for e in events if e["event"]=="rejected")),
                handoffs_with_progress=sum(r["state"]=="codex" and any(e["event"]=="accepted"
                                           for e in r["history"]) for r in rows))
