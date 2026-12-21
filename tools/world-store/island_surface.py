# SPDX-License-Identifier: GPL-3.0-only
"""Sample pinned surface evidence and optional private GeoJSON overlays in longitude, latitude."""

from bisect import bisect_right
from collections import defaultdict
import math

import environment_land
import source_area


COVERS = frozenset(("evergreen_broadleaf", "deciduous_broadleaf", "evergreen_conifer",
                    "deciduous_conifer", "bamboo", "mixed", "forest", "grass", "paddy",
                    "field", "urban", "unknown"))
WATERS = frozenset(("lake", "river", "canal", "sea", "water"))
EDITS = frozenset(("cut", "fill", "foundation", "portal", "bank"))
BANK_RANGE_M = 10.0
_EMPTY = dict(water=None, water_id=None, level_m=None, level_basis=None,
              cover="unknown", cover_id=None, bank_m=None, delta_m=0., edit_id=None, island=False)


def _finite(v):
    if not source_area._number(v):
        raise ValueError("Expected a finite height or distance in meters")
    return float(v)


def _water_kind(attrs):
    label = attrs.get("water") or attrs.get("waterway")
    if label in WATERS:
        return label
    name = str(attrs.get("name", ""))
    for suffix, kind in (("川", "river"), ("運河", "canal"), ("湖", "lake")):
        if name.endswith(suffix):
            return kind
    return "water"


def _cover(kind, attrs):
    if kind in ("building", "outline"):
        return "urban"
    if kind == "field":
        if (attrs.get("land_type") in ("100", 100, "paddy") or attrs.get("crop") == "rice"
                or attrs.get("farmland") in ("rice", "paddy")):
            return "paddy"
        return "field"
    if kind == "vegetation":
        label = attrs.get("cover")
        if label in COVERS - {"unknown", "forest"}:
            return label
        canopy = environment_land._plant_type(attrs)
        if canopy != "unknown":
            return canopy
        if label in ("wood", "forest") or attrs.get("natural") == "wood":
            return "forest"
    return "unknown"


def _water(attrs, kind):
    """Return a fixed level or an upstream-to-downstream profile in a common vertical datum."""
    if "profile" in attrs:
        rows = attrs["profile"]
        if ("level_m" in attrs or kind not in ("river", "canal") or
                not isinstance(rows, (tuple, list)) or len(rows) < 2):
            raise ValueError("Expected a river or canal profile with at least two stations")
        points = [source_area._point(row, dimensions=(3,)) for row in rows]
        if any(a[:2] == b[:2] or a[2] < b[2] for a, b in zip(points, points[1:])):
            raise ValueError("Water stations must advance downstream without rising")
        return points, "profile"
    if "level_m" in attrs:
        return _finite(attrs["level_m"]), "reported"
    return (0., "sea") if kind == "sea" else (None, None)


def _profile(points, x, y):
    """Use nearest plan station, with the earlier segment winning exact ties."""
    mx, my = source_area._scale(y)
    best, z = math.inf, None
    for a, b in zip(points, points[1:]):
        dx, dy = (b[0]-a[0])*mx, (b[1]-a[1])*my
        u, v = (x-a[0])*mx, (y-a[1])*my
        t = max(0., min(1., (u*dx+v*dy)/(dx*dx+dy*dy)))
        distance = (u-t*dx)**2 + (v-t*dy)**2
        if distance < best:
            best, z = distance, a[2] + (b[2]-a[2])*t
    return z


def _edit(attrs):
    kind = attrs.get("edit")
    if not isinstance(kind, str) or kind not in EDITS or ("delta_m" in attrs) == ("target_m" in attrs):
        raise ValueError("Specify a terrain edit with one delta_m or target_m")
    target = "target_m" in attrs
    amount = _finite(attrs["target_m"] if target else attrs["delta_m"])
    feather = _finite(attrs.get("feather_m", 0.))
    if feather < 0 or (not target and ((kind == "cut" and amount > 0) or (kind == "fill" and amount < 0))):
        raise ValueError("Check edit sign or feather distance")
    return kind, target, amount, feather


def _weight(point, rings, feather):
    if not feather:
        return 1.
    d = min(source_area._gap(point, a, b) for ring in rings for a, b in zip(ring, ring[1:]))
    t = min(1., d/feather)
    return t*t*(3-2*t)


def _inside(x, y, ring):
    # Include edges, including seams between triangles. Hole boundaries stay dry.
    inside = False
    ax, ay = ring[0]
    for bx, by in ring[1:]:
        if (ay <= y <= by or by <= y <= ay):
            if ((ax <= x <= bx or bx <= x <= ax)
                    and abs((x-ax)*(by-ay)-(y-ay)*(bx-ax)) <= 1e-18):
                return True
            if (ay > y) != (by > y) and x < ax + (bx-ax)*(y-ay)/(by-ay):
                inside = not inside
        ax, ay = bx, by
    return inside


