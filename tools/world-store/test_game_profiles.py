# SPDX-License-Identifier: GPL-3.0-only
"""Local game geometry keeps the measured network reproducible."""

from copy import deepcopy
import unittest

import game_profiles as game
import network_cross
import network_fit
from test_network_junction import Fixture


def dry(x, y):
    return {"ground_m": 0.}


def setup(f, surface=dry):
    for e in f.edges:
        e.update(owner=e["id"], path=[p[:2] for p in e["samples"]], issues=[],
                 observed=[p[2] for p in e["samples"]], basis=["observed"]*len(e["samples"]))
        if e["structure"] == "tunnel":
            e["layer"] = -1
    nodes = list(f.nodes.values())
    checks = network_cross.solve(nodes, f.edges, surface)
    return dict(nodes=nodes, edges=f.edges, checks=checks, junctions=f.solve())


def tracks(*, branch=False, upper=False, roof=False):
    f = Fixture()
    for key, start, end, first in (("west", "w", "joint", -240), ("east", "joint", "e", 0)):
        f.edge(key, start, end, [[i, 0., 4.] for i in range(first, first+241, 3)],
               rail=True, structure="bridge", eligible=False)
    if branch:
        f.edge("spur", "joint", "s", [[i, i, 4.] for i in range(0, 241, 3)],
               rail=True, structure="bridge", eligible=False)
    f.edge("road", "a", "b", [[-1., i, 4.6 if upper else 0.] for i in range(-30, 31, 3)],
           structure="bridge" if upper else "ground")
    if upper:
        f.edges[-1]["layer"] = 2
    if roof:
        f.edge("high", "q", "z", [[-9., i, 9.85] for i in range(-30, 31, 3)], structure="bridge")
        f.edges[-1]["layer"] = 2
    data = setup(f)
    # The fixture excludes pier placement, which is exercised separately.
    data["checks"]["supports"] = []
    return data


def tunnel():
    f = Fixture()
    for key, a, b, start in (("in", "w", "p", -180), ("bore", "p", "q", -60), ("out", "q", "e", 60)):
        f.edge(key, a, b, [[i, 0., 0.] for i in range(start, start+121, 3)],
               structure="tunnel" if key=="bore" else "ground")
    f.edge("surface", "n", "s", [[0., i, 0.] for i in range(-30, 31, 3)])
    f.turns = [["p", "in", "bore"], ["q", "bore", "out"]]
    return setup(f)


