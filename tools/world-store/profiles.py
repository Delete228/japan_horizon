# SPDX-License-Identifier: GPL-3.0-only
"""Sample road faces and screen independent airborne observations along OSM ways."""

from collections import Counter, defaultdict
from contextlib import ExitStack
from dataclasses import dataclass
import math
from pathlib import Path
from statistics import median
import struct
from typing import Optional
from zipfile import BadZipFile, ZipFile

import rail_samples as lidar
import sections


STEP_M = 3.0
GY = 110950
# Display filters for a research preview. These are not engineering tolerances.
MAX_MATCH_M = 0.5
MIN_RISE_M = 2.5
TRACK_MASK_M = 6
MAX_SUPPORT_M = 20

# The local viewer serializes area requests. Reuse only the raw circular
# observations at identical millimeter coordinates, never acceptance decisions.
# Bound memory when panning repeatedly through neighboring tiles.
_BANDS = {}


@dataclass
class Sample:
    xy: tuple
    along: float
    z: Optional[float] = None
    reason: str = ""
    road: Optional[float] = None
    source: Optional[str] = None
    tile: Optional[str] = None
    crossing: Optional[dict] = None

    def gap(self, reason):
        self.z = None
        self.reason = reason


def _clip(a, b, bbox):
    lo, hi = 0.0, 1.0
    for k in (0, 1):
        if a[k] == b[k]:
            if not bbox[k] <= a[k] <= bbox[k + 2]:
                return None
            continue
        u, v = ((bbox[j] - a[k]) / (b[k] - a[k]) for j in (k, k + 2))
        lo, hi = max(lo, min(u, v)), min(hi, max(u, v))
        if hi <= lo:
            return None
    return lo, hi


