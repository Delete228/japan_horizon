# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic sites. No registry, kit or source files needed."""

from copy import deepcopy
import unittest

import building_records as buildings


GRID = dict(id="test_grid", origin_lon_lat=[0, 0], meters_per_degree=[1, 1])
BOX = [[0, 0], [12, 0], [12, 7], [0, 7], [0, 0]]


def site(key="b", path=BOX, **attrs):
    return dict(kind="building", world_id=key, source="test", paths=[path],
                attrs=dict({"z_min_m": 3, "height_m": 12, "floors": 3, "usage": "413"}, **attrs))


def street(key="road", path=((-10, -4), (25, -4)), structure="ground"):
    return dict(kind="street", world_id=key, paths=[path], attrs={"highway": "residential"},
                design=dict(structure=structure, width_m=4))


def rows(*features, terrain=None):
    return buildings.build(dict(features=features, terrain=terrain), GRID)


class BuildingTests(unittest.TestCase):
    def test_stable_site_and_actual_center_door(self):
        a, b = site(path=BOX[::-1]), street()
        original = deepcopy(a)
        row, = rows(a, b)
        record = row["record"]
        self.assertEqual(a, original)
        self.assertEqual(record, rows(b, a)[0]["record"])
        self.assertEqual(record["parts"][0]["outer_m"], BOX[:-1])
        self.assertEqual(record["style"], "shop_stack")
        self.assertEqual(row["approach"]["feature"], 1)
        # Four bays, two 0.3 m margins. The entrance occupies the second bay.
        self.assertEqual(buildings.entrance(record), [4.575, 0, 3])
        record["build"]["params"]["entrance_bay"] = 2
        self.assertEqual(buildings.entrance(record), [7.425, 0, 3])
        self.assertEqual(row["evidence"]["parts.main.height_m"][0]["state"], "reported")

    def test_no_entrance_through_a_building_water_or_bridge(self):
        for kind in ("water", "building"):
            block = site("c", [[-5, -1], [20, -1], [20, -3], [-5, -3], [-5, -1]])
            block["kind"] = kind
            row = rows(site(), block, street())[0]
            self.assertIsNone(row["approach"])
            self.assertIsNone(buildings.entrance(row["record"]))
        self.assertIsNone(rows(site(), street(structure="bridge"))[0]["approach"])

    def test_only_unambiguous_explicit_levels(self):
        home = site()
        places = [dict(world_id=f"p{i}", kind="place", within="b" if i < 4 else "other", attrs=attrs)
                  for i, attrs in enumerate([dict(shop="books", level="0;2"), dict(amenity="cafe", level="0"),
                                             dict(amenity="clinic"), dict(shop="books", level="-1;3"),
                                             dict(shop="books", level="1")])]
        home["places"] = [f["world_id"] for f in places]
        row, = rows(home, *places)
        self.assertEqual(row["record"]["parts"][0]["occupancy"],
                         [{"from": 1, "to": 1, "use": "mixed"}, {"from": 3, "to": 3, "use": "retail"}])
        self.assertIn("POI above roof", row["issues"])

    def test_matching_and_roof_proxy(self):
        building = site(geometry="lod0RoofEdge")
        overlap = dict(site("c"), kind="outline")
        extra = dict(site("d", [[x+12, y] for x, y in BOX]), kind="outline",
                     attrs={"height": "7.5 m", "building:levels": "2", "building": "detached"})
        terrain = dict(cols=2, rows=2, bbox=[-30, -10, 30, 10], z_m=[4, 4, 4, 4])
        a, b = rows(overlap, building, extra, terrain=terrain)
        self.assertIn("Roof proxy", a["issues"])
        self.assertIn("party_wall", b["record"]["tags"])
        self.assertEqual(b["record"]["use"], "home")
        self.assertEqual(b["record"]["anchor_m"], [12, 0, 4])
        self.assertEqual(b["record"]["parts"][0]["height_m"], 7.5)
        self.assertIsNone(rows(extra)[0]["record"])
        self.assertFalse(rows(dict(extra, alternatives={"other": .4}), terrain=terrain))

    def test_tiled_ground_and_invalid_geometry(self):
        a, b, c, d, _ = BOX
        tiled = dict(site(), paths=[[a, b, c, a], [c, d, a, c]])
        self.assertEqual(rows(tiled)[0]["record"]["parts"][0]["outer_m"], BOX[:-1])
        for f in [site(path=[a, c, d, b, a]), site(path=[a, b, c]), site(height_m=4)]:
            row, = rows(f)
            self.assertIsNone(row["record"])
            self.assertTrue(row["issues"])

    def test_specialist_needs_explicit_evidence_geometry_and_front(self):
        hall = site(usage="422", building="shrine", floors=1)
        record = rows(hall, street())[0]["record"]
        self.assertEqual(record["build"]["id"], "hall_v1")
        self.assertEqual(record["style"], "shrine_hall")
        self.assertEqual(buildings.entrance(record), [6, 0, 3])
        self.assertEqual(rows(hall)[0]["record"]["build"]["id"], "facade_v1")
        self.assertEqual(rows(site(usage="422"))[0]["record"]["use"], "unknown")
        self.assertEqual(rows(site(usage="441", floors=1), street())[0]["record"]["build"]["id"], "span_v1")

    def test_closed_site_and_kit_selection(self):
        base = rows(site(), street())[0]["record"]
        for mode, model in (("fixed", "temple_50"), ("pool", "temple_small"), ("landmark", "tokyo_skytree")):
            selected = dict(base, build=dict(mode=mode, id=model))
            buildings.validate(selected)
            self.assertIsNone(buildings.entrance(selected))
            with self.assertRaises(ValueError):
                buildings.validate(dict(selected, appearance={}))
        for item in (dict(script="/path"), dict(id="../../a"), dict(tags=["unapproved"]),
                     dict(build=dict(mode="landmark", id="unknown")), dict(generation_key="BAD"),
                     dict(build=dict(mode="generator", id="facade_v1", params={"entrance_bay": 100})),
                     dict(build=dict(mode="generator", id="facade_v1", params={"bay_m": True})),
                     dict(appearance={"wall_color": "#12345G"}), dict(yaw_deg=float("nan"))):
            with self.subTest(item=item), self.assertRaises(ValueError):
                buildings.validate(dict(base, **item))


if __name__ == "__main__":
    unittest.main()
