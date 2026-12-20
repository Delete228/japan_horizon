# SPDX-License-Identifier: GPL-3.0-only
"""A continuous, explicitly classified alternative to sparse rail survey bands."""

from collections import Counter, defaultdict
from heapq import heapify, heappop, heappush
import math
import re
from statistics import median

import carriageways
import rail_links
import rail_sites
import viaducts


VERSION = 1
# Display assumptions, never track standards or vehicle clearance limits.
GRADE = .045
MAX_BRACKET_M = 250
MAX_EXTENSION_M = 30
SEPARATION_M = 3.5
UNSUPPORTED_RISE_M = 7
RANK = {"observed": 0, "restored": 1, "estimated": 2}


def _spread(adj, seeds, rate):
    """Minimum seed value plus rate times along-track distance, per reachable node."""
    cost = dict(seeds)
    queue = [(value, key) for key, value in seeds.items()]
    heapify(queue)
    while queue:
        value, key = heappop(queue)
        if value > cost[key]:
            continue
        for other, distance in adj[key].items():
            candidate = value + rate*distance
            if candidate < cost.get(other, math.inf):
                cost[other] = candidate
                heappush(queue, (candidate, other))
    return cost


def _bounds(adj, anchors):
    high = _spread(adj, anchors, GRADE)
    low = _spread(adj, {k: -z for k, z in anchors.items()}, GRADE)
    return {k: -low[k] for k in high}, high


def _graph(runs, mx):
    adj, obs, points, paths = defaultdict(dict), defaultdict(list), {}, []
    for run in runs:
        feature = run["feature"]
        keys = []
        for lon, lat, z, along, ref in run["path"]:
            # Unverified and clipped samples are local to this piece alone.
            key = ref or f"piece:{len(paths)}:{len(keys)}"
            points[key] = (lon, lat, feature)
            adj.setdefault(key, {})
            if z is not None and math.isfinite(z):
                obs[key].append(z)
            if keys and keys[-1] != key:
                prev = keys[-1]
                x, y, _ = points[prev]
                distance = math.hypot((lon-x)*mx, (lat-y)*110950)
                adj[key][prev] = adj[prev][key] = max(distance, 1e-6)
            keys.append(key)
        paths.append(keys)
    return adj, obs, points, paths


def _guide_ends(adj, points, obs, terrain, features, mx, z, near, low, high):
    """Borrow parallel line evidence only as a prior at remote, unsupported ends."""
    nearby = defaultdict(list)

    def cell(k):
        x, y, _ = points[k]
        return math.floor(x*mx/16), math.floor(y*110950/16)

    def tangent(k):
        if not adj[k]:
            return (0, 0)
        x, y, _ = points[k]
        nx, ny, _ = points[next(iter(adj[k]))]
        u, v = (nx-x)*mx, (ny-y)*110950
        length = math.hypot(u, v) or 1
        return u/length, v/length

    def line(k):
        return viaducts._line_key(features[points[k][2]])

    def parallel(k):
        name = line(k)
        if not name[0] or name[-1] is None:
            return None
        x, y, _ = points[k]
        cx, cy = cell(k)
        u, v = tangent(k)
        candidates = []
        for i in range(cx-1, cx+2):
            for j in range(cy-1, cy+2):
                for other in nearby.get((i, j), ()):
                    px, py, fid = points[other]
                    if points[k][2] == fid or line(other) != name:
                        continue
                    dx, dy = (px-x)*mx, (py-y)*110950
                    a, b = tangent(other)
                    if (abs(a*u+b*v) > .96 and abs(dx*u+dy*v) <= 4
                            and 2 <= abs(dx*v-dy*u) <= 14):
                        candidates.append((math.hypot(dx, dy), z[other]))
        return min(candidates)[1] if candidates else None

    if len(near) == len(points):
        base = 0.
    else:
        elevations = [h for h in terrain.get("z_m") or [] if h is not None and math.isfinite(h)]
        base = median(elevations) if elevations else 0.
    for k in obs:
        nearby[cell(k)].append(k)
    for k, (lon, lat, _) in points.items():
        if k in near and (len(adj[k]) > 1 or near[k] <= MAX_EXTENSION_M):
            continue
        guide = parallel(k)
        if k in near:
            if guide is not None:
                z[k] = min(high[k], max(low[k], guide))
        else:
            ground = carriageways.ground(terrain, lon, lat)
            z[k] = guide if guide is not None else (base if ground is None else ground) + UNSUPPORTED_RISE_M


def _curve(a, b, length, left, right, t):
    """Cubic Hermite interpolation with monotone, grade-limited derivatives."""
    mean = (b-a)/length
    if abs(mean) < 1e-10:
        return a
    sign = 1 if mean > 0 else -1
    slope = abs(mean)
    # Bound all three quadratic Bezier derivative controls. Linear is always
    # feasible for endpoints inside the grade envelope.
    u, v = (min(GRADE, max(0, sign*m)) for m in (left, right))
    middle = 3*slope-u-v
    if middle < 0 or middle > GRADE:
        limit = 0 if middle < 0 else GRADE
        mix = (limit-slope)/(middle-slope)
        u, v = slope+(u-slope)*mix, slope+(v-slope)*mix
    return a + (b-a)*t*t*(3-2*t) + sign*length*t*(1-t)*((1-t)*u-t*v)


