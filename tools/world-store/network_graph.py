# SPDX-License-Identifier: GPL-3.0-only
"""Deterministic transport topology over reconciled Stage 7 owners and pinned evidence."""

from collections import Counter, defaultdict
from hashlib import sha256
import math
from statistics import median

import carriageways
import movements
import profiles
import roadgraph
import source_area
from world_store import encode


def key(prefix, *parts):
    return prefix + "_" + sha256(encode(parts).encode()).hexdigest()[:20]


def frame_for(boxes):
    # The same fixed set of source windows always solves in the same metric frame.
    w, s, e, n = (op(b[i] for b in boxes) for i, op in enumerate((min, min, max, max)))
    if e-w > .45 or n-s > .36:
        raise ValueError("Split distant source windows into local network projects.")
    return source_area.make_frame([(w+e)/2, (n+s)/2, 0.])


def xy(frame, point):
    # Use the ellipsoid only for horizontal positions. Keep source up values separate.
    return [round(v, 6) for v in source_area.to_local(frame, [*point[:2], 0.])[:2]]


def local_box(frame, area):
    return [*xy(frame, area[:2]), *xy(frame, area[2:])]


def length_in(path, boxes):
    """Length inside the union of selected rectangles. Overlapping snapshots count once."""
    total = 0.
    for a, b in zip(path, path[1:]):
        stop = 0.
        for start, end in sorted(pair for box in boxes if (pair := profiles._clip(a, b, box))):
            total += max(0., end-max(stop, start))*math.dist(a[:2], b[:2])
            stop = max(stop, end)
    return total


def _spec(record, observations):
    attrs, issues = record["attrs"], []
    structure = carriageways._structure(attrs)
    if structure == "unknown":
        issues.append("structure_unknown")
        structure = "ground"
    try:
        layer = int(attrs.get("layer", 0))
    except ValueError:
        layer = 0
        issues.append("layer_unknown")
    common = dict(owner=record["world_id"], source=record["source_key"], attrs=attrs,
                  structure=structure, layer=layer, warnings=issues)
    if record["kind"] == "railway":
        return dict(common, network="rail", direction="both", access="separate", lanes=1,
                    width_m=3.2, width_source="track_estimate", material="rail")
    rules = roadgraph._rules(attrs)
    category = carriageways._class(attrs.get("highway", "unclassified"))
    width, source = carriageways._tag_width(attrs, issues)
    if width is None:
        proposals = [f.get("proposals", {}).get("width_m", {}) for f in observations]
        hints = sorted(p["value"] for p in proposals if p.get("method") == "plateau"
                       and p.get("value") and 1 <= p["value"] <= 60)
        if hints:
            width, source = median(hints), "plateau"
            if max(hints)-min(hints) > 1.5:
                issues.append("width_conflict")
    layout = carriageways._lanes(attrs, category, width, issues)
    lanes = layout["lanes"]
    if width is None:
        width, source = lanes * carriageways.LANE_WIDTH[category], "lane_estimate"
    if not 1.8 <= width/lanes <= 5.5:
        issues.append("lane_width")
    material = carriageways.MATERIAL.get(attrs.get("surface"), "unknown")
    return dict(common, **rules, **layout, network="road", width_m=round(width, 3),
                width_source=source, material=material, material_basis="unknown" if material == "unknown"
                else record.get("fields", {}).get("surface", {}).get("state", "observed"))


def _observed(path, observations, issues):
    """Retain original anchors and selected interior probes. Discard stale off-path hints."""
    heights = defaultdict(set)
    for f in observations:
        for p in f.get("profile", []):
            if len(p) >= 3 and p[2] is not None and math.isfinite(p[2]):
                heights[roadgraph._xy(p)].add(p[2])
    values = {}
    for coord, zs in heights.items():
        if max(zs)-min(zs) <= roadgraph.GRADE_LIMIT_M:
            values[coord] = median(sorted(zs))
        else:
            issues.append("profile_conflict")
    # Only use probes on the current geometry. The source revision may contain edits.
    raw = [roadgraph._xy(p) for p in path]
    others = set(values).difference(raw)
    result = []
    for i, a in enumerate(raw):
        seq = [(path[i], values.get(a))]
        if i < len(raw)-1 and others:
            b = raw[i+1]
            axis = int(abs(b[1]-a[1]) > abs(b[0]-a[0]))
            d = b[axis]-a[axis]
            if abs(d) > .00007:
                candidates = []
                for p in others:
                    t = (p[axis]-a[axis])/d
                    if (0 < t < 1 and abs(a[1-axis]+t*(b[1-axis]-a[1-axis])-p[1-axis]) < 2e-9
                            and min(math.dist(p, a), math.dist(p, b)) > .000015):
                        candidates.append((t, p))
                for _, p in sorted(candidates):
                    seq.append((p, values[p]))
        result.append(seq)
    return result


def _parts(refs, uses, network):
    cuts = [0] + [i for i, ref in enumerate(refs[1:-1], 1)
                  if ref is None or uses[network, ref] > 1] + [len(refs)-1]
    for a, b in zip(cuts, cuts[1:]):
        if refs[a] is not None and refs[a] == refs[b] and b-a >= 2:
            mid = (a+b)//2
            yield a, mid
            yield mid, b
        else:
            yield a, b


