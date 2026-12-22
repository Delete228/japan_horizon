# SPDX-License-Identifier: GPL-3.0-only
"""Ground cover and planting plans for one desktop selection. No source writes."""

from collections import Counter, defaultdict
from functools import lru_cache
from hashlib import sha256
import math

import carriageways
from building_records import BUILDING, USAGE
from profiles import _clip, _inside
from sections import classify


PREVIEW_LIMIT = 12000


def _bounds(points):
    x, y = zip(*points)
    return min(x), min(y), max(x), max(y)


def _intersects(a, b):
    return a[0] <= b[2] and a[2] >= b[0] and a[1] <= b[3] and a[3] >= b[1]


def _stroke(a, b, radius):
    length = math.dist(a, b)
    if length < .001:
        return []
    u, v = [(y-x)*radius/length for x, y in zip(a, b)]
    return [(p[0]+u*i-v*j, p[1]+v*i+u*j)
            for p, i, j in ((a, -1, -1), (a, -1, 1), (b, 1, 1), (b, 1, -1))]


def _edges(path):
    return zip(path, path[1:] + path[:1])


def _clean(points):
    ring = []
    for x, y in points:
        p = round(x, 3), round(y, 3)
        if not ring or p != ring[-1]:
            ring.append(p)
    if ring and ring[-1] == ring[0]:
        ring.pop()
    if len(ring) < 3 or abs(sum(x*v - y*u for (x,y),(u,v) in _edges(ring))) < .02:
        return []
    return ring


def _cut(path, box):
    """Clip a source water face to the window. Its artificial edges are never banks."""
    for axis, limit in enumerate(box):
        k = axis % 2
        out = []
        for a, b in _edges(path):
            if (a[k] < limit) != (b[k] < limit):
                t = (limit-a[k])/(b[k]-a[k])
                out.append(tuple(x+(y-x)*t for x,y in zip(a,b)))
            if (b[k] < limit) == (axis >= 2):
                out.append(b)
        path = out
    return _clean(path)


def _x(edge, y):
    (u, v), (x, z), _ = edge
    return u + (x-u)*(y-v)/(z-v)


def _slices(edges, lo, hi):
    """Split where boundaries change order, even if no source vertex lies there."""
    cuts = {lo, hi}
    ends = sorted((_x(e, lo), _x(e, hi)) for e in edges)
    for i, (x, y) in enumerate(ends):
        for u, v in ends[i+1:]:
            if v < y:
                cuts.add(lo + (hi-lo)*(u-x)/(u-x+y-v))
    cuts = sorted(cuts)
    for a, b in zip(cuts, cuts[1:]):
        active = set()
        for edge in sorted(edges, key=lambda e: _x(e, (a+b)/2)):
            free = active == {0}
            active.symmetric_difference_update([edge[2]])
            if active == {0}:
                left = edge
            elif free:
                yield a, b, left, edge


def _patches(rings, box, masks):
    """Even-odd source rings minus the union of occupied footprints, in horizontal strips."""
    bounds = _bounds([p for path in rings for p in path])
    if not _intersects(bounds, box):
        return
    w, e = max(bounds[0], box[0]), min(bounds[2], box[2])
    lo, hi = max(bounds[1], box[1]), min(bounds[3], box[3])
    masks = [(b, r) for b, r in masks if _intersects((w,lo,e,hi), b)]
    # A large urban park may surround thousands of structures. Restrict each sweep.
    if len(masks) > 100 and max(e-w, hi-lo) > 80:
        mid_x, mid_y = (w+e)/2, (lo+hi)/2
        halves = ((w,lo,mid_x,hi), (mid_x,lo,e,hi)) if e-w > hi-lo else (
            (w,lo,e,mid_y), (w,mid_y,e,hi))
        for half in halves:
            yield from _patches(rings, half, masks)
        return
    # Clip to the window by reserving each half-plane outside the east/west limits.
    left = min(bounds[0], box[0]) - 1
    right = max(bounds[2], box[2]) + 1
    cutters = [[(x, lo), (u, lo), (u, hi), (x, hi)]
               for x, u in ((left, box[0]), (right, box[2]))]
    cutters.extend(ring for _, ring in masks)
    edges, cuts = [], {lo, hi}
    for group, path in list(enumerate(cutters, 1)) + [(0, r) for r in rings]:
        for a, b in _edges(path):
            if b[1] < a[1]:
                a, b = b, a
            if a[1] < hi and b[1] > lo and a[1] < b[1]:
                edges.append((a, b, group))
                cuts.update([max(a[1], lo), min(b[1], hi)])
    # Keep a pair of boundary edges until the visible interval changes.
    spans = {}
    cuts = sorted(cuts)
    for y, z in zip(cuts, cuts[1:]):
        crossing = [e for e in edges if e[0][1] <= y and z <= e[1][1]]
        for a, b, l, r in _slices(crossing, y, z):
            previous = spans.setdefault((l,r), [])
            if previous and previous[-1][1] == a:
                previous[-1][1] = b
            else:
                previous.append([a, b])
    for (l,r), segments in spans.items():
        for a, b in segments:
            yield a, b, l, r


