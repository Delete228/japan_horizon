"""Shared transport geometry. All points are grid east, north, up in meters.

SPDX-License-Identifier: GPL-3.0-only
"""

from bisect import bisect_right
from itertools import combinations, pairwise
from math import atan2, copysign, cos, degrees, floor, hypot, radians, sin

from records import EPS, edges, on, planar, require, turn

FINISH = {
    "asphalt": "ASPHALT",
    "concrete": "CONCRETE",
    "paving": "SIDEWALK",
    "gravel": "GRAVEL",
    "dirt": "GRAVEL",
    "paved": "ASPHALT",
    "unpaved": "GRAVEL",
    "unknown": "CONCRETE",
}


def mm(value):
    return copysign(floor(abs(value) * 1000 + 0.5) / 1000, value) if abs(value) >= 0.0005 else 0.0


def local(origin, point):
    return (point[0] - origin[0], point[2] - origin[2], origin[1] - point[1])


def lerp(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def cut(poly, signed):
    """Clip a convex polygon against one closed half-space."""
    result = []
    if not poly:
        return result
    a = poly[-1]
    left = signed(a)
    for b in poly:
        right = signed(b)
        if (left < -EPS) != (right < -EPS):
            result.append(lerp(a, b, left / (left - right)))
        if right >= -EPS:
            result.append(tuple(b))
        a, left = b, right
    return result


def clip(poly, ring):
    for a, b in edges(ring):
        poly = cut(poly, lambda p, a=a, b=b: turn(a, b, p))
        if len(poly) < 3:
            return []
    return poly


def area(poly):
    return sum(turn(poly[0], a, b) for a, b in pairwise(poly[1:])) / 2


def height(triangle, e, n):
    a, b, c = triangle
    p = e, n
    det = turn(a, b, c)
    u = turn(p, b, c) / det
    v = turn(p, c, a) / det
    w = 1 - u - v
    return None if min(u, v, w) < -EPS else u * a[2] + v * b[2] + w * c[2]


def _plane(volume, top):
    key = "upper_m" if top else "lower_m"
    if not top and "floor_m" in volume:
        x, y = volume["floor_m"]
        values = x, y, y, x
    elif key in volume:
        values = volume[key]
    else:
        z = volume["top_m" if top else "bottom_m"]
        return lambda p: z
    a, b, c = volume["outer_m"][:3]
    u, v, w = values[:3]
    d = turn(a, b, c)
    return lambda p: u + (v - u) * turn(a, p, c) / d + (w - u) * turn(a, b, p) / d


def intersects(a, b):
    """A sloping chord prism or triangular slab can cut a concave, holed footprint."""
    if a["bottom_m"] >= b["top_m"] - EPS or b["bottom_m"] >= a["top_m"] - EPS:
        return False
    for i in (0, 1):
        ax = [p[i] for p in a["outer_m"]]
        bx = [p[i] for p in b["outer_m"]]
        if max(ax) <= min(bx) + EPS or max(bx) <= min(ax) + EPS:
            return False
    sloped = {"lower_m", "upper_m", "floor_m"}
    if not sloped.intersection(a):
        if not sloped.intersection(b):
            return planar(a, b)
        a, b = b, a
    poly = a["outer_m"]
    for high, low in ((a, b), (b, a)):
        above, below = _plane(high, True), _plane(low, False)
        delta = lambda p, above=above, below=below: above(p) - below(p)
        if not any(delta(p) > EPS for p in poly):
            return False
        poly = cut(poly, delta)
    return abs(area(poly)) > EPS and planar({"outer_m": poly}, b)


def check_patch(patch):
    points = patch["vertices_m"]
    path = patch["id"] + ".triangles"
    require(len({tuple(v[:2]) for v in points}) == len(points), path, "duplicate plan vertex")
    triangles = []
    used = set()
    for indices in patch["triangles"]:
        tri = [points[i] for i in indices]
        require(turn(*tri) > EPS, path, "expected a counterclockwise triangle")
        require(
            all(abs(area(clip(tri, t))) <= EPS for t in triangles), path, "overlapping triangles"
        )
        triangles.append(tri)
        used.update(indices)
    require(len(used) == len(points), path, "unused vertex")
    for tri in triangles:
        for a, b in edges(tri):
            require(
                not any(p != a and p != b and on(a[:2], b[:2], p[:2]) for p in points),
                path,
                "crack at a partial edge",
            )
    return triangles


class Run:
    """One solved alignment, including shared port cuts and physical triangles."""

    def __init__(self, record, ports, lanes=1):
        self.id = record["id"]
        self.start = ports[record["start"]]
        self.end = ports[record["end"]]
        self.network = self.start["network"]
        self.lanes = lanes
        path = self.id + ".via"

        def sample(p):
            return [*p["at_m"], p["width_m"], p["crossfall"]]

        self.samples = [sample(self.start), *record["via"], sample(self.end)]
        self.directions = []
        self.stations = [0.0]
        total = 0.0
        grades = []
        for a, b in pairwise(self.samples):
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = hypot(dx, dy)
            require(length > EPS, path, "coincident plan samples")
            self.directions.append((dx / length, dy / length))
            grades.append((b[2] - a[2]) / length)
            total += length
            require(mm(total) > self.stations[-1], path, "collapsed run segment")
            self.stations.append(mm(total))
        self.length = self.stations[-1]
        self.tangents = []
        for i, p in ((0, self.start), (-1, self.end)):
            direction = degrees(atan2(*self.directions[i]))
            delta = (direction - p["heading_deg"] + 180) % 360 - 180
            require(
                abs(delta) <= 0.0005000001, p["id"] + ".heading_deg", "disagrees with " + self.id
            )
            require(
                abs(grades[i] - p["grade"]) <= 0.000000500001,
                p["id"] + ".grade",
                "disagrees with " + self.id,
            )
            angle = radians(p["heading_deg"])
            self.tangents.append((sin(angle), cos(angle)))
        for i, (a, b) in enumerate(pairwise(self.directions)):
            e, n = a[0] + b[0], a[1] + b[1]
            norm = hypot(e, n)
            require(norm > EPS, path, "reversal")
            self.tangents.insert(i + 1, (e / norm, n / norm))

        self.sections = []
        fractions = sorted({i / lanes - 0.5 for i in range(lanes + 1)} | {0.0})
        for s in self.stations:
            self.sections.append([self.point(s, self.width(s) * t) for t in fractions])
        self.triangles = []
        strips = []
        for row, next_row in pairwise(self.sections):
            for (a, b), (c, d) in zip(pairwise(row), pairwise(next_row)):
                for tri in ([a, b, d], [a, d, c]):
                    require(turn(*tri) > EPS, path, "folded strip or collapsed lane")
                    self.triangles.append(tri)
            strips.append([row[0], row[-1], next_row[-1], next_row[0]])
        for a, b in combinations(strips, 2):
            require(abs(area(clip(a, b))) <= EPS, path, "self-overlapping strip")

    def _index(self, s):
        require(-EPS <= s <= self.length + EPS, self.id + ".s_m", "station outside run")
        return min(len(self.stations) - 2, max(0, bisect_right(self.stations, s) - 1))

    def _sample(self, s):
        i = self._index(s)
        t = (s - self.stations[i]) / (self.stations[i + 1] - self.stations[i])
        return lerp(self.samples[i], self.samples[i + 1], t)

    def tangent(self, s):
        i = self._index(s)
        if abs(s - self.length) < EPS:
            return self.tangents[-1]
        return self.tangents[i] if abs(s - self.stations[i]) < EPS else self.directions[i]

    def width(self, s):
        return self._sample(s)[3]

    def point(self, s, t=0.0):
        x, y, z, _, fall = self._sample(s)
        e, n = self.tangent(s)
        return mm(x + t * n), mm(y - t * e), mm(z + t * fall)

    def height(self, e, n):
        for tri in self.triangles:
            z = height(tri, e, n)
            if z is not None:
                return z
        raise ValueError(f"{self.id}.surface: point outside strip")

    def ribbon(self, left, right):
        return [(self.point(s, left), self.point(s, right)) for s in self.stations]


def surface(mesh, origin, triangles, material, tint="#FFFFFF"):
    for tri in triangles:
        mesh.tri(
            *(local(origin, p) for p in tri), material, tint, [(v[0] / 3, v[1] / 3) for v in tri]
        )


def extrude(result, top, base, material, tint, kind, lid=True):
    """Draw a triangular slab, reusing both planes for protected-volume checks."""
    origin = result["origin_m"]
    lower = [p[2] for p in base]
    upper = [p[2] for p in top]
    result["obstacles"].append(
        {
            "kind": kind,
            "outer_m": [p[:2] for p in top],
            "bottom_m": min(lower),
            "top_m": max(upper),
            "lower_m": lower,
            "upper_m": upper,
        }
    )
    for mesh in result["geometry"].values():
        surface(mesh, origin, [top, base[::-1]] if lid else [base[::-1]], material, tint)
    # Suppress interior faces along shared lane boundaries and diagonal splits.
    sides = result.setdefault("_sides", {})
    for (a, b), (c, d) in zip(edges(top), edges(base)):
        side = (a, c, d, b)
        key = frozenset(side)
        if key in sides:
            del sides[key]
        else:
            sides[key] = (side, material, tint)


def close_sides(result):
    for side, material, tint in result.pop("_sides", {}).values():
        for mesh in result["geometry"].values():
            mesh.quad(*(local(result["origin_m"], p) for p in side), material, tint)
