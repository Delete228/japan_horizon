# SPDX-License-Identifier: GPL-3.0-only
"""GSI inventory and sampling tests on invented RGB tiles, without network requests."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import zlib

import island_dem as dem
import landscape
from world_store import encode


LON, LAT = 139.77, 35.69
SMALL = [LON, LAT, LON+.00001, LAT+.00001]


def rgb(cm, points=()):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag+data))

    def pixel(value):
        return (0x800000 if value is None else value & 0xffffff).to_bytes(3, "big")

    data = bytearray((b"\0" + pixel(cm)*256)*256)
    for x, y, value in points:
        i = y*769 + 1 + x*3
        data[i:i+3] = pixel(value)
    header = struct.pack(">II5B", 256, 256, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(data)) + chunk(b"IEND", b"")


def coords(z, x, y):
    size = 1 << z
    return x/size*360-180, math.degrees(math.atan(math.sinh(math.pi*(1-2*y/size))))


class GroundTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "landscape"
        self.folder.mkdir()

    def put(self, model, z, data, dx=0, dy=0):
        x, y = (int(v) for v in dem._xy(LON, LAT, z))
        tile = dem._path(model, z, x+dx, y+dy)
        digest = sha256(data).hexdigest()
        (self.folder / digest).write_bytes(data)
        path = self.folder / (tile.replace("/", "-") + ".json")
        path.write_text(encode(dict(url=landscape.GSI+tile, source=landscape.DEM, sha256=digest,
                                    retrieved="old date")))
        return path

    def test_projection_limits_and_unbounded_requests(self):
        self.assertEqual(len(dem.plan(dem.HONSHU, 8)), 80)
        models = [job[0] for job in dem.plan(SMALL, 15)]
        self.assertEqual(models, ["DEM5A", "DEM5B", "DEM5C"])
        for z in range(7, 18):
            x, y = (int(v) for v in dem._xy(LON, LAT, z))
            w, n = coords(z, x, y)
            e, s = coords(z, x+1, y+1)
            self.assertEqual({job[1:] for job in dem.plan((w, s, e, n), z)}, {(z, x, y)})
        # This north edge can round-trip just above the tile in Web Mercator.
        w, n = coords(14, 14550, 5895)
        e, s = coords(14, 14551, 5896)
        self.assertEqual(dem.plan((w, s, e, n), 14), [("DEM10B", 14, 14550, 5895)])
        with patch.object(landscape, "_fetch") as network:
            for box, zoom, limit in ((dem.HONSHU, 14, 128), (SMALL, 15, 1), (SMALL, 15, 513),
                                     (SMALL, 18, 1), ([0, 0, 1, 1], 10, 1), (SMALL, 7.5, 1)):
                with self.assertRaises(ValueError):
                    dem.fetch(self.root, box, zoom, limit=limit)
            network.assert_not_called()

    def test_missing_cached_void_and_model_priority(self):
        with patch.object(landscape, "_fetch") as network:
            atlas = dem.Atlas(self.root)
            self.assertEqual(atlas.sample(LON, LAT, 17), (None, None, None))
            self.put("DEM10B", 10, rgb(676))
            self.assertEqual(atlas.sample(LON, LAT, 17), (None, None, None))
            atlas.reload()
            self.assertEqual(atlas.sample(LON, LAT, 17), (6.76, "DEM10B", 10))
            self.assertEqual(atlas.sample(LON, LAT, 17, fallback=False), (None, None, None))
            self.put("DEM5A", 15, rgb(None, [(0, 0, -250), (0, 1, 0)]))
            self.put("DEM5B", 15, rgb(480))
            self.put("DEM5C", 15, rgb(510))
            self.put("DEM1A", 17, rgb(None))
            atlas.reload()
            self.assertEqual(atlas.sample(LON, LAT, 16), (4.8, "DEM5B", 15))
            self.assertEqual(atlas.sample(LON, LAT, 17), (None, "DEM1A", 17))
            self.assertEqual(atlas.sample(LON, LAT, 14), (6.76, "DEM10B", 10))
            x, y = (int(v) for v in dem._xy(LON, LAT, 15))
            for j, expected in enumerate((-2.5, 0.)):
                point = coords(15, x+.5/256, y+(j+.5)/256)
                self.assertEqual(atlas.sample(*point, 15), (expected, "DEM5A", 15))
            network.assert_not_called()

    def test_bilinear_seam_clamp_and_void(self):
        self.put("DEM10B", 8, rgb(300, [(1, 1, None)]))
        x, y = (int(v) for v in dem._xy(LON, LAT, 8))
        atlas = dem.Atlas(self.root)

        def sample(i, j):
            return atlas.sample(*coords(8, x+i/256, y+j/256), 8, smooth=True)[0]

        self.assertIsNone(sample(1.6, 1.6))
        self.assertEqual(sample(.9, 1.5), 3.)
        self.assertAlmostEqual(sample(255.99, 42.5), 3.)
        self.put("DEM10B", 8, rgb(700), dx=1)
        atlas.reload()
        self.assertAlmostEqual(sample(255.5, 42.5), 3.)
        self.assertAlmostEqual(sample(256, 42.5), 5.)
        self.assertAlmostEqual(sample(256.5, 42.5), 7.)

    def test_failures_and_cache_reuse(self):
        body = rgb(212)
        def download(url, limit):
            if "dem5a_png" in url:
                return body
            if "dem5b_png" in url:
                raise HTTPError(url, 404, "Not covered", {}, BytesIO(b""))
            raise OSError("Service unavailable")

        progress = []
        with patch.object(landscape, "_fetch", side_effect=download) as network:
            result = dem.fetch(self.root, SMALL, 15, progress=progress.append)
            self.assertEqual((result["available"], result["missing"], len(result["errors"])), (1, 1, 1))
            self.assertEqual(len(progress), 3)
            self.assertEqual(network.call_count, 3)
            atlas = dem.Atlas(self.root)
            self.assertEqual(atlas.revision, result["revision"])
            self.assertEqual(atlas.index["missing"][0]["model"], "DEM5B")
            self.assertEqual(atlas.sample(LON, LAT, 15), (2.12, "DEM5A", 15))
            self.assertEqual(dem.fetch(self.root, SMALL, 15), result)
            self.assertEqual(network.call_count, 4)

    def test_pinned_index_replays_only_recorded_blobs(self):
        path = self.put("DEM10B", 10, rgb(200))
        before = dem.Atlas(self.root).index
        self.put("DEM10B", 14, rgb(500))
        self.put("DEM10B", 10, rgb(400))
        fresh = dem.Atlas(self.root)
        self.assertEqual(fresh.sample(LON, LAT, 14), (5., "DEM10B", 14))
        self.assertEqual(fresh.sample(LON, LAT, 10), (4., "DEM10B", 10))
        path.unlink()
        pinned = dem.Atlas(self.root, index=before)
        self.assertEqual(pinned.sample(LON, LAT, 14), (2., "DEM10B", 10))
        self.assertEqual(pinned.revision, before["revision"])
        with self.assertRaisesRegex(ValueError, "pinned"):
            pinned.reload()
        with self.assertRaisesRegex(ValueError, "revision"):
            dem.Atlas(self.root, index=dict(before, revision="0"*64))
        (self.folder / before["tiles"][0]["sha256"]).write_bytes(b"damage")
        with self.assertRaisesRegex(ValueError, "Damaged"):
            dem.Atlas(self.root, index=before)

    def test_index_stability_corruption_and_readers(self):
        path = self.put("DEM10B", 14, rgb(986))
        atlas = dem.Atlas(self.root)
        revision = atlas.revision
        meta = json.loads(path.read_text())
        path.write_text(encode(dict(meta, retrieved="new date")))
        self.assertEqual(atlas.reload()["revision"], revision)
        with ThreadPoolExecutor(max_workers=4) as pool:
            values = list(pool.map(lambda _: atlas.sample(LON, LAT, 14), range(32)))
        self.assertEqual(set(values), {(9.86, "DEM10B", 14)})
        path.write_text(encode(dict(meta, url="https://example.org/wrong.png")))
        with self.assertRaisesRegex(ValueError, "URL"):
            atlas.reload()
        self.assertEqual(atlas.revision, revision)
        path.write_text(encode(dict(meta, sha256="../file")))
        with self.assertRaises(ValueError):
            atlas.reload()
        path.write_text(encode(meta))
        (self.folder / meta["sha256"]).write_bytes(b"damage")
        with self.assertRaisesRegex(ValueError, "Damaged"):
            atlas.reload()


if __name__ == "__main__":
    unittest.main()