def _tiles(a, b, l, r):
    """Subdivide broad strips so the preview follows hills instead of bridging them."""
    cols = max(1, math.ceil(max(_x(r,y)-_x(l,y) for y in (a,b))/15))
    rows = max(1, math.ceil((b-a)/15))
    for j in range(rows):
        for i in range(cols):
            ring = []
            for m,n in ((i,j),(i+1,j),(i+1,j+1),(i,j+1)):
                y = a+(b-a)*n/rows
                ring.append((_x(l,y)+(_x(r,y)-_x(l,y))*m/cols, y))
            ring = _clean(ring)
            if ring:
                yield ring


def _slope(points, ground, spacing):
    """Sample the DEM around the patch center. Sliver triangles are poor grade probes."""
    x, y = (sum(axis)/len(points) for axis in zip(*points))
    h = spacing/2
    east, west = ground(x+h, y), ground(x-h, y)
    north, south = ground(x, y+h), ground(x, y-h)
    if None not in (east, west, north, south):
        grade = math.hypot(east-west, north-south)/spacing
        return round(math.degrees(math.atan(grade)), 2)


def _plant_type(attrs):
    if attrs.get("cover") in ("grass", "meadow", "grassland"):
        return "grass"
    if attrs.get("trees") == "bamboo" or attrs.get("wood") == "bamboo":
        return "bamboo"
    leaf, cycle = attrs.get("leaf_type"), attrs.get("leaf_cycle")
    if "mixed" in (leaf, cycle, attrs.get("wood")):
        return "mixed"
    if cycle in ("evergreen", "deciduous") and leaf in ("needleleaved","broadleaved"):
        return cycle + ("_conifer" if leaf == "needleleaved" else "_broadleaf")
    return "unknown"


def _field_type(attrs):
    if attrs.get("land_type") in ("paddy", "upland", "orchard"):
        return attrs["land_type"]
    if attrs.get("cover") == "orchard":
        return "orchard"
    return "unknown"


def _lot_type(attrs):
    mapped = BUILDING.get(attrs.get("building"))
    code = USAGE.get(attrs.get("usage"))
    use = {hint for hint in (mapped, code) if hint}
    if attrs.get("amenity") == "parking":
        use.add("parking")
    if len(use) == 1:
        return {"home": "yard", "industrial": "industrial", "parking": "parking"}.get(use.pop())


def _meters(value, default):
    try:
        n = float(value)
        if 0 < n <= 100:
            return n
    except (ValueError, TypeError):
        pass
    return default


