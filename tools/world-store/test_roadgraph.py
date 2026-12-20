# SPDX-License-Identifier: GPL-3.0-only
"""Road graph regressions using synthetic street extracts and surface samples."""

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import roadgraph
import world_store


BOX = (139, 35, 139.004, 35.004)


def way(ident, vertices, **tags):
    return dict(type="way", id=ident, nodes=[v[0] for v in vertices],
                geometry=[dict(lon=139+x/1000, lat=35+y/1000) for _, x, y in vertices],
                tags=dict({"highway": "residential"}, **tags))


def horizontal(**tags):
    return way(1, [(1, -1, 2), (2, 2, 2), (3, 5, 2)], **tags)


def vertical(mid=2, **tags):
    return way(2, [(4, 2, 1), (mid, 2, 2), (5, 2, 3)], **tags)


class StreetTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def import_ways(self, *ways):
        path = self.root / "source.json"
        path.write_text(world_store.encode(dict(elements=ways)), encoding="utf-8")
        entry = dict(key="test", path=path.name, format="overpass", crs="OGC:CRS84",
                     publisher="Fixture", credit="Fixture", license="Fixture", version="1",
                     url="https://example.org")
        with closing(world_store.connect(self.root, create=True)) as db, db:
            world_store.import_one(db, self.root, self.root, entry)
            return world_store.query(db, BOX, geometry=True)["features"]

    def test_shared_ref_splits_edges_and_preserves_source_chainage(self):
        items = self.import_ways(horizontal(oneway="-1"), vertical(access="no", motorcar="yes"))
        graph = roadgraph.build(self.root, items, BOX)
        self.assertFalse(graph["warnings"])
        self.assertFalse(graph["crossings"])
        self.assertEqual(graph["stats"]["components"], 1)
        self.assertEqual(graph["stats"]["edges"], 4)
        self.assertEqual(graph["stats"]["junctions"], 1)
        self.assertEqual(graph["stats"]["boundaries"], 2)
        self.assertEqual(graph["stats"]["ends"], 2)
        node, = [n for n in graph["nodes"] if n["degree"] == 4]
        self.assertEqual(node["osm_id"], 2)
        self.assertEqual(node["kind"], "junction")
        first, second = [e for e in graph["edges"] if e["feature"] == 0]
        self.assertEqual((first["b"], second["a"]), (node["id"], node["id"]))
        self.assertEqual(first["path"][0][0], BOX[0])
        self.assertEqual(second["path"][-1][0], BOX[2])
        self.assertAlmostEqual(first["start_m"], 91.18, delta=.05)
        self.assertEqual(first["end_m"], second["start_m"])
        self.assertEqual(items[0]["network"]["direction"], "reverse")
        self.assertEqual(items[1]["network"]["access"], "open")
        self.assertEqual(items[0]["network"]["edge_ids"], [first["id"], second["id"]])
        reverse = roadgraph.build(self.root, items[::-1], BOX)
        self.assertEqual([e["id"] for e in graph["edges"]], [e["id"] for e in reverse["edges"]])

    def test_crossings_do_not_join_and_ignore_reference_rails(self):
        upper = way(1, [(1, 1, 2), (2, 3, 2)], bridge="yes", layer="2")
        lower = way(2, [(3, 2, 1), (4, 2, 3)], tunnel="yes", layer="-1")
        items = self.import_ways(upper, lower)
        items.insert(0, {"kind": "railway"})
        graph = roadgraph.build(self.root, items, BOX)
        self.assertEqual(graph["stats"]["components"], 2)
        self.assertEqual(graph["stats"]["separated"], 1)
        hit, = graph["crossings"]
        self.assertEqual((hit["a"], hit["b"], hit["upper"]), (1, 2, 1))
        self.assertAlmostEqual(hit["lon"], 139.002)
        self.assertAlmostEqual(hit["lat"], 35.002)

    def test_same_position_without_shared_ref_stays_disconnected(self):
        items = self.import_ways(horizontal(), vertical(mid=6))
        graph = roadgraph.build(self.root, items, BOX)
        self.assertEqual(graph["stats"]["uncertain"], 1)
        self.assertEqual(graph["stats"]["edges"], 2)
        self.assertEqual(graph["stats"]["components"], 2)
        self.assertIsNone(graph["crossings"][0]["upper"])
        self.assertTrue(all(len(e["path"]) == 3 for e in graph["edges"]))

    def test_conflicting_elevations_are_quarantined(self):
        items = self.import_ways(horizontal(), vertical())
        for item, z in zip(items, (3.1, 12.8)):
            item["profile"] = [[139.002, 35.002, z, 100]]
        graph = roadgraph.build(self.root, items, BOX)
        self.assertEqual(graph["stats"]["grade_conflicts"], 1)
        self.assertEqual(graph["stats"]["components"], 2)
        self.assertEqual(graph["crossings"][0]["kind"], "conflict")
        conflicts = [n for n in graph["nodes"] if n["grade_conflict"]]
        self.assertEqual(sorted(n["z_m"] for n in conflicts), [3.1, 12.8])

    def test_through_ways_with_incompatible_levels_do_not_connect(self):
        items = self.import_ways(horizontal(layer="2", bridge="yes"), vertical())
        graph = roadgraph.build(self.root, items, BOX)
        self.assertEqual(graph["stats"]["components"], 2)
        self.assertEqual(graph["stats"]["grade_conflicts"], 1)
        self.assertEqual(graph["crossings"][0]["kind"], "conflict")
        self.assertEqual(roadgraph._order(dict(bridge="yes"), dict(bridge="yes", layer="1")), 0)

    def test_clipped_crossing_at_border_and_empty_graph(self):
        self.assertEqual(roadgraph.build(self.root, [], BOX)["stats"]["edges"], 0)
        only = way(10, [(1, -1, -1), (2, 0, 0), (3, -1, 1)])
        graph = roadgraph.build(self.root, self.import_ways(only), BOX)
        self.assertEqual(graph["nodes"], [])
        self.assertEqual(graph["edges"], [])

    def test_bridge_approach_at_endpoint_connects_without_inferred_height(self):
        approach = way(1, [(1, 1, 2), (2, 2, 2)])
        bridge = way(2, [(2, 2, 2), (3, 3, 2)], bridge="yes", layer="1")
        graph = roadgraph.build(self.root, self.import_ways(approach, bridge), BOX)
        self.assertEqual(graph["stats"]["components"], 1)
        node, = [n for n in graph["nodes"] if n["kind"] == "through"]
        self.assertIsNone(node["z_m"])

    def test_coordinate_disagreement_and_missing_refs(self):
        stale = way(2, [(2, 2, 2.1), (4, 2, 3)])
        unverified = way(3, [(2, 2, 2), (5, 1, 1)])
        del unverified["nodes"]
        graph = roadgraph.build(self.root, self.import_ways(horizontal(), stale, unverified), BOX)
        self.assertEqual(graph["stats"]["position_conflicts"], 1)
        self.assertEqual(graph["stats"]["unverified_ways"], 1)
        self.assertTrue(graph["warnings"])
        self.assertTrue(any(not edge["verified"] for edge in graph["edges"]))
        self.assertEqual(graph["stats"]["components"], 3)

    def test_span_keys_survive_shape_edits_and_reversal(self):
        items = self.import_ways(way(1, [(1, 1, 2), (2, 3, 2)]))
        original = roadgraph.build(self.root, items, BOX)["edges"][0]
        with TemporaryDirectory() as folder:
            self.root = Path(folder).resolve()
            revised = self.import_ways(way(1, [(2, 3, 2), (3, 2, 1), (1, 1, 2)]))
            changed = roadgraph.build(self.root, revised, BOX)["edges"][0]
        self.assertEqual(original["id"], changed["id"])
        self.assertEqual(original["a"], changed["b"])
        self.assertNotEqual(original["length_m"], changed["length_m"])

    def test_reentry_creates_separate_edges_and_no_shortcut(self):
        items = self.import_ways(way(1, [(1, 2, 1), (2, 5, 1), (3, 5, 3), (4, 2, 3)]))
        graph = roadgraph.build(self.root, items, BOX)
        self.assertEqual(graph["stats"]["components"], 2)
        self.assertEqual(graph["stats"]["boundaries"], 2)
        first, second = graph["edges"]
        self.assertLess(first["end_m"], second["start_m"])
        self.assertNotEqual(first["b"], second["a"])

    def test_closed_way_and_routing_exceptions(self):
        ring = way(1, [(1, 1, 1), (2, 1, 2), (3, 2, 1), (1, 1, 1)], junction="roundabout",
                   access="private", **{"vehicle:conditional": "no @ (Mo-Fr)", "lanes:forward": "2",
                                        "phone": "private fixture"})
        items = self.import_ways(ring)
        self.assertFalse(roadgraph.read_ways(self.root, items)[1])
        self.assertEqual(items[0]["attrs"]["lanes:forward"], "2")
        self.assertNotIn("phone", items[0]["attrs"])
        graph = roadgraph.build(self.root, items, BOX)
        edge, = graph["edges"]
        self.assertEqual(edge["a"], edge["b"])
        self.assertEqual(edge["direction"], "forward")
        self.assertEqual(edge["access"], "restricted")
        self.assertTrue(edge["conditional"])
        self.assertEqual(graph["nodes"][0]["degree"], 2)
        self.assertEqual(roadgraph.direction({"oneway": "-1", "oneway:motorcar": "no"}), "both")
        self.assertEqual(roadgraph.direction({"oneway": "yes", "oneway:conditional": "no @ (Su)"}), "unknown")
        self.assertEqual(roadgraph.direction({"highway": "motorway"}), "forward")

    def test_no_verified_connections_from_modified_snapshots(self):
        items = self.import_ways(horizontal(), vertical())
        blob, = list((self.root/"objects").iterdir())
        blob.write_bytes(b"modified")
        graph = roadgraph.build(self.root, items, BOX)
        self.assertEqual(graph["stats"]["unverified_ways"], 2)
        self.assertEqual(graph["stats"]["components"], 2)
        self.assertTrue(any("Damaged" in message for message in graph["warnings"]))


if __name__ == "__main__":
    unittest.main()
