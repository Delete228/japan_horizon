# SPDX-License-Identifier: GPL-3.0-only
"""Build a reviewable street design without replacing source attributes or elevations."""

from collections import Counter
from functools import lru_cache
import math
import re
from statistics import median
from xml.etree import ElementTree as ET

import plateau
import roadgraph
import world_store


MATERIAL = {v: k for k, values in {
    "asphalt": "asphalt",
    "concrete": "concrete concrete:plates concrete:lanes",
    "paving": "paving_stones paving_stones:lanes sett cobblestone unhewn_cobblestone bricks",
    "gravel": "gravel fine_gravel pebblestone",
    "dirt": "dirt earth mud",
    "unpaved": "unpaved ground sand grass compacted woodchips rock",
    "paved": "paved",
}.items() for v in values.split()}
# Desktop preview priors only. Keep strip counts and material evidence independent.
LANE_WIDTH = {"highway": 3.4, "ramp": 3.25, "street": 3.0, "track": 3.0, "service": 2.75}
MAX_GAP_M = 12
MAX_WIDTH_SAMPLES = 25


def _structure(tags):
    def yes(key):
        return tags.get(key, "no") not in ("0", "no", "false")
    bridge = yes("bridge")
    tunnel = yes("tunnel") or tags.get("location") in ("underground", "underwater")
    if bridge and tunnel:
        return "unknown"
    if tunnel:
        return "tunnel"
    if bridge:
        return "bridge"
    if (yes("covered") or yes("ford") or tags.get("layer", "0") != "0"
            or tags.get("level", "0") != "0" or tags.get("location") in ("overground", "roof")):
        return "unknown"
    return "ground"


def _class(highway):
    if highway in ("motorway", "trunk"):
        return "highway"
    if highway.endswith("_link"):
        return "ramp"
    return highway if highway in ("service", "track") else "street"


def _count(tags, key, issues, minimum=0):
    if key not in tags:
        return None
    value = str(tags[key]).strip()
    if re.fullmatch(r"\d{1,2}", value) and minimum <= int(value) <= 16:
        return int(value)
    issues.append("Review " + key)
    return None


def _meters(text):
    match = re.fullmatch(r"(\d{1,2}(?:\.\d+)?)\s*m?", str(text).strip())
    if match and 1 <= float(match[1]) <= 60:
        return round(float(match[1]), 3)


def _tag_width(tags, issues):
    for key in ("width:carriageway", "width", "est_width"):
        if key not in tags:
            continue
        width = _meters(tags[key])
        if width is not None:
            return width, key
        if key == "est_width":
            parts = re.split("[〜～–-]", str(tags[key]))
            if len(parts) == 2:
                lo, hi = map(_meters, parts)
                if lo and hi and lo < hi:
                    return round((lo+hi)/2, 3), key
        issues.append("Review " + key)
    return None, None


def _lanes(tags, road_class, width, issues):
    total = _count(tags, "lanes", issues, minimum=1)
    forward = _count(tags, "lanes:forward", issues)
    backward = _count(tags, "lanes:backward", issues)
    shared = _count(tags, "lanes:both_ways", issues)
    flow = roadgraph.direction(tags)
    direct, reverse = flow == "forward", flow == "reverse"
    if flow == "unknown":
        issues.append("Review variable direction")
    # Only complete partitions can replace a missing total.
    parts = None
    if forward is not None and backward is not None:
        parts = forward + backward + (shared or 0)
    elif direct and forward is not None and not shared and not backward:
        parts = forward
    elif reverse and backward is not None and not shared and not forward:
        parts = backward
    source = "osm"
    if total is None and parts and parts <= 16:
        total, source = parts, "osm-directional"
    if total is None:
        single = direct or reverse or road_class in ("service", "track", "ramp") or (width and width < 5)
        total, source = 1 if single else 2, "class-estimate"
    if ((parts is not None and parts != total) or (direct and backward) or (reverse and forward)
            or sum(k or 0 for k in (forward, backward, shared)) > total
            or ((direct or reverse) and shared)):
        issues.append("Conflicting directional lanes")
        forward = backward = shared = None
    elif direct or reverse:
        forward, backward = (total, 0) if direct else (0, total)
    return dict(lanes=total, lanes_source=source, lanes_forward=forward, lanes_backward=backward,
                lanes_both_ways=shared)


