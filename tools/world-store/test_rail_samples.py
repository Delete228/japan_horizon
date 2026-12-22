# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic LAS records exercise the local Akihabara airborne sampler."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import rail_samples as lidar


# Independently evaluated with the Krüger series for zone IX.
LOCATION = dict(lon=139.7713, lat=35.6985)
EAST, NORTH = -5613805, -33448178
TILE = "09LD1815"
WINDOW = (139.77, 35.698, 139.772, 35.699)


def synthetic(points, tile=TILE):
    header = bytearray(227)
    header[:4] = b"LASF"
    header[24:26] = b"\x01\x02"
    struct.pack_into("<I", header, 96, len(header))
    struct.pack_into("<BHI", header, 104, 3, 34, len(points))
    struct.pack_into("<3d", header, 131, 0.001, 0.001, 0.001)
    stream = BytesIO()
    with ZipFile(stream, "w") as z:
        records = (struct.pack("<iii22x", EAST + x, NORTH + y, h) for x, y, h in points)
        z.writestr(tile + ".las", header + b"".join(records))
    return stream.getvalue()


class AirborneTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def sample(self, raw, crossing):
        pin = (-6000, -33600, len(raw), sha256(raw).hexdigest())
        with patch.dict(lidar.TILES, {TILE: pin}), patch.object(lidar, "urlopen", return_value=BytesIO(raw)):
            warnings = lidar.enrich(self.root, [crossing], lambda message: None, download=True)
        self.assertEqual(warnings, [])
        return pin

    def test_projection_and_cache(self):
        x, y = lidar._project(**LOCATION)
        self.assertAlmostEqual(x, EAST / 1000, places=3)
        self.assertAlmostEqual(y, NORTH / 1000, places=3)
        # Include points in the next 5 m cell and exclude the outer ring.
        raw = synthetic([(i, -1000, 12750) for i in range(80)]
                        + [(0, 1000, 14100)] * 20 + [(0, -1501, 0)] * 100)
        first = LOCATION.copy()
        pin = self.sample(raw, first)
        observation = first["lidar"]
        self.assertEqual(observation["count"], 80)
        self.assertEqual(observation["total"], 100)
        self.assertEqual(observation["z_m"], 12.75)
        self.assertEqual(len(observation["samples"]), 80)
        self.assertIn([0, 1, 14.1], observation["samples"])
        second = LOCATION.copy()
        with patch.dict(lidar.TILES, {TILE: pin}), patch.object(lidar, "_index") as index:
            self.assertEqual(lidar.enrich(self.root, [second]), [])
            index.assert_not_called()
        self.assertEqual(first, second)

    def test_window_loads_south_sheet_even_without_crossings(self):
        south = (139.7709, 35.6954, 139.7711, 35.6957)
        with patch.object(lidar, "_cache", return_value=None) as cache:
            self.assertEqual(lidar.cover(self.root, (135, 34, 135.001, 34.001), print), [])
            cache.assert_not_called()
            issues = lidar.cover(self.root, south, print)
            self.assertEqual(len(issues), 1)
            self.assertIn("09LD1825", issues[0])
            cache.assert_called_once_with(self.root / "tokyo-lidar", "09LD1825", False, print)

    def test_south_sheet_origin_and_spatial_support(self):
        tile = "09LD1825"
        pos = (139.771, 35.6956)
        x, y = (round(v * 1000) for v in lidar._project(*pos))
        points = [(x - EAST + dx, y - NORTH + dy, 12650)
                  for dx in (-600, 600) for dy in (-600, 600) for _ in range(8)]
        raw = synthetic(points, tile)
        key = (*lidar.TILES[tile][:2], len(raw), sha256(raw).hexdigest())
        point = dict(lon=pos[0], lat=pos[1])
        with patch.dict(lidar.TILES, {tile: key}), patch.object(lidar, "urlopen", return_value=BytesIO(raw)):
            self.assertEqual(lidar.enrich(self.root, [point], lambda _: None, download=True), [])
        self.assertEqual(point["lidar"]["tile"], tile)
        self.assertEqual(point["lidar"]["z_m"], 12.65)
        self.assertTrue(point["lidar"]["distributed"])

    def test_no_band_in_stacked_returns(self):
        crossing = LOCATION.copy()
        self.sample(synthetic([(0, 0, 5500), (0, 0, 15000)] * 40), crossing)
        self.assertNotIn("lidar", crossing)

    def test_profile_crosses_sheet_edge_without_a_central_band(self):
        crossing = dict(LOCATION, kind="tracks", axis=[1, 0])
        raw = synthetic([(-20000, -1000, 3300), (-20001, 0, 3300), (0, 1001, 0), (0, 0, 15900)])
        adjacent = "09LD1816"
        other = synthetic([(20000, 1000, 6250)], adjacent)
        archives = {TILE: raw, adjacent: other}
        pins = {key: (*lidar.TILES[key][:2], len(data), sha256(data).hexdigest())
                for key, data in archives.items()}
        with patch.dict(lidar.TILES, pins), patch.object(lidar, "urlopen") as download:
            download.side_effect = [BytesIO(raw), BytesIO(other)]
            self.assertEqual(lidar.enrich(self.root, [crossing], lambda _: None, download=True), [])
            self.assertEqual(download.call_count, 2)
            self.assertNotIn("lidar", crossing)
            self.assertEqual(lidar.profile(self.root, [crossing], WINDOW), [])
            self.assertEqual(crossing["profile"], [[-20, 3.3], [0, 15.9], [20, 6.25]])
            self.assertEqual(download.call_count, 2)

    def test_profile_axis_limit_and_filtering(self):
        raw = synthetic([(0, i * 40, 11000) for i in range(-400, 400)]
                        + [(1000, -17000, 30500), (1001, 18000, 0)])
        crossing = dict(LOCATION, kind="elevated", axis=[0, -1])
        pin = self.sample(raw, crossing)
        tunnel = dict(crossing, kind="tunnel", profile=[])
        with patch.dict(lidar.TILES, {TILE: pin}):
            self.assertEqual(lidar.profile(self.root, [crossing, tunnel], WINDOW), [])
            self.assertNotIn("profile", tunnel)
            self.assertEqual(len(crossing["profile"]), 350)
            self.assertEqual(crossing["profile"][0], [-15.96, 11])
            self.assertEqual(crossing["profile"][-1], [17, 30.5])
            self.assertEqual(lidar.profile(self.root, [crossing], (136, 35, 137, 36)), [])
            self.assertNotIn("profile", crossing)

    def test_missing_cache_outside_pilot_and_bad_download(self):
        with patch.object(lidar, "urlopen", return_value=BytesIO(b"short")) as download:
            crossing = dict(LOCATION, lidar={})
            self.assertEqual(lidar.enrich(self.root, [crossing]), [])
            self.assertNotIn("lidar", crossing)
            self.assertEqual(lidar.enrich(self.root, [dict(lon=139, lat=35)], download=True), [])
            download.assert_not_called()
            warnings = lidar.enrich(self.root, [crossing], lambda message: None, download=True)
        self.assertIn("pinned release", warnings[0])
        self.assertNotIn("lidar", crossing)
        self.assertEqual(list(self.root.rglob("*.zip")), [])


if __name__ == "__main__":
    unittest.main()
