#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Pin a terrain revision and stream survey grids for the Honshu flight viewer."""

import argparse
import json
import math
import os
from pathlib import Path
import sys
import threading

import island_cover
import island_dem
import island_surface
import landscape
import production
import world_sources
from world_store import encode


SCHEMA = "jh.island.v1"
MODELS = (None, "DEM10B", "DEM5C", "DEM5B", "DEM5A", "DEM1A")
# A bounded corridor from Tokyo Bay through the western suburbs to Fuji.
PILOTS = [
    (10, (138.43, 35.12, 140.09, 35.98)),
    (12, (138.60, 35.26, 138.86, 35.50)), (12, (139.67, 35.54, 139.90, 35.78)),
    (12, (139.30, 35.60, 139.46, 35.70)),
    (14, (139.754, 35.604, 139.807, 35.652)), (14, (138.698, 35.33, 138.755, 35.39)),
    (14, (139.745, 35.68, 139.79, 35.715)), (14, (139.383, 35.62, 139.428, 35.65)),
    (15, (139.766, 35.694, 139.776, 35.701)),
]
for lon, lat in ((139.775, 35.625), (138.7274, 35.3606), (139.770965, 35.697132)):
    for zoom in (15, 17):
        PILOTS.append((zoom, (lon-.001, lat-.001, lon+.001, lat+.001)))


def _base(root):
    return root/"island"/"v1"


def _current(root):
    path = _base(root)/"current.json"
    return json.loads(path.read_bytes())["revision"] if path.exists() else None


def _features(root, manifest):
    if manifest.get("project"):
        _, _, result = world_sources._read(root, manifest["project"], manifest["sources"])
        return result["objects"].values()
    return ()


def prepare(root, *, project=None, extra=None, overview=False, pilots=False):
    """Re-index offline by default. Only publish a consistent, replayable revision."""
    with production.lock(root, "island"):
        parent = _current(root)
        previous = production.read(_base(root), parent) if parent else {}
        if project is None:
            project = previous.get("project", "pilot_sources" if
                                   world_sources._pointer(root, "pilot_sources").is_file() else None)
        if extra is None:
            extra = previous.get("extra")
        record = dict(schema=SCHEMA, project=project, extra=extra, sources=None)
        if project:
            pointer, _, _ = world_sources._read(root, project)
            record["sources"] = pointer["history"][-1]
        island_surface.Layer(_features(root, record), extra)
        jobs = ([(8, island_dem.HONSHU)] if overview else []) + (PILOTS if pilots else [])
        for zoom, box in jobs:
            report = island_dem.fetch(root, box, zoom, progress=lambda s: print(s, file=sys.stderr))
            if report["errors"]:
                raise ValueError(f"Retry the failed acquisition. {report['errors'][0]}")
        record["cover"] = island_cover.index(root, overview)
        record["dem"] = island_dem.Atlas(root).index
        return _publish(root, record)


def _publish(root, record):
    key = production.pin(_base(root), record)
    production.atomic(_base(root)/"current.json", encode(dict(revision=key)).encode())
    return key


def _number(v):
    return type(v) is int or (type(v) is float and math.isfinite(v))


def _bounds(box):
    if not isinstance(box, list) or len(box) != 4 or not all(_number(x) for x in box):
        raise ValueError("Select a bounding box in degrees.")
    w, s, e, n = box
    if not (122 <= w < e <= 154 and 20 <= s < n <= 46):
        raise ValueError("Choose west, south, east, north within Japan.")
    return w, s, e, n


class Island:
    def __init__(self, root, revision):
        self.revision = revision
        self.manifest = record = production.read(_base(root), revision)
        if record["schema"] != SCHEMA:
            raise ValueError("Unsupported terrain revision")
        self.dem = island_dem.Atlas(root, index=record["dem"])
        ground = lambda x, y: self.dem.sample(x, y, 17)[0]
        self.cover = island_cover.Cover(root, record["cover"], ground, self.dem)
        self.layer = island_surface.Layer(_features(root, record), record["extra"], ground=ground)

    def sample(self, lon, lat, zoom):
        z, model, level = self.dem.sample(lon, lat, zoom, smooth=True)
        surface = self.layer.sample(lon, lat, z)
        self.cover.apply(lon, lat, z, surface, surveyed=model is not None)
        return z, model, level, surface

    def grid(self, bbox, zoom, size):
        w, s, e, n = _bounds(bbox)
        if type(size) is not int or not 2 <= size <= 257:
            raise ValueError("Choose a grid size from 2 to 257.")
        island_dem._check_zoom(zoom)
        data = dict(west=w, south=s, east=e, north=n, cols=size, rows=size,
                    revision=self.revision, zoom=zoom)
        names = ("heights", "models", "zooms", "cover", "water", "levels", "deltas",
                 "basis", "banks", "coverSource", "waterSource", "editSource")
        arrays = [data.setdefault(name, []) for name in names]
        def rounded(v):
            return None if v is None else round(v, 3)
        xs = [w+(e-w)*i/(size-1) for i in range(size)]
        for j in range(size):
            lat = n-(n-s)*j/(size-1)
            for lon in xs:
                z, model, level, a = self.sample(lon, lat, zoom)
                values = (rounded(z), MODELS.index(model), level, a["cover"], a["water"],
                          rounded(a["level_m"]), rounded(a["delta_m"]), a["level_basis"],
                          rounded(a["bank_m"]), a["cover_id"], a["water_id"], a["edit_id"])
                for array, value in zip(arrays, values):
                    array.append(value)
        return data


