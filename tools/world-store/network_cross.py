# SPDX-License-Identifier: GPL-3.0-only
"""Screen static transport envelopes in the local east, north, up frame.

These are conservative reconstruction trials. The final mesh and passage test
belong to the driving surface compiler. No crossing here grants a movement.
"""

from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from math import ceil, floor, hypot, isfinite

from environment_checks import distance
from map_scenes import BED_M, ROAD_DEPTH_M, HEADROOM_M
from network_fit import GRADE, GRADE_RATE
from roadgraph import _intersection
from viaducts import DEPTH_M, RADIUS_M, MARGIN_M


# Local preview assumptions in meters. An explicit structure may override these.
RAIL_HEADROOM_M = 5.
LINING_M = .3
CELL_M = 32
EPS = 1e-6


def _id(prefix, *parts):
    return prefix + sha256(repr(parts).encode()).hexdigest()[:20]


def _depth(edge):
    rail = edge["network"] == "rail"
    bed = edge.get("bed_m", BED_M) if rail else 0.
    if edge["structure"] == "bridge":
        return bed + edge.get("thickness_m", DEPTH_M - BED_M if rail else ROAD_DEPTH_M)
    return bed + (edge.get("lining_m", LINING_M) if edge["structure"] == "tunnel" else 0.)


def _opening(edge):
    clear = edge.get("clear_height_m", RAIL_HEADROOM_M if edge["network"] == "rail" else HEADROOM_M)
    return clear + (edge.get("lining_m", LINING_M) if edge["structure"] == "tunnel" else 0.)


def _margin(edge):
    return (edge.get("side_margin_m", .5)+edge.get("lining_m", LINING_M)
            if edge["structure"] == "tunnel" else 0.)


def _segment(edge, station):
    ss = edge["s_m"]
    return max(0, min(len(ss)-2, bisect_right(ss, station)-1))


def _at(edge, station):
    i = _segment(edge, station)
    s = edge["s_m"]
    a, b = edge["samples"][i:i+2]
    if station <= s[i]+EPS:
        return a
    if station >= s[i+1]-EPS:
        return b
    t = (station-s[i])/(s[i+1]-s[i])
    return [None if x is None or y is None else x+t*(y-x) for x, y in zip(a, b)]


def _tangent(edge, station):
    i = _segment(edge, station)
    a, b = edge["samples"][i:i+2]
    dx, dy = b[0]-a[0], b[1]-a[1]
    length = hypot(dx, dy)
    return dx/length, dy/length


def _cells(a, b, radius=0.):
    # The spans are local samples. Use an unbounded lattice for regional builds.
    for x in range(floor((min(a[0], b[0])-radius)/CELL_M),
                   floor((max(a[0], b[0])+radius)/CELL_M)+1):
        for y in range(floor((min(a[1], b[1])-radius)/CELL_M),
                       floor((max(a[1], b[1])+radius)/CELL_M)+1):
            yield x, y


def _near(index, a, b, radius):
    seen = set()
    for cell in _cells(a, b, radius):
        for key in index.get(cell, ()):
            if key not in seen:
                seen.add(key)
                yield key


def _along(edge, i, point):
    a, b = edge["samples"][i:i+2]
    dx, dy = b[0]-a[0], b[1]-a[1]
    t = ((point[0]-a[0])*dx+(point[1]-a[1])*dy)/(dx*dx+dy*dy)
    s = edge["s_m"]
    return s[i]+max(0., min(1., t))*(s[i+1]-s[i])


def _order(a, b):
    """Infer order only from compatible structural evidence, never height alone."""
    rank = {"bridge": 1, "ground": 0, "tunnel": -1}
    difference = rank[a["structure"]]-rank[b["structure"]]
    layer = a["layer"]-b["layer"]
    if difference * layer < 0:
        return None, "contradictory_tags"
    if difference:
        return (a if difference > 0 else b), "structure"
    if layer and a["structure"] != "ground":
        return (a if layer > 0 else b), "layer"
    return None, "unknown_order"


