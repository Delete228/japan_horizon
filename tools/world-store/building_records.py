# SPDX-License-Identifier: GPL-3.0-only
"""Survey matches to single-volume jh.building.v1 sites for the offline building kit."""

from collections import defaultdict
from math import atan2, ceil, cos, degrees, dist, floor, radians, sin
import re
from statistics import median

from carriageways import ground
from environment_checks import Index
from registry import contains
from sections import intersect, side


# Kit revision 1. Floors, nominal story height and bay width in meters, roof.
STYLES = {
    "tile_house": (2, 2.9, 1.8, "hip"), "siding_house": (2, 2.9, 1.8, "gable"),
    "compact_house": (3, 2.8, 1.5, "mono"), "farmhouse": (1, 3.2, 1.8, "hip"),
    "row_house": (2, 2.8, 1.8, "gable"), "timber_shop": (2, 3.0, 1.8, "gable"),
    "walkup": (3, 2.9, 2.4, "flat"), "gallery_block": (5, 2.9, 3.0, "flat"),
    "balcony_slab": (8, 3.0, 3.0, "flat"), "residential_tower": (20, 3.1, 3.0, "flat"),
    "shop_stack": (6, 3.3, 2.4, "flat"), "tile_office": (7, 3.5, 2.4, "flat"),
    "glass_office": (12, 3.8, 1.8, "flat"), "hotel_grid": (9, 3.1, 2.1, "flat"),
    "corner_store": (1, 4.0, 2.4, "flat"), "retail_box": (2, 4.5, 3.0, "flat"),
    "workshop": (1, 4.2, 3.0, "gable"), "warehouse": (1, 7.0, 6.0, "gable"),
    "factory": (1, 6.0, 5.0, "sawtooth"), "farm_shed": (1, 3.6, 3.0, "mono"),
    "school_bar": (3, 3.7, 3.0, "flat"), "civic_block": (3, 4.0, 3.0, "flat"),
    "temple_hall": (1, 4.5, 3.0, "irimoya"), "shrine_hall": (1, 3.6, 2.4, "gable"),
}
HALL = {"temple_hall", "shrine_hall"}
SPAN = {"warehouse", "workshop", "factory", "farm_shed"}
RISE = dict(flat=.4, gable=1.8, hip=1.8, mono=1, irimoya=2.4, sawtooth=1.2)
ROOFS = dict(facade_v1="flat gable hip mono", hall_v1="gable hip irimoya", span_v1="gable mono sawtooth")
USES = ("unknown mixed home apartments office retail food service lodging entertainment education health "
        "civic religious transport parking industrial storage agriculture vacant")
USAGE = {
    "401": "office", "402": "retail", "403": "lodging", "404": "mixed",
    "411": "home", "412": "apartments", "413": "mixed", "414": "mixed", "415": "mixed",
    "421": "civic", "441": "industrial", "451": "agriculture",
}
BUILDING = {key: use for use, values in {
    "home": "house detached bungalow terrace farmhouse", "apartments": "apartments dormitory",
    "industrial": "industrial factory workshop", "storage": "warehouse", "lodging": "hotel hostel",
    "retail": "retail supermarket kiosk", "office": "office", "food": "restaurant cafe",
    "health": "hospital clinic", "education": "school university kindergarten",
    "civic": "civic government public", "religious": "temple shrine church mosque religious",
    "transport": "train_station transportation", "parking": "garage garages parking",
    "agriculture": "farm_auxiliary barn cowshed stable", "vacant": "vacant",
}.items() for key in values.split()}
AMENITY = {key: use for use, values in {
    "food": "restaurant fast_food cafe bar pub food_court ice_cream",
    "health": "clinic doctors dentist hospital", "education": "school kindergarten university college",
    "entertainment": "cinema theatre nightclub casino karaoke_box", "service": "bank post_office",
    "religious": "place_of_worship", "retail": "pharmacy",
}.items() for key in values.split()}


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _fields(obj, required, optional=""):
    valid = set((required + " " + optional).split())
    _check(isinstance(obj, dict) and set(required.split()) <= obj.keys() <= valid and
           all(x is not None for x in obj.values()), "Missing, null or unknown field")


def _enum(value, options):
    values = options.split() if isinstance(options, str) else options
    _check(isinstance(value, str) and value in values, "Unsupported value in building record")
    return value


def _number(value, lo=0, hi=10000, integer=False):
    types = (int,) if integer else (int, float)
    _check(type(value) in types and lo <= value <= hi and round(value, 3) == value,
           "Invalid measurement or count")
    return value


