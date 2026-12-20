# SPDX-License-Identifier: GPL-3.0-only
"""The viewer launches a bounded worker with private, synthetic inputs only."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import generation as g
import production as p
import registry
from review_queue import Queue
import review_tasks
from test_environment import area


class GenerationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        data = dict(area(), transport_version=1, warnings=[])
        data["reconstruction"]["version"] = 1
        self.spec = dict(action="start", run="demo", center=registry.save(self.root, data),
                         side=1, online=False, photos=0, qwen=0, studio=False, jobs=1)

    def job(self):
        return g.status(self.root, True)["job"]

    def request(self, action, online=True):
        g.control(self.root, online, dict(action=action, run="demo"))

    def test_strict_request_and_offline_guards(self):
        self.assertIsNone(self.job())
        with patch("generation.launch") as launch:
            for changes in (dict(side=True), dict(side=2), dict(run="../demo"), dict(center="abc"),
                            dict(online=1), dict(studio=1), dict(photos=101), dict(photos=1),
                            dict(qwen=1001), dict(qwen=1), dict(online=True), dict(jobs=9),
                            dict(executable="other"), dict(center="0"*20), dict(action="resume")):
                with self.subTest(changes), self.assertRaises(ValueError):
                    g.control(self.root, False, dict(self.spec, **changes))
            launch.assert_not_called()

    def test_detached_worker_completes_an_offline_grid(self):
        studio = sys.version_info >= (3, 11)
        g.control(self.root, False, dict(self.spec, studio=studio, jobs=2 if studio else 1))
        deadline = time.monotonic()+30
        while self.job()["state"] in g.ACTIVE and time.monotonic() < deadline:
            time.sleep(.05)
        self.assertEqual(self.job()["state"], "completed", self.job())
        self.assertNotIn("ticket", self.job())
        state = p.load(self.root, "demo")
        self.assertEqual(state["status"], "ready")
        if studio:
            import studio_store
            self.assertIsNotNone(studio_store.pointer(self.root, state))
        with self.assertRaises(RuntimeError):
            g.control(self.root, False, self.spec)

    @patch("generation.launch")
    def test_pause_after_a_saved_tile_and_resume_without_recollecting(self, launch):
        g.control(self.root, False, self.spec)
        ticket = g.read(self.root)["ticket"]
        with self.assertRaises(RuntimeError):
            g.control(self.root, False, dict(self.spec, run="another"))

        acquire = p.acquire_tile

        def first(*args):
            self.request("pause")
            self.assertEqual(self.job()["state"], "pausing")
            return acquire(*args)

        with patch("production.acquire_tile", first):
            g.worker(self.root, ticket)
        self.assertEqual(self.job()["state"], "paused")
        self.assertEqual(p.load(self.root, "demo")["tiles"][0]["status"], "ready")
        self.request("resume")
        with patch("production.acquire_tile", side_effect=AssertionError):
            g.worker(self.root, ticket)
            self.assertEqual(self.job()["phase"], "starting")
            g.worker(self.root, g.read(self.root)["ticket"])
        self.assertEqual(self.job()["state"], "completed")
        self.assertEqual(launch.call_count, 2)

    @patch("generation.launch")
    def test_lost_worker_and_sanitized_failure(self, launch):
        g.control(self.root, False, self.spec)
        job = g.read(self.root)
        g.save(self.root, dict(job, started=0))
        self.assertEqual(self.job()["state"], "stopped")
        self.request("resume")
        with patch("production.plan", side_effect=ValueError("private detail")):
            g.worker(self.root, g.read(self.root)["ticket"])
        self.assertEqual(self.job()["state"], "failed")
        self.assertNotIn("private detail", str(self.job()))

    @patch("generation.launch")
    def test_serial_qwen_budget_remains_absolute_after_pause(self, launch):
        task = review_tasks.question("window", "building", "use", {}, 40, "Choose", ["office", "retail"])
        other = review_tasks.question("window", "other", "use", {}, 40, "Choose", ["office", "retail"])

        def post(messages, photo):
            self.request("pause")
            return dict(choices=[dict(message=dict(content="unknown"))])

        endpoint = SimpleNamespace(model="mock/qwen-demo", brief=False, post=post)
        with patch("opencode_review.OpenCode", return_value=endpoint), \
                patch("review_tasks.inventory", return_value=[task, other]):
            g.control(self.root, True, dict(self.spec, qwen=1, online=True))
            g.worker(self.root, g.read(self.root)["ticket"])
            self.assertEqual(self.job()["state"], "paused", self.job())
            with self.assertRaises(ValueError):
                self.request("resume", online=False)
            self.request("resume")
            g.worker(self.root, g.read(self.root)["ticket"])
        self.assertEqual(self.job()["state"], "completed", self.job())
        self.assertIn("limit", self.job()["message"])
        budget = Queue(self.root, "demo").stats()["budget"]
        self.assertEqual(budget["limits"], dict(calls=1, tokens=6_000_000, images=300))
        self.assertEqual(budget["used"]["calls"], 1)

    def test_retry_a_transient_failure_but_stop_after_three_consecutive_errors(self):
        queue = Queue(self.root, "demo")
        queue.sync([review_tasks.question("window", str(n), "use", {}, 40, "Choose", ["retail", "office"])
                    for n in range(6)])
        answers = iter(["invalid", "invalid", "unknown", "invalid", "invalid", "invalid"])
        endpoint = SimpleNamespace(model="mock/qwen-demo", brief=False,
                                   post=lambda *_: dict(choices=[dict(message=dict(content=next(answers)))]))
        with patch("opencode_review.OpenCode", return_value=endpoint), self.assertRaises(ValueError):
            g.infer(self.root, queue, 10, lambda *_: None)
        self.assertEqual(queue.stats()["budget"]["used"]["calls"], 6)
        self.assertEqual(queue.stats()["counts"]["deferred"], 1)

    @patch("generation.launch")
    def test_pause_before_process_start_cannot_be_lost(self, launch):
        g.control(self.root, False, self.spec)
        self.request("pause")
        self.assertEqual(self.job()["state"], "pausing")
        g.worker(self.root, g.read(self.root)["ticket"])
        self.assertEqual(self.job()["state"], "paused")
        self.assertFalse(p.folder(self.root, "demo").exists())
