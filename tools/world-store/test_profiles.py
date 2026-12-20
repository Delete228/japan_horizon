# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic longitudinal profiles. No network requests or live maps."""

import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import profiles
import sections


BOX = (139.0, 35.0, 139.001, 35.001)
CENTER = (139.0002, 35.0002)


def line(kind="railway", **attrs):
    delta = (0.00012, 0) if kind == "railway" else (0, 0.00012)
    p, q = ([value + sign * d for value, d in zip(CENTER, delta)] for sign in (-1, 1))
    return dict(kind=kind, attrs=attrs, paths=[[p, q]], id=kind)


def surface(z=3, kind="road"):
    ring = [[139, 35, z], [139, 35.001, z], [139.001, 35, z], [139, 35, z]]
    return dict(kind=kind, surfaces={"deck": [ring]}, id="plateau/" + kind)


def band(z=12, distributed=True):
    return dict(z_m=z, tile="fixture", distributed=distributed)


class ProfileTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.root = Path(d.name)
        self.addCleanup(d.cleanup)

    def fixture(self, value, extra=(), **attrs):
        features = [line(bridge="viaduct", **attrs), line("street"), surface(), *extra]
        points = sections.crossings(features, BOX)
        self.assertEqual(len(points), 1)
        points[0]["lidar"] = value
        with patch.object(profiles.Cloud, "sample", return_value=value):
            self.assertEqual(profiles.enrich(self.root, features, points, BOX, lambda _: None), [])
        return features[0], features[1], points[0]

    def test_evidence_at_intersection_and_street_match(self):
        rail, street, crossing = self.fixture(band())
        self.assertEqual(crossing["evidence"], dict(road_z_m=3, band_z_m=12,
                                                    reason="supported airborne band"))
        self.assertTrue(all(row[2] == 12 for row in rail["profile"]))
        self.assertEqual(rail["evidence"]["method"], "lidar-band")
        self.assertEqual(rail["evidence"]["matches"], {})
        self.assertEqual(rail["evidence"]["tiles"], ["fixture"])
        self.assertTrue(all(row[2] == 3 for row in street["profile"]))
        self.assertEqual(street["evidence"]["matches"], {"plateau/road": len(street["profile"])})
        self.assertTrue(any(tuple(row[:2]) == CENTER for row in rail["profile"]))
        self.assertEqual(rail["profile"], self.fixture(band(), layer="20")[0]["profile"])
        self.assertNotIn("clearance_m", crossing["evidence"])

    def test_tunnels_and_covered_ways_never_use_airborne_levels(self):
        for attrs, reason in [({"tunnel": "yes"}, "tunnel"), ({"covered": "yes"}, "covered"),
                              ({"layer": "3"}, "no elevated structure tag")]:
            f = line(**attrs)
            with patch.object(profiles.Cloud, "sample") as probe:
                profiles.enrich(self.root, [f], [], BOX, lambda _: None)
                probe.assert_not_called()
            self.assertEqual(f["evidence"]["gaps"], {reason: len(f["profile"])})
            self.assertTrue(all(row[2] is None for row in f["profile"]))

    def test_reject_roofs_sparse_returns_wires_and_ambiguous_faces(self):
        building = dict(kind="building", paths=[surface()["surfaces"]["deck"][0]])
        for value, extra, reason in [(band(3.1), [], "near road level"),
                                     (band(), [building], "building footprint"),
                                     (band(), [surface(7)], "multiple road faces"),
                                     (band(distributed=False), [], "narrow return cluster"),
                                     (None, [], "no survey")]:
            rail, _, p = self.fixture(value, extra)
            self.assertEqual(rail["evidence"]["valid"], 0)
            self.assertIsNone(p["evidence"]["band_z_m"])
            self.assertEqual(p["evidence"]["reason"], reason)

    def test_rail_over_a_road_bridge_requires_matching_deck(self):
        features = [line(bridge="yes"), line("street", bridge="yes"), surface(3), surface(8, "bridge")]
        points = sections.crossings(features, BOX)
        crossing = next(p for p in points if p["kind"] == "elevated")
        crossing["lidar"] = band()
        with patch.object(profiles.Cloud, "sample", return_value=band()):
            profiles.enrich(self.root, features, points, BOX, lambda _: None)
        self.assertEqual(crossing["evidence"]["reason"], "bridge level unconfirmed")
        self.assertIsNone(crossing["evidence"]["band_z_m"])

    def test_road_bridge_requires_coincident_deck(self):
        for z, matched in [(5, False), (3.4, True)]:
            street = line("street", layer="1", bridge="yes")
            profiles.enrich(self.root, [street, surface(), surface(z, "bridge")], [], BOX,
                            lambda _: None)
            self.assertEqual(bool(street["evidence"]["valid"]), matched)

    def test_road_and_rail_discontinuities_break_runs(self):
        for rail in (False, True):
            samples = [profiles.Sample(CENTER, i * 3, z=z, road=3)
                       for i, z in enumerate((10, 10.1, 10.2, 15.0, 15.0, 15.1))]
            profiles._screen(samples, rail)
            self.assertEqual(samples[3].reason, "abrupt change")
            self.assertIsNone(samples[3].z)
            self.assertEqual(samples[0].z, 10)
            self.assertEqual(samples[4].z, None if rail else 15.0)

    def test_mask_crossing_and_unsupported_run(self):
        points = [profiles.Sample(CENTER, i * 3, z=12) for i in range(11)]
        points[0].road = 3
        profiles._screen(points, True)
        self.assertEqual(points[6].z, 12)
        self.assertIsNone(points[7].z)
        mask = profiles._rail(points[0], None, None, [CENTER], 90000)
        self.assertEqual(mask, "stacked tracks")

    def test_clipping_keeps_source_distance_and_inserts_gap_on_reentry(self):
        path = [(138.9999, 35.0002), (139.0005, 35.0002), (139.0011, 35.0002),
                (139.0011, 35.0005), (139.0009, 35.0005)]
        points = list(profiles._points(path, BOX, 90000, []))
        self.assertAlmostEqual(points[0].along, 9)
        self.assertEqual(sum(bool(p.reason) for p in points), 1)
        for a, b in zip(points, points[1:]):
            self.assertLessEqual(a.along, b.along)
            if not b.reason:
                self.assertLessEqual(b.along - a.along, profiles.STEP_M + 1e-6)
        self.assertTrue(math.isclose(points[0].xy[0], BOX[0]))


if __name__ == "__main__":
    unittest.main()
