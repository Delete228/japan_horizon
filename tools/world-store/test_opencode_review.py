# SPDX-License-Identifier: GPL-3.0-only
"""OpenCode event and permission checks without invoking an installed model."""
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import opencode_review as oc
import production
from review_queue import Queue
import review_worker as worker


def events(answer="mixed", reason="stop", extra=None):
    stream = [dict(type="step_start", part={}), dict(type="reasoning", part={"text":"ignored"})]
    if extra:
        stream.append(extra)
    stream.extend([dict(type="text", part=dict(text=answer)), dict(type="step_finish", part=dict(
        reason=reason, tokens=dict(input=65, output=4, reasoning=30, cache=dict(read=8, write=1))))])
    return b"\n".join(json.dumps(line).encode() for line in stream)


class OpenCodeTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.queue = Queue(self.root, "test")
        self.queue.sync([dict(id="one", revision="rev", owner="site", window="tile", code="use",
                              priority=1, facts=dict(ground="retail"), question="Which use?",
                              choices=["retail","mixed","unknown"])])
        settings = patch.dict(os.environ, JH_REVIEW_OPENCODE_MODEL="example/vision", JH_REVIEW_API_KEY="unused", JH_REVIEW_BRIEF="0")
        settings.start()
        self.addCleanup(settings.stop)
        with patch("opencode_review.shutil.which", return_value="opencode"):
            self.endpoint = oc.OpenCode()

    def test_temporary_bin_and_permission_scope(self):
        def execute(command, **opts):
            cwd = opts["cwd"]
            config = json.loads((cwd/"opencode.jsonc").read_bytes())
            self.assertEqual(config["agents"][oc.AGENT]["permissions"],
                             [dict(action="*", resource="*", effect="deny")])
            self.assertNotIn("JH_REVIEW_API_KEY", opts["env"])
            self.assertNotIn("providers", config)
            body = oc.config("rule", "example/qwen", brief=True)["providers"]["example"]["models"]["qwen"]["body"]
            self.assertFalse(body["chat_template_kwargs"]["enable_thinking"])
            self.assertIn("--standalone", command)
            self.assertNotIn("--auto", command)
            self.assertEqual((cwd/"preview.jpg").read_bytes(), b"preview")
            return SimpleNamespace(stdout=events())
        with patch("opencode_review.subprocess.run", side_effect=execute) as run:
            result = self.endpoint.post(("Rule", "Question"), b"preview")
            self.assertEqual(worker.usage(result["usage"]), 108)
        self.assertFalse(run.call_args.kwargs["cwd"].exists())

    def test_no_claim_with_insufficient_budget_and_settle_once(self):
        self.queue.configure(tokens=1024)
        with self.assertRaises(ValueError):
            worker.claim(self.queue, self.root, "opencode")
        self.queue.configure(tokens=5000)
        job = worker.claim(self.queue, self.root, "opencode")
        with patch("opencode_review.subprocess.run", return_value=SimpleNamespace(stdout=events())):
            receipt = worker.request_one(self.queue, self.endpoint, job)
        self.assertEqual(receipt["status"], "proposed")
        self.assertEqual(self.queue.stats()["budget"]["used"]["tokens"], 108)

    def test_dispatch_is_serial_across_runs_and_releases_after_failure(self):
        other = Queue(self.root, "second")
        with production.lock(self.root, "inference"):
            for mode in ("api", "opencode"):
                with self.assertRaisesRegex(ValueError, "inference"):
                    worker.dispatch(self.root, other, mode, 2, None, False, self.fail)
        self.assertEqual(self.queue.stats()["budget"]["reserved"]["calls"], 0)
        self.endpoint.model = "example/qwen"
        with patch("opencode_review.OpenCode", return_value=self.endpoint):
            with patch.object(self.endpoint, "post", side_effect=ValueError("failed")):
                with self.assertRaises(ValueError):
                    worker.dispatch(self.root, self.queue, "opencode", 2, None, False, self.fail, qwen=True)
            with patch.object(self.endpoint, "post", return_value=oc.parse(events())) as post:
                output = []
                worker.dispatch(self.root, self.queue, "opencode", 2, None, False, output.append, qwen=True)
                self.assertEqual(post.call_count, 1)
                self.assertEqual(json.loads(output[-1]), {"status":"empty"})
                self.assertEqual(self.queue.by_window()["tile"]["proposed"], 1)
                self.assertEqual(self.queue.automatic_candidates()[0]["origin"], "qwen")

    def test_other_opencode_models_cannot_approve(self):
        self.endpoint.model = "example/other#qwen"
        with patch("opencode_review.OpenCode", return_value=self.endpoint):
            with self.assertRaisesRegex(ValueError, "Select a Qwen"):
                worker.dispatch(self.root, self.queue, "opencode", 1, None, False, self.fail, qwen=True)
            with patch.object(self.endpoint, "post", return_value=oc.parse(events())):
                worker.dispatch(self.root, self.queue, "opencode", 1, None, False, lambda _: None)
        self.assertEqual(self.queue.by_window()["tile"]["proposed"], 1)
        self.assertEqual(self.queue.automatic_candidates(), [])

    def test_ambiguous_output_or_failed_process_never_proposes(self):
        for raw in (events(reason="length"), events(extra=dict(type="tool_use",part={})),
                    events()+b"\n"+events(), events(extra=dict(type="text",part=dict(text="another")))):
            with self.assertRaises(ValueError):
                oc.parse(raw)
        job = worker.claim(self.queue, self.root, "opencode")
        with patch("opencode_review.subprocess.run", side_effect=subprocess.TimeoutExpired("private", 1)):
            with self.assertRaises(ValueError):
                worker.request_one(self.queue, self.endpoint, job)
        self.assertEqual(self.queue.get("one")["status"], "pending")
        self.assertNotIn("private", str(self.queue.history()))
