# SPDX-License-Identifier: GPL-3.0-only
"""Sample editable transport alignments in local east, north, up meters.

Fit a whole connected selection. Only node identities join profiles. Station
distance is horizontal and crossfall is positive up to the right of increasing s.
"""

from bisect import bisect_left
from collections import defaultdict
from heapq import heapify, heappop, heappush
import math
from statistics import median


# Pilot reconstruction settings and diagnostics, not engineering standards.
GRADE = {"road": .12, "rail": .045}
GRADE_RATE = {"road": .018, "rail": .006}
STEP_M = 3.
EPS = 1e-6
CHECKS = {"missing_height", "grade_limit", "grade_change", "tight_curve",
          "width_rate", "crossfall_limit", "join_mismatch"}


def _number(v):
    if type(v) not in (int, float) or not (-1e12 < v < 1e12):
        raise ValueError("Expected a finite local measurement")
    return float(v)


def _unit(x, y):
    d = math.hypot(x, y)
    if d < EPS:
        raise ValueError("Repeated alignment position")
    return x/d, y/d


def _direction(a, b):
    return _unit(b[0]-a[0], b[1]-a[1])


def _dot(a, b):
    return a[0]*b[0] + a[1]*b[1]


def _incident(nodes, edges):
    table = {n["id"]: n for n in nodes}
    if len(table) != len(nodes) or len({e["id"] for e in edges}) != len(edges):
        raise ValueError("Duplicate node or edge ID")
    ports = defaultdict(list)
    for edge in sorted(edges, key=lambda e: e["id"]):
        for side, index in (("a", 0), ("b", -1)):
            node = table.get(edge[side])
            if not node or node["network"] != edge["network"] or edge["network"] not in GRADE:
                raise ValueError("Invalid alignment port")
            ports[node["id"]].append((edge, index))
    return table, ports


def _path(edge, nodes):
    path = edge["path"]
    observations = edge.get("observed", [None]*len(path))
    if len(path) < 2 or len(path) != len(observations):
        raise ValueError("Expected one height or null per alignment vertex")
    points, heights = [], []
    for i, (pair, z) in enumerate(zip(path, observations)):
        xy = tuple(map(_number, pair))
        if len(xy) != 2:
            raise ValueError("Expected horizontal alignment coordinates")
        if i in (0, len(path)-1):
            n = nodes[edge["a" if i == 0 else "b"]]
            at = _number(n["x"]), _number(n["y"])
            if math.dist(xy, at) > .05:
                edge["issues"].append("endpoint_mismatch")
            xy = at
        z = _number(z) if z is not None else None
        if points and math.dist(points[-1], xy) < EPS:
            if z is not None:
                if heights[-1] is not None and z != heights[-1]:
                    edge["issues"].append("anchor_conflict")
                heights[-1] = z
            continue
        points.append(xy)
        heights.append(z)
    if len(points) < 2:
        raise ValueError("Alignment has no horizontal length")
    return _fair(points, heights), heights


def _fair(points, heights):
    """Relax short digitization kinks within 60 cm of unsupported vertices."""
    curve = points
    for _ in range(3):
        nxt = list(curve)
        for i in range(1, len(points)-1):
            if heights[i] is not None:
                continue
            a, b, c = curve[i-1:i+2]
            left, right = math.dist(a, b), math.dist(b, c)
            if min(left, right) < .5 or math.dist(a, c) < .65*(left+right):
                continue
            # Interpolate by length so unequal sampling on a straight stays unchanged.
            t = left/(left+right)
            p = tuple(.5*(b[j]+a[j]+(c[j]-a[j])*t) for j in (0, 1))
            d = math.dist(points[i], p)
            cap = min(.6, .2*math.dist(points[i-1], points[i]), .2*math.dist(points[i], points[i+1]))
            if d > cap:
                p = tuple(x+(y-x)*cap/d for x, y in zip(points[i], p))
            nxt[i] = p
        curve = nxt
    return curve


def _through(ports, paths):
    """Pair outward-facing ends only on an unbranched continuation."""
    for pair in ports.values():
        if len(pair) != 2:
            continue
        directions = []
        for e, side in pair:
            xy = paths[e["id"]][0]
            directions.append(_direction(xy[side], xy[1 if side == 0 else -2]))
        a, b = directions
        # A hairpin with coincident arms needs a separate junction treatment.
        if _dot(a, b) > .5:
            continue
        yield pair, _unit(a[0]-b[0], a[1]-b[1])


