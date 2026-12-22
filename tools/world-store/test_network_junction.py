# SPDX-License-Identifier: GPL-3.0-only
"""Invented junctions for the offline map producer and the independent Studio reader."""

from copy import deepcopy
import math
import os
from pathlib import Path
import sys
import unittest

import network_junction


class Fixture:
    def __init__(self):
        self.nodes, self.edges, self.turns = {}, [], []

    def edge(self, name, a, b, path, *, width=4, lanes=1, direction="forward", rail=False,
             attrs=None, structure="ground", eligible=True, crossfall=0.):
        kind = "rail" if rail else "road"
        for nid, (x, y, z) in ((a, path[0]), (b, path[-1])):
            self.nodes[nid] = dict(id=nid, x=x, y=y, z=z, network=kind)
        samples = [list(p)+[width, crossfall] for p in path]
        distances = [0.]
        for p, q in zip(path, path[1:]):
            distances.append(distances[-1]+math.dist(p[:2], q[:2]))
        self.edges.append(dict(id=name, a=a, b=b, network=kind, width_m=width, lanes=lanes,
                               direction=direction, layer=int(structure == "bridge"), attrs=attrs or {},
                               material="asphalt", structure=structure, eligible=eligible,
                               samples=samples, s_m=distances, basis=["inferred"]*len(samples)))

    def solve(self, **kwargs):
        return network_junction.solve(list(self.nodes.values()), self.edges, self.turns, **kwargs)


def tee():
    f = Fixture()
    f.edge("west", "w", "c", [[-25, 0, 2], [0, 0, 3]], width=6, lanes=2, direction="both",
           crossfall=.01)
    f.edge("north", "c", "n", [[0, 0, 3], [0, 18, 3]], width=6, lanes=2, direction="both")
    f.edge("east", "c", "e", [[0, 0, 3], [20, 0, 4]], width=6, lanes=2, direction="both")
    f.turns = [["c", "west", "north"], ["c", "north", "east"], ["c", "west", "east"]]
    return f


def split_merge():
    f = Fixture()
    f.edge("entry", "w", "s", [[-20, 0, 0], [0, 0, 0]], lanes=2, width=6,
           attrs={"turn:lanes": "left|right"})
    for name, y in (("upper", 18), ("lower", -18)):
        f.edge(name, "s", "m", [[0, 0, 0], [20, y, 0], [40, 0, 0]],
               attrs={"highway": "motorway_link"})
        f.turns.extend([["s", "entry", name], ["m", name, "exit"]])
    f.edge("exit", "m", "e", [[40, 0, 0], [60, 0, 0]])
    return f


def circle():
    f = Fixture()
    sites = [[0, 20, 0], [20, 0, 0], [0, -20, 0], [-20, 0, 0]]
    for i, p in enumerate(sites):
        j = (i+1) % len(sites)
        k, n = "arm"+str(i), "arm"+str(j)
        f.edge(k, k, n, [p, sites[j]], attrs={"junction": "roundabout"})
        f.turns.append([n, k, n])
    return f


def overpass():
    f = Fixture()
    f.edge("lower", "s", "n", [[0, -30, 0], [0, 30, 0]])
    f.edge("flyover", "w", "e", [[-30, 0, 8], [30, 0, 8]], structure="bridge")
    return f