class _Index:
    """Sparse, progressively coarser bins bound insertion cost for large polygons."""

    def __init__(self):
        self.bins = {}
        self.bounds = (math.inf, math.inf, -math.inf, -math.inf)

    def add(self, points, value, pad=0.):
        x, y = zip(*points)
        w, s, e, n = min(x)-pad, min(y)-pad, max(x)+pad, max(y)+pad
        west, south, east, north = self.bounds
        self.bounds = min(w, west), min(s, south), max(e, east), max(n, north)
        scale = 2500.
        while (e-w)*scale > 8 or (n-s)*scale > 8:
            scale /= 8
        cells = self.bins.setdefault(scale, defaultdict(list))
        record = w, s, e, n, value
        for i in range(math.floor(w*scale), math.floor(e*scale)+1):
            for j in range(math.floor(s*scale), math.floor(n*scale)+1):
                cells[i, j].append(record)

    def query(self, x, y):
        for scale, cells in self.bins.items():
            for w, s, e, n, value in cells.get((math.floor(x*scale), math.floor(y*scale)), ()):
                if w <= x <= e and s <= y <= n:
                    yield value


def _supplement(extra):
    if extra is None:
        return
    if (not isinstance(extra, dict) or extra.get("type") != "FeatureCollection"
            or "crs" in extra or not isinstance(extra.get("features"), list)):
        raise ValueError("Expected a GeoJSON FeatureCollection")
    for item in extra["features"]:
        if not isinstance(item, dict) or item.get("type") != "Feature":
            raise ValueError("Expected a GeoJSON Feature")
        attrs, geom = item.get("properties"), item.get("geometry")
        if (not isinstance(attrs, dict) or not isinstance(geom, dict) or "crs" in geom
                or geom.get("type") not in ("Polygon", "MultiPolygon")):
            raise ValueError("Expected a geographic polygon with properties")
        parts = geom.get("coordinates")
        if geom["type"] == "Polygon":
            parts = [parts]
        if not isinstance(parts, list) or not parts:
            raise ValueError("Missing polygons")
        kind = attrs.get("kind")
        if kind not in ("cover", "water", "edit"):
            raise ValueError("Expected a cover, water or edit polygon")
        yield item.get("id"), kind, attrs, [source_area._geometry(
            dict(type="Polygon", coordinates=rings))[1] for rings in parts]


def _native(features):
    for f in features:
        kind, attrs = f["kind"], f["attrs"]
        if kind == "water":
            props = dict(attrs, water=_water_kind(attrs))
        else:
            cover = _cover(kind, attrs)
            if cover == "unknown":
                continue
            kind, props = "cover", dict(cover=cover)
        # Stage 7 paths are independent source exteriors, frequently adjacent triangles.
        parts = []
        for path in f["paths"]:
            if len(path) >= 4 and path[0][:2] == path[-1][:2]:
                parts.append([[tuple(p[:2]) for p in path]])
        if parts:
            yield f["world_id"], kind, props, parts


