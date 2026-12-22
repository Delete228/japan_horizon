# SPDX-License-Identifier: GPL-3.0-only
"""Select whole source objects and work across double-precision tangent frames."""

from collections import defaultdict
from functools import lru_cache
import heapq
import math
import sys

import roadgraph
from sections import side


_A = 6378137.0
_F = 1 / 298.257223563
_E2 = _F * (2 - _F)
_TRANSPORT = {"street", "railway"}
_APPROACH_M = 300.0


def _number(value):
    return type(value) in (float, int) and abs(value) <= sys.float_info.max


def _point(value, *, geographic=True, dimensions=(2, 3)):
    if (not isinstance(value, (list, tuple)) or len(value) not in dimensions
            or not all(_number(v) for v in value)):
        raise ValueError("Expected finite coordinates")
    if geographic and (abs(value[0]) > 180 or abs(value[1]) > 90):
        raise ValueError("Invalid longitude or latitude")
    return tuple(map(float, value))


def make_frame(origin_lon_lat_h):
    """h is WGS84 ellipsoid height. Never pass source elevations without conversion."""
    origin = _point(origin_lon_lat_h, dimensions=(3,))
    return dict(origin_lon_lat_h=list(origin), axes=["east", "north", "up"],
                horizontal="WGS84", vertical="ellipsoid", unit="m")


def _ecef(point):
    lon, lat, h = point
    x, y = math.radians(lon), math.radians(lat)
    n = _A / math.sqrt(1 - _E2 * math.sin(y)**2)
    r = (n + h) * math.cos(y)
    return r * math.cos(x), r * math.sin(x), (n * (1 - _E2) + h) * math.sin(y)


def _basis(frame):
    if not isinstance(frame, dict) or make_frame(frame.get("origin_lon_lat_h")) != frame:
        raise ValueError("Unsupported frame or datum")
    origin = frame["origin_lon_lat_h"]
    lon, lat = map(math.radians, origin[:2])
    s, c, u, v = math.sin(lon), math.cos(lon), math.sin(lat), math.cos(lat)
    return _ecef(origin), ((-s, c, 0.), (-c*u, -s*u, v), (c*v, s*v, u))


def _rotate(rows, vector):
    return [math.fsum(a*b for a, b in zip(row, vector)) for row in rows]


def to_local(frame, lon_lat_h):
    origin, rows = _basis(frame)
    xyz = _ecef(_point(lon_lat_h, dimensions=(3,)))
    return _rotate(rows, [x - y for x, y in zip(xyz, origin)])


def to_global(frame, enu):
    origin, rows = _basis(frame)
    delta = _rotate(zip(*rows), _point(enu, geographic=False, dimensions=(3,)))
    x, y, z = (a + b for a, b in zip(origin, delta))
    radius = math.hypot(x, y)
    lat = math.atan2(z, radius * (1 - _E2))
    for _ in range(8):
        n = _A / math.sqrt(1 - _E2 * math.sin(lat)**2)
        lat = math.atan2(z + n * _E2 * math.sin(lat), radius)
    height = radius * math.cos(lat) + z * math.sin(lat) - _A * math.sqrt(1 - _E2 * math.sin(lat)**2)
    return [math.degrees(math.atan2(y, x)), math.degrees(lat), height]


def transform(source_frame, target_frame, enu, *, vector=False):
    """Transform positions via ECEF. Directions and velocities only rotate."""
    source, src = _basis(source_frame)
    target, dst = _basis(target_frame)
    delta = _rotate(zip(*src), _point(enu, geographic=False, dimensions=(3,)))
    if not vector:
        delta = [x + (a - b) for x, a, b in zip(delta, source, target)]
    return _rotate(dst, delta)


def _edges(path):
    return zip(path, path[1:])


def _intersects(a, b, c, d):
    # Include shared endpoints and collinear overlaps.
    for k in (0, 1):
        if max(min(a[k], b[k]), min(c[k], d[k])) > min(max(a[k], b[k]), max(c[k], d[k])):
            return False
    return side(a, b, c)*side(a, b, d) <= 0 and side(c, d, a)*side(c, d, b) <= 0


