# SPDX-License-Identifier: GPL-3.0-only
"""Revision identity, serial inference and durable manual reconstruction leases."""

from concurrent.futures import ThreadPoolExecutor
import json
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch

from network_dispatch import Queue


def task(key, priority=0):
    return dict(id=key, kind="support", priority=priority, cases=["gap"])


class Dispatch(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = root.name
        self.q = Queue(self.root)
        self.assertEqual(self.q.seed("a", "v1", [task("first"), task("urgent", 8)]), 2)

    def test_immutable_atomic_seed_and_deterministic_selection(self):
        self.assertEqual(self.q.seed("a", "v1", [task("first"), task("first")]), 0)
        for run, revision, duplicate in [("b", "v1", task("first")), ("a", "v2", task("first")),
                                         ("a", "v1", task("first", 1))]:
            with self.assertRaises(ValueError):
                self.q.seed(run, revision, [task("new"), duplicate])
        self.assertEqual([t["id"] for t in self.q.list()], ["urgent", "first"])
        self.q.seed("b", "v2", [task("best", 9)])
        self.assertIsNone(self.q.claim("qwen", "worker", run="a", revision="v2"))
        row = self.q.claim("qwen", "worker", run="a")
        self.assertEqual(row["id"], "urgent")
        self.assertIsNone(Queue(self.root).claim("qwen", "another", run="b"))
        self.q.release("urgent", row["token"])
        self.assertEqual(self.q.claim("qwen", "worker")["id"], "best")

    def test_failure_is_queued_until_manual_claim(self):
        q = self.q
        item = q.claim("qwen", "factory", task_id="first")
        key, token = item["id"], item["token"]
        feedback = dict(action="validate", reason="overlap", attempt=1)
        reason = dict(action="handoff", reason="missing evidence")
        q.note(key, token, feedback)
        q.finish(key, token, "codex", reason)
        again = Queue(self.root)
        self.assertEqual(again.seed("a", "v1", [task("first")]), 0)
        handoff, = again.list(state="codex")
        self.assertIsNone(handoff["owner"])
        self.assertEqual(handoff["payload"], task("first"))
        self.assertEqual(handoff["history"], [feedback, reason])
        self.assertIsNone(again.claim("qwen", "again", task_id=key))
        with self.assertRaises(ValueError):
            again.note(key, token, feedback)
        manual = again.claim("codex", "subagent")
        self.assertEqual(manual["attempts"], 2)
        self.assertIsNone(q.claim("codex", "racing"))
        self.assertNotIn(manual["token"], json.dumps(q.list()))
        self.assertNotIn("token", q.get(key))
        solved = dict(patch={"shift_m": 2.5}, accepted=True)
        again.finish(key, manual["token"], "solved", solved)
        self.assertEqual(q.get(key)["state"], "solved")
        self.assertEqual(q.get(key)["history"], [feedback, reason, solved])

    def test_expiry_preserves_lane_and_history_and_revokes_all_writes(self):
        q = self.q
        q.requeue("first", "codex")
        with patch("network_dispatch.time.time", return_value=1.0) as clock:
            stale = q.claim("codex", "manual", ttl=2)["token"]
            note = dict(message="pending")
            q.note("first", stale, note)
            clock.return_value = 2.0
            self.assertEqual(q.renew("first", stale, ttl=5), 7.)
            clock.return_value = 4.0
            self.assertIsNone(q.claim("codex", "other"))
            clock.return_value = 7.0
            self.assertEqual(Queue(self.root).get("first")["state"], "codex")
            current = q.claim("codex", "other")["token"]
            for method, args in [(q.renew, ()), (q.note, (note,)), (q.release, ()),
                                 (q.finish, ("solved", note))]:
                with self.assertRaises(ValueError):
                    method("first", stale, *args)
            q.release("first", current)
            self.assertEqual(q.get("first")["history"], [note])
            self.assertEqual(q.get("first")["state"], "codex")

    def test_bad_input_cannot_change_state_or_append_events(self):
        q = self.q
        for bad in [task("a", True), task("a", 2**63), {}, dict(task("a"), x=float("nan"))]:
            with self.assertRaises(ValueError):
                q.seed("a", "v1", [bad])
        for ttl in (0, -1, True, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                q.claim("qwen", "bad", ttl=ttl)
        token = q.claim("qwen", "worker")["token"]
        with self.assertRaises(ValueError):
            q.requeue("urgent", "codex")
        with self.assertRaises(ValueError):
            q.note("urgent", token, {"nested": [token]})
        with self.assertRaises(ValueError):
            q.finish("urgent", token, "blocked", {"reason": "skip"})
        self.assertFalse(q.get("urgent")["history"])
        q.finish("urgent", token, "codex", {"reason": "no solution"})
        manual = q.claim("codex", "manual")
        q.finish("urgent", manual["token"], "blocked", {"reason": "no survey"})
        self.assertIsNone(q.claim("codex", "another"))
        q.requeue("urgent", "qwen")
        self.assertEqual(q.get("urgent")["state"], "qwen")
        self.assertEqual(len(q.get("urgent")["history"]), 2)

    def test_concurrent_claims_are_serial_for_qwen_and_independent_for_codex(self):
        barrier = Barrier(4)

        def race(n):
            queue = Queue(self.root)
            barrier.wait(timeout=10)
            return queue.claim(lane, str(n))

        with ThreadPoolExecutor(max_workers=4) as pool:
            for lane, expected in [("qwen", 1), ("codex", 2)]:
                claims = [r for r in pool.map(race, range(4)) if r]
                self.assertEqual(len(claims), expected)
                self.assertEqual(len({r["id"] for r in claims}), expected)
                for row in claims:
                    self.q.release(row["id"], row["token"])
                for key in ("urgent", "first"):
                    self.q.requeue(key, "codex")
