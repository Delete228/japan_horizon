# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic land-use and terrain checks. No geodata or network required."""

from copy import deepcopy
import json
from unittest import TestCase, mock

import environment_land as land


GRID = dict(origin_lon_lat=[139, 35], meters_per_degree=[90000, 110950], world_key="fixture")


def geo(x, y):
    return [139+x/90000, 35+y/110950]


def rect(x0, y0, x1, y1):
    return [(x0,y0), (x1,y0), (x1,y1), (x0,y1), (x0,y0)]


def feature(kind, uid, *paths, **attrs):
    return dict(kind=kind, world_id=uid, attrs=attrs,
                paths=[[geo(*p) for p in path] for path in paths])


def area(*features):
    bbox = geo(0,0) + geo(60,60)
    terrain = dict(cols=2, rows=2, bbox=bbox, z_m=[-2, 4, -2, 4])
    return dict(features=list(features), bbox=bbox, terrain=terrain)


def area_m2(item):
    path = item["points_m"]
    return abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(path, path[1:]))) / 2


def select(result, kind):
    return [o for o in land.build(result, GRID) if o["kind"] == kind]


class EnvironmentLandTests(TestCase):
    def test_water_banks_ignore_internal_edges_bridges_and_cut_lines(self):
        stream = feature("water", "w",
                         [(-5,15), (15,15), (15,35), (-5,15)],
                         [(-5,15), (15,35), (-5,35), (-5,15)], name="試験川")
        road = feature("street", "bridge", [(10,0),(10,60)], bridge="yes", width="7")
        result = area(stream, road)
        water = select(result, "water")
        self.assertEqual(sum(map(area_m2, water)), 300)
        for item in water:
            self.assertEqual(item["params"]["kind"], "river")
            self.assertEqual(item["points_m"][0], item["points_m"][-1])
            self.assertAlmostEqual(item["params"]["slope_deg"], 5.71, places=2)
            for x,y,z in item["points_m"]:
                self.assertAlmostEqual(z, x*.1-2, delta=.000501)
        lines = select(result, "shore")
        self.assertEqual(len(lines), 3)
        for item in lines:
            a, b = item["points_m"]
            self.assertTrue(a[0] == b[0] == 15 or a[1] == b[1])

    def test_lots_require_unambiguous_evidence_and_respect_roads_and_holes(self):
        parcel = feature("parcel", "plot", rect(0,0,30,30), rect(3,3,7,7))
        bare = feature("parcel", "unrelated", rect(35,0,60,20))
        house = feature("building", "building", rect(10,10,20,20), usage="411")
        house["parcel_hints"] = ["plot"]
        street = feature("street", "street", [(25,-5), (25,35)])
        street["design"] = {"width_m": 4}
        result = area(bare, parcel, house, street)
        lots = select(result, "lot")
        self.assertEqual(sum(map(area_m2, lots)), 900 - 16 - 100 - 120)
        self.assertEqual({o["params"]["kind"] for o in lots}, {"yard"})
        self.assertEqual({o["state"] for o in lots}, {"generated"})
        self.assertFalse(select(result, "field"))
        factory = feature("building", "factory", rect(1,20,7,29), usage="441")
        factory["parcel_hints"] = ["plot"]
        self.assertFalse(select(area(parcel, house, factory), "lot"))
        self.assertEqual(select(area(parcel, factory), "lot")[0]["params"]["kind"], "industrial")

    def test_parking_point_is_only_a_generated_hint(self):
        result = area(feature("place", "p1", [(20,20)], amenity="parking"),
                      feature("place", "p2", [(35,20)], amenity="parking", level="-1"),
                      feature("place", "p3", [(45,20)], amenity="parking_entrance"))
        lots = select(result, "lot")
        self.assertEqual(len(lots), 1)
        self.assertEqual(lots[0]["params"]["kind"], "parking")
        self.assertEqual(lots[0]["state"], "generated")
        self.assertAlmostEqual(area_m2(lots[0]), 12.5)

    def test_agriculture_stays_unknown_without_specific_evidence(self):
        outline = rect(-5,-5,65,65)
        raw = area(feature("field", "unknown", outline, cover="farmland"))
        self.assertEqual({o["params"]["kind"] for o in select(raw, "field")}, {"unknown"})
        self.assertFalse(select(raw, "crop_row"))
        result = area(feature("field", "survey", outline, land_type="paddy"),
                      feature("field", "alternate", outline, cover="farmland"),
                      feature("road", "surface", rect(10,0,20,60)),
                      feature("building", "b", rect(35,0,45,60)))
        pieces = select(result, "field")
        self.assertEqual(sum(map(area_m2,pieces)), 40*60)
        self.assertEqual({o["params"]["kind"] for o in pieces}, {"paddy"})
        self.assertEqual({o["params"]["season"] for o in pieces}, {"unknown"})
        rows = select(result, "crop_row")
        self.assertTrue(rows)
        for row in rows:
            self.assertEqual(row["state"], "generated")
            x = [p[0] for p in row["points_m"]]
            self.assertTrue(max(x)<10 or min(x)>45 or min(x)>20 and max(x)<35)
            self.assertGreaterEqual(min(x), 0)
            self.assertLessEqual(max(x), 60)

    def test_crossing_boundaries_and_multiple_masks(self):
        field = feature("field", "orchard", rect(0,0,60,60), cover="orchard")
        # Both diagonals meet halfway up the square. The low triangle stays open.
        top = feature("building", "west", [(0,0), (60,60), (0,60)])
        right = feature("building", "east", [(60,0), (60,60), (0,60)])
        result = area(field, right, top)
        self.assertEqual(sum(map(area_m2, select(result, "field"))), 900)
        for o in select(result, "tree"):
            x,y,_ = o["points_m"][0]
            self.assertLess(y, min(x,60-x))

    def test_trees_keep_sizes_and_avoid_roads_water_and_buildings(self):
        result = area(feature("tree", "inventory", [(4,4)], height_m=8, crown_diameter_m=3),
                      feature("tree", "other", [(5,4)], possible_match="inventory"),
                      feature("tree", "obstructed", [(25,20)]),
                      feature("street", "lane", [(25,0),(25,60)], width="10"),
                      feature("building", "shed", rect(40,10,60,60)),
                      feature("water", "pond", rect(0,30,20,60), water="lake"),
                      feature("vegetation", "wood", rect(0,0,60,60), cover="forest",
                              leaf_type="needleleaved", leaf_cycle="evergreen"))
        trees = select(result, "tree")
        observed = [o for o in trees if o["state"] == "reported"]
        self.assertEqual(len(observed), 1)
        self.assertEqual(observed[0]["params"]["crown_m"], 3)
        self.assertEqual(observed[0]["params"]["height_m"], 8)
        self.assertGreater(len(trees), 5)
        for o in trees:
            x,y,z = o["points_m"][0]
            self.assertFalse(20<x<30 or x>40 and y>10 or x<20 and y>30)
            self.assertAlmostEqual(z, x*.1-2, delta=.000501)
            if o["state"] == "generated":
                self.assertEqual(o["params"]["kind"], "evergreen_conifer")

    def test_missing_dem_and_empty_selection(self):
        self.assertEqual(land.build(area(), GRID), [])
        result = area(feature("tree", "t", [(4,4)]),
                      feature("vegetation", "wood", rect(0,0,60,60), cover="wood"))
        result["terrain"] = {}
        self.assertEqual(len(select(result, "tree")), 1)
        patches = select(result, "vegetation")
        self.assertTrue(all(o["params"]["slope_deg"] is None for o in patches))
        self.assertEqual(sum(bool(o.get("issues")) for o in patches), 1)

    def test_replay_independent_of_input_order_and_other_details(self):
        result = area(feature("vegetation", "bushes", rect(0,0,20,20), cover="scrub"),
                      feature("vegetation", "stand", rect(25,0,60,60), cover="wood"),
                      feature("vegetation", "lawn", rect(0,25,20,50), cover="grass"))
        original = deepcopy(result)
        first = land.build(result, GRID)
        self.assertEqual(result, original)
        self.assertEqual(len(first), len({o["id"] for o in first}))
        self.assertTrue(any(o["kind"] == "shrub" for o in first))
        self.assertTrue(any(o["params"]["kind"] == "grass" for o in first))
        self.assertEqual(first, land.build(result, GRID))
        json.dumps(first, allow_nan=False)
        result["features"].reverse()
        second = land.build(result, GRID)
        for items in (first, second):
            for o in items:
                o.pop("feature")
        self.assertEqual(first, second)
        fixed = {o["id"] for o in first if o["kind"] == "tree"}
        result["features"].pop()
        self.assertEqual({o["id"] for o in select(result, "tree")}, fixed)
        self.assertNotEqual(land.build(result, GRID), land.build(result, dict(GRID,world_key="other")))

    def test_preview_bound(self):
        result = area(feature("vegetation", "wood", rect(0,0,60,60), cover="wood"))
        with mock.patch.object(land, "PREVIEW_LIMIT", 4):
            objects = land.build(result, GRID)
            self.assertEqual(len(objects), 4)
            self.assertIn("land_preview_limit", objects[-1]["issues"])

    def test_water_does_not_use_deck_levels_or_crack_over_dem_gaps(self):
        triangles = [[(0,0), (60,0), (60,60)], [(0,0), (60,60), (0,60)]]
        result = area(feature("water", "river", *triangles),
                      feature("bridge", "over", rect(0,0,60,60), z_min_m=45))
        result["terrain"]["z_m"] = [-2, None, None, 4]
        water = select(result, "water")
        self.assertEqual(len(water), 2)
        shared = {tuple(p) for p in water[0]["points_m"]} & {tuple(p) for p in water[1]["points_m"]}
        self.assertEqual(shared, {(0,0,-2), (60,60,-2)})
        self.assertTrue(all(o["params"]["ground"] == "preview" for o in water))
        self.assertTrue(all(o["params"]["slope_deg"] is None for o in water))

    def test_slot_coordinates_survive_a_neighboring_window(self):
        result = area(feature("vegetation", "stand", rect(0,0,60,60), cover="forest",
                              leaf_type="broadleaved", leaf_cycle="deciduous"))
        full = {o["id"]: o for o in select(result, "tree")}
        result["bbox"] = geo(20,0)+geo(60,60)
        clipped = select(result, "tree")
        self.assertTrue(clipped)
        self.assertLess(len(clipped), len(full))
        for item in clipped:
            self.assertEqual(item, full[item["id"]])
            self.assertEqual(item["params"]["kind"], "deciduous_broadleaf")
