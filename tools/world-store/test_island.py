# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the island service with invented DEM, cover, survey and private overlay data."""

import gzip
from hashlib import sha256
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zlib

import island
import island_cover
import landscape
import production
from test_island_dem import coords, rgb
from test_island_surface import box, feature, overlay, record
import world_sources
from world_store import encode


BOX = [139.0001, 35.0001, 139.0009, 35.0009]
INFO = dict(action="info")
GRID = dict(action="grid", bbox=BOX, size=2, zoom=17)
DETAIL = dict(action="detail", bbox=BOX, zoom=14)


def coast(*, channel=False):
    """A sea open to the west, a wetland, a transparent pixel and an enclosed lake."""
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag+data))

    rows = bytearray((b"\0" + bytes((255, 0, 0, 255))*256)*256)
    for x in (0, 1, 2, 3, 7, 9, 20, 21, 22):
        start = 100*1025 + 1 + 4*x
        color = (180, 255, 240) if x == 7 else (90, 220, 220)
        rows[start:start+4] = bytes((*color, 0 if x == 9 else 255))
    if channel:
        rows[100*1025+1:101*1025] = bytes((90, 220, 220, 255))*256
    header = struct.pack(">II5B", 256, 256, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


class IslandTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.service = island.Service(self.root, False)
        network = patch.object(landscape, "_fetch", side_effect=AssertionError("Unexpected download"))
        self.addCleanup(network.stop)
        self.network = network.start()

    def put(self, tile, data):
        folder = self.root/"landscape"
        folder.mkdir(exist_ok=True)
        digest = sha256(data).hexdigest()
        (folder/digest).write_bytes(data)
        meta = dict(url=landscape.GSI+tile, sha256=digest,
                    source=island_cover.SOURCE if tile.startswith("gmld") else landscape.DEM)
        (folder/(tile.replace("/", "-") + ".json")).write_text(encode(meta))
        return folder/digest

    def test_offline_unprepared_empty_and_busy(self):
        with self.assertRaisesRegex(ValueError, "prepare"):
            self.service.request(INFO)
        revision = island.prepare(self.root)
        with self.service.lock, self.assertRaises(RuntimeError):
            self.service.request(INFO)
        with self.assertRaisesRegex(ValueError, "offline"):
            self.service.request(DETAIL)
        self.assertEqual(self.service.request(INFO)["revision"], revision)
        grid = self.service.request(GRID)
        self.assertEqual(grid["revision"], revision)
        for name in ("heights", "water", "levels", "zooms", "editSource"):
            self.assertEqual(grid[name], [None]*4)
        self.assertEqual(grid["cover"], ["unknown"]*4)
        self.assertEqual(grid["models"], [0]*4)
        self.network.assert_not_called()

    def test_reject_requests_before_any_download(self):
        revision = island.prepare(self.root)
        request = island.Service(self.root, True).request
        invalid = [None, [], {}, {"action": []}, {"action": "prepare"}, dict(INFO, url="other"),
                   dict(action="grid"), dict(GRID, size=258), dict(GRID, size=True), dict(GRID, zoom=8.5),
                   dict(DETAIL, zoom=16), dict(DETAIL, zoom=14.), dict(DETAIL, bbox=[139, 35, 139.2, 35.2])]
        for bbox in (BOX[:3], BOX[::-1], [139, 35, 140, 35], [0, 0, 1, 1],
                     [139, 35, 140, float("nan")], [139, 35, 140, 10**400]):
            invalid.extend((dict(GRID, bbox=bbox), dict(DETAIL, bbox=bbox)))
        for body in invalid:
            with self.subTest(body=body), self.assertRaises(ValueError):
                request(body)
        self.assertEqual(request(INFO)["revision"], revision)
        self.network.assert_not_called()

    def test_grid_row_order_and_overlay_replay(self):
        self.put("dem_png/7/113/50.png", rgb(900))
        ring = box(139., 35.0005, 139.0005, 35.001)
        edit = feature("pad", "edit", [ring], edit="foundation", target_m=8.25)
        first = island.prepare(self.root, extra=overlay(edit))
        self.assertEqual(island.prepare(self.root), first)
        self.assertEqual(self.service.request(INFO)["edits"], 1)
        grid = self.service.request(GRID)
        self.assertEqual(grid["heights"], [9.]*4)
        self.assertEqual(grid["zooms"], [7]*4)
        self.assertEqual(grid["deltas"], [-.75, 0., 0., 0.])
        self.assertEqual(grid["editSource"], ["pad", None, None, None])
        edit["properties"]["target_m"] = 10.
        second = island.prepare(self.root, extra=overlay(edit))
        self.assertNotEqual(second, first)
        self.assertEqual(self.service.request(GRID)["deltas"], [1., 0., 0., 0.])
        self.assertEqual(island.Island(self.root, first).grid(BOX, 17, 2), grid)
        with self.assertRaises(ValueError):
            island.prepare(self.root, extra=overlay(edit, edit))
        self.assertEqual(self.service.request(INFO)["revision"], second)
        path = island._base(self.root)/"objects"/(first+".json.gz")
        path.write_bytes(gzip.compress(b"{}"))
        with self.assertRaisesRegex(ValueError, "checksum"):
            island.Island(self.root, first)
        self.network.assert_not_called()

    def test_detail_keeps_pinned_survey_and_edits_and_retries_failure(self):
        base, history = world_sources._base(self.root), []
        def survey(kind):
            item = record("plot", kind, crop="rice")
            result = production.pin(base, dict(objects=dict(plot=item)))
            history.append(production.pin(base, dict(schema=world_sources.SCHEMA, result=result)))
            pointer = dict(schema=world_sources.SCHEMA, project="pilot_sources", history=history)
            production.atomic(world_sources._pointer(self.root, "pilot_sources"), encode(pointer).encode())

        survey("building")
        edit = feature("fill", "edit", edit="fill", delta_m=1.5)
        original = island.prepare(self.root, extra=overlay(edit))
        survey("field")
        request = island.Service(self.root, True).request
        self.assertEqual(request(GRID)["cover"], ["urban"]*4)
        self.network.side_effect = OSError("Synthetic network failure")
        with self.assertRaises(ValueError):
            request(DETAIL)
        self.assertEqual(request(INFO)["revision"], original)
        self.network.side_effect = None
        self.network.return_value = rgb(340)
        report = request(DETAIL)
        self.assertEqual(report["available"], 1)
        self.assertNotEqual(report["revision"], original)
        grid = request(GRID)
        self.assertEqual(grid["heights"], [3.4]*4)
        self.assertEqual(grid["deltas"], [1.5]*4)
        self.assertEqual(grid["cover"], ["urban"]*4)
        self.assertEqual(island.Island(self.root, original).grid(BOX, 17, 2)["heights"], [None]*4)
        island.prepare(self.root)
        self.assertEqual(request(GRID)["cover"], ["paddy"]*4)
        self.assertEqual(self.network.call_count, 2)

    def test_coastal_void_missing_terrain_and_inland_level(self):
        self.put("gmld_glcnmo2/7/110/49.png", coast())
        def sample(view, col):
            return view.sample(*coords(7, 110+(col+.5)/256, 49+100.5/256), 7)

        partial = island.Island(self.root, island.prepare(self.root))
        self.assertEqual(sample(partial, 0)[3]["water"], "sea")
        self.assertIsNone(sample(partial, 4)[3]["water"])
        self.assertEqual(sample(partial, 20)[3]["water"], "water")
        self.assertIsNone(sample(partial, 20)[3]["level_m"])
        gaps = [(i, 100, None) for i in (0, 3, 4, 6, 9, 20, 21)]
        self.put("dem_png/7/110/49.png", rgb(400, gaps+[(1, 100, -125), (2, 100, 0), (22, 100, 600)]))
        full = island.Island(self.root, island.prepare(self.root))
        for i in (0, 3, 4):
            z, model, zoom, a = sample(full, i)
            self.assertEqual((z, model, zoom), (None, "DEM10B", 7))
            self.assertEqual((a["water"], a["level_m"], a["level_basis"]), ("sea", 0., "sea"))
        for i in (1, 2, 6, 7, 9, 22):
            self.assertIsNone(sample(full, i)[3]["water"])
        self.assertEqual(sample(full, 7)[3]["cover"], "wetland")
        self.assertEqual(sample(full, 9)[3]["cover"], "unknown")
        for i in (20, 21):
            a = sample(full, i)[3]
            self.assertEqual((a["water"], a["level_m"], a["level_basis"]), ("water", 4., "estimated"))
        self.network.assert_not_called()

    def test_ocean_flood_crosses_tile_edge_and_replays_earlier_cover(self):
        point = coords(7, 111+1.5/256, 49+100.5/256)
        self.put("gmld_glcnmo2/7/111/49.png", coast())
        old = island.prepare(self.root)
        self.put("gmld_glcnmo2/7/110/49.png", coast(channel=True))
        new = island.prepare(self.root)
        self.assertNotEqual(new, old)
        active = island.Island(self.root, new).sample(*point, 7)[3]
        self.assertEqual((active["water"], active["level_m"]), ("sea", 0.))
        replay = island.Island(self.root, old).sample(*point, 7)[3]
        self.assertNotEqual(replay["water"], "sea")
        self.assertIsNone(replay["level_m"])
        self.network.assert_not_called()

    def test_harbor_reaches_a_connected_void_but_stops_at_a_bank(self):
        self.put("gmld_glcnmo2/7/110/49.png", coast())
        # The opening runs past the coarse shoreline and crosses a z12 tile edge.
        x, y = 110*32, 49*32+12
        for tile in (0, 1):
            void = [(i, 145, None) for i in range(256) if tile == 0 or i != 30]
            self.put(f"dem_png/12/{x+tile}/{y}.png", rgb(200, void))
        view = island.Island(self.root, island.prepare(self.root))
        def sample(i):
            return view.sample(*coords(12, x+1+(i+.5)/256, y+145.5/256), 12)
        self.assertEqual(sample(20)[3]["water_id"], "dem_inlet")
        self.assertEqual(sample(20)[3]["level_basis"], "estimated")
        self.assertEqual(sample(30)[0], 2.)
        self.assertIsNone(sample(30)[3]["water"])
        self.assertIsNone(sample(50)[3]["water"])

    def test_cover_blob_tampering(self):
        path = self.put("gmld_glcnmo2/7/110/49.png", coast())
        revision = island.prepare(self.root)
        path.write_bytes(b"damaged")
        with self.assertRaisesRegex(ValueError, "Damaged"):
            island.Island(self.root, revision)


if __name__ == "__main__":
    unittest.main()
