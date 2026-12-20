# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic overlaps and data integrity. Never contact external services."""

from contextlib import closing
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import context_layers as context
import registry


BOX = (139, 35, 139.002, 35.002)
POLYGON = [[139, 35], [139.001, 35], [139.001, 35.001], [139, 35.001], [139, 35]]
POINT = [139.0005, 35.0005]
SOURCES = {"gml": {"format": "citygml", "publisher": "Test"}, "osm-sites": {}, "commons": {}}
JPEG = b"\xff\xd8\xffsynthetic\xff\xd9"


def feature(kind, ident, **attrs):
    point = kind in ("place", "photo")
    return dict(kind=kind, id=ident, source=ident.split("/")[0], attrs=attrs,
                paths=[[POINT] if point else POLYGON])


def building(key="one"):
    return feature("building", "gml/"+key, geometry="GroundSurface", height_m=10)


def outline(key="1"):
    return feature("outline", "osm-sites/way/"+key, height="14 m",
                   **{"building:levels": "3", "roof:shape": "flat"})


def page():
    fields = {"Artist": "<b>Artist</b>", "LicenseShortName": "CC BY 4.0",
              "LicenseUrl": "https://creativecommons.org/licenses/by/4.0"}
    info = dict(mime="image/jpeg", thumburl=context.PHOTO_HOSTS[0]+"x.jpg",
                descriptionurl="https://commons.wikimedia.org/wiki/File:X.jpg",
                extmetadata={k: dict(value=v) for k, v in fields.items()})
    return dict(pageid=1, title="File:X.jpg", imageinfo=[info],
                coordinates=[dict(primary=True, lon=POINT[0], lat=POINT[1])])


class RegistryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def match(self, *args):
        return registry.reconcile(self.root, list(args), SOURCES)

    def test_alias_reuse_and_conflicting_values(self):
        first, = self.match(building(), outline())
        self.assertRegex(first["world_id"], r"^obj_[0-9a-f]{32}$")
        self.assertEqual(first["attrs"]["height_m"], 10)
        self.assertEqual(first["conflicts"], dict(height_m=14))
        self.assertEqual(first["attrs"]["floors"], 3)
        self.assertEqual(first["derived_from"]["floors"], "osm-sites/way/1")
        second, = self.match(outline(), building("revised"))
        self.assertEqual(first["world_id"], second["world_id"])
        self.assertEqual(first["world_id"], self.match(building())[0]["world_id"])

    def test_previously_matched_outline_becomes_ambiguous(self):
        old, = self.match(building(), outline())
        reference, primary, _ = self.match(outline(), building(), building("adjacent"))
        self.assertEqual(old["world_id"], primary["world_id"])
        self.assertEqual(reference["identity_review"], primary["world_id"])
        self.assertNotEqual(reference["world_id"], primary["world_id"])
        reordered = self.match(building("adjacent"), building(), outline())
        self.assertEqual(reordered[-1]["world_id"], reference["world_id"])

    def test_ambiguous_outlines_and_places(self):
        a, b, other, point = self.match(building(), building("two"), outline(),
                                        feature("place", "osm-sites/node/3", shop="books"))
        self.assertEqual(len(other["alternatives"]), 2)
        self.assertEqual(point["ambiguous"], [a["world_id"], b["world_id"]])
        self.assertNotIn("places", a)
        self.assertEqual(len(self.match(building(), outline(), outline("2"))), 3)
        self.assertEqual(registry.overlap(POLYGON, [[x+1, y] for x, y in POLYGON]), 0)
        self.assertEqual(registry.overlap(POLYGON, POLYGON[::-1]), 1)

    def test_place_is_not_a_floor_and_neighbors_are_only_hints(self):
        items = self.match(building(), feature("place", "osm-sites/node/2", shop="books"),
                           *[feature("photo", "commons/"+str(i)) for i in range(3)])
        registry.neighbors(items, BOX)
        self.assertEqual(items[0]["places"], [items[1]["world_id"]])
        self.assertNotIn("shop", items[0]["attrs"])
        self.assertNotIn("level", items[1]["attrs"])
        self.assertEqual(len(items[0]["nearby"]), 2)

    def test_snapshot_atomicity_integrity_and_indices(self):
        features = self.match(building("second"), building("first"))
        result = dict(features=features, sources=SOURCES, bbox=BOX, crossings=[dict(a=0, b=1)])
        key = registry.save(self.root, result)
        bad = deepcopy(result)
        bad["features"][0] = bad["features"][1]
        with self.assertRaises(sqlite3.IntegrityError):
            registry.save(self.root, bad)
        self.assertEqual(registry.restore(self.root, key, False)["features"], features)
        self.assertEqual(registry.recent(self.root)[0]["count"], 2)
        self.assertEqual(registry.verify(self.root)["objects"], 2)
        short = registry.inspect(self.root, "gml/first", key)
        self.assertNotIn("paths", short)
        self.assertEqual(short["world_id"], features[1]["world_id"])
        with closing(sqlite3.connect(self.root / "world.sqlite3")) as db, db:
            db.execute("UPDATE objects SET data='{}'")
        with self.assertRaisesRegex(ValueError, "checksum"):
            registry.restore(self.root, key, False)

    def test_credits_and_hosts(self):
        f, _ = context.photo(page())
        self.assertEqual(f["attrs"]["credit"], "Artist")
        invalid = page()
        invalid["imageinfo"][0]["extmetadata"]["LicenseShortName"]["value"] = "CC BY-SA 4.0"
        self.assertIsNone(context.photo(invalid))
        invalid = page()
        invalid["imageinfo"][0]["thumburl"] = "https://example.org/image"
        self.assertIsNone(context.photo(invalid))
        invalid = page()
        invalid["coordinates"] = []
        self.assertIsNone(context.photo(invalid))

    def test_photo_cache_and_one_provider_failure(self):
        response = json.dumps(dict(query=dict(pages=[page()]))).encode()
        with patch("context_layers.fetch", return_value=response), \
             patch("acquire._Downloads.get", side_effect=OSError("unavailable")):
            rows, sources, warnings = context.load(self.root, BOX, lambda _: None, True)
        self.assertEqual(len(warnings), 1)
        self.assertEqual(set(sources), {"commons"})
        key = rows[0]["attrs"]["preview"]
        with patch("context_layers.fetch", return_value=JPEG) as download:
            self.assertIsNone(context.thumbnail(self.root, key, False))
            self.assertIsNone(context.thumbnail(self.root, sha256(b"unknown").hexdigest(), True))
            self.assertEqual(context.thumbnail(self.root, key, True), JPEG)
            self.assertEqual(context.thumbnail(self.root, key, False), JPEG)
            download.assert_called_once()
        with patch("context_layers.fetch", side_effect=AssertionError("offline download")):
            small = (139, 35, 139.0008, 35.0008)
            self.assertEqual(context.load(self.root, small, lambda _: None, False)[0], rows)
            self.assertEqual(registry.verify(self.root)["photos"], 1)
        with closing(context.connect(self.root)) as db, db:
            db.execute("UPDATE photos SET body=?", (b"damaged",))
        with self.assertRaisesRegex(ValueError, "checksum"):
            context.thumbnail(self.root, key, False)

    def test_small_online_photo_search_is_independent_of_larger_box(self):
        result = json.dumps(dict(query=dict(pages=[page()]))).encode()
        with patch("context_layers.fetch", return_value=result) as fetch, \
             patch("acquire._Downloads.get", side_effect=OSError("offline")):
            small = (139, 35, 139.0008, 35.0008)
            for bounds in (BOX, small, small):
                self.assertEqual(len(context.load(self.root, bounds, lambda _: None, True)[0]), 1)
            self.assertEqual(fetch.call_count, 2)

    def test_site_filter_and_unknown_units(self):
        row = dict(type="way", id=5, tags={"building": "house", "name": "private", "contact": "private",
                   "height": "10 ft", "building:levels": "2;3"}, geometry=[dict(lon=x, lat=y) for x, y in POLYGON])
        data = json.dumps(dict(elements=[row], osm3s=dict(timestamp_osm_base="test")))
        with patch("acquire._Downloads.get", side_effect=lambda u, path, n: path.write_text(data)):
            rows, _ = context.sites(BOX, None)
        self.assertNotIn("private", str(rows))
        shell = building()
        shell["attrs"].pop("height_m")
        merged, = self.match(shell, rows[0])
        self.assertNotIn("height_m", merged["attrs"])
        self.assertNotIn("floors", merged["attrs"])


if __name__ == "__main__":
    unittest.main()
