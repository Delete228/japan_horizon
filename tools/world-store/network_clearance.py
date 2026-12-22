# SPDX-License-Identifier: GPL-3.0-only
"""Recheck flagged transport envelopes on fitted sections before junction compilation.

These are reconstruction bounds for the pilot. Keep all original check identities.
Changes to an inferred bridge can only raise it, and a tunnel can only go deeper.
End chords, evidence, ground heights, movements and section widths remain fixed.
"""

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from itertools import product
from math import ceil, hypot

import network_cross as cross


PLAN_PAD_M = .05
HEIGHT_PAD_M = .02
MAX_SHIFT_M = 4.


def _strips(edge):
    """Station cross sections use the same tangent bisector as the Studio strips."""
    pts = edge["samples"]
    vectors = []
    for p, q in zip(pts, pts[1:]):
        dx, dy = q[0]-p[0], q[1]-p[1]
        length = hypot(dx, dy)
        vectors.append((dx/length, dy/length))
    sections = []
    for i, (x, y, _, width, _) in enumerate(pts):
        u, v = vectors[max(0, i-1)]
        a, b = vectors[min(i, len(vectors)-1)]
        scale = hypot(u+a, v+b)
        if scale < .01:
            return None
        radius = (width/2 + cross._margin(edge))/scale
        dx, dy = (v+b)*radius, -(u+a)*radius
        sections.append(((x-dx, y-dy), (x+dx, y+dy)))
    return [(p, q, s, r) for (p, q), (r, s) in zip(sections, sections[1:])]


def _touches(a, b):
    # Test separating axes of the two station quads, including flat ends.
    # A small gap stays ambiguous due to quantization of the directed strips.
    for ring in (a, b):
        for p, q in zip(ring, ring[1:]+ring[:1]):
            dx, dy = p[1]-q[1], q[0]-p[0]
            pad = PLAN_PAD_M*hypot(dx, dy)
            u = [x*dx+y*dy for x, y in a]
            v = [x*dx+y*dy for x, y in b]
            if min(u) > max(v)+pad or min(v) > max(u)+pad:
                return False
    return True


def _contacts(a, b, strips):
    """Screen the entire pair, including separated and rejoining spans."""
    for edge in (a, b):
        if edge["id"] not in strips:
            strips[edge["id"]] = _strips(edge)
        if strips[edge["id"]] is None:
            return None
    first, second = strips[a["id"]], strips[b["id"]]
    index = defaultdict(list)
    for i, (p, q) in enumerate(zip(a["samples"], a["samples"][1:])):
        for cell in cross._cells(p, q, max(p[3], q[3])/2+cross._margin(a)+PLAN_PAD_M):
            index[cell].append(i)
    pairs = []
    for j, (p, q) in enumerate(zip(b["samples"], b["samples"][1:])):
        for i in cross._near(index, p, q, max(p[3], q[3])/2+cross._margin(b)+PLAN_PAD_M):
            if _touches(first[i], second[j]):
                pairs.append((i, j))
    return pairs


def _gap(upper, lower, contacts):
    """Bound heights by the maximum excursions of the four section corners."""
    best = float("inf")
    for a, b in contacts:
        top = upper["samples"][a:a+2]
        bottom = lower["samples"][b:b+2]
        if any(p[2] is None for p in top+bottom):
            return None
        ceiling = min(z-abs(f)*(w/2+cross._margin(upper)) for _, _, z, w, f in top)
        floor = max(z+abs(f)*(w/2+cross._margin(lower)) for _, _, z, w, f in bottom)
        best = min(best, ceiling-floor)
    return best-cross._depth(upper) if contacts else None


def _sweep(edges, rows):
    """Replace an overly broad conflict only with a conservative footprint proof."""
    contacts, strips = {}, {}
    for row in rows:
        if not row["b"] or row["reason"] != "insufficient_clearance" or row["upper"] is None:
            continue
        key = row["upper"], row["lower"]
        upper, lower = (edges[k] for k in key)
        if key not in contacts:
            contacts[key] = _contacts(upper, lower, strips)
        pairs = contacts[key]
        if pairs is None:
            continue
        if not pairs and row["overlap"]:
            row.update(reason="disjoint_strips", status="clear", clearance_m=None)
        elif pairs:
            gap = _gap(upper, lower, pairs)
            if gap is not None and gap >= row["required_m"]+HEIGHT_PAD_M:
                row.update(reason="swept_clearance", status="clear", clearance_m=gap)
    return contacts


