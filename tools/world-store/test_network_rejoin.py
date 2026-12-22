# SPDX-License-Identifier: GPL-3.0-only
"""Local reconstruction trials with invented geometry and the real Studio reader."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest

import authoring
import network_rejoin
from test_network_junction import Fixture, tee


ROOT = Path(authoring.__file__).resolve().parents[2]


def constrained():
    f = Fixture()
    f.edge("entry", "w", "c", [(-14, 0, 0), (0, 0, 0)], width=6)
    f.edge("east", "c", "e", [(0, 0, 0), (8, 0, 0)], width=6)
    f.edge("north", "c", "n", [(0, 0, 0), (0, 5, 0)], width=10)
    f.edge("outside_n", "n", "nn", [(0, 5, 0), (0, 22, 0)], width=10)
    f.edge("outside_e", "e", "ee", [(8, 0, 0), (22, 0, 0)], width=6)
    f.turns = [["c", "entry", "east"], ["c", "entry", "north"],
               ["n", "north", "outside_n"], ["e", "east", "outside_e"]]
    return f


def case(f, kit=None):
    return dict(name="network", nodes=list(f.nodes.values()), edges=f.edges,
                movements=f.turns, junctions=f.solve(kit=kit), checks=dict(crossings=[]))


class Reconstruction(unittest.TestCase):
    def test_existing_scene_is_unchanged(self):
        data = case(tee())
        result, report = network_rejoin.repair(data, None)
        self.assertEqual(data["junctions"], result)
        self.assertFalse(report["attempts"])

    def test_bad_cuts_are_not_accepted(self):
        f = constrained()
        for pair in ([4, 4], [-1, 0], [float("nan"), 0], [1]):
            with self.assertRaises(ValueError):
                f.solve(repairs={"east": pair})

    def test_lane_exclusion_remains_closed(self):
        f = constrained()
        f.edges[0]["attrs"]["turn:lanes"] = "left"
        result, _ = network_rejoin.repair(case(f), None)
        self.assertIn(["c", "entry", "north"], result["movements"])
        self.assertNotIn(["c", "entry", "east"], result["movements"])

    def test_crossing_is_excluded_from_cut_trials(self):
        data = case(constrained())
        data["checks"]["crossings"] = [dict(status="at_grade", a="east", b="track", kind="road_rail")]
        result, report = network_rejoin.repair(data, None)
        self.assertFalse(report["accepted"])
        self.assertEqual(data["junctions"], result)

    def test_a_regression_in_prior_routes_aborts_publication(self):
        data = case(tee())
        data["edges"][0]["eligible"] = False
        with self.assertRaisesRegex(ValueError, "final network validation"):
            network_rejoin.repair(data, None)


@unittest.skipUnless(sys.version_info >= (3, 11) and (ROOT/"tools/world-builder/builder.py").exists(),
                     "Requires Building Studio and Python 3.11+")
class StudioTrials(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(setattr, sys, "path", sys.path.copy())
        cls.kit = authoring.open_studio(ROOT)[3]

    def test_borrow_length_only_from_the_available_approach(self):
        from scene_records import validate
        data = case(constrained(), self.kit)
        original = deepcopy(data)
        result, report = network_rejoin.repair(data, self.kit)
        validate(result["scene"], self.kit)
        self.assertEqual(original, data)
        self.assertEqual(report["recovered"], 2)
        self.assertEqual(result["movements"], sorted(data["movements"]))
        prior = {p["node"]:p for p in data["junctions"]["patches"]}
        after = {p["node"]:p for p in result["patches"]}
        for node in ("e", "n"):
            self.assertEqual(prior[node], after[node])
        self.assertEqual((result, report), network_rejoin.repair(data, self.kit))

    def test_folded_strip_can_retain_a_bend_without_dropping_observations(self):
        f = Fixture()
        f.edge("main", "a", "b", [(-20, 0, 0), (-3, 0, 0), (-.4, 0, 0), (0, .4, 0),
                                  (0, 3, 0), (0, 20, 0)], width=6)
        f.edge("out", "b", "c", [(0, 20, 0), (0, 40, 0)], width=6)
        f.turns = [["b", "main", "out"]]
        data = case(f, self.kit)
        self.assertEqual(data["junctions"]["movements"], [])
        result, report = network_rejoin.repair(data, self.kit)
        self.assertEqual(result["movements"], f.turns)
        self.assertEqual(report["accepted"][0]["kind"], "strip")
        f.edges[0]["basis"] = ["observed"]*6
        fixed, report = network_rejoin.repair(case(f, self.kit), self.kit)
        self.assertEqual(fixed["movements"], [])
        self.assertEqual(report["accepted"], [])
        self.assertEqual(report["remaining"], 1)

    def test_updated_patch_must_not_cover_its_neighbor(self):
        def square(x,z):
            row = dict(vertices_m=[[x,0,z],[x+1,0,z],[x+1,1,z],[x,1,z]],
                       triangles=[[0,1,2],[0,2,3]])
            return row,network_rejoin._box(row)
        known = dict(other=square(0,0))
        self.assertFalse(network_rejoin._room(dict(here=square(.999,0)),known))
        self.assertTrue(network_rejoin._room(dict(here=square(1,0)),known))
        self.assertTrue(network_rejoin._room(dict(here=square(.5,8)),known))
