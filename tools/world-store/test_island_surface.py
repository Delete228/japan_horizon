# SPDX-License-Identifier: GPL-3.0-only
import math
import unittest

from island_surface import Layer


def box(w=139., s=35., e=139.001, n=35.001):
    return [(w, s), (e, s), (e, n), (w, n), (w, s)]


def record(wid, kind, paths=None, **attrs):
    return dict(world_id=wid, kind=kind, attrs=attrs, paths=paths or [box()])


def feature(wid, kind, rings=None, **attrs):
    return dict(type="Feature", id=wid, properties=dict(kind=kind, **attrs),
                geometry=dict(type="Polygon", coordinates=rings or [box()]))


def overlay(*features):
    return dict(type="FeatureCollection", features=list(features))


CENTER = 139.0005, 35.0005


class SurfaceTests(unittest.TestCase):
    def test_missing_ground_is_not_water_and_does_not_hide_a_known_level(self):
        self.assertIsNone(Layer([]).sample(*CENTER, None)["water"])
        sea = Layer([], overlay(feature("sea", "water", water="sea")))
        self.assertEqual(sea.sample(*CENTER, None)["level_m"], 0.)
        lake = Layer([], overlay(feature("a", "water", water="lake", level_m=23.)))
        for ground in (-3., None, 42.):
            result = lake.sample(*CENTER, ground)
            self.assertEqual((result["water"], result["level_m"], result["level_basis"]),
                             ("lake", 23., "reported"))
        self.assertFalse(lake.check_bridge(*CENTER, 23.))
        self.assertFalse(lake.check_bridge(*CENTER, 24., 2.))
        self.assertTrue(lake.check_bridge(*CENTER, 25., 2.))
        with self.assertRaises(ValueError):
            lake.check_bridge(*CENTER, 25., -1.)

    def test_river_follows_bent_downstream_stations_and_canal_has_own_level(self):
        line = [[139., 35., 10.], [139.001, 35., 6.], [139.001, 35.001, 3.]]
        river = feature("r", "water", water="river", profile=line)
        canal = feature("c", "water", [box(139.001, 35., 139.002, 35.001)],
                        water="canal", level_m=2.)
        layer = Layer([], overlay(canal, river), ground=lambda x, y: self.fail())
        self.assertAlmostEqual(layer.sample(139.0005, 35.00001, None)["level_m"], 8.)
        right = layer.sample(139.00099, 35.0005, None)
        self.assertEqual(right["level_basis"], "profile")
        self.assertAlmostEqual(right["level_m"], 4.5)
        self.assertEqual(layer.sample(139.00101, 35.0005, 0.)["level_m"], 2.)
        self.assertIsNone(right["bank_m"])  # Shared interior edge.

    def test_triangle_fan_has_no_fake_internal_banks(self):
        polygon = box()
        fan = [[a, b, CENTER, a] for a, b in zip(polygon, polygon[1:])]
        probes = []

        def ground(x, y):
            probes.append((x, y))
            return 32. if x == 139. else 4.

        water = [record("a", "water", paths=fan, name="神田川")]
        layer = Layer(water, ground=ground)
        self.assertEqual(set(probes), set(polygon))
        result = layer.sample(*CENTER, 12.)
        self.assertEqual((result["water"], result["level_m"], result["level_basis"]),
                         ("river", 4., "estimated"))
        self.assertIsNone(result["bank_m"])
        self.assertAlmostEqual(layer.sample(139.00005, CENTER[1], None)["bank_m"], -4.56, places=1)
        self.assertAlmostEqual(layer.sample(138.99995, CENTER[1], None)["bank_m"], 4.56, places=1)
        self.assertEqual(layer.sample(139., 35., None)["bank_m"], 0.)
        weak = Layer(water, ground=lambda x, y: 4. if x == 139. else None)
        self.assertIsNone(weak.check_bridge(*CENTER, 44.))

    def test_long_river_estimate_slopes_but_lake_stays_flat(self):
        north = [(139.+i*.002, 35.001) for i in range(24)]
        south = [(x, 35.) for x, y in north]
        paths = [north + south[::-1] + [north[0]]]
        for kind, expected in (("river", "estimated_profile"), ("lake", "estimated")):
            for direction in (-1, 1):
                layer = Layer([record("r", "water", paths=paths, water=kind)],
                              ground=lambda x, y: 30 + direction*(x-139.)*450)
                probes = [layer.sample(x, 35.0005, None) for x, y in north]
                self.assertTrue(all(p["level_basis"] == expected for p in probes))
                heights = [p["level_m"] for p in probes]
                self.assertEqual(heights, sorted(heights, reverse=direction < 0))
                self.assertEqual(heights[0] == heights[-1], kind == "lake")

    def test_ground_probes_are_bounded_even_for_large_pinned_polygons(self):
        points = [(139 + math.sin(i)*.001, 35 + math.cos(i)*.001)
                  for i in (2*math.pi*k/100 for k in range(100))]
        probes = []
        Layer([record("a", "water", paths=[points + [points[0]]])],
              ground=lambda x, y: probes.append((x, y)))
        self.assertEqual(len(probes), 48)

    def test_explicit_hole_stays_dry_over_lower_resolution_water(self):
        hole = box(139.0004, 35.0004, 139.0006, 35.0006)
        sea = feature("sea", "water", [box(), hole], water="sea")
        land = feature("trees", "cover", cover="bamboo")
        layer = Layer([record("raw", "water")], overlay(sea, land))
        for point in [CENTER, hole[0]]:
            result = layer.sample(*point, None)
            self.assertTrue(result["island"])
            self.assertIsNone(result["water"])
            self.assertEqual(result["cover"], "bamboo")
        wet = layer.sample(139.00039, CENTER[1], None)
        self.assertEqual((wet["water_id"], wet["cover"]), ("sea", "unknown"))

    def test_pinned_classes_overrides_and_stable_ties(self):
        for kind, attrs, expected in [
                ("field", dict(land_type="paddy"), "paddy"),
                ("field", dict(land_type="upland"), "field"),
                ("vegetation", dict(cover="wood"), "forest"),
                ("vegetation", dict(trees="bamboo"), "bamboo"),
                ("vegetation", dict(cover="meadow"), "grass"),
                ("vegetation", dict(leaf_cycle="evergreen", leaf_type="broadleaved"), "evergreen_broadleaf"),
                ("vegetation", dict(leaf_cycle="deciduous", leaf_type="needleleaved"), "deciduous_conifer"),
                ("building", {}, "urban"), ("street", {}, "unknown")]:
            with self.subTest(expected):
                layer = Layer([record("f", kind, **attrs)])
                self.assertEqual(layer.sample(*CENTER, 0.)["cover"], expected)
        raw = [record("b", "outline"), record("a", "outline"), record("c", "field")]
        for records in (raw, list(reversed(raw))):
            self.assertEqual(Layer(records).sample(*CENTER, 0.)["cover_id"], "a")
            extra = feature("z", "cover", cover="mixed")
            extra["geometry"] = dict(type="MultiPolygon", coordinates=[[box()], [box(140, 36, 141, 37)]])
            self.assertEqual(Layer(records, overlay(extra)).sample(*CENTER, 0.)["cover"], "mixed")

    def test_reversible_earthworks(self):
        for edit, params, delta in [
                ("cut", dict(target_m=14.), 0.), ("cut", dict(delta_m=-2.), -2.),
                ("fill", dict(target_m=3.), 0.), ("fill", dict(delta_m=3.), 3.),
                ("portal", dict(target_m=6.), -4.), ("foundation", dict(target_m=13.), 3.),
                ("bank", dict(delta_m=1.), 1.)]:
            with self.subTest(edit, params=params):
                layer = Layer([], overlay(feature("work", "edit", edit=edit, feather_m=10., **params)))
                self.assertEqual(layer.sample(*CENTER, 10.)["delta_m"], delta)
                self.assertEqual(layer.sample(*CENTER, 10., edits=False)["delta_m"], 0.)
                self.assertIsNone(layer.sample(*CENTER, None)["edit_id"])
                self.assertAlmostEqual(layer.sample(139., CENTER[1], 10.)["delta_m"], 0.)
                self.assertAlmostEqual(layer.sample(139.000055, CENTER[1], 10.)["delta_m"], delta*.5, places=1)

    def test_malformed_overlay_is_rejected(self):
        valid = feature("one", "cover", cover="grass")
        for bad in [valid, feature("", "cover", cover="grass"), feature("two", "cover", cover="none"),
                    feature("o", "cover", [box()[:-1]], cover="field"),
                    feature("o", "edit", edit="fill", delta_m=-1.),
                    feature("o", "edit", edit="cut", delta_m=-1., target_m=2.),
                    feature("o", "water", water="canal", level_m=math.nan),
                    feature("o", "water", water="river", profile=[[139., 35., 1.], [140., 35., 3.]])]:
            with self.subTest(bad), self.assertRaises(ValueError):
                Layer([], overlay(valid, bad))


if __name__ == "__main__":
    unittest.main()
