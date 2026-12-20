"""Exercise the local Building Studio HTTP API on an ephemeral loopback port."""

import gzip
import json
import unittest
from http.client import HTTPConnection
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from builder import example, generate
from mesh import glb_bytes

# Avoid a name clash with Python's own test package.
spec = spec_from_file_location("studio_server", Path(__file__).parent / "test/server.py")
server = module_from_spec(spec)
spec.loader.exec_module(server)


class StudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.studio = server.Studio(0)
        cls.addClassCleanup(cls.studio.server_close)
        cls.address = cls.studio.server_address
        cls.origin = "http://%s:%d" % cls.address
        cls.enterClassContext(patch.object(server.Handler, "log_message", lambda *args: None))
        thread = Thread(target=cls.studio.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join, 5)
        cls.addClassCleanup(cls.studio.shutdown)

    def request(self, path, expected=200, body=None, **headers):
        connection = HTTPConnection(*self.address, timeout=15)
        try:
            method = "GET" if body is None else "POST"
            if isinstance(body, dict):
                body = json.dumps(body).encode("utf-8")
            if method == "POST":
                headers.setdefault("Content-Type", "application/json")
                headers.setdefault("Origin", self.origin)
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            raw = response.read()
            self.assertEqual(response.status, expected, raw[:300])
            self.assertEqual(int(response.headers["Content-Length"]), len(raw))
            self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
            if response.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
            if response.headers.get_content_type() == "application/json":
                return response.headers, json.loads(raw)
            return response.headers, raw
        finally:
            connection.close()

    def test_loopback_and_static_assets(self):
        self.assertEqual(self.address[0], "127.0.0.1")
        self.assertGreater(self.address[1], 0)
        html_headers, html = self.request("/")
        self.assertEqual(html_headers.get_content_type(), "text/html")
        self.assertIn("default-src 'self'", html_headers["Content-Security-Policy"])
        for name, mime in (
            ("studio.css", "text/css"),
            ("studio.js", "text/javascript"),
            ("mark.svg", "image/svg+xml"),
        ):
            with self.subTest(name=name):
                self.assertIn(name.encode(), html)
                headers, data = self.request("/" + name)
                self.assertEqual(headers.get_content_type(), mime)
                self.assertTrue(data)

    def test_catalog_and_png(self):
        headers, catalog = self.request("/api/catalog", Host=f"localhost:{self.address[1]}")
        self.assertEqual(headers.get_content_type(), "application/json")
        self.assertEqual(len(catalog["groups"]["Styles"]), 24)
        self.assertEqual(len(catalog["groups"]["Landmarks"]), 4)
        for group in catalog["groups"].values():
            for name in group:
                self.assertIn(name, catalog["examples"])
        headers, image = self.request(catalog["materials"]["shop_01"])
        self.assertEqual(headers.get_content_type(), "image/png")
        self.assertTrue(image.startswith(b"\x89PNG\r\n\x1a\n"))

    def test_project_review_is_read_only_and_rejects_invalid_exports(self):
        from io import BytesIO
        from zipfile import ZipFile

        from kit import digest

        self.request("/district.html")
        self.request("/api/sample/unknown", 404)
        _, data = self.request("/api/sample/station_corner")
        _, current = self.request("/api/district", body={**data, "operation": "preview"})
        _, original = self.request(
            "/api/district", body={**data, "operation": "preview", "base": True}
        )
        self.assertEqual(current["ports"], original["ports"])
        self.assertEqual(len(current["objects"]), 4)
        self.assertEqual(current["piers"][0]["at_m"][0], -12)
        self.assertEqual(original["piers"][0]["at_m"][0], -10)
        for op, key in (("project", "project.json"), ("build", "build.json")):
            _, body = self.request(
                "/api/district", body={**data, "operation": op, "camera": {"yaw": 1}}
            )
            with ZipFile(BytesIO(body)) as archive:
                self.assertIn(key, archive.namelist())
                if op == "project":
                    self.assertEqual(json.loads(archive.read("camera.json")), {"yaw": 1})
                self.assertFalse(any("/sites/" in file for file in archive.namelist()))
        edits = data["project"]
        file = "scenes/v1/edits/s_underpass.json"
        entry = json.loads(edits[file])
        entry["replacement"]["objects"][2]["build"]["params"]["piers"][0][0] = 20
        edits[file] = json.dumps(entry)
        p = json.loads(edits["project.json"])
        p["scenes"]["s_underpass"]["edit_sha256"] = digest(edits[file].encode())
        edits["project.json"] = json.dumps(p)
        for base in (True, False):
            self.request("/api/district", 422, body={**data, "operation": "project", "base": base})
        self.request(
            "/api/district", 422, body={**data, "operation": "build", "output": "forbidden"}
        )

    def test_examples_and_streets(self):
        _, catalog = self.request("/api/catalog")
        streets = catalog["groups"]["Streets"]
        self.assertEqual(set(streets), {"akihabara", "asakusa", "chiba"})
        for name in ("b_shop", "b_hall", "b_loading", "b_fixed", "b_0001", "tokyo_tower", *streets):
            with self.subTest(name=name):
                record = catalog["examples"][name]
                _, scene = self.request("/api/generate", body={"record": record, "lod": "far"})
                self.assertEqual(scene["id"], record.get("id", name))
                self.assertGreater(scene["triangles"], 0)
                count = sum(len(group["vertices"]) for group in scene["mesh"])
                self.assertEqual(count, 15 * scene["triangles"])
                self.assertTrue(scene["sockets"])

    def test_preview_uses_edited_points_and_matches_headless_geometry(self):
        record = example("b_shop", self.studio.kit)
        # Widen the right side without changing the opposite edge or tenant.
        for point in record["parts"][0]["outer_m"][1:3]:
            point[0] += 12
        expected = generate(record, self.studio.kit)
        headers, result = self.request(
            "/api/generate", body={"record": record}, **{"Accept-Encoding": "gzip"}
        )
        self.assertEqual(headers.get("Content-Encoding"), "gzip")
        self.assertEqual(result["parts"][0]["outer_m"], record["parts"][0]["outer_m"])
        self.assertEqual(result["mesh"], expected["geometry"]["near"].batches())
        self.assertEqual(result["choices"], expected["choices"])

    def test_glb_download(self):
        record = example("b_hall", self.studio.kit)
        expected = generate(record, self.studio.kit)
        for lod in ("near", "mid", "far"):
            with self.subTest(lod=lod):
                headers, data = self.request("/api/glb", body={"record": record, "lod": lod})
                self.assertEqual(headers.get_content_type(), "model/gltf-binary")
                self.assertEqual(
                    headers["Content-Disposition"], f'attachment; filename="b_hall-{lod}.glb"'
                )
                self.assertTrue(data.startswith(b"glTF"))
                self.assertTrue(data == glb_bytes(expected["geometry"][lod]))

    def test_only_local_requests_and_published_paths(self):
        self.request("/", 403, Host="other.invalid")
        self.request("/api/generate", 403, body={}, Origin="http://other.invalid")
        for path in (
            "/server.py",
            "/../kit.py",
            "/%2e%2e/kit.py",
            "/assets/../server.py",
            "/assets/unknown.png",
            "/api/glb",
        ):
            with self.subTest(path=path):
                self.request(path, 404)
        self.request("/api/catalog", 404, body={})

    def test_http_input_limits(self):
        self.request("/api/generate", 415, body=b"{}", **{"Content-Type": "text/plain"})
        self.request(
            "/api/generate", 413, body=b"", **{"Content-Length": str(server.MAX_REQUEST + 1)}
        )

    def test_invalid_input_has_structured_diagnostics(self):
        record = example("b_shop", self.studio.kit)
        invalid = {**record, "parts": [{"id": "main", "outer_m": [[0, 0], [4, 5], [3, 0], [0, 4]]}]}
        for request in (
            b"{",
            b'{"record":1,"record":2}',
            {},
            {"record": record, "lod": "ultra"},
            {"record": {"street": "unknown"}},
            {"record": invalid},
        ):
            with self.subTest(request=request):
                _, result = self.request("/api/generate", 422, request)
                self.assertTrue(result["error"])
                message = result["diagnostics"][0]
                self.assertEqual(message["severity"], "error")
                self.assertTrue(message["path"])
                self.assertTrue(message["reason"])
        _, result = self.request("/api/glb", 422, {"record": invalid})
        self.assertEqual(result["diagnostics"][0]["object_id"], "b_shop")


if __name__ == "__main__":
    unittest.main()