def _range(edge, station, half):
    s = edge["s_m"]
    lo, hi = max(0., station-half), min(s[-1], station+half)
    return [lo, *s[bisect_right(s, lo):bisect_left(s, hi)], hi]


def _envelope(edge, stations, sign):
    """Lowest underside datum or highest vehicle datum over a crossing footprint."""
    values = []
    for s in stations:
        _, _, z, width, crossfall = _at(edge, s)
        if z is None:
            return None
        values.append(z+sign*abs(crossfall)*(width/2+_margin(edge)))
    return max(values) if sign > 0 else min(values)


@dataclass
class _Limit:
    # Clearance is the difference between the upper and lower reference
    # heights, less the upper slab and bed. The lower bore includes lining.
    a: dict
    sa: float
    b: object
    sb: object
    row: dict
    upper: object
    first: list
    second: list

    def evaluate(self):
        a, b = self.a, self.b
        za = _at(a, self.sa)[2]
        zb = _at(b, self.sb)[2] if b else self.row["z_b_m"]
        if za is None or zb is None:
            return None, "unresolved", "missing_height"
        if self.upper is None:
            if self.row["order_basis"] == "level_crossing":
                if abs(za-zb) <= .05:
                    return None, "at_grade", "level_crossing"
                return None, "conflict", "crossing_step"
            return None, "unresolved", self.row["order_basis"]
        sign = -1 if self.upper == a["id"] else 1
        low = _envelope(a, self.first, sign)
        high = _envelope(b, self.second, -sign) if b else zb
        if low is None or high is None:
            return None, "unresolved", "missing_height"
        upper = a if sign == -1 else b
        gap = sign*(high-low)-(_depth(upper) if upper else 0.)
        if gap + EPS < self.row["required_m"]:
            return gap, "conflict", "insufficient_clearance"
        if self.row["kind"] == "water" and a["structure"] != "bridge":
            reason = "unknown_bed" if a["structure"] == "tunnel" else "unknown_water_crossing"
            return gap, "unresolved", reason
        return gap, "clear", "estimated_clearance"

    def report(self):
        gap, status, reason = self.evaluate()
        if status == "clear" and self.row.get("status") == "conflict":
            status, reason = "repaired", "inferred_profile_adjusted"
        self.row.update(clearance_m=gap, status=status, reason=reason, z_a_m=_at(self.a, self.sa)[2])
        if self.b:
            self.row["z_b_m"] = _at(self.b, self.sb)[2]
        return self.row


def _cross(a, sa, b, sb, overlap=False):
    p, q = _at(a, sa), _at(b, sb)
    kind = "road_rail" if a["network"] != b["network"] else a["network"]+"_"+b["network"]
    upper, basis = _order(a, b)
    lower = (b if upper is a else a) if upper else None
    if (kind == "road_rail" and not overlap and a["structure"] == b["structure"] == "ground"
            and a["layer"] == b["layer"] and any(e.get("level_crossing") is True or
                e["attrs"].get("railway") == "level_crossing" for e in (a, b))):
        basis = "level_crossing"
    u, v = _tangent(a, sa), _tangent(b, sb)
    sine = abs(u[0]*v[1]-u[1]*v[0])
    cosine = abs(u[0]*v[0]+u[1]*v[1])
    ra, rb = p[3]/2+_margin(a), q[3]/2+_margin(b)
    # Shallow crossings need a longer clearance interval on both alignments.
    # For parallel overlap screen the entire shared spans conservatively.
    half_a = (rb+cosine*ra)/sine if sine > EPS else a["s_m"][-1]
    half_b = (ra+cosine*rb)/sine if sine > EPS else b["s_m"][-1]
    row = dict(id=_id("cx_", a["id"], b["id"], round(sa, 3), round(sb, 3)),
               a=a["id"], b=b["id"], s_a_m=sa, s_b_m=sb, kind=kind,
               x=(p[0]+q[0])/2, y=(p[1]+q[1])/2, order_basis=basis,
               upper=upper["id"] if upper else None, lower=lower["id"] if lower else None,
               required_m=_opening(lower) if lower else None, overlap=overlap)
    return _Limit(a, sa, b, sb, row, row["upper"], _range(a, sa, half_a), _range(b, sb, half_b))