@lru_cache(maxsize=4)
def _outlines(path, modified_ns):
    """Cache bounded LOD2 plan geometry per verified source revision in memory."""
    if path.stat().st_size > 128 * 1024**2:
        raise ValueError("road file exceeds the width scan budget")
    if world_store.digest_file(path) != path.name:
        raise ValueError("road source checksum mismatch")
    items = {}
    remaining = 250000
    with path.open("rb") as stream:
        for obj in plateau._members(stream):
            if plateau.KINDS[obj.tag] != "road":
                continue
            key = obj.get(plateau.GML + "id")
            for area in obj.findall("{*}trafficArea/{*}TrafficArea"):
                if area.findtext("{*}function") != "1000":
                    continue
                for poly in area.findall("{*}lod2MultiSurface//{*}Polygon"):
                    if poly.find("{*}interior") is not None:
                        continue
                    raw = poly.findtext("{*}exterior/{*}LinearRing/{*}posList", "").split()
                    if len(raw) < 12 or len(raw) % 3 or len(raw) > 3*1024:
                        continue
                    # Ignore LOD2 placeholder Z. EPSG:6697 stores latitude before longitude.
                    ring = tuple(zip(map(float, raw[1::3]), map(float, raw[::3])))
                    if ring[0] != ring[-1] or any(not (122 <= x <= 154 and 20 <= y <= 46) for x, y in ring):
                        continue
                    remaining -= len(ring)
                    if remaining < 0:
                        raise ValueError("road outlines exceed the width scan budget")
                    items.setdefault(key, []).append((world_store.extent([ring]), ring))
    return items


def _plans(root, sources, matches, notices):
    """Use only road IDs with accepted 3D surface matches in the current window."""
    result = {}
    if root is None or not sources:
        return result
    groups = {}
    for key in sorted(matches):
        source, _, native = key.partition("/")
        groups.setdefault(source, {})[native] = key
    for source, ids in groups.items():
        digest = sources.get(source, {}).get("sha256", "")
        if not re.fullmatch("[a-f0-9]{64}", digest):
            continue
        path = root / "objects" / digest
        try:
            plans = _outlines(path, path.stat().st_mtime_ns)
            for native in ids.keys() & plans.keys():
                result[ids[native]] = plans[native]
        except (OSError, ValueError, ET.ParseError) as exc:
            notices.append(f"{source} · width evidence unavailable ({type(exc).__name__})")
    return result


def _section(ring, point, tangent, mx):
    """Width and signed center offset of the one section containing the way."""
    x, y = point[:2]
    u, v = tangent
    cuts = []
    prev = None
    for lon, lat in ring:
        east, north = (lon-x)*mx, (lat-y)*110950
        along, right = u*east+v*north, v*east-u*north
        if prev and (prev[0] > 0) != (along > 0):
            cuts.append(prev[1] + (right-prev[1])*prev[0]/(prev[0]-along))
        prev = along, right
    cuts.sort()
    for left, right in zip(cuts[::2], cuts[1::2]):
        if left < 0 < right:
            return right-left, (right+left) / 2


def _observations(feature, plans, mx):
    """Probe local normals inside carriageways. Reject missing and competing outlines."""
    path = feature.get("profile", [])
    ids = sorted(feature.get("evidence", {}).get("matches", {}).keys() & plans.keys())
    if not ids or len(path) < 5:
        return
    samples = []
    for i in range(1, len(path)-1, math.ceil((len(path)-2)/MAX_WIDTH_SAMPLES)):
        a, p, b = path[i-1:i+2]
        if any(q[2] is None for q in (a, p, b)):
            continue
        x, y = p[:2]
        dx, dy = (b[0]-a[0])*mx, (b[1]-a[1])*110950
        length = math.hypot(dx, dy)
        if length < .5 or length < .96*(b[3]-a[3]):
            continue
        hits = []
        for key in ids:
            for (w, e, s, n), ring in plans[key]:
                if w <= x <= e and s <= y <= n:
                    hit = _section(ring, p, (dx/length, dy/length), mx)
                    if hit:
                        hits.append((*hit, key))
        if len(hits) == 1:
            width, offset, key = hits[0]
            if 1.5 <= width <= 45 and abs(offset) <= width*.18:
                samples.append((width, p[3], key))
    if len(samples) < 3 or samples[-1][1]-samples[0][1] < 5:
        return
    widths = sorted(w for w, _, _ in samples)
    value = median(widths)
    if widths[-1]-widths[0] > max(1, value*.25):
        return
    return dict(width_m=round(value, 3), cuts=len(samples),
                sources=sorted({key for _, _, key in samples}))


