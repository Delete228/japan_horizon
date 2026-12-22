# SPDX-License-Identifier: GPL-3.0-only
"""Screen alternate supports for a complete failed span in the local metric frame.

These proposals reserve space in Stage 9. Stage 10 must verify the actual
structure against the finished driving mesh before placing it in a scene.
"""

from collections import Counter, defaultdict
from math import ceil, dist, isfinite

import network_cross as cross
from environment_checks import distance
from viaducts import RADIUS_M, MARGIN_M


# Pilot assumptions for game geometry. Stock pitch is at most 22 m with ±6 m
# adjustment, so adjacent stations may already be up to 34 m apart.
PITCH_M = 22.
NORMAL_M = 34.
LONG_M = 44.
END_M = 28.
MIN_M = 5.
CAP_DEPTH_M = .85
CAP_HALF_M = .6
RANK = ("shift", "offset", "shared", "portal", "span")


def _gap(a, b, p, q):
    if a == b:
        return distance(a, p, q)
    if p == q:
        return distance(p, a, b)
    if cross._intersection(a, b, p, q):
        return 0.
    return min(distance(a, p, q), distance(b, p, q), distance(p, a, b), distance(q, a, b))


def _inside(point, vertices):
    sides = [(b[0]-a[0])*(point[1]-a[1]) - (b[1]-a[1])*(point[0]-a[0])
             for a, b in zip(vertices, vertices[1:]+vertices[:1])]
    return min(sides) >= 0 or max(sides) <= 0