def _shared(a, sa, b, sb):
    if a["network"] != b["network"]:
        return False
    for x, s in (("a", 0.), ("b", a["s_m"][-1])):
        for y, t in (("a", 0.), ("b", b["s_m"][-1])):
            if a[x] == b[y] and abs(sa-s) < EPS and abs(sb-t) < EPS:
                return True
    return False


def _pairs(edges, index):
    """Find exact crossings and separate stacked strips with overlapping widths."""
    hits, overlaps = defaultdict(dict), {}
    for key, edge in edges.items():
        for i, (p, q) in enumerate(zip(edge["samples"], edge["samples"][1:])):
            radius = max(p[3], q[3])/2+_margin(edge)
            for other, j in _near(index, p, q, radius):
                if key == other:
                    continue
                a, b = edges[other], edge
                u, v = a["samples"][j:j+2]
                margin = radius+max(u[3], v[3])/2+_margin(a)
                if (max(u[0], v[0])+margin < min(p[0], q[0]) or max(p[0], q[0])+margin < min(u[0], v[0])
                        or max(u[1], v[1])+margin < min(p[1], q[1]) or max(p[1], q[1])+margin < min(u[1], v[1])):
                    continue
                point = _intersection(u, v, p, q)
                if point is not None:
                    sa, sb = _along(a, j, point), _along(b, i, point)
                    if not _shared(a, sa, b, sb):
                        hits[other, key][round(sa, 5), round(sb, 5)] = sa, sb
                    continue
                if (other, key) in hits or (a["structure"] == b["structure"] and a["layer"] == b["layer"]):
                    continue
                if a["network"] == b["network"] and {a["a"], a["b"]} & {b["a"], b["b"]}:
                    continue
                # A carrier can run alongside a lower road with no centerline crossing.
                for point in (p, q, u, v):
                    sa, sb = _along(a, j, point), _along(b, i, point)
                    first, second = _at(a, sa), _at(b, sb)
                    gap = hypot(first[0]-second[0], first[1]-second[1])
                    if gap < margin-EPS and (gap, sa, sb) < overlaps.get((other, key), (margin,)):
                        overlaps[other, key] = gap, sa, sb
            for cell in _cells(p, q, radius):
                index[cell].append((key, i))
    for (a, b), matches in sorted(hits.items()):
        for sa, sb in sorted(matches.values()):
            yield _cross(edges[a], sa, edges[b], sb)
    for (a, b), (_, sa, sb) in sorted(overlaps.items()):
        if (a, b) not in hits:
            yield _cross(edges[a], sa, edges[b], sb, True)


def _surface_limits(edge, surface):
    """Probe the center and both sides. Keep adjacent samples for validating repairs."""
    tunnel = edge["structure"] == "tunnel"
    ground = edge["structure"] == "ground"
    owner = edge["id"]
    length = edge["s_m"][-1]
    count = max(1, ceil(length / 5.))
    for i in range(count+1):
        s = length*i/count
        x, y, _, width, _ = _at(edge, s)
        dx, dy = _tangent(edge, s)
        half = width/2+_margin(edge)
        samples = [surface(x+dy*t, y-dx*t) for t in ((0.,) if ground else (0., -half, half))]
        for kind in ("terrain", "water"):
            wet = kind == "water"
            values = [v.get("level_m" if wet else "ground_m") for v in samples if bool(v.get("water")) == wet]
            if not values or (not wet and (ground or min(s, length-s) < 5.)):
                continue  # The final mesh handles portal cuts and abutments.
            z = None if None in values else (min(values) if tunnel else max(values))
            row = dict(id=_id("cx_", owner, kind, round(s, 3)), a=owner, b=None,
                       s_a_m=s, s_b_m=None, kind=kind, x=x, y=y,
                       upper=kind if tunnel else owner, lower=owner if tunnel else kind,
                       z_b_m=z, order_basis=edge["structure"],
                       required_m=_opening(edge) if tunnel else (.05 if wet else 0.))
            yield _Limit(edge, s, None, None, row, row["upper"], [s], [])


