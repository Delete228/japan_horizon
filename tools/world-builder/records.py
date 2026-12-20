"""Strict building input and local geometry. Lengths cross the mm boundary once."""

from __future__ import annotations

import json
import math
import re
from copy import deepcopy
from decimal import Decimal
from itertools import combinations

ROOFS = {"flat": 0.4, "mono": 1, "gable": 1.8, "hip": 1.8, "irimoya": 2.4, "sawtooth": 1.2}
USES = "unknown mixed home apartments office retail food service lodging entertainment education health civic religious transport parking industrial storage agriculture vacant"
REPEATS = "plaster tile siding brick slat clad ceramic sheet".split()
STARTER = "SOLID GLASS CONCRETE METAL WOOD ROOF".split()
SCENE_STARTER = ["ASPHALT", "GRAVEL", "GRASS", "BARK", "FOLIAGE", "SIDEWALK", "VENDING_ELECTRIC"]
DISTRICTS = "electric old_town rural".split()
LODS = ("near", "mid", "far")
EPS = 1e-8

STREET_CONTROLS = ("windows", "lights", "balconies", "signs", "neon")
# Percentages. Keep these shared by headless builds and the editor.
PROFILES = {
    name: dict(zip(STREET_CONTROLS, values))
    for name, *values in [
        ("akihabara", 80, 62, 32, 98, 87),
        ("kabukicho", 85, 57, 28, 95, 100),
        ("omoide", 90, 83, 70, 93, 48),
        ("nakano", 74, 55, 53, 91, 70),
        ("asakusa", 75, 41, 50, 82, 15),
        ("yanaka", 88, 12, 78, 42, 8),
        ("denenchofu", 60, 8, 30, 12, 0),
        ("danchi", 95, 18, 88, 20, 5),
        ("makuhari", 78, 24, 65, 52, 18),
        ("toyosu", 97, 44, 42, 18, 20),
        ("ginza", 48, 66, 20, 68, 53),
        ("marunouchi", 80, 63, 12, 21, 19),
        ("chiba", 64, 30, 45, 83, 46),
        ("monorail", 76, 22, 50, 62, 23),
        ("harbor", 62, 20, 10, 40, 13),
    ]
}


def require(ok, path, message):
    if not ok:
        raise ValueError(f"{path}: {message}")


def strict_json(data, *, metric_precision=True):
    def mapping(pairs):
        result = {}
        for key, val in pairs:
            require(key not in result, key, "duplicate field")
            result[key] = val
        return result

    def real(s):
        v = Decimal(s)
        require(
            v.is_finite()
            and (not metric_precision or v.as_tuple().exponent >= -3)
            and abs(v) <= 1e12,
            "number",
            "expected a finite number with at most three decimal places",
        )
        return float(v)

    try:
        return json.loads(data, object_pairs_hook=mapping, parse_float=real, parse_constant=real)
    except (RecursionError, OverflowError) as exc:
        raise ValueError("record: invalid JSON nesting or number") from exc


def closed(obj, path, required="", optional=""):
    require(isinstance(obj, dict), path, "expected an object")
    for key in required.split():
        require(key in obj, f"{path}.{key}", "missing field")
    valid = set((required + " " + optional).split())
    for key, val in obj.items():
        require(key in valid, f"{path}.{key}", "unknown field")
        require(val is not None, f"{path}.{key}", "omit optional fields instead of null")


def enum(value, names, path):
    names = names.split() if isinstance(names, str) else names
    require(isinstance(value, str) and value in names, path, "expected one of " + ", ".join(names))
    return value


def ident(value, path):
    require(
        isinstance(value, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,62}", value), path, "invalid ID"
    )
    return value


def key_value(value, path):
    require(
        isinstance(value, str) and re.fullmatch("[a-z0-9_]{1,64}", value),
        path,
        "invalid variation key",
    )
    return value


def color(value, path):
    require(
        isinstance(value, str) and re.fullmatch("#[0-9A-F]{6}", value), path, "expected #RRGGBB"
    )
    return value


def integer(v, path, low=0, high=1000000):
    require(type(v) is int and low <= v <= high, path, f"expected integer {low} to {high}")
    return v


def length(v, path, low=-10000, high=10000):
    require(
        type(v) in (int, float) and low <= v <= high and round(v, 3) == v,
        path,
        f"expected {low} to {high} with at most three decimal places",
    )
    return v


