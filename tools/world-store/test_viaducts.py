# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic geometry only. Test the viewer independently of survey downloads."""

from copy import deepcopy
import math
import unittest

import viaducts


MX = 111320*math.cos(math.radians(35))
MY = 110950


def point(x, y):
    return [139+x/MX, 35+y/MY]


BOX = (*point(-50, -50), *point(50, 50))
GROUND = dict(bbox=BOX, cols=2, rows=2, z_m=[3]*4)


def rail(name="track", y=0, start=-20, end=20, reverse=False, z=14, **attrs):
    tags = dict(name="Test Line", bridge="yes", layer="1", railway="rail", gauge="1067")
    tags.update(attrs)
    path = [point(x, y) for x in range(start, end+1, 2)]
    if reverse:
        path.reverse()
    return dict(kind="railway", id=name, attrs=tags, paths=[path],
                profile=[[*p, z, 2*i] for i, p in enumerate(path)], evidence=dict(method="lidar-band"))


def street(width=8):
    return dict(kind="street", id="street", attrs={}, design=dict(width_m=width),
                paths=[[point(0, -30), point(0, 30)]])


def crossing():
    return dict(kind="elevated", a=0, b=1, lon=139., lat=35.,
                evidence=dict(road_z_m=3, band_z_m=14, reason="supported airborne band"))


def preview(features, points=None, terrain=GROUND):
    return viaducts.build(features, points or [], terrain, BOX)


class ProposalTests(unittest.TestCase):
    def test_keep_piers_outside_road_and_never_assign_clearance(self):
        features = [rail(), street()]
        original = deepcopy(features)
        p = crossing()
        result = preview(features, [p])
        self.assertEqual(original, features)
        span, = result["spans"]
        self.assertEqual(p["passage"]["span_ids"], [span["id"]])
        self.assertNotIn("clearance_m", p["passage"])
        self.assertGreaterEqual(len(span["piers"]), 2)
        for lon, lat, base, top, radius in span["piers"]:
            self.assertGreater(abs(lon-139)*MX, 4+radius+viaducts.MARGIN_M)
            self.assertEqual(base, 3)
            self.assertAlmostEqual(top, 14-span["depth_m"])
        self.assertEqual(result, preview(features, [p]))

    def test_no_interpolation_across_unknowns_or_steps(self):
        f, p = rail(), crossing()
        f["profile"][10][2] = None
        p["evidence"] = dict(road_z_m=3, band_z_m=None, reason="no survey")
        result = preview([f, street()], [p])
        self.assertEqual(len(result["spans"]), 2)
        self.assertEqual(p["passage"]["span_ids"], [])
        self.assertIn("no survey", p["passage"]["status"])
        for span in result["spans"]:
            self.assertLess(span["length_m"], 20)
        f["profile"][10][2] = 23
        self.assertEqual(len(preview([f])["spans"]), 2)

    def test_continuation_requires_unique_shared_endpoint(self):
        first, second = rail("first", end=0), rail("second", start=0, reverse=True)
        span, = preview([first, second])["spans"]
        self.assertEqual(span["features"], [0, 1])
        self.assertEqual(span["length_m"], 40)
        self.assertEqual(len(span["path"]), 21)
        reordered, = preview([second, first])["spans"]
        self.assertEqual(reordered["id"], span["id"])
        third = rail("branch", start=0, service="yard")
        self.assertEqual(len(preview([first, second, third])["spans"]), 2)
        second["attrs"]["layer"] = "3"
        self.assertEqual(len(preview([first, second])["spans"]), 2)

    def test_paired_tracks_and_duplicate_alignment(self):
        left, right = rail("left", y=-2), rail("right", y=2, reverse=True)
        span, = preview([left, right])["spans"]
        self.assertEqual(span["tracks"], 2)
        self.assertEqual(span["width_m"], 4+viaducts.SINGLE_WIDTH_M)
        self.assertTrue(all(abs(p[1]-35) < 1e-9 for p in span["path"]))
        span, = preview([left, rail("duplicate", y=-2)])["spans"]
        self.assertEqual(span["tracks"], 1)
        for other in [rail("higher", y=2, z=18), rail("other", y=2, layer="2"),
                      rail("distant", y=8), rail("short", y=2, end=10)]:
            self.assertEqual(preview([left, other])["stats"]["spans"], 2)

    def test_opposing_track_fragments_share_one_proposal(self):
        features = [rail("west", end=0), rail("east", start=0), street(),
                    rail("return", y=4, reverse=True)]
        points = [dict(crossing(), a=1, b=2, lon=point(6, 0)[0]),
                  dict(crossing(), a=3, b=2, lon=point(6, 4)[0], lat=point(6, 4)[1])]
        result = preview(features, points)
        span, = result["spans"]
        self.assertEqual(span["tracks"], 2)
        self.assertEqual(set(span["features"]), {0, 1, 3})
        self.assertEqual(result["stats"]["passages"], 2)
        for p in points:
            self.assertEqual(p["passage"]["span_ids"], [span["id"]])
            self.assertEqual(p["passage"]["piers"], len(span["piers"]))

    def test_excluded_railways_and_missing_terrain(self):
        for tags in (dict(covered="yes"), dict(bridge="no"), dict(tunnel="yes"), dict(service="yard")):
            self.assertFalse(preview([rail(**tags)])["spans"])
        for terrain in ({}, dict(GROUND, z_m=[None]*4), dict(GROUND, z_m=[13]*4)):
            self.assertFalse(preview([rail()], terrain=terrain)["spans"][0]["piers"])

    def test_blocked_footings_remain_empty(self):
        for kind in ("water", "road", "building", "outline", "furniture", "bridge"):
            polygon = [point(-22,-1), point(22,-1), point(22,1), point(-22,1), point(-22,-1)]
            item = dict(id="obstacle", kind=kind, attrs={}, paths=[polygon])
            span, = preview([rail(), item])["spans"]
            self.assertFalse(span["piers"])
            self.assertIn(kind, span["blocked"])
        span, = preview([rail(), street(52)])["spans"]
        self.assertFalse(span["piers"])
        self.assertIn("street", span["blocked"])

    def test_surface_interpolation_and_unknowns(self):
        grid = dict(GROUND, z_m=[3, 5, 7, 11])
        self.assertAlmostEqual(viaducts.terrain_z(grid, 139, 35), 7, places=4)
        self.assertIsNone(viaducts.terrain_z(grid, *point(100, 100)))
        grid["z_m"][0] = None
        self.assertIsNone(viaducts.terrain_z(grid, *point(-25, 25)))
        self.assertAlmostEqual(viaducts.terrain_z(grid, *point(25, -25)), 8.5, places=4)


if __name__ == "__main__":
    unittest.main()
