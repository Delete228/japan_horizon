# SPDX-License-Identifier: GPL-3.0-only
"""Compose adjacent survey windows without modifying saved evidence or granting turns."""

from collections import defaultdict
import math

from carriageways import ground
from rail_profile import GRADE as RAIL_GRADE
from roadgraph import GRADE_LIMIT_M


# roadgraph uses the same coordinate precision for matching source samples to a vertex.
def _xy(p):
    return [round(p[0], 10), round(p[1], 10)]


def _distance(a, b):
    mx = 111320 * math.cos(math.radians((a[1]+b[1])/2))
    return math.hypot((a[0]-b[0])*mx, (a[1]-b[1])*110950)


def _claims(data):
    env = data.get("environment", {})
    grid = env.get("grid") or data.get("frame")

    def geo(p):
        x, y = grid["origin_lon_lat"]
        mx, my = grid["meters_per_degree"]
        return [x+p[0]/mx, y+p[1]/my]

    # Retain only complete buildings and indivisible props. Lines and polygon strips
    # are clipped pieces, even when both windows refer to the same source object.
    for row in env.get("buildings", []):
        r = row.get("record")
        if r:
            part = r["parts"][0]
            details = dict(style=r["style"], use=r["use"], build=r["build"]["id"],
                           height_m=part["height_m"], floors=part["floors"], roof=part["roof"])
            yield ["buildings", r["id"], r["id"], geo(r["anchor_m"]), details]
    for item in env.get("objects", []):
        if item["shape"] == "point":
            yield ["props", item["id"], item["owner"], geo(item["points_m"][0]),
                   dict(kind=item["kind"], height_m=item["params"].get("height_m"))]


def _street_sample(feature, node, edge, end):
    """A way's own profile takes priority over the median of the whole junction."""
    path = feature["design"].get("profile", [])
    if not path:
        return node.get("z_m"), "modeled", 0
    along = edge["start_m" if not end else "end_m"]
    p = edge["path"][end]
    step = 1 if not end else -1
    for i, sample in enumerate(path):
        if sample[3] != along or _xy(sample) != _xy(p) or sample[2] is None:
            continue
        j = i+step
        room = _room(sample, path[j], .12) if 0 <= j < len(path) else 0
        return sample[2], sample[4], room
    return None, "unknown", 0


def _room(p, q, grade, interior=False):
    # Reserve half of the unused grade budget if the adjacent sample can also move.
    if q[2] is None or p[2] is None:
        return 0
    return max(0., grade*_distance(p, q)-abs(p[2]-q[2])) * (1 if interior else .5)


def _ends(data):
    nodes = {n["id"]: n for n in data.get("graph", {}).get("nodes", [])}
    for edge in data.get("graph", {}).get("edges", []):
        f = data["features"][edge["feature"]]
        design = f["design"]
        for end in (0, -1):
            node = nodes[edge["a" if not end else "b"]]
            if node["kind"] != "boundary":
                continue
            z, basis, room = _street_sample(f, node, edge, end)
            invalid = (node["grade_conflict"] or node["position_conflict"] or not edge["verified"])
            yield dict(kind="street", owner=f["world_id"], link=edge["id"], end=end,
                       xy=_xy(edge["path"][end]), inner=_xy(edge["path"][1 if not end else -2]),
                       ref=node["id"], invalid=invalid, z=z, basis=basis, room=room,
                       layer=f["attrs"].get("layer", "0"), structure=design["structure"],
                       width_m=design["width_m"], lanes=design["lanes"])
    for index, run in enumerate(data.get("reconstruction", {}).get("runs", [])):
        f, path = data["features"][run["feature"]], run["path"]
        for end in (0, -1):
            p, q = path[end], path[1 if not end else -2]
            # A referenced rail node may also anchor another run or a turnout.
            room = 0 if p[5] else _room(p, q, RAIL_GRADE, len(path) > 2)
            yield dict(kind="rail", owner=f["world_id"], link=index, end=end,
                       xy=_xy(p), inner=_xy(q), z=p[2], basis=p[4], ref=p[5], invalid=False,
                       room=room, layer=f["attrs"].get("layer", "0"),
                       structure=f["attrs"].get("bridge"), width_m=run["width_m"], lanes=None)


