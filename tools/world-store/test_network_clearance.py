# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic transport envelopes. No map, Studio process or model required."""

from copy import deepcopy
import unittest

import network_clearance
import network_cross
from test_network_cross import edge, solve


def flat(x, y):
    return {"ground_m": 0.}


def fixture(*edges, surface=flat):
    return dict(edges=list(edges), checks=solve(*edges, surface=surface))


class Clearance(unittest.TestCase):
    def test_flat_ends_exclude_rounded_cap_phantom_but_keep_overlap(self):
        for gap in (1., .02, -.1):
            with self.subTest(gap=gap):
                a = edge("a", 0.)
                b = edge("b", 1., structure="bridge")
                for p in b["samples"]:
                    p[0] += 100+gap
                data = fixture(a, b)
                pair, = [r for r in data["checks"]["crossings"] if r["b"]]
                self.assertTrue(pair["overlap"])
                self.assertEqual(pair["status"], "conflict")
                uid = pair["id"]
                result = network_clearance.repair(data, flat)
                self.assertEqual(pair["id"], uid)
                if gap > .05:
                    self.assertEqual((pair["status"], pair["reason"]), ("clear", "disjoint_strips"))
                    self.assertIsNone(pair["clearance_m"])
                    self.assertEqual(result["resolved"][0]["before"]["status"], "conflict")
                else:
                    self.assertEqual(pair["status"], "conflict")

    def test_parallel_grade_uses_local_station_pairs_not_opposite_ends(self):
        a = edge("a", 0., steps=50)
        b = edge("b", 6., structure="bridge", y=3., steps=50)
        for item in (a, b):
            for pt in item["samples"]:
                pt[2] += .04*pt[0]
        data = fixture(a, b)
        pair, = [r for r in data["checks"]["crossings"] if r["b"]]
        self.assertEqual(pair["status"], "conflict")
        before = deepcopy(data["edges"])
        network_clearance.repair(data, flat)
        self.assertEqual(pair["reason"], "swept_clearance")
        self.assertGreater(pair["clearance_m"], pair["required_m"])
        self.assertEqual(data["edges"], before)

    def test_same_parallel_pair_with_low_station_stays_open(self):
        a = edge("a", 0., steps=50)
        b = edge("b", 6., structure="bridge", y=3., steps=50)
        b["samples"][10][2] = 4.
        data = fixture(a, b)
        network_clearance.repair(data, flat)
        pair, = [r for r in data["checks"]["crossings"] if r["b"]]
        self.assertEqual(pair["status"], "conflict")

    def test_water_bed_void_and_unknown_order_do_not_get_guesses(self):
        def surface(x, y):
            return dict(water="river" if x < 0 else None, level_m=1., ground_m=None)
        bore = edge("t", -10., structure="tunnel", layer=-1)
        road = edge("r", 0., vertical=True)
        other = edge("b", 4.)
        data = fixture(bore, road, other, surface=surface)
        report = network_clearance.repair(data, surface)
        self.assertTrue({"unknown_bed", "missing_height", "unknown_order"} <= set(report["remaining"]))

    def test_short_abutment_must_join_a_dry_landfall_with_known_terrain(self):
        for limit in (.75, 12., None):
            with self.subTest(limit=limit):
                def shore(x, y):
                    return dict(water="river" if x <= (limit or .75) else None, level_m=1.,
                                ground_m=3.75 if limit is not None else None)
                a = edge("a", 4., structure="bridge")
                b = edge("b", 4.)
                for item, shift in ((a, -50.), (b, 50.)):
                    for p in item["samples"]:
                        p[0] += shift
                b["a"] = a["b"]
                data = fixture(a, b, surface=shore)
                report = network_clearance.repair(data, shore)
                if limit == .75:
                    self.assertEqual(report["methods"], {"short_abutment": 1})
                    self.assertEqual(data["checks"]["abutments"][0]["bridge"], "a")
                else:
                    self.assertFalse(report["resolved"])

    def test_only_inferred_profile_moves_away_from_terrain(self):
        def hillside(x, y):
            return dict(ground_m=5.5 if -10 < x < 10 else 0.)
        for locked in ("observed", "terrain", "authored", "inferred"):
            with self.subTest(locked=locked):
                deck = edge("b", 6., structure="bridge", basis="inferred", length=180.)
                deck["basis"][10] = locked
                data = fixture(deck, surface=hillside)
                old = deepcopy(deck["samples"])
                result = network_clearance.repair(data, hillside)
                if locked != "inferred":
                    self.assertEqual(old, deck["samples"])
                    self.assertFalse(result["resolved"])
                    continue
                self.assertEqual(result["methods"], {"inferred_plateau": 1})
                self.assertEqual(old[:2]+old[-2:], deck["samples"][:2]+deck["samples"][-2:])
                self.assertTrue(network_cross._grade_safe(deck, 1, len(old)-2))
                for support in data["checks"]["supports"]:
                    self.assertAlmostEqual(support["top_m"], network_cross._at(deck, support["s_m"])[2]-.75)

    def test_tunnel_lowers_with_stable_ids_and_reproducible_receipt(self):
        def valley(x, y):
            return dict(ground_m=.2 if -10 < x < 10 else 3.)
        bore = edge("t", -4., structure="tunnel", basis="inferred", layer=-1, length=180.)
        data = fixture(bore, surface=valley)
        replica = deepcopy(data)
        original = [r["id"] for r in data["checks"]["crossings"]]
        report = network_clearance.repair(data, valley)
        self.assertEqual(report["methods"], {"inferred_plateau": 1})
        self.assertTrue(all(-8. <= p[2] <= -4. for p in bore["samples"]))
        self.assertLess(bore["samples"][10][2], -4.6)
        self.assertEqual(original, [r["id"] for r in data["checks"]["crossings"]])
        self.assertEqual(network_clearance.repair(replica, valley), report)
        self.assertEqual(replica, data)

    def test_bridge_extension_does_not_jump_an_unlinked_shoreline(self):
        def shore(x, y):
            return dict(water="river" if x <= .75 else None, level_m=1., ground_m=3.75)
        a = edge("a", 4., structure="bridge")
        b = edge("b", 4.)
        for item, shift in ((a, -50.), (b, 50.)):
            for pt in item["samples"]:
                pt[0] += shift
        data = fixture(a, b, surface=shore)
        report = network_clearance.repair(data, shore)
        self.assertIn("unknown_water_crossing", report["remaining"])
        self.assertNotIn("abutments", data["checks"])

    def test_protect_a_second_clear_crossing(self):
        def hillside(x, y):
            return dict(ground_m=5.5 if abs(x) < 10 and abs(y) < 5 else 0.)
        deck = edge("b", 6., structure="bridge", layer=1, basis="inferred", length=180.)
        over = edge("c", 11.3, structure="bridge", layer=2, vertical=True)
        data = fixture(deck, over, surface=hillside)
        before = deepcopy(deck["samples"])
        network_clearance.repair(data, hillside)
        self.assertEqual(before, deck["samples"])
        pair, = [r for r in data["checks"]["crossings"] if r["b"]]
        self.assertEqual(pair["status"], "clear")


if __name__ == "__main__":
    unittest.main()