def _curve(points, heights, ports):
    """Chord-scaled cubic Hermite curves through the source vertices."""
    directions = [_direction(a, b) for a, b in zip(points, points[1:])]
    tangents = [ports.get(0, directions[0])]
    for a, b in zip(directions, directions[1:]):
        tangents.append(_unit(a[0]+b[0], a[1]+b[1]) if _dot(a, b) > -.95 else None)
    tangents.append(ports.get(-1, directions[-1]))
    xy, obs = [points[0]], [heights[0]]
    for i, (p, q) in enumerate(zip(points, points[1:])):
        d = math.dist(p, q)
        u, v = tangents[i] or directions[i], tangents[i+1] or directions[i]
        first = i == 0 and 0 in ports
        last = i+2 == len(points) and -1 in ports
        count = max(1, math.ceil(d/STEP_M))
        if d > .3 and (first or last or _dot(u, v) < .998 or _dot(u, directions[i]) < .998):
            count = max(count, 4)
        for k in range(1, count):
            t = k/count
            if first and k == 1:
                pos = p[0]+d*t*u[0], p[1]+d*t*u[1]
            elif last and k == count-1:
                pos = q[0]-d*(1-t)*v[0], q[1]-d*(1-t)*v[1]
            else:
                w = t*t*(3-2*t)
                a, b = d*t*(1-t)**2, -d*t*t*(1-t)
                pos = tuple(p[j]+w*(q[j]-p[j])+a*u[j]+b*v[j] for j in (0, 1))
            xy.append(pos)
            obs.append(None)
        xy.append(q)
        obs.append(heights[i+1])
    return xy, obs


def _schedule(edge, key, fields, length):
    rows = []
    for row in edge.get(key, ()):
        if not isinstance(row, (tuple, list)) or len(row) != fields:
            raise ValueError("Invalid alignment schedule")
        s, *values = map(_number, row)
        if not 0 <= s <= length+EPS or (rows and s <= rows[-1][0]+EPS):
            raise ValueError("Stations must increase within the fitted plan length")
        if key == "sections" and values[0] <= 0:
            raise ValueError("Expected a positive section width")
        rows.append([min(s, length), *values])
    return rows


def _prepare(edge, path, tangents):
    xy, obs = _curve(*path, tangents)
    distances = [0.]
    for a, b in zip(xy, xy[1:]):
        distances.append(distances[-1]+math.dist(a, b))
    length = distances[-1]
    anchors = _schedule(edge, "anchors", 2, length)
    sections = _schedule(edge, "sections", 3, length)
    width, fall = _number(edge["width_m"]), _number(edge.get("crossfall", 0.))
    if width <= 0:
        raise ValueError("Expected a positive alignment width")
    # Editable samples lie on the fitted chords. Inserting one leaves the rest
    # of the chainage and all original survey positions unchanged.
    additions = {}
    for s, *_ in sections + anchors:
        k = bisect_left(distances, s)
        if abs(distances[k]-s) <= EPS or (k and abs(distances[k-1]-s) <= EPS):
            continue
        t = (s-distances[k-1])/(distances[k]-distances[k-1])
        additions[s] = tuple(a+(b-a)*t for a, b in zip(xy[k-1], xy[k]))
    stations = {s: [p, z, "observed" if z is not None else "unknown"]
                for s, p, z in zip(distances, xy, obs)}
    stations.update({s: [p, None, "unknown"] for s, p in additions.items()})
    for s, value in anchors:
        if s not in stations:
            k = bisect_left(distances, s)
            s = min(distances[max(0, k-1):k+1], key=lambda d: abs(d-s))
        row = stations[s]
        if row[1] is not None and abs(row[1]-value) > EPS:
            edge["issues"].append("anchor_conflict")
        row[1:] = value, "authored"
    edge["s_m"] = sorted(stations)
    edge["samples"] = [[*stations[s][0], stations[s][1], width, fall] for s in edge["s_m"]]
    edge["basis"] = [stations[s][2] for s in edge["s_m"]]
    return sections


def _sections(edge, rows, blends):
    samples, distances = edge["samples"], edge["s_m"]
    length = distances[-1]
    default = samples[0][3:]
    # Preserve explicit sections. Blend an unspecified end back to its default
    # within half a run unless an authored section intervenes.
    points = {s: values for s, *values in rows}
    for side, s, sign in ((0, 0., 1), (-1, length, -1)):
        if s in points:
            continue
        section = blends.get(side, default)
        points[s] = section
        taper = min(length*.5, max(10., 6*abs(default[0]-section[0])))
        if section != default and not any(abs(k-s) <= taper for k, *_ in rows):
            points[length*.5 if taper == length*.5 else s+sign*taper] = default
    keys = sorted(points)
    for sample, s in zip(samples, distances):
        index = bisect_left(keys, s)
        if keys[index] == s:
            sample[3:] = points[s]
        else:
            lo, hi = keys[index-1:index+1]
            t = (s-lo)/(hi-lo)
            weight = t*t*(3-2*t)
            sample[3:] = [a+(b-a)*weight for a, b in zip(points[lo], points[hi])]


