# SPDX-License-Identifier: GPL-3.0-only
"""Propose rail structure geometry for local review from screened airborne bands."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import math

from carriageways import ground as terrain_z
from sections import classify


# Preview dimensions only. The raw profiles and their gaps stay unchanged.
SINGLE_WIDTH_M = 3.4
DEPTH_M = 1.2
RADIUS_M = 0.65
MARGIN_M = 1.0
GRID_M = 20


def _length(a, b):
    return math.hypot(a[0]-b[0], a[1]-b[1])


def _interpolate(a, b, t):
    return tuple(x + t*(y-x) for x, y in zip(a, b))


def _at(path, distance):
    for a, b in zip(path, path[1:]):
        length = _length(a, b)
        if length and distance <= length:
            return _interpolate(a, b, distance / length)
        distance -= length
    return path[-1]


def _line_key(f):
    attrs = f["attrs"]
    return (attrs.get("name") or attrs.get("name:en"), attrs.get("operator"),
            attrs.get("railway"), attrs.get("gauge"), attrs.get("layer"))


@dataclass
class Run:
    members: list
    path: list
    observations: set
    tracks: int = 1
    width: float = SINGLE_WIDTH_M

    @property
    def length(self):
        return sum(_length(a, b) for a, b in zip(self.path, self.path[1:]))


def _runs(index, feature, local):
    """Respect all nulls, skipped samples and implausible steps even in saved selections."""
    attrs = feature["attrs"]
    if (feature["kind"] != "railway" or classify(attrs) != "elevated" or
            attrs.get("service") in ("yard", "siding", "spur") or
            attrs.get("covered") not in (None, "no", "false", "0") or
            feature.get("evidence", {}).get("method") != "lidar-band"):
        return
    run = Run([index], [], set())
    for lon, lat, z, _ in feature["profile"]:
        valid = z is not None and math.isfinite(z)
        point = (*local(lon, lat), z)
        if run.path:
            last = run.path[-1]
            step = _length(last, point)
            if (not valid or step > 3.01 or abs(last[2]-z) > .201 + .06*step):
                if len(run.path) > 1:
                    yield run
                run = Run([index], [], set())
            elif step < .001:
                continue
        if valid:
            run.path.append(point)
            run.observations.add((index, lon, lat))
    if len(run.path) > 1:
        yield run


def _join(runs, features, local):
    """Join unbranched same-line source endpoints, never clipped ends or interior breaks."""
    ends = Counter()
    for f in features:
        if f["kind"] == "railway":
            for p in f["paths"]:
                ends.update((local(*p[0]), local(*p[-1])))
    while runs:
        first = runs.pop()
        key = _line_key(features[first.members[0]])
        while key[0] and key[-1] is not None:
            found = False
            for i, other in enumerate(runs):
                if set(first.members) & set(other.members) or _line_key(features[other.members[0]]) != key:
                    continue
                for a, b in ((-1, 0), (0, 0), (-1, -1), (0, -1)):
                    pa, pb = first.path[a], other.path[b]
                    if (pa[:2] != pb[:2] or ends[pa[:2]] != 2 or abs(pa[2]-pb[2]) > .2):
                        continue
                    left = first.path if a == -1 else first.path[::-1]
                    right = other.path if b == 0 else other.path[::-1]
                    u, v = left[-2], right[1]
                    dot = sum((pa[k]-u[k])*(v[k]-pb[k]) for k in (0, 1))
                    if dot < .966 * _length(u, pa) * _length(pb, v):
                        continue
                    first.path = left[:-1] + [_interpolate(pa, pb, .5)] + right[1:]
                    first.members.extend(other.members)
                    first.observations.update(other.observations)
                    runs.pop(i)
                    found = True
                    break
                if found:
                    break
            if not found:
                break
        yield first


def _pair(first, second):
    """Collapse coincident alignments or combine consistent pairs ending at similar stations."""
    a, b = first.path, second.path
    if _length(a[0], b[-1]) < _length(a[0], b[0]):
        b = b[::-1]
    if max(_length(a[0], b[0]), _length(a[-1], b[-1])) > 5.6:
        return
    la, lb = first.length, second.length
    if min(la, lb) < 4 or abs(la-lb) > 2:
        return
    count = math.ceil(max(la, lb) / 2)
    center, offsets = [], []
    for i in range(count+1):
        p, q = _at(a, la*i/count), _at(b, lb*i/count)
        if abs(p[2]-q[2]) > .25:
            return
        # Keep facing and transverse separation on the same side over the entire run.
        if i:
            dx, dy = p[0]-prev[0], p[1]-prev[1]
            ex, ey = q[0]-p[0], q[1]-p[1]
            norm = math.hypot(dx, dy)
            if norm < .001 or abs(dx*ex + dy*ey) > 1.1*norm:
                return
            if i == 1:
                u, v = b[0][0]-a[0][0], b[0][1]-a[0][1]
                if abs(dx*u + dy*v) > 1.1*norm:
                    return
                offsets.append((dx*v - dy*u) / norm)
            offsets.append((dx*ey - dy*ex) / norm)
        prev = p
        center.append(_interpolate(p, q, .5))
    if max(offsets)-min(offsets) > .6:
        return
    separation = max(map(abs, offsets))
    if separation <= .2:
        # Different start locations can be adjacent short sections, not duplicates.
        if _length(a[0], b[0]) > .2 or _length(a[-1], b[-1]) > .2:
            return
        tracks, separation = 1, 0
    elif 3.2 <= min(map(abs, offsets)) and separation <= 5.5:
        tracks = 2
    else:
        return
    return Run(first.members+second.members, center, first.observations | second.observations,
               tracks, SINGLE_WIDTH_M+separation)


def _group(runs, features):
    while runs:
        first = runs.pop()
        key = _line_key(features[first.members[0]])
        paired = None
        if key[0] and key[-1] is not None:
            for i, second in enumerate(runs):
                if set(first.members) & set(second.members) or _line_key(features[second.members[0]]) != key:
                    continue
                paired = _pair(first, second)
                if paired:
                    runs.pop(i)
                    break
        yield paired or first


def _hits(x, y, path, radius, polygon):
    if len(path) == 1:
        return _length((x, y), path[0]) <= radius
    inside = False
    for (a, b), (c, d) in zip(path, path[1:]):
        dx, dy = c-a, d-b
        t = min(1., max(0., ((x-a)*dx + (y-b)*dy)/(dx*dx + dy*dy or 1)))
        if math.hypot(a + t*dx - x, b + t*dy - y) <= radius:
            return True
        if polygon and (b > y) != (d > y) and x < a + (y-b)*dx/dy:
            inside = not inside
    return inside


class Obstacles:
    """Index complete buffered edges and polygon interiors, independently of display layers."""

    def __init__(self, features, local, rx, ry):
        self.cells = defaultdict(list)
        self.extent = rx, ry
        for index, f in sorted(enumerate(features), key=lambda row: row[1]["id"]):
            kind = f["kind"]
            if kind not in ("road", "building", "outline", "water", "bridge", "street", "railway", "furniture"):
                continue
            radius = RADIUS_M + MARGIN_M
            if kind == "street":
                radius += f["design"]["width_m"]/2
            elif kind == "railway":
                radius += SINGLE_WIDTH_M/2
            for line in f["paths"]:
                path = [local(*p) for p in line]
                x, y = zip(*path)
                for i in self._cells(x, radius, rx):
                    for j in self._cells(y, radius, ry):
                        self.cells[i, j].append((index, kind, path, radius))

    @staticmethod
    def _cells(values, radius, limit):
        return range(math.floor(max(-limit, min(values)-radius)/GRID_M),
                     math.floor(min(limit, max(values)+radius)/GRID_M)+1)

    def rejection(self, x, y, run):
        if any(abs(pos) + RADIUS_M + MARGIN_M > limit for pos, limit in zip((x, y), self.extent)):
            return "selection boundary"
        for index, kind, path, radius in self.cells[math.floor(x/GRID_M), math.floor(y/GRID_M)]:
            if index in run.members:
                continue
            if _hits(x, y, path, radius, kind not in ("street", "railway")):
                return kind


def _propose(run, obstacles, used, terrain, geo):
    """Seek isolated sites under the center of each slab. Leave blocked sites vacant."""
    blocked = Counter()
    piers = []
    length = run.length
    if length < 8:
        return piers, {"short span": 1}
    count = max(2, math.ceil(length/22)+1)
    for i in range(count):
        target = 2 + (length-4)*i/(count-1)
        for delta in (0, -1, 1, -2, 2, -3, 3, -4, 4, -5, 5):
            along = target + delta
            if not 2 <= along <= length-2:
                continue
            x, y, z = _at(run.path, along)
            reason = obstacles.rejection(x, y, run)
            if reason:
                blocked[reason] += 1
                continue
            if any(math.hypot(x-u, y-v) < 5 for u, v in used):
                blocked["neighboring pier"] += 1
                continue
            lon, lat = geo(x, y)
            ground = terrain_z(terrain, lon, lat)
            if ground is None or z-DEPTH_M-ground < 2:
                blocked["unknown ground" if ground is None else "near ground"] += 1
                continue
            piers.append([lon, lat, round(ground, 3), round(z-DEPTH_M, 3), RADIUS_M])
            used.append((x, y))
            break
    return piers, dict(blocked)


def build(features, crossings, terrain, bbox):
    """Create a review-only preview. Add a link for each elevated street candidate."""
    w, s, e, n = bbox
    lon, lat = (w+e)/2, (s+n)/2
    mx, my = 111320*math.cos(math.radians(lat)), 110950

    def local(x, y):
        return (x-lon)*mx, (y-lat)*my

    def geo(x, y):
        return lon+x/mx, lat+y/my

    def key(index):
        return features[index]["id"]

    runs = [r for i in sorted(range(len(features)), key=key) for r in _runs(i, features[i], local)]
    joined = list(_join(runs, features, local))
    obstacles = Obstacles(features, local, *local(e, n)) if joined else None
    blocked = Counter()
    spans, used, observed = [], [], {}
    for run in _group(joined, features):
        path = [[*geo(x, y), z] for x, y, z in run.path]
        piers, excluded = _propose(run, obstacles, used, terrain, geo)
        blocked.update(excluded)
        members = sorted(run.members, key=key)
        identity = str(([key(i) for i in members], path[0], path[-1]))
        span = dict(id="span_" + sha256(identity.encode()).hexdigest()[:20],
                    features=members, path=path, tracks=run.tracks, width_m=round(run.width, 3),
                    depth_m=DEPTH_M, length_m=round(run.length, 3), piers=piers, blocked=excluded,
                    method="Screened airborne band with assumed slab dimensions and proposed supports")
        spans.append(span)
        for site in run.observations:
            observed[site] = span

    total = linked = 0
    for p in crossings:
        if p["kind"] != "elevated":
            continue
        total += 1
        evidence = p.get("evidence", {})
        span = observed.get((p["a"], p["lon"], p["lat"]))
        if span and evidence.get("band_z_m") is not None and evidence.get("road_z_m") is not None:
            linked += 1
            count = len(span["piers"])
            p["passage"] = dict(span_ids=[span["id"]], piers=count,
                                status="Preview only" if count else "No proposed supports")
        else:
            reason = evidence.get("reason", "no supported profile")
            if reason == "supported airborne band":
                reason = "no continuous span"
            p["passage"] = dict(span_ids=[], piers=0, status="Unresolved · " + reason)
    stats = dict(spans=len(spans), paired_spans=sum(item["tracks"] == 2 for item in spans),
                 piers=len(used), unsupported_spans=sum(not item["piers"] for item in spans),
                 length_m=round(sum(item["length_m"] for item in spans), 2),
                 passages=linked, unresolved=total-linked, blocked=dict(blocked))
    return dict(spans=spans, stats=stats)
