# SPDX-License-Identifier: GPL-3.0-only
"""Static alignment screens on invented, local metric fixtures."""

from copy import deepcopy
import unittest

import network_cross
import network_fit


def edge(key, z, *, rail=False, structure="ground", layer=0, length=100, steps=20, width=4.,
         y=0., vertical=False, basis="observed", slope=0.):
    ss = [length*i/steps for i in range(steps+1)]
    path = [[s-length/2, y] for s in ss]
    if vertical:
        path = [p[::-1] for p in path]
    return dict(id=key, a=key+"0", b=key+"1", network="rail" if rail else "road",
                attrs=dict(name="Coast"), owner=key, width_m=width, layer=layer,
                samples=[[*p, z, width, slope] for p in path], s_m=ss,
                structure=structure, basis=[basis]*len(ss), issues=[])


def solve(*edges, surface=lambda x, y: dict(ground_m=0.)):
    nodes = [{"id": n} for n in sorted({e[k] for k in ("a", "b") for e in edges})]
    return network_cross.solve(nodes, list(edges), surface)


def crossings(result, kind):
    return [row for row in result["crossings"] if row["kind"] == kind]


class TransportCrossings(unittest.TestCase):
    def test_track_over_road_keeps_bed_and_deck_depth(self):
        rail = edge("r", 10., rail=True, structure="bridge", layer=1, vertical=True)
        street = edge("a", 4.)
        checks = solve(street, rail)
        self.assertEqual(checks, solve(rail, street))
        row, = crossings(checks, "road_rail")
        self.assertEqual((row["x"], row["y"], row["upper"], row["status"]), (0., 0., "r", "clear"))
        self.assertAlmostEqual(row["clearance_m"], 4.8)
        self.assertEqual(row["required_m"], 4.5)
        # The low side, not the center, sets the clearance.
        wide = edge("a", 4., width=10., slope=.08)
        row, = crossings(solve(wide, rail), "road_rail")
        self.assertAlmostEqual(row["clearance_m"], 4.4)
        self.assertEqual(row["status"], "conflict")
        self.assertEqual(rail["samples"][10][2], 10.)

    def test_plan_overlap_and_junction_are_different(self):
        road = edge("a", 1.)
        bridge = edge("b", 4., structure="bridge", layer=1, y=3.5)
        row, = crossings(solve(bridge, road), "road_road")
        self.assertTrue(row["overlap"])
        self.assertEqual(row["status"], "conflict")
        other = edge("c", 1., vertical=True, y=50.)
        for p in other["samples"]:
            p[1] += 50.
        unlinked, = crossings(solve(road, other), "road_road")
        self.assertEqual(unlinked["status"], "unresolved")
        other["a"] = road["b"]
        self.assertEqual(crossings(solve(other, road), "road_road"), [])

    def test_rail_crossing_needs_a_declaration_and_matching_heights(self):
        rail = edge("rail", 1., rail=True, vertical=True)
        street = edge("road", 1.)
        row, = crossings(solve(rail, street), "road_rail")
        self.assertEqual(row["status"], "unresolved")
        rail["level_crossing"] = True
        row, = crossings(solve(rail, street), "road_rail")
        self.assertEqual(row["status"], "at_grade")
        rail["samples"][10][2] += .3
        row, = crossings(solve(rail, street), "road_rail")
        self.assertEqual((row["status"], row["reason"]), ("conflict", "crossing_step"))

    def test_bridges_on_the_same_layer_and_missing_heights_stay_open(self):
        a = edge("a", 8., layer=1, structure="bridge")
        b = edge("b", 19., layer=1, vertical=True, structure="bridge")
        row, = crossings(solve(a, b), "road_road")
        self.assertIsNone(row["upper"])
        self.assertEqual(row["reason"], "unknown_order")
        b["layer"] = 2
        b["samples"][10][2] = None
        b["basis"][10] = "unknown"
        row, = crossings(solve(a, b), "road_road")
        self.assertIsNone(row["clearance_m"])
        self.assertEqual(row["reason"], "missing_height")
        self.assertIsNone(b["samples"][10][2])

    def test_repair_respects_survey_and_first_and_last_chords(self):
        road = edge("street", 0., vertical=True)
        bridge = edge("deck", 4.5, structure="bridge", layer=1, basis="inferred")
        bridge["basis"][2] = "authored"
        bridge["basis"][-3] = "observed"
        old = deepcopy(bridge)
        report = solve(road, bridge)
        fix, = report["repairs"]
        self.assertEqual(fix["edge"], "deck")
        self.assertLess(fix["before_m"], 4.5)
        self.assertGreaterEqual(fix["after_m"], 4.5)
        row, = crossings(report, "road_road")
        self.assertEqual(row["status"], "repaired")
        self.assertEqual(bridge["samples"][:3], old["samples"][:3])
        self.assertEqual(bridge["samples"][-3:], old["samples"][-3:])
        network_fit._check_edge(bridge)
        self.assertFalse(bridge["issues"])

    def test_repair_that_would_close_a_second_route_is_rejected(self):
        road = edge("street", 0., vertical=True)
        bridge = edge("deck", 4.5, structure="bridge", layer=1, basis="inferred")
        upper = edge("upper", 9.85, structure="bridge", layer=2, vertical=True, y=7.)
        old = deepcopy(bridge)
        checks = solve(bridge, road, upper)
        self.assertFalse(checks["repairs"])
        self.assertEqual(old, bridge)
        self.assertIn("conflict", {c["status"] for c in crossings(checks, "road_road")})

    def test_tunnel_checks_water_surface_and_ground_cover(self):
        bore = edge("t", -4.6, structure="tunnel", layer=-1)
        row, = crossings(solve(bore), "terrain")
        self.assertEqual((row["status"], row["required_m"]), ("conflict", 4.8))
        wet = lambda x, y: dict(water="river", level_m=1., ground_m=None)
        row, = crossings(solve(bore, surface=wet), "water")
        self.assertEqual((row["status"], row["reason"]), ("unresolved", "unknown_bed"))
        rail = edge("r", 1., structure="bridge", layer=1, rail=True)
        row, = crossings(solve(rail, surface=wet), "water")
        self.assertLess(row["clearance_m"], 0.)
        self.assertEqual(row["status"], "conflict")

    def test_supports_avoid_water_and_swept_lane_width(self):
        deck = edge("d", 8., structure="bridge", layer=1, length=110)
        street = edge("r", 1., vertical=True, y=-11., width=14.)
        def surface(x, y):
            return dict(water="river", level_m=.5) if x > 0. else dict(ground_m=1.)
        result = solve(deck, street, surface=surface)
        self.assertTrue(result["supports"])
        for p in result["supports"]:
            self.assertLess(p["x"], 0.)
            self.assertGreater(abs(p["x"]+11), 7.)
            self.assertEqual(p["top_m"], 7.25)
        self.assertTrue(any(i["code"] == "support_review" and i["span_count"] >= 2
                            for i in result["issues"]))

    def test_parallel_tracks_stay_individually_addressable(self):
        a = edge("a", 8., rail=True, structure="bridge", layer=1)
        b = edge("b", 8.2, rail=True, structure="bridge", layer=1, y=4.)
        b["samples"].reverse()
        c = edge("c", 12., rail=True, structure="bridge", layer=2, y=4.5)
        d = edge("d", 8., rail=True, structure="bridge", layer=1, y=8.)
        d["attrs"]["name"] = "Other line"
        result = solve(d, b, c, a)
        self.assertEqual(result, solve(a, b, c, d))
        self.assertEqual([(g["tracks"], g["members"]) for g in result["rail_groups"]],
                         [(2, ["a", "b"]), (1, ["c"]), (1, ["d"])])
        self.assertNotEqual(a["a"], b["b"])

    def test_reject_duplicate_ids_and_malformed_segments(self):
        route = edge("road", 0.)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            solve(route, route)
        route["samples"][1][:2] = route["samples"][0][:2]
        with self.assertRaisesRegex(ValueError, "sample"):
            solve(route)


if __name__ == "__main__":
    unittest.main()