class _Sites:
    """Index swept transport and occupied foundations. Never change existing columns."""

    def __init__(self, data, surface):
        self.surface = surface
        self.obstacles = defaultdict(list)
        self.reserved = defaultdict(list)
        self.edges = {e["id"]: e for e in data["edges"]}
        self.peers = {}
        self.bearings = defaultdict(list)
        for edge in self.edges.values():
            extra = cross._margin(edge)
            points = edge["samples"]
            for i, (p, q) in enumerate(zip(points, points[1:])):
                width = max(p[3], q[3])/2+extra
                allowance = max(abs(p[4]), abs(q[4]))*width
                floor, roof = -float("inf"), float("inf")
                if p[2] is not None and q[2] is not None:
                    floor = min(p[2], q[2])-cross._depth(edge)-allowance
                    roof = max(p[2], q[2])+cross._opening(edge)+allowance
                self._obstacle((p, q), width, floor, roof, edge["id"], i)
        for patch in data.get("junctions", {}).get("patches", ()):
            for tri in patch["triangles"]:
                ps = tuple(patch["vertices_m"][i] for i in tri)
                self._obstacle(ps, 0., min(p[2] for p in ps)-cross.ROAD_DEPTH_M,
                               max(p[2] for p in ps)+cross.HEADROOM_M)
        for group in data["checks"].get("rail_groups", ()):
            if group["structure"] == "bridge" and group["tracks"] >= 2:
                for member in group["members"]:
                    self.peers[member] = sorted(k for k in group["members"] if k != member)
        for site in data["checks"]["supports"]:
            self.bearings[site["edge"]].append(site)
            pos = (site["x"], site["y"])
            self.reserve(pos, pos, RADIUS_M)
            if "cap_m" in site:
                self.reserve(*site["cap_m"], CAP_HALF_M)

    def _obstacle(self, points, width, floor, roof, key=None, index=0):
        lo = (min(p[0] for p in points), min(p[1] for p in points))
        hi = (max(p[0] for p in points), max(p[1] for p in points))
        row = (lo, hi, points, width, floor, roof, key, index)
        for cell in cross._cells(lo, hi, width):
            self.obstacles[cell].append(row)

    def reserve(self, a, b, width):
        for cell in cross._cells(a, b, width):
            self.reserved[cell].append((tuple(a), tuple(b), width))

    def available(self, a, b, radius, low, high, attached, borrowed=None):
        """Check a vertical column or a whole horizontal beam against other surfaces."""
        delta = max(radius+MARGIN_M, MIN_M if a == b else 0.)
        for p, q, r in cross._near(self.reserved, a, b, delta):
            if p == q == borrowed:
                continue
            margin = MIN_M if p == q and a == b else radius+r+MARGIN_M
            if _gap(a, b, p, q) < margin:
                return False
        left, right = min(a[0], b[0]), max(a[0], b[0])
        south, north = min(a[1], b[1]), max(a[1], b[1])
        seen = set()
        for cell in cross._cells(a, b, delta):
            for item in self.obstacles.get(cell, ()):
                lo, hi, points, width, floor, roof, key, i = item
                limit = radius+MARGIN_M+width
                if (roof < low-.1 or floor > high+.1 or hi[0] < left-limit or lo[0] > right+limit
                        or hi[1] < south-limit or lo[1] > north+limit):
                    continue
                if id(item) in seen:
                    continue
                seen.add(id(item))
                if key in attached:
                    # Ignore only the local bearing. A looping alignment can
                    # pass under its own bridge elsewhere.
                    s = self.edges[key]["s_m"]
                    if s[i]-limit <= attached[key] <= s[i+1]+limit:
                        continue
                if len(points) == 2:
                    if _gap(a, b, *points) < limit:
                        return False
                elif (_inside(a, points) or _inside(b, points) or
                      any(_gap(a, b, p, q) < limit for p, q in zip(points, points[1:]+points[:1]))):
                    return False
        return True

    def post(self, edge, station, position, top, method):
        x, y = position
        if not self.available(position, position, RADIUS_M, -float("inf"), top,
                              {edge["id"]: station}):
            return None
        heights = []
        for dx in (0, -1, 1):
            for dy in (0, -1, 1):
                foot = self.surface(x+dx*RADIUS_M, y+dy*RADIUS_M)
                z = foot.get("ground_m")
                if foot.get("water") or z is None or not isfinite(z) or top-z < 2.:
                    return None
                heights.append(z)
        if max(heights)-min(heights) > 1.:
            return None
        return dict(edge=edge["id"], s_m=station, x=x, y=y, width_m=RADIUS_M*2,
                    foot_m=heights[0], top_m=top, basis="candidate", method=method)

    def cap(self, a, b, top, attached, borrowed=None):
        floor = top-CAP_DEPTH_M
        if not self.available(a, b, CAP_HALF_M, floor, top, attached, borrowed):
            return False
        # A cap may cross water, but must stay above the water and terrain.
        span = dist(a, b)
        steps = ceil(span)
        dx, dy = (b[0]-a[0])/span, (b[1]-a[1])/span
        for i in range(steps+1):
            for offset in (0, -CAP_HALF_M, CAP_HALF_M):
                info = self.surface(a[0]+i*span/steps*dx+dy*offset, a[1]+i*span/steps*dy-dx*offset)
                height = info.get("level_m" if info.get("water") else "ground_m")
                if height is None or not isfinite(height) or height+.3 > floor:
                    return False
        return True

    def stations(self, edge, station, portal=False):
        """Return the cheapest available post and a fallback portal if needed."""
        x, y, z, width, slope = cross._at(edge, station)
        if z is None or width < RADIUS_M*2:
            return
        dx, dy = cross._tangent(edge, station)

        def offset(t):
            return x+t*dy, y-t*dx

        top = z-cross._depth(edge)
        if not portal:
            side = min(2., width/2-RADIUS_M-.05)
            for t in ([0., side, -side] if side > .3 else [0.]):
                method = "shift" if not t else "offset"
                post = self.post(edge, station, offset(t), top+t*slope-abs(slope)*RADIUS_M, method)
                if post:
                    yield dict(s=station, method=method, posts=[post])
                    break
            return
        if abs(slope)*width > .25:
            return
        top -= abs(slope)*width/2
        for half in (3., 4.5, 6., 7.5):
            if half < width/2 + RADIUS_M:
                continue
            a, b = offset(-half), offset(half)
            left = self.post(edge, station, a, top-CAP_DEPTH_M, "portal")
            if not left:
                continue
            right = self.post(edge, station, b, top-CAP_DEPTH_M, "portal")
            if right and self.cap(a, b, top, {edge["id"]:station}):
                left["cap_m"] = [list(a), list(b)]
                yield dict(s=station, method="portal", posts=[left, right], cap=left["cap_m"])
                break

    def shared(self, edge, low, high):
        """A matching adjacent railway can share an existing pier via a transverse cap."""
        for key in self.peers.get(edge["id"], ()):
            other = self.edges[key]
            for post in self.bearings[key]:
                if post.get("method"):
                    continue
                pos = post["x"], post["y"]
                points = edge["samples"]
                i = min(range(len(points)-1), key=lambda j: distance(pos, points[j], points[j+1]))
                s = cross._along(edge, i, pos)
                if not low+MIN_M <= s <= high-MIN_M:
                    continue
                x, y, z, w, slope = cross._at(edge, s)
                a = x, y
                if z is None or not 3.2 <= dist(a, pos) <= 5.5:
                    continue
                dx, dy = cross._tangent(edge, s)
                t = post["s_m"]
                u, v = cross._tangent(other, t)
                if abs(dx*u+dy*v) < .985 or abs(dx*(pos[0]-x)+dy*(pos[1]-y)) > .75:
                    continue
                underside = z-cross._depth(edge)-abs(slope)*w/2
                q = cross._at(other, t)
                if (q[2] is None or abs(underside-post["top_m"]) > .2 or
                        abs(q[2]-cross._depth(other)-post["top_m"]) > .01):
                    continue
                top = min(underside, post["top_m"])
                if (top-CAP_DEPTH_M-post["foot_m"] >= 2. and
                        self.cap(a, pos, top, {edge["id"]:s, key:t}, pos)):
                    yield dict(s=s, method="shared", posts=[], cap=[list(a), list(pos)],
                               source=key, source_s_m=t, cap_top_m=top)


def _space(candidate):
    for post in candidate["posts"]:
        p = post["x"], post["y"]
        yield p, p, RADIUS_M
    if "cap" in candidate:
        a, b = candidate["cap"]
        yield a, b, CAP_HALF_M


