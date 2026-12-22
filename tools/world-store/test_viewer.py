# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the local viewer protocol and geometry without a server or downloads."""

from contextlib import closing
from io import BytesIO
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import context_layers
import sections
import serve
import world_store


BOX = (139.0, 35.0, 139.004, 35.004)


def line(kind, a, b, **attrs):
    return dict(kind=kind, paths=[[a, b]], attrs=attrs)


def face(z):
    return [[139, 35, z], [139.004, 35, z], [139, 35.004, z], [139, 35, z]]


class SectionTests(unittest.TestCase):
    def test_strict_interiors_and_no_cell_duplicates(self):
        items = [
            line("railway", [139.001, 35], [139.001, 35.004], bridge="yes", layer="4"),
            line("street", [139, 35.001], [139.004, 35.001]),
            line("railway", [139, 35.002], [139.004, 35.002], bridge="viaduct"),
            line("street", [139.001, 35.003], [139.004, 35.003]),
            dict(kind="road", surfaces={"deck": [face(3)]}),
        ]
        rail, tracks = sections.crossings(items, BOX)
        self.assertEqual((rail["kind"], rail["a"], rail["b"]), ("elevated", 0, 1))
        self.assertEqual(tracks["kind"], "tracks")
        self.assertEqual(rail["axis"], (1, 0))
        self.assertEqual(rail["levels"], {"road": [(3, 4)]})
        self.assertEqual(len(rail["trace"]), 81)
        self.assertEqual(rail["trace"][40], (0, 3, "road"))
        self.assertEqual(sections.crossings(items, (139.003, 35, 139.004, 35.004)), [])

    def test_triangle_interpolation_and_separate_faces(self):
        ring = face(3)
        ring[1][2] = 7
        ring[2][2] = 11
        self.assertEqual(sections.elevation(ring, [139.001, 35.001]), 6.0)
        self.assertIsNone(sections.elevation(ring, [139.003, 35.003]))
        bridge = dict(kind="bridge", surfaces={"deck": [face(10)], "underside": [face(8)]})
        road = dict(kind="road", surfaces={"deck": [face(3)]})
        point, = sections.crossings([bridge, road], BOX)
        self.assertEqual(point["kind"], "span")
        self.assertEqual(point["levels"], {"road": [(3, 1)], "deck": [(10, 0)], "underside": [(8, 0)]})
        road["surfaces"]["deck"] = [face(9)]
        self.assertEqual(sections.crossings([bridge, road], BOX), [])

    def test_missing_tags_and_negative_levels(self):
        self.assertEqual(sections.classify({"layer": "-2"}), "other")
        self.assertEqual(sections.classify({"tunnel": "yes", "bridge": "no"}), "tunnel")
        self.assertIsNone(sections.intersect((0, 0), (2, 2), (1, 1), (3, 3)))


class ViewerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        with closing(world_store.connect(root, create=True)):
            pass
        self.server = SimpleNamespace(root=root, online=False, progress=Mock(),
                                      lock=threading.Lock(), host="127.0.0.1:1234")

    def call(self, path="/api/area", bbox=BOX, host="127.0.0.1:1234", origin=None, method="POST"):
        raw = json.dumps(bbox).encode()
        headers = [f"{method} {path} HTTP/1.0", f"Host: {host}", "Content-Type: application/json",
                   f"Content-Length: {len(raw)}", "X-World-Viewer: 1"]
        if origin:
            headers.append("Origin: " + origin)
        sock = Mock()
        sock.makefile.return_value = BytesIO(("\r\n".join(headers) + "\r\n\r\n").encode()+raw)
        output = BytesIO()
        sock.sendall.side_effect = output.write
        with patch.object(serve.Handler, "log_message"):
            serve.Handler(sock, ("127.0.0.1", 1), self.server)
        head, body = output.getvalue().split(b"\r\n\r\n", 1)
        return int(head.split()[1]), body

    def test_site_extract_keeps_only_street_context_tags_and_replays_offline(self):
        captured = []

        def download(url, path, limit):
            captured.append(url)
            rows = [dict(type="node", id=i, lon=139.001, lat=35.002, tags=tags)
                    for i, tags in enumerate([{"highway": "bus_stop", "phone": "private"},
                                              {"power": "pole", "operator": "utility"},
                                              {"highway": "crossing", "crossing:markings": "no"},
                                              {"amenity": "vending_machine", "level": "2"}], 1)]
            path.write_text(json.dumps(dict(elements=rows, osm3s=dict(timestamp_osm_base="fixture"))))

        with patch("acquire._Downloads.get", side_effect=download), \
             patch("context_layers.photos", return_value=([], "fixture")):
            rows, _, _ = context_layers.load(self.server.root, BOX, Mock(), True)
        self.assertIn("bus_stop", captured[0])
        self.assertIn("traffic_signals", captured[0])
        self.assertEqual([f["kind"] for f in rows], ["furniture"]*3 + ["place"])
        self.assertEqual(rows[0]["attrs"], {"highway": "bus_stop"})
        self.assertEqual(rows[1]["attrs"], {"power": "pole"})
        self.assertEqual(rows[2]["attrs"]["crossing:markings"], "no")
        self.assertEqual(rows[3]["attrs"]["level"], "2")
        with patch("acquire._Downloads.get", side_effect=AssertionError("unexpected network")):
            self.assertEqual(context_layers.load(self.server.root, BOX, Mock(), False)[0], rows)

    def test_bad_requests_cannot_fetch(self):
        self.server.online = True
        with patch("acquire.ensure") as ensure:
            for bounds in ([139, 35, 140, 36], [139, 35, 139, 35], [0, 0, .001, .001],
                           ["139", 35, 139.001, 35.001], [139, float("nan"), 139.001, 35.001]):
                self.assertEqual(self.call(bbox=bounds)[0], 400)
            self.assertEqual(self.call(origin="https://example.org")[0], 403)
            self.assertEqual(self.call(host="example.org")[0], 403)
            self.assertEqual(self.call("/../catalog.sqlite3", method="GET")[0], 404)
            ensure.assert_not_called()

    def test_offline_is_local_and_requests_are_serialized(self):
        with patch("acquire.ensure") as ensure, patch("rail_samples.urlopen") as download:
            with self.server.lock:
                self.assertEqual(self.call()[0], 409)
            status, body = self.call()
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["features"], [])
            self.assertFalse(self.server.lock.locked())
            ensure.assert_not_called()
            download.assert_not_called()

    def test_generation_is_local_and_bake_has_no_path_or_command_input(self):
        path = "/api/generation"
        self.server.generation_status = Mock(return_value={"job": None})
        self.server.start_bake = lambda request: serve.Viewer.start_bake(self.server, request)
        request = dict(action="resume", run="test")
        self.assertEqual(self.call(path, method="GET")[0], 200)
        with patch("generation.control") as control:
            self.assertEqual(self.call(path, request, origin="https://example.org")[0], 403)
            for value in (None, [], {"action": "bake", "run": "../escape"},
                          {"action": "bake", "run": "test", "output": "elsewhere"}):
                self.assertEqual(self.call(path, value)[0], 400)
            control.assert_not_called()
            self.assertEqual(self.call(path, request)[0], 200)
            control.assert_called_once_with(self.server.root, False, request)
            control.side_effect = RuntimeError("In progress")
            self.assertEqual(self.call(path, request)[0], 409)

    def test_batch_access_is_local_and_does_not_regenerate(self):
        self.assertEqual(json.loads(self.call("/api/batches", method="GET")[1]), {"runs":[]})
        key = {"run": "demo", "window": "0"*20}
        for bad in ("bad", {}, dict(key, run="/"), dict(key, window="../"), dict(key, path="x")):
            self.assertEqual(self.call("/api/batch", bad)[0], 422)
        with patch("serve.area", side_effect=AssertionError), patch("production.snapshot", return_value=key):
            self.assertEqual(self.call("/api/batch", key, origin="https://example.org")[0], 403)
            self.assertEqual(json.loads(self.call("/api/batch", key)[1]), key)

    def test_studio_bookmarks_load_only_the_local_viewer_shell(self):
        path = "/?run=demo&window="+"0"*20+"&site=b_demo"
        self.assertEqual(self.call(path, method="GET"), self.call("/", method="GET"))
        self.assertEqual(self.call(path, method="GET", origin="https://example.org")[0], 403)
        self.assertEqual(self.call("/api/batch?run=demo", method="GET")[0], 404)

    def test_studio_is_read_only_and_digest_scoped(self):
        data = b"local asset"
        key = serve.studio_store.put(self.server.root, data, "glb")
        packet = dict(digest=key, kind="glb")
        self.assertEqual(self.call("/api/studio", packet), (200, data))
        self.assertEqual(self.call("/api/studio", packet, origin="https://example.org")[0], 403)
        for bad in (None, dict(packet, kind="json"), dict(packet, path="private"), dict(packet, digest="../")):
            self.assertEqual(self.call("/api/studio", bad)[0], 404)

    def test_local_saved_selection_and_unknown_photo(self):
        result = json.loads(self.call()[1])
        listed = json.loads(self.call("/api/windows", method="GET")[1])
        self.assertEqual(listed["windows"][0]["window"], result["window"])
        with patch("serve.area", side_effect=AssertionError("unexpected rebuild")):
            status, data = self.call("/api/window", result["window"])
            self.assertEqual(status, 200)
            self.assertTrue(json.loads(data)["saved"])
            self.assertEqual(json.loads(data)["environment"], result["environment"])
        self.assertEqual(self.call("/api/photo", "https://example.org/image")[0], 404)
        self.assertEqual(self.call("/api/window", "../")[0], 422)

    def test_legacy_saved_window_gains_transport_offline_without_overwriting_it(self):
        result = dict(features=[], crossings=[], terrain={}, warnings=[], bbox=BOX, sources={})
        key = serve.registry.save(self.server.root, result)
        with patch("acquire._Downloads.get", side_effect=AssertionError("unexpected network")):
            status, body = self.call("/api/window", key)
        self.assertEqual(status, 200)
        upgraded = json.loads(body)
        self.assertEqual(upgraded["transport_version"], 1)
        self.assertEqual(upgraded["environment"]["schema"], "jh.environment.v1")
        self.assertEqual(upgraded["environment"]["objects"], [])
        self.assertNotIn("environment", serve.registry.restore(self.server.root, key, False))
        self.assertEqual(upgraded["reconstruction"]["runs"], [])
        self.assertEqual(upgraded["graph"]["movements"], [])
        self.assertEqual(upgraded["viaducts"]["stats"]["piers"], 0)
        self.assertNotIn("graph", serve.registry.restore(self.server.root, key, False))

    def test_rail_heights_cached_and_legacy_transport_upgraded_without_network(self):
        raw = self.server.root/"rail.json"
        raw.write_text(json.dumps({"elements": [
            dict(type="way", id=10, nodes=[1, 2], tags=dict(railway="rail", bridge="yes", layer="1"),
                 geometry=[dict(lon=139, lat=35.002), dict(lon=139.002, lat=35.002)])]}))
        entry = dict(key="sample", format="overpass", path=raw.name, crs="OGC:CRS84",
                     publisher="Fixture", credit="Fixture", license="Fixture", version="1",
                     url="https://example.org")
        with closing(world_store.connect(self.server.root, create=True)) as db, db:
            world_store.import_one(db, self.server.root, self.server.root, entry)
        status, body = self.call()
        self.assertEqual(status, 200)
        area = json.loads(body)
        model = area.pop("reconstruction")
        run, = model["runs"]
        self.assertTrue(all(p[2] is not None and p[4] == "estimated" for p in run["path"]))
        self.assertFalse(run["piers"])
        self.assertTrue(all(p[2] is None for p in area["features"][0]["profile"]))
        short = serve.registry.inspect(self.server.root, "sample/way/10")
        full = serve.registry.inspect(self.server.root, "sample/way/10", full=True)
        self.assertNotIn("reconstructed_runs", short)
        self.assertEqual(full["reconstructed_runs"], [run])
        key = area.pop("window")
        with patch("rail_profile.build", side_effect=AssertionError("unexpected rebuild")):
            self.assertEqual(json.loads(self.call("/api/window", key)[1])["reconstruction"], model)
        serve.registry.save(self.server.root, area)
        with patch("acquire._Downloads.get", side_effect=AssertionError("unexpected network")):
            legacy = json.loads(self.call("/api/window", key)[1])
        self.assertEqual(legacy["reconstruction"], model)
        self.assertNotIn("reconstruction", serve.registry.restore(self.server.root, key, False))

    def test_transport_survives_an_unavailable_turn_service_and_restores_in_order(self):
        ways = [dict(type="way", id=key, nodes=nodes,
                     tags={"highway": "residential", "lit": "no", "sidewalk:left": "yes"},
                     geometry=[dict(lon=x, lat=y) for x, y in path])
                for key, nodes, path in [(10, [1, 2], [(139, 35.002), (139.002, 35.002)]),
                                         (20, [2, 3], [(139.002, 35.002), (139.002, 35.004)]),
                                         (30, [4, 5], [(138.999, 35.0039), (139.0001, 35.005)])]]
        raw = self.server.root/"ways.json"
        raw.write_text(json.dumps(dict(elements=ways)))
        entry = dict(key="test", format="overpass", path=raw.name, crs="OGC:CRS84",
                     publisher="Fixture", credit="Fixture", license="Fixture", version="1",
                     url="https://example.org")
        with closing(world_store.connect(self.server.root, create=True)) as db, db:
            world_store.import_one(db, self.server.root, self.server.root, entry)
        with patch("movements.load", side_effect=ValueError("test failure")):
            status, body = self.call()
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["roads"]["ways"], 2)
        self.assertEqual(data["graph"]["stats"]["movements"], 2)
        self.assertTrue(any("test failure" in warning for warning in data["warnings"]))
        saved = json.loads(self.call("/api/window", data["window"])[1])
        self.assertEqual(saved["graph"], data["graph"])
        short = serve.registry.inspect(self.server.root, "test/way/10")
        full = serve.registry.inspect(self.server.root, "test/way/10", full=True)
        self.assertNotIn("profile", short["design"])
        self.assertTrue(full["design"]["profile"])
        self.assertEqual(full["attrs"]["lit"], "no")
        self.assertEqual(full["attrs"]["sidewalk:left"], "yes")
        self.assertEqual(len(full["edges"]), 1)
        self.assertEqual(len(full["movements"]), 1)

    def test_failure_unlocks_server_and_preserves_source_warnings(self):
        self.server.online = True
        with patch("acquire.ensure", side_effect=[OSError("failed"), ["Partial coverage"]]), \
             patch("landscape.load", return_value=({}, [], {}, [])), \
             patch("plots.load", return_value=([], {}, [])), \
             patch("context_layers.load", return_value=([], {}, [])), \
             patch("rail_samples.cover", return_value=[]):
            self.assertEqual(self.call()[0], 422)
            status, body = self.call()
            self.assertEqual(status, 200)
            self.assertIn("Partial coverage", json.loads(body)["warnings"])


if __name__ == "__main__":
    unittest.main()
