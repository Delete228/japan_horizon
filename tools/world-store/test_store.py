# SPDX-License-Identifier: GPL-3.0-only
"""End-to-end store checks using only generated records."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from zipfile import ZipFile

import world_store as store


WINDOW = (139.0, 35.0, 139.2, 35.2)
WAY = {"type": "way", "id": 7, "tags": {"railway": "rail", "bridge": "viaduct", "layer": "2"},
       "geometry": [{"lon": 139.1, "lat": 35.1}, {"lon": 139.12, "lat": 35.13}]}
NODE = {"type": "node", "id": 7, "tags": {"railway": "level_crossing"}, "lon": 139.1, "lat": 35.1}


class StoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.db = store.connect(self.root, create=True)
        self.addCleanup(self.db.close)
        self.manifest = self.root / "manifest.json"
        self.raw = self.root / "raw.json"
        self.entry = dict(key="rail", path="raw.json", format="overpass", crs="OGC:CRS84",
                          publisher="Fixture", url="https://example.org", license="Synthetic",
                          credit="Test", version="1")
        self.raw.write_text(store.encode({"elements": [WAY, NODE]}), encoding="utf-8")

    def load(self, *entries):
        self.manifest.write_text(store.encode({"sources": entries}), encoding="utf-8")
        store.ingest(self.db, self.root, self.manifest)

    def test_repeat_import_offline_rebuild_and_integrity(self):
        self.load(self.entry)
        self.load(self.entry)
        self.assertEqual(store.verify(self.db, self.root), 2)
        exported = store.snapshot_manifest(self.db)
        self.raw.unlink()
        self.manifest.write_text(store.encode(exported), encoding="utf-8")
        with closing(store.connect(self.root / "rebuilt", create=True)) as rebuilt:
            store.ingest(rebuilt, self.root / "rebuilt", self.manifest)
            self.assertEqual(store.query(self.db, WINDOW), store.query(rebuilt, WINDOW))
        blob = self.root / exported["sources"][0]["path"]
        blob.write_bytes(b"x" * blob.stat().st_size)
        with self.assertRaisesRegex(ValueError, "Damaged"):
            store.verify(self.db, self.root)

    def test_spatial_index_preserves_separate_nodes_and_ways(self):
        self.load(self.entry)
        self.assertTrue(store.query(self.db, WINDOW, limit=1)["truncated"])
        self.assertEqual(store.query(self.db, (138, 34, 138.9, 35))["features"], [])
        row = store.query(self.db, WINDOW, "railway")["features"][0]
        self.assertEqual(row["id"], "rail/way/7")
        self.assertEqual(row["attrs"], WAY["tags"])
        self.assertNotIn("paths", row)
        self.assertEqual(store.query(self.db, WINDOW, "crossing")["features"][0]["id"], "rail/node/7")
        with self.assertRaises(ValueError):
            store.query(self.db, (1, 2, 0, 4))

    def test_bad_batch_rolls_back_preserving_previous_release(self):
        self.load(self.entry)
        self.raw.write_text(store.encode({"elements": [NODE]}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            self.load(self.entry)
        with self.assertRaisesRegex(ValueError, "Missing license"):
            self.load(dict(self.entry, key="new"), dict(self.entry, license=""))
        self.assertEqual([r["key"] for r in store.inventory(self.db)], ["rail"])
        self.assertEqual(store.verify(self.db, self.root), 2)
        with self.assertRaisesRegex(ValueError, "Checksum"):
            self.load(dict(self.entry, key="new", sha256="0" * 64))

    def test_bad_geometry_and_partial_response_never_appear(self):
        invalid = dict(NODE, lon=200)
        for data in ({"elements": [WAY, invalid]}, {"elements": [NODE], "remark": "timeout"},
                     {"elements": []}, {"elements": [NODE, NODE]}):
            self.raw.write_text(store.encode(data), encoding="utf-8")
            with self.assertRaises((ValueError, sqlite3.IntegrityError)):
                self.load(self.entry)
            self.assertEqual(store.query(self.db, WINDOW)["features"], [])
            self.assertEqual(list(store.inventory(self.db)), [])

    def test_corridor_parts_and_zero_height_station(self):
        route = {"geometry": {"type": "MultiLineString", "coordinates": [
            [[138, 34], [138.9, 34.9]], [[140, 36], [140.1, 36.1]]]}, "properties": {}}
        point = {"geometry": {"type": "Point", "coordinates": [139.1, 35.1]},
                 "properties": {"駅名": "駅", "高さ": 0}}
        with ZipFile(self.raw, "w") as z:
            z.writestr("x_railway.geojson", store.encode({"features": [route]}))
            z.writestr("x_station.geojson", store.encode({"features": [point]}))
        self.load(dict(self.entry, format="rail-reference"))
        self.assertEqual(store.query(self.db, WINDOW, "corridor")["features"], [])
        hits = store.query(self.db, (137, 33, 139.2, 35.2), "corridor", geometry=True)
        self.assertEqual(len(hits["features"][0]["paths"]), 1)
        self.assertEqual(store.query(self.db, WINDOW, "stop")["features"][0]["attrs"], {"name": "駅"})

    def test_preview_escapes_external_text_and_never_overwrites(self):
        unsafe = "</script><script>alert(1)</script>"
        self.load(dict(self.entry, credit=unsafe))
        output = self.root / "map.html"
        self.assertEqual(store.preview(self.db, WINDOW, unsafe, output), 2)
        html = output.read_text(encoding="utf-8")
        self.assertNotIn(unsafe, html)
        self.assertNotIn("__WORLD_DATA__", html)
        self.assertIn("rail/way/7", html)
        with self.assertRaises(FileExistsError):
            store.preview(self.db, WINDOW, unsafe, output)


if __name__ == "__main__":
    unittest.main()