def ground(terrain, lon, lat):
    """Sample the same Web Mercator pixel centers and triangle diagonals as terrain.js."""
    if not terrain or not terrain.get("z_m"):
        return None
    w, s, e, n = terrain["bbox"]
    cols, rows, z = terrain["cols"], terrain["rows"], terrain["z_m"]
    if not (w <= lon <= e and s <= lat <= n and cols >= 2 and rows >= 2):
        return None

    def merc(degrees):
        return math.asinh(math.tan(math.radians(degrees)))

    x = (lon-w)/(e-w)*(cols-1)
    y = (merc(n)-merc(lat))/(merc(n)-merc(s))*(rows-1)
    i, j = min(cols-2, int(x)), min(rows-2, int(y))
    k, u = j*cols+i, x-i
    # Web Mercator locates rows. The triangles interpolate in local east and north.

    def latitude(row):
        return math.degrees(math.atan(math.sinh(merc(n)+(merc(s)-merc(n))*row/(rows-1))))

    top = latitude(j)
    v = (top-lat)/(top-latitude(j+1))
    nw, ne, sw, se = z[k], z[k+1], z[k+cols], z[k+cols+1]
    if nw is not None and se is not None:
        weights = (1-u, u-v, 0, v) if u > v else (1-v, 0, v-u, u)
    else:
        weights = (1-u-v, u, v, 0) if u+v <= 1 else (0, 1-v, 1-u, u+v-1)
    value = 0
    for h, weight in zip((nw, ne, sw, se), weights):
        if weight > 1e-8:
            if h is None or not math.isfinite(h):
                return None
            value += h * weight
    return round(value, 3)


def _profile(f, structure, terrain):
    points = [[x, y, z, s, "unknown" if z is None else "modeled"] for x, y, z, s in f.get("profile", ())]
    if structure in ("tunnel", "unknown"):
        return [[x, y, None, s, "unknown"] for x, y, _, s, _ in points]
    reasons = f.get("evidence", {}).get("gaps", {})
    if structure == "bridge" or set(reasons) - {"no road face", "outside selection"}:
        return points  # Preserve unresolved levels, bridge ends, ambiguous faces and rejected steps.
    left = None
    for i, p in enumerate(points):
        # The raw sampler places a null separator before a repeated chainage on re-entry.
        if p[2] is None:
            if i+1 < len(points) and p[3] == points[i+1][3]:
                left = None
            continue
        if left is not None and i > left+1:
            q = points[left]
            ds = p[3]-q[3]
            if 0 < ds <= MAX_GAP_M and abs(p[2]-q[2]) <= .12*ds:
                for mid in points[left+1:i]:
                    mid[2] = round(q[2]+(mid[3]-q[3])*(p[2]-q[2])/ds, 3)
                    mid[4] = "interpolated"
        left = i

    # Keep the two elevation references apart on a partially modeled road.
    if terrain and all(p[2] is None for p in points):
        previous = None
        for i, p in enumerate(points):
            if i+1 < len(points) and p[3] == points[i+1][3]:
                previous = None
                continue
            z = ground(terrain, p[0], p[1])
            if z is None or (previous and abs(z-previous[2]) > .30+.20*(p[3]-previous[3])):
                previous = None
            else:
                p[2], p[4], previous = z, "terrain", p
    return points


