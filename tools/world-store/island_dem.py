#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Index cached GSI ground tiles. Only an explicit, bounded fetch contacts the provider."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import sys

import landscape
from world_store import encode


HONSHU = (130.7, 33.35, 142.2, 41.65)
SCHEMA = "jh.island_dem.v1"
# The GSI pyramid resamples the original ground model. A low zoom is only an overview.
MODELS = {"DEM1A": ("dem1a", 17), "DEM5A": ("dem5a", 15), "DEM5B": ("dem5b", 15),
          "DEM5C": ("dem5c", 15), "DEM10B": ("dem", 14)}
MAX_TILES = 512
NAME = re.compile(r"(dem(?:1a|5[abc])?)_png-(\d{1,2})-(\d{1,6})-(\d{1,6})\.png\.json")
DIGEST = re.compile("[a-f0-9]{64}")


def _xy(lon, lat, zoom):
    """Fractional slippy tile coordinates. Pixel centers are at (i + 0.5) / 256."""
    if not (-180 <= lon < 180 and -85.05112877 <= lat <= 85.05112877):
        raise ValueError("Outside the Web Mercator grid")
    size = 1 << zoom
    x = (lon / 360 + .5) * size
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) * .5 * size
    # Inverse Mercator round trips can land one ulp north of a pixel or tile seam.
    center_or_edge = round(y * 512) / 512
    if abs(y - center_or_edge) <= math.ulp(float(size)):
        y = center_or_edge
    return x, y


def _check_zoom(zoom):
    if type(zoom) is not int or not 7 <= zoom <= 17:
        raise ValueError("Choose a zoom from 7 through 17")


def _path(model, z, x, y):
    prefix, maximum = MODELS[model]
    if any(type(value) is not int for value in (z, x, y)):
        raise ValueError("Expected integer tile coordinates")
    if not (7 <= z <= maximum and 0 <= x < 1 << z and 0 <= y < 1 << z):
        raise ValueError("Invalid GSI terrain tile coordinates")
    return f"{prefix}_png/{z}/{x}/{y}.png"


def plan(bbox, zoom):
    """Return a bounded, exact-zoom request list. South and east edges are exclusive."""
    _check_zoom(zoom)
    w, s, e, n = bbox
    if not (122 <= w < e <= 154 and 20 <= s < n <= 46):
        raise ValueError("Choose west, south, east, north in Japan")
    models = ("DEM10B",) if zoom <= 14 else ("DEM5A", "DEM5B", "DEM5C") if zoom == 15 else ("DEM1A",)
    west, north = _xy(w, n, zoom)
    east, south = _xy(e, s, zoom)
    xs = range(math.floor(west), max(math.floor(west)+1, math.ceil(east)))
    ys = range(math.floor(north), max(math.floor(north)+1, math.ceil(south)))
    if len(xs)*len(ys)*len(models) > MAX_TILES:
        raise ValueError(f"Request exceeds {MAX_TILES} tiles. Choose a smaller area or lower zoom.")
    return [(m, zoom, x, y) for y in ys for x in xs for m in models]


def _raw(folder, digest):
    path = folder / digest
    if path.stat().st_size > landscape.MIB:
        raise ValueError("Oversized GSI tile")
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError("Damaged GSI tile " + digest)
    return data