def _choices(items, options):
    _check(isinstance(items, list), "Expected an array")
    for item in items:
        _enum(item, options)
    _check(len(items) == len(set(items)), "Duplicate choice")


def _id(value):
    _check(isinstance(value, str) and re.fullmatch("[a-z][a-z0-9_]{0,62}", value), "Invalid ID")


def _color(value):
    _check(isinstance(value, str) and re.fullmatch("#[0-9A-F]{6}", value), "Invalid color")


def _default(style):
    return "hall_v1" if style in HALL else "span_v1" if style in SPAN else "facade_v1"


def _validate_build(build, style, fallback=False):
    _check(isinstance(build, dict), "Expected build object")
    mode = _enum(build.get("mode"), "generator" if fallback else "generator fixed pool landmark")
    _fields(build, "mode id", dict(generator="params", fixed="fit", pool="fit on_empty", landmark="")[mode])
    name = build["id"]
    if mode != "generator":
        if mode == "landmark":
            _enum(name, "tokyo_skytree tokyo_tower kaminarimon tokyo_station_marunouchi harbor_observatory")
        elif mode == "pool":
            _enum(name, "temple_small temple_fifty")
            if "on_empty" in build:
                _validate_build(build["on_empty"], style, True)
        else:
            _enum(name, {f"temple_{i:02d}" for i in range(1, 51)})
        _enum(build.get("fit", "exact"), "exact inside")
        return None
    g = _default(style) if name == "default" else _enum(name, ROOFS)
    p = build.get("params", {})
    if g == "facade_v1":
        _fields(p, "", "margin_m bay_m entrance_bay")
        _number(p.get("margin_m", .3), 0, 2)
        _number(p.get("bay_m", 2), 1, 6)
        if p.get("entrance_bay", "center") != "center":
            _number(p["entrance_bay"], 0, 1000000, True)
    elif g == "hall_v1":
        _fields(p, "", "bays_x bays_d post_m eave_m platform_m column")
        _check(_number(p.get("bays_x", 5), 1, 11, True) % 2, "Hall needs an odd bay count")
        _number(p.get("bays_d", 3), 1, 9, True)
        _number(p.get("post_m", .3), .12, .8)
        _number(p.get("eave_m", 1.2), 0, 3)
        _number(p.get("platform_m", .45), 0, 1.5)
        _enum(p.get("column", "column_01"), "column_01 column_02")
    else:
        _fields(p, "", "spans door_spans door_m")
        n = _number(p.get("spans", 3), 1, 24, True)
        doors, size = p.get("door_spans", [0]), p.get("door_m", [2.4, 2.6])
        _check(isinstance(doors, list) and isinstance(size, list) and len(size) == 2, "Invalid doors")
        for i in doors:
            _number(i, 0, n-1, True)
        _check(len(set(doors)) == len(doors), "Duplicate loading door")
        for x in size:
            _number(x, 1, 8)
    return g


def _appearance(a, generator):
    families = "shop awning balcony sign" if generator == "facade_v1" else ""
    _fields(a, "", "wall roof_material wall_color accent window details " + families)
    for k in a:
        if k in ("wall", "roof_material"):
            _enum(a[k], "plaster tile siding brick slat clad ceramic sheet SOLID GLASS CONCRETE METAL WOOD ROOF")
        elif k in ("wall_color", "accent"):
            _color(a[k])
        elif k == "window":
            _enum(a[k], "window_01 window_02 window_03 window_04")
        elif k == "details":
            _choices(a[k], dict(facade_v1="stair_01 ac_01 tank_01 vent_01", hall_v1="",
                                span_v1="ac_01 vent_01")[generator])
        else:
            _enum(a[k], f"auto none {k}_01 {k}_02")


def _pairs(points):
    return zip(points, points[1:] + points[:1])


def _area(points):
    return sum(x*v-y*u for (x, y), (u, v) in _pairs(points))/2


def _on(a, b, p):
    return (side(a, b, p) == 0 and min(a[0], b[0]) <= p[0] <= max(a[0], b[0])
            and min(a[1], b[1]) <= p[1] <= max(a[1], b[1]))


def _ring(points):
    _check(isinstance(points, list) and 3 <= len(points) <= 96, "Unsupported footprint size")
    for point in points:
        _check(isinstance(point, list) and len(point) == 2, "Expected coordinate pair")
        for x in point:
            _number(x, -10000)
    mm = [(round(x*1000), round(y*1000)) for x, y in points]
    _check(len(set(mm)) == len(mm) and _area(mm) > 0, "Invalid footprint winding or duplicate vertex")
    for i, (a, b) in enumerate(_pairs(mm)):
        for j, (c, d) in enumerate(_pairs(mm)):
            if i != j:
                _check((c in (a, b) or not _on(a, b, c)) and not intersect(a, b, c, d),
                       "Self-intersecting footprint")


