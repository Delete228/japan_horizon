# SPDX-License-Identifier: GPL-3.0-only
"""Trim complete incidents together, then compile one road patch per physical node.

All coordinates are local east, north, up in meters. Input edge samples stay
unchanged. A turn is a lane reference, never a second pavement surface.
"""

from collections import defaultdict
from hashlib import sha256
import math
import re


def _id(prefix, key):
    return prefix+"_"+sha256(key.encode()).hexdigest()[:24]


def _mm(value):
    return math.copysign(math.floor(abs(value)*1000+.5)/1000, value) if abs(value) >= .0005 else 0.


def _unit(dx, dy):
    size = math.hypot(dx, dy)
    if size < 1e-8:
        raise ValueError("collapsed_direction")
    return dx/size, dy/size


def _direction(a, b):
    return _unit(b[0]-a[0], b[1]-a[1])


def _heading(u):
    return _mm(math.degrees(math.atan2(*u)) % 360) % 360


def _axis(heading):
    return math.sin(math.radians(heading)), math.cos(math.radians(heading))


def _offset(p, u, t):
    return [_mm(p[0]+u[1]*t), _mm(p[1]-u[0]*t), _mm(p[2]+p[4]*t)]


def _tangents(points):
    along = [_direction(a, b) for a, b in zip(points, points[1:])]
    return [_axis(_heading(along[0])),
            *[_unit(a+c, b+d) for (a, b), (c, d) in zip(along, along[1:])],
            _axis(_heading(along[-1]))]


def _cuts(arms):
    """Push each cross section beyond the adjacent approaches' inner corners."""
    plan = []
    for edge, side in arms:
        points = edge["samples"]
        a, b = (points[-1], points[-2]) if side else points[:2]
        ux, uy = _direction(a, b)
        plan.append((math.atan2(uy, ux), edge["id"], side, a[3]/2))
    plan.sort()
    trims = {(e, side): max(.5, .7*half) for _, e, side, half in plan}
    for (u, a, sa, wa), (v, b, sb, wb) in zip(plan, plan[1:]+plan[:1]):
        gap = (v-u) % math.tau
        if gap >= math.pi:
            continue
        if gap < .0001:
            raise ValueError("coincident_arms")
        for key, own, other in (((a, sa), wa, wb), ((b, sb), wb, wa)):
            trims[key] = max(trims[key], (other + own*math.cos(gap))/math.sin(gap) + .15)
    return trims


def _trim(edge, cuts):
    stations, points = edge["s_m"], edge["samples"]
    first, last = cuts[0], stations[-1]-cuts[1]
    if last-first < .005:
        raise ValueError("short_run")

    def sample(s):
        for a, b, p, q in zip(stations, stations[1:], points, points[1:]):
            if a <= s <= b and b > a:
                return [x+(y-x)*(s-a)/(b-a) for x, y in zip(p, q)]
        raise ValueError("missing_station")

    return [sample(first), *(p for s, p in zip(stations, points)
                             if first+.005 < s < last-.005), sample(last)]


def _reverse(points):
    return [[x, y, z, width, -fall] for x, y, z, width, fall in reversed(points)]


def _snap(a, b, u, v):
    # A millimeter of quantization can leave adjacent strips oscillating.
    # Vary each half-width by at most 3 mm to close the shared edge exactly.
    options = [0, .001, -.001, .002, -.002, .003, -.003]
    candidates = {}
    for delta in options:
        width = _mm(a[3]+delta)
        point = _offset(a, u, width/2)
        candidates.setdefault(tuple(point[:2]), (width, point[2]))
    for delta in options:
        width = _mm(b[3]+delta)
        point = _offset(b, v, -width/2)
        if tuple(point[:2]) in candidates:
            target, z = candidates[tuple(point[:2])]
            new_z = _mm(b[2]+z-point[2])
            if _mm(new_z-b[4]*width/2) != z:
                continue
            a[3] = target
            b[3] = width
            b[2] = new_z
            return True
    return False


