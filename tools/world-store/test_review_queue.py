# SPDX-License-Identifier: GPL-3.0-only
"""Local review state, proposal lifetime and resource accounting with synthetic tasks."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch

from review_queue import BudgetError, Queue


def task(key="a", **options):
    item = dict(id=key, revision="r1", owner="building_"+key, window="west", code="usage",
                question="What is the ground floor use?", choices=["shop", "office", "unknown"],
                facts=dict(level=0, activity="retail"), priority=10)
    return dict(item, **options)


class QueueTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.queue = Queue(self.root, "pilot")

    def test_priority_dedup_and_manual_review_without_usage(self):
        q = self.queue
        info = q.sync([task("d", manual=True, priority=20), task("b", priority=12), task(), task("c"), task()])
        self.assertEqual((info["total"], info["manual"]), (4, 1))
        self.assertEqual([t["id"] for t in q.list("pending", manual=False)], ["b", "a", "c"])
        self.assertEqual([t["id"] for t in q.list(limit=1, offset=2)], ["a"])
        self.assertEqual(q.claim("local")["id"], "b")
        self.assertIsNone(q.claim("local", task_id="d"))
        self.assertIsNone(q.claim("local", task_id="c", revision="other"))
        self.assertEqual(q.claim("local")["id"], "a")
        before = q.stats()["budget"]
        with self.assertRaises(ValueError):
            q.propose("c", "r1", "shop", "Local review")
        self.assertEqual(q.propose("d", "r1", "unknown", "Missing evidence")["status"], "deferred")
        q.retry("d", "r1", "Check against a newer release")
        self.assertEqual(q.propose("d", "r1", "shop", "Verified level")["status"], "proposed")
        self.assertEqual(q.accepted(), [])
        q.approve("d", "r1", "Verified site ID")
        self.assertEqual(q.stats()["budget"], before)
        self.assertEqual(q.accepted()[0]["answer"], "shop")

    def test_persisted_choices_and_reversible_approval(self):
        q = self.queue
        q.sync([task()])
        lease = q.claim("local")["lease"]
        self.assertNotIn("lease", q.list()[0])
        self.assertNotIn(lease, str(q.history()))
        for bad in ("no", None, ["shop"]):
            with self.assertRaises(ValueError):
                q.submit(lease, bad)
        self.assertEqual(q.submit(lease, "shop", "Ground shop", 80)["status"], "proposed")
        with self.assertRaises(ValueError):
            q.submit(lease, "office")
        for rev, reason, answer in (("wrong", "Yes", None), ("r1", " ", None), ("r1", "Yes", "office")):
            with self.assertRaises(ValueError):
                q.approve("a", rev, reason, answer)
        q.reject("a", "r1", "Need better evidence")
        q.retry("a", "r1", "Inspect storefront")
        self.assertIsNone(q.get("a")["answer"])
        q.submit(q.claim("second")["lease"], "office")
        with self.assertRaises(ValueError):
            q.approve("a", "r1", "Stale proposal", "shop")
        q.approve("a", "r1", "Reviewed", "office")
        reopened = Queue(self.root, "pilot")
        reopened.sync([task(window="east", priority=99)])
        self.assertEqual(reopened.accepted()[0]["window"], "east")
        self.assertIsNone(reopened.claim("third"))
        reopened.revoke("a", "r1", "New evidence")
        self.assertEqual(q.accepted(), [])
        self.assertEqual(q.get("a")["status"], "rejected")
        history = q.history(task_id="a")
        self.assertEqual([r["event"] for r in reversed(history)], [
            "queued", "claimed", "submitted", "rejected", "retried",
            "claimed", "submitted", "approved", "revoked"])
        self.assertEqual(q.history(limit=1)[0]["answer"], "office")
        self.assertEqual(q.stats()["budget"]["used"]["calls"], 2)

    def test_automatic_decisions_preserve_usage_and_support_reversal(self):
        q = self.queue
        rule = task("r", code="floors", choices=["survey", "outline", "unknown"],
                    suggestion="survey", facts=dict(survey=3, outline=6), priority=30)
        q.sync([rule, task("b", priority=20), task(), task("m", manual=True)], suggest=True)
        for key, worker in (("a", "qwen"), ("b", "qwen"), ("m", "qwen")):
            job = q.claim(worker, task_id=key, allow_manual=True)
            q.submit(job["lease"], "shop", "Ground floor", tokens=20)
        before = q.stats()["budget"]
        candidates = q.automatic_candidates()
        self.assertEqual([(t["id"], t["origin"]) for t in candidates],
                         [("r", "rule"), ("b", "qwen"), ("a", "qwen")])
        for t in candidates:
            self.assertEqual({k: v for k, v in t.items() if k != "origin"}, q.get(t["id"]))
        q.settle_automatic([("r", "r1", "survey", "Fits measured height"),
                            ("a", "r1", "shop", "Agrees with independent source")],
                           [("b", "r1", "shop", "Source conflict")])
        self.assertEqual(q.automatic_candidates(), [])
        self.assertEqual([t["id"] for t in q.accepted()], ["a", "r"])
        self.assertEqual(q.get("m")["status"], "proposed")
        deferred = q.get("b")
        self.assertEqual((deferred["status"], deferred["answer"], deferred["reason"], deferred["note"]),
                         ("deferred", "shop", "Source conflict", "Ground floor"))
        for key, origin, decision in (("r", "rule", "approved"), ("a", "qwen", "approved"),
                                      ("b", "qwen", "deferred")):
            event = q.history(key)[0]
            self.assertEqual((event["event"], event["origin"], event["reason"], event["answer"]),
                             ("automatic_"+decision, origin, q.get(key)["reason"], q.get(key)["answer"]))
        q.revoke("r", "r1", "Recheck source")
        q.retry("b", "r1", "New evidence available")
        self.assertIsNone(q.get("b")["answer"])
        self.assertEqual(q.get("b")["reason"], "")
        self.assertEqual(q.stats()["budget"], before)

    def test_automatic_batch_is_atomic_against_stale_or_ineligible_proposals(self):
        q = self.queue
        q.sync([task(), task("b"), task("m", manual=True), task("c"), task("d"), task("e")])
        for key, worker in (("a", "qwen"), ("b", "qwen"), ("c", "rule"), ("d", "api")):
            q.submit(q.claim(worker, task_id=key)["lease"], "shop")
        q.submit(q.claim("opencode", task_id="e")["lease"], "unknown")
        q.propose("m", "r1", "shop", "Manual verification")
        self.assertEqual([t["id"] for t in q.automatic_candidates()], ["a", "b"])
        first = ("a", "r1", "shop", "Fits")
        history = q.history()
        for bad in (first, ("b", "r1", "office", "Changed answer"), ("b", "old", "shop", "Stale"),
                    ("b", "r1", "shop", " "), ("c", "r1", "shop", "Pretends to be a rule"),
                    ("d", "r1", "shop", "Unverified worker"), ("e", "r1", "unknown", "Abstained"),
                    ("m", "r1", "shop", "Manual task")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                q.settle_automatic([first], [bad])
            self.assertEqual(q.get("a")["status"], "proposed")
            self.assertEqual(q.history(), history)
        other = Queue(self.root, "pilot")
        other.reject("a", "r1", "Human veto")
        with self.assertRaises(ValueError):
            q.settle_automatic([first], [])
        other.retry("a", "r1", "Review again")
        with self.assertRaises(ValueError):
            q.settle_automatic([], [first])
        other.submit(other.claim("mcp", task_id="a")["lease"], "shop")
        with self.assertRaises(ValueError):
            q.settle_automatic([first], [])
        self.assertEqual([t["id"] for t in q.automatic_candidates()], ["b"])
        self.assertEqual(q.accepted(), [])

    def test_origin_follows_revision_and_run_across_restoration(self):
        q = self.queue
        another = Queue(self.root, "another")
        for queue, worker in ((q, "qwen"), (another, "api")):
            queue.sync([task()])
            queue.submit(queue.claim(worker)["lease"], "shop")
        q.sync([task(revision="r2")])
        q.submit(q.claim("codex")["lease"], "shop")
        self.assertEqual(q.automatic_candidates(), [])
        with self.assertRaises(ValueError):
            q.settle_automatic([("a", "r1", "shop", "Obsolete")], [])
        q.sync([task()])
        restored, = q.automatic_candidates()
        self.assertEqual(restored["origin"], "qwen")
        self.assertEqual(another.automatic_candidates(), [])

    def test_revision_replacement_and_exact_cache_reuse(self):
        q = self.queue
        q.sync([task()])
        q.submit(q.claim("one")["lease"], "shop")
        q.approve("a", "r1", "Reviewed")
        q.sync([])
        self.assertEqual(q.accepted(), [])
        with self.assertRaises(ValueError):
            q.get("a")
        q.sync([task(revision="r2", facts={"level": 1})])
        self.assertEqual(q.accepted(), [])
        q.sync([task()])
        self.assertEqual(q.accepted()[0]["reason"], "Reviewed")
        with self.assertRaises(ValueError):
            q.sync([task(facts={"level": 1})])
        self.assertEqual(q.accepted()[0]["facts"]["level"], 0)

    def test_sync_is_atomic_and_preserves_live_claims(self):
        q = self.queue
        q.sync([task(), task("b")])
        first = q.claim("first", task_id="a")
        for invalid in ([task("b", code="other")], [task(), task(priority=0)],
                        [task(facts={"x": float("nan")})]):
            with self.assertRaises(ValueError):
                q.sync(invalid)
            self.assertEqual(q.stats()["counts"]["leased"], 1)
        q.sync([task("b"), task()])
        q.submit(first["lease"], "shop", tokens=14)
        stale = q.claim("next", tokens=110)
        q.sync([task("b", revision="r2")])
        with self.assertRaises(ValueError):
            q.submit(stale["lease"], "office")
        self.assertEqual(q.stats()["budget"]["used"], dict(calls=2, tokens=124, images=0))
        self.assertEqual(q.get("b")["attempts"], 0)

    def test_concurrent_claims_cannot_double_reserve(self):
        q = self.queue
        q.sync([task(str(i)) for i in range(6)])
        q.configure(calls=2, tokens=120, images=0)
        gate = Barrier(6)

        def reserve(i):
            instance = Queue(self.root, "pilot")
            gate.wait(timeout=10)
            try:
                return instance.claim("worker_"+str(i), tokens=60)
            except BudgetError:
                return None

        with ThreadPoolExecutor(max_workers=6) as pool:
            winners = [row for row in pool.map(reserve, range(6)) if row]
        self.assertEqual(len(winners), 2)
        self.assertNotEqual(winners[0]["id"], winners[1]["id"])
        self.assertEqual(q.stats()["budget"]["reserved"], dict(calls=2, tokens=120, images=0))
        for w in winners:
            q.submit(w["lease"], "unknown", tokens=25)
            with self.assertRaises(ValueError):
                q.approve(w["id"], "r1", "Unsafe decision")
        self.assertEqual(q.stats()["counts"]["deferred"], 2)
        self.assertEqual(q.stats()["budget"]["used"]["tokens"], 50)
        with self.assertRaises(BudgetError):
            q.claim("extra", tokens=1)

    def test_no_cost_leak_across_runs_or_budget_reconfiguration(self):
        q = self.queue
        other = Queue(self.root, "second_run")
        for instance in (q, other):
            instance.sync([task(), task("b")])
        lease = q.claim("local", tokens=42)["lease"]
        with self.assertRaises(ValueError):
            other.fail(lease)
        q.configure(tokens=42)
        with self.assertRaises(BudgetError):
            q.claim("other", tokens=1)
        q.submit(lease, "unknown", tokens=43)
        q.configure(tokens=43)
        self.assertEqual(q.stats()["budget"]["used"]["tokens"], 43)
        with self.assertRaises(BudgetError):
            q.claim("other", tokens=1)
        q.configure(tokens=48)
        self.assertIsNotNone(q.claim("other", tokens=5))
        self.assertEqual(other.stats()["budget"]["used"]["calls"], 0)
        self.assertEqual(other.stats()["counts"]["pending"], 2)

    def test_expire_and_exhaust_without_replaying_stale_answers(self):
        q = self.queue
        q.sync([task()])
        with patch("review_queue.time.time", return_value=100):
            first = q.claim("old", tokens=20, ttl=1)
        with patch("review_queue.time.time", return_value=101):
            current = q.claim("new", tokens=30, ttl=10)
            self.assertEqual(q.stats()["budget"]["used"]["tokens"], 20)
            with self.assertRaises(ValueError):
                q.submit(first["lease"], "shop")
            q.fail(current["lease"], note="Temporary error")
            last = q.claim("last", tokens=2)
            self.assertEqual(q.fail(last["lease"])["status"], "exhausted")
        self.assertIsNone(q.claim("again"))
        q.retry("a", "r1", "Connection restored")
        self.assertEqual(q.get("a")["attempts"], 0)
        self.assertEqual(q.stats()["budget"]["used"], dict(calls=3, tokens=52, images=0))

    def test_images_and_accounting_validation(self):
        q = self.queue
        q.sync([task(photo={"sha256":"photo"}), task("b")])
        q.configure(images=0)
        with self.assertRaises(BudgetError):
            q.claim("vision", images=1, task_id="a")
        text = q.claim("vision", images=1)
        self.assertEqual(text["id"], "b")
        self.assertEqual(q.stats()["budget"]["reserved"]["images"], 0)
        q.configure(images=1)
        photo = q.claim("vision", images=1)
        self.assertEqual(q.stats()["budget"]["reserved"]["images"], 1)
        q.submit(photo["lease"], "shop")
        self.assertEqual(q.stats()["budget"]["used"]["images"], 1)
        for bad in (-1, True, 1.25, "1"):
            with self.assertRaises(ValueError):
                q.configure(calls=bad)
            with self.assertRaises(ValueError):
                q.fail(text["lease"], images=bad)
        self.assertEqual(q.stats()["counts"]["leased"], 1)


if __name__ == "__main__":
    unittest.main()