class Service:
    """One bounded request at a time. Flying and sampling never contact a provider."""

    def __init__(self, root, online):
        self.root, self.online = root, online
        self.lock = threading.Lock()
        self.island = None

    def request(self, body):
        if not isinstance(body, dict):
            raise ValueError("Expected a terrain request.")
        if not self.lock.acquire(blocking=False):
            raise RuntimeError("Terrain is busy. Try again shortly.")
        try:
            return self._handle(body)
        finally:
            self.lock.release()

    def _handle(self, body):
        action = body.get("action")
        keys = {"info": set(), "grid": {"bbox", "zoom", "size"}, "detail": {"bbox", "zoom"}}
        if not isinstance(action, str) or action not in keys or set(body)-{"action"} != keys[action]:
            raise ValueError("Invalid terrain request.")
        root = self.root
        key = _current(root)
        if not key:
            raise ValueError("Run island.py prepare --overview --pilots in the private store first.")
        if action == "info":
            record = production.read(_base(root), key)
            return dict(revision=key, online=self.online, tiles=len(record["dem"]["tiles"]),
                        missing=len(record["dem"]["missing"]), project=record["project"],
                        edits=sum(f["properties"]["kind"] == "edit" for f in
                                  (record.get("extra") or {}).get("features", [])))
        if action == "detail":
            if not self.online:
                raise ValueError("Detail downloads are disabled in offline mode.")
            zoom, box = body["zoom"], _bounds(body["bbox"])
            if type(zoom) is not int or zoom not in (14, 15, 17):
                raise ValueError("Choose a 10, 5 or 1 meter source.")
            with production.lock(root, "island"):
                record = production.read(_base(root), _current(root))
                report = island_dem.fetch(root, box, zoom, limit=12)
                if report["errors"]:
                    raise ValueError("GSI request failed. Retry to resume from cached tiles.")
                # Keep the exact same overlay, project and land cover after adding detail.
                record["dem"] = island_dem.Atlas(root).index
                return dict(report, revision=_publish(root, record))
        if not self.island or self.island.revision != key:
            self.island = Island(root, key)
        return self.island.grid(body["bbox"], body["zoom"], body["size"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=os.getenv("JH_WORLD_STORE"))
    actions = parser.add_subparsers(dest="action", required=True)
    build = actions.add_parser("prepare")
    build.add_argument("--overview", action="store_true", help="Fetch Honshu overview and cover")
    build.add_argument("--pilots", action="store_true", help="Fetch Tokyo–Fuji pilot grids")
    build.add_argument("--project", help="Use this stage 7 project at its current revision")
    build.add_argument("--overlay", type=Path, help="Replace the private GeoJSON overlay")
    query = actions.add_parser("sample")
    query.add_argument("lon", type=float)
    query.add_argument("lat", type=float)
    query.add_argument("--zoom", type=int, default=17)
    query.add_argument("--revision")
    args = parser.parse_args(argv)
    if not args.store:
        parser.error("Set JH_WORLD_STORE or pass --store DIRECTORY")
    root = args.store.expanduser().resolve()
    try:
        if not root.is_dir() or root.is_relative_to(Path(__file__).resolve().parents[2]):
            raise ValueError("Use an existing private store outside the repository.")
        if args.action == "prepare":
            extra = json.loads(args.overlay.read_bytes()) if args.overlay else None
            prepare(root, project=args.project, extra=extra, overview=args.overview, pilots=args.pilots)
            print(encode(Service(root, False).request({"action": "info"})))
        else:
            island = Island(root, args.revision or _current(root))
            z, model, zoom, surface = island.sample(args.lon, args.lat, args.zoom)
            print(encode(dict(surface, ground_m=z, model=model, zoom=zoom, revision=island.revision)))
    except landscape.ERRORS as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
