# SPDX-License-Identifier: GPL-3.0-only
"""Retain visible rail profiles and join only verified OSM vertices."""

from collections import defaultdict
import math
from pathlib import Path
from typing import Optional

import profiles
import roadgraph
import sections


MAX_APPROACH_M = 60


def _approach(tags):
    try:
        return (tags.get("embankment") in ("yes", "1", "true")
                and int(tags.get("layer", 0)) > 0)
    except (ValueError, TypeError):
        return False


def _line(tags):
    name = tags.get("name") or tags.get("name:en")
    return (name, tags.get("operator"), tags.get("railway"), tags.get("gauge")) if name else None


def _conflicts(ways, refs):
    """Isolate disputed coordinates and incompatible through tracks."""
    positions, layers, invalid = {}, {}, set()
    for _, f in ways:
        nodes = refs.get(f.get("id"), ())
        if not nodes:
            continue
        for j, (ref, point) in enumerate(zip(nodes, f["paths"][0])):
            if positions.setdefault(ref, point) != point:
                invalid.add(ref)
            # At a bridge end, a single continuous line can change layer.
            layer = f["attrs"].get("layer")
            if layer is not None and 0 < j < len(nodes)-1 and layers.setdefault(ref, layer) != layer:
                invalid.add(ref)
    return invalid


def _vertex(x, y, along):
    # The sampler stores millimeter chainage. Repeated locations on one
    # alignment can represent distinct nodes or crossings at different levels.
    return round(x, 10), round(y, 10), round(along, 3)


def _boundary(x, y, bbox):
    w, s, e, n = bbox
    return min(abs(x-w), abs(x-e), abs(y-s), abs(y-n)) < 1e-10


def _pieces(f, nodes, invalid, gx, bbox):
    source = f.get("paths", [[]])[0]
    vertices = {}
    offset = 0.0
    for j, ref in enumerate(nodes):
        x, y = source[j]
        if j:
            u, v = source[j-1]
            offset += math.hypot((x-u)*gx, (y-v)*profiles.GY)
        if ref not in invalid:
            vertices[_vertex(x, y, offset)] = f"n_{ref}"

    samples = f.get("profile") or [[*p.xy, None, round(p.along, 3)]
                                   for p in profiles._points(source, bbox, gx, ())]
    path = []
    for k, (x, y, z, along) in enumerate(samples):
        # Only a repeated chainage on re-entry marks a clipping break.
        # Keep all ordinary nulls for the elevation solver.
        if (z is None and k+1 < len(samples) and along == samples[k+1][3]
                and _boundary(x, y, bbox)):
            if len(path) >= 2:
                yield path
            path = []
            continue
        node = vertices.get(_vertex(x, y, along))
        if path and path[-1][3] == along:
            if node:
                path[-1][0], path[-1][1], path[-1][4] = x, y, node
            if path[-1][2] is None:
                path[-1][2] = z
        else:
            path.append([x, y, z, along, node])
    if len(path) >= 2:
        yield path


def build(root: Optional[Path], features: list, bbox: tuple) -> tuple[list, list]:
    """Return independent clipped runs with screened observations and node keys."""
    ways = []
    for i, f in enumerate(features):
        if f["kind"] == "railway":
            kind = sections.classify(f["attrs"])
            if kind == "elevated" or (kind == "other" and _approach(f["attrs"])):
                ways.append((i, f))
    ways.sort(key=lambda item: item[1].get("id", ""))
    records = [f for _, f in ways if root is not None and f.get("id") and f.get("source") and f.get("paths")]
    refs, warnings = roadgraph.read_ways(root, records, kind="railway")
    if len(ways) > len(records):
        warnings.append("Rail source unavailable. Connections withheld.")
    invalid = _conflicts(ways, refs)
    if invalid:
        warnings.append(f"Conflicting rail nodes · {len(invalid)}. Connections withheld.")
    gx = 111320*math.cos(math.radians((bbox[1]+bbox[3])/2))
    runs, approaches = [], []
    ends = defaultdict(set)
    for i, f in ways:
        nodes = refs.get(f.get("id"), ())
        connector = sections.classify(f["attrs"]) == "other"
        paths = list(_pieces(f, nodes, invalid, gx, bbox))
        line = _line(f["attrs"])
        if connector:
            if line and len(paths) == 1 and paths[0][-1][3]-paths[0][0][3] <= MAX_APPROACH_M:
                approaches.append((i, paths[0], line))
            continue
        for path in paths:
            runs.append(dict(feature=i, path=path, connector=False))
            if line and nodes:
                for j in (0, -1):
                    node = path[j][4]
                    if node == f"n_{nodes[j]}":
                        ends[node].add(line)

    # Allow one clipped end for an embankment approach leaving the selection.
    for i, path, line in approaches:
        first, last = path[0], path[-1]
        left, right = line in ends.get(first[4], ()), line in ends.get(last[4], ())
        if ((left and right) or (left and _boundary(*last[:2], bbox))
                or (right and _boundary(*first[:2], bbox))):
            runs.append(dict(feature=i, path=path, connector=True))
    return runs, warnings