def _abutment(row, edge, neighbors, surface):
    """Continue one dry road bridge over a short bank discrepancy to verified land."""
    s, last = row["s_a_m"], edge["s_m"][-1]
    if edge["network"] != "road" or edge["structure"] != "ground" or min(s, last-s) > cross.EPS:
        return None
    start = s < last/2
    node = edge["a" if start else "b"]
    incident = neighbors[node]
    if len(incident) != 2 or last < 5:
        return None
    bridge = next((br for br in incident if br["structure"] == "bridge"), None)
    if not bridge or bridge["network"] != "road":
        return None
    i, j = (0 if start else -1), (0 if node == bridge["a"] else -1)
    p, q = edge["samples"][i], bridge["samples"][j]
    if p[:3] != q[:3] or abs(p[3]-q[3]) > .01 or p[2] is None:
        return None
    if any(sample[2] is None for item in (edge, bridge) for sample in item["samples"]):
        return None

    def outward(path, side):
        a, b = (path[0], path[1]) if side == 0 else (path[-1], path[-2])
        dx, dy = b[0]-a[0], b[1]-a[1]
        d = hypot(dx, dy)
        return dx/d, dy/d, (b[2]-a[2])/d
    u, v, grade = outward(edge["samples"], i)
    a, b, approach = outward(bridge["samples"], j)
    if u*a+v*b > -.99 or abs(grade+approach) > .01 or abs(p[4] - (q[4] if i != j else -q[4])) > .005:
        return None
    gap, dry = None, 0
    for k in range(17):
        station = k/4 if start else last-k/4
        x, y, z, width, fall = cross._at(edge, station)
        dx, dy = cross._tangent(edge, station)
        if abs(width-q[3]) > .5:
            return None
        count = ceil(width/.5)
        wet = False
        for side in range(count+1):
            offset = width*(side/count-.5)
            info = surface(x+dy*offset, y-dx*offset)
            deck = z+offset*fall
            if info.get("water"):
                level = info.get("level_m")
                if level is None or dry:
                    return None
                clear = deck-cross._depth(bridge)-level
                if clear < .1:
                    return None
                gap = min(gap, clear) if gap is not None else clear
                wet = True
            elif info.get("ground_m") is None or abs(deck-info["ground_m"]) > 1.5:
                return None
        if not wet:
            dry += 1
            if dry >= 3 and gap is not None:
                return dict(edge=edge["id"], bridge=bridge["id"], node=node, length_m=k/4,
                            clearance_m=gap, basis="estimated_abutment")
    return None


def _surface_groups(edge, surface):
    """Recover every probe behind each compressed terrain or water limit."""
    groups = {}
    previous = None
    last = 0.
    for limit in cross._surface_limits(edge, surface):
        row = limit.report()
        key = row["kind"], row["status"], row["reason"]
        if key != previous or limit.sa > last+5.+cross.EPS:
            group, worst = [], limit
        elif row["clearance_m"] is not None and row["clearance_m"] < worst.row["clearance_m"]:
            del groups[worst.row["id"]]
            worst = limit
        group.append(limit)
        groups[worst.row["id"]] = group
        previous, last = key, limit.sa
    return groups


def _schedule(edge, start, end, amount, reach, base, flatten=False):
    """A level correction over a whole footprint with smooth approach ramps."""
    s = edge["s_m"]
    left = bisect_right(s, start)-1
    right = bisect_left(s, end)
    basis = edge["basis"]
    if left < 2 or right > len(s)-3:
        return []
    while left > 1 and basis[left] == "inferred" and start-s[left] < reach:
        left -= 1
    while right < len(s)-2 and basis[right] == "inferred" and s[right]-end < reach:
        right += 1
    if s[left] >= start or s[right] <= end:
        return []
    changes = []
    sign = 1 if edge["structure"] == "bridge" else -1
    if flatten:
        # A second candidate blends toward a horizontal plateau in world
        # elevation. Its correction can vary across a sloping carriageway.
        samples = edge["samples"]
        values = [p[2] for p in samples[left:right+1]]
        if None in values:
            return []
        heights = [p[2] for p in samples[bisect_left(s, start):bisect_right(s, end)]]
        if not heights:
            return []
        level = max(sign*v for v in heights)+amount
    for k in range(left+1, right):
        old = edge["samples"][k][2]
        if basis[k] != "inferred" or old is None:
            return []
        t = min(1., (s[k]-s[left])/(start-s[left]), (s[right]-s[k])/(s[right]-end))
        new = old+sign*amount*t*t*(3-2*t)
        if flatten:
            shoulder = edge["samples"][left if s[k] < start else right][2]*sign
            new = sign*max(sign*old, shoulder+(level-shoulder)*t*t*(3-2*t))
        if abs(new-base[k]) > MAX_SHIFT_M:
            return []
        if abs(new-old) > 1e-8:
            changes.append([k, old, new])
    return changes