def _summarize(limits):
    """Expose the most restrictive sample of each continuous surface check."""
    previous, worst, last = None, None, 0.
    for limit in limits:
        row = limit.report()
        if limit.b:
            yield row
            continue
        key = row["a"], row["kind"], row["status"], row["reason"]
        if previous != key or row["s_a_m"] > last+5.+EPS:
            if worst:
                yield worst
            worst = row
        elif row["clearance_m"] is not None and row["clearance_m"] < worst["clearance_m"]:
            worst = row
        previous, last = key, row["s_a_m"]
    if worst:
        yield worst


def _grade_safe(edge, left, right):
    # Match network_fit diagnostics. Protect the chords on both sides of the edit.
    grade, rate = GRADE[edge["network"]], GRADE_RATE[edge["network"]]
    s, samples = edge["s_m"], edge["samples"]
    earlier = None
    for i in range(left-1, right+1):
        h, k = samples[i][2], samples[i+1][2]
        if h is None or k is None:
            return False
        ds = s[i+1]-s[i]
        slope = (k-h)/ds
        if (abs(slope) > grade+EPS or (earlier is not None
                and abs(earlier-slope) > rate*(s[i+1]-s[i-1])/2+EPS)):
            return False
        earlier = slope
    return True


def _trial(edge, station, change, target, affected):
    """Try one smooth adjustment between locked chords. Reject any collateral loss."""
    s = edge["s_m"]
    i = bisect_left(s, station)
    left, right = max(1, i-1), min(len(s)-2, i)
    basis = edge["basis"]
    while left > 1 and basis[left] == "inferred" and station-s[left] < 120.:
        left -= 1
    while right < len(s)-2 and basis[right] == "inferred" and s[right]-station < 120.:
        right += 1
    if not 1 <= left < right <= len(s)-2 or not s[left] < station < s[right]:
        return None
    points = edge["samples"]
    changes = []
    for j in range(left+1, right):
        if basis[j] != "inferred" or points[j][2] is None:
            return None
        t = ((s[j]-s[left])/(station-s[left]) if s[j] <= station
             else (s[right]-s[j])/(s[right]-station))
        old = points[j][2]
        new = round(old+change*t*t*(3.-2.*t), 3)
        if old != new:
            changes.append((j, old, new))
    if not changes:
        return None
    checks = []
    for other in affected:
        offsets = other.first if other.a is edge else other.second
        if offsets[-1] > s[left] and offsets[0] < s[right]:
            checks.append((other, other.evaluate()))
    try:
        for j, _, value in changes:
            points[j][2] = value
        if not _grade_safe(edge, left, right) or target.evaluate()[1] != "clear":
            return None
        for other, (gap, status, _) in checks:
            current, state, _ = other.evaluate()
            if (status == "unresolved" or (status == "clear" and state != "clear")
                    or (status == "conflict" and (current is None or current+EPS < gap))):
                return None
        return changes
    finally:
        for j, old, _ in changes:
            points[j][2] = old