def _smooth(adj, z, obs, near):
    """Split at anchors and junctions. Traverse across way boundaries in either direction."""
    stops = {k for k in adj if k in obs or len(adj[k]) != 2}
    restored = {k for k, distance in near.items() if distance <= MAX_EXTENSION_M}

    def slope(end, inside, default, sign):
        neighbors = adj[end]
        if len(neighbors) == 1:
            return 0
        if len(neighbors) == 2:
            outside = next(k for k in neighbors if k != inside)
            if outside in obs:
                return sign*(z[end]-z[outside])/neighbors[outside]
        return default

    def extend(line, offsets, derivative):
        # Fade the tangent to level over the first 30 m of a free end.
        limit = min(MAX_EXTENSION_M, offsets[-1])
        for k, s in zip(line[1:], offsets[1:]):
            t = min(1., s/limit)
            z[k] = z[line[0]] + derivative*limit*t*(1-.5*t)

    for start in sorted(stops):
        for following, first in adj[start].items():
            if following in stops:
                continue
            line, offsets = [start, following], [0, first]
            while line[-1] not in stops:
                options = adj[line[-1]]
                nxt = next(k for k in options if k != line[-2])
                offsets.append(offsets[-1]+options[nxt])
                line.append(nxt)
            end, length = line[-1], offsets[-1]
            if end < start or (end == start and following > line[-2]):
                continue
            if start not in near:
                continue  # Keep the local terrain or parallel priors on unsupported paths.
            if start in obs and end in obs and length <= MAX_BRACKET_M:
                restored.update(line)
            mean = (z[end]-z[start])/length
            left = slope(start, following, mean, 1)
            right = slope(end, line[-2], mean, -1)
            if abs(mean) < 1e-9:
                if start in obs and end not in obs and len(adj[end]) == 1:
                    extend(line, offsets, left)
                    continue
                if end in obs and start not in obs and len(adj[start]) == 1:
                    extend(line[::-1], [length-s for s in reversed(offsets)], -right)
                    continue
            for k, s in zip(line[1:-1], offsets[1:-1]):
                z[k] = _curve(z[start], z[end], length, left, right, s/length)
    return restored


def _at_crossings(crossings, runs, paths, mx):
    """Use a segment interpolation, including on tracks without exact crossing samples."""
    by_feature = defaultdict(list)
    for run, keys in zip(runs, paths):
        by_feature[run["feature"]].append((run["path"], keys))
    for i, p in enumerate(crossings):
        if p["kind"] not in ("tracks", "elevated"):
            continue
        links = {}
        for role in ("a", "b"):
            for path, keys in by_feature.get(p[role], []):
                for j, (a, b) in enumerate(zip(path, path[1:])):
                    dx, dy = (b[0]-a[0])*mx, (b[1]-a[1])*110950
                    u, v = (p["lon"]-a[0])*mx, (p["lat"]-a[1])*110950
                    t = min(1., max(0., (u*dx+v*dy)/(dx*dx+dy*dy or 1)))
                    if math.hypot(u-t*dx, v-t*dy) < .001:
                        links[role] = (keys[j], keys[j+1], t)
                        break
                if role in links:
                    break
        if links:
            yield i, links


def _sample(link, z):
    a, b, t = link
    return z[a]*(1-t) + z[b]*t


def _order(p, links, features):
    if p["kind"] == "elevated":
        return "a" if "a" in links and p.get("evidence", {}).get("road_z_m") is not None else None
    if len(links) == 2:
        try:
            a, b = (int(features[p[k]]["attrs"]["layer"]) for k in ("a", "b"))
        except (KeyError, ValueError, TypeError):
            return None
        if a != b:
            return "a" if a > b else "b"


def _tag_order(crossing, features):
    """Infer a relative order only. The solver cannot use these tags as heights."""
    structures = []
    for role in ("a", "b"):
        tags = features[crossing[role]]["attrs"]
        level = tags.get("layer")
        if not isinstance(level, str) or not re.fullmatch(r"[+-]?[0-9]{1,2}", level):
            return
        layer = int(level)
        kind = carriageways._structure(tags)
        if kind == "bridge" and tags.get("bridge") in ("yes", "viaduct") and layer > 0:
            structures.append(layer)
        elif kind == "tunnel" and tags.get("tunnel") == "yes" and layer < 0:
            structures.append(layer)
        else:
            return
    if structures[0] != structures[1]:
        return "a" if structures[0] > structures[1] else "b"