def _guard(edge, affected, contacts, shifts):
    """Protect existing gaps on other levels and retain both terminal chords."""
    start, stop = shifts[0][0], shifts[-1][0]
    if not cross._grade_safe(edge, start-1, stop+1):
        return False
    s = edge["s_m"]
    for limit in affected:
        first = limit.first if limit.a is edge else limit.second
        if not limit.upper:
            if first[0] < s[stop+1] and first[-1] > s[start-1]:
                return False
            continue
        # Only a lower bridge or an upper bore could reduce a previous gap.
        if (limit.upper == edge["id"]) == (edge["structure"] == "bridge"):
            continue
        row = limit.row
        if row["reason"] == "disjoint_strips":
            continue
        if row["status"] in ("unresolved", "conflict"):
            if first[0] < s[stop+1] and first[-1] > s[start-1]:
                return False
        upper, lower = (limit.a, limit.b) if limit.a["id"] == limit.upper else (limit.b, limit.a)
        key = upper["id"], lower["id"]
        if key not in contacts:
            contacts[key] = _contacts(upper, lower, {})
        if contacts[key] is None:
            return False
        if contacts[key]:
            gap = _gap(upper, lower, contacts[key])
            if gap is None or gap < row["required_m"]+HEIGHT_PAD_M:
                return False
        if (row["reason"] != "swept_clearance" and row["status"] in ("clear", "repaired")
                and limit.evaluate()[1] != "clear"):
            return False
    return True


def _attempt(edge, span, amount, affected, contacts, base, passed):
    for reach, flatten in product((35., 65., 110., 170., 240., 320.), (False, True)):
        changes = _schedule(edge, *span, amount, reach, base, flatten)
        if not changes:
            continue
        try:
            for i, old, z in changes:
                edge["samples"][i][2] = z
            if _guard(edge, affected, contacts, changes) and passed():
                return changes
        finally:
            for i, old, z in changes:
                edge["samples"][i][2] = old
    return []


def _grade_targets(row, edges, contacts, groups):
    """Bounds for one repair. Require clearance over the entire checked interval."""
    required = row["required_m"]
    if row["b"] is None:
        limits = groups.get(row["id"])
        if limits and row["kind"] == "terrain":
            gaps = [lim.evaluate()[0] for lim in limits]
            if None not in gaps and min(gaps) < required:
                yield edges[row["a"]], (limits[0].sa, limits[-1].sa), required-min(gaps)
        return

    key = row["upper"], row["lower"]
    pairs = contacts.get(key)
    if not pairs:
        return
    upper, lower = (edges[k] for k in key)
    gap = _gap(upper, lower, pairs)
    if gap is None or gap >= required:
        return
    for side, edge in enumerate((upper, lower)):
        if edge["structure"] == ("bridge" if side == 0 else "tunnel"):
            indices = [pair[side] for pair in pairs]
            s = edge["s_m"]
            yield edge, (s[min(indices)], s[max(indices)+1]), required-gap


