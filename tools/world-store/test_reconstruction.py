# SPDX-License-Identifier: GPL-3.0-only
"""Scoped manual MCP claims, bounded Qwen turns, replay and conflict prevention."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import network
import network_cases
from network_dispatch import Queue
from network_patch import Engine
import production
import reconstruction as core
import reconstruction_mcp as mcp
import reconstruction_worker as worker
from test_network_cross import edge, solve
from world_store import encode


class Provider:
    model = "test/worker"

    def __init__(self,*replies):
        self.replies = iter(replies)
        self.sent = []

    def post(self,messages,image,*,structured=False):
        self.sent.append((messages,image,structured))
        reply = next(self.replies)
        if isinstance(reply,Exception):
            raise reply
        return dict(choices=[dict(message=dict(content=encode(reply)))],usage=dict(total_tokens=40))


def proposal(z=3.125):
    return dict(patch=dict(op="bed",depth_m=z),reason="Leave cover over the existing tunnel.")


class Reconstruction(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.queue = Queue(self.root)
        self.store = network.base(self.root)
        self.run = "test_fixed"
        self.record = dict(name=self.run,schema=network.SCHEMA,repair=dict(base="test"),result="a"*64)
        self.path = network.pointer(self.root,self.run)
        production.atomic(self.path,encode(self.record).encode())
        self.world = self.make()
        self.queue.seed(self.run,self.world.rev,list(self.world.jobs.values()))

    def make(self,distance=200.):
        # A synthetic two-tunnel test needs no geographic files or external service.
        data = dict(edges=[edge("private"+str(i),-12.,rail=True,structure="tunnel",layer=-1,y=distance*i)
                           for i in (0,1)], nodes=[],junctions=dict(issues=[]),audit=dict(missing=[]))
        world = core.World.__new__(core.World)
        world.root,world.row,world.rev = self.root,self.record,self.record["result"]
        world.engine_type,world.kit,world.edits = Engine,None,[]
        world.surface = lambda x,y:dict(water=True,level_m=0.)
        data["checks"] = solve(*data["edges"],surface=world.surface)
        world.original = data
        world.install(data)
        world.jobs = {t["id"]:t for t in core.tasks(world.rev,world.groups.values())}
        return world

    def claim(self,world,lane="qwen"):
        return core.Assignment(world,self.queue,self.queue.claim(lane,"fixture"))

    def test_one_owner_per_case_and_no_unbounded_chains(self):
        groups = [dict(id=str(i),point=[i*25,0],kind="support",causes=dict(gap=1),
                       items=[i],edges=["same"]) for i in range(15)]
        tasks = list(core.tasks("r",groups))
        self.assertEqual([len(t["cases"]) for t in tasks],[4,4,4,3])
        self.assertCountEqual([i for t in tasks for i in t["cases"]],[g["id"] for g in groups])
        self.assertNotEqual(tasks,list(core.tasks("new",groups)))

    def test_independent_claims_merge_against_latest_geometry(self):
        for _ in range(2):
            self.assertEqual(self.claim(self.world).finish("Need a deeper review")["state"],"codex")
        a,b = self.claim(self.world,"codex"),self.claim(self.make(),"codex")
        self.assertNotEqual(a.id,b.id)
        a.submit(0,**proposal(2.75))
        b.submit(0,**proposal())
        self.assertEqual(len(b.world.edits),2)
        self.assertEqual(a.finish("Validated")["state"],"solved")
        self.assertEqual(b.finish("Validated")["state"],"solved")
        journal = core.accepted(self.queue.list())
        restored = self.make()
        restored.sync(journal)
        self.assertEqual(encode(restored.data),encode(a.world.data))
        self.assertFalse(restored.groups)
        invalid = deepcopy(journal)
        invalid[0]["result"]["cleared"] = 1000
        with self.assertRaisesRegex(ValueError,"outcome"):
            self.make().sync(invalid)
        with self.assertRaisesRegex(ValueError,"changed"):
            restored.sync(journal[:1])

    def test_stale_parent_and_lease_cannot_submit(self):
        job = self.claim(self.world)
        production.atomic(self.path,encode(dict(self.record,result="b"*64)).encode())
        with self.assertRaisesRegex(ValueError,"Parent changed"):
            job.submit(0,**proposal())
        production.atomic(self.path,encode(self.record).encode())
        self.queue.release(job.id,job.token)
        with self.assertRaises(ValueError):
            job.submit(0,**proposal())
        self.assertFalse(core.accepted(self.queue.list()))

    def test_live_bridge_requests_a_diagram_then_corrects_a_number(self):
        model = Provider(dict(tool="get_cross_section",arguments=dict(image=True)),proposal(8.5),proposal())
        result = worker.Worker(self.root,3,provider=model).run(self.world,self.queue,maximum=1)
        self.assertEqual(result["states"],dict(solved=1,qwen=1))
        self.assertEqual(result["stats"]["rejected"],1)
        self.assertTrue(model.sent[1][1].startswith(b"\x89PNG"))
        self.assertTrue(all(structured and "private" not in str(messages) for messages,_,structured in model.sent))
        self.assertIn("feedback",json.loads(model.sent[2][0][1]))
        self.assertEqual(worker.Worker(self.root,0,provider=model).run(self.world,self.queue)["stats"]["reused"],1)
        self.assertEqual(self.path.read_bytes(),encode(self.record).encode())

    def test_outage_releases_qwen_and_budget_never_dispatches_codex(self):
        with self.assertRaisesRegex(RuntimeError,"unavailable"):
            worker.Worker(self.root,1,provider=Provider(OSError())).run(self.world,self.queue)
        self.assertEqual(len(self.queue.list(state="qwen")),2)
        model = Provider(dict(unknown="No reliable depth"),dict(reason="Check tunnel cover."))
        first = worker.Worker(self.root,1,provider=model).run(self.world,self.queue)
        self.assertTrue(first["exhausted"])
        self.assertEqual(len(self.queue.list(state="qwen")),2)
        again = worker.Worker(self.root,1,provider=model).run(self.world,self.queue,maximum=1)
        self.assertEqual(again["states"],dict(codex=1,qwen=1))
        self.assertEqual(len(model.sent),2)

    def session(self):
        session = mcp.Session(self.root,self.queue,self.run,"manual")
        session.world = self.world
        self.addCleanup(lambda: session.release() if session.current else None)
        def rpc(method,params):
            request = dict(jsonrpc="2.0",id=12,method=method,params=params)
            return session.dispatch(request)["result"]
        result = rpc("initialize",dict(protocolVersion="2025-06-18"))
        self.assertEqual(result["serverInfo"]["name"],"jh-network-reconstruction")
        session.dispatch(dict(jsonrpc="2.0",method="notifications/initialized"))
        self.assertIn("get_constraints",[t["name"] for t in rpc("tools/list",{})["tools"]])
        return session,lambda name,**args: rpc("tools/call",dict(name=name,arguments=args))

    def test_manual_mcp_lifecycle_and_trial_isolation(self):
        session,call = self.session()
        self.assertIn("empty",str(call("claim_task")))
        job = self.claim(self.world)
        job.finish("Model could not resolve.")
        raw = call("claim_task",id=job.id)
        self.assertIn("Model could not resolve",str(raw))
        self.assertNotIn(session.current.token,str(raw))
        self.assertTrue(call("validate_patch",case=-1,patch=proposal()["patch"])["isError"])
        self.assertTrue(call("submit_patch",case=0,**proposal(16))["isError"])
        self.assertIn("unavailable",str(call("get_street_photos",case=0)))
        self.assertIn("depth_m",str(call("get_constraints",case=0)))
        self.assertIn("cleared",str(call("validate_patch",case=0,patch=proposal()["patch"])))
        self.assertEqual(call("preview_patch",case=0,patch=proposal()["patch"])["content"][0]["type"],"image")
        self.assertFalse(core.accepted(self.queue.list()))
        self.assertIn("cleared",str(call("submit_patch",case=0,**proposal())))
        self.assertTrue(call("submit_patch",case=0,**proposal())["isError"])
        self.assertIn("solved",str(call("finish_task",reason="Verified")))
        self.assertFalse(self.queue.list(state="codex"))

    def test_unresolved_manual_review_stays_blocked(self):
        job = self.claim(self.world)
        job.finish("No evidence")
        session,call = self.session()
        call("claim_task")
        call("release_task")
        call("claim_task")
        self.assertIn("blocked",str(call("finish_task",reason="Survey missing")))
        self.assertEqual(self.queue.get(job.id)["state"],"blocked")
        self.assertEqual(len(self.queue.list(state="qwen")),1)

    def test_two_edits_commit_together_or_neither(self):
        world = self.make(25.)
        self.assertEqual(len(world.jobs),1)
        self.queue.seed(self.run,world.rev,list(world.jobs.values()))
        task_id, = world.jobs
        item = self.queue.claim("qwen","fixture",task_id=task_id)
        job = core.Assignment(world,self.queue,item)
        trials = [dict(case=i,**proposal(2.75)) for i in range(2)]
        invalid = [trials[0],dict(case=1,**proposal(7.))]
        with self.assertRaises(ValueError):
            job.batch(invalid,commit=True)
        self.assertFalse(world.edits)
        self.assertFalse(core.accepted(self.queue.list()))
        self.assertEqual(len(job.batch(trials,commit=False)),2)
        self.assertFalse(world.edits)
        self.assertEqual(len(job.batch(trials,commit=True)),2)
        self.assertEqual(len(core.accepted(self.queue.list())),2)
        self.assertEqual(job.finish("Done")["state"],"solved")

    def test_interleaved_submissions_cannot_commit_stale_geometry(self):
        for _ in range(2):
            self.claim(self.world).finish("Manual inspection")
        a,b = self.claim(self.world,"codex"),self.claim(self.make(),"codex")
        original = core.World.trial
        def interleave(world,case,edit):
            if world.original is a.world.original and case == a.ids[0]:
                b.submit(0,**proposal(2.75))
            return original(world,case,edit)
        with patch.object(core.World,"trial",interleave):
            with self.assertRaisesRegex(ValueError,"changed during validation"):
                a.submit(0,**proposal())
        self.assertEqual(len(core.accepted(self.queue.list())),1)
        a.submit(0,**proposal())
        self.assertEqual(len(core.accepted(self.queue.list())),2)

    def test_one_call_budgets_resume_the_last_observation_or_error(self):
        model = Provider(dict(tool="get_map_image",arguments={}),proposal(8.5),proposal())
        for _ in range(3):
            worker.Worker(self.root,1,provider=model).run(self.world,self.queue,maximum=1)
        self.assertTrue(model.sent[1][1].startswith(b"\x89PNG"))
        self.assertIn("feedback",json.loads(model.sent[2][0][1]))
        self.assertEqual(len(self.queue.list(state="solved")),1)

    def test_rule_needs_two_independent_contexts_and_agreement(self):
        w = worker.Worker(self.root,0,provider=Provider())
        group = worker.family(dict(example={"op":"bed"},minimum_m=2.,maximum_m=6.4))
        job = self.claim(self.world)
        patch = proposal()["patch"]
        w.record(group,patch,dict(edges=["a"]),"one")
        w.record(group,patch,dict(edges=["b"]),"one")
        self.assertFalse(w.inherit(job,0,group))
        w.record(group,patch,dict(edges=["b"]),"two")
        self.assertTrue(w.inherit(job,0,group))
        job.finish("Done")
        w.record(group,proposal(2.7)["patch"],dict(edges=["c"]),"three")
        self.assertFalse(w.inherit(self.claim(self.world),0,group))

    def test_native_qwen_session_cannot_see_or_reclaim_codex_handoffs(self):
        session = mcp.Session(self.root,self.queue,self.run,"native",lane="qwen")
        session.world = self.world
        job = session.handle("claim_task",{})
        self.assertNotIn("list_codex",[t["name"] for t in session.tools])
        self.assertEqual(session.handle("finish_task",dict(reason="No measured depth."))["state"],"codex")
        self.assertEqual(session.handle("claim_task",dict(id=job["id"])),dict(status="empty"))
        self.assertNotIn(job["id"],str(session.handle("list_qwen",{})))
        self.assertEqual(self.queue.get(job["id"])["state"],"codex")