def check_tags(model, crossings, features):
    """Resolve unknown order without moving a run or suppressing a profile conflict."""
    checks = model.get("checks", [])
    for check in checks:
        if check["order"] != "unknown":
            continue
        crossing = crossings[check["crossing"]]
        if crossing["kind"] not in ("elevated", "tracks"):
            continue
        upper = _tag_order(crossing, features)
        if upper:
            check.update(order="ordered", upper=upper, order_basis="structure-layers")
    if checks:
        stats = model["stats"]
        stats["order"] = dict(Counter(c["order"] for c in checks))
        stats["tag_order"] = sum(c.get("order_basis") == "structure-layers" for c in checks)


def _other(p, links, upper, z):
    if p["kind"] == "elevated":
        return p["evidence"]["road_z_m"]
    return _sample(links["b" if upper == "a" else "a"], z)


def _separate(adj, z, features, crossings, sites, obs):
    """Raise unsupported approaches for tagged order. Never override an accepted anchor."""
    limits = _spread(adj, {k: z[k] for k in obs}, GRADE)
    lifted = set()
    for _ in range(4):
        lifts = {}
        for i, links in sites:
            p = crossings[i]
            upper = _order(p, links, features)
            if not upper:
                continue
            required = _other(p, links, upper, z) + SEPARATION_M
            if _sample(links[upper], z) < required - 1e-6:
                for k in links[upper][:2]:
                    lifts[k] = max(lifts.get(k, -math.inf), required)
        if not lifts:
            break
        changed = False
        for k, value in _spread(adj, {k: -v for k, v in lifts.items()}, GRADE).items():
            raised = min(-value, limits.get(k, math.inf))
            if raised > z[k]+1e-8 and k not in obs:
                z[k] = raised
                lifted.add(k)
                changed = True
        if not changed:
            break
    return lifted


def solve(runs, features, terrain, bbox, crossings):
    mx = 111320*math.cos(math.radians((bbox[1]+bbox[3])/2))
    adj, obs, points, paths = _graph(runs, mx)
    anchors = {key: median(values) for key, values in obs.items()}
    near = _spread(adj, dict.fromkeys(obs, 0.), 1.)
    low, high = _bounds(adj, anchors)
    z = {k: (low[k]+high[k])/2 for k in high}
    _guide_ends(adj, points, obs, terrain, features, mx, z, near, low, high)
    restored = _smooth(adj, z, obs, near)
    # Project competing end priors and unsupported cycles back onto the grade
    # envelope. Compatible anchors remain unchanged, even at a shared turnout.
    lo, hi = _bounds(adj, z)
    z = {k: (lo[k]+hi[k])/2 for k in hi}
    sites = list(_at_crossings(crossings, runs, paths, mx))
    lifted = _separate(adj, z, features, crossings, sites, anchors)
    status = {}
    for key, value in z.items():
        if key in obs and all(abs(value-h) < 1e-8 for h in obs[key]):
            status[key] = "observed"
            z[key] = anchors[key]
        elif key in restored and key not in lifted and key not in obs:
            status[key] = "restored"
        else:
            status[key] = "estimated"

    lengths, counts = Counter(), Counter()
    changed = 0
    for run, keys in zip(runs, paths):
        output = []
        for (x, y, raw, s, ref), k in zip(run["path"], keys):
            label = status[k]
            if label == "observed" and raw is None:
                label = "restored"
            if raw is not None and label != "observed":
                changed += 1
            output.append([x, y, round(z[k], 6), s, label, ref])
            counts[label] += 1
        for a, b in zip(output, output[1:]):
            lengths[max(a[4], b[4], key=RANK.get)] += b[3]-a[3]
        run.update(path=output, width_m=viaducts.SINGLE_WIDTH_M, depth_m=viaducts.DEPTH_M)

    checks = []
    for i, links in sites:
        p = crossings[i]
        check = dict(crossing=i, order="unknown")
        for role, link in links.items():
            a, b, t = link
            label = status[a] if t < 1e-6 else status[b] if t > .999999 else max(status[a], status[b], key=RANK.get)
            check[role] = dict(z_m=round(_sample(link, z), 3), status=label)
        upper = _order(p, links, features)
        if upper:
            diff = _sample(links[upper], z) - _other(p, links, upper, z)
            check.update(upper=upper, order="review" if diff < SEPARATION_M-1e-5 else "ordered")
        checks.append(check)
    stats = dict(ways=len({r["feature"] for r in runs}), connectors=sum(r["connector"] for r in runs),
                 samples={k: counts[k] for k in RANK}, length_m=round(sum(lengths.values()), 3),
                 lengths_m={k: round(lengths[k], 3) for k in RANK}, adjusted=changed,
                 lifted=len(lifted), order=dict(Counter(c["order"] for c in checks)))
    return dict(version=VERSION, runs=runs, checks=checks, stats=stats)


def build(root, result):
    runs, warnings = rail_links.build(root, result["features"], result["bbox"])
    model = solve(runs, result["features"], result["terrain"], result["bbox"], result["crossings"])
    model["stats"]["piers"] = rail_sites.add(runs, result["features"], result["terrain"], result["bbox"])
    result["reconstruction"] = model
    result["warnings"] = list(dict.fromkeys(result["warnings"]+warnings))
