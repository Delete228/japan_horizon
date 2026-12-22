# SPDX-License-Identifier: GPL-3.0-only
"""Place desktop streetscape previews on accepted sections of the stage 3 road profile."""

from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
import math

import sections
import viaducts


PAVED = {"asphalt", "paved", "concrete"}
MAJOR = {"trunk", "primary", "secondary", "tertiary"}
DIMENSIONS = {  # nominal width and height, meters
    "signal": (.62, 4.5), "lamp": (.32, 6.5), "pole": (.32, 8),
    "sign": (.6, 2.5), "bus_stop": (.48, 2.2), "vending": (1.2, 1.85),
}
MAX_OBJECTS = 12000


def _key(*parts):
    return sha256("|".join(map(str, parts)).encode()).hexdigest()[:24]


def _blend(a, b, t):
    return tuple(x + (y-x)*t for x, y in zip(a, b))


def _near(a, b, p):
    dx, dy = b[0]-a[0], b[1]-a[1]
    t = ((p[0]-a[0])*dx + (p[1]-a[1])*dy)/(dx*dx + dy*dy or 1)
    t = max(0, min(1, t))
    return math.hypot(p[0]-a[0]-t*dx, p[1]-a[1]-t*dy), t


class Space:
    """Reserve entire swept strips, including narrow driveway crossings between samples."""

    def __init__(self, result, xy):
        w, s, e, n = result["bbox"]
        self.low, self.high = xy((w, s)), xy((e, n))
        self.cells = defaultdict(list)
        for i, f in enumerate(result["features"]):
            kind, tags = f["kind"], f["attrs"]
            if kind in ("building", "outline", "water", "bridge"):
                for ring in f["paths"]:
                    path = list(map(xy, ring))
                    if path:
                        self.add(path, .08, kind)
            elif kind in ("street", "railway"):
                if sections.classify(tags) == "tunnel":
                    continue
                radius = f["design"]["width_m"]/2 if kind == "street" else 1.9
                for path in f["paths"]:
                    for a, b in zip(path, path[1:]):
                        self.add([xy(a), xy(b)], radius, kind, i)
            elif kind == "tree" or tags.get("amenity") == "parking_entrance":
                self.add([xy(f["paths"][0][0])], .35 if kind == "tree" else 2, kind)
        for group, key in (("reconstruction", "runs"), ("viaducts", "spans")):
            for run in result.get(group, {}).get(key, []):
                for pier in run.get("piers", []):
                    self.add([xy(pier)], pier[4]+.25, "pier")

    def buckets(self, path, r):
        def axis(k):
            start = max(self.low[k], min(p[k] for p in path)-r)
            end = min(self.high[k], max(p[k] for p in path)+r)
            return range(math.floor(start/12), math.floor(end/12)+1)
        for x in axis(0):
            for y in axis(1):
                yield x, y

    def add(self, path, radius, kind, owner=None):
        item = path, radius, kind, owner
        for cell in self.buckets(path, radius):
            self.cells[cell].append(item)

    def clear(self, a, b, radius, run, *, paint=False, surveyed=False, check_road=False):
        for p in (a, b):
            if any(not self.low[k]+radius <= p[k] <= self.high[k]-radius for k in (0, 1)):
                return False
        seen = set()
        for cell in self.buckets([a, b], radius):
            for item in self.cells.get(cell, ()):
                path, r, kind, owner = item
                if ((owner == run.feature and not check_road)
                        or (surveyed and kind == "street") or id(item) in seen):
                    continue
                seen.add(id(item))
                if run.bridge and kind in ("water", "bridge", "street", "railway"):
                    continue
                if paint and kind in ("bridge", "railway"):
                    continue
                size = r+radius
                for p in (a, b):
                    if viaducts._hits(*p[:2], path, size, len(path) > 2):
                        return False
                if a != b:
                    if any(_near(a, b, p)[0] <= size for p in path):
                        return False
                    if any(sections.intersect(a, b, u, v) for u, v in zip(path, path[1:])):
                        return False
        return True