def _repair(limits):
    affected = defaultdict(list)
    failed = []
    for limit in limits:
        row = limit.report()
        affected[row["a"]].append(limit)
        if limit.b:
            affected[row["b"]].append(limit)
        if row["status"] == "conflict" and row["upper"] is not None and limit.b:
            failed.append(limit)
    for target in failed:
        row = target.row
        gap, state, _ = target.evaluate()
        if state != "conflict":
            continue
        delta = row["required_m"]-gap
        if delta > 4.:
            continue  # A new crossing order or route needs separate review.
        candidates = []
        for edge, s in ((target.a, target.sa), (target.b, target.sb)):
            above = row["upper"] == edge["id"]
            if edge["structure"] != ("bridge" if above else "tunnel"):
                continue
            for factor in (1., 1.25, 1.5):
                amount = (1 if above else -1)*min(4., delta*factor+.03)
                changes = _trial(edge, s, amount, target, affected[edge["id"]])
                if changes:
                    candidates.append((sum(abs(z-old) for _, old, z in changes), edge["id"], changes, edge))
                    break
        if candidates:
            _, key, changes, edge = min(candidates, key=lambda x: x[:2])
            for i, _, z in changes:
                edge["samples"][i][2] = z
            yield dict(edge=key, crossing=row["id"], method="inferred_grade",
                       before_m=gap, after_m=target.evaluate()[0], changes=changes)


def _rail_groups(edges, index):
    """Pair sustained parallel runs of one line. A group conveys no connectivity."""
    rail = {k: e for k, e in edges.items() if e["network"] == "rail"}
    groups = {k: k for k in rail}

    def first(key):
        while groups[key] != key:
            groups[key] = groups[groups[key]]
            key = groups[key]
        return key

    def union(a, b):
        x, y = sorted((first(a), first(b)))
        groups[y] = x

    labels, ports = {}, defaultdict(list)
    for k, e in rail.items():
        attrs = e["attrs"]
        line = attrs.get("name") or attrs.get("name:en") or attrs.get("ref")
        labels[k] = (line or e["owner"], attrs.get("operator"), attrs.get("railway"),
                     attrs.get("gauge"), e["layer"], e["structure"])
        ports[e["a"]].append((k, 0))
        ports[e["b"]].append((k, -1))
    for pair in ports.values():
        if len(pair) != 2:
            continue
        (a, i), (b, j) = pair
        if labels[a] == labels[b]:
            p, q = rail[a]["samples"][i], rail[b]["samples"][j]
            if p[2] is not None and p[:3] == q[:3]:
                union(a, b)
    chains = {k: first(k) for k in rail}
    for k, e in rail.items():
        length = e["s_m"][-1]
        if length < 6 or e["attrs"].get("service") in ("yard", "siding", "spur", "crossover"):
            continue
        hits = defaultdict(list)
        n = ceil(length/5.)
        for i in range(n):
            s = length*(i+.5)/n
            point = _at(e, s)
            if point[2] is None:
                continue
            u = _tangent(e, s)
            nearby = {}
            for key, j in _near(index, point, point, 5.5):
                if (key not in rail or labels[k] != labels[key] or chains[k] == chains[key]
                        or (length, k) > (rail[key]["s_m"][-1], key)):
                    continue
                other = rail[key]
                if other["attrs"].get("service") in ("yard", "siding", "spur", "crossover"):
                    continue
                t = _along(other, j, point)
                x, y, z, _, _ = _at(other, t)
                if z is None or abs(z-point[2]) > .3:
                    continue
                dx, dy = x-point[0], y-point[1]
                v = _tangent(other, t)
                if abs(dx*u[0]+dy*u[1]) > .75 or abs(u[0]*v[0]+u[1]*v[1]) < .985:
                    continue
                nearby[key] = dx*u[1]-dy*u[0]
            for other, offset in nearby.items():
                hits[other].append(offset)
        for other, offsets in hits.items():
            if (len(offsets) >= .7*n and min(map(abs, offsets)) >= 3.2
                    and max(map(abs, offsets)) <= 5.5 and max(offsets)-min(offsets) <= .7):
                union(k, other)

    members = defaultdict(list)
    for key in rail:
        members[first(key)].append(key)
    for key, ids in members.items():
        e = rail[key]
        yield dict(id=_id("rg_", *ids), members=ids, tracks=len({chains[k] for k in ids}),
                   layer=e["layer"], structure=e["structure"], basis="candidate")


