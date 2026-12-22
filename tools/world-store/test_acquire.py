# SPDX-License-Identifier: GPL-3.0-only
"""Exercise automatic acquisition with synthetic provider replies and no network."""

from contextlib import closing
import gzip
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import acquire
from test_plateau import member, MODEL, POLYGON
import world_store


PILOT = (139.76824, 35.69535, 139.77376, 35.69985)
ROAD = MODEL.format(member("t:Road", "r", f"<t:lod1MultiSurface>{POLYGON}</t:lod1MultiSurface>"))
URL = acquire.ASSETS + "sample/udx/tran/53394631_tran_6697_op.gml"
ASSET = dict(code="53394631", url=URL, features=1, fileSize=len(ROAD))
CITY = dict(year=2025, spec="5.0", cityName="Test", url=acquire.ASSETS + "sample.zip",
            files={"tran": [ASSET]})
OSM = dict(osm3s=dict(timestamp_osm_base="2025-06-05T00:00:00Z"),
           elements=[dict(type="node", id=1, lat=35.696, lon=139.77, tags=dict(railway="station"))])


class AcquisitionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def test_mesh_boundaries_and_kanda(self):
        self.assertEqual(acquire._meshes(PILOT), ["53394631"])
        self.assertEqual(acquire._meshes((139.7625, 35.69166667, 139.775, 35.7)), ["53394631"])
        self.assertIn("533945-wtr", acquire._layers(["53394631"]))
        with self.assertRaises(ValueError):
            acquire._meshes((139, 35, 140, 36))

    def test_pilot_queries_reused_only_within_coverage(self):
        rail = f"[out:json][timeout:25][bbox:35.69166,139.7625,35.70834,139.775];({acquire.RAIL});out geom;"
        roads = f"[out:json][timeout:25];{acquire.STREET}(35.69535,139.76824,35.69985,139.77376);out geom;"
        inventory = [dict(format="overpass", query=q) for q in (rail, roads)]
        self.assertFalse(acquire._missing_osm(inventory, PILOT))
        self.assertEqual(acquire._missing_osm(inventory, (139.767, *PILOT[1:])), {"street"})

    @patch.object(acquire, "_reference")
    def test_partial_failure_then_retry_and_cache(self, reference):
        def download(url, path, limit):
            if url.startswith(acquire.OVERPASS):
                path.write_bytes(json.dumps(OSM).encode())
            elif url.startswith(acquire.CATALOG):
                self.assertTrue(url.endswith("53394631" if succeeds else "53394631,53394539"))
                path.write_bytes(json.dumps({"cities": [CITY]}).encode())
            elif url == URL:
                path.write_bytes(ROAD.encode() if succeeds else b"<broken/>")
            else:
                self.fail("Unexpected download")

        with patch.object(acquire._Downloads, "get", side_effect=download) as calls:
            succeeds = False
            issues = acquire.ensure(self.root, PILOT, lambda _: None)
            self.assertTrue(any("53394631-tran" in issue for issue in issues))
            reference.assert_called_once()
            with closing(world_store.connect(self.root)) as db:
                self.assertEqual(world_store.verify(db, self.root), 1)
            succeeds = True
            calls.reset_mock()
            acquire.ensure(self.root, PILOT, lambda _: None)
            self.assertEqual(calls.call_count, 2)
            with closing(world_store.connect(self.root)) as db:
                self.assertEqual(world_store.verify(db, self.root), 2)
                sources = list(world_store.inventory(db))
                self.assertEqual(sources[0]["url"], URL)
                self.assertTrue(sources[1]["query"].endswith("out geom;"))
            calls.reset_mock()
            acquire.ensure(self.root, PILOT, lambda _: None)
            calls.assert_not_called()

    def test_deduplication_preserves_non_osm_sources(self):
        rows = [dict(id=f"{s}/way/23", source=s) for s in ("one", "two", "local")]
        sources = [dict(key=s, version=f"2025-01-0{i}", format="overpass")
                   for i, s in enumerate(("one", "two"), 1)]
        self.assertEqual(acquire.deduplicate(rows, sources), rows[1:])
        self.assertEqual(acquire.deduplicate(rows[::-1], sources), rows[:0:-1])

    def test_ignore_untrusted_urls_and_cap_decoded_size(self):
        path = self.root / "test"
        downloads = acquire._Downloads()
        with patch.object(downloads.opener, "open") as request:
            with self.assertRaises(ValueError):
                downloads.get("https://example.com/" + URL, path, 128)
            request.assert_not_called()
            response = BytesIO(gzip.compress(b"a" * 512))
            response.status = 200
            response.headers = {"Content-Encoding": "gzip"}
            request.return_value = response
            with self.assertRaisesRegex(ValueError, "too large"):
                downloads.get(URL, path, 128)
            self.assertLessEqual(path.stat().st_size, 128)

    def test_pinned_reference_rejects_a_changed_archive(self):
        path = self.root / "changed"
        path.write_bytes(b"another release")
        with closing(world_store.connect(self.root, create=True)) as db, patch("acquire._Downloads") as fetch:
            with self.assertRaisesRegex(ValueError, "Checksum mismatch"):
                acquire._reference(db, self.root, path, fetch)
            self.assertFalse(list(world_store.inventory(db)))

    def test_transient_error_retries_once_and_decodes_gzip(self):
        path = self.root / "test"
        downloads = acquire._Downloads()
        with patch.object(downloads.opener, "open") as request, patch.object(acquire.time, "sleep"):
            response = BytesIO(gzip.compress(b"valid"))
            response.status = 200
            response.headers = {"Content-Encoding": "gzip"}
            failure = HTTPError(URL, 503, "Unavailable", {}, BytesIO(b"retry"))
            request.side_effect = [failure, response]
            downloads.get(URL, path, 1024)
            self.assertEqual(request.call_count, 2)
            self.assertTrue(failure.closed)
            self.assertEqual(path.read_bytes(), b"valid")

    def test_partial_overpass_does_not_suppress_next_attempt(self):
        def download(url, path, limit):
            if url.startswith(acquire.OVERPASS):
                path.write_bytes(json.dumps(dict(OSM, remark="timeout")).encode())
            else:
                raise OSError("No connection")

        with patch.object(acquire._Downloads, "get", side_effect=download) as calls:
            for _ in range(2):
                issues = acquire.ensure(self.root, PILOT, lambda _: None)
                self.assertEqual(len(issues), 3)
            self.assertEqual(calls.call_count, 6)
        with closing(world_store.connect(self.root)) as db:
            self.assertFalse(list(world_store.inventory(db)))


if __name__ == "__main__":
    unittest.main()