def _design(feature, terrain, plans, mx):
    tags, issues = feature["attrs"], []
    kind = _class(tags.get("highway", ""))
    structure = _structure(tags)
    surface = MATERIAL.get(tags.get("surface"), "unknown")
    width, key = _tag_width(tags, issues)
    lanes = _lanes(tags, kind, width, issues)
    cuts = _observations(feature, plans, mx) if structure in ("ground", "bridge") else None
    source = "osm-estimate" if key == "est_width" else "osm"
    if cuts:
        span = cuts["width_m"]
        if source == "osm" and width is not None:
            if abs(span-width) > max(.75, .2*width):
                issues.append("Road section differs from tagged width")
        elif 2.3*lanes["lanes"] <= span <= max(6.1, 4.5*lanes["lanes"]):
            width, source = span, "plateau"
        else:
            issues.append("Check section width against lane count")
    if width is None:
        source = "class-estimate" if lanes["lanes_source"] == "class-estimate" else "lane-estimate"
        width = lanes["lanes"]*LANE_WIDTH[kind]
        if lanes["lanes"] == 1 and kind in ("street", "service"):
            width = 4.0 if kind == "street" else 3.5
    if width < 2.3*lanes["lanes"]:
        issues.append("Narrow strip for lane count")
    profile = _profile(feature, structure, terrain)
    if not profile or any(p[2] is None for p in profile):
        issues.append("Missing road elevation")
    if surface == "unknown":
        issues.append("Unknown surface")
    return {"class": kind, "width_m": round(width, 3), "width_source": source, "width_tag": key,
            "width_evidence": cuts, **lanes, "surface": surface, "structure": structure,
            "profile": profile, "issues": issues}


def build(features, terrain, bbox, *, root=None, sources=None):
    """Attach preview inputs to streets only. Source geometry and evidence stay untouched."""
    streets = [f for f in features if f["kind"] == "street"]
    matches = {key for f in streets for key in f.get("evidence", {}).get("matches", {})}
    notices = []
    plans = _plans(root, sources, matches, notices)
    mx = 111320 * math.cos(math.radians((bbox[1]+bbox[3])/2))
    for f in streets:
        f["design"] = _design(f, terrain, plans, mx)
    return summary(streets, notices)


def summary(streets, notices):

    def counts(field):
        return dict(Counter(f["design"][field] for f in streets))

    return dict(ways=len(streets), surfaces=counts("surface"), structures=counts("structure"),
                widths=counts("width_source"), lanes=counts("lanes_source"),
                samples=dict(Counter(p[4] for f in streets for p in f["design"]["profile"])),
                review_ways=sum(bool(f["design"]["issues"]) for f in streets),
                width_checks=sum(bool(f["design"]["width_evidence"]) for f in streets),
                warnings=notices)


SECTION_ISSUE = "Check section width against lane count"


def section(feature):
    """Use repeated cuts as a preview width, keeping explicit counts and widths."""
    d, tags = feature["design"], feature["attrs"]
    if "section_repair" in d:
        d = dict(d, **d["section_repair"])
    cuts = d.get("width_evidence")
    if not cuts or cuts["cuts"] < 3 or d["structure"] not in ("ground", "bridge"):
        return
    if d.get("width_tag") or set(d["issues"]) - {SECTION_ISSUE, "Missing road elevation", "Unknown surface"}:
        return
    width = cuts["width_m"]
    if SECTION_ISSUE not in d["issues"]:
        if d["width_source"] == "plateau":
            return width, d["lanes"]
        return
    if (d["structure"] != "ground" or d["class"] != "street" or d["lanes_source"] != "class-estimate"
            or roadgraph.direction(tags) == "unknown"
            or any(k.startswith(("lanes", "parking", "shoulder", "cycleway", "busway"))
                   or ":lanes" in k or k.endswith(":conditional") for k in tags)):
        return
    # Select the smallest plausible strip count. Keep broad intersections, parking
    # and explicitly unmarked ways out of the multi-lane preview.
    lanes = math.ceil(width/4.5)
    if (1 <= lanes <= 3 and width >= 2.7*lanes
            and (lanes == 1 or tags.get("lane_markings") != "no")):
        return width, lanes


