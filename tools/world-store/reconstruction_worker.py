# SPDX-License-Identifier: GPL-3.0-only
"""Serial OpenCode adapter for the reconstruction tools. The server never starts Codex."""

from collections import Counter
from hashlib import sha256
import json
import time

import opencode_review
import production
import reconstruction as core
import reconstruction_mcp as tools
from world_store import encode


SYSTEM = """Restore one part of a Japanese road or railway junction in an offline driving game.
Propose your own numerical edit with a short engineering reason. Distances are in meters.
Honor the local limits and keep every measured height, route, restriction and safe clearance.
Unknown heights must remain labeled estimates. The program validates the entire affected area.
Return one plain JSON object only. Use {"patch":{"op":"..."},"reason":"..."} with the required
fields inside patch. Replace "number" with actual numeric values. Derive numbers from the available space.
For supports, free_probes_m are feasible rows including offsets. Return gap and posts as in the required fields.
Use the given gap index and include the entire list of feasible rows when appropriate. For a dry terrain hole try a 16 m radius if necessary.
If extra evidence is needed return {"tool":"get_cross_section","arguments":{}} to request a local
observation. Available observations: get_area, get_object, get_neighbors, get_elevation_profile,
get_cross_section, get_map_image, get_3d_view, get_source_evidence. For geometry on a named
edge use {"edge":"e0"}. You can request validate_patch or preview_patch with {"patch":{...}}.
Otherwise return {"unknown":"short reason"}. No code, coordinates outside the given frame or prose."""


ESCALATION = """Inspect a failed road network reconstruction for a Japanese driving game. These cases have
no safe automatic edit or need additional evidence. Give one concise concrete reconstruction proposal
for the next agent to test, in English. Identify what evidence to check first. Use the supplied
local measurements. Never claim invented measurements or approval. Return JSON only:
{"reason":"site-specific checks and proposed geometry in 45 words or fewer"}."""


def _format(patch):
    if isinstance(patch,list):
        return [_format(x) for x in patch]
    if isinstance(patch,dict):
        return {k:v if k in ("op","gap") else _format(v) for k,v in patch.items()}
    return "number" if type(patch) in (int,float) else patch


def parse(text):
    raw = text.strip()
    if raw.startswith("```") and raw.endswith("```"):
        raw = raw[3:-3].removeprefix("json").strip()
    if len(raw)>4096:
        raise ValueError("Reply too long")
    try:
        reply = json.loads(raw)
        encode(reply)
    except (ValueError,RecursionError,OverflowError):
        raise ValueError("Expected one finite JSON object") from None
    if isinstance(reply,dict):
        if (set(reply)=={"patch","reason"} and isinstance(reply["patch"],dict)
                and isinstance(reply["reason"],str) and 0<len(reply["reason"].strip())<=320):
            return reply
        if (set(reply)=={"tool","arguments"} and isinstance(reply["tool"],str)
                and isinstance(reply["arguments"],dict)):
            return reply
        if set(reply)=={"unknown"} and isinstance(reply["unknown"],str):
            return dict(unknown=reply["unknown"][:240])
    raise ValueError('Use {"patch":{"op":"...",...},"reason":"short reason"} or {"unknown":"reason"}')


def key(obj):
    return sha256(encode(obj).encode()).hexdigest()


