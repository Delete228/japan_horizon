# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic frame, polygon, route and approach tests."""

from copy import deepcopy
import math
import unittest

import source_area as area


def line(*points):
    return dict(type="LineString", coordinates=points)


def polygon(*rings):
    return dict(type="Polygon", coordinates=rings)


def box(lo, hi):
    return [[lo, lo], [hi, lo], [hi, hi], [lo, hi], [lo, lo]]


def feature(name, path, kind="street", **extra):
    return dict(world_id=name, paths=[path], kind=kind, attrs={}, **extra)


class Frames(unittest.TestCase):
    def test_east_north_up_across_grids(self):
        a = area.make_frame([139.77, 35.70, 20])
        b = area.make_frame([139.32, 35.66, 50])
        shared = [139.771, 35.701, 25]
        p, q = area.to_local(a, shared), area.to_local(b, shared)
        self.assertAlmostEqual(p[0], 90.5, delta=.1)
        self.assertAlmostEqual(p[1], 111, delta=.1)
        self.assertAlmostEqual(p[2], 5, delta=.01)
        self.assertLess(math.dist(area.transform(a, b, p), q), 1e-7)
        self.assertLess(math.dist(area.to_global(b, q), shared), 1e-7)
        speed = [17., -4., 0.]
        rotated = area.transform(a, b, speed, vector=True)
        self.assertAlmostEqual(math.hypot(*speed), math.hypot(*rotated))
        self.assertLess(math.dist(area.transform(b, a, rotated, vector=True), speed), 1e-10)
        self.assertEqual(area.transform(a, b, [0, 0, 0], vector=True), [0., 0., 0.])

    def test_no_implicit_height_or_datum_conversion(self):
        frame = area.make_frame([0, 0, 0])
        for target in (dict(frame, vertical="unknown"), dict(frame, horizontal="other")):
            with self.assertRaises(ValueError):
                area.transform(frame, target, [1, 2, 3])
        for p in ([1, 2], [0, 0, math.nan], [0, 92, 0]):
            with self.assertRaises(ValueError):
                area.to_local(frame, p)


class Areas(unittest.TestCase):
    def test_holes_containment_crossing_and_ownership(self):
        rows = [feature("shell", box(-.001, .004), "building"),
                feature("hole", box(.0014, .0016), "building"),
                feature("cross", [[-.001, .0015], [.004, .0015]]),
                feature("touch", [[.003, .003], [.004, .004]]),
                feature("loop", box(-.001, .004)),
                feature("at_hole", [[.002, .0015]], "tree"),
                feature("inside", [[.0005, .001, 45]], "tree")]
        before = deepcopy(rows)
        shape = polygon(box(0, .003), box(.001, .002))
        result = area.select(rows, shape, 0)
        self.assertEqual(result["core"], ["at_hole", "cross", "inside", "shell", "touch"])
        self.assertEqual(result["context"], [])
        self.assertEqual(area.select(reversed(rows), shape, 0), result)
        self.assertIn("hole", area.select(rows, shape, 50)["context"])
        self.assertEqual(rows, before)

    def test_route_uses_true_margin_and_no_bounding_box_shortcut(self):
        route = line([139, 35], [139.01, 35], [139.01, 35.01])
        rows = [feature("outside", [[139.005, 35.005]], "tree"),
                feature("near", [[139.005, 35.0009]], "tree"),
                feature("far", [[139.005, 35.001]], "tree"),
                feature("terminal", [[139.01, 35.01]], "tree"),
                feature("across", [[139.005, 34.999], [139.005, 35.003]]),
                feature("parallel", [[138.99, 34.9995], [139.02, 34.9995]])]
        result = area.select(rows, route, 100)
        self.assertEqual(result["core"], ["across", "terminal"])
        self.assertEqual(result["context"], ["near", "parallel"])

    def test_junction_expands_to_height_anchors_only(self):
        a, b, c, d, e = [[v*.0001, 0] for v in (0, 1, 2, 3, 4)]
        rows = [feature("main", [a, b], node_ids=[1, 2]),
                feature("branch", [b, c], node_ids=[2, 3], profile=[[*c, 4]]),
                feature("behind", [c, d], node_ids=[3, 4]),
                feature("turn", [b, [b[0], .001]], node_ids=[2, 7]),
                feature("above", [b, d], node_ids=[5, 4]),
                feature("rail", [b, e], "railway", node_ids=[2, 6])]
        route = line([0, -.001], [0, .001])
        result = area.select(rows, route, 5)
        self.assertEqual(result["core"], ["main"])
        self.assertEqual(result["expanded"], ["branch", "turn"])
        self.assertEqual(result["context"], result["expanded"])
        self.assertEqual(result["anchors"], [dict(kind="street", node_id=3)])
        self.assertEqual(result["unresolved"], [dict(world_id="turn", reason="open_end", node_id=7)])
        self.assertEqual(result, area.select(reversed(rows), route, 5))
        rows[1]["profile"].append([*b, 8])
        rows[0]["profile"] = [[*b, 3]]
        conflict = area.select(rows, route, 5)
        self.assertFalse(conflict["expanded"])
        self.assertEqual(conflict["unresolved"][0]["reason"], "conflict")

    def test_conflict_inside_query_and_incomplete_evidence(self):
        main = feature("main", [[-.001, 0], [0, 0], [.001, 0]], node_ids=[1, 2, 3])
        over = feature("bridge", [[0, -.001], [0, 0], [0, .001]], node_ids=[4, 2, 6])
        over["attrs"] = {"bridge": "yes", "layer": "1"}
        unknown = feature("unknown", [[0, 0], [.001, .001]], node_ids=[None, None])
        shape = polygon(box(-.002, .002))
        rows = [main, over, unknown]
        result = area.select(rows, shape)
        self.assertEqual(result, area.select(reversed(rows), shape))
        self.assertEqual(result["unresolved"], [
            dict(world_id="bridge", reason="conflict", node_id=2),
            dict(world_id="main", reason="conflict", node_id=2),
            dict(world_id="unknown", reason="unverified", node_id=None)])
        with self.assertRaises(ValueError):
            area.select([dict(main, node_ids=[1, 2])], shape)

    def test_long_way_does_not_select_remote_junctions(self):
        rows = [feature("long", [[0, 0], [.03, 0]], node_ids=[1, 2]),
                feature("remote", [[.03, 0], [.04, 0]], node_ids=[2, 3])]
        result = area.select(rows, polygon(box(-.001, .001)))
        self.assertEqual(result["core"], ["long"])
        self.assertEqual(result["context"], [])
        self.assertEqual(result["unresolved"][0]["reason"], "limit")

    def test_invalid_areas_and_duplicates(self):
        valid = polygon(box(0, .001))
        for geo in ({}, line([0, 0]), line([0, 0], [0, 0]), line([0, 0], [1, math.inf]),
                    polygon(box(0, 1)[:-1]), polygon(box(0, 1), box(2, 3)),
                    polygon([[0, 0], [2, 3], [0, 1], [1, 0], [0, 0]])):
            with self.subTest(geo=geo), self.assertRaises(ValueError):
                area.select([], geo)
        with self.assertRaises(ValueError):
            area.select([], valid, -1)
        with self.assertRaises(ValueError):
            area.select([feature("id", [[0, 0]], "tree")]*2, valid)
