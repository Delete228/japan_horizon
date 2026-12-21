# SPDX-License-Identifier: GPL-3.0-only
"""One scoped reconstruction lease per stdio connection, with no external API."""

from base64 import b64encode

import reconstruction
import review_worker
from world_store import encode


def constraints(job,index):
    case = job.world.groups[job.case_id(index)]
    return job.world.engine.describe(case)


def local_tool(job,index,name,args,*,photos=False):
    """The model bridge and the stdio server share the same evidence boundary."""
    if not isinstance(args,dict):
        raise ValueError("Expected tool arguments")
    key = job.case_id(index)
    if name in ("get_street_photos","get_aerial_image") and not photos:
        return dict(status="unavailable",reason="Source image access disabled")
    if name=="get_constraints" and not args:
        return constraints(job,index)
    if name in ("validate_patch","preview_patch") and set(args)=={"patch"}:
        data,detail = job.world.trial(key,args["patch"])
        if name=="validate_patch":
            return detail
        import network_evidence
        return network_evidence.Evidence(job.world.root,data).call(job.world.groups[key],"get_map_image",{})
    return job.world.evidence_call(key,name,args)


def tool_list(lane):
    import network_evidence
    tool = review_worker.tool
    number = {"type":"integer","minimum":0}
    note = {"type":"string","minLength":1,"maxLength":320}
    spec = {"case":number,"patch":{"type":"object","description":"One numerical operation from get_constraints."}}
    batch = {"changes":dict(type="array",minItems=1,maxItems=12,
                items=dict(type="object",properties=dict(spec,reason=note),
                           required=["case","patch","reason"],additionalProperties=False))}
    table = [tool("list_"+lane,"Read pending "+lane+" assignments for this network.",{}),
             tool("claim_task","Take a single pending task and see prior attempts.",
                  {"id":{"type":"string"}}),
             tool("get_task","Refresh the lease and inspect open cases and feedback.",{}),
             tool("get_constraints","Get local bounds and operation format.",{"case":number},["case"]),
             tool("validate_patch","Simulate an edit without saving it.",spec,spec.keys()),
             tool("preview_patch","Render an accepted trial without saving it.",spec,spec.keys()),
             tool("submit_patch","Revalidate and journal one edit. Finish the task separately.",
                  dict(spec,reason=note),["case","patch","reason"]),
             tool("validate_batch","Check a whole ordered set on a temporary copy.",batch,["changes"]),
             tool("submit_batch","Atomically save all validated changes for this job.",batch,["changes"]),
             tool("finish_task","Close a resolved task or record why progress requires more work.",
                  {"reason":note},["reason"]),
             tool("release_task","Release the lease and keep the history.",{})]
    for row in network_evidence.TOOLS:
        sch = row["inputSchema"]
        table.append(dict(row,inputSchema=dict(sch,properties=dict(sch["properties"],case=number),
                                               required=["case",*sch.get("required",[])])))
    return table


def brief(job):
    row = job.queue.get(job.id)
    # Free text in history is untrusted. No credential or internal tool
    # context may cross from a manual session back into the provider.
    history = row["history"][-24:] if row["lane"]=="codex" else []
    return dict(job.brief(),id=job.id,history=history,
                remaining_tools="Use get_constraints, inspect evidence, validate_patch, submit_patch and finish_task.")


class Session(review_worker.Session):
    server_name = "jh-network-reconstruction"

    def __init__(self,root,queue,run,owner,photos=False,*,lane="codex"):
        super().__init__(root,queue,photos)
        self.row = reconstruction.parent(root,run)
        self.owner = owner
        if lane not in ("codex","qwen"):
            raise ValueError("Unknown reconstruction lane")
        self.lane = lane
        self.tools = tool_list(lane)
        self.world = None

    def release(self):
        job,self.current = self.current,None
        if job:
            self.queue.release(job.id,job.token)

    def close(self):
        try:
            self.release()
        except ValueError:
            pass  # An expired lease may already have another owner.
        if self.world:
            self.world.close()

    def handle(self,name,args):
        run,rev = self.row["name"],self.row["result"]
        if self.current and self.queue.get(self.current.id)["state"]!="claimed":
            self.current = None
        if name=="list_"+self.lane and not args:
            return {"tasks":[dict(id=r["id"],kind=r["kind"],priority=r["priority"],causes=r["payload"]["causes"])
                             for r in self.queue.list(run=run,state=self.lane,revision=rev)]}
        if name=="claim_task" and not self.current and not set(args)-{"id"}:
            row = self.queue.claim(self.lane,self.owner,run=run,revision=rev,task_id=args.get("id"))
            if not row:
                return dict(status="empty")
            try:
                if not self.world:
                    self.world = reconstruction.World(self.root,self.row)
                    self.world.warm(self.queue)
                self.current = reconstruction.Assignment(self.world,self.queue,row)
                return brief(self.current)
            except Exception:
                self.current = None
                self.queue.release(row["id"],row["token"])
                raise
        job = self.current
        if not job:
            raise ValueError("Claim a task first")
        if name=="release_task" and not args:
            self.release()
            return {"status":"released"}
        job.refresh()
        if name=="get_task" and not args:
            return brief(job)
        if name=="finish_task" and set(args)=={"reason"}:
            if not isinstance(args["reason"],str) or not 1<=len(args["reason"].strip())<=320:
                raise ValueError("Include a short reason")
            result = job.finish(args["reason"])
            self.current = None
            return result
        if name in ("validate_batch","submit_batch") and set(args)=={"changes"}:
            try:
                return dict(results=job.batch(args["changes"],commit=name=="submit_batch"))
            except ValueError as exc:
                job.note("rejected",error=str(exc)[:240])
                raise
        params = dict(args)
        index = params.pop("case",None)
        job.case_id(index)
        job.note("tool",name=name,case=index,patch=params.get("patch"))
        try:
            if name=="submit_patch" and set(params)=={"patch","reason"}:
                return job.submit(index,params["patch"],params["reason"])
            return local_tool(job,index,name,params,photos=self.image)
        except ValueError as exc:
            job.note("rejected",case=index,error=str(exc)[:240],patch=params.get("patch"))
            raise

    def call(self,name,args):
        if not isinstance(args,dict):
            raise ValueError("Expected tool arguments")
        try:
            result = self.handle(name,args)
        except (ValueError,OverflowError,RecursionError) as exc:
            return dict(isError=True,content=[dict(type="text",text=str(exc)[:320])])
        if isinstance(result,bytes):
            mime = "image/png" if result.startswith(b"\x89PNG") else "image/jpeg"
            return dict(content=[dict(type="image",mimeType=mime,data=b64encode(result).decode("ascii"))])
        return dict(content=[dict(type="text",text=encode(result))])