class JunctionTests(unittest.TestCase):
    def test_all_arms_trimmed_to_one_patch_only_permitted_turns(self):
        f = tee()
        source = deepcopy(f.edges)
        result = f.solve()
        self.assertEqual(f.edges, source)
        self.assertEqual(result["issues"], [])
        self.assertEqual(result["movements"], sorted(f.turns))
        patch, = result["patches"]
        self.assertEqual((len(patch["turns"]), len(patch["ports"])), (3, 6))
        self.assertEqual(len(result["runs"]), 6)
        for run in result["runs"]:
            self.assertEqual(run["samples"][0][3], 3.)
            self.assertTrue(all(math.hypot(*p[:2]) > 1 for p in run["samples"]))
        self.assertGreater(result["trims"]["west"][1], 0)
        west = next(r for r in result["runs"] if r["edge"] == "west" and r["direction"] == "forward")
        self.assertEqual(west["samples"][0][:3], [-25, 1.5, 1.985])
        f.edges.reverse()
        f.turns.reverse()
        self.assertEqual(f.solve(), result)
        f.edge("remote", "a", "b", [[120, 50, 0], [140, 50, 0]])
        self.assertEqual(f.solve()["patches"], [patch])

    def test_split_merge_lane_tags_and_restricted_exit(self):
        f = split_merge()
        answer = f.solve()
        self.assertEqual(answer["movements"], sorted(f.turns))
        split = next(p for p in answer["patches"] if p["node"] == "s")
        self.assertEqual(split["turn_basis"], ["turn_tag", "turn_tag"])
        self.assertEqual([t[1] for t in split["turns"]], [1, 0])
        f.edges[1]["eligible"] = False
        self.assertEqual(f.solve()["movements"], [["m", "lower", "exit"], ["s", "entry", "lower"]])
        f.edges[0]["attrs"]["turn:lanes"] = "left|left"
        self.assertEqual(f.solve()["movements"], [["m", "lower", "exit"]])

    def test_asymmetric_lane_counts_keep_the_whole_road_centered(self):
        f = Fixture()
        f.edge("main", "w", "c", [[-30, 0, 0], [0, 0, 0]], width=9, lanes=3, direction="both",
               attrs={"lanes:forward": "2", "turn:lanes:forward": "through|right"})
        f.edge("south", "c", "s", [[0, 0, 0], [0, -20, 0]])
        f.turns = [["c", "main", "south"]]
        answer = f.solve()
        forward, backward = [r for r in answer["runs"] if r["edge"] == "main"]
        self.assertEqual((forward["lanes"], backward["lanes"]), (2, 1))
        self.assertEqual(forward["lane_basis"], "directional")
        self.assertEqual(forward["samples"][0][1], 1.5)
        self.assertEqual(backward["samples"][-1][1], -3.)
        self.assertEqual(answer["patches"][0]["turns"][0][1], 1)

    def test_loop_and_overpass_have_no_shortcuts(self):
        f = circle()
        self.assertEqual(f.solve()["movements"], sorted(f.turns))
        g = overpass()
        result = g.solve()
        self.assertEqual(result["patches"], [])
        self.assertEqual(result["movements"], [])
        self.assertEqual(sorted(obj["build"]["id"] for obj in result["scene"]["objects"]),
                         ["bridge_v1", "road_v1", "road_v1"])

    def test_ambiguous_or_incomplete_inputs_never_grant_a_turn(self):
        f = tee()
        f.edges[2]["samples"][1][2] = None
        self.assertEqual(f.solve()["movements"], [["c", "west", "north"]])
        f.edges[1]["direction"] = "unknown"
        self.assertEqual(f.solve()["movements"], [])
        f.edges.append(f.edges[0])
        with self.assertRaises(ValueError):
            f.solve()
        f = Fixture()
        for nid in ("a", "b"):
            f.edge(nid, "c", nid, [[0, 0, 0], [10, 0, 0]], direction="both")
        f.turns = [["c", "a", "b"]]
        result = f.solve()
        self.assertEqual(result["movements"], [])
        self.assertIn("coincident_arms", {issue["code"] for issue in result["issues"]})

    def test_simplification_protects_anchors_and_vertical_stations(self):
        pts = [[i, 0, 0, 5, 0] for i in range(8)]
        pts[4][2] = .1
        result = network_junction._simplify(pts, {(1, 0)}, .35)
        self.assertIn(pts[1], result)
        self.assertIn(pts[4], result)
        self.assertLess(len(result), len(pts))


STUDIO = os.environ.get("JH_STUDIO_ROOT")


@unittest.skipUnless(STUDIO and sys.version_info >= (3, 11), "Set JH_STUDIO_ROOT with Python 3.11+")
class StudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import authoring
        cls.addClassCleanup(setattr, sys, "path", sys.path.copy())
        cls.kit = authoring.open_studio(Path(STUDIO))[3]

    def test_reader_enforces_pavement_ownership_and_lane_turns(self):
        from scene_records import prepare
        for f in (tee(), split_merge(), circle(), overpass()):
            with self.subTest(edges=[e["id"] for e in f.edges]):
                answer = f.solve(kit=self.kit)
                self.assertEqual(answer["issues"], [])
                _, ctx = prepare(answer["scene"], self.kit)
                runs = {r["id"]: r["edge"] for r in answer["runs"]}
                transitions = {(runs[t["from_run"]], runs[t["to_run"]]) for t in ctx.movements}
                self.assertEqual(transitions, {(a, b) for _, a, b in f.turns})
                self.assertEqual(len(ctx.patches), len(answer["patches"]))

    def test_both_strips_share_the_exact_right_edge_through_a_curve(self):
        from scene_records import prepare
        f = Fixture()
        f.edge("bend", "a", "b", [[0, 0, 0], [5, 0, 0], [10, .2, .5], [15, 1, 1], [20, 2, 1.5]],
               direction="both", lanes=2, width=6, crossfall=.02)
        answer = f.solve(kit=self.kit)
        _, ctx = prepare(answer["scene"], self.kit)
        a, b = (ctx.runs[r["id"]] for r in answer["runs"])
        self.assertEqual([p[-1] for p in a.sections], [p[-1] for p in reversed(b.sections)])

    def test_long_track_with_exact_shared_ports_and_level_rail_crossing(self):
        from scene_records import prepare
        f = Fixture()
        f.edge("rail", "a", "b", [[3*i, 0, 1] for i in range(1100)], rail=True, attrs={"gauge": "1067"})
        f.edge("lower", "s", "n", [[10, -20, 1], [10, 20, 1]])
        pair = dict(a="rail", b="lower", kind="road_rail", status="at_grade")
        answer = f.solve(kit=self.kit, crossings=[pair])
        self.assertIsNotNone(answer["scene"])
        _, ctx = prepare(answer["scene"], self.kit)
        self.assertGreater(len(ctx.runs), 2)
        self.assertTrue(all(m["network"] == "rail" for m in ctx.movements))
        self.assertEqual(len(ctx.crossings), 1)
