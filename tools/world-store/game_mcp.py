# SPDX-License-Identifier: GPL-3.0-only
"""Scope changes to one transport neighborhood and commit only to a private trial."""

from base64 import b64encode
import struct
import zlib

import game_impact as impact
import game_site
import network_cases
import network_evidence
import review_worker
from world_store import encode


def comparison(first,second):
    """Join two diagrams from the local RGB renderer, which emits one unfiltered IDAT."""
    def chunk(tag,raw):
        return struct.pack(">I",len(raw))+tag+raw+struct.pack(">I",zlib.crc32(tag+raw))
    width,height = struct.unpack(">II",first[16:24])
    if first[16:29]!=second[16:29] or first[37:41]!=b"IDAT" or second[37:41]!=b"IDAT":
        raise ValueError("Mismatched internal views")
    stride = width*3+1
    a,b = [zlib.decompress(src[41:41+int.from_bytes(src[33:37],"big")]) for src in (first,second)]
    rows = b"".join(a[i:i+stride]+b[i+1:i+stride] for i in range(0,height*stride,stride))
    return (first[:8]+chunk(b"IHDR",struct.pack(">I",width*2)+first[20:29])+
            chunk(b"IDAT",zlib.compress(rows,3))+chunk(b"IEND",b""))


class Trial:
    def __init__(self,world,rows,edits):
        self.world,self.rows,self.edits = world,rows,edits
        self.before = world.data
        self.staged = None
        self.orders = {}

    def open(self):
        rows = impact.ledger(self.rows,self.before,self.edits)
        self.orders = {s.job:s for s in game_site.sites(self.before,rows)}
        return self.orders

    def snapshot(self,site,tool="get_3d_view",args=None,*,data=None):
        view = network_evidence.Evidence(self.world.root,data or self.before)
        return view.call(site.group,tool,dict(item=site.index,**(args or {})))

    def compare(self,site,**args):
        if not self.staged or self.staged[0]!=site.job:
            raise ValueError("Run a successful trial first")
        return comparison(self.snapshot(site,**args),self.snapshot(site,data=self.staged[1],**args))

    def validate(self,site,settings):
        self.staged = None
        scope = {r["id"] for r in site.rows}
        proposal,changes = game_site.solve(self.before,self.world.surface,self.world.kit,
                                            site.rows,site,settings)
        if not changes:
            raise ValueError("No new valid geometry with these parameters")
        proposal = game_site.validate(self.before,proposal,self.world.kit)
        for edit in changes:
            edit["actor"] = "qwen"
        remaining = impact.ledger(self.rows,proposal,self.edits+changes)
        repaired = [r for r in remaining if r["id"] in scope and r["action"]=="repaired"]
        if not repaired:
            raise ValueError("The requested site still fails its checks")
        self.staged = (site.job,proposal,changes)
        return dict(repaired=len(repaired),left=len(scope)-len(repaired),
                    restored_turns=sum(r["kind"]=="turn" for r in repaired),forbidden=proposal["audit"]["forbidden"],
                    methods=sorted({e["op"] for e in changes}))

    def commit(self,site):
        if not self.staged or self.staged[0]!=site.job:
            raise ValueError("Validate the current site first")
        self.before = self.staged[1]
        self.edits.extend(self.staged[2])
        self.staged = None
        self.orders = {}


class Session(review_worker.Session):
    """An MCP client can inspect and stage an entire site. Publication stays in the CLI."""

    server_name = "jh-play-site"

    def __init__(self,trial,photos=False):
        super().__init__(trial.world.root,None,photos)
        self.trial = trial
        self.sites = trial.open()
        spec = {"site":{"type":"string"}}
        tool = review_worker.tool
        self.tools = [
            tool("list_sites","List work orders on this game layer.",{}),
            tool("get_site","Get all affected approaches, evidence and adjustment limits.",spec,["site"]),
            tool("trial_site","Solve the coordinated profile and junction proposal on a private copy.",
                 dict(spec,settings={"type":"object"}),["site","settings"]),
            tool("view_trial","Compare the original on the left and the trial on the right.",spec,["site"]),
            tool("accept_trial","Keep the validated proposal in this session and export its recipe.",
                 spec,["site"])]
        for e in network_evidence.TOOLS:
            s = e["inputSchema"]
            props = {k:v for k,v in s["properties"].items() if k!="item"}
            self.tools.append(dict(e,inputSchema=dict(s,properties=dict(props,**spec,
                observation={"type":"integer","minimum":0}),required=["site",*s.get("required",[])])))

    def handle(self,name,args):
        if not isinstance(args,dict):
            raise ValueError("Expected an object")
        if name=="list_sites" and not args:
            return [dict(site=k,count=len(s.rows)) for k,s in self.sites.items()]
        params = dict(args)
        key = params.pop("site",None)
        site = self.sites.get(key)
        if not site:
            raise ValueError("Select a pending site")
        if name=="get_site" and not params:
            return dict(site.brief(),ranges=game_site.ranges(site))
        if name=="trial_site" and set(params)=={"settings"}:
            result = self.trial.validate(site,params["settings"])
            self.recipe = dict(site=key,settings=params["settings"])
            return result
        if name=="view_trial" and not params:
            return self.trial.compare(site)
        if name=="accept_trial" and not params:
            self.trial.commit(site)
            self.sites = self.trial.open()
            return dict(staged=True,recipe=self.recipe)
        if name in ("get_street_photos","get_aerial_image") and (
                not self.image or self.trial.before["name"].startswith("game_")):
            return dict(status="unavailable")
        i = params.pop("observation",0)
        if type(i) is not int or not 0<=i<len(site.rows) or "item" in params:
            raise ValueError("Unknown site observation")
        row = site.rows[i]
        cases = network_cases.group(self.trial.before)
        group = next(g for g in cases if g["id"]==row["case"])
        return network_evidence.Evidence(self.root,self.trial.before).call(group,name,
            dict(params,item=group["items"].index(row["source"])))

    def call(self,name,args):
        try:
            result = self.handle(name,args)
        except (TypeError,ValueError,OverflowError) as exc:
            return dict(isError=True,content=[dict(type="text",text=str(exc)[:180])])
        if isinstance(result,bytes):
            mime = "image/png" if result.startswith(b"\x89PNG") else "image/jpeg"
            return dict(content=[dict(type="image",mimeType=mime,data=b64encode(result).decode("ascii"))])
        return dict(content=[dict(type="text",text=encode(result))])