def compact(data):
    """Retain only the boundary inputs needed after dropping a full selection."""
    return dict(schema="jh.seam_inputs.v1", claims=list(_claims(data)),
                ends=list(_ends(data)), terrain=data.get("terrain") or {})


def _own(tiles, issues, stats):
    claims = defaultdict(list)
    for t in tiles:
        for kind, ident, source, position, attrs in t["data"]["claims"]:
            # Millimeter rounding of the local anchor can put either copy on the
            # boundary. Snap within one millimeter before the half-open test.
            w, s, e, n = t["bbox"]
            x, y = position
            dx = .001/(111320*math.cos(math.radians(y)))
            dy = .001/110950
            inside = w-dx <= x < e-dx and s-dy <= y < n-dy
            claims[kind, ident].append((not inside, t["window"], source, position, attrs))

    owners = dict(buildings={}, props={})
    for (kind, ident), copies in sorted(claims.items()):
        copies.sort(key=lambda c: c[:2])
        _, window, source, pos, attrs = copies[0]
        owners[kind][ident] = window
        stats[kind] += 1
        stats["duplicate_"+kind] += len(copies)-1
        for _, other, alt_source, alt_pos, alt_attrs in copies[1:]:
            changed = sorted(k for k, v in attrs.items() if alt_attrs.get(k) != v)
            if _distance(pos, alt_pos) > .05:
                changed.append("position")
            if source != alt_source:
                changed.append("source")
            if changed:
                facts = dict(other=other, changed=changed)
                if kind == "props":
                    facts["id"] = ident
                issues.append(dict(window=window, owner=source, code="seam_"+kind, facts=facts))
    return owners


def _level(a, b):
    """Keep measured anchors fixed. Permit a local repair only within both grade budgets."""
    if a["z"] is None or b["z"] is None:
        return None, "height_missing"
    if a["z"] == b["z"]:
        return a["z"], "aligned"
    if abs(a["z"]-b["z"]) > GRADE_LIMIT_M:
        return None, "height_conflicts"
    # Keep modeled PLATEAU and observed airborne heights. A terrain fallback on
    # a street cannot substitute for a different vertical reference at the seam.
    if a["kind"] == "street" and "terrain" in (a["basis"], b["basis"]) and a["basis"] != b["basis"]:
        return None, "height_conflicts"
    room = [p["room"] if p["basis"] in ("estimated", "restored", "interpolated", "terrain") else 0
            for p in (a, b)]
    lo = max(a["z"]-room[0], b["z"]-room[1])
    hi = min(a["z"]+room[0], b["z"]+room[1])
    if hi < lo:
        return None, "height_conflicts"
    return min(hi, max(lo, (a["z"]+b["z"])/2)), "height_resolved"


def _shared(a, b, axis):
    """Reject a grid gap or overlap rather than stitching the wrong rectangles."""
    w, e = a["bbox"], b["bbox"]
    if not (round(w[axis+2], 10) == round(e[axis], 10) and
            all(round(w[k], 10) == round(e[k], 10) for k in (1-axis, 3-axis))):
        raise ValueError("Adjacent tile bounds must share one complete side")
    return round(w[axis+2], 10), round(w[1-axis], 10), round(w[3-axis], 10)


def _terrain(a, b, axis, at, lo, hi):
    """A sampling strip for boundary checks. A gap on either side remains open."""
    def point(v):
        return [v, at] if axis else [at, v]

    dem = [t["data"]["terrain"] for t in (a, b)]
    if not any(g.get("z_m") for g in dem):
        return dict(points=[], missing=0, conflicts=0)
    steps = max(1, math.ceil(_distance(point(lo), point(hi))/4))
    path, missing, conflicts = [], 0, 0
    for i in range(steps+1):
        xy = point(lo+(hi-lo)*(i/steps))
        u, v = [ground(g, *xy) for g in dem]
        if u is None or v is None:
            missing += 1
        elif u != v:
            conflicts += 1
        path.append([*xy, u if u == v else None])
    return dict(points=path, missing=missing, conflicts=conflicts)


