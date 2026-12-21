# SPDX-License-Identifier: GPL-3.0-only
"""In-memory routing, survey coverage and authoring guards for the network compiler."""

from copy import deepcopy
import unittest

import network
import network_examples
import network_fit
import network_graph
import source_area
import source_inputs
from world_store import encode


def inputs(name="through"):
    return network_examples.examples()[name]["inputs"]


def owners(data):
    return {e["owner"]: e for e in data["edges"]}


def route(data, start, end):
    edges = owners(data)
    return network_graph.route(data["edges"], data["movements"], edges[start]["id"], edges[end]["id"])


def survey(source, window, west, east):
    bbox = []
    for point in ([west, -100., 0.], [east, 100., 0.]):
        bbox.extend(source_area.to_global(source["frame"], point)[:2])
    return dict(deepcopy(source["shots"][0]), bbox=bbox, window=window)


def fitted(data):
    network_fit.fit(data["nodes"], data["edges"], lambda x, y: 0.)
    data["junctions"] = dict(movements=deepcopy(data["movements"]))
    return data


class NetworkGraph(unittest.TestCase):
    def test_two_overlapping_surveys_keep_one_owner_and_count_each_meter_once(self):
        source = inputs()
        source["boxes"] = [[-48, -1, 10, 1], [-10, -1, 36, 1]]
        source["shots"] = [survey(source, "left", -48, 10), survey(source, "right", -10, 36)]
        data = network.graph(source)
        self.assertEqual(len(data["edges"]), 2)
        self.assertEqual(len(data["nodes"]), 3)
        self.assertEqual(sum(e["core_m"] for e in data["edges"]), 84.)
        self.assertEqual(owners(data)["east"]["path"][-1], [48., 0.])
        self.assertEqual({n["end"] for n in data["nodes"] if "end" in n}, {"outside"})
        self.assertEqual(len(route(data, "west", "east")), 2)
        source["shots"].reverse()
        self.assertEqual(data, network.graph(source))

    def test_interior_intersection_splits_a_repeated_owner_once_per_approach(self):
        source = inputs("tee")
        source["rules"] = []
        west = source["objects"]["west"]
        east = source["objects"].pop("east")
        west["node_ids"].append(east["node_ids"][-1])
        west["paths"][0].append(east["paths"][0][-1])
        source["shots"].append(deepcopy(source["shots"][0]))
        data = network.graph(source)
        self.assertEqual(len(data["nodes"]), 4)
        self.assertEqual(sum(n["kind"] == "junction" for n in data["nodes"]), 1)
        self.assertEqual(len([e for e in data["edges"] if e["owner"] == "west"]), 2)
        self.assertEqual(len(data["movements"]), 4)
        self.assertEqual(len({e["id"] for e in data["edges"]}), 3)

    def test_conflicting_profiles_leave_only_disputed_heights_unknown(self):
        source = inputs()
        other = deepcopy(source["shots"][0])
        other["features"][0]["profile"][0][2] = 7.
        source["shots"].append(other)
        data = network.graph(source)
        west = owners(data)["west"]
        self.assertEqual(west["observed"], [None, 0.])
        self.assertIn("profile_conflict", west["warnings"])
        source["shots"].reverse()
        self.assertEqual(data, network.graph(source))

    def test_same_ref_at_different_positions_withholds_both_edges(self):
        source = inputs()
        source["objects"]["east"]["paths"][0][0][0] += .00005
        data = network.graph(source)
        self.assertEqual(len(data["nodes"]), 4)
        self.assertEqual(sum(n.get("end") == "unresolved" for n in data["nodes"]), 2)
        self.assertTrue(all(not e["verified"] and not e["eligible"] for e in data["edges"]))
        self.assertIsNone(route(data, "west", "east"))

    def test_same_position_with_separate_refs_cannot_join(self):
        source = inputs()
        source["objects"]["east"]["node_ids"][0] = 999
        data = network.graph(source)
        self.assertEqual(len(data["nodes"]), 4)
        self.assertTrue(all(n["end"] == "genuine" for n in data["nodes"]))
        self.assertFalse(data["movements"])
        self.assertIsNone(route(data, "west", "east"))

    def test_reverse_one_way_access_and_conflicts(self):
        source = inputs()
        for obj in source["objects"].values():
            obj["attrs"]["oneway"] = "-1"
        data = network.graph(source)
        self.assertTrue(all(e["direction"] == "reverse" for e in data["edges"]))
        self.assertTrue(route(data, "east", "west"))
        self.assertIsNone(route(data, "west", "east"))
        west = source["objects"]["west"]
        west["attrs"]["access"] = "private"
        data = network.graph(source)
        self.assertIsNone(route(data, "east", "west"))
        self.assertIn("restricted", [n.get("end") for n in data["nodes"]])
        del west["attrs"]["access"]
        west["conflicts"] = ["oneway"]
        self.assertFalse(owners(network.graph(source))["west"]["eligible"])

    def test_crossed_lines_do_not_connect_levels_or_transfer_to_rail(self):
        data = network.graph(inputs("ramp"))
        self.assertEqual(len(route(data, "enter", "leave")), 3)
        self.assertIsNone(route(data, "enter", "below"))
        self.assertIsNone(route(data, "below", "leave"))
        # Inject a shortcut into both logical and solved lists to check endpoint validation.
        ramp, below = (owners(data)[name] for name in ("ramp", "below"))
        data["movements"].append([ramp["b"], ramp["id"], below["id"]])
        with self.assertRaisesRegex(ValueError, "directed movement"):
            network.audit(fitted(data))
        source = inputs("level_rail")
        data = network.graph(source)
        self.assertTrue(route(data, "west", "east"))
        self.assertIsNone(route(data, "east", "track"))
        self.assertFalse(owners(data)["track"]["eligible"])

    def test_blocked_turn_and_disputed_versions(self):
        source = inputs("tee")
        data = network.graph(source)
        self.assertTrue(route(data, "south", "west"))
        self.assertIsNone(route(data, "south", "east"))
        self.assertEqual(data["turns"]["applied"], [1])
        row = source["rules"][0]
        changed = dict(row, rule="only_right_turn")
        variants = {1: {encode(v): v for v in (row, changed)}}
        source["rules"], source["disputed_turns"] = network.reconcile_turns(variants)
        data = network.graph(source)
        self.assertEqual(data["disputed_turns"], [1])
        self.assertEqual(data["turns"]["unresolved"], [1])
        self.assertEqual(len(data["turns"]["blocked"]), 2)
        self.assertTrue(route(data, "west", "east"))
        self.assertIsNone(route(data, "south", "west"))
        self.assertIsNone(route(data, "south", "east"))

    def test_missing_turn_survey_withholds_only_uncovered_movements(self):
        source = inputs()
        source["shots"] = [survey(source, "missing", -60, 60)]
        source["missing_turns"] = ["missing"]
        data = network.graph(source)
        self.assertFalse(data["turns"]["available"])
        self.assertEqual(len(data["outside_turns"]), 1)
        self.assertIsNone(route(data, "west", "east"))
        fitted(data)["junctions"]["movements"] = data["outside_turns"]
        with self.assertRaisesRegex(ValueError, "forbidden"):
            network.audit(data)
        source["shots"].append(survey(source, "known", 2, 40))
        source["boxes"] = [[-1, -1, 1, 1]]
        self.assertFalse(network.graph(source)["movements"])
        source["shots"].append(survey(source, "overlap", -2, 2))
        source["boxes"] = [[10, -1, 20, 1]]
        data = network.graph(source)
        self.assertTrue(route(data, "west", "east"))
        self.assertFalse(data["outside_turns"])

    def test_source_ref_count_and_geographic_extent_guards(self):
        source = inputs()
        source["objects"]["east"]["node_ids"].pop()
        with self.assertRaisesRegex(ValueError, "node count"):
            network.graph(source)
        with self.assertRaisesRegex(ValueError, "distant"):
            network_graph.frame_for([[139., 35., 139.01, 35.01], [140., 36., 140.01, 36.01]])


