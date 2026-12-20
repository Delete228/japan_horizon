# SPDX-License-Identifier: GPL-3.0-only
"""Offline coverage of synthetic selections, including valid zero heights."""

from copy import deepcopy
import json
import unittest

import acquire
from source_coverage import report


def index(selection, **kwargs):
    rows = report(selection, **kwargs)
    return {r["layer"]: r for r in rows}


class CoverageTests(unittest.TestCase):
    def test_no_surveys_and_empty_surveys_differ(self):
        rows = report({})
        self.assertEqual([r["layer"] for r in rows], [
            "terrain", "water", "road_positions", "road_heights", "rail", "buildings", "land_cover"])
        self.assertTrue(all(r["status"] == "missing" for r in rows))
        bbox = [139, 35, 139.001, 35.001]
        key, _ = acquire.osm_query(bbox, {"rail", "street"})
        data = dict(bbox=bbox, sources={key: {}, "osm-cover": {}, "osm-sites": {}})
        rows = index(data)
        for layer in ("rail", "road_positions", "land_cover", "buildings"):
            self.assertEqual(rows[layer]["status"], "empty")
        self.assertEqual(rows["water"]["status"], "missing")
        # A different query key cannot prove that a survey searched this window.
        self.assertEqual(index(dict(data, bbox=[139, 35, 139.002, 35.002]))["rail"]["status"], "missing")

    def test_graph_samples_only_and_no_mutation(self):
        data = dict(sources={"dem": {"version": "test"}, "osm": {}, "surface": {}},
                    terrain=dict(source="dem", cols=3, rows=1, z_m=[-4, None, 0]),
                    graph=dict(nodes=[dict(z_m=0), dict(z_m=None), dict(z_m=5)],
                               crossings=[dict(kind="uncertain"), dict(kind="separated")]),
                    features=[dict(kind="street", source="osm", network=dict(verified=True),
                                   design=dict(profile=[[0, 0, 90]])),
                              dict(kind="road", source="surface")])
        original = deepcopy(data)
        rows = index(data)
        self.assertEqual(original, data)
        self.assertEqual(index(dict(data, features=data["features"][::-1])), rows)
        self.assertEqual(json.loads(json.dumps(rows, allow_nan=False)), rows)
        for layer in ("terrain", "road_heights"):
            row = rows[layer]
            self.assertEqual((row["status"], row["count"], row["total"]), ("partial", 2, 3))
        self.assertEqual(rows["terrain"]["versions"], {"dem": "test"})
        self.assertEqual(rows["road_heights"]["sources"], ["osm", "surface"])
        stats = rows["road_positions"]["details"]
        self.assertEqual((stats["verified_ways"], stats["crossings"], stats["unresolved"]), (1, 2, 1))
        data["graph"]["nodes"] = [dict(z_m=None)]
        self.assertEqual(index(data)["road_heights"]["status"], "missing")
        data["terrain"]["rows"] = 2
        with self.assertRaisesRegex(ValueError, "Terrain dimensions"):
            report(data)

    def test_conflicts_and_exclusions(self):
        data = dict(sources={"one": {}, "two": {}, "osm-sites": {}},
                    features=[dict(kind="building", source="one", conflicts={"floors": 2}),
                              dict(kind="outline", source="osm-sites", alternatives={"building": 0.8}),
                              dict(kind="street", source="two")],
                    graph=dict(nodes=[dict(z_m=2, grade_conflict=True, position_conflict=True)]))
        rows = index(data)
        for layer in ("buildings", "road_positions", "road_heights"):
            self.assertEqual(rows[layer]["status"], "conflicting")
        self.assertEqual(rows["buildings"]["details"]["conflict_fields"], {"floors": 1})
        self.assertEqual(rows["buildings"]["details"]["ambiguous"], 1)
        excluded = index(data, blocked=["one"])
        self.assertEqual(excluded["buildings"]["status"], "blocked")
        self.assertEqual(excluded["buildings"]["blocked"], ["one"])
        self.assertEqual(excluded["road_heights"], rows["road_heights"])

    def test_inventory_counts_arent_area_percentages(self):
        data = dict(sources={"s": {}, "tokyo-lidar": {}}, features=[
            dict(kind="railway", source="s", profile=[[0, 0, 0]], evidence=dict(tiles=["a"])),
            dict(kind="railway", source="s"), dict(kind="water", source="s"),
            dict(kind="vegetation", source="s"), dict(kind="field", source="s"),
            dict(kind="tree", source="s"), dict(kind="tree", source="s")])
        rows = index(data)
        self.assertEqual(rows["rail"]["details"]["ways_with_samples"], 1)
        self.assertEqual(rows["rail"]["status"], "partial")
        self.assertEqual(rows["rail"]["sources"], ["s", "tokyo-lidar"])
        self.assertEqual(rows["land_cover"]["count"], 2)
        self.assertIsNone(rows["land_cover"]["total"])
        self.assertEqual(rows["water"]["status"], "available")
        self.assertIsNone(rows["water"]["total"])