def _inside(point, ring):
    x, y = point
    return sum((a[1] > y) != (b[1] > y) and x < a[0] + (b[0]-a[0])*(y-a[1])/(b[1]-a[1])
               for a, b in _edges(ring)) % 2


def _geometry(geo):
    if not isinstance(geo, dict) or geo.get("type") not in ("Polygon", "LineString") or "crs" in geo:
        raise ValueError("Expected a GeoJSON Polygon or LineString in longitude and latitude")
    polygon = geo["type"] == "Polygon"
    coords = geo.get("coordinates")
    paths = coords if polygon else [coords]
    if not isinstance(paths, (tuple, list)) or not paths:
        raise ValueError("Missing geometry")
    rings = []
    for path in paths:
        if not isinstance(path, (tuple, list)) or len(path) < (4 if polygon else 2):
            raise ValueError("Incomplete ring or route")
        ring = [_point(p)[:2] for p in path]
        if any(a == b or abs(a[0]-b[0]) > 180 for a, b in _edges(ring)):
            raise ValueError("Repeated vertex or antimeridian crossing")
        if polygon:
            if ring[0] != ring[-1] or math.fsum(side(ring[0], a, b) for a, b in _edges(ring)) == 0:
                raise ValueError("Expected a closed ring with area")
            edges = list(_edges(ring))
            for i, (a, b) in enumerate(edges):
                stop = len(edges) if i else len(edges) - 1  # Closing edge touches the first vertex.
                if any(_intersects(a, b, c, d) for c, d in edges[i+2:stop]):
                    raise ValueError("Self-intersecting ring")
            if rings and (not _inside(ring[0], rings[0])
                          or any(_intersects(a, b, c, d) for prior in rings for c, d in _edges(prior)
                                 for a, b in edges)
                          or any(_inside(ring[0], hole) or _inside(hole[0], ring) for hole in rings[1:])):
                raise ValueError("Invalid polygon hole")
        rings.append(ring)
    return polygon, rings


@lru_cache(maxsize=8192)
def _scale(lat):
    # Local ellipsoid derivatives in m/degree for short distances to GeoJSON edges.
    phi = math.radians(lat)
    w = math.sqrt(1 - _E2 * math.sin(phi)**2)
    return math.radians(_A * math.cos(phi) / w), math.radians(_A * (1 - _E2) / w**3)


def _gap(p, a, b):
    mx, my = _scale(p[1])
    u, v = (p[0]-a[0])*mx, (p[1]-a[1])*my
    dx, dy = (b[0]-a[0])*mx, (b[1]-a[1])*my
    t = min(1., max(0., (u*dx + v*dy)/(dx*dx + dy*dy))) if dx or dy else 0.
    return math.hypot(u - t*dx, v - t*dy)


class _Area:
    def __init__(self, geometry):
        self.polygon, self.paths = _geometry(geometry)
        self.edges = [edge for path in self.paths for edge in _edges(path)]
        x, y = zip(*self.paths[0])
        self.frame = make_frame([(min(x)+max(x))/2, (min(y)+max(y))/2, 0.])

    def distance(self, path, filled=False):
        """Minimum plan distance, including containment in either direction."""
        if self.polygon and sum(_inside(path[0], ring) for ring in self.paths) % 2:
            return 0.
        if filled and path[0] == path[-1] and _inside(self.paths[0][0], path):
            return 0.
        if any(_intersects(a, b, c, d) for a, b in _edges(path) for c, d in self.edges):
            return 0.
        gap = min(_gap(p, c, d) for p in path for c, d in self.edges)
        if len(path) > 1:
            gap = min(gap, min(_gap(p, a, b) for ring in self.paths for p in ring for a, b in _edges(path)))
        return gap


