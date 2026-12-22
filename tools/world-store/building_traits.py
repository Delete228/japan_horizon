# SPDX-License-Identifier: GPL-3.0-only
"""Generate art direction separately from the survey and the v1 kit's closed input."""
from hashlib import sha256
import json
import math
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
CATALOG = json.loads((HERE / "building_traits.json").read_text(encoding="utf-8"))
FIELDS = CATALOG["fields"]
# Only the v1 kit's existing appearance slots cross this boundary.
BRIDGE = {"wall": "facade.wall", "accent": "facade.accent", "wall_color": "facade.wall_color",
          "window": "windows.module", "roof_material": "roof.material"}
PRESETS = {
    "tile_house": ("plaster", 1), "siding_house": ("siding", 1), "compact_house": ("siding", 1),
    "farmhouse": ("slat", 4), "row_house": ("plaster", 4), "timber_shop": ("slat", 4),
    "walkup": ("plaster", 1), "gallery_block": ("CONCRETE", 1), "balcony_slab": ("tile", 1),
    "residential_tower": ("tile", 2), "shop_stack": ("tile", 2), "tile_office": ("tile", 2),
    "glass_office": ("GLASS", 3), "hotel_grid": ("brick", 2), "corner_store": ("plaster", 3),
    "retail_box": ("clad", 3), "workshop": ("sheet", 2), "warehouse": ("clad", 2),
    "factory": ("sheet", 2), "farm_shed": ("sheet", 1), "school_bar": ("CONCRETE", 2),
    "civic_block": ("brick", 2), "temple_hall": ("slat", 4), "shrine_hall": ("slat", 4),
}
USES = ("unknown mixed home apartments office retail food service lodging entertainment education "
        "health civic religious transport parking industrial storage agriculture vacant").split()
TAGS = "corner arcade party_wall vacant historic station_front roadside landmark".split()


def palette(name):
    # The viewer also supports Python 3.9. Read only two one-line arrays of hex strings.
    path = HERE.parents[1] / "art" / "styles" / (name + ".toml")
    lines = path.read_text(encoding="utf-8")
    return {key: json.loads(re.search(r"^" + key + r"\s*=\s*(\[.*?\])", lines, re.M)[1])
            for key in ("walls", "accents")}


PALETTES = {name: palette(name) for name in ("electric", "old_town", "rural")}


def validate(values, complete=False):
    if not isinstance(values, dict) or (complete and values.keys() != FIELDS.keys()):
        raise ValueError("Expected a trait map with the catalog fields")
    for key, value in values.items():
        field = FIELDS.get(key, {})
        kind = field.get("type")
        if kind == "enum":
            ok = value in field["values"]
        elif kind == "rgb":
            ok = isinstance(value, str) and re.fullmatch("#[0-9A-F]{6}", value)
        elif kind == "boolean":
            ok = type(value) is bool
        elif kind in ("integer", "number"):
            ok = (type(value) is int or (kind == "number" and type(value) is float)) and (
                field["min"] <= value <= field["max"])
        else:
            ok = False
        if not ok:
            raise ValueError("Unknown trait or invalid value for " + key)


def identifier(value):
    return isinstance(value, str) and re.fullmatch("[a-z][a-z0-9_]{0,62}", value)


def profiles(rows):
    """Only approved, scoped profiles compete. Stable priority, then ASCII ID."""
    if not isinstance(rows, list):
        raise ValueError("Expected a list of profiles")
    ids, approved = set(), []
    options = dict(style=PRESETS, district=PALETTES, use=USES, ground_use=USES, tag=TAGS)
    for p in rows:
        if (not isinstance(p, dict) or set(p) != {"id", "approved", "priority", "references", "match", "values"}
                or not identifier(p["id"]) or p["id"] in ids or type(p["priority"]) is not int
                or type(p["approved"]) is not bool or not isinstance(p["references"], list)
                or not all(identifier(ref) for ref in p["references"])
                or (p["approved"] and not p["references"]) or not isinstance(p["match"], dict)
                or not p["match"]):
            raise ValueError("Invalid, unscoped or duplicate building profile")
        for key, values in p["match"].items():
            if key == "bbox":
                if (not isinstance(values, list) or len(values) != 4
                        or not all(type(n) in (float, int) for n in values)
                        or not (-180 <= values[0] < values[2] <= 180 and -90 <= values[1] < values[3] <= 90)):
                    raise ValueError("Invalid profile bounds")
            elif (key not in options or not isinstance(values, list) or not values
                  or not all(isinstance(item, str) and item in options[key] for item in values)):
                raise ValueError("Invalid profile condition " + key)
        validate(p["values"])
        ids.add(p["id"])
        if p["approved"]:
            approved.append(p)
    return sorted(approved, key=lambda p: (-p["priority"], p["id"]))