def _index(folder):
    tiles, missing = [], []
    models = {prefix: model for model, (prefix, _) in MODELS.items()}
    for path in sorted(folder.glob("dem*_png-*.png.json")):
        match = NAME.fullmatch(path.name)
        if not match:
            continue
        prefix, *indices = match.groups()
        model = models[prefix]
        z, x, y = map(int, indices)
        tile = _path(model, z, x, y)
        meta = json.loads(path.read_bytes())
        if (tile.replace("/", "-") + ".json" != path.name
                or meta.get("url") != landscape.GSI + tile):
            raise ValueError("GSI coordinate and snapshot URL disagree")
        item = dict(model=model, z=z, x=x, y=y)
        digest = meta.get("sha256")
        if meta.get("status") == 404 and digest is None:
            missing.append(item)
        elif isinstance(digest, str) and DIGEST.fullmatch(digest) and meta.get("status", 200) == 200:
            _raw(folder, digest)
            tiles.append(dict(item, sha256=digest))
        else:
            raise ValueError("Invalid GSI terrain snapshot")
    data = dict(schema=SCHEMA, tiles=tiles, missing=missing, source=landscape.DEM,
                vertical="GSI native heights in meters, no datum correction")
    return dict(data, revision=sha256(encode(data).encode()).hexdigest())


def _pinned(folder, index):
    """Validate an earlier manifest against its own blobs, independent of the live cache."""
    data = json.loads(encode(index))
    if (not isinstance(data, dict) or data.get("schema") != SCHEMA
            or not isinstance(data.get("tiles"), list) or not isinstance(data.get("missing"), list)):
        raise ValueError("Invalid GSI index schema")
    revision = data.pop("revision", None)
    if revision != sha256(encode(data).encode()).hexdigest():
        raise ValueError("GSI index revision mismatch")
    seen = set()
    for group in ("tiles", "missing"):
        for row in data[group]:
            if not isinstance(row, dict) or row.get("model") not in MODELS:
                raise ValueError("Invalid GSI model")
            key = _path(row["model"], row.get("z"), row.get("x"), row.get("y"))
            if key in seen:
                raise ValueError("Duplicate GSI tile")
            seen.add(key)
            if group == "tiles":
                digest = row.get("sha256")
                if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
                    raise ValueError("Invalid GSI digest")
                _raw(folder, digest)
    return dict(data, revision=revision)


def fetch(root, bbox, zoom, *, limit=128, progress=None):
    """Cache a single bounded level using the existing World Store snapshot format."""
    if type(limit) is not int or not 1 <= limit <= MAX_TILES:
        raise ValueError(f"Choose a tile limit from 1 through {MAX_TILES}")
    jobs = plan(bbox, zoom)
    if len(jobs) > limit:
        raise ValueError(f"{len(jobs)} tiles exceed the limit of {limit}")
    folder = Path(root) / "landscape"

    def acquire(job):
        tile = _path(*job)
        try:
            pixels, _ = landscape._snapshot(folder, tile.replace("/", "-"), landscape.GSI + tile,
                                            landscape.DEM, True, landscape._png, landscape.MIB)
            return tile, "available" if pixels is not None else "missing", None
        except landscape.ERRORS as exc:
            return tile, "error", str(exc)

    report = dict(planned=len(jobs), available=0, missing=0, errors=[])
    with ThreadPoolExecutor(max_workers=3) as pool:
        for i, (tile, status, error) in enumerate(pool.map(acquire, jobs), 1):
            if status == "error":
                report["errors"].append(dict(tile=tile, error=error))
            else:
                report[status] += 1
            if progress:
                progress(f"{i}/{len(jobs)} {tile} {status}")
    report["revision"] = _index(folder)["revision"]
    return report