def _directed(points, forward, backward, snap=False):
    """Fit neighboring strip centers to their common right edge (left-hand traffic).

    Each offset trajectory has its own tangent. Recomputing the right seam from
    the original axis alone would leave slivers on curves and width changes.
    Solve the two offsets together on the Studio millimeter lattice.
    """
    axes = _tangents(points)
    left, right = [], []
    for p, tangent in zip(points, axes):
        w = _mm(p[3]*forward/(forward+backward))
        other = _mm(p[3]-w)
        p = [*map(_mm, p[:3]), p[3], round(p[4], 6)] if snap else [*p[:4], round(p[4], 6)]
        left.append([*_offset(p, tangent, -other/2), w, p[4]])
        right.append([*_offset(p, tangent, w/2), other, p[4]])

    for step in range(12):
        complete = True
        axes = [(-u, -v) for u, v in reversed(_tangents(right[::-1]))]
        for i, (u, v) in enumerate(zip(_tangents(left), axes)):
            a, b = left[i], right[i]
            a[3] = _mm(points[i][3]*forward/(forward+backward))
            b[3] = _mm(points[i][3]-a[3])
            p, q = _offset(a, u, a[3]/2), _offset(b, v, -b[3]/2)
            if p == q or _snap(a, b, u, v):
                continue
            complete = False
            for k in range(3):
                diff = round((q[k]-p[k])*1000)
                share = diff//2 + (step % 2)*(diff % 2)
                a[k] = _mm(a[k]+share/1000)
                b[k] = _mm(b[k]-(diff-share)/1000)
        if complete:
            return left, _reverse(right)
    # On short arcs, rounding before the lateral offset instead of after
    # can choose a neighboring lattice point and prevent oscillation.
    if not snap:
        return _directed(points, forward, backward, True)
    raise ValueError("unmatched_center_seam")