def _estimate(edges, ground, river):
    """Bound DEM probes to exterior vertices. These are bank estimates, not surveyed levels."""
    vertices = {v for edge in edges for v in edge}
    mx, my = source_area._scale(min(vertices)[1])
    spans = [(max(p[k] for p in vertices)-min(p[k] for p in vertices))*scale
             for k, scale in enumerate((mx, my))]
    axis = int(spans[1] > spans[0])
    ordered = sorted(vertices, key=lambda p: (p[axis], p[1-axis]))
    count = min(len(ordered), 48)
    samples = []
    for i in range(count):
        point = ordered[i*(len(ordered)-1)//(count-1)]
        z = ground(*point)
        if z is not None:
            samples.append((point[axis], _finite(z)))
    if len(samples) < 3:
        return None, None
    # For an elongated river a single low quantile can put the headwaters far
    # below both banks. Only infer a direction with a clear end-to-end gradient.
    if river and len(samples) >= 15 and max(spans) >= max(2000., 2*min(spans)):
        sections = len(samples)//5
        breaks = [i*len(samples)//sections for i in range(sections+1)]
        stations, levels = [], []
        for a, b in zip(breaks, breaks[1:]):
            positions, heights = zip(*samples[a:b])
            stations.append(positions[len(positions)//2])
            levels.append(min(heights))
        if (abs(levels[0]-levels[-1]) >= 2.
                and all(a < b for a, b in zip(stations, stations[1:]))):
            order = range(sections) if levels[0] > levels[-1] else reversed(range(sections))
            previous = math.inf
            for i in order:
                previous = levels[i] = min(previous, levels[i])
            return (axis, stations, levels), "estimated_profile"
    return sorted(z for _, z in samples)[len(samples)//10], "estimated"


def _interpolate(profile, point):
    axis, stations, levels = profile
    x = point[axis]
    i = bisect_right(stations, x)
    if i == 0 or i == len(stations):
        return levels[0] if i == 0 else levels[-1]
    t = (x-stations[i-1])/(stations[i]-stations[i-1])
    return levels[i-1] + (levels[i]-levels[i-1])*t


class Layer:
    """Immutable spatial lookup. Ground, water and reversible earthworks are independent."""

    def __init__(self, features, extra=None, *, ground=None):
        self._shapes = _Index()
        self._banks = _Index()
        self._levels = {}
        seen, edges, rivers = set(), {}, set()
        for overlay, records in enumerate((_native(features), _supplement(extra))):
            for wid, kind, attrs, parts in records:
                if not isinstance(wid, str) or not wid.strip() or wid in seen:
                    raise ValueError("Each surface feature needs a unique string ID")
                seen.add(wid)
                rank = 0 if overlay else 1
                if kind == "water":
                    value = attrs.get("water")
                    if not isinstance(value, str) or value not in WATERS:
                        raise ValueError("Unknown water class")
                    self._levels[wid] = _water(attrs, value)
                    if value == "river":
                        rivers.add(wid)
                    # A triangulated water surface has two occurrences of each interior
                    # edge. Adjacent features in one source can share an edge as well.
                    for rings in parts:
                        for ring in rings:
                            for a, b in zip(ring, ring[1:]):
                                if a != b:
                                    key = (rank, min(a, b), max(a, b))
                                    edges[key] = None if key in edges else wid
                elif kind == "cover":
                    value = attrs.get("cover")
                    if not isinstance(value, str) or value not in COVERS:
                        raise ValueError("Unknown land cover class")
                    if not overlay:
                        rank = {"urban": 1, "paddy": 2, "field": 3, "forest": 5}.get(value, 4)
                else:
                    value = _edit(attrs)
                for rings in parts:
                    self._shapes.add(rings[0], (kind, (rank, wid), value, rings))
        probes = defaultdict(list)
        for (rank, a, b), wid in edges.items():
            if wid is not None:
                # In Japan a degree of longitude spans more than 70 km.
                self._banks.add((a, b), (rank, a, b), BANK_RANGE_M/70000)
                if ground is not None and self._levels[wid][0] is None:
                    probes[wid].append((a, b))
        for wid, segments in probes.items():
            self._levels[wid] = _estimate(segments, ground, wid in rivers)

    def sample(self, lon, lat, ground_m, *, edits=True):
        """Return local evidence and a signed shore distance within ten meters (wet < 0)."""
        west, south, east, north = self._shapes.bounds
        pad = BANK_RANGE_M/70000
        if not (west-pad <= lon <= east+pad and south-pad <= lat <= north+pad):
            return _EMPTY.copy()
        point = lon, lat
        hits, island = {}, False
        for kind, key, value, rings in self._shapes.query(lon, lat):
            if not _inside(lon, lat, rings[0]):
                continue
            if any(_inside(lon, lat, hole) for hole in rings[1:]):
                if kind == "water" and key[0] == 0:
                    island = True
                continue
            if kind not in hits or key < hits[kind][0]:
                hits[kind] = key, value, rings

        # An explicit island overrides any coarse water beneath it. A separate,
        # higher-detail lake or canal inside the island still has its own level.
        water = water_id = level = basis = cover_id = edit_id = None
        cover, delta = "unknown", 0.
        explicit_water = "water" in hits and hits["water"][0][0] == 0
        if "water" in hits and (explicit_water or not island):
            (_, water_id), water, _ = hits["water"]
            level, basis = self._levels[water_id]
            if basis == "profile":
                level = _profile(level, lon, lat)
            elif basis == "estimated_profile":
                level = _interpolate(level, point)
        elif "cover" in hits:
            (_, cover_id), cover, _ = hits["cover"]

        gap = math.inf
        for rank, a, b in self._banks.query(lon, lat):
            if not rank or not (explicit_water or island):
                gap = min(gap, source_area._gap(point, a, b))
        bank = (-gap if water else gap) if gap <= BANK_RANGE_M else None
        if edits and ground_m is not None and "edit" in hits:
            (_, edit_id), (kind, target, amount, feather), rings = hits["edit"]
            delta = amount - _finite(ground_m) if target else amount
            if kind == "cut":
                delta = min(delta, 0.)
            elif kind == "fill":
                delta = max(delta, 0.)
            delta *= _weight(point, rings, feather)
        return dict(water=water, water_id=water_id, level_m=level, level_basis=basis,
                    cover=cover, cover_id=cover_id, bank_m=bank, delta_m=delta,
                    edit_id=edit_id, island=island and not explicit_water)

    def check_bridge(self, lon, lat, deck_m, clearance_m=0.):
        """Check a dry deck against water only. None means no independent level here."""
        deck, clearance = _finite(deck_m), _finite(clearance_m)
        if clearance < 0:
            raise ValueError("Expected a nonnegative bridge clearance")
        level = self.sample(lon, lat, None)["level_m"]
        if level is None:
            return None
        return deck > level and deck >= level + clearance
