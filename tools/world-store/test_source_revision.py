# SPDX-License-Identifier: GPL-3.0-only
"""Regression tests for whole-object revisions and overlays. Synthetic geometry only."""

from copy import deepcopy
import json
import unittest

import source_revision


def road(wid, start, end, **extra):
    return dict(world_id=wid, kind="street", node_ids=[start, end],
                paths=[[[start * .001, 0], [end * .001, 0]]], attrs={}, **extra)


def edit(result, owner, **fields):
    return dict(world_id=owner, base=result["inputs"][owner], approved=True, **fields)


def move(result, at, owner="a"):
    return edit(result, owner, boundary=dict(id="street:2", at=at,
                                            base=result["boundaries"]["street:2"]["base"]))


class SourceRevisionTests(unittest.TestCase):
    def setUp(self):
        self.records = [
            road("a", 1, 2), road("b", 2, 3), road("c", 3, 4),
            dict(world_id="bridge", kind="bridge", paths=[], attrs={}, depends_on=["b"]),
            dict(world_id="pier", kind="support", paths=[], attrs={}, depends_on=["bridge"]),
            dict(world_id="tree", kind="tree", paths=[[[.002, 0]]], attrs={}),
        ]
        self.clean = source_revision.build(self.records)

    def test_boundary_propagation_rebuilds_local_dependents_and_keeps_locked_neighbor(self):
        lock = edit(self.clean, "c", locked=True, attrs=dict(surface="paving"), author="artist")
        prior = source_revision.build(self.records, [lock])
        original = deepcopy(prior)
        point = [.002, .0001]
        change = move(self.clean, point)
        result = source_revision.build(self.records, [change, lock], previous=prior)
        self.assertEqual(result["stats"], dict(rebuilt=4, reused=2, removed=0))
        self.assertEqual(result["objects"]["a"]["paths"][0][-1], point)
        self.assertEqual(result["objects"]["b"]["paths"][0][0], point)
        self.assertEqual(result["objects"]["c"], prior["objects"]["c"])
        self.assertEqual(result["objects"]["c"]["attrs"]["surface"], "paving")
        self.assertEqual(result["boundaries"]["street:2"]["at"], point)
        self.assertNotEqual(result["dependencies"]["pier"], prior["dependencies"]["pier"])
        self.assertEqual(prior, original)
        self.assertEqual(self.records[0]["paths"][0][-1], [.002, 0])
        full = source_revision.build(reversed(self.records), [lock, change])
        self.assertEqual({k: v for k, v in full.items() if k != "stats"},
                         {k: v for k, v in result.items() if k != "stats"})

    def test_round_trip_replays_approved_edits_and_explicit_rollback(self):
        change = edit(self.clean, "a", attrs=dict(width_m=4.5), reason="Correct the approach")
        result = source_revision.build(self.records, [change], previous=self.clean)
        self.assertEqual(result["stats"]["rebuilt"], 4)
        again = source_revision.build(self.records, previous=json.loads(json.dumps(result)))
        self.assertEqual(again["revision"], result["revision"])
        self.assertEqual(again["stats"]["reused"], len(self.records))
        reset = source_revision.build(self.records, [], previous=again)
        self.assertEqual(reset["revision"], self.clean["revision"])
        again["objects"]["b"]["attrs"]["width_m"] = 50
        with self.assertRaisesRegex(ValueError, "Damaged"):
            source_revision.build(self.records, previous=again)

    def test_authored_fields_and_shared_coordinates_leave_evidence_intact(self):
        observed = dict(state="observed", window="pilot", id="source")
        self.records[0].update(attrs=dict(surface="paved", width=4),
                               fields=dict(surface=observed, width=observed, paths=observed))
        self.records[1].update(fields=dict(paths=observed))
        base = source_revision.build(self.records)
        change = move(base, [.002, .001])
        change["attrs"] = dict(surface="asphalt")
        result = source_revision.build(self.records, [change], previous=base)
        authored = dict(state="authored", approved=True)
        self.assertEqual(result["objects"]["a"]["fields"],
                         dict(surface=authored, width=observed, paths=authored))
        self.assertEqual(result["objects"]["b"]["fields"]["paths"], authored)
        self.assertEqual(base["objects"]["a"]["fields"]["surface"], observed)
        self.assertEqual(self.records[0]["fields"]["surface"], observed)

    def test_locked_and_stale_targets(self):
        change = move(self.clean, [.002, .001])
        lock = edit(self.clean, "b", locked=True)
        with self.assertRaisesRegex(ValueError, "locked"):
            source_revision.build(self.records, [change, lock])
        altered = deepcopy(self.records)
        altered[1]["attrs"]["width_m"] = 8
        with self.assertRaisesRegex(ValueError, "Stale boundary"):
            source_revision.build(altered, [change])
        with self.assertRaisesRegex(ValueError, "Stale edit"):
            source_revision.build(altered, [lock])
        with self.assertRaisesRegex(ValueError, "Stale boundary"):
            source_revision.build(self.records + [road("d", 2, 5)], [change])

    def test_no_retargeting_on_split_merge_or_ambiguity(self):
        before = source_revision.build(self.records, [edit(self.clean, "a", locked=True)])
        for mapping in ({"a": ["left", "right"]}, {"a": ["merged"], "b": ["merged"]}):
            with self.assertRaisesRegex(ValueError, "Retired target a"):
                source_revision.build(self.records[1:], previous=before, lineage=mapping)
        with self.assertRaisesRegex(ValueError, "Missing target"):
            source_revision.build(self.records[1:], previous=before)
        self.records[0]["identity_review"] = "other"
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            source_revision.build(self.records, previous=before)

    def test_lineage_is_pinned_and_order_independent(self):
        prior = source_revision.build(self.records, lineage={"old": ["b", "a"]})
        self.assertEqual(prior["lineage"], {"old": ["a", "b"]})
        self.assertEqual(prior["revision"],
                         source_revision.build(self.records, previous=prior)["revision"])
        for invalid in ({"old": "a"}, {"old": ["a", "a"]}, {"one": ["two"], "two": ["one"]}):
            with self.assertRaises(ValueError):
                source_revision.build(self.records, lineage=invalid)

    def test_explicit_shared_points_only(self):
        over = dict(road("flyover", 2, 6), node_ids=[None, 6])
        rail = dict(road("rail", 2, 5), kind="railway")
        data = [road("a", 1, 2), over, rail]
        self.assertFalse(source_revision.build(data)["boundaries"])
        main = dict(road("through", 1, 3), node_ids=[1, 2, 3],
                    paths=[[[.001, 0], [.002, 0], [.003, 0]]])
        data.extend([main, road("side", 2, 4)])
        result = source_revision.build(data)
        self.assertEqual(result["boundaries"]["street:2"]["members"],
                         [["a", 1], ["side", 0], ["through", 1]])
        data[-1]["paths"][0][0][1] = .0001
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            source_revision.build(data)

    def test_dependency_failures_and_removal(self):
        for bad in (road("a", 2, 5), road("d", 2, 5, depends_on=["missing"]),
                    road("d", 2, 5, depends_on=["d"]), dict(road("d", 2, 5), node_ids=[1])):
            with self.assertRaises(ValueError):
                source_revision.build(self.records + [bad])
        trimmed = source_revision.build(self.records[1:], previous=self.clean)
        self.assertEqual(trimmed["stats"], dict(rebuilt=3, reused=2, removed=1))
        self.assertEqual(trimmed["revision"], source_revision.build(self.records[1:])["revision"])

    def test_invalid_edits(self):
        change = move(self.clean, [.002, .001])
        for invalid in ([change, change], [dict(change, approved=1)],
                        [dict(change, extra=True)], [edit(self.clean, "a")],
                        [move(self.clean, [.001, 0])], [move(self.clean, [.003, 0])],
                        [move(self.clean, [.002, 0, 10])], [move(self.clean, [False, 0])],
                        [move(self.clean, [0, 91])], [move(self.clean, [0, float("nan")])],
                        [move(self.clean, [.002, .001], "c")],
                        [change, move(self.clean, [.002, .001], "b")]):
            with self.subTest(edits=invalid), self.assertRaises(ValueError):
                source_revision.build(self.records, invalid)


if __name__ == "__main__":
    unittest.main()