class GameProfiles(unittest.TestCase):
    def test_branch_uses_one_level_and_retains_grade_and_survey(self):
        data = tracks(branch=True)
        original = deepcopy(data)
        result, edits = game.solve(data, dry, None)
        self.assertTrue(edits)
        self.assertEqual(data, original)
        self.assertEqual((result, edits), game.solve(data, dry, None))
        joint = next(n["z"] for n in result["nodes"] if n["id"]=="joint")
        self.assertGreater(joint, 4.)
        for e, old in zip(result["edges"], original["edges"]):
            self.assertEqual(e["observed"], old["observed"])
            if e["network"] == "rail":
                p = e["samples"]
                self.assertEqual([q[2] for q in (p[:2] if e["a"]=="joint" else p[-2:])], [joint, joint])
                self.assertEqual(p[-1 if e["a"]=="joint" else 0][2], 4.)
                self.assertLessEqual(max(e["game_shift_m"]), 11.)
        network_fit.validate(result["nodes"], result["edges"])
        self.assertFalse(any({"grade_limit","grade_change","join_mismatch"} & set(e["issues"])
                             for e in result["edges"]))

    def test_offset_tapers_to_fixed_chords_at_both_ends(self):
        data = tracks()
        engine = game.patch.Engine(data, dry, None)
        edge = engine.edges["west"]
        candidate = deepcopy(edge)
        count = len(edge["samples"])
        candidate["game_shift_m"] = [0.]*count
        # A trial initially displaces the interior samples right up to both endpoints.
        for i in range(1,count-1):
            candidate["samples"][i][2] += .01
        game._fair(engine, {"west":candidate}, {}, 1.)
        self.assertGreater(candidate["game_shift_m"][count//2], 0.)
        for end in (slice(2), slice(-2,None)):
            self.assertEqual(candidate["samples"][end], edge["samples"][end])

    def test_authored_join_roof_and_total_offset_limit(self):
        data = tracks()
        self.assertTrue(game.solve(data, dry, None)[1])
        self.assertFalse(game.solve(data, dry, None, targets=set())[1])
        self.assertFalse(game.solve(data, dry, None, settings={"max_shift_m":.1})[1])
        for invalid in (True, float("inf"), float("nan"), -1., 13.):
            with self.assertRaises(ValueError):
                game.solve(data, dry, None, settings={"max_shift_m":invalid})
        next(n for n in data["nodes"] if n["id"]=="joint")["basis"] = "authored"
        self.assertFalse(game.solve(data, dry, None)[1])
        self.assertFalse(game.solve(tracks(roof=True), dry, None)[1])

    def test_lower_track_under_expressway_with_separate_game_clearance(self):
        data = tracks(upper=True)
        result, edits = game.solve(data, dry, None)
        self.assertEqual(edits[0]["op"], "lower_rail")
        self.assertLess(edits[0]["shift_m"], 0.)
        for r in result["checks"]["crossings"]:
            if r["kind"]=="road_rail":
                self.assertTrue(r["game_clear"])
                self.assertGreaterEqual(r["clearance_m"], r["game_required_m"])
                self.assertEqual(r["required_m"], 5.)
        # The same dip must not bring the deck through terrain.
        for r in data["checks"]["crossings"]:
            if r["kind"]=="terrain" and r["a"] in ("east","west"):
                r["clearance_m"] = .02
        self.assertFalse(game.solve(data, dry, None)[1])

    def test_bore_both_portals_and_surface_follow_one_cut(self):
        data = tunnel()
        before = deepcopy(data)
        result, edits = game.solve(data, dry, None)
        self.assertEqual(edits[0]["op"], "lower_bore")
        self.assertEqual(before, data)
        self.assertEqual(result["junctions"]["movements"], data["junctions"]["movements"])
        self.assertFalse(any(r["status"]=="conflict" for r in result["checks"]["crossings"]))
        for site in result["junctions"]["patches"]:
            self.assertTrue(all(z<-4.8 for x,y,z in site["vertices_m"]))
        self.assertLess(game.terrain_surface(result, dry)(-75.,0.)["ground_m"], -2.)
        self.assertEqual(game.terrain_surface(result, dry)(-75.,20.), dry(0.,0.))
        data["edges"][0]["basis"][10] = "authored"
        self.assertFalse(game.solve(data, dry, None)[1])

    def test_bank_cut_stays_local_and_never_moves_water(self):
        f = Fixture()
        f.edge("bridge", "a", "b", [[i, 0., .45] for i in range(-30,31,3)], structure="bridge")
        original = setup(f)
        data, edits = game.solve(original, dry, None)
        self.assertEqual(edits[0]["op"], "game_bank_cut")
        terrain = game.terrain_surface(data, dry)
        self.assertLess(terrain(0.,0.)["ground_m"], -.3)
        self.assertEqual(terrain(0.,20.), dry(0.,0.))
        def river(x,y):
            return {"water":"river", "level_m":.1}
        self.assertEqual(game.terrain_surface(data,river)(0.,0.), river(0.,0.))
        self.assertFalse(game.solve(original, dry, None, settings={"terrain_cut_m":.1})[1])

    def test_fill_only_keeps_known_ground(self):
        stamp = dict(x=0.,y=0.,radius_m=3.,blend_m=2.,fill_only=True,fill_m=-2.,ceiling_m=-1.)
        data = dict(edges=[], checks=dict(crossings=[dict(game_relief=[stamp])]))
        self.assertEqual(game.terrain_surface(data,dry)(0.,0.), dry(0.,0.))
        missing = lambda x,y: dict(ground_m=None)
        self.assertEqual(game.terrain_surface(data,missing)(0.,0.)["ground_m"], -2.)

    def test_lift_slides_a_free_post_away_from_the_road(self):
        f = Fixture()
        f.edge("span", "a", "b", [[i, 0., 7.] for i in range(-300,301,3)],
               rail=True, structure="bridge", eligible=False)
        f.edges[-1]["layer"] = 2
        f.edge("lower", "c", "d", [[0.,i,7.] for i in range(-60,61,3)], structure="bridge")
        data = setup(f)
        data["checks"]["supports"] = [
            dict(edge="span", s_m=x+300., x=x, y=0., top_m=5.8, foot_m=0., basis="candidate", width_m=1.3)
            for x in (-22., 0., 22.)]
        result, edits = game.solve(data, dry, None)
        moved, = edits[0]["relocated"]
        self.assertEqual(moved["from_m"], 300.)
        self.assertGreater(abs(moved["to_m"]-300.), 3.)
        self.assertEqual(result["checks"]["supports"][1]["s_m"], moved["to_m"])
        data["checks"]["supports"][1]["basis"] = "survey"
        self.assertFalse(game.solve(data, dry, None)[1])