def _layout(edge, points):
    lanes, direction = edge["lanes"], edge["direction"]
    if edge["network"] == "rail":
        return [("forward", 1, points)]
    if direction == "forward":
        return [(direction, lanes, points)]
    if direction == "reverse":
        return [(direction, lanes, _reverse(points))]
    if direction != "both":
        raise ValueError("unknown_direction")
    tags = edge["attrs"]
    forward, backward = (str(tags.get(k, "")) for k in ("lanes:forward", "lanes:backward"))
    f = int(forward) if forward.isdecimal() else None
    b = int(backward) if backward.isdecimal() else None
    if f is None:
        f = lanes-b if b is not None else lanes//2
    if b is None:
        b = lanes-f
    if f < 1 or b < 1 or f+b != lanes:
        f, b = max(1, lanes//2), max(1, lanes-lanes//2)
    left, right = _directed(points, f, b)
    return [("forward", f, left), ("reverse", b, right)]


def _port(key, network, level, p, a, b):
    direction = _direction(a, b)
    grade = (b[2]-a[2])/math.dist(a[:2], b[:2])
    return dict(id=key, network=network, level=level, at_m=p[:3], width_m=p[3],
                heading_deg=_heading(direction), grade=round(grade, 6), crossfall=p[4])


def _run(edge, direction, lanes, points, levels, kit):
    points = [[*map(_mm, p[:4]), round(p[4], 6)] for p in points]
    if len(points) > 1026 or not 1 <= lanes <= 128 or any(p[3] <= 0 for p in points):
        raise ValueError("invalid_section")
    uid = _id("run", edge["id"]+"|"+direction)
    entry, exit_ = edge["a"], edge["b"]
    if direction == "reverse":
        entry, exit_ = exit_, entry
    start = _port(uid+"_a", edge["network"], levels[entry], points[0], *points[:2])
    end = _port(uid+"_b", edge["network"], levels[exit_], points[-1], *points[-2:])
    run = dict(id=uid, edge=edge["id"], network=edge["network"], direction=direction,
               lanes=lanes, samples=points, start=start["id"], end=end["id"])
    record = dict(id=uid, start=start["id"], end=end["id"], via=points[1:-1])
    if kit is not None:
        from scene_geometry import Run
        Run(record, {start["id"]: start, end["id"]: end}, lanes)
    return run, record, (start, end), (entry, exit_)


def _subruns(edge, direction, lanes, points, levels, kit):
    """A long static track can exceed Studio's sample limit.

    Split on a segment whose XYZ endpoints have an exact lattice midpoint.
    Both adjacent chords have the same integer delta after quantization, so
    the shared midpoint port has identical heading, grade and cross section.
    """
    if edge["network"] != "rail" or len(points) <= 128:
        yield _run(edge, direction, lanes, points, levels, kit)
        return
    start = None
    part = 0
    while points:
        end = None
        if len(points) > 128:
            for i in range(96, min(1024, len(points)-1)):
                p, q = points[i:i+2]
                if math.dist(p[:2], q[:2]) < .01:
                    continue
                pair = [round(1000*_mm(a))+round(1000*_mm(b)) for a, b in zip(p[:3], q[:3])]
                if any(x % 2 for x in pair):
                    continue
                mid = [*(x/2000 for x in pair), (p[3]+q[3])/2, (p[4]+q[4])/2]
                chunk, points = points[:i+1]+[mid], [mid]+points[i+1:]
                end = _id("splice", edge["id"]+"|"+str(part))
                break
        if end is None:
            chunk, points = points, []
        key = edge["id"]
        sub = dict(edge, id=key+"|"+str(part))
        run, record, ports, nodes = _run(sub, direction, lanes, chunk, levels, kit)
        run["edge"] = key
        for terminal, pid, port in zip(("start", "end"), (start, end), ports):
            if pid:
                run[terminal] = record[terminal] = port["id"] = pid
                port["level"] = levels[edge["a"]]
        yield run, record, ports, nodes
        part += 1
        start = end


def _simplify(points, anchors, tolerance, vertical=.02):
    """Retry a failed strip only within a bounded distance of its source.

    Keep observed stations exactly. Test the full original interval at every
    subdivision, including the height, width and cross slope profiles.
    """
    keep = {0, len(points)-1}
    keep.update(i for i, p in enumerate(points) if tuple(p[:2]) in anchors)
    limits = sorted(keep)
    stack = list(zip(limits, limits[1:]))
    while stack:
        first, last = stack.pop()
        if last-first < 2:
            continue
        a, b = points[first], points[last]
        dx, dy = b[0]-a[0], b[1]-a[1]
        length2 = dx*dx+dy*dy
        if length2 < .0001:
            keep.update(range(first+1, last))
            continue
        worst, split = 1., None
        previous = 0.
        for i in range(first+1, last):
            p = points[i]
            t = ((p[0]-a[0])*dx+(p[1]-a[1])*dy)/length2
            if not previous < t < 1:
                split = i
                break
            previous = t
            residual = [v-x-(y-x)*t for v, x, y in zip(p, a, b)]
            err = max(math.hypot(*residual[:2])/tolerance, abs(residual[2])/vertical,
                      abs(residual[3])/.05, abs(residual[4])/.0001)
            if err > worst:
                worst, split = err, i
        if split is not None:
            keep.add(split)
            stack.extend(((first, split), (split, last)))
    return [points[i] for i in sorted(keep)]


def _compile(edge, trims, levels, kit, issues, *, retry=False):
    original = _trim(edge, trims)
    anchors = {tuple(p[:2]) for p, basis in zip(edge["samples"], edge["basis"])
               if basis in ("observed", "authored")}
    size = len(original)+1
    options = [(v, .02, False) for v in (0., .02, .12, .35)]
    apexes_added = False
    if retry:
        options.extend((plan, z, True) for z in (.02, .03, .05) for plan in (.2, .3, .4, .5, .6))
    for tolerance, vertical, protected_bends in options:
        if protected_bends and not apexes_added:
            # Keep the apex of each sharp bend even when it is unmeasured.
            # Otherwise short alternating chords can fold the inside lane.
            axes = [_direction(a, b) for a, b in zip(original, original[1:])]
            bends = [0.] + [1.-a*c-b*d for (a, b), (c, d) in zip(axes, axes[1:])] + [0.]
            apexes_added = True
            anchors.update(tuple(original[k][:2]) for k in range(1, len(bends)-1)
                           if bends[k] > max(.03, bends[k-1]) and bends[k] >= bends[k+1])
        points = _simplify(original, anchors, tolerance, vertical) if tolerance else original
        if not protected_bends and len(points) >= size:
            continue
        size = len(points)
        try:
            layout = _layout(edge, points)
            parts = [part for direction, lanes, samples in layout
                     for part in _subruns(edge, direction, lanes, samples, levels, kit)]
            for run, *_ in parts:
                list(_objects(edge, run, False))
        except ValueError as exc:
            failure = exc
            continue
        if tolerance:
            issues.append(dict(code="simplified_run", edge=edge["id"], plan_limit_m=tolerance,
                               omitted=len(original)-size, reason=str(failure)))
            if protected_bends:
                issues[-1]["height_limit_m"] = vertical
        if len(layout) == 2 and edge["lanes"] == 1:
            issues.append(dict(code="shared_lane", edge=edge["id"]))
        for run, *_ in parts:
            if run["network"] == "rail":
                given = "gauge_m" in edge or str(edge["attrs"].get("gauge", "")).isdecimal()
                run["gauge_basis"] = "supplied" if given else "estimated_1067_mm"
            elif len(layout) == 2:
                tags = edge["attrs"]
                counts = [str(tags[k]) == str(n) for (_, n, _), k in zip(
                    layout, ("lanes:forward", "lanes:backward")) if k in tags]
                run["lane_basis"] = ("shared_lane" if edge["lanes"] == 1 else
                                     "directional" if counts and all(counts) else "inferred")
        return parts
    raise failure


def _generator(uid, name, **params):
    return dict(id=uid, build=dict(mode="generator", id=name+"_v1", params=params))


def _objects(edge, run, ramp):
    uid, attrs = run["id"], edge["attrs"]
    rail = edge["network"] == "rail"
    if rail:
        gauge = str(attrs.get("gauge", ""))
        gauge = _mm(edge.get("gauge_m", int(gauge)/1000 if gauge.isdecimal() else 1.067))
        kind = attrs.get("railway")
        kind = kind if kind in ("tram", "monorail") else "rail"
        if gauge <= 0 or gauge+(0 if kind == "monorail" else .14) > min(p[3] for p in run["samples"]):
            raise ValueError("rail_gauge")
        yield _generator("track_"+uid, "rail", run=uid, gauge_m=gauge, kind=kind,
                         bed_m=_mm(edge.get("bed_m", .3)))
    else:
        surface = edge.get("material", edge.get("surface", attrs.get("surface", "unknown")))
        if surface not in ("asphalt", "concrete", "paving", "gravel", "dirt", "paved", "unpaved"):
            surface = "unknown"
        highway = attrs.get("highway", "")
        kind = ("ramp" if ramp else "highway" if highway in ("motorway", "trunk") else
                highway if highway in ("service", "track") else "street")
        yield _generator("road_"+uid, "road", run=uid, surface=surface,
                         lanes=run["lanes"], **{"class": kind})
    if edge["structure"] == "bridge":
        yield _generator("bridge_"+uid, "bridge", carrier=uid, form="slab",
                         thickness_m=_mm(edge.get("thickness_m", .9 if rail else .75)), piers=[])
    if edge["structure"] == "tunnel":
        yield _generator("tunnel_"+uid, "tunnel", carrier=uid, side_margin_m=.5,
                         lining_m=.3, clear_height_m=_mm(edge.get("clear_height_m", 5 if rail else 4.5)))


def _area(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])


