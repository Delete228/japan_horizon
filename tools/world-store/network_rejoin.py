# SPDX-License-Identifier: GPL-3.0-only
"""Try alternative cuts at damaged road junctions before building a new scene."""

from collections import defaultdict
from functools import lru_cache
import itertools
import math

import network_junction as junction


def _near_mouth(run, incoming):
    """First physical strip at a junction mouth in counterclockwise order."""
    points = run["samples"]
    pair = slice(-2, None) if incoming else slice(None, 2)
    a, b = points[pair]
    u, v = junction._tangents(points)[pair]
    return [junction._offset(p, t, p[3]*s) for p, t, s in
            ((a, u, -.5), (a, u, .5), (b, v, .5), (b, v, -.5))]


def _clear(patch, ends):
    """Reject a valid polygon that folds back into an approach or overlaps a neighbor."""
    from scene_geometry import area, clip
    points = patch["vertices_m"]
    triangles = [[points[i] for i in tri] for tri in patch["triangles"]]
    strips = [(run["edge"], _near_mouth(run, side)) for run, side in ends]
    for i, (ident, strip) in enumerate(strips):
        if any(abs(area(clip(tri, strip))) > 1e-6 for tri in triangles):
            return False
        if any(ident != key and abs(area(clip(prior, strip))) > 1e-6
               for key, prior in strips[:i]):
            return False
    return True


def _box(patch):
    return [(min(col), max(col)) for col in zip(*patch["vertices_m"])]


def _room(updated, known):
    """A short link can push one intersection through its neighbor's far edge."""
    from scene_geometry import area, clip
    def triangles(patch):
        return [[patch["vertices_m"][i] for i in t] for t in patch["triangles"]]
    for k, (here, bounds) in updated.items():
        if k in known and known[k][0]["vertices_m"] == here["vertices_m"]:
            continue
        for other in itertools.chain((j for j in known if j not in updated), updated):
            if k == other:
                continue
            there, box = updated.get(other) or known[other]
            if any(hi < low-pad or top < lo-pad for (lo,hi),(low,top),pad in
                   zip(bounds,box,(0.,0.,5.))):
                continue
            if any(abs(area(clip(a,b)))>1e-6 for a in triangles(here) for b in triangles(there)):
                return False
    return True


def _strip_options(edge, cuts):
    """Retry a bounded chord approximation before moving a cut along the fitted axis."""
    yield cuts
    for amount in (.05, .15, .25, .5, 1., 1.5):
        for side, sign in itertools.product((0, 1), (1, -1)):
            if cuts[side] == 0:
                continue
            trial = list(cuts)
            trial[side] += sign*amount
            if trial[side] >= .25 and sum(trial) <= edge["s_m"][-1]-.25:
                yield tuple(trial)


def _mouth_options(arms, cuts):
    """Borrow only the unused length of an approach, never a neighbor's patch."""
    wanted = junction._cuts(arms)
    budgets = {}
    for edge, side in arms:
        key = edge["id"]
        a, b = cuts[key][side], cuts[key][1-side]
        space = edge["s_m"][-1]-b-.25
        budgets[key, side] = max(a, min(space, a+min(8., edge["width_m"])))
    for extra in (0., -.05, -.1, -.14, .25, .75, 1.5, 3., 6., 8.):
        trial = {}
        for edge, side in arms:
            key = edge["id"]
            a = cuts[key][side]
            new = min(budgets[key, side], max(a, wanted[key, side])+extra)
            if new > a+.001:
                pair = list(cuts[key])
                pair[side] = new
                trial[key] = tuple(pair)
        if trial:
            yield trial


