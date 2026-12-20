# SPDX-License-Identifier: GPL-3.0-only
"""Clip the cached OSM street network without inventing intersections from XY proximity."""

from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import json
import math
from pathlib import Path
import sqlite3
from statistics import median

import profiles
import sections
import world_store


ACCESS = ("motorcar", "motor_vehicle", "vehicle", "access")
ONEWAY = ("oneway:motorcar", "oneway:motor_vehicle", "oneway:vehicle", "oneway")
SPECIAL = {key + ":conditional" for key in ACCESS + ONEWAY}
SPECIAL.update(key + ":" + side for key in ACCESS for side in
               ("forward", "backward", "forward:conditional", "backward:conditional"))
FIELDS = SPECIAL | set(ACCESS + ONEWAY) | set("""
    highway bridge tunnel layer level covered lanes lanes:forward lanes:backward lanes:both_ways
    lit sidewalk sidewalk:left sidewalk:right
    lane_markings width width:carriageway est_width junction ford location embankment cutting
    surface tracktype smoothness turn:lanes turn:lanes:forward turn:lanes:backward
""".split())
GRADE_LIMIT_M = 0.5


def read_ways(root, features, *, kind="street"):
    """Recover verified node references. Only streets receive additional routing fields."""
    label = "Street" if kind == "street" else "Rail"
    wanted = {f["id"]: f for f in features if f["kind"] == kind}
    if not wanted:
        return {}, []
    keys = {f["source"] for f in wanted.values()}
    refs, warnings = {}, []
    try:
        with closing(world_store.connect(root.resolve())) as db:
            sources = [s for s in world_store.inventory(db)
                       if s["format"] == "overpass" and s["key"] in keys]
    except (ValueError, sqlite3.Error, OSError) as exc:
        return {}, [f"{label} topology · {exc}"]
    for source in sources:
        try:
            raw = (root / source["path"]).read_bytes()
            if sha256(raw).hexdigest() != source["sha256"]:
                raise ValueError(f"Damaged {label.lower()} snapshot")
            for row in json.loads(raw)["elements"]:
                if row["type"] != "way":
                    continue
                fid = f"{source['key']}/way/{row['id']}"
                if fid not in wanted:
                    continue
                f = wanted[fid]
                geometry = [[v["lon"], v["lat"]] for v in row["geometry"]]
                if geometry != f["paths"][0]:
                    continue
                if kind == "street":
                    f["attrs"].update({k: v for k, v in row["tags"].items()
                                       if k in FIELDS and isinstance(v, str)})
                nodes = row.get("nodes")
                if (isinstance(nodes, list) and len(nodes) == len(geometry)
                        and all(type(i) is int and i > 0 for i in nodes)):
                    refs[fid] = nodes
        except (OSError, TypeError, ValueError, KeyError, AttributeError) as exc:
            warnings.append(f"{label} topology · {source['key']} · {exc}")
    missing = len(wanted) - len(refs)
    if missing:
        warnings.append(f"{label} ways without verified references · {missing}. Connections withheld.")
    return refs, warnings


def direction(attrs: dict) -> str:
    default = "yes" if attrs.get("junction") == "roundabout" or attrs.get("highway") == "motorway" else "no"
    value = next((attrs[k] for k in ONEWAY if k in attrs), default)
    direction = {"yes": "forward", "true": "forward", "1": "forward", "-1": "reverse",
                 "no": "both", "false": "both", "0": "both"}.get(value, "unknown")
    if any(k + ":conditional" in attrs for k in ONEWAY):
        return "unknown"
    return direction


def _rules(attrs):
    conditions = {k: v for k, v in attrs.items() if k in SPECIAL}
    rule = next((attrs[k] for k in ACCESS if k in attrs), None)
    access = "unknown"
    if rule in ("yes", "permissive", "designated") and not conditions:
        access = "open"
    elif rule in ("no", "private", "customers", "delivery", "destination", "permit",
                  "agricultural", "forestry", "use_sidepath", "emergency", "military"):
        access = "restricted"
    return dict(direction=direction(attrs), access=access, conditional=bool(conditions), conditions=conditions)


def _order(a, b):
    """Return the sign of the tagged order of a relative to b. No metric assumptions."""
    try:
        la, lb = int(a.get("layer", 0)), int(b.get("layer", 0))
    except (TypeError, ValueError):
        return 0
    # With two stacked bridges, an absent layer on either bridge leaves the order open.
    if (sections.classify(a) == sections.classify(b) != "other"
            and ("layer" not in a or "layer" not in b)):
        return 0
    if la != lb:
        return 1 if la > lb else -1
    if "layer" in a and "layer" in b:
        return 0
    rank = {"tunnel": -1, "other": 0, "elevated": 1}
    return rank[sections.classify(a)] - rank[sections.classify(b)]