def reconcile(feature, shared=None):
    """Apply an eligible local or verified cross-window section exactly once."""
    d = feature["design"]
    if not shared and SECTION_ISSUE not in d.get("issues", []):
        return False
    choice = shared or section(feature)
    if not choice:
        return False
    width, lanes = choice
    if d.get("width_tag") or (lanes != d["lanes"] and d["lanes_source"] in ("osm", "osm-directional")):
        return False
    if (width, lanes) == (d["width_m"], d["lanes"]):
        return False
    if "section_repair" not in d:
        fields = ("width_m", "width_source", "lanes", "lanes_source", "lanes_forward", "lanes_backward")
        d["section_repair"] = {k: d.get(k) for k in fields}
        d["section_repair"]["issues"] = list(d["issues"])
    if shared:
        d["shared_section"] = True
    d.update(width_m=width, width_source="plateau")
    if lanes != d["lanes"]:
        d.update(lanes=lanes, lanes_source="plateau")
        flow = roadgraph.direction(feature["attrs"])
        if flow in ("forward", "reverse"):
            d.update(lanes_forward=lanes if flow == "forward" else 0,
                     lanes_backward=lanes if flow == "reverse" else 0)
    if SECTION_ISSUE in d["issues"]:
        d["issues"].remove(SECTION_ISSUE)
    return True


def junctions(data):
    """Find ground-only modeled anchors at verified graph nodes on this selection."""
    graph = data.get("graph", {})
    valid = {n["id"] for n in graph.get("nodes", [])
             if n.get("osm_id") and n.get("kind") != "boundary"
             and not n["grade_conflict"] and not n["position_conflict"]}
    for edge in graph.get("edges", []):
        f = data["features"][edge["feature"]]
        if not edge["verified"] or f.get("design", {}).get("structure") != "ground":
            valid.difference_update((edge["a"], edge["b"]))
    anchors = {n["id"]: n["z_m"] for n in graph.get("nodes", []) if n["id"] in valid}
    points = {}
    for edge in graph.get("edges", []):
        f = data["features"][edge["feature"]]
        for end, key, along in ((0, "a", "start_m"), (-1, "b", "end_m")):
            xy = roadgraph._xy(edge["path"][end])
            points[f["world_id"], xy, edge[along]] = anchors.get(edge[key])
    return points


def recover(feature, junctions):
    """Bridge a short, gentle gap between modeled samples or verified ground nodes."""
    d = feature["design"]
    if ("Missing road elevation" not in d.get("issues", []) or d["structure"] != "ground"
            or set(feature.get("evidence", {}).get("gaps", {})) != {"no road face"}):
        return False
    path = d["profile"]
    if not any(p[4] == "modeled" for p in path) or any(p[4] == "terrain" for p in path):
        return False
    proposals = {}
    left = None
    for i, p in enumerate(path):
        key = feature["world_id"], roadgraph._xy(p), p[3]
        if (i and p[3] <= path[i-1][3]) or (p[2] is None and key in junctions and junctions[key] is None):
            left = None
        if p[2] is None:
            z = junctions.get(key)
        else:
            z = p[2] if p[4] == "modeled" else None
        if z is None:
            continue
        if left is not None:
            j, h = left
            ds = p[3]-path[j][3]
            if (0 < ds <= 30 and abs(z-h) <= .06*ds and
                    all(q[2] is None for q in path[j+1:i])):
                for k in range(j, i+1):
                    q = path[k]
                    if q[2] is None:
                        proposals[k] = round(h+(q[3]-path[j][3])*(z-h)/ds, 3)
        left = i, z
    # Reject a junction estimate that would create a step at its other approach.
    for k, z in proposals.items():
        for i in (k-1, k+1):
            if 0 <= i < len(path):
                other = proposals.get(i, path[i][2])
                ds = abs(path[k][3]-path[i][3])
                if other is not None and (ds <= 0 or abs(z-other) > .06*ds+.001):
                    return False
    for k, z in proposals.items():
        path[k][2], path[k][4] = z, "supported"
    if proposals and all(p[2] is not None for p in path):
        d["issues"].remove("Missing road elevation")
    return bool(proposals)