def vector(values, path, n=3, limit=10000):
    require(isinstance(values, list) and len(values) == n, path, f"expected {n} coordinates")
    for v in values:
        length(v, path, -limit, limit)
    return values


def sequence(values, path, low=0, high=128, distinct=False):
    require(
        isinstance(values, list) and low <= len(values) <= high,
        path,
        f"expected {low} to {high} entries",
    )
    if distinct:
        require(
            all(type(v) in (int, str) for v in values) and len(set(values)) == len(values),
            path,
            "expected distinct values",
        )
    return values


def edges(ring):
    return zip(ring, ring[1:] + ring[:1])


def turn(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def on(a, b, p):
    return abs(turn(a, b, p)) < EPS and all(
        min(x, y) - EPS <= z <= max(x, y) + EPS for x, y, z in zip(a, b, p)
    )


def touches(a, b, c, d):
    return any((on(a, b, c), on(a, b, d), on(c, d, a), on(c, d, b))) or (
        turn(a, b, c) * turn(a, b, d) < 0 and turn(c, d, a) * turn(c, d, b) < 0
    )


def contains(ring, point):
    x, y = point
    inside = False
    for a, b in edges(ring):
        if on(a, b, point):
            return 0
        if (a[1] > y) != (b[1] > y) and x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
            inside = not inside
    return 1 if inside else -1


def rings(part):
    return [part["outer_m"], *part.get("holes_m", [])]


def outline(obj, path, limit=10000):
    sequence(obj.setdefault("holes_m", []), path + ".holes_m", 0, 16)
    prior = []
    for h, ring in enumerate(rings(obj)):
        key = path + (".outer_m" if h == 0 else f".holes_m[{h - 1}]")
        sequence(ring, key, 3, 96)
        for p in ring:
            vector(p, key, 2, limit)
        require(len({tuple(p) for p in ring}) == len(ring), key, "repeated vertex or closing point")
        # The exact input lattice avoids classifying tiny edges as degenerate.
        millimeters = [(round(x * 1000), round(y * 1000)) for x, y in ring]
        area = sum(x * v - y * u for (x, y), (u, v) in edges(millimeters))
        require(
            area < 0 if h else area > 0,
            key,
            "expected a clockwise hole" if h else "expected a counterclockwise outline",
        )
        for i, (a, b) in enumerate(edges(millimeters)):
            require(
                not on(a, b, millimeters[i - 1]) and not on(millimeters[i - 1], a, b),
                key,
                "overlapping edges",
            )
            for j in range(i + 2, len(ring) - (1 if i == 0 else 0)):
                require(
                    not touches(a, b, millimeters[j], millimeters[(j + 1) % len(ring)]),
                    key,
                    "self-intersection",
                )
        for j, other in enumerate(prior):
            require(
                contains(other, ring[0]) == (1 if j == 0 else -1)
                and (j == 0 or contains(ring, other[0]) == -1)
                and not any(touches(a, b, c, d) for a, b in edges(ring) for c, d in edges(other)),
                key,
                "hole outside outline, touching or overlapping another ring",
            )
        prior.append(ring)


def rectangular(p):
    r = p["outer_m"]
    return (
        not p.get("holes_m")
        and len(r) == 4
        and all(
            abs(sum((x - y) * (z - y) for x, y, z in zip(r[i - 1], r[i], r[(i + 1) % 4]))) < EPS
            for i in range(4)
        )
    )


def _intervals(outline_edges, y):
    xs = sorted(
        a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1])
        for a, b in outline_edges
        if (a[1] > y) != (b[1] > y)
    )
    return list(zip(xs[::2], xs[1::2]))


def planar(a, b, *, inside=False):
    """Sweep open strips between vertex and intersection heights.

    A touches B at a shared edge legally. With inside=True, every strip of A
    must lie in B, including across concave edges and surrounding holes.
    """
    first = [e for r in rings(a) for e in edges(r)]
    second = [e for r in rings(b) for e in edges(r)]
    levels = {p[1] for p, _ in first + second}
    for u, v in first:
        for s, t in second:
            p, q = turn(s, t, u), turn(s, t, v)
            if p * q < 0 and turn(u, v, s) * turn(u, v, t) < 0:
                levels.add(u[1] + (v[1] - u[1]) * p / (p - q))
    yy = sorted(levels)
    for lo, hi in zip(yy, yy[1:]):
        if hi - lo <= EPS:
            continue
        y = (hi + lo) * 0.5
        spans = _intervals(second, y)
        for l, r in _intervals(first, y):
            if inside:
                if not any(l >= s - EPS and r <= t + EPS for s, t in spans):
                    return False
            elif any(min(r, t) - max(l, s) > EPS for s, t in spans):
                return True
    return inside