def _triangulate(points, center):
    """A fan retains the common anchor. Clip ears for the inside of elbow bends."""
    count = len(points)
    if len({tuple(v[:2]) for v in points}) != count:
        raise ValueError("duplicate_corner")
    indices = list(range(count))
    for i in indices:
        a, b = points[i-1], points[i]
        for j in range(i+2, count):
            c, d = points[j-1], points[j]
            if (_area(a, b, c)*_area(a, b, d) < 0 and _area(c, d, a)*_area(c, d, b) < 0):
                raise ValueError("intersecting_approaches")
    if all(_area(points[i-1], points[i], center) > 1e-8 for i in indices):
        points.append(center)
        return [[count, (i-1) % count, i] for i in indices]

    result = []
    while len(indices) >= 3:
        for i, k in enumerate(indices):
            tri = [indices[i-1], k, indices[(i+1) % len(indices)]]
            a, b, c = (points[t] for t in tri)
            if _area(a, b, c) <= 1e-8:
                continue
            if any(min(_area(a, b, points[t]), _area(b, c, points[t]), _area(c, a, points[t]))
                   >= -1e-8 for t in indices if t not in tri):
                continue
            result.append(tri)
            indices.pop(i)
            break
        else:
            raise ValueError("overlapping_approaches")
    return result


