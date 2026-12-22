# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic seam and boundary ownership checks. Run with Python 3.9+."""

from copy import deepcopy
import json
import unittest

import tile_seams


def tile(x, y=0):
    w, s = x*.001, y*.001
    bounds = [w, s, w+.001, s+.001]
    grid = dict(origin_lon_lat=[w, s], meters_per_degree=[100000, 100000])
    return dict(x=x, y=y, window=f"tile_{x}_{y}", bbox=bounds,
                data=dict(features=[], graph=dict(nodes=[], edges=[]), reconstruction=dict(runs=[]),
                          environment=dict(grid=grid, buildings=[], objects=[])))


def transport(t, kind="street", owner="road", z=4., basis="modeled", axis=0, layer="0"):
    i = len(t["data"]["features"])
    start = [t["bbox"][0], .0005] if not axis else [.0005, t["bbox"][1]]
    end = [t["bbox"][2], .0005] if not axis else [.0005, t["bbox"][3]]
    index = t["y"] if axis else t["x"]
    if kind == "rail":
        path = [[*start, z, 100*index, basis, None], [*end, z, 100*index+100, basis, None]]
        t["data"]["features"].append(dict(world_id=owner, attrs={"layer":layer,"bridge":"yes"}))
        t["data"]["reconstruction"]["runs"].append(dict(path=path, feature=i, width_m=3.6))
        return
    profile = [[*start, z, 100*index, basis], [*end, z, 100*index+100, basis]]
    design = dict(width_m=5., structure="ground", lanes=2, profile=profile)
    t["data"]["features"].append(dict(world_id=owner, attrs={"layer":layer}, design=design))
    a, b = [f"cut_{owner}_{u}" for u in (index,index+1)]
    graph = t["data"]["graph"]
    for node in (a,b):
        graph["nodes"].append(dict(id=node, kind="boundary", z_m=z,
                                   grade_conflict=False, position_conflict=False))
    graph["edges"].append(dict(id=f"e{index}", a=a, b=b, feature=i, path=[start,end],
                               verified=True, start_m=100*index, end_m=100*index+100))


def claim(t, x, y=30, height=7):
    env = t["data"]["environment"]
    part = dict(floors=2, roof="gable", height_m=height)
    site = dict(id="house", anchor_m=[x,y,2], style="siding_house", use="home",
                build=dict(id="facade_v1"), parts=[part])
    env["buildings"].append(dict(record=site))
    env["objects"].append(dict(shape="point", id="p1", owner="street", points_m=[[x,y,2]],
                               kind="pole", params=dict(height_m=7)))
    env["objects"].append(dict(shape="line", id="stripe", owner="street"))