def build(objects, snapshots, relations, frame, boxes):
    """Build the complete approach graph first. A change in display focus never clips it."""
    by_id, uses, positions = defaultdict(list), Counter(), defaultdict(set)
    for snap in snapshots:
        for f in snap["features"]:
            if f["kind"] in ("street", "railway"):
                by_id[f["world_id"]].append(f)
    ways, omitted = [], []
    for wid in sorted(by_id):
        record = objects.get(wid)
        if not record:
            continue  # A polygon selection in the source project excludes this owner.
        paths = record["paths"]
        if len(paths) != 1 or len(paths[0]) < 2:
            omitted.append(dict(owner=wid, code="invalid_path"))
            continue
        path = paths[0]
        refs = record.get("node_ids") or [None]*len(path)
        if len(path) != len(refs):
            raise ValueError("Source node count differs from path")
        spec = _spec(record, by_id[wid])
        for ref, p in zip(refs, path):
            if ref is not None:
                uses[spec["network"], ref] += 1
                positions[spec["network"], ref].add(roadgraph._xy(p))
        ways.append((record, path, refs, spec))
    nodes, edges, features = {}, [], []
    for record, path, refs, spec in ways:
        network, wid = spec["network"], spec["owner"]
        refs = [ref if ref is not None and len(positions[network, ref]) == 1 else None for ref in refs]
        probes = _observed(path, by_id[wid], spec["warnings"])
        features.append({"id": record["source_key"].removesuffix("/street")})
        for i, j in _parts(refs, uses, network):
            points, zs = [], []
            for k in range(i, j+1):
                for p, z in (probes[k] if k < j else probes[k][:1]):
                    point = xy(frame, p)
                    if points and point == points[-1]:
                        continue
                    points.append(point)
                    zs.append(z)
            if len(points) < 2 or points[0] == points[-1]:
                omitted.append(dict(owner=wid, code="collapsed_edge", index=i))
                continue
            ends = []
            for k, pt in ((i, points[0]), (j, points[-1])):
                ref = refs[k]
                ident = key("n", network, ref if ref is not None else [wid, k])
                ends.append(ident)
                nodes.setdefault(ident, dict(id=ident, x=pt[0], y=pt[1], osm_id=ref,
                                             network=network, kind="through"))
            edge = dict(spec, id=key("e", wid, i, j), a=ends[0], b=ends[1], path=points,
                        observed=zs, feature=len(features)-1, issues=[], verified=(
                            not record.get("identity_review") and all(r is not None for r in refs[i:j+1])
                            and not set(record.get("conflicts", [])).intersection(roadgraph.FIELDS)))
            edge["core_m"] = round(length_in(points, boxes), 4)
            edge["eligible"] = network == "road" and movements.allowed(edge)
            edges.append(edge)
    degree, access = Counter(), Counter()
    for edge in edges:
        for side in ("a", "b"):
            degree[edge[side]] += 1
            if edge["eligible"]:
                access[edge[side]] += 1
    for ident, node in nodes.items():
        x, y = node["x"], node["y"]
        node["core"] = any(w <= x <= e and s <= y <= n for w, s, e, n in boxes)
        if degree[ident] >= 3:
            node["kind"] = "junction"
        elif degree[ident] == 1:
            node["kind"] = "end"
            node["end"] = ("unresolved" if node["osm_id"] is None else
                           "outside" if not any(w+1 < x < e-1 and s+1 < y < n-1 for w,s,e,n in boxes)
                           else "restricted" if node["network"] == "road" and not access[ident]
                           else "genuine")
    graph = dict(nodes=[n for n in nodes.values() if n["network"] == "road"],
                 edges=[e for e in edges if e["network"] == "road"], stats={})
    movements.build(graph, features, relations)
    return dict(nodes=sorted(nodes.values(), key=lambda n:n["id"]),
                edges=sorted(edges, key=lambda e:e["id"]), omitted=omitted,
                turns=graph["turns"], movements=sorted(graph["movements"]))


def route(edges, turns, start, end):
    """A directed edge is the smallest state that retains the last arrival direction."""
    from collections import deque
    table = {e["id"]:e for e in edges if e["eligible"]}
    choices = defaultdict(list)
    for node, before, after in turns:
        choices[before, node].append(after)
    if start not in table or end not in table:
        return None
    seen, queue = {}, deque()
    for side, denied in (("b","reverse"),("a","forward")):
        if table[start]["direction"] != denied:
            state = (start, table[start][side])
            seen[state] = None
            queue.append(state)
    while queue:
        here = queue.popleft()
        edge, node = here
        if edge == end:
            path = []
            while here is not None:
                path.append(here[0])
                here = seen[here]
            return path[::-1]
        for target in sorted(choices[here]):
            item = table[target]
            step = target, item["b"] if item["a"] == node else item["a"]
            if step not in seen:
                seen[step] = here
                queue.append(step)
    return None