def _lanes(edge, before, after, ports):
    start, end = ports[before["end"]], ports[after["start"]]
    change = (end["heading_deg"]-start["heading_deg"]+180) % 360-180
    turn = "through" if abs(change) < 30 else "right" if change > 0 else "left"
    count, target = before["lanes"], after["lanes"]
    tags = edge["attrs"]
    suffix = "forward" if before["direction"] == "forward" else "backward"
    text = tags.get("turn:lanes:"+suffix) or (tags.get("turn:lanes") if edge["direction"] != "both" else None)
    lanes, source = list(range(count)), "inferred"
    if text:
        labels = str(text).split("|")
        if len(labels) != count:
            return [], "lane_tag_count"
        def matches(token):
            token = token.strip()
            return (token in ("", "none", turn) or
                    (turn != "through" and token in ("slight_"+turn, "sharp_"+turn)) or
                    (turn == "through" and token in ("merge_to_left", "merge_to_right")))
        lanes = [i for i, row in enumerate(labels) if any(matches(t) for t in row.split(";"))]
        source = "turn_tag"
    elif turn != "through":
        lanes = [0 if turn == "left" else count-1]
    if not lanes:
        return [], "lane_tag_excluded"
    # Preserve lane order even when a merge or split changes the lane count.
    size = max(target, len(lanes)) if turn == "through" else len(lanes)
    turns = []
    for i in range(size):
        j = i*target//size if turn == "through" else min(target-1, i+max(0, target-size)
                                                        if turn == "right" else i)
        turns.append([start["id"], lanes[i*len(lanes)//size], end["id"], j])
    return turns, source


def _patch(node, ends, ports, edges, requested, issues, kit):
    center = [_mm(node[k]) for k in ("x", "y", "z")]
    # The patch border runs counterclockwise. Incoming traffic occupies the
    # observer's right side when looking from the center toward each arm.
    groups, arrivals, departures = defaultdict(list), {}, {}
    for run, incoming in ends:
        pid = run["end" if incoming else "start"]
        port = ports[pid]
        x, y, z = port["at_m"]
        p = [x, y, z, port["width_m"], port["crossfall"]]
        u = _axis(port["heading_deg"])
        half = (-1 if incoming else 1)*p[3]/2
        key = run["edge"], incoming == (run["direction"] == "forward")
        groups[key].append((not incoming, pid, _offset(p, u, half), _offset(p, u, -half)))
        (arrivals if incoming else departures)[run["edge"]] = run
    arms = []
    for group in groups.values():
        group.sort()
        a, b = group[0][2], group[-1][3]
        angle = math.atan2(a[1]+b[1]-2*center[1], a[0]+b[0]-2*center[0])
        arms.append((angle, group))
    vertices, names = [], []
    for _, group in sorted(arms):
        for i, (_, pid, a, b) in enumerate(group):
            names.append(pid)
            if not vertices or vertices[-1] != a:
                if i:
                    raise ValueError("unmatched_center_seam")
                vertices.append(a)
            vertices.append(b)
    if vertices[-1] == vertices[0]:
        vertices.pop()
    triangles = _triangulate(vertices, center)
    patch = dict(id=_id("patch", node["id"]), vertices_m=vertices, triangles=triangles)
    if kit is not None:
        from scene_geometry import check_patch
        check_patch(patch)
    turns, basis, movements = [], [], []
    for a, b in requested:
        if (a not in arrivals or b not in departures or
                not edges[a]["eligible"] or not edges[b]["eligible"]):
            issues.append(dict(code="unavailable_turn", node=node["id"], edge=a, target=b))
            continue
        lanes, source = _lanes(edges[a], arrivals[a], departures[b], ports)
        if not lanes:
            issues.append(dict(code=source, node=node["id"], edge=a, target=b))
            continue
        movements.append([node["id"], a, b])
        turns.extend(lanes)
        basis.extend([source]*len(lanes))
    return dict(patch, node=node["id"], turns=turns, turn_basis=basis,
                ports=names, movements=movements)


def _scene(grid, records, ports, patches, objects, kit, issues, crossings, runs):
    if not records:
        return None
    site = dict(schema="jh.scene.v1", id=_id("scene", grid), grid=grid, ports=list(ports.values()),
                runs=records, objects=objects, patches=[])
    for p in patches:
        site["patches"].append({k: p[k] for k in ("id", "vertices_m", "triangles")})
        objects.append(_generator("j_"+p["id"], "junction", patch=p["id"],
                                  ports=p["ports"], turns=p["turns"]))
    if kit is not None:
        from scene_records import prepare
        try:
            _, ctx = prepare(site, kit)
        except ValueError as exc:
            issues.append(dict(code="invalid_scene", detail=str(exc)))
            return None

        from generators import crossing_v1
        pairs = {tuple(sorted((r["a"], r["b"]))) for r in crossings
                 if r["status"] == "at_grade" and r["kind"] == "road_rail"}
        for a, b in sorted(pairs):
            tracks = [r for r in runs if r["network"] == "rail" and r["edge"] in (a, b)]
            roads = [r for r in runs if r["network"] == "road" and r["edge"] in (a, b)]
            if not roads or not tracks:
                issues.append(dict(code="missing_crossing", edge=a, target=b))
                continue
            for road in roads:
                found = False
                detail = "no intersection"
                for track in tracks:
                    obj = _generator(_id("cross", road["id"]+"|"+track["id"]), "crossing",
                                     road=road["id"], other=track["id"], kind="level_rail",
                                     width_m=min(p[3] for p in track["samples"]))
                    try:
                        crossing_v1.validate(obj, ctx)
                    except ValueError as exc:
                        if "expected one interior intersection" not in str(exc):
                            detail = str(exc)
                    else:
                        objects.append(obj)
                        found = True
                if not found:
                    issues.append(dict(code="crossing_seam", edge=road["edge"],
                                       target=tracks[0]["edge"], detail=detail))
    return site


def solve(nodes, edges, movements, *, grid="network", kit=None, crossings=(), repairs=None):
    """Compile fitted edges in one local frame. A failed cut never grants a turn."""
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", grid):
        raise ValueError("Invalid scene grid")
    nodes = {n["id"]: n for n in nodes}
    ordered = sorted(edges, key=lambda e: e["id"])
    edges = {e["id"]: e for e in ordered}
    if len(edges) != len(ordered):
        raise ValueError("Duplicate transport edge")
    allowed = defaultdict(list)
    for node, a, b in sorted(set(map(tuple, movements))):
        allowed[node].append((a, b))
    incident, ends, strata = defaultdict(list), defaultdict(list), defaultdict(set)
    trims, levels, ports = {}, {}, {}
    issues, patches, records, runs, objects = [], [], [], [], []
    for edge in ordered:
        trims[edge["id"]] = [0., 0.]
        for i, nid in enumerate((edge["a"], edge["b"])):
            strata[nid].add(edge["layer"])
            if edge["network"] == "road":
                incident[nid].append((edge, i))
    for nid, layers in strata.items():
        levels[nid] = ("layer_"+str(min(layers)).replace("-", "m") if len(layers) == 1
                       else _id("transition", nid))
    blocked = set()
    for nid, arms in incident.items():
        if len(arms) < 2:
            continue
        try:
            cuts = _cuts(arms)
        except ValueError as exc:
            issues.append(dict(node=nid, code=str(exc)))
            blocked.add(nid)
            continue
        for edge, side in arms:
            key = edge["id"]
            opposite = edge["a" if side else "b"]
            budget = edge["s_m"][-1]*(.46 if len(incident[opposite]) > 1 else .92)
            cut = min(budget, cuts[key, side])
            # Avoid a very short chord between a mouth and its next station.
            # Move the cut out to that station without changing the fitted axis.
            values = edge["s_m"]
            if side:
                values = [values[-1]-s for s in reversed(values)]
            following = next((s for s in values if s >= cut), None)
            if following is not None and following <= budget and following-cut < .3*edge["width_m"]:
                cut = following
            trims[key][side] = cut

    # An accepted local trial supplies the two cuts together. Keep the original
    # station samples and widths intact. The default solve remains unchanged.
    for key, cuts in (repairs or {}).items():
        if (key not in edges or edges[key]["network"] != "road" or len(cuts) != 2
                or not all(math.isfinite(c) and c >= 0 for c in cuts)
                or sum(cuts) >= edges[key]["s_m"][-1]-.005):
            raise ValueError("Invalid junction retry")
        trims[key] = list(cuts)
    for edge in ordered:
        key, samples = edge["id"], edge["samples"]
        if any(p[2] is None for p in samples):
            issues.append(dict(code="unknown_height", edge=key))
            continue
        try:
            parts = _compile(edge, trims[key], levels, kit, issues,
                             retry=bool(repairs and key in repairs))
        except ValueError as exc:
            code = str(exc)
            issues.append(dict(code=code, edge=key) if re.fullmatch("[a-z_]+", code)
                          else dict(code="invalid_run", edge=key, detail=code))
            continue
        for run, record, pair, (a, b) in parts:
            runs.append(run)
            records.append(record)
            ports.update({p["id"]: p for p in pair})
            if run["network"] == "road":
                ends[a].append((run, False))
                ends[b].append((run, True))

    for nid in sorted(ends):
        if len(incident[nid]) < 2 or nid in blocked:
            continue
        if len({r["edge"] for r, _ in ends[nid]}) < 2 or nodes[nid].get("z") is None:
            issues.append(dict(code="incomplete_junction", node=nid))
            continue
        try:
            patches.append(_patch(nodes[nid], ends[nid], ports, edges, allowed[nid], issues, kit))
        except ValueError as exc:
            issues.append(dict(code="invalid_patch", node=nid, detail=str(exc)))
    claimed = {pid for p in patches for pid in p["ports"]}
    for run in runs:
        edge = edges[run["edge"]]
        ramp = edge["attrs"].get("highway", "").endswith("_link")
        if ramp and (run["start"] not in claimed or run["end"] not in claimed):
            issues.append(dict(code="open_ramp", edge=run["edge"]))
            ramp = False
        objects.extend(_objects(edge, run, ramp))
    site = _scene(grid, records, ports, patches, objects, kit, issues, crossings, runs)
    return dict(scene=site, runs=runs, patches=patches, trims=trims, issues=issues,
                movements=sorted(m for p in patches for m in p["movements"]))