@dataclass
class Run:
    edge: dict
    road: dict
    path: list  # east, north, elevation, right miter east, right miter north
    stations: list
    junctions: list

    @property
    def feature(self):
        return self.edge["feature"]

    @property
    def bridge(self):
        return self.road["design"]["structure"] == "bridge"

    @property
    def half(self):
        return self.road["design"]["width_m"]/2

    def at(self, s, t=0):
        i = max(0, min(len(self.path)-2, bisect_right(self.stations, s)-1))
        u, v = self.stations[i:i+2]
        x, y, z, nx, ny = _blend(self.path[i], self.path[i+1], (s-u)/(v-u))
        return x+t*nx, y+t*ny, z

    def strips(self, lo, hi, t, width, space, paint=False):
        stations = [lo] + [s for s in self.stations if lo < s < hi] + [hi]
        positions, points = [], []
        a = self.at(lo, t)
        for start, end in zip(stations, stations[1:]):
            b = self.at(end, t)
            u, v = self.at(start), self.at(end)
            progress = (v[0]-u[0])*(b[0]-a[0]) + (v[1]-u[1])*(b[1]-a[1])
            if progress > 1e-5 and space.clear(a, b, width/2, self, paint=paint):
                if not points:
                    positions, points = [start], [a]
                positions.append(end)
                points.append(b)
            elif points:
                yield positions, points
                positions, points = [], []
            a = b
        if points:
            yield positions, points


def _profile(rows, edge, nodes, xy):
    """Match roads.js endpoint adjustments and split at elevation gaps or reversing bends."""
    current = []
    for p in rows:
        lon, lat, z, s, state = p
        if z is None or not math.isfinite(z):
            if len(current) >= 2:
                yield current
            current = []
            continue
        x, y = xy((lon, lat))
        if state == "modeled" and s in (edge["start_m"], edge["end_m"]):
            node = nodes[edge["a"] if s == edge["start_m"] else edge["b"]]
            level = node.get("z_m")
            if level is not None and abs(z-level) <= .5 and math.dist((x, y), xy((node["lon"], node["lat"]))) <= .02:
                z = level
        if current:
            a = current[-1]
            length = math.hypot(x-a[0], y-a[1])
            if length < .001 or s <= a[3]:
                continue
            normal = ((y-a[1])/length, (a[0]-x)/length)
            if len(current) >= 2 and normal[0]*prev[0]+normal[1]*prev[1] < .5:
                yield current
                current = [a]
            prev = normal
        current.append((x, y, z, s))
    if len(current) >= 2:
        yield current


def _runs(result, xy):
    graph = result.get("graph", {})
    nodes = {n["id"]: n for n in graph.get("nodes", [])}
    features = result["features"]
    edges = graph.get("edges", [])
    radius = defaultdict(float)
    for e in edges:
        for key in (e["a"], e["b"]):
            radius[key] = max(radius[key], features[e["feature"]]["design"]["width_m"]/2)
    for e in sorted(edges, key=lambda v: v["id"]):
        f = features[e["feature"]]
        d = f["design"]
        # Time restrictions can close a road to routing while leaving surveyed paint visible.
        conditional = (e.get("conditional") and e.get("verified") and e.get("direction") != "unknown"
                       and e.get("access") in ("open", "unknown"))
        if (not (e["eligible"] or conditional) or d["structure"] not in ("ground", "bridge")
                or d["class"] in ("service", "track") or d["surface"] in ("gravel", "dirt", "unpaved")):
            continue
        rows = [p for p in d["profile"] if e["start_m"] <= p[3] <= e["end_m"]]
        for part in _profile(rows, e, nodes, xy):
            # A miter at each interior station keeps both edges on the same width as the road.
            normals = []
            for a, b in zip(part, part[1:]):
                length = math.hypot(b[0]-a[0], b[1]-a[1])
                normals.append(((b[1]-a[1])/length, (a[0]-b[0])/length))
            path = []
            for i, p in enumerate(part):
                u, v = normals[max(0, i-1)], normals[min(i, len(normals)-1)]
                den = 1+u[0]*v[0]+u[1]*v[1]
                path.append((*p[:3], (u[0]+v[0])/den, (u[1]+v[1])/den))
            junctions = []
            for key, pos, direction in ((e["a"], e["start_m"], 1), (e["b"], e["end_m"], -1)):
                if nodes[key]["degree"] >= 3:
                    junctions.append((pos, direction, radius[key]+1, nodes[key]))
            yield Run(e, f, path, [p[3] for p in part], junctions)