def _rect(ring):
    return len(ring) == 4 and all(abs((x-u)*(p-u)+(y-v)*(q-v)) < 1e-8
                                  for (x, y), (u, v), (p, q) in zip(ring[-1:]+ring, ring, ring[1:]+ring[:1]))


def _entry_fraction(length, p):
    """Match facade_v1 bay subdivision, including the left center of an even row."""
    margin = round(p.get("margin_m", .3)*1000)
    usable = floor(length*1000+.5) - 2*margin
    _check(usable >= 1000, "The entrance needs a one-meter bay")
    count = max(1, usable // round(p["bay_m"]*1000))
    index = p.get("entrance_bay", "center")
    index = (count-1)//2 if index == "center" else index
    _check(0 <= index < count, "Entrance bay out of range")
    width, extra = divmod(usable, count)
    return (margin + width*index + min(index, extra) + (width + (index < extra))/2)/(length*1000)


def validate(record):
    """Check the resolved single-part map dialect. Asset fit remains a builder operation."""
    _fields(record, "schema id grid anchor_m yaw_deg style district use era structure tags generation_key parts build",
            "appearance")
    _enum(record["schema"], "jh.building.v1")
    for k in ("id", "grid"):
        _id(record[k])
    key = record["generation_key"]
    _check(isinstance(key, str) and re.fullmatch("[a-z0-9_]{1,64}", key), "Invalid generation key")
    anchor = record["anchor_m"]
    _check(isinstance(anchor, list) and len(anchor) == 3, "Expected anchor triple")
    for x in anchor:
        _number(x, -1e9, 1e9)
    _number(record["yaw_deg"], 0, 359.999)
    style = _enum(record["style"], STYLES)
    _enum(record["district"], "electric old_town rural")
    _enum(record["use"], USES)
    _enum(record["era"], "unknown pre_1945 1945_1979 1980_1999 2000_2019 2020_plus")
    _enum(record["structure"], "unknown timber steel reinforced_concrete steel_concrete masonry other")
    _choices(record["tags"], "corner arcade party_wall vacant historic station_front roadside landmark")
    generator = _validate_build(record["build"], style)
    if "appearance" in record:
        _check(generator, "A complete model owns its appearance")
        _appearance(record["appearance"], generator)
    _check(isinstance(record["parts"], list) and len(record["parts"]) == 1, "Expected one survey volume")
    part = record["parts"][0]
    _fields(part, "id outer_m holes_m height_m floors roof rise_m faces occupancy", "base_m")
    _check(part["id"] == "main" and part["holes_m"] == [], "Expected a single exterior")
    ring = part["outer_m"]
    _ring(ring)
    _number(part.get("base_m", 0), -10000)
    n = _number(part["floors"], 1, 200, True)
    roof = _enum(part["roof"], ROOFS[generator] if generator else RISE)
    rise = _number(part["rise_m"], 0 if roof == "flat" else .001)
    usable = round(_number(part["height_m"], .001)*1000) - round(rise*1000)
    _check(usable >= 2000*n, "Insufficient measured height for the story count")
    _check(isinstance(part["faces"], list), "Expected named faces")
    ids, edges, front = set(), set(), None
    for face in part["faces"]:
        _fields(face, "id edge role clear_m")
        _id(face["id"])
        i = _number(face["edge"], 0, len(ring)-1, True)
        role = _enum(face["role"], "front side rear alley party")
        _number(face["clear_m"], 0, 0 if role == "party" else 10000)
        _check(face["id"] not in ids and i not in edges, "Duplicate face ID or edge")
        ids.add(face["id"])
        edges.add(i)
        if role == "front":
            _check(front is None, "Multiple fronts")
            front = i
    _check(isinstance(part["occupancy"], list) and len(part["occupancy"]) <= 128, "Invalid occupancy")
    levels = set()
    for item in part["occupancy"]:
        _fields(item, "from to use")
        start = _number(item["from"], 1, n, True)
        stop = _number(item["to"], start, n, True)
        _enum(item["use"], USES)
        occupied = set(range(start, stop+1))
        _check(not levels & occupied, "Overlapping occupancy")
        levels |= occupied
    if generator:
        facade = generator == "facade_v1"
        _check((facade and roof == "flat") or _rect(ring), "The roof needs a rectangle")
        _check(facade or (n == 1 and front is not None), "Specialist requires one story and a front")
        params = record["build"].get("params", {})
        bay = params.get("bay_m", STYLES[style][2] if facade else 3)
        _check(n*sum(1+dist(a, b)/bay for a, b in _pairs(ring)) <= 5000, "Exceeded kit bay budget")
        if not facade:
            width = dist(ring[front], ring[(front+1) % 4])
            if generator == "hall_v1":
                depth = dist(ring[(front+1) % 4], ring[(front+2) % 4])
                post, platform = params.get("post_m", .3), params.get("platform_m", .45)
                clear = {face["edge"]: face["clear_m"] for face in part["faces"]}
                _check(usable >= 2240 + round(platform*1000)
                       and width >= post+params.get("bays_x", 5)*(post+1.2)-1e-8
                       and depth > post*(1+params.get("bays_d", 3))
                       and min(clear.get(i, 0) for i in range(4)) >= params.get("eave_m", 1.2)
                       and clear[front] >= ceil(platform/.18)*.3-1e-8,
                       "Check hall columns, beam, roof and step clearance")
            elif params.get("door_spans", [0]):
                w, h = params.get("door_m", [2.4, 2.6])
                _check(width/params.get("spans", 3) >= w+.4-1e-8 and usable >= round(h*1000)+300,
                       "Loading doors exceed the available span")
        if facade and front is not None:
            _check(ceil(usable/n) >= 2100, "Insufficient door height")
            _entry_fraction(dist(ring[front], ring[(front+1) % len(ring)]), dict(params, bay_m=bay))
    else:
        _check(record["build"].get("fit") != "inside", "Inside fit requires a surveyed site envelope")


def _m(x):
    return (1 if x >= 0 else -1)*floor(abs(x)*1000+.5)/1000


def _outline(paths):
    """Keep surveyed concavity. Dissolve shared triangle edges only on exact matches."""
    edges = set()
    for path in paths:
        _check(4 <= len(path) <= 4096 and path[0] == path[-1], "Expected a closed exterior")
        ring = [(x, y) for x, y in path[:-1]]
        if _area(ring) < 0:
            ring = ring[:1] + ring[:0:-1]
        for a, b in _pairs(ring):
            _check(a != b and (a, b) not in edges, "Duplicate survey edge")
            if (b, a) in edges:
                edges.remove((b, a))
            else:
                edges.add((a, b))
    _check(3 <= len(edges) <= 96 and len(dict(edges)) == len(edges), "Complex or split footprint")
    links = dict(edges)
    first = paths[0][0] if len(paths) == 1 else min(links)
    points = [first]
    for _ in range(len(edges)):
        _check(points[-1] in links, "Open footprint")
        points.append(links.pop(points[-1]))
    _check(points[-1] == first, "Multiple exteriors or courtyard")
    return points[:-1]


def _transform(points, proxy):
    x, y = points[0]
    local = [[_m(u-x), _m(v-y)] for u, v in points]
    if len(local) == 4:
        # Recover rectangles only within rounding precision. Roof proxies may vary by 3 cm.
        yaw = _m(-degrees(atan2(local[1][1], local[1][0])) % 360) % 360
        a = radians(yaw)
        w, d = _m(dist(points[0], points[1])), _m(dist(points[0], points[3]))
        rect = [[0, 0], [w, 0], [w, d], [0, d]]
        delta = max(dist((x+r*cos(a)+z*sin(a), y-r*sin(a)+z*cos(a)), p)
                    for (r, z), p in zip(rect, points))
        if delta <= (.03 if proxy else .001):
            return rect, yaw
    return local, 0


def _bounds(points):
    x, y = zip(*points)
    return min(x), min(y), max(x), max(y)


def _overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _inside(point, polygon):
    return (contains(polygon+[polygon[0]], *point)
            and all(not _on(a, b, point) for a, b in _pairs(polygon)))


def _same_boundary(a, b, c, d):
    # Counterclockwise rings with collinear, co-directed edges overlap on the inside.
    if side(a, b, c) or side(a, b, d):
        return False
    axis = 0 if a[0] != b[0] else 1
    u, v, w, x = (p[axis] for p in (a, b, c, d))
    return (v-u)*(x-w) > 0 and max(min(u, v), min(w, x)) < min(max(u, v), max(w, x))


def _interior_overlap(ring, other):
    return (set(ring) == set(other) or any(_inside(p, other) for p in ring)
            or any(_inside(p, ring) for p in other)
            or any(intersect(a, b, c, d) or _same_boundary(a, b, c, d)
                   for a, b in _pairs(ring) for c, d in _pairs(other)))


def _footprints(features, xy):
    """Ground survey wins over ambiguous OSM alternatives and overlapping roof proxies."""
    index = Index()
    ordered = sorted((f["kind"] == "outline", f["world_id"], i) for i, f in enumerate(features)
                     if f["kind"] in ("building", "outline") and not f.get("alternatives"))
    for outline, _, i in ordered:
        f = features[i]
        try:
            ring = _outline([[xy(*p[:2]) for p in line] for line in f["paths"]])
            box = _bounds(ring)
            _check(box[2]-box[0] <= 10000 and box[3]-box[1] <= 10000, "Footprint outside local bounds")
        except ValueError as exc:
            yield i, [], str(exc)
            continue
        if outline and any(_overlap(box, bounds) and _interior_overlap(ring, other)
                           for other, bounds in index.near(ring)):
            continue
        index.add(ring, box)
        yield i, ring, None


def _nearest(p, a, b):
    x, y = a
    dx, dy = b[0]-x, b[1]-y
    t = min(1, max(0, ((p[0]-x)*dx+(p[1]-y)*dy)/(dx*dx+dy*dy)))
    return x+t*dx, y+t*dy


class _Fronts:
    """Search a bounded neighborhood, with no context from elevated or restricted streets."""

    def __init__(self, features, sites, xy):
        self.streets, self.blocks = Index(), Index()
        self.stations, self.edges = [], set()
        for index, ring, _ in sites:
            if ring:
                self.blocks.add(ring, index)
                self.edges.update(_pairs(ring))
        for index, f in enumerate(features):
            if f["kind"] == "station":
                self.stations.append(xy(*f["paths"][0][0][:2]))
            if f["kind"] == "water":
                for path in f["paths"]:
                    ring = [xy(*p[:2]) for p in path]
                    if len(ring) > 3:
                        self.blocks.add(ring, index)
                continue
            design = f.get("design", {})
            tags = f.get("attrs", {})
            if (f["kind"] != "street" or design.get("structure") != "ground" or
                    design.get("class") == "ramp" or tags.get("highway") == "motorway"
                    or tags.get("access") in ("no", "private") or tags.get("foot") == "no"):
                continue
            for path in f["paths"]:
                for a, b in zip(path, path[1:]):
                    start, end = xy(*a[:2]), xy(*b[:2])
                    if start == end:
                        continue
                    self.streets.add([start, end], (f["world_id"], index))

    def _blocked(self, index, edge, p, q):
        for ring, owner in self.blocks.near([p, q]):
            if owner != index and contains(ring+[ring[0]], *p):
                return True
            for k, (a, b) in enumerate(_pairs(ring)):
                if owner == index and k == edge:
                    continue
                if intersect(a, b, p, q) or _on(p, q, a) or _on(a, b, p):
                    return True
        return False

    def facing(self, index, ring, bay):
        candidates = []
        for edge, (a, b) in enumerate(_pairs(ring)):
            length = dist(a, b)
            if length < (1.61 if bay else 1.8):
                continue
            t = _entry_fraction(length, {"bay_m": bay}) if bay else .5
            p = tuple(x+t*(y-x) for x, y in zip(a, b))
            if (b, a) in self.edges:
                continue
            for (start, end), (key, owner) in self.streets.near([p], 32):
                q = _nearest(p, start, end)
                meters = dist(p, q)
                if not .5 < meters <= 32:
                    continue
                alignment = -side(a, b, q)/(length*meters)
                if alignment > .65:
                    score = meters/alignment + 6/max(1, length)
                    candidates.append((score, key, edge, owner, p, q))
        exposed = {}
        for _, _, edge, owner, p, q in sorted(candidates):
            if edge in exposed or self._blocked(index, edge, p, q):
                continue
            exposed[edge] = (owner, p, q)
            if len(exposed) == 3:
                break
        return exposed


def _activity(tags):
    if tags.get("shop") not in (None, "vacant", "no", "closed"):
        return "retail"
    return AMENITY.get(tags.get("amenity"))


def _style(tags, use, n, area, district):
    kind = tags.get("building")
    if kind in ("shrine", "temple"):
        return kind+"_hall"
    if use == "home":
        if kind == "terrace":
            return "row_house"
        if kind == "farmhouse":
            return "farmhouse"
        return "compact_house" if n >= 3 else "siding_house" if district == "rural" else "tile_house"
    if use == "apartments":
        return ("residential_tower" if n >= 15 else "balcony_slab" if n >= 7 else
                "gallery_block" if n >= 4 else "walkup")
    if use in ("mixed", "food", "retail", "service", "entertainment"):
        if n <= 2:
            if area >= 300:
                return "retail_box"
            return "corner_store" if n == 1 else "timber_shop"
        return "shop_stack"
    if use == "industrial":
        return "workshop" if kind == "workshop" or area < 200 else "factory"
    if use == "lodging":
        return "hotel_grid"
    if use == "education":
        return "school_bar"
    if use == "agriculture":
        return "farm_shed"
    if use == "storage":
        return "warehouse"
    if use in ("civic", "health", "transport", "religious", "parking") or tags.get("usage") == "422":
        return "civic_block"
    if use == "unknown" and n <= 3 and area < 150:
        return "siding_house" if district == "rural" else "compact_house"
    return "glass_office" if n >= 10 and area >= 200 else "tile_office"


def _occupancy(f, places, floors, evidence, issues):
    levels = defaultdict(set)
    for key in sorted(f.get("places", [])):
        place = places.get(key)
        if not place or place.get("within") != f["world_id"]:
            continue
        attrs = place["attrs"]
        use = _activity(attrs)
        if not use:
            continue
        for level in str(attrs.get("level", "")).split(";"):
            if re.fullmatch("[0-9]{1,3}", level):
                n = int(level)+1
                if n > floors:
                    issues.append("POI above roof")
                else:
                    levels[n].add(use)
                    evidence["parts.main.occupancy"].append(_trace(place, "derived", "medium"))
    return [{"from": n, "to": n, "use": next(iter(types)) if len(types) == 1 else "mixed"}
            for n, types in sorted(levels.items())]


def _trace(f, state, confidence, field=""):
    alternate = f.get("derived_from", {}).get(field)
    record = alternate or f.get("source_key", f["world_id"])
    source = ("building_rules_v1" if state in ("generated", "unknown") else
              alternate.split("/")[0] if alternate else f.get("source", "survey"))
    return dict(state=state, source=source, record=record, confidence=confidence)


def entrance(record):
    """Grid position of the first entry socket for a validated generated site."""
    build = record["build"]
    if build["mode"] != "generator":
        return None
    part = record["parts"][0]
    front = next((face["edge"] for face in part["faces"] if face["role"] == "front"), None)
    if front is None:
        return None
    ring = part["outer_m"]
    a, b = ring[front], ring[(front+1) % len(ring)]
    params = build.get("params", {})
    g = build["id"] if build["id"] != "default" else _default(record["style"])
    x, y, z = record["anchor_m"]
    if g == "hall_v1":
        t = .5
        z += params.get("platform_m", .45)
    elif g == "span_v1":
        doors = params.get("door_spans", [0])
        if not doors:
            return None
        t = (min(doors)+.5)/params.get("spans", 3)
    else:
        t = _entry_fraction(dist(a, b), {"bay_m": STYLES[record["style"]][2], **params})
    u, v = (r+t*(s-r) for r, s in zip(a, b))
    ang = radians(record["yaw_deg"])
    return [_m(x+u*cos(ang)+v*sin(ang)), _m(y-u*sin(ang)+v*cos(ang)), _m(z+part.get("base_m", 0))]


def _dimensions(f, attrs):
    height, floors = attrs.get("height_m"), attrs.get("floors")
    if f["kind"] == "outline":
        if re.fullmatch(r"\d{1,3}(\.\d+)?( m)?", attrs.get("height", "")):
            height = float(attrs["height"].split()[0]) or None
        if re.fullmatch(r"[1-9]\d{0,2}", attrs.get("building:levels", "")):
            floors = int(attrs["building:levels"])
    return _m(height) if height else None, floors


def _review(row, feature, review):
    """Check the typed overlay from review_tasks.patches before entering the geometry fallback."""
    _check(not feature.get("identity_review"), "Review requires a confirmed building identity")
    _fields(review, "", "floors height_m use style")
    _check(review, "Empty building review")
    for field, change in review.items():
        _fields(change, "value task revision")
        _check(isinstance(change["task"], str) and re.fullmatch("q_[0-9a-f]{24}", change["task"])
               and isinstance(change["revision"], str) and re.fullmatch("[0-9a-f]{64}", change["revision"]),
               "Invalid review reference")
        value = change["value"]
        if field == "floors":
            _number(value, 1, 200, True)
        elif field == "height_m":
            _number(value, .001)
        elif field == "style":
            _enum(value, STYLES)
        else:
            _check(_enum(value, USES) != "unknown", "Unresolved building use")
    row["review"] = {field: dict(change) for field, change in review.items()}


def _site(row, f, ring, grid, result, fronts, places, fields):
    i, evidence, issues = row["feature"], row["evidence"], row["issues"]
    attrs = f["attrs"]
    review = row.get("review", {})
    approved = {key: change["value"] for key, change in review.items()}
    if f.get("identity_review"):
        issues.append("Check changed identity")
    for field in sorted(f.get("conflicts", {}).keys() - approved.keys()):
        issues.append("Source disagreement on "+field)
    proxy = attrs.get("geometry") == "lod0RoofEdge"
    if proxy:
        issues.append("Roof proxy")
    local, yaw = _transform(ring, proxy)
    evidence["parts.main.outer_m"].append(_trace(f, "derived", "low" if proxy else "high"))
    z = attrs.get("z_min_m")
    if z is None:
        heights = [ground(result.get("terrain"), *p[:2]) for p in f["paths"][0][:-1]]
        usable = [h for h in heights if h is not None]
        _check(usable, "No terrain or surveyed base")
        z = median(usable)
        evidence["anchor_m"].append(dict(state="derived", source="gsi-dem", record=f["world_id"],
                                          confidence="medium"))
    else:
        evidence["anchor_m"].append(_trace(f, "reported", "high"))
    height, floors = _dimensions(f, attrs)
    height = approved.get("height_m", height)
    floors = approved.get("floors", floors)
    hint = floors or max(1, floor((height or 6)/3.3+.5))
    kind = attrs.get("building")
    code = attrs.get("usage")
    explicit = BUILDING.get(kind) or _activity(attrs)
    use = USAGE.get(code) or explicit or "unknown"
    if use == "unknown":
        evidence["use"].append(_trace(f, "unknown", "unknown"))
    else:
        evidence["use"].append(_trace(f, "derived", "medium", "usage" if code in USAGE else "building"))
    if "use" in approved:
        use = approved["use"]
    elif explicit and explicit != use and use != "mixed":
        issues.append("Conflicting building uses")
    if use == "religious" and kind not in ("temple", "shrine"):
        issues.append("Unresolved religious subtype")
    if kind in ("construction", "roof"):
        issues.append("Check temporary or open structure")
    rural = use == "agriculture" or any(dist(p, ring[0]) <= 80 for p in fields)
    district = "rural" if rural else "electric" if hint >= 5 or use in ("retail", "office", "mixed") else "old_town"
    style = _style(attrs, use, hint, abs(_area(local)), district)
    style = approved.get("style", style)
    default_n, story, bay, shape = STYLES[style]
    roof = attrs.get("roof:shape")
    roof = {"gabled": "gable", "hipped": "hip", "skillion": "mono"}.get(roof, roof)
    reported = roof in RISE
    roof = roof if reported else shape
    g = _default(style)
    facade = "facade_v1"
    viable = _rect(local)
    exposed = {}
    if (g != facade and viable and (floors or 1) == 1 and roof in ROOFS[g].split() and
            (not height or height >= RISE[roof]+3)):
        exposed = fronts.facing(i, ring, None)
        if exposed:
            front = next(iter(exposed))
            edge = dist(local[front], local[(front+1) % 4])
            depth = dist(local[(front+1) % 4], local[(front+2) % 4])
            if edge < 3 or depth < 2:
                exposed = {}
    if g != facade and not exposed:
        issues.append("Specialist requires a fitting rectangular single-story site with approach")
        g = facade
    if roof not in ROOFS[g].split() or (not viable and roof != "flat"):
        if reported:
            issues.append("Unsupported measured roof")
        roof, reported = "flat", False
    rise = RISE[roof]
    if height and height < rise+2.1*(floors or 1):
        if roof != "flat" and reported:
            issues.append("Roof conflicts with height")
        roof, reported = "flat", False
        rise = _m(max(0, min(.4, height-2.1*(floors or 1))))
    n = floors or (1 if g != facade else max(1, floor((height-rise)/story+.5)) if height else default_n)
    h = height or _m(n*story+rise)
    if g == "hall_v1":
        params = dict(bays_x=max(k for k in (1, 3, 5, 7, 9, 11) if k*1.5+.3 <= edge),
                      bays_d=min(9, max(1, int(depth/2))), eave_m=0, platform_m=0)
    elif g == "span_v1":
        params = dict(spans=1, door_spans=[0], door_m=[2.4, 2.6])
    else:
        params = dict(bay_m=bay, margin_m=.3, entrance_bay="center")
        exposed = fronts.facing(i, ring, bay) if h-rise >= n*2.1-1e-8 else {}
    faces, tags = [], []
    for edge, (owner, p, q) in exposed.items():
        role = "side" if faces else "front"
        faces.append(dict(id=f"side_{edge}" if faces else "front", role=role, edge=edge, clear_m=0))
        street = result["features"][owner]
        evidence[f"parts.main.faces.{faces[-1]['id']}"].append(_trace(street, "derived", "low"))
    if faces:
        owner, p, q = next(iter(exposed.values()))
        if dist(p, q) <= 12:
            tags.append("roadside")
        front = faces[0]["edge"]
        a, b = ring[front], ring[(front+1) % len(ring)]
        if any(owner != j and abs(side(a, b, ring[(edge+1) % len(ring)])-side(a, b, ring[edge]))
               > .5*dist(a, b)*dist(ring[edge], ring[(edge+1) % len(ring)])
               for edge, (j, _, _) in exposed.items()):
            tags.append("corner")
        if any(dist(s, p) <= 50 and side(a, b, s) < 0 for s in fronts.stations):
            tags.append("station_front")
    else:
        issues.append("No supported ground approach")
    if any((b, a) in fronts.edges for a, b in _pairs(ring)):
        tags.append("party_wall")
    if use == "vacant":
        tags.append("vacant")
    if attrs.get("historic") not in (None, "no"):
        tags.append("historic")
    if attrs.get("landmark") == "yes":
        tags.append("landmark")
    for field, present, name in (("height_m", height, "height_m"), ("floors", floors, "floors"),
                                 ("roof", reported, "roof:shape")):
        evidence["parts.main."+field].append(_trace(f, "reported" if present else "generated",
                                                     "high" if present else "low", name))
    for key in ("style", "district", "build", "tags", "parts.main.rise_m"):
        evidence[key].append(_trace(f, "generated", "low"))
    for key in ("era", "structure"):
        evidence[key].append(_trace(f, "unknown", "unknown"))
    for field, change in review.items():
        path = "parts.main."+field if field in ("floors", "height_m") else field
        evidence[path].append(dict(state="authored", source="review_queue", record=change["task"],
                                   confidence="unknown"))
    occupancy = _occupancy(f, places, n, evidence, issues)
    if not occupancy:
        evidence["parts.main.occupancy"].append(_trace(f, "unknown", "unknown"))
    part = dict(id="main", outer_m=local, holes_m=[], height_m=h, floors=n, roof=roof, rise_m=rise,
                faces=faces, occupancy=occupancy)
    record = dict(schema="jh.building.v1", id=f["world_id"], grid=grid["id"],
                  anchor_m=[_m(ring[0][0]), _m(ring[0][1]), _m(z)], yaw_deg=yaw,
                  style=style, district=district, use=use, era="unknown", structure="unknown",
                  tags=tags, generation_key="0", parts=[part], build=dict(mode="generator", id=g, params=params))
    validate(record)
    row["record"] = record
    if faces:
        entry = entrance(record)
        row["approach"] = dict(feature=owner, edge=faces[0]["edge"], entrance_m=entry, road_m=list(map(_m, q)),
                               distance_m=_m(dist(entry[:2], q)))


def build(result, grid, reviews=None):
    """Return sorted registry site candidates and per-field evidence without mutating sources."""
    if reviews is None:
        reviews = {}
    _check(isinstance(reviews, dict), "Expected building reviews keyed by site ID")
    features = result["features"]
    lon, lat = grid["origin_lon_lat"]
    mx, my = grid["meters_per_degree"]

    def xy(x, y):
        return (x-lon)*mx, (y-lat)*my

    sites = list(_footprints(features, xy))
    fronts = _Fronts(features, sites, xy)
    places = {f["world_id"]: f for f in features if f["kind"] == "place"}
    fields = [xy(*f["paths"][0][0][:2]) for f in features if f["kind"] == "field"]
    rows = []
    for i, ring, error in sites:
        row = dict(feature=i, record=None, evidence=defaultdict(list), issues=[], approach=None)
        owner = features[i]["world_id"]
        if owner in reviews:
            _review(row, features[i], reviews[owner])
        try:
            if error:
                raise ValueError(error)
            _site(row, features[i], ring, grid, result, fronts, places, fields)
        except ValueError as exc:
            row["issues"].append(str(exc))
        row["evidence"] = dict(row["evidence"])
        row["issues"] = list(dict.fromkeys(row["issues"]))
        rows.append(row)
    return rows
