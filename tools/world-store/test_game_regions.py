# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic survey windows and checks on isolated regional publication."""

from itertools import combinations
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import game_regions as regions
import network
import production
from world_store import encode


def example():
    def way(ref, nodes, points, **tags):
        return dict(type="way", id=ref, nodes=nodes, tags=tags,
                    geometry=[dict(lon=x, lat=y) for x, y in points])

    origin = (139., 35.)
    return dict(osm3s=dict(timestamp_osm_base="test"), elements=[
        way(10, [1, 2], [(138.999, 35.), origin], highway="service",
            surface="gravel", oneway="yes", name="do not retain"),
        way(11, [2, 3], [origin, (139., 35.001)], highway="residential"),
        way(12, [2, 4], [origin, (139.001, 35.)], highway="residential"),
        way(13, [5, 2], [(139., 34.999), origin], railway="rail", bridge="yes", layer="1"),
        dict(type="relation", id=20, tags=dict(restriction="no_left_turn"), members=[
            dict(type="way", ref=10, role="from"),
            dict(type="node", ref=2, role="via"),
            dict(type="way", ref=11, role="to")])])


class RegionSample(unittest.TestCase):
    def test_disjoint_equal_area_windows(self):
        boxes = []
        self.assertEqual({v["region"] for v in regions.SITES.values()}, set(regions.AREA_KM2))
        for name, site in regions.SITES.items():
            self.assertRegex(name, "^game_[a-z_]+$")
            box = regions.bounds(site)
            snapshot = dict(objects={}, bbox=box, rules=[], osm={})
            inputs = regions.freeze(name, "source", snapshot, "terrain")
            self.assertAlmostEqual(network._union(inputs["boxes"]), 250000., delta=18.)
            boxes.append(box)
        for (a, b, c, d), (e, f, g, h) in combinations(boxes, 2):
            self.assertTrue(c < e or g < a or d < f or h < b)

    def test_complete_ways_restrictions_and_separate_rail(self):
        data = regions.parse(encode(example()).encode(), [138.9995, 34.9995, 139.0005, 35.0005])
        self.assertNotIn("do not retain", encode(data))
        self.assertEqual(data["osm"]["license"], "ODbL-1.0")
        graph = network.graph(regions.freeze("sample", "sha", data, "revision"))
        self.assertEqual(len(graph["edges"]), 4)
        self.assertTrue(all(edge["verified"] for edge in graph["edges"]))
        self.assertEqual(len(graph["turns"]["blocked"]), 1)
        self.assertEqual(len([n for n in graph["nodes"] if n["osm_id"] == 2]), 2)
        for edge in graph["edges"]:
            self.assertLess(edge["core_m"], 60.)
            self.assertGreater(edge["core_m"], 40.)
            if edge["network"] == "rail":
                self.assertFalse(edge["eligible"])
                self.assertTrue(all(edge["id"] not in m for m in graph["movements"]))

    def test_fail_closed_on_partial_observations(self):
        for damage in ("missing", "timeout", "empty", "duplicate", "invalid"):
            data = example()
            if damage == "missing":
                data["elements"][0]["nodes"].pop()
            elif damage == "timeout":
                data["remark"] = "Query timed out"
            elif damage == "empty":
                data["elements"] = []
            elif damage == "duplicate":
                data["elements"].append(data["elements"][0])
            else:
                data["elements"][0]["geometry"][0]["lat"] = 200.
            with self.subTest(damage=damage), self.assertRaises(ValueError):
                regions.parse(encode(data).encode(), [138., 34., 140., 36.])

    def test_snapshot_reuse_and_foreign_run_protection(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            name = "game_ueno"
            with self.assertRaisesRegex(ValueError, "Missing region"):
                regions.window(root, name)
            raw = encode(example()).encode()
            with patch.object(regions.acquire._Downloads, "get",
                              side_effect=lambda url, path, limit: path.write_bytes(raw)) as get:
                digest, data = regions.window(root, name, True)
                self.assertEqual((digest, data), regions.window(root, name, True))
                self.assertEqual(get.call_count, 1)
            ptr = network.pointer(root, name)
            foreign = encode(dict(name=name, schema=network.SCHEMA, project="other")).encode()
            production.atomic(ptr, foreign)
            with self.assertRaisesRegex(ValueError, "conflicts"):
                regions.build(root, name, None, None)
            self.assertEqual(ptr.read_bytes(), foreign)
            src = network.base(root)/"regions"/(name+".json")
            production.atomic(src, json.dumps({"snapshot": "../unsafe"}).encode())
            with self.assertRaisesRegex(ValueError, "Invalid checkpoint"):
                regions.window(root, name)

    def test_atlas_does_not_move_island_pointer(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            base = regions.island._base(root)
            parent = production.pin(base, dict(dem={"old": 1}))
            current = base/"current.json"
            production.atomic(current, encode(dict(revision=parent)).encode())
            origin = current.read_bytes()
            with self.assertRaisesRegex(ValueError, "Fetch missing"):
                regions.terrain(root, ["game_shinjuku"])
            child = regions.terrain(root, [])
            self.assertNotEqual(child, parent)
            self.assertEqual(current.read_bytes(), origin)
            self.assertEqual(production.read(base, parent), dict(dem={"old": 1}))


if __name__ == "__main__":
    unittest.main()
