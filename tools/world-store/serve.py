#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Local desktop map viewer. Keep all source data outside the game and Git."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import threading
import webbrowser

import acquire
import carriageways
import movements
import network_view
import roadgraph
import viaducts
import context_layers
import environment
import generation
import heights
import island
import landscape
import plots
import profiles
import production
import registry
import rail_profile
import rail_samples
import sections
import studio_store
import world_store as store


HERE = Path(__file__).resolve().parent
PILOT = (139.76824, 35.69535, 139.77376, 35.69985)
ASSETS = {
    "/network": ("network.html", "text/html"),
    "/network.css": ("network.css", "text/css"),
    "/network.js": ("network.js", "text/javascript"),
    "/island": ("island.html", "text/html"),
    "/island.css": ("island.css", "text/css"),
    "/island.js": ("island.js", "text/javascript"),
    "/island_render.js": ("island_render.js", "text/javascript"),
    "/": ("atlas.html", "text/html"),
    "/atlas.css": ("atlas.css", "text/css"),
    "/environment.js": ("environment.js", "text/javascript"),
    "/studio_mesh.js": ("studio_mesh.js", "text/javascript"),
    "/studio_view.js": ("studio_view.js", "text/javascript"),
    "/world_panel.js": ("world_panel.js", "text/javascript"),
    "/batch_panel.js": ("batch_panel.js", "text/javascript"),
    "/atlas.js": ("atlas.js", "text/javascript"),
    "/rail_view.js": ("rail_view.js", "text/javascript"),
    "/roads.js": ("roads.js", "text/javascript"),
    "/network_panel.js": ("network_panel.js", "text/javascript"),
    "/terrain.js": ("terrain.js", "text/javascript"),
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


def area(root, bbox, progress, online, persist=True):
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
    # A long route can have a bounding box in this window while all its
    # segments miss it. Exclude these before counting ways and crossings.
    features = [f for f in features if f["kind"] not in ("street", "railway")
                or any(profiles._clip(a, b, bbox) for line in f["paths"] for a, b in zip(line, line[1:]))]
    keys = {f["source"] for f in features}
    attribution = {s["key"]: {k: s[k] for k in ("credit", "version", "license", "publisher",
                                                 "format", "url", "sha256", "crs")}
                   for s in sources if s["key"] in keys}
    progress("Indexing road and bridge elevations")
    heights.enrich(root, features, bbox)
    with ThreadPoolExecutor(max_workers=3) as pool:
        parcels = pool.submit(plots.load, root, bbox, progress, online)
        survey = pool.submit(rail_samples.cover, root, bbox, progress, download=online)
        # Serialize requests that share an Overpass endpoint.
        terrain, land, records, notices = landscape.load(root, bbox, progress, online)
        features.extend(land)
        attribution.update(records)
        warnings.extend(notices)
        for rows, records, notices in (context_layers.load(root, bbox, progress, online), parcels.result()):
            features.extend(rows)
            attribution.update(records)
            warnings.extend(notices)
        warnings.extend(survey.result())
    if len(features) > MAX_FEATURES:
        raise ValueError("Too many objects. Select a smaller rectangle.")
    if not features:
        warnings.append("No local objects in this area. Try another selection or retry online.")
    progress("Matching building outlines and places")
    features = registry.reconcile(root, features, attribution)
    registry.neighbors(features, bbox)
    references, notices = roadgraph.read_ways(root, features)
    warnings.extend(notices)
    progress("Comparing crossings")
    points = sections.crossings(features, bbox)
    sites = [p for p in points if p["kind"] in ("elevated", "tracks")]
    warnings.extend(rail_samples.enrich(root, sites, progress, download=False))
    warnings.extend(rail_samples.profile(root, points, bbox))
    warnings.extend(profiles.enrich(root, features, points, bbox, progress))
    tiles = {tile: spec[3] for tile, spec in rail_samples.TILES.items()
             if rail_samples._index_path(root / "tokyo-lidar", tile).is_file()}
    if tiles and (any(p.get("profile") for p in points) or
                  any(f.get("evidence", {}).get("tiles") for f in features)):
        attribution["tokyo-lidar"] = dict(
            publisher="Tokyo Metropolitan Government", version="2024 release", license="CC BY 4.0",
            credit="Tokyo Metropolitan Government · airborne laser survey · selected returns and bands",
            url="https://catalog.data.metro.tokyo.lg.jp/dataset/t000029d0000000024", tiles=tiles)
    result = dict(features=features, crossings=points, terrain=terrain, sources=attribution,
                  warnings=list(dict.fromkeys(warnings)), bbox=bbox, online=online)
    reconstruct(root, result, progress, online, references)
    progress("Joining railway elevations")
    rail_profile.build(root, result)
    environment.ensure(root, result, progress)
    if persist:
        progress("Saving the local selection")
        result["window"] = registry.save(root, result)
    return result


def reconstruct(root, result, progress, online, references=None):
    """Build selection-local transport overlays. Keep legacy snapshots readable."""
    features, terrain, bbox = result["features"], result["terrain"], result["bbox"]
    warnings = result["warnings"]
    if references is None:
        references, notices = roadgraph.read_ways(root, features)
        warnings.extend(notices)
    progress("Measuring road widths and aligning street profiles")
    roads = carriageways.build(features, terrain, bbox, root=root, sources=result["sources"])
    warnings.extend(roads.pop("warnings"))
    progress("Building street connections")
    graph = roadgraph.build(root, features, bbox, references=references)
    warnings.extend(graph.pop("warnings"))
    restrictions = None
    if graph["edges"]:
        try:
            restrictions, credits = movements.load(root, bbox, progress, online)
            result["sources"].update(credits)
        except acquire.ERRORS as exc:
            warnings.append(f"OSM turn restrictions · {exc}")
    movements.build(graph, features, restrictions)
    progress("Grouping rail spans and checking proposed supports")
    structures = viaducts.build(features, result["crossings"], terrain, bbox)
    result.update(graph=graph, roads=roads, viaducts=structures, transport_version=1,
                  warnings=list(dict.fromkeys(warnings)))


class Viewer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, root, port, online):
        self.root, self.online = root, online
        self.lock = threading.Lock()
        self.status = "Ready"
        self.terrain = island.Service(root, online)
        self.bake_lock = threading.Lock()
        self.bake = None
        with closing(store.connect(root, create=True)):
            pass
        super().__init__(("127.0.0.1", port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"

    def generation_status(self):
        return dict(generation.status(self.root, self.online), bake=self.bake,
                    bake_available=(HERE/"bake.py").is_file())

    def start_bake(self, request):
        if set(request) != {"action", "run"}:
            raise ValueError("Select a finished batch to bake.")
        run = request["run"]
        production.folder(self.root, run)
        if not (HERE/"bake.py").is_file():
            raise ValueError("The game exporter is unavailable.")
        with self.bake_lock:
            if self.bake and self.bake["state"] == "running":
                raise RuntimeError("A map is already baking.")
            state = production.load(self.root, run)
            if state["status"] != "ready" or not studio_store.pointer(self.root, state).get("active"):
                raise ValueError("Finish generation and publish the Studio preview first.")
            self.bake = dict(run=run, state="running", message="Checking sources and building the game map…")
            threading.Thread(target=self._bake, args=(run,), daemon=True).start()

    def _bake(self, run):
        # Only immutable snapshots are read. A different grid may be generating.
        try:
            result = subprocess.run([sys.executable, "-B", str(HERE/"bake.py"), "--store", str(self.root),
                                     "--run", run], stdout=subprocess.PIPE, text=True, check=True)
            self.bake = dict(run=run, state="completed", message=result.stdout.strip()[-384:])
        except (subprocess.SubprocessError, OSError, UnicodeError):
            self.bake = dict(run=run, state="failed", message="Bake failed. See the viewer terminal for details.")

    def progress(self, message):
        self.status = message


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, content, mime="application/json"):
        if isinstance(content, dict):
            content = store.encode(content).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime if mime.startswith(("image/", "model/")) else mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        images = " https://cyberjapandata.gsi.go.jp" if self.server.online else ""
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
                         "style-src 'self' 'unsafe-inline'; img-src 'self' blob:" + images)
        if not mime.startswith("image/") and len(content) > 65536 and "gzip" in self.headers.get("Accept-Encoding", ""):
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
            saved = None
            if self.server.status == "Ready":
                try:
                    saved = next((s["window"] for s in registry.recent(self.server.root)
                                  if tuple(s["bbox"]) == PILOT and s["count"]), None)
                except (sqlite3.Error, ValueError):
                    pass  # The source selection can still build a fresh window.
            return self.reply(200, {"message": self.server.status, "online": self.server.online,
                                    "pilot": PILOT, "savedPilot": saved})
        if self.path == "/api/generation":
            try:
                return self.reply(200, self.server.generation_status())
            except production.ERRORS:
                return self.reply(422, {"error": "Cannot read generation progress."})
        if self.path == "/api/networks":
            try:
                return self.reply(200, network_view.listing(self.server.root))
            except production.ERRORS + (KeyError, TypeError):
                return self.reply(422, {"error": "Cannot read local networks."})
        if self.path == "/api/batches":
            try:
                return self.reply(200, production.overview(self.server.root))
            except production.ERRORS:
                return self.reply(422, {"error": "Cannot read batches."})
        if self.path == "/api/windows":
            try:
                return self.reply(200, {"windows": registry.recent(self.server.root)})
            except (sqlite3.Error, ValueError):
                return self.reply(422, {"error": "Cannot read saved areas."})
        # Only the viewer shell accepts a local bookmark query. Its parameters stay client-side.
        route = "/" if self.path.startswith("/?") else self.path
        if route not in ASSETS:
            return self.reply(404, {})
        name, mime = ASSETS[route]
        self.reply(200, (HERE / name).read_bytes(), mime)

    def do_POST(self):
        if (not self.local() or self.headers.get("X-World-Viewer") != "1"
                or self.headers.get_content_type() != "application/json"):
            return self.reply(403, {})
        if self.path not in ("/api/area", "/api/photo", "/api/window", "/api/batch",
                             "/api/studio", "/api/generation", "/api/island", "/api/network",
                             "/api/network-queue"):
            return self.reply(404, {})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= (512 if self.path == "/api/generation" else 256):
                raise ValueError("Expected a small JSON selection.")
            self.connection.settimeout(10)
            value = json.loads(self.rfile.read(length))
            if self.path in ("/api/network", "/api/network-queue"):
                try:
                    read = network_view.view if self.path == "/api/network" else network_view.queue
                    return self.reply(200, read(self.server.root, value))
                except ValueError as exc:
                    return self.reply(400, {"error": str(exc)})
                except production.ERRORS + (KeyError, TypeError):
                    return self.reply(422, {"error": "Cannot read this network."})
            if self.path == "/api/island":
                try:
                    result = self.server.terrain.request(value)
                except RuntimeError as exc:
                    return self.reply(409, {"error": str(exc)})
                except ValueError as exc:
                    return self.reply(400, {"error": str(exc)})
                except landscape.ERRORS:
                    return self.reply(422, {"error": "Cannot read the terrain revision."})
                return self.reply(200, result)
            if self.path == "/api/generation":
                if not isinstance(value, dict):
                    raise ValueError("Expected a generation request.")
                try:
                    if value.get("action") == "bake":
                        self.server.start_bake(value)
                    else:
                        generation.control(self.server.root, self.server.online, value)
                    return self.reply(200, self.server.generation_status())
                except RuntimeError as exc:
                    return self.reply(409, {"error": str(exc)})
                except (OSError, sqlite3.Error):
                    return self.reply(422, {"error": "Cannot access this batch or worker."})
            if self.path == "/api/studio":
                try:
                    body = studio_store.serve(self.server.root, value)
                except (ValueError, OSError):
                    return self.reply(404, {"error": "Unknown or damaged Studio asset."})
                return self.reply(200, body, "image/png" if value["kind"] == "png" else "model/gltf-binary")
            if self.path == "/api/photo":
                try:
                    image = context_layers.thumbnail(self.server.root, value, self.server.online)
                except acquire.ERRORS:
                    return self.reply(502, {"error": "Photo preview unavailable."})
                if not image:
                    return self.reply(404, {"error": "No cached photo."})
                return self.reply(200, image, "image/jpeg")
            bounds = selection(value) if self.path == "/api/area" else None
        except (ValueError, OSError) as exc:
            return self.reply(400, {"error": str(exc)})
        if not self.server.lock.acquire(blocking=False):
            return self.reply(409, {"error": "Another selection is loading. Retry in a moment."})
        try:
            try:
                if self.path == "/api/batch":
                    result = production.snapshot(self.server.root, value)
                elif bounds is None:
                    result = registry.restore(self.server.root, value, self.server.online)
                    rebuild = result.get("transport_version") != 1
                    if rebuild:
                        reconstruct(self.server.root, result, self.server.progress, False)
                    if rebuild or result.get("reconstruction", {}).get("version") != rail_profile.VERSION:
                        self.server.progress("Joining saved railway elevations")
                        rail_profile.build(self.server.root, result)
                        rebuild = True
                    environment.ensure(self.server.root, result, self.server.progress, force=rebuild)
                else:
                    with production.lock(self.server.root):
                        result = area(self.server.root, bounds, self.server.progress, self.server.online)
            except production.ERRORS as exc:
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
