# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic streets with a one-meter test grid and absolute elevations."""

import copy
import unittest
from unittest.mock import patch

import streetscape


GRID = dict(origin_lon_lat=[0, 0], meters_per_degree=[1, 1], world_key="fixture")


def feature(kind, key, path, **attrs):
    return dict(kind=kind, attrs=attrs, world_id=key, paths=[path])


def block(highway="primary", surface="asphalt", **tags):
    path = [[x, 0] for x in range(0, 121, 5)]
    road = feature("street", "main", path, highway=highway, **tags)
    road["design"] = {"class": "street", "width_m": 6, "lanes": 2, "lanes_source": "osm",
                      "surface": surface, "structure": "ground",
                      "profile": [[x, y, 2+x/100, x, "modeled"] for x, y in path]}
    nodes = [dict(id=name, degree=1, lon=x, lat=0) for name, x in (("a", 0), ("b", 120))]
    edge = dict(id="road", a="a", b="b", feature=0, start_m=0, end_m=120, eligible=True)
    return dict(features=[road], bbox=[-10, -50, 130, 50], graph=dict(edges=[edge], nodes=nodes))


def kinds(rows):
    return {o["kind"] for o in rows}


class StreetTests(unittest.TestCase):
    def test_profile_width_elevation_and_determinism(self):
        data = block()
        original = copy.deepcopy(data)
        rows = streetscape.build(data, GRID)
        self.assertEqual(rows, streetscape.build(data, GRID))
        self.assertEqual(data, original)
        self.assertEqual(len({row["id"] for row in rows}), len(rows))
        self.assertEqual(kinds(rows), {"lamp", "sign", "sidewalk", "curb", "marking"})
        for row in rows:
            params = row["params"]
            self.assertEqual(row["feature"], 0)
            self.assertEqual(row["state"], "generated")
            self.assertEqual(params["road_id"], "main")
            for x, y, z in row["points_m"]:
                self.assertAlmostEqual(y, -params["t_m"], places=3)
                self.assertAlmostEqual(z, 2+x/100, delta=.001)
                if row["kind"] in ("sidewalk", "curb"):
                    self.assertAlmostEqual(abs(y)-params["width_m"]/2, 3)
        other = streetscape.build(data, dict(GRID, world_key="variant"))
        self.assertNotEqual(rows, other)
        self.assertEqual([o for o in rows if o["kind"] == "curb"],
                         [o for o in other if o["kind"] == "curb"])

    def test_no_furniture_on_unusable_edges_or_across_missing_samples(self):
        for structure, surface, eligible in [("tunnel", "asphalt", True), ("unknown", "asphalt", True),
                                             ("ground", "dirt", True), ("ground", "asphalt", False)]:
            data = block(surface=surface)
            data["features"][0]["design"]["structure"] = structure
            data["graph"]["edges"][0]["eligible"] = eligible
            self.assertEqual(streetscape.build(data, GRID), [])
        data = block()
        data["features"][0]["design"]["profile"][12][2] = None
        for o in streetscape.build(data, GRID):
            xs = [p[0] for p in o["points_m"]]
            self.assertTrue(max(xs) <= 55 or min(xs) >= 65)

    def test_walk_side_markings_and_lighting_follow_explicit_tags(self):
        data = block(sidewalk="both", lane_markings="no", lit="no", **{"sidewalk:left": "no"})
        rows = streetscape.build(data, GRID)
        self.assertFalse({"lamp", "marking"} & kinds(rows))
        self.assertEqual([o["params"]["side"] for o in rows if o["kind"] == "sidewalk"], ["right"])
        data = block(surface="unknown")
        self.assertEqual(streetscape.build(data, GRID), [])

    def test_guardrails_use_bridge_profile_above_water(self):
        data = block()
        data["features"][0]["design"]["structure"] = "bridge"
        data["features"].append(feature("water", "creek", [[0, -8], [120, -8], [120, 8], [0, 8], [0, -8]]))
        rows = streetscape.build(data, GRID)
        self.assertEqual(kinds(rows), {"guardrail", "marking"})
        self.assertEqual({o["params"]["side"] for o in rows if o["kind"] == "guardrail"},
                         {"left", "right"})

    def test_clearance_includes_narrow_obstacles_between_samples(self):
        data = block()
        for i, kind in enumerate(("building", "water", "outline", "bridge")):
            x = 12+20*i
            path = [[x, -8], [x+.1, -8], [x+.1, 8], [x, 8], [x, -8]]
            data["features"].append(feature(kind, kind, path))
        data["features"].append(feature("place", "entry", [[92, 4]], amenity="parking_entrance"))
        rows = streetscape.build(data, GRID)
        self.assertIn("curb", kinds(rows))
        for o in rows:
            xs = [p[0] for p in o["points_m"]]
            for x in (12, 32, 52):
                self.assertFalse(min(xs) <= x <= max(xs))
            if min(xs) <= 72 <= max(xs):
                self.assertEqual(o["kind"], "marking")  # Road paint can pass under a bridge.
            if o["kind"] in ("curb", "sidewalk") and o["params"]["side"] == "left":
                self.assertFalse(min(xs) <= 92 <= max(xs))

    def test_crosswalk_and_signal_are_visual_only_and_leave_junction_open(self):
        data = block()
        data["graph"]["nodes"][0].update(degree=4)
        graph = copy.deepcopy(data["graph"])
        rows = streetscape.build(data, GRID)
        self.assertEqual(graph, data["graph"])
        self.assertTrue({"signal", "crosswalk"} <= kinds(rows))
        for o in rows:
            self.assertGreaterEqual(o["points_m"][0][0], 4)
        data["features"].append(feature("furniture", "no_paint", [[6, 0]],
                                        highway="crossing", crossing="unmarked"))
        self.assertNotIn("crosswalk", kinds(streetscape.build(data, GRID)))

    def test_mapped_paint_and_props_do_not_infer_bus_stops_from_rail(self):
        data = block()
        data["features"].extend([
            feature("furniture", "zebra", [[18, -6], [22, -6], [22, 6], [18, 6], [18, -6]],
                    function="1110"),
            feature("furniture", "stop", [[25, -3], [25.4, -3], [25.4, 0], [25, 0], [25, -3]],
                    function="1120"),
            feature("furniture", "bus", [[50, -5]], highway="bus_stop"),
            feature("place", "drinks", [[60, 5]], amenity="vending_machine"),
            feature("place", "upstairs", [[70, 5]], amenity="vending_machine", level="1"),
            feature("stop", "rail", [[80, 5]], line="rail"),
            feature("place", "occupied", [[90, 5]], amenity="vending_machine"),
            feature("building", "house", [[89, 4], [91, 4], [91, 6], [89, 6], [89, 4]])])
        rows = streetscape.build(data, GRID)
        mapped = {o["feature"]: o for o in rows if o["state"] == "derived"}
        self.assertEqual({i: o["kind"] for i, o in mapped.items()},
                         {1: "crosswalk", 2: "marking", 3: "bus_stop", 4: "vending"})
        self.assertEqual(mapped[1]["params"]["width_m"], 4)
        self.assertEqual(mapped[1]["points_m"], [[20, 2.85, 2.2], [20, -2.85, 2.2]])
        self.assertEqual(mapped[2]["params"]["paint"], "stop")
        self.assertEqual(mapped[4]["points_m"][0][:2], [60, 5])
        self.assertEqual(mapped[4]["params"]["yaw_deg"], 180)
        for o in rows:
            if o["params"].get("paint") == "lane":
                self.assertFalse(18 <= o["params"]["s_m"] <= 25.4)

    def test_separate_lane_stripes_and_keep_conditional_road_closed(self):
        data = block()
        lane = feature("furniture", "divider", [[20, -.08], [26, -.08], [26, .08], [20, -.08]],
                       function="1030")
        lane["paths"].extend([[[20, -.08], [20, .08], [26, .08], [20, -.08]],
                              [[32, -.08], [38, -.08], [38, .08], [32, .08], [32, -.08]]])
        data["features"].append(lane)
        rows = streetscape.build(data, GRID)
        mapped = [o for o in rows if o["state"] == "derived"]
        self.assertEqual([o["params"]["s_m"] for o in mapped], [20, 32])
        self.assertTrue(all(o["params"]["width_m"] == .16 for o in mapped))
        for o in rows:
            if o["kind"] == "marking" and o["state"] == "generated":
                self.assertFalse(18 <= o["params"]["s_m"] <= 38)
        edge = data["graph"]["edges"][0]
        edge.update(eligible=False, verified=True, conditional=True, direction="forward", access="unknown")
        self.assertEqual(streetscape.build(data, GRID), mapped)
        self.assertFalse(edge["eligible"])
        edge["access"] = "restricted"
        self.assertEqual(streetscape.build(data, GRID), [])

    def test_wire_joins_two_poles_with_sag_and_respects_railway(self):
        data = block(highway="residential", surface="unknown")
        rows = streetscape.build(data, GRID)
        self.assertEqual(kinds(rows), {"pole", "wire"})
        poles = {o["id"]: o["points_m"][0] for o in rows if o["kind"] == "pole"}
        for o in rows:
            if o["kind"] == "wire":
                a, b = [poles[key] for key in o["params"]["poles"]]
                line = o["points_m"]
                self.assertEqual((line[0][:2], line[-1][:2]), (a[:2], b[:2]))
                self.assertAlmostEqual(line[2][2], (line[0][2]+line[-1][2])/2-.5, delta=.001)
        data["features"].append(feature("railway", "rail", [[60, -10], [60, 10]], bridge="yes"))
        for o in streetscape.build(data, GRID):
            xs = [p[0] for p in o["points_m"]]
            self.assertTrue(max(xs) < 58.1 or min(xs) > 61.9)

    def test_cap_is_reported_and_stable(self):
        with patch.object(streetscape, "MAX_OBJECTS", 2):
            rows = streetscape.build(block(), GRID)
        self.assertEqual(len(rows), 2)
        self.assertIn("limit", rows[-1]["issues"][0])


if __name__ == "__main__":
    unittest.main()