def _blend(pair, rows, blends):
    # Compare sections in one traversal direction, then restore each sign.
    widths, falls, explicit = [], [], []
    for n, (edge, side) in enumerate(pair):
        s = edge["s_m"][side]
        fixed = next((r for r in rows[edge["id"]] if r[0] == s), None)
        width, fall = fixed[1:] if fixed else edge["samples"][side][3:]
        if fixed:
            explicit.append(n)
        widths.append(width)
        falls.append(fall*(1 if side == -n else -1))
    if len(explicit) == 2:
        return
    width = widths[explicit[0]] if explicit else sum(widths)/2
    fall = falls[explicit[0]] if explicit else sum(falls)/2
    for n, (edge, side) in enumerate(pair):
        blends[edge["id"]][side] = [width, fall*(1 if side == -n else -1)]


def _envelope(adj, seeds, sign):
    """Best seed plus the integral of permitted absolute grade along a path."""
    values = {i: sign*z for i, z in seeds.items()}
    heap = [(z, i) for i, z in values.items()]
    heapify(heap)
    while heap:
        z, i = heappop(heap)
        if values[i] < z:
            continue
        for j, d, limit in adj[i]:
            candidate = z + d*limit
            if candidate < values.get(j, math.inf):
                values[j] = candidate
                heappush(heap, (candidate, j))
    return {i: sign*z for i, z in values.items()}


def _estimate(edge, x, y, ground):
    terrain = ground(x, y)
    if terrain is None:
        return None
    terrain = _number(terrain)
    # A deck or bore gets a weak prior only. The clearance solver can change it.
    kind = edge["structure"]
    if kind in ("bridge", "tunnel"):
        offset = 6.5*max(1, min(4, abs(edge["layer"])))
        return terrain+(offset if kind == "bridge" else -offset), "inferred"
    return terrain, "terrain"


def _heights(nodes, edges, ground):
    """Project terrain priors into the allowable grades around measured anchors."""
    ids = {key: i for i, key in enumerate(sorted(nodes))}
    points = {}
    adj, candidates = defaultdict(list), defaultdict(list)
    index = len(ids)
    for edge in edges:
        n = len(edge["samples"])
        keys = [ids[edge["a"]], *range(index, index+n-2), ids[edge["b"]]]
        index += n-2
        points[edge["id"]] = keys
        grade = GRADE[edge["network"]]
        for k, (i, sample) in enumerate(zip(keys, edge["samples"])):
            if k:
                j = keys[k-1]
                d = edge["s_m"][k] - edge["s_m"][k-1]
                adj[i].append((j, d, grade))
                adj[j].append((i, d, grade))
            x, y, z = sample[:3]
            prior = (z, edge["basis"][k]) if z is not None else _estimate(edge, x, y, ground)
            if prior:
                candidates[i].append(prior)
    hard, basis, seeds, conflicts = {}, {}, {}, set()
    for i, rows in candidates.items():
        for source in ("authored", "observed", "terrain", "inferred"):
            values = [z for z, code in rows if code == source]
            if values:
                basis[i], seeds[i] = source, median(values)
                if source in ("authored", "observed"):
                    if any(abs(z-seeds[i]) > EPS for z, code in rows if code in ("observed", "authored")):
                        conflicts.add(i)
                        basis[i] = "inferred" if source == "observed" else source
                    hard[i] = seeds[i]
                break

    # Keep interpolation between close observations independent of the DEM
    # below a deck. Long unsurveyed stretches may still follow terrain.
    for edge in edges:
        keys, ds = points[edge["id"]], edge["s_m"]
        fixed = [k for k, i in enumerate(keys) if i in hard]
        for a, b in zip(fixed, fixed[1:]):
            if ds[b]-ds[a] > (60 if edge["structure"] == "ground" else 250):
                continue
            for k in range(a+1, b):
                t = (ds[k]-ds[a])/(ds[b]-ds[a])
                seeds[keys[k]] = (1-t)*hard[keys[a]] + t*hard[keys[b]]
                basis[keys[k]] = "inferred"
    low, high = _envelope(adj, hard, -1), _envelope(adj, hard, 1)
    for i in low.keys()-hard.keys():
        if i not in seeds or low[i] > high[i]:
            seeds[i] = (low[i]+high[i])/2
        else:
            seeds[i] = min(high[i], max(low[i], seeds[i]))
    lo, hi = _envelope(adj, seeds, -1), _envelope(adj, seeds, 1)
    z = {i: hard.get(i, (lo[i]+hi[i])/2) for i in lo}

    # Relax only free heights. A convex blend of valid grade-limited
    # profiles stays feasible. Contradictory surveyed heights remain visible.
    for _ in range(12):
        nxt = {}
        for i, value in z.items():
            if i in hard:
                continue
            weight = total = 0.
            lower, upper = -math.inf, math.inf
            for j, d, grade in adj[i]:
                weight += 1/d
                total += z[j]/d
                lower = max(lower, z[j]-d*grade)
                upper = min(upper, z[j]+d*grade)
            if lower <= upper:
                nxt[i] = (value+min(upper, max(lower, total/weight)))/2
        z.update(nxt)
    for key, i in ids.items():
        nodes[key]["z"] = z.get(i)
        nodes[key]["basis"] = basis.get(i, "inferred") if i in z else "unknown"
    for edge in edges:
        for k, i in enumerate(points[edge["id"]]):
            if i in conflicts:
                edge["issues"].append("anchor_conflict")
            edge["samples"][k][2] = z.get(i)
            edge["basis"][k] = basis.get(i, "inferred") if i in z else "unknown"


