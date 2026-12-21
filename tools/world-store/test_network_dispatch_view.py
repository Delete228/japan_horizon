# SPDX-License-Identifier: GPL-3.0-only
"""The viewer reads the selected dispatch revision without acquiring work."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import network_dispatch
import network_view
import test_viewer


class QueueView(unittest.TestCase):
    call = test_viewer.ViewerTests.call

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.server = type("Local", (), dict(root=self.root, host="127.0.0.1:1234", online=False))
        folder = self.root / "network" / "v1" / "runs"
        folder.mkdir(parents=True)
        self.fixed = dict(name="site_fixed", result="fixed")
        self.deep = dict(name="site_deep", result="deep")
        for record in (dict(**self.fixed, repair={}), dict(**self.deep,
                       reconstruction=dict(base="site_fixed", parent="fixed"))):
            path = folder / (record["name"] + ".json")
            path.write_text(json.dumps(dict(record, graph_only=False, schema="jh.network.v1")))
        self.task = dict(id="job", priority=1, kind="support", point=[4, 3], cases=["c"], observations=2,
                         causes=dict(placement=2), secret="private")

    def test_read_only_endpoint_checks_the_published_selection(self):
        path = "/api/network-queue"
        status, body = self.call(path, self.fixed)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["jobs"], [])
        self.assertFalse((self.root/"network"/"v1"/"dispatch").exists())
        self.assertEqual(self.call(path, self.fixed, origin="https://example.com")[0], 403)
        for bad in (dict(self.fixed, result="older"), dict(self.fixed, action="claim"),
                    dict(self.fixed, name="../site_fixed")):
            self.assertEqual(self.call(path, bad)[0], 400)

    def test_published_reconstruction_reuses_the_pinned_parent_queue(self):
        q = network_dispatch.Queue(self.root)
        q.seed("site_fixed", "fixed", [self.task])
        q.seed("site_fixed", "older", [dict(self.task, id="different")])
        claim = q.claim("qwen", "private-worker", task_id="job")
        edit = dict(case="c", actor="qwen", reason="clear the street", result=dict(cleared=1),
                    patch=dict(op="supports", posts=[[10., 0.]], gap=0, secret="private"))
        events = [dict(event="inference", seconds=1, tokens=100, context="private"),
                  dict(event="tool", case=0, name="get_map_image", data="private"),
                  dict(event="rejected", case=0, patch=dict(op="bad", raw="private"), error="Too close"),
                  dict(event="accepted", edit=edit)]
        for e in events:
            q.note("job", claim["token"], e)
        fixed = network_view.queue(self.root, self.fixed)
        self.assertEqual(fixed, network_view.queue(self.root, self.deep))
        self.assertEqual(fixed["states"], {"claimed": 1})
        self.assertNotIn("private", json.dumps(fixed))
        self.assertNotIn(claim["token"], json.dumps(fixed))
        job, = fixed["jobs"]
        self.assertEqual(job["history"][-1]["patch"], dict(op="supports", posts=[[10., 0.]], gap=0))
        self.assertEqual(job["history"][2]["error"], "Too close")
        q.finish("job", claim["token"], "codex", dict(event="handoff", reason="More work", remaining=1))
        self.assertEqual(network_view.queue(self.root, self.deep)["states"], {"codex": 1})

    def test_polling_expired_work_never_writes_the_queue(self):
        q = network_dispatch.Queue(self.root)
        q.seed("site_fixed", "fixed", [self.task])
        row = q.claim("qwen", "a")
        with patch("network_dispatch.time.time", return_value=row["expires"]+1):
            self.assertEqual(network_view.queue(self.root, self.fixed)["states"], {"qwen": 1})
        self.assertEqual(q.get(row["id"])["state"], "claimed")

    def test_deep_changes_use_only_its_own_edits(self):
        row = dict(case="c", kind="turn", edges=["e"], point=[1., 2.], fixed=["a"])
        edit = dict(case="c", patch={"op":"cuts"})
        data = dict(repair={"log":{}}, reconstruction=dict(edits=[edit], changes=[row]))
        self.assertEqual(network_view._changes(data),
                         [dict(kind="turn", edges=["e"], point=[1., 2.], count=1, methods=["cuts"])])
