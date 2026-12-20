#!/usr/bin/env python3
"""Japan Horizon building studio. The service is read-only and restricted to loopback."""

import argparse
import gzip
import json
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

STATIC = Path(__file__).resolve().parent
sys.path.insert(0, str(STATIC.parent))

from district_review import review, sample, samples
from gallery import catalog, preview, response
from kit import Kit, canonical
from mesh import glb_bytes
from records import closed, require, sequence, strict_json
from traits import SCHEMA, companion, ensure_synced, exact

MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
}
MAX_REQUEST = 128 * 1024
# Import carries up to two JSON strings with escaped quotes, plus the current site.
MAX_IMPORT = 5 * MAX_REQUEST


def check_preview_size(pair):
    # The following preview must fit the normal request limit, even after attaching a file.
    require(
        len(canonical({**pair, "lod": "near"})) <= MAX_REQUEST,
        "request",
        "combined preview exceeds 128 KiB",
    )


def import_pair(data):
    closed(data, "request", "files", "record")
    files = sequence(data["files"], "request.files", 1, 2)
    pair = {}
    for index, text in enumerate(files):
        path = f"request.files[{index}]"
        require(isinstance(text, str), path, "expected JSON text")
        require(len(text.encode("utf-8")) <= MAX_REQUEST, path, "file exceeds 128 KiB")
        doc = strict_json(text, metric_precision=False)
        require(isinstance(doc, dict), path, "expected a JSON object")
        if doc.get("schema") == SCHEMA:
            require("traits" not in pair, path, "select only one companion")
            pair["traits"] = doc
        else:
            require("record" not in pair, path, "select only one site")
            require(
                doc.get("schema") == "jh.building.v1" or set(doc) == {"street"},
                path + ".schema",
                "expected jh.building.v1 or jh.traits.v1",
            )
            # Check the original decimal tokens before any conversion to binary floats.
            pair["record"] = strict_json(text)
    if "record" not in pair:
        require("record" in data, "request.record", "select the matching site first")
        pair["record"] = data["record"]
    check_preview_size(pair)
    return pair


class Studio(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, port, kit=None):
        self.kit = kit or Kit()
        self.kit.validate_all()
        self.info = catalog(self.kit)
        self.info["scenes"] = ["station_corner", *samples()]
        self.files = {
            "/" + p.name: (p, MIME[p.suffix]) for p in STATIC.iterdir() if p.suffix in MIME
        }
        self.files["/"] = self.files["/index.html"]
        for k, path in self.kit.materials.items():
            if path:
                self.files["/assets/" + k + ".png"] = path, "image/png"
        super().__init__(("127.0.0.1", port), Handler)
        self.hosts = {f"{host}:{self.server_port}" for host in ("localhost", "127.0.0.1")}


class Handler(BaseHTTPRequestHandler):
    server_version = "BuildingStudio/1"
    timeout = 10

    def send(self, status, body, content_type, download=None):
        if isinstance(body, dict):
            body = json.dumps(body, separators=(",", ":"), allow_nan=False).encode("utf-8")
        compress = (
            len(body) > 20480
            and "gzip" in self.headers.get("Accept-Encoding", "")
            and content_type == "application/json"
        )
        if compress:
            body = gzip.compress(body, compresslevel=2, mtime=0)
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; connect-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
            )
            if download:
                self.send_header("Content-Disposition", f'attachment; filename="{download}"')
            if compress:
                self.send_header("Content-Encoding", "gzip")
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass  # The artist dragged another handle before this frame was ready.

    def allowed(self):
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        if host not in self.server.hosts or (origin and origin != "http://" + host):
            self.send(403, {"error": "Open the studio on this computer."}, "application/json")
            return False
        return True

    def do_GET(self):
        if not self.allowed():
            return
        route = urlsplit(self.path).path
        if route == "/api/catalog":
            self.send(200, self.server.info, "application/json")
        elif route.startswith("/api/sample/") and route[12:] in self.server.info["scenes"]:
            self.send(200, sample(route[12:], self.server.kit), "application/json")
        elif route in self.server.files:
            path, mime = self.server.files[route]
            self.send(200, path.read_bytes(), mime)
        else:
            self.send(404, {"error": "Unknown resource"}, "application/json")

    def do_POST(self):
        if not self.allowed():
            return
        route = urlsplit(self.path).path
        if route not in (
            "/api/generate",
            "/api/glb",
            "/api/traits",
            "/api/import",
            "/api/district",
        ):
            return self.send(404, {"error": "Unknown operation"}, "application/json")
        if self.headers.get_content_type() != "application/json":
            return self.send(415, {"error": "Expected JSON"}, "application/json")
        length = self.headers.get("Content-Length", "")
        limit = MAX_IMPORT if route == "/api/import" else MAX_REQUEST
        if route == "/api/district":
            limit = 16 * 1024 * 1024
        if not length.isdecimal() or len(length) > 8 or int(length) > limit:
            return self.send(
                413, {"error": f"Request exceeds {limit // 1024} KiB"}, "application/json"
            )
        record = {}
        try:
            raw = self.rfile.read(int(length)).decode("utf-8")
            data = strict_json(raw, metric_precision=False)
            kit = self.server.kit
            if route == "/api/district":
                content = review(data, kit)
                if isinstance(content, bytes):
                    return self.send(200, content, "application/zip", data["operation"] + ".zip")
                return self.send(200, content, "application/json")
            if route == "/api/traits":
                exact(data, "request", {"record", "profile"})
                record = data["record"]
                doc = companion(record, data["profile"], kit)
                check_preview_size({"record": record, "traits": doc})
                return self.send(200, doc, "application/json")
            if route == "/api/import":
                data = import_pair(data)
            closed(data, "request", "record", "lod traits")
            record = data["record"]
            lod = data.get("lod", "near")
            result = preview(record, kit, lod, traits=data.get("traits"))
            if route == "/api/import":
                return self.send(200, data, "application/json")
            if route == "/api/glb":
                ensure_synced(result)
                body = glb_bytes(result["geometry"][lod])
                return self.send(200, body, "model/gltf-binary", result["id"] + "-" + lod + ".glb")
            self.send(200, response(result, lod), "application/json")
        except (ValueError, ArithmeticError, RecursionError) as err:
            field, _, reason = str(err).partition(": ")
            message = dict(
                object_id=record.get("id", "") if isinstance(record, dict) else "",
                severity="error",
                path=field,
                reason=reason or str(err),
            )
            self.send(422, {"error": str(err), "diagnostics": [message]}, "application/json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18797, help="0 chooses a free port")
    parser.add_argument(
        "--open", action="store_true", help="open the local studio in the default browser"
    )
    args = parser.parse_args()
    try:
        server = Studio(args.port)
    except OSError as err:
        parser.error(f"{err}. If the port is occupied try --port 0.")
    with server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"Japan Horizon · Building Studio\n{url}\nPress Ctrl+C to stop.", flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