def _grade_join(pair):
    """Constrain the shared first chord using the next locked station on each side."""
    limit = GRADE[pair[0][0]["network"]]
    low, high = -limit, limit
    rise = span = 0.
    edits = []
    for n, (edge, side) in enumerate(pair):
        samples, s = edge["samples"], edge["s_m"]
        i, step = (0, 1) if side == 0 else (len(samples)-1, -1)
        j = i+step
        origin = samples[i][2]
        if origin is None:
            return
        d = abs(s[j]-s[i])
        sign = 1 if n == 0 else -1
        rise += sign*(samples[j][2]-origin)
        span += d
        k = j
        # Preserve both the far endpoint and its approach chord.
        while 1 <= k+step <= len(s)-2 and abs(s[k]-s[i]) < 20.:
            if edge["basis"][k] in ("observed", "authored"):
                break
            k += step
        dz = sign*(samples[k][2]-origin)
        allowance = abs(s[k]-s[j])*limit
        low = max(low, (dz-allowance)/d)
        high = min(high, (dz+allowance)/d)
        if j != k:
            edits.append((edge, j, k, step, origin, sign*d))
    if low > high+EPS:
        return  # Conflicting anchors stay fixed and the join is flagged.
    slope = max(low, min(high, rise/span))
    for edge, j, k, step, z, d in edits:
        samples, s = edge["samples"], edge["s_m"]
        samples[j][2] = z+d*slope
        edge["basis"][j] = "inferred"
        for i in range(j+step, k, step):
            previous, target = samples[i-step][2], samples[k][2]
            change = abs(s[i]-s[i-step])*limit
            remaining = abs(s[k]-s[i])*limit
            lo = max(previous-change, target-remaining)
            hi = min(previous+change, target+remaining)
            samples[i][2] = min(hi, max(lo, samples[i][2]))


def _smooth_grade(edge, joins):
    """Project excessive slope changes onto editable station heights.

    A change at station i is linear in three consecutive elevations. Restrict
    its correction to free variables, respecting both neighboring grade limits.
    Shared ends and their matched approach chords stay immutable.
    """
    p, s = edge["samples"], edge["s_m"]
    if len(p) < 3 or p[0][2] is None:
        return
    limit, rate = GRADE[edge["network"]], GRADE_RATE[edge["network"]]
    z = [q[2] for q in p]
    ds = [b-a for a, b in zip(s, s[1:])]
    adjustable = [b not in ("observed", "authored") for b in edge["basis"]]
    adjustable[0] = adjustable[-1] = False
    if 0 in joins:
        adjustable[1] = False
    if -1 in joins:
        adjustable[-2] = False
    active = set(range(1, len(p)-1))
    for _ in range(20):
        updated = set()
        for i in sorted(active):
            a, b = ds[i-1], ds[i]
            error = (z[i+1]-z[i])/b - (z[i]-z[i-1])/a
            allowed = rate*(a+b)/2
            if abs(error) <= allowed+1e-7:
                continue
            terms = [(j, c) for j, c in ((i-1, 1/a), (i, -1/a-1/b), (i+1, 1/b))
                     if adjustable[j]]
            if not terms:
                continue
            scale = (math.copysign(allowed, error)-error)/sum(c*c for _, c in terms)
            for j, c in terms:
                lo = max(z[j-1]-limit*ds[j-1], z[j+1]-limit*ds[j])
                hi = min(z[j-1]+limit*ds[j-1], z[j+1]+limit*ds[j])
                value = min(hi, max(lo, z[j]+scale*c))
                if lo <= hi and abs(value-z[j]) > 1e-8:
                    z[j] = value
                    updated.update(range(max(1, j-1), min(j+2, len(p)-1)))
        if not updated:
            break
        active = updated
    for sample, height in zip(p, z):
        sample[2] = height