def _compatible(one, two):
    for a, b, radius in _space(one):
        for p, q, r in _space(two):
            if _gap(a, b, p, q) < (MIN_M if a == b and p == q else radius+r+MARGIN_M):
                return False
    return True


def _chain(rows, start, end, length, method):
    """Choose a complete sequence, checking both ends and every intermediate interval."""
    limit = LONG_M if method == "span" else NORMAL_M
    best = [(start, 0., [], False)]
    for row in [*rows, None]:
        s = row["s"] if row else end
        choices = {}
        for prev, cost, path, used in reversed(best):
            span = s-prev
            if span > limit:
                break
            if span < MIN_M:
                continue
            if (prev == 0. or s == length) and (span > END_M or (not path and not row)):
                # A virtual edge end is not evidence of an existing pier.
                continue
            score = cost + (span-PITCH_M)**2
            if row:
                score += 15*RANK.index(row["method"])
            selected = (used or span > NORMAL_M or (row is not None and row["method"] == method)
                        or (method == "span" and row is None and not path))
            if selected in choices and score >= choices[selected][0]:
                continue
            if row and any(not _compatible(item, row) for item in path):
                continue
            choices[selected] = score, path+[row] if row else path
        if row is None:
            return choices[True][1] if True in choices else None
        for selected, choice in choices.items():
            best.append((s, *choice, selected))


def _plans(sites, issue, edge):
    """Search around each failed nominal station. No partial gap is published."""
    length = edge["s_m"][-1]
    bearings = [b["s_m"] for b in sites.bearings[edge["id"]]]
    first, last = issue["s_m"], issue["end_m"]
    low = max((s for s in bearings if s < first), default=0.)
    high = min((s for s in bearings if s > last), default=length)
    count = issue["span_count"]
    if not 0 < first <= last < length or count < 1 or (first == last) != (count == 1):
        raise ValueError("Invalid support gap")
    begin = cross._segment(edge, low)
    finish = cross._segment(edge, high)
    if any(p[2] is None for p in edge["samples"][begin:finish+2]):
        return {}
    rows = list(sites.shared(edge, low, high))
    step = (last-first)/max(1, count-1)
    for i in range(count):
        for offset in (0., -1., 1., -3., 3., -5., 5., -7., 7., -9., 9.):
            s = first+i*step+offset
            if low+MIN_M <= s <= high-MIN_M:
                options = list(sites.stations(edge, s))
                if not options and abs(offset) <= 7.:
                    options.extend(sites.stations(edge, s, portal=True))
                rows.extend(options)
    rows.sort(key=lambda r: (r["s"], RANK.index(r["method"])))
    options = {}
    for rank, method in enumerate(RANK):
        if method != "span" and not any(r["method"] == method for r in rows):
            continue
        choices = [r for r in rows if RANK.index(r["method"]) <= rank]
        plan = _chain(choices, low, high, length, method)
        if plan is None:
            continue
        stations = [low, *(p["s"] for p in plan), high]
        longest = max(t-s for s, t in zip(stations, stations[1:]))
        options[method] = dict(method=method, from_m=low, to_m=high,
                               longest_m=longest, stations=plan)
    return options


def repair(data, surface, choose=None):
    """Replace only fully covered support gaps. Preserve unrelated issues and prior sites."""
    checks = data["checks"]
    pending = [i for i in checks["issues"] if i["code"] == "support_review"]
    report = dict(before=len(pending), remaining=len(pending), added=0, methods={}, plans=[])
    if not pending:
        return report
    sites = _Sites(data, surface)
    new, solved = [], set()
    for issue in sorted(pending, key=lambda i: (i["edge"], i["s_m"])):
        edge = sites.edges[issue["edge"]]
        if edge["structure"] != "bridge":
            raise ValueError("Support review requires a bridge")
        proposals = _plans(sites, issue, edge)
        if not proposals:
            continue
        rank = [name for name in RANK if name in proposals]
        choice = None
        if choose and len(rank) > 1:
            facts = dict(_site=edge["id"], _station_m=issue["s_m"], network=edge["network"],
                         width="wide" if edge["width_m"] > 5. else "narrow",
                         gap="short" if issue["span_count"] == 1 else
                         "medium" if issue["span_count"] < 4 else "long",
                         parallel="yes" if sites.peers.get(edge["id"]) else "no",
                         plans={name:dict(peak_m=ceil(plan["longest_m"]),
                                          new_posts=sum(len(r["posts"]) for r in plan["stations"]))
                                for name,plan in proposals.items()})
            choice = choose(facts, list(rank))
        plan = proposals[choice if choice in rank else rank[0]]
        for row in plan["stations"]:
            for args in _space(row):
                sites.reserve(*args)
            new.extend(row["posts"])
        solved.add(id(issue))
        report["plans"].append(dict(plan, edge=edge["id"], s_m=issue["s_m"], alternatives=rank,
                                    basis="review" if choice in rank else "geometry"))
    checks["issues"] = [i for i in checks["issues"] if id(i) not in solved]
    checks["supports"].extend(new)
    report.update(remaining=len(pending)-len(solved), added=len(new),
                  methods=dict(Counter(p["method"] for p in report["plans"])))
    return report
