# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic rail footprints for continuous deck support proposals."""

from copy import deepcopy
import math
import unittest

import rail_sites
import viaducts


MX = 111320 * math.cos(math.radians(35))


def point(x, y=0):
    return [139 + x/MX, 35 + y/110950]


BOX = (*point(-50, -50), *point(50, 50))
GROUND = dict(bbox=BOX, cols=2, rows=2, z_m=[3]*4)


def rail(key="track", y=0, **tags):
    return dict(id=key, kind="railway", attrs={"bridge": "yes", **tags},
                paths=[[point(-32, y), point(32, y)]])


def run(index=0, y=0, status="restored"):
    return dict(feature=index, width_m=3.4, depth_m=1.2, connector=False,
                path=[[*point(x, y), 14 + .02*x, x+32, status, None] for x in range(-32, 33, 2)])


class RailSiteTests(unittest.TestCase):
    def test_restored_supports_respect_street_width_and_sloping_deck(self):
        features = [rail(), dict(id="street", kind="street", design=dict(width_m=20),
                                 paths=[[point(0, -40), point(0, 40)]])]
        candidate = run()
        original = deepcopy((features, candidate["path"]))
        total = rail_sites.add([candidate], features, GROUND, BOX)
        self.assertGreaterEqual(total, 2)
        self.assertEqual(total, len(candidate["piers"]))
        self.assertIn("street", candidate["blocked"])
        for lon, _, ground, cap, radius in candidate["piers"]:
            x = (lon-139)*MX
            self.assertGreater(abs(x), 10 + radius + viaducts.MARGIN_M)
            self.assertEqual(ground, 3)
            self.assertAlmostEqual(cap, 14 + .02*x - candidate["depth_m"], places=3)
        self.assertEqual(original, (features, candidate["path"]))
        before = deepcopy(candidate)
        self.assertEqual(rail_sites.add([candidate], features, GROUND, BOX), total)
        self.assertEqual(candidate, before)

    def test_estimated_gaps_stay_free_of_trial_supports(self):
        candidate = run(status="observed")
        for p in candidate["path"]:
            if 16 <= p[3] <= 48:
                p[4] = "estimated"
        self.assertGreater(rail_sites.add([candidate], [rail()], GROUND, BOX), 0)
        for lon, *_ in candidate["piers"]:
            self.assertGreater(abs(lon-139)*MX, 16 + viaducts.RADIUS_M)
        for row in (run(status="estimated"), dict(run(), path=[]), dict(run(), connector=True),
                    dict(run(), width_m=8), dict(run(), depth_m=2)):
            self.assertEqual(rail_sites.add([row], [rail()], GROUND, BOX), 0)
            self.assertFalse(row["piers"])
            self.assertTrue(row["blocked"])

    def test_stacked_tracks_land_water_and_buildings(self):
        crossing = dict(rail("lower", layer="1"), paths=[[point(10, -40), point(10, 40)]])
        candidate = run()
        self.assertGreater(rail_sites.add([candidate], [rail(layer="2"), crossing], GROUND, BOX), 0)
        self.assertIn("railway", candidate["blocked"])
        for lon, _, _, _, radius in candidate["piers"]:
            self.assertGreater(abs((lon-139)*MX-10), 1.7 + radius + viaducts.MARGIN_M)
        for kind in ("water", "road", "building", "bridge", "furniture", "outline"):
            area = dict(id="shape", kind=kind, paths=[[point(-36, -3), point(36, -3),
                                                       point(36, 3), point(-36, 3), point(-36, -3)]])
            self.assertEqual(rail_sites.add([candidate], [rail(), area], GROUND, BOX), 0)
            self.assertIn(kind, candidate["blocked"])
        for grid in ({}, dict(GROUND, z_m=[None]*4), dict(GROUND, z_m=[12]*4)):
            self.assertEqual(rail_sites.add([candidate], [rail()], grid, BOX), 0)

    def test_abrupt_change_has_no_trial_through_the_jump(self):
        candidate = run()
        for p in candidate["path"]:
            if p[3] >= 42:
                p[2] += 8
        self.assertGreater(rail_sites.add([candidate], [rail()], GROUND, BOX), 0)
        self.assertEqual(candidate["blocked"]["abrupt change"], 1)
        for lon, _, _, cap, _ in candidate["piers"]:
            x = (lon-139)*MX
            self.assertTrue(x < 8 or x > 10)
            self.assertAlmostEqual(cap, (14 if x < 8 else 22) + .02*x - 1.2, places=3)

    def test_service_or_covered_sections(self):
        tags = [dict(covered="yes"), dict(tunnel="yes"), dict(bridge="no")]
        tags.extend(dict(service=s) for s in ("siding", "yard", "spur", "crossover"))
        for attrs in tags:
            self.assertEqual(rail_sites.add([run()], [rail(**attrs)], GROUND, BOX), 0)

    def test_neighboring_runs_share_exclusions_in_stable_order(self):
        features = [rail("first"), rail("second", y=4)]
        runs = [run(), run(index=1, y=4)]
        count = rail_sites.add(runs, features, GROUND, BOX)
        self.assertGreater(count, 2)
        self.assertIn("neighboring pier", runs[1]["blocked"])
        first, second = [r["piers"] for r in runs]
        self.assertTrue(second)
        for x, y, *_ in first:
            for u, v, *_ in second:
                self.assertGreaterEqual(math.hypot((x-u)*MX, (y-v)*110950), 5-1e-6)
        shuffled = [run(index=0, y=4), run(index=1)]
        self.assertEqual(rail_sites.add(shuffled, features[::-1], GROUND, BOX), count)
        self.assertEqual([r["piers"] for r in shuffled], [second, first])


if __name__ == "__main__":
    unittest.main()