def _check_edge(edge):
    points = edge["samples"]
    limit, rate = GRADE[edge["network"]], GRADE_RATE[edge["network"]]
    findings = set(edge["issues"])-CHECKS
    prev = None
    for a, b in zip(points, points[1:]):
        d = math.dist(a[:2], b[:2])
        if d < EPS or min(a[3], b[3]) <= 0:
            raise ValueError("Invalid transport interval")
        direction = _direction(a, b)
        if abs(b[3]-a[3]) > .5*d+EPS:
            findings.add("width_rate")
        if max(abs(a[4]), abs(b[4])) > .12:
            findings.add("crossfall_limit")
        slope = None
        if a[2] is None or b[2] is None:
            findings.add("missing_height")
        else:
            slope = (b[2]-a[2])/d
            if abs(slope)*d > limit*d+.001:
                findings.add("grade_limit")
        if prev:
            last, dist, heading = prev
            span = (dist+d)/2
            turn = math.acos(max(-1., min(1., _dot(direction, heading))))
            if turn > span/max(a[3]/2, 3. if edge["network"] == "road" else 20.):
                findings.add("tight_curve")
            if last is not None and slope is not None and abs(last-slope) > rate*span+.001/min(dist, d):
                findings.add("grade_change")
        prev = slope, d, direction
    edge["issues"] = sorted(findings)


def validate(nodes, edges):
    """Recheck solved profiles after crossing repairs without changing geometry."""
    table, ports = _incident(nodes, edges)
    paths = {}
    for edge in edges:
        _check_edge(edge)
        paths[edge["id"]] = _path(edge, table)
        for side, end in (("a", 0), ("b", -1)):
            n = table[edge[side]]
            x, y, z = edge["samples"][end][:3]
            if math.hypot(x-n["x"], y-n["y"]) > EPS or z != n["z"]:
                edge["issues"].append("join_mismatch")
    for pair, _ in _through(ports, paths):
        ends = []
        for edge, side in pair:
            a, b = edge["samples"][side], edge["samples"][1 if side == 0 else -2]
            ux, uy = _direction(a, b)
            grade = (b[2]-a[2])/math.dist(a[:2], b[:2]) if None not in (a[2], b[2]) else 0.
            ends.append((ux, uy, grade, a[4] if side == 0 else -a[4], a[3]))
        a, b = ends
        if abs(a[4]-b[4]) > EPS or any(abs(x+y) > EPS for x, y in zip(a[:4], b[:4])):
            for edge, _ in pair:
                edge["issues"].append("join_mismatch")
    for edge in edges:
        edge["issues"] = sorted(set(edge["issues"]))


def fit(nodes, edges, ground):
    """Mutate alignment output fields only. Ground is a local (east, north) -> up or None query."""
    table, ports = _incident(nodes, edges)
    paths, tangents = {}, defaultdict(dict)
    for edge in edges:
        edge["issues"] = sorted(set(edge.get("issues", []))-CHECKS-{"endpoint_mismatch", "anchor_conflict"})
        paths[edge["id"]] = _path(edge, table)
    through = list(_through(ports, paths))
    for pair, direction in through:
        for k, (edge, side) in enumerate(pair):
            sign = 1 if side == -k else -1
            tangents[edge["id"]][side] = tuple(sign*x for x in direction)
    rows, blends = {}, defaultdict(dict)
    for edge in edges:
        key = edge["id"]
        rows[key] = _prepare(edge, paths[key], tangents[key])
    for pair, _ in through:
        _blend(pair, rows, blends)
    for edge in edges:
        key = edge["id"]
        _sections(edge, rows[key], blends[key])
    _heights(table, sorted(edges, key=lambda e: e["id"]), ground)
    for pair, _ in through:
        _grade_join(pair)
    for edge in edges:
        _smooth_grade(edge, tangents[edge["id"]])
    validate(nodes, edges)