def _source_kind(tags):
    if tags.get("amenity") == "vending_machine":
        return "vending"
    if tags.get("power") == "pole":
        return "pole"
    if tags.get("traffic_sign"):
        return "sign"
    kind = {"street_lamp": "lamp", "bus_stop": "bus_stop", "traffic_signals": "signal",
            "crossing": "crosswalk"}.get(tags.get("highway"))
    return kind or {"1110": "crosswalk", "1120": "marking", "1030": "lane"}.get(tags.get("function"))


def _parts(f, kind, xy):
    """Separate individual lane stripes sharing one PLATEAU record by shared vertices."""
    if kind != "lane":
        yield [xy(p) for path in f["paths"] for p in path]
        return
    groups = []
    for path in f["paths"]:
        points = set(map(xy, path))
        for other in groups.copy():
            if not points.isdisjoint(other):
                points.update(other)
                groups.remove(other)
        groups.append(points)
    yield from groups


def _sources(features, runs, xy, space):
    """Fit the center of a mapped attachment to an eligible surface once."""
    roads = defaultdict(list)
    for run in runs:
        if run.bridge:
            continue
        for i, (a, b) in enumerate(zip(run.path, run.path[1:])):
            for cell in space.buckets([a, b], run.half+6):
                roads[cell].append((run, i, a, b))
    for index, f in sorted(enumerate(features), key=lambda r: r[1]["world_id"]):
        if f["kind"] not in ("place", "furniture") or f.get("within"):
            continue
        tags = f["attrs"]
        kind = _source_kind(tags)
        if (not kind or tags.get("level", "0") != "0" or tags.get("layer", "0") != "0"
                or tags.get("indoor", "no") != "no" or tags.get("location") in ("underground", "indoor")):
            continue
        for points in _parts(f, kind, xy):
            if not points:
                continue
            center = tuple((min(c)+max(c))/2 for c in zip(*points))
            best = math.inf
            for cell in space.buckets([center], 0):
                for run, i, a, b in roads[cell]:
                    distance, t = _near(a, b, center)
                    if distance < best and distance <= run.half+5:
                        u, v = run.stations[i:i+2]
                        match, s, best = run, u+(v-u)*t, distance
            if best < math.inf:
                yield match, s, kind, index, center, points


def _repeat(start, end, pitch, *keys):
    # Phase is anchored to way chainage, independent of clipping and unrelated placements.
    phase = int(_key(*keys)[:8], 16)/2**32*pitch
    s = phase+pitch*math.ceil((start-phase)/pitch)
    while s <= end:
        yield s
        s += pitch


def _right(run, s):
    a, b = run.at(s), run.at(s, 1)
    length = math.dist(a, b)
    return (b[0]-a[0])/length, (b[1]-a[1])/length