def _seam(left, right, axis, issues, stats):
    at, lo, hi = _shared(left, right, axis)
    windows = [left["window"], right["window"]]
    before = len(issues)
    joins = []
    groups = defaultdict(lambda: [[], []])
    for i, tile in enumerate((left, right)):
        for p in tile["data"]["ends"]:
            if p["xy"][axis] == at and lo <= p["xy"][1-axis] <= hi:
                groups[p["kind"], p["owner"], p["xy"][1-axis]][i].append(p)
    for (kind, owner, along), (aa, bb) in sorted(groups.items()):
        facts = dict(kind=kind, at=along)
        code = None
        if not aa or not bb:
            code = "unmatched"
        elif len(aa) != 1 or len(bb) != 1:
            code = "ambiguous"
        else:
            a, b = aa[0], bb[0]
            if (a["end"] == b["end"] or a["ref"] != b["ref"] or a["invalid"] or b["invalid"]
                    or a["inner"][axis] >= at or b["inner"][axis] <= at):
                code = "topology"
            elif any(a[k] != b[k] for k in ("layer", "structure", "lanes")):
                code = "structure"
            else:
                z, status = _level(a, b)
                if z is None:
                    code = status
                    facts.update(a_m=a["z"], b_m=b["z"], a_basis=a["basis"], b_basis=b["basis"])
                else:
                    stats[kind+"_joins"] += 1
                    stats[status] += 1
                    # Export a shared center vertex only. Width diagnostics remain
                    # independent because two valid centerlines can have different edges.
                    joins.append(dict(kind=kind, owner=owner, point=[*a["xy"], z],
                                      a=a["link"], b=b["link"], a_end=a["end"], b_end=b["end"],
                                      status=status, a_m=a["z"], b_m=b["z"],
                                      a_basis=a["basis"], b_basis=b["basis"]))
                    if abs(a["width_m"]-b["width_m"]) > .05:
                        code = "width"
                        facts.update(a_m=a["width_m"], b_m=b["width_m"])
        if code:
            first = 0 if aa else 1
            facts["other"] = windows[1-first]
            stats[code] += 1
            issues.append(dict(window=windows[first], owner=owner, code="seam_"+code, facts=facts))

    terrain = _terrain(left, right, axis, at, lo, hi)
    stats["terrain_samples"] += len(terrain["points"])
    for key in ("missing", "conflicts"):
        if terrain[key]:
            stats["terrain_"+key] += terrain[key]
            issues.append(dict(window=windows[0], owner="", code="seam_terrain_"+key,
                               facts=dict(other=windows[1], samples=terrain[key])))
    return dict(a=windows[0], b=windows[1], axis="lat" if axis else "lon", at=at,
                joins=joins, terrain=terrain, issues=len(issues)-before)


def build(tiles):
    """Attach canonical ownership and shared center vertices to regular survey tiles."""
    grid, windows = {}, set()
    for tile in tiles:
        xy = tile["x"], tile["y"]
        if xy in grid or tile["window"] in windows:
            raise ValueError("Repeated tile position or selection key")
        data = tile["data"]
        if data.get("schema") != "jh.seam_inputs.v1":
            data = compact(data)
        grid[xy] = dict(tile, data=data)
        windows.add(tile["window"])

    stats = dict(tiles=len(grid), buildings=0, props=0, duplicate_buildings=0, duplicate_props=0,
                 street_joins=0, rail_joins=0, aligned=0, height_resolved=0, height_conflicts=0,
                 height_missing=0, unmatched=0, ambiguous=0, topology=0, structure=0, width=0,
                 terrain_samples=0, terrain_missing=0, terrain_conflicts=0)
    issues, seams = [], []
    owners = _own([grid[k] for k in sorted(grid)], issues, stats)
    for (x, y), tile in sorted(grid.items()):
        for axis, neighbor in enumerate(((x+1, y), (x, y+1))):
            if neighbor in grid:
                seams.append(_seam(tile, grid[neighbor], axis, issues, stats))
    stats.update(issues=len(issues), seams=len(seams))
    return dict(schema="jh.seams.v1", owners=owners, seams=seams, issues=issues, stats=stats)
