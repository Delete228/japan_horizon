# SPDX-License-Identifier: GPL-3.0-only
"""Exercise movement rules and the restriction cache without a live provider."""

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import context_layers
import movements
from world_store import encode


BOX = (139, 35, 139.004, 35.004)


def fixture():
    nodes = [dict(id=key, osm_id=i, kind="junction") for i, key in enumerate("abcd", 1)]
    edges = [dict(id=key, feature=i, a=a, b=b, direction="forward", access="unknown",
                  verified=True, conditional=False)
             for i, (key, a, b) in enumerate([("in", "a", "b"), ("out", "b", "c"), ("side", "b", "d")])]
    return dict(nodes=nodes, edges=edges, stats={}), [dict(id=f"s/way/{i}") for i in (10, 20, 30)]


def relation(rule="only_straight_on", via=("node", 2), qualified=False, to=20):
    return dict(id=5, rule=rule, qualified=qualified,
                members=[("way", 10, "from"), (*via, "via"), ("way", to, "to")])


class MovementTests(unittest.TestCase):
    def test_only_and_no_turn_with_evidence(self):
        for rule, permitted, blocked in [("only_straight_on", "out", "side"),
                                          ("no_left_turn", "side", "out")]:
            graph, features = fixture()
            movements.build(graph, features, [relation(rule)])
            self.assertEqual(graph["movements"], [["b", "in", permitted]])
            self.assertEqual(graph["turns"]["blocked"], [["b", "in", blocked, [5]]])
            self.assertEqual(graph["turns"]["applied"], [5])

    def test_reverse_and_unknown_or_conditional_access(self):
        graph, features = fixture()
        graph["edges"][0].update(a="b", b="a", direction="reverse")
        graph["edges"][2].update(conditional=True)
        movements.build(graph, features, None)
        self.assertEqual(graph["movements"], [["b", "in", "out"]])
        self.assertFalse(graph["turns"]["available"])
        for field in (dict(access="restricted"), dict(verified=False), dict(direction="unknown")):
            graph, features = fixture()
            graph["edges"][0].update(**field)
            movements.build(graph, features, [])
            self.assertEqual(graph["movements"], [])
            self.assertTrue(graph["turns"]["available"])

    def test_keep_turns_at_via_ways_and_qualified_rules_under_review(self):
        graph, features = fixture()
        movements.build(graph, features, [relation(via=("way", 20), to=40)])
        self.assertEqual(graph["movements"], [["b", "in", "side"]])
        self.assertEqual(graph["turns"]["unresolved"], [5])
        movements.build(graph, features, [relation(qualified=True)])
        self.assertFalse(graph["movements"])
        self.assertEqual(graph["turns"]["unresolved"], [5])
        movements.build(graph, features, [relation(via=("node", 999))])
        self.assertEqual(len(graph["movements"]), 2)
        self.assertEqual(graph["turns"]["unresolved"], [5])

    def test_no_turns_across_grade_conflicts_boundaries_or_back_over_one_edge(self):
        for patch_node in (dict(grade_conflict=True), dict(position_conflict=True), dict(kind="boundary")):
            graph, features = fixture()
            graph["nodes"][1].update(**patch_node)
            graph["edges"][0].update(direction="both")
            movements.build(graph, features, [])
            self.assertFalse(graph["movements"])
        graph, features = fixture()
        graph["edges"][0].update(direction="both")
        features[1] = features[0]
        movements.build(graph, features, [relation("no_u_turn", to=10)])
        self.assertEqual(len(graph["movements"]), 2)
        self.assertNotIn(["b", "in", "in"], graph["movements"])

    def test_save_verify_and_restore_rules_offline(self):
        response = dict(osm3s={"timestamp_osm_base": "snapshot"}, elements=[
            dict(id=1, tags={"restriction": "only_left_turn", "restriction:motorcar": "no_left_turn"},
                 members=[dict(type="way", ref=10, role="from")])])

        def download(url, path, limit):
            path.write_text(encode(response))

        with TemporaryDirectory() as temp, patch("acquire._Downloads.get", side_effect=download) as get:
            root = Path(temp)
            self.assertEqual(movements.load(root, BOX, str, False), (None, {}))
            rows, credits = movements.load(root, BOX, str, True)
            self.assertEqual(rows[0]["rule"], "no_left_turn")
            self.assertEqual(credits[movements.SOURCE]["version"], "snapshot")
            self.assertEqual(movements.load(root, BOX, str, False)[1], credits)
            get.assert_called_once()
            with closing(context_layers.connect(root)) as db, db:
                db.execute("UPDATE windows SET data='[]'")
            with self.assertRaisesRegex(ValueError, "Damaged restriction"):
                movements.load(root, BOX, str, False)
        with self.assertRaises(ValueError):
            movements.read(dict(remark="timeout", **response))


if __name__ == "__main__":
    unittest.main()
