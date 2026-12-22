# SPDX-License-Identifier: GPL-3.0-only
"""Find plan intersections and sample independent CityGML faces at one XY."""

from collections import defaultdict
from math import cos, floor, hypot, radians

# Index cells are about 20 m across in Tokyo. Exact tests follow each lookup.
SCALE = 5000


def cells(points, box):
    x, y = zip(*(p[:2] for p in points))
    w, s, e, n = box
    for i in range(floor(max(w, min(x)) * SCALE), floor(min(e, max(x)) * SCALE) + 1):
        for j in range(floor(max(s, min(y)) * SCALE), floor(min(n, max(y)) * SCALE) + 1):
            yield i, j


def side(a, b, p):
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def intersect(a, b, c, d):
    """Interior intersections only. Endpoints can be ordinary network nodes."""
    u, v = side(a, b, c), side(a, b, d)
    if u * v >= 0 or side(c, d, a) * side(c, d, b) >= 0:
        return None
    t = u / (u - v)
    return c[0] + t * (d[0] - c[0]), c[1] + t * (d[1] - c[1])


def elevation(ring, xy):
    a, b, c = ring[:3]
    det = side(a, b, c)
    if not det:
        return None
    u, v = side(a, xy, c) / det, side(a, b, xy) / det
    if min(u, v, 1 - u - v) >= -1e-8:
        return round(a[2] * (1 - u - v) + b[2] * u + c[2] * v, 3)
    return None


def classify(attrs):
    for key, category in (("tunnel", "tunnel"), ("bridge", "elevated")):
        if attrs.get(key) not in (None, "no", "false", "0"):
            return category
    return "other"


def crossings(features, bbox):
    """Return feature indices and local evidence, never assign an OSM track to a deck."""
    lines, faces = defaultdict(list), defaultdict(list)
    w, s, e, n = bbox
    result = []

    mx = 111320 * cos(radians((s + n) / 2))

    def at(xy):
        x, y = xy
        levels = defaultdict(set)
        for index, role, ring in faces[floor(x * SCALE), floor(y * SCALE)]:
            z = elevation(ring, xy)
            if z is not None:
                levels[role].add((z, index))
        return {k: sorted(v) for k, v in levels.items()}

    def sample(xy, a, b, kind, axis=(1, 0)):
        x, y = xy
        if not (w <= x <= e and s <= y <= n):
            return
        # A straight transect along the intersecting segment. For a PLATEAU
        # face pair without a street centerline the transect runs west to east.
        dx, dy = axis[0] / mx, axis[1] / 110950
        trace = []
        for step in range(-40, 41):
            distance = step / 2
            u, v = x + dx * distance, y + dy * distance
            if w <= u <= e and s <= v <= n:
                trace.extend((distance, z, role) for role, hits in at((u, v)).items()
                             for z, _ in hits)
        result.append(dict(lon=x, lat=y, a=a, b=b, kind=kind, levels=at(xy),
                           axis=axis, trace=trace))

    for index, obj in enumerate(features):
        for role, rings in obj.get("surfaces", {}).items():
            for ring in rings:
                for cell in cells(ring, bbox):
                    faces[cell].append((index, "road" if obj["kind"] == "road" else role, ring))

    # Insert streets before tracks. Each pair is visited once, even across cells.
    for kind in ("street", "railway"):
        for index, obj in enumerate(features):
            if obj["kind"] != kind:
                continue
            for path in obj["paths"]:
                for a, b in zip(path, path[1:]):
                    seen = set()
                    line = (index, a, b)
                    for cell in cells([a, b], bbox):
                        if kind == "railway":
                            for previous in lines[cell]:
                                other, c, d = previous
                                if other == index or id(previous) in seen:
                                    continue
                                seen.add(id(previous))
                                point = intersect(a, b, c, d)
                                if point:
                                    category = ("tracks" if features[other]["kind"] == "railway"
                                                else classify(obj["attrs"]))
                                    dx = (d[0] - c[0]) * mx
                                    dy = (d[1] - c[1]) * 110950
                                    length = hypot(dx, dy)
                                    sample(point, index, other, category, (dx / length, dy / length))
                        lines[cell].append(line)

    # A road below an elevated footbridge can be sampled without any rail geometry.
    # Keep one reproducible example inside each overlapping bridge/road pair.
    found = set()
    for index, obj in enumerate(features):
        if obj["kind"] != "road":
            continue
        for ring in obj.get("surfaces", {}).get("deck", []):
            x, y = (sum(p[k] for p in ring[:3]) / 3 for k in range(2))
            if not (w <= x <= e and s <= y <= n):
                continue
            for bridge, role, face in faces[floor(x * SCALE), floor(y * SCALE)]:
                if role != "underside" or (bridge, index) in found:
                    continue
                z = elevation(face, (x, y))
                if z is not None and z > elevation(ring, (x, y)) + 0.1:
                    found.add((bridge, index))
                    sample((x, y), bridge, index, "span")
    return result