class Preview:
    def __init__(self, result, grid, xy):
        self.features = result["features"]
        self.world_key = grid.get("world_key", "japan_horizon")
        self.space = Space(result, xy)
        self.rows = []
        self.crossings = []
        self.props = defaultdict(list)
        self.intervals = defaultdict(list)
        self.dividers = defaultdict(list)

    def emit(self, run, kind, points, s, t, width, height, source=None, **params):
        ix = run.feature if source is None else source
        road_id = run.road["world_id"]
        params.update(road_id=road_id, s_m=round(s, 3), t_m=round(t, 3),
                      width_m=round(width, 3), height_m=height)
        label = _key(self.features[ix]["world_id"], kind, params["s_m"], params["t_m"])
        row = dict(id="st_"+label, kind=kind, feature=ix, params=params,
                   shape="point" if len(points) == 1 else "line",
                   points_m=[[round(v, 3) for v in p] for p in points],
                   state="derived" if source is not None else "generated")
        self.rows.append(row)
        return row

    def prop(self, run, s, side, kind, source=None, center=None):
        width, height = DIMENSIONS[kind]
        t = side*(run.half+.72)
        x, y, z = run.at(s, t)
        a, b, _ = run.at(s)
        if center is not None:
            distance = math.dist(center, (a, b))
            if distance >= run.half+width/2:
                x, y = center
                t = side*distance
            elif kind not in ("signal", "sign"):
                return
        p = (x, y, z)
        if not self.space.clear(p, p, width/2+.08, run, check_road=True):
            return
        spacing = 10 if kind in ("lamp", "pole", "signal") else 2
        for cell in self.space.buckets([p], spacing):
            for other, q in self.props[cell]:
                if math.dist((x, y), q) < (spacing if kind == other else 1.5):
                    return
        for cell in self.space.buckets([p], 0):
            self.props[cell].append((kind, (x, y)))
        yaw = math.degrees(math.atan2(a-x, b-y))
        return self.emit(run, kind, [p], s, t, width, height, source,
                         side="left" if side < 0 else "right", yaw_deg=round(yaw % 360, 2) % 360)

    def transverse(self, run, s, kind="crosswalk", source=None, points=()):
        x, y, _ = run.at(s)
        nx, ny = _right(run, s)
        lo, hi = -run.half+.15, run.half-.15
        width = 3
        if len(points) > 1:
            # The bounds span all triangles of one PLATEAU paint record.
            lateral = [(a-x)*nx+(b-y)*ny for a, b in points]
            along = [(a-x)*ny-(b-y)*nx for a, b in points]
            lo, hi = max(lo, min(lateral)), min(hi, max(lateral))
            width = max(along)-min(along)
            if not (.12 <= width <= (8.5 if kind == "crosswalk" else 1.5)):
                return False
        if (hi-lo < 1.5 or s-width/2 < run.stations[0] or s+width/2 > run.stations[-1]
                or (kind == "crosswalk" and any(math.dist((x, y), p) < (3 if source is not None else 13)
                                                for p in self.crossings))):
            return False
        a, b = run.at(s, lo), run.at(s, hi)
        if not self.space.clear(a, b, width/2, run, paint=True, surveyed=source is not None):
            return False
        if kind == "crosswalk":
            self.crossings.append((x, y))
        self.intervals[run.feature].append((s-width/2-.5, s+width/2+.5))
        self.emit(run, kind, [a, b], s, (lo+hi)/2, width, .05, source,
                  paint="zebra" if kind == "crosswalk" else "stop")
        return True

    def mapped(self, run, s, kind, index, center, points):
        tags = self.features[index]["attrs"]
        if kind == "crosswalk":
            if tags.get("crossing") in ("unmarked", "no") or tags.get("crossing:markings") == "no":
                self.crossings.append(center)
                return
            if (tags.get("function") != "1110" and tags.get("crossing") not in ("marked", "zebra")
                    and not tags.get("crossing:markings")):
                return
        if kind in ("crosswalk", "marking"):
            if not self.transverse(run, s, kind, index, points) and kind == "crosswalk":
                self.crossings.append(center)  # Reserve even a failed fit against generated paint.
            return
        x, y, _ = run.at(s)
        nx, ny = _right(run, s)
        if kind == "lane":
            lateral = [(a-x)*nx+(b-y)*ny for a, b in points]
            stations = [s-(a-x)*ny+(b-y)*nx for a, b in points]
            t, width = (max(lateral)+min(lateral))/2, max(lateral)-min(lateral)
            start, end = max(min(stations), run.stations[0]), min(max(stations), run.stations[-1])
            if (not .05 <= width <= .45 or abs(t)+width/2 >= run.half or end-start < 1
                    or run.road["attrs"].get("lane_markings") == "no"):
                return
            for ss, line in run.strips(start, end, t, width, self.space, True):
                self.emit(run, "marking", line, ss[0], t, width, .05, index, paint="lane")
                self.dividers[run.feature].append((ss[0]-3, ss[-1]+3, t))
            return
        side = 1 if (center[0]-x)*nx + (center[1]-y)*ny > 0 else -1
        self.prop(run, s, side, kind, index, center)

    def wire(self, run, one, two):
        a, b = one["points_m"][0], two["points_m"][0]
        if (not 12 <= math.dist(a, b) <= 32 or abs(a[2]-b[2]) > 3
                or not self.space.clear(a, b, .15, run, check_road=True)):
            return
        points = []
        lo, hi = one["params"]["s_m"], two["params"]["s_m"]
        for t in (0, .25, .5, .75, 1):
            x, y, z = _blend(a, b, t)
            top = z+DIMENSIONS["pole"][1]-.2-2*t*(1-t)
            if top-run.at(lo+t*(hi-lo))[2] < 5:
                return
            points.append((x, y, top))
        self.emit(run, "wire", points, one["params"]["s_m"], one["params"]["t_m"],
                  .045, .045, poles=[one["id"], two["id"]])

    def generate(self, run):
        d, tags = run.road["design"], run.road["attrs"]
        start, end = run.stations[0], run.stations[-1]
        major = tags.get("highway") in MAJOR
        paved = d["surface"] in PAVED
        guarded = run.bridge or d["class"] == "ramp" or tags.get("highway") == "motorway"
        for pos, direction, radius, node in run.junctions:
            if direction > 0:
                start = max(start, pos+radius)
            else:
                end = min(end, pos-radius)
        if end-start < 1:
            return

        if (not guarded and paved and major and run.half >= 2.75 and end-start > 12
                and tags.get("sidewalk") not in ("no", "none")):
            for pos, direction, radius, node in run.junctions:
                s = pos+direction*(radius+2)
                if not (start <= s <= end) or node.get("grade_conflict") or node.get("position_conflict"):
                    continue
                if self.transverse(run, s) and node["degree"] >= 4:
                    self.prop(run, s, direction, "signal")

        if paved and tags.get("lane_markings") != "no" and d["width_m"] >= 2.3*d["lanes"]:
            if d["lanes_source"] != "class-estimate" or tags.get("lane_markings") == "yes":
                for lane in range(1, d["lanes"]):
                    t = d["width_m"]*lane/d["lanes"]-run.half
                    for k in range(math.ceil(start/6), math.floor((end-3)/6)+1):
                        if (any(k*6 < b and k*6+3 > a for a, b in self.intervals[run.feature])
                                or any(k*6 < b and k*6+3 > a and abs(t-u) < 1.5
                                       for a, b, u in self.dividers[run.feature])):
                            continue
                        for ss, line in run.strips(k*6, k*6+3, t, .12, self.space, True):
                            self.emit(run, "marking", line, ss[0], t, .12, .05, paint="lane")

        for side, sign in (("left", -1), ("right", 1)):
            if guarded:
                t = sign*(run.half-.12)
                for ss, line in run.strips(start, end, t, .18, self.space):
                    self.emit(run, "guardrail", line, ss[0], t, .18, .82, side=side, post_pitch_m=2)
                continue
            walk = tags.get("sidewalk:"+side, tags.get("sidewalk"))
            if walk in ("both", "yes", side) or (walk is None and paved and major and run.half >= 2.75):
                t = sign*(run.half+1.04)
                for ss, line in run.strips(start, end, t, 2.08, self.space):
                    self.emit(run, "sidewalk", line, ss[0], t, 2.08, .12, side=side)
                    offset = sign*(run.half+.08)
                    curb = [run.at(s, offset) for s in ss]
                    self.emit(run, "curb", curb, ss[0], offset, .16, .16, side=side)

        if guarded:
            return
        purpose = self.world_key, run.road["world_id"]
        if (paved and major and tags.get("lit") != "no") or tags.get("lit") == "yes":
            for s in _repeat(start+2, end-2, 31, *purpose, "lamp"):
                self.prop(run, s, 1 if int(s/31) % 2 else -1, "lamp")
        if major and paved:
            for s in _repeat(start+3, end-3, 105, *purpose, "sign"):
                self.prop(run, s, -1, "sign")
        if tags.get("highway") in ("residential", "unclassified"):
            last = None
            side = 1 if int(_key(*purpose, "side"), 16) % 2 else -1
            for s in _repeat(start+2, end-2, 24, *purpose, "pole"):
                pole = self.prop(run, s, side, "pole")
                if last and pole:
                    self.wire(run, last, pole)
                last = pole


def build(result, grid):
    """Return deterministic, selection-local proposals without editing roads or their sources."""
    lon, lat = grid["origin_lon_lat"]
    mx, my = grid["meters_per_degree"]

    def xy(p):
        return (p[0]-lon)*mx, (p[1]-lat)*my

    runs = list(_runs(result, xy))
    if not runs:
        return []
    preview = Preview(result, grid, xy)
    for source in _sources(result["features"], runs, xy, preview.space):
        preview.mapped(*source)
    for run in runs:
        if run.edge["eligible"]:
            preview.generate(run)
        if len(preview.rows) > MAX_OBJECTS:
            preview.rows[MAX_OBJECTS-1]["issues"] = ["Street preview object limit reached"]
            break
    return preview.rows[:MAX_OBJECTS]
