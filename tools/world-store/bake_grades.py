# SPDX-License-Identifier: GPL-3.0-only
"""Preview-only heights. Keep the signed-off source observations unchanged."""

from collections import defaultdict
import heapq
import math

import sections


def deck_index(data):
    faces = defaultdict(list)
    for feature in data["features"]:
        if feature["kind"] == "bridge":
            for ring in feature.get("surfaces", {}).get("deck", []):
                for cell in sections.cells(ring, data["bbox"]):
                    faces[cell].append(ring)
    return faces


def bridge_samples(feature, faces, counts):
    """Fill holes from intersecting PLATEAU deck triangles before estimating a grade."""
    attrs, design = feature["attrs"], feature["design"]
    highway = attrs.get("highway")
    path = design["profile"]
    for pt in path:
        if pt[2] is not None:
            continue
        cell = tuple(math.floor(v*sections.SCALE) for v in pt[:2])
        at = [v for ring in faces.get(cell, ()) if (v := sections.elevation(ring, pt)) is not None]
        if at:
            pt[2] = max(at) if highway == "motorway" or attrs.get("layer") == "3" else min(at)
            counts["deck_samples"] += 1


def address(pt):
    return round(pt[0], 8), round(pt[1], 8)


def rail_joins(tracks, counts):
    """Taper estimated ends of the same track at the exact same boundary coordinate."""
    ends = defaultdict(list)
    for key, uid, path in tracks:
        if len(path) >= 2:
            ends[uid, address(path[0])].append((key, path))
            ends[uid, address(path[-1])].append((key, path[::-1]))
    for pair in ends.values():
        if len(pair) != 2 or pair[0][0] == pair[1][0]:
            continue
        a, b = (path[0] for _, path in pair)
        if a[2] is None or b[2] is None or abs(a[2]-b[2]) < 0.01:
            continue
        anchors = [pt[2] for pt in (a,b) if pt[4] != "estimated"]
        if len(anchors) > 1:
            continue
        # The longer unobserved approach has more room for a gentle taper.
        ends_at = []
        for _, path in pair:
            end = next((i for i, r in enumerate(path[1:], 1) if r[4] != "estimated"), len(path)-1)
            ends_at.append((end, abs(path[end][3]-path[0][3])))
        left, right = (max(0.01, min(length, 150)) for _, length in ends_at)
        target = anchors[0] if anchors else (a[2]*right+b[2]*left)/(left+right)
        for (_, path), (end, length) in zip(pair, ends_at):
            delta = target-path[0][2]
            if not delta:
                continue
            if length <= 0:
                continue
            taper = min(length, max(20, abs(delta)/0.05))
            for pt in path[:end]:
                d = abs(pt[3]-path[0][3])
                if d >= taper:
                    break
                pt[2] += delta*(1-d/taper)
        counts["rail_tapers"] += 1


def approaches(ground, roads, motorway_paths, counts):
    """Connect incomplete decks and ground approaches without linking crossings in plan."""
    # Only continue a bridge at an actual matching endpoint. No adjacency
    # from the proximity of parallel lanes or intersecting centerlines.
    highways = {id(path) for path in motorway_paths}
    known = {}
    motorway = []
    for path, _, kind in roads:
        if kind != 1 or not path:
            continue
        for pt in path:
            if pt[2] is not None:
                known[address(pt)] = pt[2]
                if id(path) in highways:
                    motorway.append((*ground.xz(*pt[:2]), pt[2]))
    # Use a nearby measured deck to anchor an unobserved motorway fragment.
    # A shared key makes the estimate identical on either side of the cut.
    for path, _, kind in roads:
        if kind != 1 or not path or id(path) not in highways:
            continue
        for pt in (path[0], path[-1]):
            key = address(pt)
            if key not in known:
                x, z = ground.xz(*pt[:2])
                h = ground.height(x,z)
                distance, value = min(((math.hypot(a-x,b-z), y) for a,b,y in motorway),
                                      default=(math.inf, 0))
                known[key] = max(h+5, value) if distance < 600 else h+9
                counts["estimated_motorway_ends"] += 1

    def node(pt, path, kind):
        # An interior deck sample cannot be an at-grade junction with the
        # street below. Only common endpoints participate in the approach.
        return (*address(pt), int(kind == 1 and pt is not path[0] and pt is not path[-1]))

    grade, neighbors = {}, defaultdict(list)
    for path, _, kind in roads:
        if not path or kind == 2:
            continue
        if kind == 1:
            anchors = [(i, known[address(pt)]) for i, pt in enumerate(path) if address(pt) in known]
            if not anchors:
                anchors = [(i, ground.height(*ground.xz(*path[i][:2]))) for i in (0, len(path)-1)]
            # Keep the nearest deck level beyond the last survey return.
            anchors = [(0, anchors[0][1]), *anchors, (len(path)-1, anchors[-1][1])]
            for (a, low), (b, high) in zip(anchors, anchors[1:]):
                for i in range(a, b+1):
                    pt = path[i]
                    if pt[2] is None:
                        counts["estimated_bridge_samples"] += 1
                    pt[2] = low+(high-low)*(i-a)/max(1,b-a)
        # Propagate a lower limit for approach heights from the high side.
        # A bare DEM can follow the bank below a road or one side of a cut.
        # Do not connect a deck interior to an unrelated lower road.
        for pt in path:
            key = node(pt, path, kind)
            height = ground.height(*ground.xz(*key[:2]))
            if kind == 1:
                height = max(height, pt[2])
            grade[key] = max(grade.get(key, height), height)
        for a, b in zip(path, path[1:]):
            ka, kb = node(a,path,kind), node(b,path,kind)
            dist = math.dist(ground.xz(*ka[:2]), ground.xz(*kb[:2]))
            neighbors[ka].append((kb, dist))
            neighbors[kb].append((ka, dist))

    pending = [(-y, key) for key, y in grade.items()]
    heapq.heapify(pending)
    while pending:
        neg, here = heapq.heappop(pending)
        if -neg < grade[here]:
            continue
        for nxt, length in neighbors.get(here, ()):
            y = -neg-0.12*length
            if y > grade[nxt]+0.0001:
                grade[nxt] = y
                heapq.heappush(pending, (-y,nxt))
    for path, _, kind in roads:
        if kind in (0,1,3):
            for pt in path:
                pt[2] = grade[node(pt,path,kind)]