def _supports(edges, index, surface, issues):
    """Reserve trial columns away from other envelopes, neighboring columns and water."""
    used = defaultdict(list)
    radius = RADIUS_M + MARGIN_M

    def trial(edge, s):
        x, y, z, width, crossfall = _at(edge, s)
        if z is None or width < 2*RADIUS_M:
            return
        for key, i in _near(index, (x, y), (x, y), radius):
            if key == edge["id"]:
                continue
            other = edges[key]
            a, b = other["samples"][i:i+2]
            if distance((x, y), a, b) < max(a[3], b[3])/2+radius+_margin(other):
                return
        if any(hypot(x-u, y-v) < 5. for u, v in _near(used, (x, y), (x, y), 5.)):
            return
        foot = []
        for dx, dy in ((0, 0), (-1, -1), (-1, 1), (1, 1), (1, -1)):
            ground = surface(x+dx*RADIUS_M, y+dy*RADIUS_M)
            if ground.get("water") or ground.get("ground_m") is None:
                return
            foot.append(ground["ground_m"])
        top = z-_depth(edge)
        if top-abs(crossfall)*RADIUS_M-max(foot) < 2.:
            return
        used[floor(x/CELL_M), floor(y/CELL_M)].append((x, y))
        return dict(edge=edge["id"], x=x, y=y, s_m=s, foot_m=foot[0],
                    top_m=top, width_m=2*RADIUS_M, basis="candidate")

    for edge in edges.values():
        if edge["structure"] != "bridge":
            continue
        length = edge["s_m"][-1]
        gap = None
        count = ceil(length/22.)
        for i in range(1, count):
            target = length*i/count
            for offset in (0., -2., 2., -4., 4., -6., 6.):
                s = target + offset
                if 2. <= s <= length-2.:
                    support = trial(edge, s)
                    if support:
                        gap = None
                        yield support
                        break
            else:
                if gap is None:
                    x, y = _at(edge, target)[:2]
                    gap = dict(edge=edge["id"], x=x, y=y, code="support_review",
                               crossing=None, s_m=target, span_count=0)
                    issues.append(gap)
                gap["end_m"] = target
                gap["span_count"] += 1


def solve(nodes, edges, surface):
    """Screen all approaches together. Mutate only inferred interior height samples."""
    keys = {node["id"] for node in nodes}
    ordered = {edge["id"]: edge for edge in sorted(edges, key=lambda e: e["id"])}
    if len(keys) != len(nodes) or len(ordered) != len(edges):
        raise ValueError("Duplicate network ID")
    for edge in ordered.values():
        ss = edge["s_m"]
        if (edge["a"] not in keys or edge["b"] not in keys or len(ss) < 2
                or len(ss) != len(edge["samples"]) or len(ss) != len(edge["basis"])
                or ss[0] != 0 or any(not isfinite(t) or t <= s for s, t in zip(ss, ss[1:]))):
            raise ValueError("Invalid fitted alignment")
        samples = edge["samples"]
        if (any(len(p) != 5 or not all(isfinite(c) for c in (p[0], p[1], p[3], p[4]))
                or p[3] <= 0 or (p[2] is not None and not isfinite(p[2])) for p in samples)
                or any(p[:2] == q[:2] for p, q in zip(samples, samples[1:]))):
            raise ValueError("Invalid transport sample")
    index = defaultdict(list)
    limits = list(_pairs(ordered, index))
    for edge in ordered.values():
        limits.extend(_surface_limits(edge, surface))
    repairs = list(_repair(limits))
    crossings = list(_summarize(limits))
    issues = [dict(code=row["reason"], edge=row["a"], x=row["x"], y=row["y"], crossing=row["id"])
              for row in crossings if row["status"] in ("conflict", "unresolved")]
    return dict(crossings=crossings, repairs=repairs, rail_groups=list(_rail_groups(ordered, index)),
                supports=list(_supports(ordered, index, surface, issues)), issues=issues)