def _profiles(edges, rows, contacts, surface):
    limits, incident = {}, defaultdict(list)
    for row in rows:
        if row["b"] is None:
            continue
        a, b = edges[row["a"]], edges[row["b"]]
        lim = cross._cross(a, row["s_a_m"], b, row["s_b_m"], row["overlap"])
        lim.row = row
        limits[row["id"]] = lim
        for k in (a["id"], b["id"]):
            incident[k].append(lim)

    changes, groups, originals = [], {}, {}
    for row in sorted(rows, key=lambda r: r["id"]):
        if row["reason"] != "insufficient_clearance":
            continue
        if row["kind"] == "terrain" and row["a"] not in groups:
            groups[row["a"]] = _surface_groups(edges[row["a"]], surface)
        # Sparse survey stations can straddle a narrow terrain conflict.
        # Check every original probe against the trial before accepting it.
        def passed():
            if row["b"]:
                upper, lower = row["upper"], row["lower"]
                gap = _gap(edges[upper], edges[lower], contacts[upper, lower])
                return gap is not None and gap >= row["required_m"]+HEIGHT_PAD_M
            return all(p.evaluate()[1] == "clear" for p in groups[row["a"]][row["id"]])

        alternatives = []
        for edge, span, delta in _grade_targets(row, edges, contacts, groups.get(row["a"], {})):
            key = edge["id"]
            if not 0 < delta+.05 <= MAX_SHIFT_M:
                continue
            if key not in originals:
                originals[key] = [p[2] for p in edge["samples"]]
            shifts = _attempt(edge, span, delta+.05, incident[key], contacts, originals[key], passed)
            if shifts:
                cost = sum(abs(z-old) for _, old, z in shifts)
                alternatives.append((cost, key, shifts))
        if not alternatives:
            continue
        _, key, shifts = min(alternatives)
        if key not in groups:
            groups[key] = _surface_groups(edges[key], surface)
        for i, old, z in shifts:
            edges[key]["samples"][i][2] = z
        changes.append(dict(crossing=row["id"], edge=key, changes=shifts, method="inferred_plateau",
                            before_m=row["clearance_m"]))
    moved = {item["edge"] for item in changes}
    for row in rows:
        if row["a"] not in moved and row["b"] not in moved:
            continue
        previous = row["status"]
        if row["b"]:
            lim = limits[row["id"]]
            row["z_a_m"] = cross._at(lim.a, lim.sa)[2]
            row["z_b_m"] = cross._at(lim.b, lim.sb)[2]
            if row["reason"] == "disjoint_strips":
                continue
            broad, status, reason = lim.evaluate()
            key = row["upper"], row["lower"]
            if contacts.get(key) and (previous == "conflict" or row["reason"] == "swept_clearance"):
                gap = _gap(edges[key[0]], edges[key[1]], contacts[key])
                if gap is not None and gap >= row["required_m"]+HEIGHT_PAD_M:
                    broad, status, reason = gap, "clear", "swept_clearance"
                else:
                    status, reason = "conflict", "insufficient_clearance"
                    if gap is not None:
                        row["swept_lower_bound_m"] = gap
            row["clearance_m"] = broad
        else:
            probes = groups[row["a"]].get(row["id"])
            if not probes:
                raise ValueError("Terrain probes differ from the original screen")
            def score(lim):
                value = lim.evaluate()[0]
                return float("-inf") if value is None else value
            worst = min(probes, key=score)
            gap, status, reason = worst.evaluate()
            row.update(clearance_m=gap, z_a_m=cross._at(worst.a, worst.sa)[2],
                       s_a_m=worst.sa, x=worst.row["x"], y=worst.row["y"], z_b_m=worst.row["z_b_m"])
        if status == "clear" and previous == "conflict":
            row.update(status="repaired", reason="inferred_plateau")
        elif status in ("conflict", "unresolved") and previous != status:
            raise ValueError("Clearance regression")
    by_id = {row["id"]:row for row in rows}
    for change in changes:
        target = by_id[change["crossing"]]
        if target["status"] != "repaired":
            raise ValueError("Accepted profile did not resolve the target")
        change["after_m"] = target["clearance_m"]
    return changes


def repair(data, surface):
    """Refine published checks in memory, retaining every unresolved evidence gap."""
    checks = data["checks"]
    edges = {e["id"]:e for e in data["edges"]}
    rows = checks["crossings"]
    open_states = {"conflict", "unresolved"}
    before = {r["id"]: dict(r) for r in rows}
    contacts = _sweep(edges, rows)
    changes = _profiles(edges, rows, contacts, surface)
    checks["repairs"].extend(changes)
    moved = {item["edge"] for item in changes}
    for support in checks["supports"]:
        if support["edge"] in moved:
            deck = edges[support["edge"]]
            support["top_m"] = cross._at(deck, support["s_m"])[2]-cross._depth(deck)

    neighbors = defaultdict(list)
    for edge in edges.values():
        for side in ("a", "b"):
            neighbors[edge[side]].append(edge)
    abutments = []
    for row in rows:
        if row["reason"] == "unknown_water_crossing":
            extension = _abutment(row, edges[row["a"]], neighbors, surface)
            if extension:
                abutments.append(dict(extension, crossing=row["id"]))
                row.update(status="repaired", reason="short_abutment", clearance_m=extension["clearance_m"])
    if abutments:
        checks["abutments"] = abutments
    resolved = [dict(crossing=r["id"], before=before[r["id"]], method=r["reason"],
                     clearance_m=r["clearance_m"]) for r in rows
                if before[r["id"]]["status"] in open_states and r["status"] not in open_states]
    open_rows = {r["id"]:r for r in rows if r["status"] in open_states}
    for key, row in open_rows.items():
        old = before[key]
        if old["status"] != row["status"]:
            raise ValueError("New unresolved clearance")
        if (old["clearance_m"] is not None and row["clearance_m"] is not None
                and row["clearance_m"] < old["clearance_m"]-cross.EPS):
            raise ValueError("Reduced clearance in a conflicting pair")
    checks["issues"] = [i for i in checks["issues"] if i.get("crossing") not in before]
    checks["issues"].extend(dict(edge=r["a"], code=r["reason"], crossing=r["id"], x=r["x"], y=r["y"])
                            for r in open_rows.values())
    return dict(resolved=resolved, methods=dict(Counter(item["method"] for item in resolved)),
                remaining=dict(Counter(item["reason"] for item in open_rows.values())),
                adjustments=len(changes), affected_edges=sorted(moved))