def no_overlap(parts):
    for p, q in combinations(parts, 2):
        if (
            min(p["base_m"] + p["height_m"], q["base_m"] + q["height_m"])
            > max(p["base_m"], q["base_m"]) + EPS
        ):
            require(not planar(p, q), "parts", f"volumes {p['id']} and {q['id']} overlap")


def fields(record, kit):
    r = deepcopy(record)
    closed(
        r,
        "record",
        "schema id grid anchor_m yaw_deg style use parts build",
        "district era structure tags generation_key site appearance",
    )
    enum(r["schema"], ["jh.building.v1"], "schema")
    for key in ("id", "grid"):
        ident(r[key], key)
    vector(r["anchor_m"], "anchor_m", 3, 1e9)
    length(r["yaw_deg"], "yaw_deg", 0, 359.999)
    enum(r["style"], kit.styles, "style")
    enum(r["use"], USES, "use")
    enum(r.setdefault("district", kit.styles[r["style"]]["district"]), DISTRICTS, "district")
    enum(
        r.setdefault("era", "unknown"),
        "unknown pre_1945 1945_1979 1980_1999 2000_2019 2020_plus",
        "era",
    )
    enum(
        r.setdefault("structure", "unknown"),
        "unknown timber steel reinforced_concrete steel_concrete masonry other",
        "structure",
    )
    for flag in sequence(r.setdefault("tags", []), "tags", distinct=True):
        enum(
            flag, "corner arcade party_wall vacant historic station_front roadside landmark", "tags"
        )
    key_value(r.setdefault("generation_key", "0"), "generation_key")
    if "site" in r:
        closed(r["site"], "site", "outer_m", "holes_m")
        outline(r["site"], "site")
    seen = set()
    for i, p in enumerate(sequence(r["parts"], "parts", 1, 24)):
        key = f"parts[{i}]"
        closed(
            p,
            key,
            "id outer_m",
            "holes_m base_m height_m floors below_ground floor_heights_m roof rise_m faces occupancy",
        )
        ident(p["id"], key + ".id")
        key = "parts." + p["id"]
        require(p["id"] not in seen, key, "duplicate part ID")
        seen.add(p["id"])
        outline(p, key)
        if "site" in r:
            require(planar(p, r["site"], inside=True), key, "foundation outside site")
        length(p.setdefault("base_m", 0), key + ".base_m")
        integer(p.setdefault("below_ground", 0), key + ".below_ground")
        if "roof" in p:
            enum(p["roof"], ROOFS, key + ".roof")
        if "rise_m" in p:
            length(p["rise_m"], key + ".rise_m", 0)
        if "height_m" in p:
            length(p["height_m"], key + ".height_m", 0.001)
        if "floor_heights_m" in p:
            heights = sequence(p["floor_heights_m"], key + ".floor_heights_m", 1, 200)
            for v in heights:
                length(v, key + ".floor_heights_m", 2)
            require(
                p.setdefault("floors", len(heights)) == len(heights),
                key + ".floors",
                "count differs from floor heights",
            )
        if "floors" in p:
            integer(p["floors"], key + ".floors", 1, 200)
        ids, used = set(), set()
        for f in sequence(p.setdefault("faces", []), key + ".faces"):
            closed(f, key + ".faces", "id edge role", "clear_m")
            ident(f["id"], key + ".faces.id")
            integer(f["edge"], key + ".faces.edge", 0, len(p["outer_m"]) - 1)
            enum(f["role"], "front side alley rear party", key + ".faces.role")
            length(f.setdefault("clear_m", 0), key + ".faces.clear_m", 0)
            require(
                f["id"] not in ids and f["edge"] not in used,
                key + ".faces",
                "duplicate face ID or edge",
            )
            require(
                f["role"] != "party" or f["clear_m"] == 0,
                key + ".faces",
                "a party wall must have zero allowance",
            )
            ids.add(f["id"])
            used.add(f["edge"])
        require(
            sum(f["role"] == "front" for f in p["faces"]) <= 1,
            key + ".faces",
            "more than one front",
        )
        sequence(p.setdefault("occupancy", []), key + ".occupancy")
    require(isinstance(r.get("appearance", {}), dict), "appearance", "expected an object")
    validate_build(r["build"], kit)
    if "on_empty" in r["build"]:
        generator_params(r["build"]["on_empty"], kit.styles[r["style"]], kit)
    if r["build"]["mode"] != "generator":
        require(
            "appearance" not in r,
            "appearance",
            "only generated buildings accept appearance overrides",
        )
    return r