def _trial(data, kit):
    source = data["junctions"]
    nodes = {n["id"]:n for n in data["nodes"]}
    edges = {e["id"]:e for e in data["edges"] if e["network"] == "road"}
    arms, wanted = defaultdict(list), defaultdict(list)
    for key, e in sorted(edges.items()):
        for i, side in enumerate(("a", "b")):
            arms[e[side]].append((e, i))
    for node, a, b in data["movements"]:
        wanted[node].append((a, b))
    old = set(map(tuple, source["movements"]))
    pending = {node for node, a, b in data["movements"] if (node, a, b) not in old}
    # Geometry checks require only the presence of endpoint levels. The final
    # compiler resolves the published level IDs with every rail and road present.
    levels = {k:"level" for k in nodes}
    protected = set()
    for item in data["checks"]["crossings"]:
        if item["status"] == "at_grade":
            protected.update((item["a"], item["b"]))
    cuts = {k:tuple(v) for k, v in source["trims"].items()}
    known = {p["node"]:(p,_box(p)) for p in source["patches"]}
    chosen, accepted, rejected = {}, [], []
    attempts = 0

    @lru_cache(maxsize=1024)
    def compile_arm(key, pair, retry):
        edge = edges[key]
        if any(p[2] is None for p in edge["samples"]):
            return None
        try:
            return junction._compile(edge, pair, levels, kit, [], retry=retry)
        except ValueError:
            return None

    def patch(node, candidate):
        incident = arms[node]
        if len(incident) < 2 or nodes[node]["z"] is None:
            return None
        ends, ports = [], {}
        for edge, i in incident:
            key = edge["id"]
            parts = compile_arm(key, candidate.get(key, cuts[key]), key in candidate or key in chosen)
            if not parts:
                if key in candidate:
                    raise ValueError("strip_failed")
                continue
            for run, _, pair, _ in parts:
                ends.append((run, bool(i) == (run["direction"] == "forward")))
                ports.update((p["id"], p) for p in pair)
        if len({run["edge"] for run, _ in ends}) < 2:
            return None
        try:
            result = junction._patch(nodes[node], ends, ports, edges, wanted[node], [], kit)
        except ValueError:
            return None
        if candidate and kit is not None and not _clear(result, ends):
            raise ValueError("mouth_overlap")
        return result

    def choose(kind, target, options):
        nonlocal attempts
        tried = set()
        for candidate in options:
            tag = tuple(sorted(candidate.items()))
            if tag in tried or protected.intersection(candidate):
                continue
            tried.add(tag)
            attempts += 1
            sites = sorted({edges[k][side] for k in candidate for side in ("a","b")})
            try:
                changes, updated = [], {}
                for node in sites:
                    before, after = patch(node, {}), patch(node, candidate)
                    if before and not after:
                        raise ValueError("lost_patch")
                    if not after:
                        continue
                    updated[node] = (after, _box(after))
                    original = set(map(tuple, before["movements"])) if before else set()
                    current = set(map(tuple, after["movements"]))
                    if original-current:
                        raise ValueError("lost_turn")
                    changes.extend(sorted(current-original))
                if not changes or (kit is not None and not _room(updated, known)):
                    continue
            except ValueError:
                continue
            known.update(updated)
            chosen.update(candidate)
            cuts.update(candidate)
            accepted.append(dict(kind=kind, target=target, attempts=len(tried),
                                 gained=[list(t) for t in changes],
                                 cuts={k:list(pair) for k,pair in tag}))
            return
        rejected.append(dict(kind=kind, target=target, attempts=len(tried), reason="no_safe_gain"))

    for row in source["issues"]:
        key = row.get("edge")
        if row["code"] in ("unmatched_center_seam", "invalid_run") and key in edges:
            edge = edges[key]
            if edge["structure"] == "ground" and {edge["a"], edge["b"]} & pending:
                choose("strip", key, ({key:pair} for pair in _strip_options(edge, cuts[key])))

    for row in source["issues"]:
        node = row.get("node")
        if row["code"] != "invalid_patch" or node not in pending:
            continue
        if row.get("detail") == "duplicate_corner":
            rejected.append(dict(kind="mouth", target=node, attempts=0, reason="duplicate_corner"))
            continue
        if not patch(node, {}):
            choose("mouth", node, _mouth_options(arms[node], cuts))
    return chosen, dict(attempts=attempts, accepted=accepted, rejected=rejected)


def repair(data, kit):
    """Compile locally improving alternatives, then audit the complete scene."""
    chosen, report = _trial(data, kit)
    source = data["junctions"]
    old = set(map(tuple, source["movements"]))
    allowed = set(map(tuple, data["movements"]))
    args = dict(grid=data["name"], kit=kit, crossings=data["checks"]["crossings"])
    result = junction.solve(data["nodes"], data["edges"], data["movements"], repairs=chosen, **args)
    actual = set(map(tuple, result["movements"]))
    missing = any({row[key] for row in source[group]} - {row[key] for row in result[group]}
                  for group, key in (("runs","id"), ("patches","node")))
    if not result["scene"] or missing or not old <= actual <= allowed:
        raise ValueError("A geometry repair failed final network validation")
    report.update(recovered=len(actual-old), remaining=len(allowed-actual))
    return result, report