def matches(conditions, record, ground, grid):
    for key, values in conditions.items():
        if key == "bbox":
            x, y, _ = record["anchor_m"]
            lon, lat = grid["origin_lon_lat"]
            mx, my = grid["meters_per_degree"]
            w, s, e, n = values
            if not (w <= lon + x / mx < e and s <= lat + y / my < n):
                return False
        elif key == "tag":
            if not set(values).intersection(record.get("tags", [])):
                return False
        elif (ground if key == "ground_use" else record[key]) not in values:
            return False
    return True


def choice(world_key, record, purpose, candidates):
    prefix = "|".join((record["schema"], world_key, record["id"], record["generation_key"], purpose, ""))
    return max(sorted(candidates), key=lambda key: sha256((prefix + key).encode("ascii")).digest())


def occupancy(part, floor, use):
    return next((o["use"] for o in part["occupancy"] if o["from"] <= floor <= o["to"]),
                "unknown" if use == "mixed" else use)


def generate(record, grid, approved, patch=None):
    """Return a complete companion. Apply only compatible finishes to the kit input."""
    part = record["parts"][0]
    style, use, district = record["style"], record["use"], record["district"]
    ground = occupancy(part, 1, use)
    top = occupancy(part, part["floors"], use)
    front = next((face for face in part["faces"] if face["role"] == "front"), None)
    ring = part["outer_m"]
    width = None
    if front:
        edge = front["edge"]
        width = round(math.dist(ring[edge], ring[(edge + 1) % len(ring)]), 3)
    profile = next((p for p in approved if matches(p["match"], record, ground, grid)), None)

    def pick(key, *options):
        return choice(grid["world_key"], record, "traits/" + key, options)

    def color(name):
        colors = {name + "_" + str(i): v for i, v in enumerate(PALETTES[district][name + "s"])}
        return colors[choice(grid["world_key"], record, "wall_color" if name == "wall" else name, colors)]

    wall, window = PRESETS[style]
    roof = part["roof"]
    flat = roof == "flat"
    small = part["floors"] <= 3
    shop = ground in ("retail", "food", "service", "entertainment")
    urban = district == "electric"
    hall = style in ("shrine_hall", "temple_hall")
    timber = wall == "slat" or hall
    shed = style in ("workshop", "factory", "warehouse", "farm_shed")
    glazed = style == "glass_office"
    housing = top in ("home", "apartments") or style in ("walkup", "gallery_block", "balcony_slab",
                                                        "residential_tower")
    balcony = housing and part["floors"] > 1
    retail = shop and bool(front)
    dense = retail and urban and not small
    aged = record.get("era") in ("pre_1945", "1945_1979")
    values = {}

    def group(name, **fields):
        values.update({name + "." + key: v for key, v in fields.items()})

    group("facade", wall=wall, wall_color=color("wall"), accent=color("accent"),
          articulation="lattice" if timber else "curtain_wall" if glazed else "bands" if balcony
          else "panels" if shed else pick("articulation", "plain", "panels", "pilasters"),
          joint_pitch_m=0.15 if timber else 1.8 if glazed else 0.6, base_finish="stone" if hall else
          "metal" if shed else "tile" if urban else "render", weathering=0.65 if aged else 0.2,
          soot=0.35 if shed else 0.1, stains=0.32 if aged else 0.08,
          corner="wrapped" if "corner" in record["tags"] else "plain",
          vertical_fins="wood" if timber else "metal" if glazed else "none", band_depth_m=0.12 if flat else 0)
    group("windows", module="window_%02d" % window, layout="grid" if glazed else "lattice" if timber
          else "strip" if shed else "ribbon" if style == "school_bar" else "punched",
          width_ratio=0.94 if glazed else 0.48 if shed else 0.69,
          height_ratio=0.89 if glazed else 0.32 if shed else 0.57, sill_m=0.15 if glazed else 0.85,
          frame="wood" if timber else pick("frames", "dark", "silver", "bronze"),
          tint=pick("tint", "blue", "smoke", "green") if urban else "clear",
          mullions=4 if timber else 2 if glazed else 1, privacy="curtains" if housing else "none",
          lit_ratio=0.5 if urban else 0.22, recess_m=0.04 if glazed else 0.11)
    group("entry", type="unknown" if not front else "porch" if hall else "shutter" if shed else
          "sliding" if retail else "lobby" if not small else "inset", width_m=2.4 if shed else
          1.8 if retail else 1.1, depth_m=0.4 if front else 0, canopy="tile" if hall else
          "glass" if glazed else "none", canopy_depth_m=1.1 if hall or glazed else 0,
          steps=3 if hall else 0, visibility="unknown")
    group("storefront", type="none" if not retail else "restaurant" if ground == "food" else
          "convenience" if style == "corner_store" else "display", glazing_ratio=0.74 if retail else 0,
          awning="none" if not retail else "tile" if timber else pick("awning", "fabric", "metal"),
          awning_depth_m=0.65 if retail else 0, awning_pattern="striped" if retail and not urban else "plain",
          shutters="slatted" if retail else "none", display_density=0.85 if dense else 0.4 if retail else 0,
          base_panel_m=0.3 if retail else 0, lanterns=2 if retail and timber else 0,
          curtain="split" if retail and ground == "food" and timber else "none")
    group("signs", format="both" if dense else "fascia" if retail else "none",
          density=0.9 if dense else 0.45 if retail else 0, illumination="box" if retail else "none",
          orientation="mixed" if dense else "horizontal", roof_board=False,
          fascia_height_m=0.56 if retail else 0, blade_width_m=0.78 if dense else 0,
          panel_count=min(12, part["floors"]) if dense else 1 if retail else 0,
          lettering="abstract" if retail else "none", poster_ratio=0.4 if dense else 0)
    group("balcony", type="none" if not balcony else "gallery" if style == "gallery_block" else
          "individual" if small else "continuous", depth_m=0.9 if balcony else 0,
          rail="glass" if urban else "steel", rail_height_m=1.1, divider="screen" if balcony else "none",
          occupancy=0.24 if balcony else 0, laundry=balcony and not urban)
    group("roof", material="ROOF" if flat else "sheet" if roof in ("mono", "sawtooth") else "ceramic",
          color=pick("roof", "#959B9B", "#A5ACAA", "#B2B1A6") if flat else
          pick("pitch", "#535964", "#664F45", "#4D666D"), eave_m=0 if flat else 1.2 if hall else 0.45,
          ridge="ornate" if hall else "plain" if flat else "capped", parapet_m=part["rise_m"] if flat else 0,
          gutter="box" if flat else "half_round", fence="rails" if flat and not small else "none",
          plant_room=flat and not small, equipment_density=0.5 if flat else 0.0, solar_ratio=0)
    group("services", ac_per_floor=0 if hall or shed else 1,
          ac_position="none" if hall or shed else "balcony" if balcony else "roof" if flat else "rear",
          drainpipe_spacing_m=8, fire_escape="switchback" if style == "gallery_block" else "none",
          cable_density=0.4 if small else 0.1, tank="box" if flat and part["floors"] > 7 else "none",
          vent_count=2 if flat else 0, antenna="mast" if housing else "none", service_door=shed)
    group("lighting", kelvin=4100 if urban else 3000, entry="pendant" if timber else "wall" if front else "none",
          wash="columns" if hall else "none", night_brightness=0.85 if dense else 0.35)
    group("frontage", planters=2 if housing and small else 0, screen="lattice" if timber else "none",
          bike_rack=style == "gallery_block", forecourt="loading" if shed else "unknown", paving="unknown")
    if profile:
        values.update(profile["values"])
    if patch:
        values.update(patch)
    validate(values, complete=True)
    if record["build"]["mode"] == "generator":
        record["appearance"] = {key: values[path] for key, path in BRIDGE.items()}
        # In Studio an explicit window is mandatory even on a wall without a fitting bay.
        if record["appearance"]["window"] == "window_%02d" % window:
            del record["appearance"]["window"]
    return dict(schema=CATALOG["schema"], id=record["id"], profile=profile["id"] if profile else None,
                references=profile["references"] if profile else [], values=values,
                context=dict(front_m=width, ground_use=ground, top_use=top),
                origins=dict(default="generated", profile=sorted(profile["values"]) if profile else [],
                             authored=sorted(patch or {})))