def _xy(p):
    return round(p[0], 10), round(p[1], 10)


def _conflicts(streets, refs, heights):
    """A shared ref is strong evidence. Quarantine incompatible snapshots or sampled grades."""
    visits = defaultdict(list)
    for i, f in streets:
        nodes = refs.get(f["id"], [])
        for j, ref in enumerate(nodes):
            p = _xy(f["paths"][0][j])
            visits[ref].append((p, heights[i].get(p), f["attrs"], 0 < j < len(nodes)-1))
    positions, grades = set(), set()
    for ref, rows in visits.items():
        if len(rows) < 2:
            continue
        if len({p for p, _, _, _ in rows}) > 1:
            positions.add(ref)
        values = [z for _, z, _, _ in rows if z is not None]
        through = [attrs for _, _, attrs, interior in rows if interior]
        if ((values and max(values) - min(values) > GRADE_LIMIT_M)
                or any(_order(a, b) for j, a in enumerate(through) for b in through[:j])):
            grades.add(ref)
    return positions, grades


def _key(prefix, *parts):
    return prefix + "_" + sha256(world_store.encode(parts).encode()).hexdigest()[:24]


def _pieces(f, refs, invalid, bbox, mx):
    """Emit clipped source segments with separate identities at each boundary cut."""
    way = f.get("world_id", f["id"])
    points = f["paths"][0]
    offset = 0.0
    for j, (a, b) in enumerate(zip(points, points[1:])):
        length = math.hypot((b[0]-a[0])*mx, (b[1]-a[1])*profiles.GY)
        if length == 0:
            continue
        cut = profiles._clip(a, b, bbox)
        if cut:
            pair = []
            for t in cut:
                if t in (0, 1):
                    k = j + int(t)
                    point = list(points[k])
                    ref = refs[k] if refs else None
                    ident = (f"n_{ref}" if ref is not None and ref not in invalid
                             else _key("local", way, k))
                else:
                    point = [a[k] + (b[k]-a[k])*t for k in (0, 1)]
                    ref = None
                    ident = _key("cut", way, j, _xy(point))
                pair.append((ident, point, ref, offset + t*length))
            if pair[1][3] - pair[0][3] >= .001:
                yield j, pair[0], pair[1]
        offset += length


def _spans(pieces, uses):
    """Retain intermediate shape vertices inside an edge."""
    span = []
    for _, start, end in pieces:
        if span and (span[-1][0] != start[0] or uses[start[2]] > 1):
            yield span
            span = []
        if not span:
            span = [start]
        span.append(end)
    if span:
        yield span


def _intersection(a, b, c, d):
    """Diagnostic only. Include endpoint coincidences between distinct source nodes."""
    for p in (a, b):
        if p == c or p == d:
            return p
    den = sections.side(a, b, d) - sections.side(a, b, c)
    if abs(den) < 1e-19:
        return None
    u = -sections.side(a, b, c) / den
    t = sections.side(c, d, a) / den
    if -1e-9 <= t <= 1+1e-9 and -1e-9 <= u <= 1+1e-9:
        return [a[k] + (b[k]-a[k])*t for k in (0, 1)]


def _crossings(segments, features, bbox):
    cells, findings = defaultdict(list), {}
    for k, (i, a, b) in enumerate(segments):
        seen = set()
        for cell in sections.cells([a[1], b[1]], bbox):
            for previous in cells[cell]:
                if previous in seen:
                    continue
                seen.add(previous)
                j, c, d = segments[previous]
                if i == j or {a[0], b[0]} & {c[0], d[0]}:
                    continue
                point = _intersection(a[1], b[1], c[1], d[1])
                if point is None:
                    continue
                shared = ({a[2], b[2]} & {c[2], d[2]}) - {None}
                order = _order(features[j]["attrs"], features[i]["attrs"])
                kind = "conflict" if shared else "separated" if order else "uncertain"
                upper = (j if order > 0 else i) if kind == "separated" else None
                findings[j, i, _xy(point)] = dict(a=j, b=i, lon=point[0], lat=point[1],
                                                   kind=kind, upper=upper)
            cells[cell].append(k)
    return list(findings.values())