class NetworkEdits(unittest.TestCase):
    def setUp(self):
        source = inputs("tee")
        self.revision = source_inputs.digest(source)
        self.data = network.graph(source)
        self.ident = owners(self.data)["south"]["id"]
        self.edit = dict(schema="jh.network_edit.v1", input=self.revision)

    def test_author_stations_and_closure_cannot_be_reopened_by_the_scene(self):
        turn = next(row for row in self.data["movements"] if row[1] == self.ident)
        patch = dict(sections=[[12, 4, .02]], anchors=[[12, .1]])
        network.amend(self.data, dict(self.edit, edges={self.ident: patch}, closed=[turn]),
                      self.revision)
        self.assertIsNone(route(self.data, "south", "west"))
        self.assertTrue(route(self.data, "west", "east"))
        fitted(self.data)
        south = owners(self.data)["south"]
        i = south["s_m"].index(12.)
        self.assertEqual(south["samples"][i][2:], [.1, 4., .02])
        self.assertEqual(south["basis"][i], "authored")
        self.assertEqual(network.audit(self.data)["blocked"], 2)
        self.data["junctions"]["movements"].append(turn)
        with self.assertRaisesRegex(ValueError, "forbidden"):
            network.audit(self.data)

    def test_reject_stale_unknown_malformed_or_already_blocked_edits(self):
        blocked = self.data["turns"]["blocked"][0][:3]
        changes = [dict(input="stale"), dict(opened=[blocked]), dict(closed=[blocked]),
                   dict(edges={"missing": {}})]
        for patch in (dict(direction="both"), dict(sections=[[0, -1, 0]]),
                      dict(sections=[[10, 3, .3]]), dict(anchors=[[4, .2], [4, .3]]),
                      dict(anchors=[[0, float("nan")]])):
            changes.append(dict(edges={self.ident: patch}))
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ValueError):
                network.amend(deepcopy(self.data), dict(self.edit, **change), self.revision)

    def test_audit_reports_lost_turns_and_rejects_reversed_or_split_seams(self):
        data = fitted(self.data)
        missing = data["junctions"]["movements"].pop()
        self.assertEqual(network.audit(data)["missing"], [missing])
        owner = owners(data)["south"]
        owner["direction"] = "reverse"
        with self.assertRaisesRegex(ValueError, "directed movement"):
            network.audit(data)
        owner["direction"] = "forward"
        owner["samples"][-1][2] += .01
        with self.assertRaisesRegex(ValueError, "endpoint"):
            network.audit(data)


if __name__ == "__main__":
    unittest.main()
