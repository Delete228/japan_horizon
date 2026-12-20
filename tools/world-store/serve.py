#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Local desktop map viewer. Keep all source data outside the game and Git."""

import argparse
from contextlib import closing
import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import sqlite3
import threading
import webbrowser
from zipfile import BadZipFile

import acquire
import heights
import rail_samples
import sections
import world_store as store


HERE = Path(__file__).resolve().parent
PILOT = (139.76824, 35.69535, 139.77376, 35.69985)
ASSETS = {
    "/": ("atlas.html", "text/html"),
    "/atlas.css": ("atlas.css", "text/css"),
    "/atlas.js": ("atlas.js", "text/javascript"),
    "/scene.js": ("scene.js", "text/javascript"),
}
MAX_FEATURES = 15000


def selection(raw):
    if not isinstance(raw, list) or len(raw) != 4 or any(type(v) not in (float, int) for v in raw):
        raise ValueError("Select a rectangle on the map.")
    w, s, e, n = store.check_bounds(raw)
    if w < 122 or e > 154 or s < 20 or n > 46:
        raise ValueError("Choose a location in Japan.")
    width = (e - w) * 111320 * math.cos(math.radians((s + n) / 2))
    height = (n - s) * 110950
    if min(width, height) < 5 or max(width, height) > 1001:
        raise ValueError("Select between 5 m and 1 km on each side.")
    return w, s, e, n


def area(root, bbox, progress, online):
    warnings = []
    if online:
        progress("Checking source coverage")
        warnings.extend(acquire.ensure(root, bbox, progress))
    progress("Reading local geometry")
    with closing(store.connect(root)) as db:
        db.execute("BEGIN")
        # Overpass extracts can overlap. Resolve copies before applying the view limit.
        result = store.query(db, bbox, geometry=True, limit=MAX_FEATURES * 3)
        sources = list(store.inventory(db))
    features = acquire.deduplicate(result["features"], sources)
    if result["truncated"] or len(features) > MAX_FEATURES:
        raise ValueError("Too many objects. Select a smaller rectangle.")
    if not features:
        warnings.append("No local objects in this area. Try another selection or retry online.")
    progress("Indexing road and bridge elevations")
    heights.enrich(root, features, bbox)
    progress("Comparing crossings")
    points = sections.crossings(features, bbox)
    profiles = [p for p in points if p["kind"] in ("elevated", "tracks")]
    warnings.extend(rail_samples.enrich(root, profiles, progress, download=online))
    warnings.extend(rail_samples.profile(root, points, bbox))
    keys = {f["source"] for f in features}
    attribution = {s["key"]: {k: s[k] for k in ("credit", "version", "license", "publisher")}
                   for s in sources if s["key"] in keys}
    return dict(features=features, crossings=points, sources=attribution, warnings=warnings, bbox=bbox, online=online)


class Viewer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, root, port, online):
        self.root, self.online = root, online
        self.lock = threading.Lock()
        self.status = "Ready"
        with closing(store.connect(root, create=True)):
            pass
        super().__init__(("127.0.0.1", port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"

    def progress(self, message):
        self.status = message


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, content, mime="application/json"):
        if isinstance(content, dict):
            content = store.encode(content).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        images = " https://cyberjapandata.gsi.go.jp" if self.server.online else ""
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
                         "style-src 'self' 'unsafe-inline'; img-src 'self'" + images)
        if len(content) > 65536 and "gzip" in self.headers.get("Accept-Encoding", ""):
            content = gzip.compress(content, compresslevel=2)
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def local(self):
        host = self.server.host
        return (self.headers.get("Host") == host and
                self.headers.get("Origin", "http://" + host) == "http://" + host)

    def do_GET(self):
        if not self.local():
            return self.reply(403, {})
        if self.path == "/api/status":
            return self.reply(200, {"message": self.server.status, "online": self.server.online,
                                    "pilot": PILOT})
        if self.path not in ASSETS:
            return self.reply(404, {})
        name, mime = ASSETS[self.path]
        self.reply(200, (HERE / name).read_bytes(), mime)

    def do_POST(self):
        if (not self.local() or self.headers.get("X-World-Viewer") != "1"
                or self.headers.get_content_type() != "application/json"):
            return self.reply(403, {})
        if self.path != "/api/area":
            return self.reply(404, {})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 256:
                raise ValueError("Expected a small JSON selection.")
            self.connection.settimeout(10)
            bounds = selection(json.loads(self.rfile.read(length)))
        except (ValueError, OSError) as exc:
            return self.reply(400, {"error": str(exc)})
        if not self.server.lock.acquire(blocking=False):
            return self.reply(409, {"error": "Another selection is loading. Retry in a moment."})
        try:
            try:
                result = area(self.server.root, bounds, self.server.progress, self.server.online)
            except (ValueError, OSError, sqlite3.Error, BadZipFile) as exc:
                return self.reply(422, {"error": str(exc)})
            self.server.progress("Sending geometry")
            self.reply(200, result)
        finally:
            self.server.progress("Ready")
            self.server.lock.release()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=os.getenv("JH_WORLD_STORE") or
                        HERE.parents[2] / "japan_horizon_world_data")
    parser.add_argument("--port", type=int, default=18796)
    parser.add_argument("--offline", action="store_true", help="Only read existing sources")
    parser.add_argument("--open", action="store_true", help="Open the viewer in the default browser")
    args = parser.parse_args()
    root = args.store.expanduser().resolve()
    if root.is_relative_to(HERE.parents[1]):
        parser.error("Choose a data directory outside the repository.")
    try:
        with Viewer(root, args.port, not args.offline) as server:
            url = "http://" + server.host + "/"
            print(f"Japan Horizon world viewer at {url}  •  Ctrl+C to stop", flush=True)
            if args.open:
                webbrowser.open(url)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (sqlite3.Error, ValueError, OSError) as exc:
        parser.exit(1, f"Viewer error — {exc}\n")


if __name__ == "__main__":
    main()