class Atlas:
    """Read-only, cache-backed nearest or bilinear queries. Reload after a fetch."""

    def __init__(self, root, *, index=None):
        self.folder = Path(root) / "landscape"
        self._pixels = lru_cache(maxsize=128)(self._decode)
        self._pinned = index is not None
        self._install(_pinned(self.folder, index) if self._pinned else _index(self.folder))

    def _decode(self, digest):
        return landscape._png(_raw(self.folder, digest))

    def reload(self):
        if self._pinned:
            raise ValueError("Cannot reload a pinned GSI index")
        return self._install(_index(self.folder))

    def _install(self, index):
        by_zoom = {}
        for row in index["tiles"]:
            level = by_zoom.setdefault(row["z"], {})
            level.setdefault((row["x"], row["y"]), {})[row["model"]] = row["sha256"]
        # Publish the complete table in one assignment. Existing readers keep their old references.
        self._state = index, sorted(by_zoom.items(), reverse=True)
        return index

    @property
    def index(self):
        return self._state[0]

    @property
    def revision(self):
        return self.index["revision"]

    def sample(self, lon, lat, zoom, *, fallback=True, smooth=False):
        """Return (meters, model, actual zoom). A void retains model and zoom. Absence has neither."""
        _check_zoom(zoom)
        u, v = _xy(lon, lat, 17)
        for z, level in self._state[1]:
            if z > zoom:
                continue
            if z < zoom and not fallback:
                break
            shift = 1 << (17 - z)
            x, y = u / shift, v / shift
            hits = level.get((int(x), int(y)))
            if not hits:
                continue
            px, py = x * 256, y * 256
            first = None
            for model in MODELS:
                digest = hits.get(model)
                if not digest:
                    continue
                if first is None:
                    first = model
                pixels = self._pixels(digest)
                value = landscape._height(pixels, int(px), int(py))
                if value is not None:
                    if smooth:
                        value = self._smooth(px, py, model, level, pixels, value)
                    return value, model, z
            # The best available grid contains a genuine hole. Preserve it, even near a coast.
            return None, first, z
        return None, None, None

    def _smooth(self, px, py, model, level, pixels, nearest):
        """Interpolate only within a single model and zoom. Clamp at missing neighbor tiles."""
        i, j = math.floor(px - .5), math.floor(py - .5)
        u, v = px - .5 - i, py - .5 - j
        tx, ty = int(px) // 256, int(py) // 256

        def read(x, y):
            tile = x // 256, y // 256
            if tile == (tx, ty):
                return landscape._height(pixels, x, y)
            digest = level.get(tile, {}).get(model)
            if digest is None:
                return landscape._height(pixels, min(max(x, tx*256), tx*256+255),
                                         min(max(y, ty*256), ty*256+255))
            return landscape._height(self._pixels(digest), x, y)

        a, b, c, d = read(i, j), read(i+1, j), read(i, j+1), read(i+1, j+1)
        if None in (a, b, c, d):
            return nearest
        return (a + (b-a)*u)*(1-v) + (c + (d-c)*u)*v


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=os.environ.get("JH_WORLD_STORE"))
    actions = parser.add_subparsers(dest="command", required=True)
    get = actions.add_parser("fetch")
    get.add_argument("--bbox", nargs=4, type=float, default=HONSHU, metavar=("WEST", "SOUTH", "EAST", "NORTH"))
    get.add_argument("--zoom", type=int, default=8)
    get.add_argument("--limit", type=int, default=128)
    actions.add_parser("index")
    point = actions.add_parser("sample")
    point.add_argument("lon", type=float)
    point.add_argument("lat", type=float)
    point.add_argument("--zoom", type=int, default=17)
    point.add_argument("--smooth", action="store_true")
    args = parser.parse_args(argv)
    if not args.store:
        parser.error("Set JH_WORLD_STORE or pass --store DIRECTORY")
    root = args.store.expanduser().resolve()
    try:
        if not root.is_dir() or root.is_relative_to(Path(__file__).resolve().parents[2]):
            raise ValueError("Use an existing private store outside the repository")
        if args.command == "fetch":
            result = fetch(root, args.bbox, args.zoom, limit=args.limit,
                           progress=lambda message: print(message, file=sys.stderr, flush=True))
            print(encode(result))
            return int(bool(result["errors"]))
        atlas = Atlas(root)
        if args.command == "sample":
            z, model, zoom = atlas.sample(args.lon, args.lat, args.zoom, smooth=args.smooth)
            print(encode(dict(height_m=z, model=model, zoom=zoom, revision=atlas.revision)))
        else:
            print(encode(atlas.index))
        return 0
    except landscape.ERRORS as error:
        parser.error(str(error))


if __name__ == "__main__":
    sys.exit(main())