def _approaches(area, ways, margin, selected):
    """Walk out of the margin only along verified source nodes, never through an XY crossing."""
    links, visits = defaultdict(list), defaultdict(list)
    issues, anchors, expanded = set(), set(), set()
    costs, pending = {}, []

    def schedule(key, distance):
        if distance < costs.get(key, math.inf):
            costs[key] = distance
            heapq.heappush(pending, (distance, key))

    for feature, path in ways:
        owner, kind = feature["world_id"], feature["kind"]
        refs = feature.get("node_ids")
        if refs is None:
            if owner in selected:
                issues.add((owner, "unverified", None))
            continue
        if (not isinstance(refs, (tuple, list)) or len(refs) != len(path)
                or any(r is not None and (type(r) is not int or r <= 0) for r in refs)):
            raise ValueError("Invalid node references")
        heights = {roadgraph._xy(p): p[2] for p in feature.get("profile", [])
                   if len(p) >= 3 and _number(p[2])}
        for i, (point, ref) in enumerate(zip(path, refs)):
            if ref is not None:
                xy = roadgraph._xy(point)
                visits[kind, ref].append((xy, heights.get(xy), feature.get("attrs", {}), 0 < i < len(path)-1))
        for i, (a, b) in enumerate(_edges(path)):
            u, v = refs[i:i+2]
            near = owner in selected and area.distance([a, b]) <= margin
            for point, other, ref, neighbor in ((a, b, u, v), (b, a, v, u)):
                if ref is None:
                    if near:
                        issues.add((owner, "unverified", None))
                    continue
                key = kind, ref
                links[key].append((owner, neighbor, _gap(point, other, other)))
                if near:
                    distance = area.distance([point]) - margin
                    if distance > 0:
                        schedule(key, distance)
                    else:
                        schedule(key, 0.)

    while pending:
        cost, key = heapq.heappop(pending)
        if costs[key] != cost:
            continue
        kind, ref = key
        rows = visits[key]
        heights = [z for _, z, _, _ in rows if z is not None]
        through = [attrs for _, _, attrs, interior in rows if interior]
        fault = None
        if cost > _APPROACH_M:
            fault = "limit"
        elif (len({xy for xy, *_ in rows}) > 1
              or heights and max(heights)-min(heights) > roadgraph.GRADE_LIMIT_M
              or any(roadgraph._order(a, b) for i, a in enumerate(through) for b in through[:i])):
            fault = "conflict"
        elif cost == 0.:
            # Everything incident on a verified interior node is already in the margin.
            continue
        elif len(links[key]) <= 2 and heights:
            anchors.add(key)
            continue
        elif len(links[key]) == 1:
            fault = "open_end"
        for owner, other, length in links[key]:
            if fault:
                if owner in selected or owner in expanded:
                    issues.add((owner, fault, ref))
                continue
            if owner not in selected:
                expanded.add(owner)
            if other is None:
                issues.add((owner, "unverified", None))
            else:
                schedule((kind, other), cost + length)

    return dict(expanded=sorted(expanded), approach_limit_m=_APPROACH_M,
                anchors=[dict(kind=k, node_id=r) for k, r in sorted(anchors)],
                unresolved=[dict(world_id=w, reason=c, node_id=r) for w, c, r in sorted(issues)])


def select(features, geometry, margin_m=200):
    """Return complete source IDs in a closed area or along a route and its read-only context."""
    if not _number(margin_m) or margin_m < 0:
        raise ValueError("Expected a nonnegative margin in meters")
    area = _Area(geometry)
    core, nearby, seen = set(), set(), set()
    ways = []
    for feature in features:
        if not isinstance(feature, dict) or not isinstance(feature.get("kind"), str):
            raise ValueError("Missing feature kind")
        owner, kind = feature.get("world_id"), feature["kind"]
        if not isinstance(owner, str) or not owner.strip() or owner in seen:
            raise ValueError("Expected unique world IDs")
        seen.add(owner)
        paths = feature.get("paths")
        if (not isinstance(paths, (list, tuple)) or not paths
                or any(not isinstance(path, (list, tuple)) or not path for path in paths)):
            raise ValueError("Missing feature geometry")
        if kind in _TRANSPORT and (len(paths) != 1 or len(paths[0]) < 2):
            raise ValueError("Expected a single complete way")
        paths = [[_point(p)[:2] for p in path] for path in paths]
        distance = min(area.distance(path, kind not in _TRANSPORT and kind != "corridor")
                       for path in paths)
        if distance <= 1e-7:
            core.add(owner)
        elif distance <= margin_m:
            nearby.add(owner)
        if kind in _TRANSPORT:
            ways.append((feature, paths[0]))
    work = _approaches(area, ways, margin_m, core | nearby)
    return dict(core=sorted(core), context=sorted(nearby.union(work["expanded"])),
                frame=area.frame, margin_m=margin_m, **work)