def _points(path, bbox, gx, crossings):
    """Retain source vertices and exact intersections between regular samples."""
    offset = 0.0
    last = None
    for a, b in zip(path, path[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx * gx, dy * GY)
        if not length:
            continue
        clip = _clip(a, b, bbox)
        if clip:
            lo, hi = clip
            if last is not None and offset + lo * length > last + 1e-6:
                gap = Sample((a[0] + dx * lo, a[1] + dy * lo), offset + lo * length)
                gap.gap("outside selection")
                yield gap
            steps = math.ceil((hi - lo) * length / STEP_M)
            stops = [(lo + (hi - lo) * k / steps, None) for k in range(steps + 1)]
            for p in crossings:
                x, y = p["lon"], p["lat"]
                t = (x - a[0]) / dx if abs(dx) > abs(dy) else (y - a[1]) / dy
                if (lo <= t <= hi and abs(a[0] + dx * t - x) < 1e-10
                        and abs(a[1] + dy * t - y) < 1e-10):
                    stops.append((t, p))
            for t, p in sorted(stops, key=lambda item: (item[0], item[1] is None)):
                along = offset + t * length
                if last is not None and abs(along - last) < 1e-6 and p is None:
                    continue
                xy = (p["lon"], p["lat"]) if p else (a[0] + dx * t, a[1] + dy * t)
                yield Sample(xy, along, crossing=p)
                last = along
        offset += length


def _inside(x, y, path):
    inside = False
    a = path[-1]
    for b in path:
        if (b[1] > y) != (a[1] > y):
            if x < (a[0] - b[0]) * (y - b[1]) / (a[1] - b[1]) + b[0]:
                inside = not inside
        a = b
    return inside


class SurfaceIndex:
    def __init__(self, features, bbox):
        self.faces = defaultdict(list)
        self.buildings = defaultdict(list)
        for f in features:
            if f["kind"] == "building":
                for path in f["paths"]:
                    for cell in sections.cells(path, bbox):
                        self.buildings[cell].append(path)
            elif f["kind"] in ("road", "bridge"):
                for ring in f.get("surfaces", {}).get("deck", []):
                    for cell in sections.cells(ring, bbox):
                        self.faces[cell].append((ring, f["id"], f["kind"]))

    @staticmethod
    def key(xy):
        return tuple(math.floor(v * sections.SCALE) for v in xy)

    def roof(self, xy):
        return any(_inside(*xy, path) for path in self.buildings.get(self.key(xy), ()))

    def road(self, sample, elevated):
        values, decks = set(), set()
        for ring, key, kind in self.faces.get(self.key(sample.xy), ()):
            z = sections.elevation(ring, sample.xy)
            if z is not None:
                if kind == "road":
                    values.add((z, key))
                else:
                    decks.add(z)
        if len(values) != 1:
            return "multiple road faces" if values else "no road face"
        z, key = values.pop()
        if elevated and (len(decks) != 1 or abs(z - decks.pop()) > MAX_MATCH_M):
            return "bridge level unconfirmed"
        sample.road = z
        sample.source = key
        return ""


class Cloud:
    """Read only previously validated cell indexes. No requests on this path."""

    def __init__(self, root, files, warnings):
        self.sheets = {}
        self.warnings = warnings
        for tile, (west, south, _, _) in lidar.TILES.items():
            path = lidar._index_path(root / "tokyo-lidar", tile)
            try:
                if path.exists():
                    version = (path, path.stat().st_mtime_ns)
                    self.sheets[tile] = (west, south, files.enter_context(ZipFile(path)), version)
            except (OSError, BadZipFile) as exc:
                warnings.append(f"Tokyo LiDAR {tile} unavailable ({exc})")

    def sample(self, point):
        if not self.sheets:
            return None
        x, y = lidar._project(*point.xy)
        r = lidar.RADIUS_MM
        for tile, (west, south, index, version) in self.sheets.items():
            u, v = round((x - west) * 1000), round((y - south) * 1000)
            if (r <= u < lidar.SHEET_WIDTH_MM - r and r <= v < lidar.SHEET_HEIGHT_MM - r):
                point.tile = tile
                try:
                    key = (version, u, v)
                    if key not in _BANDS:
                        if len(_BANDS) >= 32768:
                            _BANDS.clear()
                        _BANDS[key] = lidar._sample(index, tile, u, v, preview=False)
                    return _BANDS[key]
                except (OSError, BadZipFile, struct.error) as exc:
                    self.warnings.append(f"Tokyo LiDAR {tile} unavailable ({exc})")
                    del self.sheets[tile]
                    return None
        return None


def _excluded(attrs, rail):
    if sections.classify(attrs) == "tunnel":
        return "tunnel"
    if attrs.get("covered") not in (None, "no", "0", "false"):
        return "covered"
    if rail and sections.classify(attrs) != "elevated":
        return "no elevated structure tag"
    if attrs.get("layer", "0") != "0" and sections.classify(attrs) != "elevated":
        return "level unconfirmed"
    return ""


def _rail(point, surfaces, cloud, masks, gx, street_bridge=False):
    """Only retain observations along an exposed elevated way with independent support."""
    if any(math.hypot((x - point.xy[0]) * gx, (y - point.xy[1]) * GY) < TRACK_MASK_M
           for x, y in masks):
        return "stacked tracks"
    if surfaces.roof(point.xy):
        return "building footprint"
    reason = surfaces.road(point, street_bridge)
    if reason and (point.crossing or reason != "no road face"):
        return reason
    band = point.crossing.get("lidar") if point.crossing else None
    if band:
        point.tile = band["tile"]
    else:
        band = cloud.sample(point)
    if not band:
        return "no dominant band" if point.tile else "no survey"
    if not band.get("distributed", False):
        return "narrow return cluster"
    if point.road is not None and band["z_m"] < point.road + MIN_RISE_M:
        return "near road level"
    point.z = band["z_m"]
    return ""


def _screen(points, rail):
    """Reject steps, short unsupported runs and bands detached from mapped roads."""
    previous = None
    for p in points:
        if p.z is not None and previous is not None:
            delta = p.along - previous.along
            if abs(p.z - previous.z) > (0.20 + 0.06 * delta if rail else 0.30 + 0.20 * delta):
                p.gap("abrupt change")
        previous = p if p.z is not None else None
    if not rail:
        return
    start = 0
    for end in range(len(points) + 1):
        if end < len(points) and points[end].z is not None:
            continue
        run = points[start:end]
        anchors = [p.along for p in run if p.road is not None]
        distinct = len({round(p.along, 3) for p in run})
        for p in run:
            if distinct < 3 or run[-1].along - run[0].along < 4:
                p.gap("short run")
            elif not any(abs(p.along - at) <= MAX_SUPPORT_M for at in anchors):
                p.gap("no nearby road support")
        start = end + 1


def enrich(root: Path, features: list, crossings: list, bbox: tuple, progress) -> list[str]:
    """Attach longitudinal model elevations and airborne bands. Never infer clearance."""
    progress("Sampling road surfaces and elevated rail corridors")
    gx = 111320 * math.cos(math.radians((bbox[1] + bbox[3]) / 2))
    warnings, masks, sites = [], defaultdict(list), defaultdict(list)
    for p in crossings:
        if p["kind"] == "tracks":
            pair = p["a"], p["b"]
            if all(sections.classify(features[i]["attrs"]) == "elevated" for i in pair):
                for i in pair:
                    masks[i].append((p["lon"], p["lat"]))
        elif p["kind"] == "elevated":
            p["evidence"] = dict(road_z_m=None, band_z_m=None, reason="unresolved crossing")
            if _excluded(features[p["b"]]["attrs"], False):
                p["evidence"]["reason"] = "street level unconfirmed"
            else:
                sites[p["a"]].append(p)

    surfaces = SurfaceIndex(features, bbox)
    with ExitStack() as files:
        cloud = Cloud(root, files, warnings)
        for index, f in enumerate(features):
            if f["kind"] not in ("street", "railway"):
                continue
            rail = f["kind"] == "railway"
            excluded = _excluded(f["attrs"], rail)
            bridge = sections.classify(f["attrs"]) == "elevated"
            # The OSM street and rail readers keep one path per way.
            points = list(_points(f["paths"][0], bbox, gx, sites[index]))
            comparisons = []
            for p in points:
                if p.reason:
                    continue
                if excluded:
                    p.gap(excluded)
                elif rail:
                    street_bridge = (p.crossing is not None and
                                     sections.classify(features[p.crossing["b"]]["attrs"]) == "elevated")
                    p.reason = _rail(p, surfaces, cloud, masks[index], gx, street_bridge)
                else:
                    p.reason = surfaces.road(p, bridge)
                    p.z = p.road
            _screen(points, rail)
            for p in points:
                if p.crossing:
                    p.crossing["evidence"] = dict(road_z_m=p.road, band_z_m=p.z,
                                                  reason=p.reason or "supported airborne band")
                if not rail and p.z is not None and cloud.sheets:
                    band = cloud.sample(p)
                    if band:
                        comparisons.append(round(band["z_m"] - p.z, 3))

            valid = [p for p in points if p.z is not None]
            evidence = dict(method="lidar-band" if rail else "plateau-road",
                            valid=len(valid), total=len(points),
                            gaps=dict(Counter(p.reason for p in points if p.reason)),
                            matches={} if rail else dict(Counter(p.source for p in valid)),
                            tiles=sorted({p.tile for p in points if p.tile}))
            if comparisons:
                evidence["comparison"] = dict(count=len(comparisons),
                                              median_m=round(median(comparisons), 3),
                                              within_05_m=sum(abs(v) <= 0.5 for v in comparisons))
            f["evidence"] = evidence
            f["profile"] = [[*p.xy, p.z, round(p.along, 3)] for p in points]
    return warnings
