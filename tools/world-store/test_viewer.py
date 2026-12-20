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

    def test_local_saved_selection_and_unknown_photo(self):
        result = json.loads(self.call()[1])
        listed = json.loads(self.call("/api/windows", method="GET")[1])
        self.assertEqual(listed["windows"][0]["window"], result["window"])
        with patch("serve.area", side_effect=AssertionError("unexpected rebuild")):
            status, data = self.call("/api/window", result["window"])
            self.assertEqual(status, 200)
            self.assertTrue(json.loads(data)["saved"])
        self.assertEqual(self.call("/api/photo", "https://example.org/image")[0], 404)
        self.assertEqual(self.call("/api/window", "../")[0], 422)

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
