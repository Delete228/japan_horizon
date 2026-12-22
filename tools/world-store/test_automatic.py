# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic checks for automatic map decisions and conservative fallbacks."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import automatic
from review_queue import Queue
from test_review_queue import task


def facade(key, width=6):
    return task(key, manual=False, code="style", choices=["shop_stack", "tile_office", "unknown"],
                facts=dict(front_m=width, ground="retail", upper=["office"]))


class AutomaticTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.q = Queue(self.root, "sample")

    def test_reassemble_without_failed_sites_and_restore_existing_approvals(self):
        items = [facade("a"), facade("b"), facade("c"), facade("d", 9), facade("e")]
        self.q.sync(items)
        for t in items:
            self.q.submit(self.q.claim("qwen", task_id=t["id"])["lease"], "shop_stack")
        self.q.approve("a", "r1", "Earlier decision")
        attempts = []

        def assemble(changes):
            attempts.append(sorted(changes))
            if "building_b" in changes:
                raise automatic.UnsafeChange("Conflicting boundary", ["building_b"])
            return changes

        result = automatic.decide(self.root, self.q, items, {"building_e"}, assemble)
        self.assertEqual(sorted(result), ["building_a", "building_c"])
        self.assertEqual(attempts, [["building_a", "building_b", "building_c"], sorted(result)])
        self.assertEqual(self.q.get("b")["reason"], "Conflicting boundary")
        self.assertEqual(self.q.get("d")["status"], "deferred")
        self.assertEqual(self.q.get("e")["status"], "deferred")
        self.assertEqual(automatic.decide(self.root, self.q, items, set(), assemble), result)
        self.assertEqual(len(self.q.accepted()), 2)

    def test_unrelated_failures_and_stale_inventory_cannot_commit(self):
        t = facade("a")
        self.q.sync([t])
        self.q.submit(self.q.claim("qwen")["lease"], "shop_stack")

        def existing_error(_):
            raise automatic.UnsafeChange("Pre-existing failure", ["other"])

        with self.assertRaises(automatic.UnsafeChange):
            automatic.decide(self.root, self.q, [t], set(), existing_error)
        with self.assertRaisesRegex(ValueError, "inputs changed"):
            automatic.decide(self.root, self.q, [dict(t, revision="r2")], set(), self.fail)
        self.assertEqual(self.q.get("a")["status"], "proposed")

    def test_use_needs_upper_floors_and_independent_support(self):
        facts = dict(ground="retail", upper=["retail"], levels=6, known_levels=3)
        choice = task(code="use", origin="qwen", answer="retail", choices=["retail", "mixed", "unknown"])

        def reason(answer="retail", **changes):
            return automatic.hold_reason(self.root, dict(choice, facts=dict(facts, **changes), answer=answer), set())

        self.assertIsNone(reason())
        self.assertTrue(reason(known_levels=2))
        self.assertTrue(reason(upper=[]))
        self.assertTrue(reason(upper=["office"]))
        self.assertTrue(reason("mixed"))
        self.assertIsNone(reason("mixed", upper=["office"]))

    def test_landmarks_and_explicit_directions_are_protected(self):
        record = dict(build=dict(mode="generator"), use="office", tags=[])
        row = dict(owner="a", feature=0, issues=[], record=record)
        data = dict(features=[dict(attrs={})], environment=dict(buildings=[row]))
        self.assertEqual(list(automatic.protected(data)), [])
        for key, value in (("tags", ["historic"]), ("tags", ["landmark"]),
                           ("use", "religious"), ("build", dict(mode="pool"))):
            with patch.dict(record, {key: value}):
                self.assertEqual(list(automatic.protected(data)), ["a"])
        for key, value in (("direction", True), ("issues", ["stale_direction"]), ("record", None)):
            with patch.dict(row, {key: value}):
                self.assertEqual(list(automatic.protected(data)), ["a"])

    def test_photo_requires_cached_evidence_and_never_changes_a_building(self):
        t = task(code="photo_signs", manual=False, choices=["none", "unknown"])
        self.q.sync([t])
        self.q.submit(self.q.claim("qwen")["lease"], "none")
        self.assertTrue(automatic.hold_reason(self.root, self.q.automatic_candidates()[0], set()))
        with patch("review_tasks.photo_bytes", return_value=b"image"):
            self.assertEqual(automatic.decide(self.root, self.q, [t], set(), dict), {})
        self.assertEqual(self.q.get("a")["status"], "accepted")

    def test_height_override_and_worker_dimension_guesses_are_held(self):
        t = task(code="height_m", choices=["survey", "outline", "unknown"],
                 origin="rule", suggestion="outline", answer="outline")
        self.assertTrue(automatic.hold_reason(self.root, t, set()))
        t.update(answer="survey", suggestion="survey")
        self.assertIsNone(automatic.hold_reason(self.root, t, set()))
        for origin in ("mcp", "api", "qwen", "local"):
            self.assertTrue(automatic.hold_reason(self.root, dict(t, origin=origin), set()))
