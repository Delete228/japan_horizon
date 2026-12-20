# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic public-coordinate parcels, local field extracts and PLATEAU tiles."""

from contextlib import closing
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import plots


AREA = (139.3998, 35.6332, 139.4000, 35.6334)
RING = [[139.3999, 35.6332], [139.3999, 35.6334], [139.4001, 35.6334], [139.3999, 35.6332]]


def geojson(*fields):
    return json.dumps(dict(type="FeatureCollection", features=[
        dict(type="Feature", properties=p, geometry=dict(type="Polygon", coordinates=[RING]))
        for p in fields
    ])).encode()


def tile(code):
    def text(tag, value):
        return bytes([tag * 8 + 2, len(value)]) + value

    # One clockwise exterior ring from (0, 0) through (16, 16).
    ring = bytes([9, 0, 0, 26, 32, 0, 0, 32, 31, 0, 15])
    feature = text(2, b"\0\0") + bytes([24, 3]) + text(4, ring)
    attrs = json.dumps({"luse:class_code": code, "gml:id": "farm"}).encode()
    layer = (text(1, b"luse") + text(2, feature) + text(3, b"attributes") +
             text(4, text(1, attrs)) + bytes([40, 16, 120, 2]))
    return text(3, layer)


def fetch(url, limit):
    if url.startswith(plots.GSI):
        return b'{"results":{"muniCd":"13201"}}'
    if url.startswith(plots.CKAN):
        resource = dict(name="13201_Test_公共座標9系_筆R_2026.geojson", url=plots.AIGID + "test")
        return json.dumps(dict(result=dict(license_id="cc-by", resources=[resource]))).encode()
    if url.startswith(plots.AIGID):
        return geojson({"ID": "1", "地図名": "A", "座標系": "公共座標9系", "owner": "private"},
                       {"ID": "1", "地図名": "B", "座標系": "公共座標9系"},
                       {"ID": "2", "地図名": "A", "座標系": "任意座標"})
    if url.startswith(plots.MVT):
        template = plots.ASSETS + "test_2025_citygml_luse/{z}/{x}/{y}.mvt"
        return json.dumps(dict(name="Test", tiles=[template], maxzoom=16)).encode()
    if url.startswith(plots.ASSETS):
        return tile("201")
    raise AssertionError(url)


class PlotTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def load(self, online=False):
        return plots.load(self.root, AREA, lambda _: None, online)

    def test_discovery_spatial_cache_and_public_coordinates(self):
        self.assertEqual(self.load(), ([], {}, []))
        with patch.object(plots._Fetch, "get", side_effect=fetch):
            features, sources, warnings = self.load(True)
        self.assertEqual(warnings, [])
        self.assertEqual(len(features), 3)
        self.assertEqual(len({f["id"] for f in features}), 3)
        self.assertEqual(sum(f["kind"] == "parcel" for f in features), 2)
        self.assertNotIn("private", json.dumps(features))
        self.assertEqual([f["attrs"]["land_type"] for f in features if f["kind"] == "field"], ["paddy"])
        for meta in sources.values():
            self.assertIn("sha256", meta)
            self.assertIn("credit", meta)
        with patch.object(plots._Fetch, "get", side_effect=AssertionError("Unexpected download")):
            self.assertEqual(self.load(True), (features, sources, warnings))
            self.assertEqual(self.load(), (features, sources, warnings))
            self.assertEqual(plots.load(self.root, (140, 35, 140.1, 35.1), print, False)[0], [])

    def test_partial_provider_failure(self):
        def partial(url, limit):
            if url.startswith(plots.CKAN):
                raise OSError("Unavailable")
            return fetch(url, limit)

        with patch.object(plots._Fetch, "get", side_effect=partial):
            features, _, warnings = self.load(True)
        self.assertEqual(len(warnings), 1)
        self.assertEqual([f["kind"] for f in features], ["field"])

    def test_maff_import_filters_attributes_and_reuses_same_extract(self):
        source = self.root / "farms.geojson"
        source.write_bytes(geojson(dict(polygon_uuid="0"*32, land_type=200, contact="hidden")))
        for _ in range(2):
            plots.import_maff(self.root, source, "2025", "Fixture")
        fields, sources, warnings = self.load()
        self.assertEqual(len(fields), 1)
        self.assertEqual(fields[0]["attrs"]["land_type"], "upland")
        self.assertNotIn("hidden", json.dumps(fields))
        self.assertEqual(len(sources), 1)
        self.assertEqual(warnings, [])

    def test_mvt_classes_and_clip(self):
        self.assertFalse(list(plots._land_use(tile("212"), 1, 1, 2)))
        record, = plots._land_use(tile("260"), 1, 1, 2)
        self.assertEqual(record[3]["land_type"], "unknown")
        ring = plots._clip([[-5, 0], [5, 0], [5, 5], [-5, 5]], 4)
        self.assertEqual({tuple(p) for p in ring}, {(0, 0), (0, 4), (4, 0), (4, 4)})
        with self.assertRaises(ValueError):
            list(plots._fields(b"\x1a\x04\x00"))

    def test_consolidate_fragments_and_rollback(self):
        record = ("field", "f", [RING], {})
        meta = {"license": "Test"}
        with closing(plots._connect(self.root)) as db:
            plots._save(db, "source", meta, b"test", [record, record])
            with self.assertRaises(ValueError):
                plots._save(db, "invalid", meta, b"test", [record, ("field", "f", [], {})])
            self.assertIsNone(plots._source(db, "invalid"))
        features, _, _ = self.load()
        self.assertEqual(len(features), 1)
        self.assertEqual(len(features[0]["paths"]), 2)

    def test_safe_hosts_and_budget(self):
        fetcher = plots._Fetch()
        with patch("plots.build_opener") as opener:
            with self.assertRaises(ValueError):
                fetcher.get("https://example.org/", 10)
            opener.assert_not_called()
            value = BytesIO(b"too long")
            value.status, value.headers = 200, {}
            opener.return_value.open.return_value = value
            with self.assertRaisesRegex(ValueError, "oversized"):
                fetcher.get(plots.ASSETS + "test", 5)


if __name__ == "__main__":
    unittest.main()
