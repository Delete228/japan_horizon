# SPDX-License-Identifier: GPL-3.0-only
"""Conservative plan checks for draft site and street geometry. No changes to surveyed objects."""

from collections import Counter, defaultdict
from math import cos, dist, floor, radians, sin

from registry import contains
from sections import intersect, side


def cells(path, radius=0):
    for axis in (0, 1):
        values = [point[axis] for point in path]
        # The viewer accepts at most 1 km. Clamp distant geometry to sentinel buckets.
        lower, upper = floor((min(values)-radius)/16), floor((max(values)+radius)/16)
        yield range(max(-48, min(lower, 48)), max(-48, min(upper, 48))+1)


class Index:
    def __init__(self):
        self.buckets = defaultdict(list)

    def add(self, path, data, radius=0):
        xs, ys = cells(path, radius)
        item = (path, data)
        for x in xs:
            for y in ys:
                self.buckets[x, y].append(item)

    def near(self, path, radius=0):
        xs, ys = cells(path, radius)
        seen = set()
        for x in xs:
            for y in ys:
                for item in self.buckets.get((x, y), ()):
                    if id(item) not in seen:
                        seen.add(id(item))
                        yield item


def distance(p, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    t = min(1, max(0, ((p[0]-a[0])*dx+(p[1]-a[1])*dy) / (dx*dx+dy*dy or 1)))
    return dist(p[:2], (a[0]+dx*t, a[1]+dy*t))


def _edges(rings):
    return [(a, b) for ring in rings for a, b in zip(ring, ring[1:])]


def _spans(edges, y):
    xs = sorted(a[0]+(y-a[1])*(b[0]-a[0])/(b[1]-a[1]) for a, b in edges
                if (a[1] > y) != (b[1] > y))
    return list(zip(xs[::2], xs[1::2]))


def planar(first, second, inside=False):
    """Compare closed rings, using Building Studio's records.planar strip test.

    Include every boundary crossing so that interval order is constant in each
    open strip. Even-odd pairing leaves courtyards empty. A shared wall is legal.
    """
    a, b = _edges(first), _edges(second)
    heights = {p[1] for p, _ in a + b}
    for u, v in a:
        for w, z in b:
            cross = intersect(u, v, w, z)
            if cross:
                if not inside:
                    return True
                heights.add(cross[1])
    heights = sorted(heights)
    for lo, hi in zip(heights, heights[1:]):
        if hi-lo < 1e-8:
            continue
        mid = (lo+hi)/2
        spans = _spans(b, mid)
        for left, right in _spans(a, mid):
            if inside:
                if not any(left >= start-1e-8 and right <= end+1e-8 for start, end in spans):
                    return False
            elif any(min(right, end)-max(left, start) > 1e-8 for start, end in spans):
                return True
    return inside


def hits(a, b, ring, holes=()):
    """Test the solid interior, including lines entering exactly at a corner."""
    edges = _edges([ring, *holes])

    def inside(p):
        return (contains(ring, *p[:2]) and not any(contains(h, *p[:2]) for h in holes)
                and all(distance(p, u, v) > 1e-8 for u, v in edges))

    if inside(a) or inside(b):
        return True
    cuts = [a, b]
    for c, d in edges:
        if intersect(a, b, c, d):
            return True
        if not side(a, b, c) and distance(c, a, b) < 1e-8:
            cuts.append(c)
    cuts.sort(key=lambda p: dist(a[:2], p[:2]))
    return any(inside([(x+y)/2 for x, y in zip(u, v)]) for u, v in zip(cuts, cuts[1:]))


def footprint(record, ring=None):
    x, y, _ = record["anchor_m"]
    angle = radians(record["yaw_deg"])
    c, s = cos(angle), sin(angle)
    if ring is None:
        ring = record["parts"][0]["outer_m"]
    points = [[x+c*u+s*v, y-s*u+c*v] for u, v in ring]
    return points + points[:1]


def flag(row, issue):
    if issue not in row["issues"]:
        row["issues"].append(issue)


def resolve(result, grid, buildings, items):
    """Prioritize the source and access lines over generated decorations."""
    x0, y0 = grid["origin_lon_lat"]
    mx, my = grid["meters_per_degree"]

    def xy(lon, lat):
        return [(lon-x0)*mx, (lat-y0)*my]

    sites, approaches, obstacles, water, decks = (Index() for _ in range(5))
    for row in buildings:
        if not row["record"]:
            continue
        record = row["record"]
        part = record["parts"][0]
        ring = footprint(record)
        holes = [footprint(record, h) for h in part["holes_m"]]
        low = record["anchor_m"][2]+part.get("base_m", 0)
        high = low+part["height_m"]
        bounds = [(min(axis), max(axis)) for axis in zip(*ring)] + [(low, high)]
        for other, (neighbor, voids, box) in sites.near(ring):
            if (all(max(a, c) < min(b, d)-1e-8 for (a, b), (c, d) in zip(bounds, box))
                    and planar([ring, *holes], [other, *voids])):
                flag(row, "building_overlap")
                flag(neighbor, "building_overlap")
        sites.add(ring, (row, holes, bounds))
    for item in items:
        if item["kind"] == "water" and item["shape"] == "polygon":
            water.add(item["points_m"], item)
    for run in result.get("reconstruction", {}).get("runs", []):
        for lon, lat, _, _, radius in run.get("piers", []):
            obstacles.add([xy(lon, lat)], ("rail_support", radius), radius)
        half = run["width_m"]/2
        for a, b in zip(run["path"], run["path"][1:]):
            if a[2] is not None and b[2] is not None:
                decks.add([xy(*a[:2]), xy(*b[:2])],
                          (half, min(a[2], b[2])-run["depth_m"], max(a[2], b[2])), half)
    for f in result["features"]:
        design = f.get("design", {})
        if design.get("structure") != "ground":
            continue
        for path in f["paths"]:
            points = [xy(*p[:2]) for p in path]
            for a, b in zip(points, points[1:]):
                for poly, (row, holes, _) in sites.near([a, b]):
                    if hits(a, b, poly, holes):
                        flag(row, "road_axis_in_footprint")
    for row in buildings:
        approach = row.get("approach")
        if not approach:
            continue
        a, b = approach["entrance_m"][:2], approach["road_m"][:2]
        path = [a, b]
        if any(neighbor is not row and hits(a, b, ring, holes)
               for ring, (neighbor, holes, _) in sites.near(path)):
            flag(row, "approach_crosses_building")
        if any(hits(a, b, ring) for ring, _ in water.near(path)):
            flag(row, "approach_crosses_water")
        if any(distance(p[0], a, b) < r+.6 for p, (_, r) in obstacles.near(path, .6)):
            flag(row, "approach_crosses_support")
        approaches.add(path, row, .75)
    for node in result.get("graph", {}).get("nodes", []):
        if node["degree"] >= 3:
            obstacles.add([xy(node["lon"], node["lat"])], ("junction_visibility", 4), 4)

    def conflict(o, point, radius):
        if any(distance(point, a, b) < radius+.75 for (a, b), _ in approaches.near([point], radius)):
            return "entrance_access"
        for p, (reason, other) in obstacles.near([point], radius):
            if dist(p[0][:2], point[:2]) < radius + other:
                return reason
        for (a, b), (half, low, high) in decks.near([point], radius):
            if (distance(point, a, b) < half+radius and point[2] < high
                    and point[2]+o["params"].get("height_m", 0) >= low):
                return "rail_clearance"
        return None

    rejected, reasons = set(), Counter()

    def reject(item, reason):
        rejected.add(item["id"])
        reasons[reason] += 1

    points = [o for o in items if o["shape"] == "point"]
    for o in sorted(points, key=lambda o: (o["state"] == "generated", o["kind"] in ("tree", "shrub"), o["id"])):
        p = o["points_m"][0]
        radius = max(.22, o["params"].get("width_m", .6)/2)
        reason = conflict(o, p, radius)
        if reason:
            reject(o, reason)
        else:
            obstacles.add([p], ("prop_spacing", radius), radius)
    for o in items:
        if o["kind"] == "wire" and rejected.intersection(o["params"]["poles"]):
            reject(o, "missing_pole")
        if o["kind"] in ("curb", "guardrail"):
            path = o["points_m"]
            for (a, b), row in approaches.near(path):
                if any(intersect(a, b, c, d) for c, d in zip(path, path[1:])):
                    if o["kind"] == "guardrail" and o["state"] != "generated":
                        flag(row, "approach_crosses_guardrail")
                    else:
                        reject(o, "entrance_gap")
                        break
    return [item for item in items if item["id"] not in rejected], dict(sorted(reasons.items()))
