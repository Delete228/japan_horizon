# SPDX-License-Identifier: GPL-3.0-only
"""Place trial supports under the evidence-backed portions of continuous rail decks."""

from collections import Counter
import math

from sections import classify
import viaducts


def _portions(path, local, blocked):
    """Keep separate portions on either side of speculative heights and abrupt jumps."""
    points = []
    for lon, lat, z, _, status, _ in path:
        if status not in ("observed", "restored") or z is None or not math.isfinite(z):
            if len(points) > 1:
                yield points
            points = []
            continue
        point = (*local(lon, lat), z)
        if points:
            step = viaducts._length(points[-1], point)
            if abs(points[-1][2] - z) > .201 + .06 * step:
                blocked["abrupt change"] += 1
                if len(points) > 1:
                    yield points
                points = []
        points.append(point)
    if len(points) > 1:
        yield points


def add(runs: list, features: list, terrain: dict, bbox: tuple) -> int:
    """Attach proposed piers and rejection counts to reconstructed runs only."""
    if not runs:
        return 0
    w, s, e, n = bbox
    lon, lat = (w+e)/2, (s+n)/2
    mx, my = 111320*math.cos(math.radians(lat)), 110950

    def local(x, y):
        return (x-lon)*mx, (y-lat)*my

    def geo(x, y):
        return lon+x/mx, lat+y/my

    def order(run):
        start = run["path"][0][3] if run["path"] else 0
        return features[run["feature"]]["id"], start

    # One reservation list for the entire selection, independent of drawing order.
    used = []
    obstacles = viaducts.Obstacles(features, local, *local(e, n))
    for run in sorted(runs, key=order):
        index = run["feature"]
        tags = features[index]["attrs"]
        run["piers"] = []
        if (run["connector"] or classify(tags) != "elevated"
                or tags.get("service") in ("yard", "siding", "spur", "crossover")
                or tags.get("covered") not in (None, "no", "false", "0")):
            run["blocked"] = {"excluded track": 1}
            continue
        # _propose and the obstacle buffers both assume one standard track slab.
        if (run["width_m"] != viaducts.SINGLE_WIDTH_M or run["depth_m"] != viaducts.DEPTH_M):
            run["blocked"] = {"unsupported dimensions": 1}
            continue
        blocked = Counter()
        for points in _portions(run["path"], local, blocked):
            trial = viaducts.Run([index], points, set())
            piers, excluded = viaducts._propose(trial, obstacles, used, terrain, geo)
            run["piers"].extend(piers)
            blocked.update(excluded)
        if not run["piers"] and not blocked:
            blocked["no supported portion"] += 1
        run["blocked"] = dict(blocked)
    return len(used)