class BoundaryTests(unittest.TestCase):
    def test_half_open_ownership_separate_clipped_pieces_and_determinism(self):
        west, east = tile(-1), tile(0)
        claim(west, 100)
        claim(east, 0)
        transport(west)
        transport(east)
        original = deepcopy([west, east])
        result = tile_seams.build([east, west])
        self.assertEqual(original, [west, east])
        self.assertEqual(result["owners"], dict(buildings={"house":"tile_0_0"}, props={"p1":"tile_0_0"}))
        self.assertEqual(result["stats"]["duplicate_buildings"], 1)
        self.assertEqual(result["stats"]["duplicate_props"], 1)
        self.assertEqual(result["stats"]["street_joins"], 1)
        self.assertEqual(result["seams"][0]["joins"][0]["point"], [0,.0005,4])
        self.assertFalse(result["issues"])
        compact = [dict(t, data=tile_seams.compact(t["data"])) for t in original]
        self.assertEqual(result, tile_seams.build(json.loads(json.dumps(compact))))
        self.assertEqual(result, tile_seams.build(original))

    def test_corner_and_conflicting_copy(self):
        tiles = [tile(x,y) for x in (0,1) for y in (0,1)]
        for t in tiles:
            claim(t, 100-100*t["x"], 100-100*t["y"])
        tiles[0]["data"]["environment"]["buildings"][0]["record"]["parts"][0]["height_m"] = 8
        a = tile_seams.build(tiles)
        self.assertEqual(a["owners"]["buildings"]["house"], "tile_1_1")
        self.assertEqual(a["stats"]["seams"], 4)
        self.assertEqual(a["stats"]["duplicate_buildings"], 3)
        self.assertEqual(a["issues"][0]["facts"]["changed"], ["height_m"])

    def test_missing_tiles_do_not_imply_a_join(self):
        a,b = tile(0),tile(2)
        self.assertEqual(tile_seams.build([a,b])["seams"], [])
        with self.assertRaises(ValueError):
            tile_seams.build([a,a])
        b["x"] = 1
        with self.assertRaises(ValueError):
            tile_seams.build([a,b])

    def test_no_proximity_links_or_false_turns(self):
        a,b = tile(0),tile(1)
        transport(a, owner="a")
        transport(b, owner="b")
        transport(a, "rail", "viaduct", 8, "observed")
        transport(b, "rail", "viaduct", 8, "observed")
        result = tile_seams.build([a,b])
        self.assertEqual(result["stats"]["unmatched"], 2)
        self.assertEqual(result["stats"]["rail_joins"], 1)
        self.assertEqual(result["stats"]["street_joins"], 0)
        self.assertEqual({i["window"] for i in result["issues"]}, {a["window"],b["window"]})

    def test_layer_verification_direction_and_ambiguity(self):
        a,b = tile(0),tile(1)
        transport(a)
        transport(b, layer="1")
        self.assertEqual(tile_seams.build([a,b])["stats"]["structure"], 1)
        b["data"]["features"][0]["attrs"]["layer"] = "0"
        edge = b["data"]["graph"]["edges"][0]
        edge["verified"] = False
        self.assertEqual(tile_seams.build([a,b])["stats"]["topology"], 1)
        edge["verified"] = True
        edge["a"] = "different"
        b["data"]["graph"]["nodes"][0]["id"] = "different"
        self.assertEqual(tile_seams.build([a,b])["stats"]["topology"], 1)
        b["data"]["graph"]["edges"].append(deepcopy(edge))
        self.assertEqual(tile_seams.build([a,b])["stats"]["ambiguous"], 1)

    def test_rail_correction_preserves_observed_survey(self):
        a,b = tile(0,-1),tile(0,0)
        transport(a,"rail","deck",7,"estimated",axis=1)
        transport(b,"rail","deck",7.15,"observed",axis=1)
        result = tile_seams.build([a,b])
        self.assertEqual(result["stats"]["height_resolved"], 1)
        join, = result["seams"][0]["joins"]
        self.assertEqual((join["a_end"], join["b_end"]), (-1,0))
        self.assertEqual(join["point"], [.0005,0,7.15])
        self.assertEqual(a["data"]["reconstruction"]["runs"][0]["path"][-1][2], 7)
        a["data"]["reconstruction"]["runs"][0]["path"][-1][4] = "observed"
        self.assertEqual(tile_seams.build([a,b])["stats"]["height_conflicts"], 1)

    def test_rail_cut_can_move_within_grade_but_turnout_is_fixed(self):
        a, b = tile(0), tile(1)
        transport(a, "rail", "deck", 7, "estimated")
        transport(b, "rail", "deck", 7.2, "estimated")
        runs = [t["data"]["reconstruction"]["runs"][0]["path"] for t in (a,b)]
        for path, x in zip(runs, (.00097, .00103)):
            path.insert(1, [x, .0005, path[0][2], x*100000, "estimated", None])
        result = tile_seams.build([a,b])
        self.assertEqual(result["seams"][0]["joins"][0]["point"][2], 7.1)
        runs[0][-1][5] = runs[1][0][5] = "switch"
        self.assertEqual(tile_seams.build([a,b])["stats"]["height_conflicts"], 1)

    def test_local_grade_limits_and_unknown_heights(self):
        a,b = tile(0),tile(1)
        transport(a,"rail","deck",7,"estimated")
        transport(b,"rail","deck",7.15,"observed")
        a["data"]["reconstruction"]["runs"][0]["path"][0][0] = .00099
        transport(a,z=None, basis="unknown")
        transport(b,z=2)
        result = tile_seams.build([a,b])
        self.assertEqual(result["stats"]["height_missing"], 1)
        self.assertEqual(result["stats"]["height_conflicts"], 1)
        self.assertEqual(result["seams"][0]["joins"], [])

    def test_different_width_and_terrain_gaps_stay_visible(self):
        a,b = tile(0),tile(1)
        transport(a)
        transport(b)
        b["data"]["features"][0]["design"]["width_m"] = 6
        for t in (a,b):
            t["data"]["terrain"] = dict(bbox=t["bbox"], cols=2, rows=2,z_m=[1,1,1,1])
        result = tile_seams.build([a,b])
        self.assertEqual(result["stats"]["width"], 1)
        self.assertEqual(result["stats"]["aligned"], 1)
        self.assertGreater(result["stats"]["terrain_samples"],0)
        self.assertEqual(result["stats"]["terrain_missing"],0)
        b["data"]["terrain"]["z_m"] = [None,1,2,1]
        result = tile_seams.build([a,b])
        self.assertGreater(result["stats"]["terrain_missing"],0)
        self.assertGreater(result["stats"]["terrain_conflicts"],0)
        self.assertTrue(all(p[2] is None for p in result["seams"][0]["terrain"]["points"]))


if __name__ == "__main__":
    unittest.main()