def build(result, grid):
    """Derive a preview while keeping every item attached to its original feature."""
    lon, lat = grid["origin_lon_lat"]
    mx, my = grid["meters_per_degree"]
    world = grid.get("world_key", "japan_horizon")
    features = result["features"]
    terrain = result.get("terrain") or {}

    def xy(p):
        return (p[0]-lon)*mx, (p[1]-lat)*my

    @lru_cache(maxsize=32768)
    def ground(x, y):
        return carriageways.ground(terrain, lon+x/mx, lat+y/my)

    # Match scene.js when the local sample is missing.
    bases = [f["attrs"]["z_min_m"] for f in features if f["kind"] == "building"
             and f.get("attrs", {}).get("z_min_m") is not None]
    bases = sorted(bases or [z for z in terrain.get("z_m", []) if z is not None] or [0])
    fallback = bases[len(bases)//2]
    box = xy(result["bbox"][:2]) + xy(result["bbox"][2:])
    objects, masks, roads, water = [], [], [], []
    lots, land, trees = defaultdict(set), [], []
    banks, levels = Counter(), {}
    seen, gaps = set(), set()

    def key(i):
        f = features[i]
        return f.get("world_id") or f["id"]

    def limit():
        if len(objects) < PREVIEW_LIMIT:
            return False
        issues = objects[-1].setdefault("issues", [])
        if "land_preview_limit" not in issues:
            issues.append("land_preview_limit")
        return True

    def emit(i, kind, shape, points, params, state, slot=None):
        if limit():
            return
        points = [(round(x, 3), round(y, 3)) for x,y in points]
        heights = [ground(x, y) for x,y in points]
        valid = [z for z in heights if z is not None]
        base = levels.get(i, fallback)
        xyz = [[x, y, z if z is not None else base]
               for (x,y), z in zip(points, heights)]
        gap = len(valid) < len(points)
        params = dict(params, ground="preview" if gap else "terrain")
        if shape == "polygon":
            params.update(slope_deg=None if gap else _slope(points, ground, terrain.get("spacing_m") or 4))
            xyz.append(xyz[0])
        if slot is None:
            slot = "/".join(f"{x/mx+lon:.9f},{y/my+lat:.9f}" for x,y in points)
        uid = sha256(f"{key(i)}|{kind}|{slot}".encode()).hexdigest()[:24]
        if uid in seen:
            return
        seen.add(uid)
        item = dict(id="land_"+uid, kind=kind, feature=i, shape=shape, points_m=xyz,
                    params=params, state=state)
        if gap and i not in gaps:
            gaps.add(i)
            item["issues"] = ["missing_terrain"]
        objects.append(item)

    def reserve(path, target):
        if path and _intersects(_bounds(path), box):
            target.append((_bounds(path), path))

    for i in sorted(range(len(features)), key=key):
        f = features[i]
        kind, attrs = f["kind"], f.get("attrs", {})
        if kind not in ("building","outline","street","railway","road","water","tree",
                        "field","vegetation","parcel","place"):
            continue
        paths = [[xy(p) for p in path] for path in f["paths"] if path]
        if not paths:
            continue
        if kind in ("building", "outline"):
            for pid in f.get("parcel_hints", []):
                lots[pid].add(_lot_type(attrs))
            for ring in paths:
                reserve(ring, masks)
        elif kind in ("street", "railway"):
            design = f.get("design", {})
            if design.get("structure") == "tunnel" or classify(attrs) == "tunnel":
                continue
            width = _meters(design.get("width_m", attrs.get("width")), 4)
            for path in paths:
                for a, b in zip(path, path[1:]):
                    reserve(_stroke(a, b, width/2), masks)
        elif kind == "road":
            for ring in paths:
                reserve(ring, roads)
        elif kind == "water":
            for path in paths:
                ring = _cut(path, box)
                if ring:
                    reserve(ring, masks)
                    water.append((i, ring))
                for a, b in _edges(path):
                    if a != b:
                        banks[tuple(sorted((a,b)))] += 1
        elif kind == "tree":
            if not attrs.get("possible_match"):
                trees.append((i, paths[0][0]))
        elif kind == "place":
            if (attrs.get("amenity") == "parking" and not f.get("within")
                    and attrs.get("level", "0") == "0" and attrs.get("location") != "underground"):
                x, y = paths[0][0]
                bay = [(x+dx,y+dy) for dx,dy in ((-1.25,-2.5),(1.25,-2.5),(1.25,2.5),(-1.25,2.5))]
                land.append((2, i, [bay]))
        else:
            land.append(({"field": 0, "vegetation": 1, "parcel": 3}[kind], i, paths))

    # Shared missing vertices need one proxy for the whole water body, independent
    # of triangle order or overhead decks. A low bank sample is a visual estimate.
    shores = defaultdict(list)
    for i, ring in water:
        for p in ring:
            z = ground(*p)
            if z is not None:
                shores[i].append(z)
    for i, samples in shores.items():
        levels[i] = sorted(samples)[len(samples)//10]
    for i, ring in water:
        attrs = features[i]["attrs"]
        kind = attrs.get("water") or attrs.get("waterway")
        if kind not in ("river", "canal", "lake", "sea", "irrigation"):
            name = attrs.get("name", "")
            kind = next((k for suffix,k in (("川","river"),("運河","canal"),("湖","lake"))
                         if name.endswith(suffix)), "unknown")
        emit(i, "water", "polygon", ring, dict(kind=kind, level="terrain_proxy"), "derived")
    for i in sorted({i for i,_ in water}, key=key):
        for path in features[i]["paths"]:
            for a, b in _edges([xy(p) for p in path]):
                if banks[tuple(sorted((a,b)))] != 1:
                    continue
                clip = _clip(a, b, box)
                if clip:
                    line = [(a[0]+(b[0]-a[0])*t, a[1]+(b[1]-a[1])*t) for t in clip]
                    if math.dist(*line) > .01:
                        emit(i, "shore", "line", line, dict(width_m=.45), "derived")

    def blocked(point, barriers):
        x, y = point
        return any(w <= x <= e and s <= y <= n and _inside(x,y,path)
                   for (w,s,e,n), path in barriers)

    for i, point in trees:
        if _intersects(box, point+point) and not blocked(point, masks):
            attrs = features[i]["attrs"]
            height = _meters(attrs.get("height_m", attrs.get("height")), None)
            crown = _meters(attrs.get("crown_diameter_m", attrs.get("diameter_crown")), None)
            params = dict(kind=_plant_type(attrs), height_m=height or 5.5,
                          crown_m=crown or round(min(7,.64*(height or 5.5)), 3),
                          height_default=height is None, crown_default=crown is None)
            emit(i, "tree", "point", [point], params, "reported", "survey")

    def order(item):
        priority, i, _ = item
        attrs = features[i]["attrs"]
        return (priority, _field_type(attrs) == "unknown", attrs.get("cover") == "park", key(i))

    for priority, i, paths in sorted(land, key=order):
        if limit():
            break
        attrs = features[i]["attrs"]
        if priority == 0:
            kind = "field"
            params = dict(kind=_field_type(attrs), crop=attrs.get("crop","unknown"), season="unknown")
        elif priority == 1:
            kind = "vegetation"
            params = dict(kind=_plant_type(attrs), cover=attrs.get("cover","unknown"))
        else:
            kind = "lot"
            hints = lots[key(i)]
            use = "parking" if priority == 2 else next(iter(hints)) if len(hints) == 1 else None
            if use is None:
                continue
            params = dict(kind=use, basis="parking_point" if priority == 2 else "building_hint")
        # PLATEAU road areas include planted verges. Keep mapped grass outside the
        # solved carriageway. Exclude complete road areas from every planting plan.
        avoid = masks if params["kind"] == "grass" else masks + roads
        pieces = list(_patches(paths, box, avoid))
        for piece in pieces:
            for ring in _tiles(*piece):
                if limit():
                    return objects
                emit(i, kind, "polygon", ring, params, "generated" if kind == "lot" else "derived")
        if kind == "field" and (params["kind"] in ("paddy","upland") or params["crop"] == "rice"):
            for line in _rows(pieces, lat*my):
                emit(i, "crop_row", "line", line,
                     dict(kind=params["kind"], width_m=.52, height_m=.16), "generated")
        cover = params.get("cover", params["kind"])
        if cover in ("forest", "wood", "garden", "park", "scrub", "heath", "orchard"):
            shrub = cover in ("scrub", "heath")
            step = 3 if shrub else 13 if cover in ("garden","park") else 7
            for slot, point, height in _slots(paths, box, step, world, key(i), lon, lat, mx, my):
                if limit():
                    return objects
                if blocked(point, avoid) or ground(*point) is None:
                    continue
                emit(i, "shrub" if shrub else "tree", "point", [point],
                     dict(kind=params["kind"] if kind == "vegetation" else "unknown",
                          height_m=height, crown_m=round(min(step*.75, height*(1.2 if shrub else .6)), 2)),
                     "generated", slot)
        for path in paths:
            reserve(path, masks)
    return objects


def _rows(pieces, north):
    # Leave an empty headland at each end of the crop row.
    lines = defaultdict(list)
    for a, b, l, r in pieces:
        for j in range(math.ceil((a+north)/2.5), math.ceil((b+north)/2.5)):
            y = 2.5*j - north
            lines[y].append((_x(l,y),_x(r,y)))
    for y, spans in sorted(lines.items()):
        for a, b in spans:
            if b-a < 3:
                continue
            count = math.ceil((b-a)/3)
            yield [(a+.5+(b-a-1)*j/count, y) for j in range(count+1)]


def _slots(paths, box, step, world, uid, lon, lat, mx, my):
    # Anchor a geographic grid once. Changing the selection cannot reseed a grove.
    w,s,e,n = _bounds([p for path in paths for p in path])
    # Use fixed angular spacing at the Tokyo reference scale throughout the region.
    dy = step/my
    dx = dy * (110950/90000)
    x0, x1 = math.floor((lon+max(box[0],w)/mx)/dx), math.ceil((lon+min(box[2],e)/mx)/dx)
    y0, y1 = math.floor((lat+max(box[1],s)/my)/dy), math.ceil((lat+min(box[3],n)/my)/dy)
    stride = max(1, math.ceil(math.sqrt(max(0, (x1-x0)*(y1-y0))/2400)))
    for j in range(y0 + (-y0)%stride, y1, stride):
        for i in range(x0 + (-x0)%stride, x1, stride):
            slot = f"plant_{i}_{j}"
            seed = f"jh.scene.v1|{world}|{uid}|0|placement/{slot}"
            u, v = sha256((seed+"/offset|position").encode()).digest()[:2]
            point = (((i+.25+u/510)*dx-lon)*mx, ((j+.25+v/510)*dy-lat)*my)
            if not _intersects(box, point+point) or sum(_inside(*point,p) for p in paths)%2 == 0:
                continue
            variants = (.55, .8, 1, 1.25) if step == 3 else (4.5, 5.5, 7, 8.5)
            winner = max(range(4), key=lambda k: sha256(f"{seed}/model|size_{k}".encode()).digest())
            yield slot, point, variants[winner]