def family(info):
    op = info["example"]["op"]
    if op=="bed":
        return key([SYSTEM,op,info["minimum_m"],int(info["maximum_m"]//2)])
    if op=="terrain":
        return key([SYSTEM,op,info["structure"],info["radius_range_m"],info["power_range"]])
    return None


class Budget(Exception):
    """Leave the current task ready to resume when the live call budget runs out."""


class Worker:
    def __init__(self,root,limit,attempts=3,provider=None,images=False):
        self.root,self.limit,self.attempts = root,limit,attempts
        self.provider = provider
        self.model = provider.model if provider else opencode_review.settings(root)[0]
        self.images = images
        self.stats = Counter()
        self.folder = root/"network"/"v1"/"dispatch"/"experience"

    def ask(self,job,index,body,image=None,system=SYSTEM):
        if self.stats["calls"]>=self.limit:
            raise Budget()
        job.queue.renew(job.id,job.token)
        if self.provider is None:
            self.provider = opencode_review.OpenCode(self.root)
        started = time.perf_counter()
        self.stats["calls"] += 1
        try:
            reply = self.provider.post([system,encode(body)],image,structured=True)
        except (OSError,ValueError):
            job.note("transport_error",case=index)
            raise RuntimeError("Model unavailable or response interrupted. Task released for retry.") from None
        elapsed = round(time.perf_counter()-started,4)
        tokens = (reply.get("usage") or {}).get("total_tokens",0)
        self.stats.update(seconds=elapsed,tokens=tokens)
        job.note("inference",case=index,seconds=elapsed,tokens=tokens)
        text = reply["choices"][0]["message"]["content"]
        if system==ESCALATION:
            try:
                value = json.loads(text)
                if isinstance(value,dict) and isinstance(value.get("reason"),str) and value["reason"].strip():
                    return value["reason"].strip()[:500]
            except (ValueError,RecursionError):
                pass
            return "No valid handoff from the model. Review local evidence."
        return parse(text)

    def handoff(self,job):
        # A diagnostic opinion can never grant an exception to the geometric checks.
        cases = job.open_cases()
        if not cases:
            return "All observations closed by validated edits."
        facts = []
        for i,c in cases.items():
            fact = tools.local_tool(job,i,"get_area",{})
            facts.append(dict(index=i,observation=fact["observation"],edges=fact["edges"][:4]))
        return self.ask(job,next(iter(cases)),dict(task=job.brief(),geometry=facts),system=ESCALATION)


    def inherit(self,job,index,group):
        book = self.folder/"families"/(group+".json")
        if not book.is_file():
            return False
        votes = json.loads(book.read_bytes())
        options = {encode(v["patch"]) for v in votes}
        if (len(options)!=1 or len({v["edges"] for v in votes})<2
                or len({v["context"] for v in votes})<2):
            return False
        try:
            job.submit(index,votes[0]["patch"],"Local template verified again across this footprint.")
        except ValueError:
            return False
        self.stats["transferred"] += 1
        job.note("reused",case=index)
        return True

    def record(self,group,patch,case,fingerprint):
        book = self.folder/"families"/(group+".json")
        votes = json.loads(book.read_bytes()) if book.is_file() else []
        entry = dict(edges=key(case["edges"]),context=fingerprint,patch=patch)
        if entry not in votes:
            production.atomic(book,encode(votes+[entry]).encode())

    def attempt(self,job,index):
        case = job.open_cases()[index]
        info = tools.constraints(job,index)
        if not info["actionable"]:
            job.note("skipped",case=index,reason=info["instruction"])
            self.stats["no_safe_edit"] += 1
            return False
        body = dict(work=job.brief(),focus=index,constraints=dict(info,example=_format(info["example"])),
                    area=tools.local_tool(job,index,"get_area",{}))
        fingerprint = key([SYSTEM,self.model,info,case["kind"],case["causes"]])
        # Reuse a parameter template only after the same edit succeeds on
        # independent edge sets. Validation is mandatory even on an exact hit.
        group = family(info)
        dest = self.folder/(fingerprint+".json")
        if dest.is_file():
            saved = json.loads(dest.read_bytes())
            if saved.get("fingerprint")==fingerprint:
                try:
                    job.submit(index,saved["patch"],"Revalidated a saved proposal against the current geometry.")
                except ValueError:
                    job.note("cache_miss",case=index)
                else:
                    self.stats["reused"] += 1
                    job.note("reused",case=index)
                    return True
        if group and self.inherit(job,index,group):
            return True
        # Save just the last failed proposal or tool arguments. Recompute
        # observations from local data instead of recording private images.
        start, image, checkpoint = 0, None, key([fingerprint,case])
        for prior in reversed(job.row["history"]):
            if prior["event"] in ("handoff","complete"):
                break
            if prior["event"]=="checkpoint" and prior["context"]==checkpoint:
                start = prior["round"]
                if "feedback" in prior:
                    body["feedback"] = prior["feedback"]
                if "request" in prior:
                    request = prior["request"]
                    observation = tools.local_tool(job,index,request["tool"],request["arguments"])
                    if isinstance(observation,bytes):
                        image, observation = observation,"See attached diagram."
                    body["observation"] = dict(name=request["tool"],result=observation)
                break
        if self.images and image is None:
            image = tools.local_tool(job,index,"get_map_image",{})
            job.note("tool",case=index,name="get_map_image")
        for n in range(start,self.attempts):
            patch = None
            try:
                body["remaining_calls"] = self.attempts-n
                if n+1==self.attempts:
                    body["final_round"] = "Propose the edit now or return unknown."
                reply = self.ask(job,index,body,image)
                if "unknown" in reply:
                    job.note("unknown",case=index,reason=reply["unknown"])
                    self.stats["unknown"] += 1
                    return False
                if "tool" in reply:
                    name = reply["tool"]
                    if (not name.startswith("get_") and name not in ("validate_patch","preview_patch")) or len(name)>48:
                        raise ValueError("Only observation and trial tools are available")
                    job.note("tool",case=index,name=name,patch=reply["arguments"].get("patch"))
                    observation = tools.local_tool(job,index,name,reply["arguments"])
                    if isinstance(observation,bytes):
                        image = observation
                        observation = "See attached diagram."
                    body["observation"] = dict(name=name,result=observation)
                    job.note("checkpoint",context=checkpoint,round=n+1,request=reply)
                    continue
                patch = reply["patch"]
                job.submit(index,patch,reply["reason"])
            except (ValueError,TypeError,OverflowError) as exc:
                job.note("rejected",case=index,patch=patch,error=str(exc)[:220])
                self.stats["rejected"] += 1
                body["feedback"] = dict(rejected=patch,error=str(exc)[:220],
                                        remaining=self.attempts-n-1)
                job.note("checkpoint",context=checkpoint,round=n+1,feedback=body["feedback"])
                continue
            production.atomic(dest,encode(dict(fingerprint=fingerprint,**reply)).encode())
            if group:
                self.record(group,patch,case,fingerprint)
            self.stats["proposals_accepted"] += 1
            return True
        return False

    def run(self,world,queue,task_id=None,maximum=None,report=None):
        start = time.perf_counter()
        run = world.row["name"]
        handled = 0
        exhausted = False
        with production.lock(self.root,"inference"):
            while maximum is None or handled < maximum:
                row = queue.claim("qwen","opencode",run=run,revision=world.rev,task_id=task_id)
                if not row:
                    break
                finished = False
                try:
                    job = core.Assignment(world,queue,row)
                    # A budget stop is not an escalation. Resume unfinished cases
                    # without replaying failures on the same immutable work order.
                    previous = set()
                    for event in row["history"]:
                        if event["event"] in ("handoff","complete"):
                            previous.clear()
                        elif event["event"]=="attempted":
                            previous.add(event["fingerprint"])
                    for i in list(job.open_cases()):
                        # A patch may close multiple cases or just one gap of a long deck.
                        while i in job.open_cases():
                            before = key(job.open_cases()[i])
                            if before in previous:
                                break
                            if not self.attempt(job,i):
                                job.note("attempted",case=i,fingerprint=before)
                                break
                    done = job.finish(self.handoff(job))
                    finished = True
                    handled += 1
                    if report:
                        report(dict(run=run,id=job.id,**done,cumulative=dict(self.stats)))
                except Budget:
                    exhausted = True
                    break
                finally:
                    if not finished:
                        try:
                            queue.release(row["id"],row["token"])
                        except ValueError:
                            pass  # The lease expired during work. Never release the next owner's claim.
                if task_id:
                    break
        return dict(run=run,handled=handled,exhausted=exhausted,elapsed=round(time.perf_counter()-start,3),
                    stats=dict(self.stats),**core.progress(queue.list(run=run,revision=world.rev)))
