# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic checks for terrain, field outlines, tree attributes and offline reuse."""

from io import BytesIO
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import zlib

import landscape as land


PILOT = (139.76824, 35.69535, 139.77376, 35.69985)
SAMPLE = (139.771, 35.6976)
FOREST = dict(type="way", id=12, tags=dict(natural="wood", leaf_cycle="evergreen", phone="private"),
              geometry=[dict(lon=x, lat=y) for x, y in (
                  (139.769, 35.697), (139.771, 35.697), (139.770, 35.696), (139.769, 35.697))])
COVER = json.dumps(dict(elements=[FOREST], osm3s=dict(timestamp_osm_base="sample"))).encode()


def tile():
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    # Every row is flat at 2.50 m. Exercise each RGB filter with known deltas.
    pixels = b"\x00\x00\xfa"
    raw = b"\0" + pixels*256
    raw += b"\1" + pixels + bytes(255*3)
    raw += b"\2" + bytes(256*3)
    raw += b"\3\0\0\x7d" + bytes(255*3)
    raw += (b"\4" + bytes(256*3))*252
    header = struct.pack(">II5B", 256, 256, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


class LandscapeTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_signed_terrain_values_voids_and_filters(self):
        pixels = land._png(tile())
        for row in (0, 1, 2, 3, 4, 255):
            for col in (0, 13, 255):
                self.assertEqual(land._height(pixels, col, row), 2.5)
        pixels[:9] = bytes.fromhex("FFFFFF800000000000")
        self.assertEqual(land._height(pixels, 0, 0), -0.01)
        self.assertIsNone(land._height(pixels, 1, 0))
        self.assertEqual(land._height(pixels, 2, 0), 0)
        with self.assertRaises(ValueError):
            land._png(tile()[:-12])
        with self.assertRaises(ValueError):
            land._png(tile()[:-1] + b"\0")

    def test_grid_centers_bracket_selection_and_reuse_parent(self):
        missing = []
        def fetch(url, size):
            if "/dem_png/14/" in url:
                return tile()
            missing.append(HTTPError(url, 404, "Missing", {}, BytesIO(b"missing")))
            raise missing[-1]

        with patch.object(land, "_fetch", side_effect=fetch) as download:
            grid, sources = land._terrain(self.root, PILOT, True, [])
            self.assertTrue(missing and all(exc.closed for exc in missing))
            self.assertEqual(grid["models"], ["DEM10B"])
            self.assertEqual(grid["cols"]*grid["rows"], len(grid["z_m"]))
            self.assertEqual(set(grid["z_m"]), {2.5})
            self.assertIn("gsi-dem", sources)
            w, s, e, n = grid["bbox"]
            self.assertTrue(w <= PILOT[0] and s <= PILOT[1] and e >= PILOT[2] and n >= PILOT[3])
            self.assertEqual(land._terrain(self.root, PILOT, False, [])[0], grid)
            self.assertEqual(land._terrain(self.root, PILOT, True, [])[0], grid)
            self.assertEqual(download.call_count, 4)

    def test_zone_ix_and_inventory_units(self):
        xy = land._project(*SAMPLE)
        self.assertEqual(land._lonlat(*xy), list(SAMPLE))
        row = b"oak   tall  way   12.50 0     123   "
        names = ["樹種", "区分", "通称道路名", "樹高m", "枝張ｍ", "幹周cm"]
        fields = {name: slice(6*i, 6*(i+1)) for i, name in enumerate(names)}
        attrs = land._tree_attrs(row, fields)
        self.assertEqual(attrs["height_m"], 12.5)
        self.assertEqual(attrs["trunk_circumference_cm"], 123)
        self.assertNotIn("crown_diameter_m", attrs)
        with self.assertRaisesRegex(ValueError, "checked release"):
            land._trees(b"changed archive", PILOT)

    def test_cover_only_closed_polygons_and_tag_allowlist(self):
        rows = [FOREST, dict(FOREST, id=13, tags=dict(landuse="farmland", crop="rice")),
                dict(FOREST, id=14, geometry=FOREST["geometry"][:-1]),
                dict(type="node", id=1, lon=SAMPLE[0], lat=SAMPLE[1], tags=dict(natural="tree"))]
        raw = json.dumps(dict(elements=rows, osm3s=dict(timestamp_osm_base="sample"))).encode()
        items, _ = land._parse_cover(raw, PILOT)
        self.assertEqual([o["kind"] for o in items], ["vegetation", "field", "tree"])
        self.assertNotIn("phone", items[0]["attrs"])
        self.assertEqual(items[0]["attrs"]["leaf_cycle"], "evergreen")
        self.assertEqual(items[1]["attrs"]["crop"], "rice")
        tree = dict(items[2], id="tokyo-trees/1")
        land._link_trees([tree], items)
        self.assertEqual(items[2]["attrs"]["possible_match"], tree["id"])

    def test_independent_failures_offline_subset_and_damaged_snapshot(self):
        def fetch(url, limit):
            if url.startswith(land.OVERPASS):
                return COVER
            raise OSError("Unavailable")

        with patch.object(land, "_fetch", side_effect=fetch) as network:
            _, features, sources, warnings = land.load(self.root, PILOT, lambda _: None, True)
            self.assertTrue(warnings)
            self.assertEqual(list(sources), ["osm-cover"])
            self.assertEqual(features[0]["id"], "osm-cover/way/12")
            network.reset_mock()
            subset = (139.769, 35.696, 139.771, 35.697)
            self.assertEqual(land.load(self.root, subset, lambda _: None, False)[1], features)
            (self.root / "landscape" / sources["osm-cover"]["sha256"]).write_bytes(b"changed")
            _, features, _, warnings = land.load(self.root, PILOT, lambda _: None, False)
            self.assertEqual(features, [])
            self.assertIn("Damaged", warnings[-1])
            network.assert_not_called()


if __name__ == "__main__":
    unittest.main()