def validate_build(b, kit, level=0):
    require(isinstance(b, dict), "build", "expected an object")
    mode = enum(
        b.get("mode"),
        ["generator"] if level else ["generator", "pool", "fixed", "landmark"],
        "build.mode",
    )
    closed(
        b,
        "build",
        "mode id",
        dict(generator="params", fixed="fit", pool="fit on_empty", landmark="")[mode],
    )
    ident(b["id"], "build.id")
    if mode == "generator":
        enum(b["id"], [*kit.building_generators, "default"], "build.id")
        require(isinstance(b.setdefault("params", {}), dict), "build.params", "expected object")
    else:
        enum(
            b["id"],
            kit.catalog[dict(fixed="models", landmark="landmarks", pool="pools")[mode]],
            "build.id",
        )
        if mode != "landmark":
            enum(b.setdefault("fit", "exact"), "inside exact", "build.fit")
        if "on_empty" in b:
            validate_build(b["on_empty"], kit, 1)


def occupants(r):
    accents = {}
    for p in r["parts"]:
        used = set()
        key = f"parts.{p['id']}.occupancy"
        for o in p["occupancy"]:
            closed(o, key, "from to use", "tenant accent")
            enum(o["use"], USES, key + ".use")
            integer(o["from"], key + ".from", 1, p.get("floors", 0))
            integer(o["to"], key + ".to", o["from"], p.get("floors", 0))
            extent = set(range(o["from"], o["to"] + 1))
            require(not (used & extent), key, "overlapping tenants")
            used |= extent
            if "tenant" in o:
                ident(o["tenant"], key + ".tenant")
            if "accent" in o:
                color(o["accent"], key + ".accent")
                if "tenant" in o:
                    require(
                        accents.setdefault(o["tenant"], o["accent"]) == o["accent"],
                        key,
                        "conflicting tenant colors",
                    )
    return accents


def generator_params(build, style, kit):
    if build["id"] == "default":
        build["id"] = style["generator"]
    g = build["id"]
    pkey = "build.params"
    cfg = build.setdefault("params", {})
    if g == "facade_v1":
        closed(cfg, pkey, "", "bay_m margin_m entrance_bay")
        length(cfg.setdefault("bay_m", style["bay_m"]), pkey + ".bay_m", 1, 6)
        length(cfg.setdefault("margin_m", 0.3), pkey + ".margin_m", 0, 2)
        if cfg.setdefault("entrance_bay", "center") != "center":
            integer(cfg["entrance_bay"], pkey + ".entrance_bay")
    elif g == "arch_passage_v1":
        closed(cfg, pkey, "spring_m")
        length(cfg["spring_m"], pkey + ".spring_m", 0.001)
    elif g == "hall_v1":
        closed(cfg, pkey, "", "bays_x bays_d post_m eave_m platform_m column")
        require(
            integer(cfg.setdefault("bays_x", 5), pkey + ".bays_x", 1, 11) % 2 == 1,
            pkey + ".bays_x",
            "expected odd count",
        )
        integer(cfg.setdefault("bays_d", 3), pkey + ".bays_d", 1, 9)
        length(cfg.setdefault("post_m", 0.3), pkey + ".post_m", 0.12, 0.8)
        length(cfg.setdefault("eave_m", 1.2), pkey + ".eave_m", 0, 3)
        length(cfg.setdefault("platform_m", 0.45), pkey + ".platform_m", 0, 1.5)
        enum(cfg.setdefault("column", "column_01"), "column_01 column_02", pkey + ".column")
        enum(cfg["column"], kit.modules, pkey + ".column")
    elif g == "span_v1":
        closed(cfg, pkey, "", "spans door_spans door_m")
        n = integer(cfg.setdefault("spans", 3), pkey + ".spans", 1, 24)
        for i in sequence(cfg.setdefault("door_spans", [0]), pkey + ".door_spans", distinct=True):
            integer(i, pkey + ".door_spans", 0, n - 1)
        for v in sequence(cfg.setdefault("door_m", [2.4, 2.6]), pkey + ".door_m", 2, 2):
            length(v, pkey + ".door_m", 1, 8)
    else:
        raise ValueError("build.id: unimplemented generator")
    return g, cfg