def _components(nodes, edges):
    """Weak connectivity of the mapped geometry, including restricted segments."""
    adjacent = defaultdict(list)
    for edge in edges:
        for key in ("a", "b"):
            adjacent[edge[key]].append(edge)
    parts, done = [], set()
    for root in sorted(nodes):
        if root in done:
            continue
        pending, group = [root], []
        done.add(root)
        while pending:
            current = pending.pop()
            group.append(current)
            for edge in adjacent[current]:
                other = edge["b"] if current == edge["a"] else edge["a"]
                if other not in done:
                    done.add(other)
                    pending.append(other)
        parts.append(group)
    for number, group in enumerate(sorted(parts, key=lambda part: -len(part)), 1):
        for ident in group:
            nodes[ident]["component"] = number
            for edge in adjacent[ident]:
                edge["component"] = number
    return len(parts)


def build(root: Path, features: list, bbox: tuple, *, references=None) -> dict:
    """Attach per-way diagnostics and return the selection's clipped graph and crossings."""
    streets = [(i, f) for i, f in enumerate(features) if f["kind"] == "street"]
    streets.sort(key=lambda pair: pair[1]["id"])
    refs, warnings = read_ways(root, features) if references is None else (references, [])
    uses = Counter(ref for way in refs.values() for ref in way)
    heights = {i: {_xy(p): p[2] for p in f.get("profile", []) if p[2] is not None}
               for i, f in streets}
    positions, grades = _conflicts(streets, refs, heights)
    invalid = positions | grades
    w, s, e, n = bbox
    mx = 111320 * math.cos(math.radians((s+n)/2))
    nodes, edges, segments = {}, [], []
    zs = defaultdict(list)
    repeats = Counter()
    for i, f in streets:
        rules = _rules(f["attrs"])
        network = dict(**rules, edge_ids=[], components=[], verified=f["id"] in refs)
        f["network"] = network
        pieces = list(_pieces(f, refs.get(f["id"]), invalid, bbox, mx))
        segments.extend((i, a, b) for _, a, b in pieces)
        for span in _spans(pieces, uses):
            a, b = span[0], span[-1]
            # Shape-only edits and reversal preserve a complete span's ID.
            pair = (f.get("world_id", f["id"]), *sorted((a[0], b[0])))
            key = _key("edge", pair, repeats[pair])
            repeats[pair] += 1
            edge = dict(id=key, a=a[0], b=b[0], feature=i, path=[p[1] for p in span],
                        direction=network["direction"], access=network["access"],
                        verified=network["verified"], conditional=network["conditional"],
                        start_m=round(a[3], 3), end_m=round(b[3], 3), length_m=round(b[3]-a[3], 3))
            edges.append(edge)
            network["edge_ids"].append(key)
            for ident, point, ref, _ in (a, b):
                x, y = point
                node = nodes.setdefault(ident, dict(id=ident, osm_id=ref, lon=x, lat=y, degree=0,
                                                   grade_conflict=ref in grades, position_conflict=ref in positions))
                node["degree"] += 1
                z = heights[i].get(_xy(point))
                if z is not None:
                    zs[ident].append(z)
    for ident, node in nodes.items():
        x, y, degree = node["lon"], node["lat"], node["degree"]
        boundary = min(abs(x-w), abs(x-e), abs(y-s), abs(y-n)) < 1e-10
        node["kind"] = ("boundary" if boundary else "junction" if degree > 2
                        else "end" if degree == 1 else "through")
        node["z_m"] = round(median(zs[ident]), 3) if zs[ident] else None
    count = _components(nodes, edges)
    for edge in edges:
        parts = features[edge["feature"]]["network"]["components"]
        if edge["component"] not in parts:
            parts.append(edge["component"])
    findings = _crossings(segments, features, bbox)
    kinds = Counter(node["kind"] for node in nodes.values())
    cases = Counter(p["kind"] for p in findings)
    present = {node["osm_id"] for node in nodes.values()}
    stats = dict(nodes=len(nodes), edges=len(edges), components=count,
                 length_m=round(math.fsum(e["length_m"] for e in edges), 3),
                 junctions=kinds["junction"], boundaries=kinds["boundary"], ends=kinds["end"],
                 grade_conflicts=len(grades & present), position_conflicts=len(positions & present),
                 uncertain=cases["uncertain"], separated=cases["separated"], conflicts=cases["conflict"],
                 unverified_ways=len(streets)-len(refs),
                 restricted_edges=sum(e["access"] == "restricted" for e in edges),
                 conditional_edges=sum(e["conditional"] for e in edges))
    return dict(nodes=list(nodes.values()), edges=edges, crossings=findings, stats=stats, warnings=warnings)