def resolve_generator(r, style, kit):
    g, cfg = generator_params(r["build"], style, kit)
    specialist = g in ("hall_v1", "span_v1")
    a = r.setdefault("appearance", {})
    closed(
        a,
        "appearance",
        "",
        "wall roof_material wall_color accent window details streetscape"
        + ("" if specialist else " shop awning balcony sign"),
    )
    if "streetscape" in a:
        settings = a["streetscape"]
        path = "appearance.streetscape"
        closed(settings, path, "profile", " ".join(STREET_CONTROLS))
        profile = enum(settings["profile"], PROFILES, path + ".profile")
        for name, default in PROFILES[profile].items():
            integer(settings.setdefault(name, default), path + "." + name, 0, 100)
    a.setdefault("wall", style["wall"])
    for k in ["wall", "roof_material"]:
        if k in a:
            enum(
                a[k], [key for key in REPEATS + STARTER if key in kit.materials], "appearance." + k
            )
    for k in ["wall_color", "accent"]:
        if k in a:
            color(a[k], "appearance." + k)
    for family in ["window"] if specialist else ["window", "shop", "awning", "balcony", "sign"]:
        candidates = [m for m in kit.modules if m.rsplit("_", 1)[0] == family]
        if family != "window":
            candidates += ["auto", "none"]
        enum(
            a.setdefault(family, style["window"] if family == "window" else "auto"),
            candidates,
            "appearance." + family,
        )
    for k in sequence(a.setdefault("details", []), "appearance.details", distinct=True):
        enum(k, "stair_01 ac_01 tank_01 vent_01", "appearance.details")
        require(
            k in kit.modules and k.rsplit("_", 1)[0] in kit.generators[g]["slots"],
            "appearance.details",
            "unsupported module for this generator",
        )
    require(not specialist or len(r["parts"]) == 1, "parts", "expected a single rectangular part")
    complexity = 0
    for p in r["parts"]:
        key = "parts." + p["id"]
        roof = enum(p.setdefault("roof", style["roof"]), kit.generators[g]["roofs"], key + ".roof")
        require(
            (g == "facade_v1" and roof == "flat") or rectangular(p),
            key + ".outer_m",
            "this roof or generator requires a rectangle without holes",
        )
        if specialist:
            require(
                any(f["role"] == "front" for f in p["faces"]), key + ".faces", "a front is required"
            )
        rise = round(p.setdefault("rise_m", ROOFS[roof]) * 1000)
        require(roof == "flat" or rise > 0, key + ".rise_m", "pitched roofs need positive rise")
        if "floor_heights_m" in p:
            total = sum(round(v * 1000) for v in p["floor_heights_m"]) + rise
            require(
                round(p.setdefault("height_m", total / 1000) * 1000) == total,
                key + ".height_m",
                "conflicting floor heights",
            )
        else:
            step = round(style["floor_m"] * 1000)
            if "floors" not in p:
                fallback = style["floors"]
                if "height_m" in p:
                    fallback = max(
                        1, (2 * (round(p["height_m"] * 1000) - rise) + step) // (2 * step)
                    )
                p["floors"] = 1 if specialist else fallback
            n = integer(p["floors"], key + ".floors", 1, 200)
            height = round(p.setdefault("height_m", (step * n + rise) / 1000) * 1000)
            floor, extra = divmod(height - rise, n)
            require(floor >= 2000, key + ".height_m", "allow at least 2 m per floor below the roof")
            p["floor_heights_m"] = [(floor + (i < extra)) / 1000 for i in range(n)]
        require(
            not specialist or p["floors"] == 1, key + ".floors", "a specialist requires one story"
        )
        complexity += (
            sum(1 + math.dist(x, y) / cfg.get("bay_m", 3) for x, y in edges(p["outer_m"]))
            * p["floors"]
        )
    require(complexity <= 5000, "parts", "too many facade bays for the local builder")
    no_overlap(r["parts"])
    if g == "arch_passage_v1":
        from generators.arch_passage_v1 import resolve

        return dict(cfg, opening=resolve(r["parts"], cfg["spring_m"]))
    return cfg
