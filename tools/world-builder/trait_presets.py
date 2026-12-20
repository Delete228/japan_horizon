"""Offline authoring for Studio and the synthetic street studies only.

Incoming map values bypass this module. Study IDs follow the immutable A–E
plates of the local photo index. No image assets are opened here.
SPDX-License-Identifier: GPL-3.0-only
"""

from records import enum
from traits import SCHEMA, SLOTS

# Keep each study's plate number independent of presentation or sort order.
STUDIES = {
    "akihabara": (
        1,
        {
            "facade.articulation": "panels",
            "facade.corner": "highlighted",
            "windows.layout": "ribbon",
            "windows.lit_ratio": 0.62,
            "windows.tint": "blue",
            "signs.format": "both",
            "signs.density": 0.98,
            "signs.illumination": "box",
            "signs.orientation": "mixed",
            "signs.poster_ratio": 0.86,
            "signs.roof_board": True,
            "signs.panel_count": 16,
            "storefront.display_density": 1,
            "lighting.kelvin": 6100,
        },
    ),
    "kabukicho": (
        2,
        {
            "facade.base_finish": "metal",
            "facade.soot": 0.3,
            "windows.frame": "dark",
            "windows.tint": "smoke",
            "windows.lit_ratio": 0.57,
            "signs.format": "stack",
            "signs.density": 1,
            "signs.panel_count": 20,
            "signs.orientation": "vertical",
            "signs.blade_width_m": 1.1,
            "signs.illumination": "neon",
            "signs.roof_board": True,
            "signs.poster_ratio": 0.58,
            "lighting.wash": "columns",
            "lighting.night_brightness": 1,
        },
    ),
    "omoide": (
        3,
        {
            "facade.base_finish": "timber",
            "facade.weathering": 0.73,
            "facade.soot": 0.56,
            "windows.frame": "wood",
            "windows.layout": "paired",
            "windows.lit_ratio": 0.83,
            "storefront.curtain": "split",
            "storefront.lanterns": 6,
            "storefront.awning": "fabric",
            "storefront.glazing_ratio": 0.58,
            "signs.format": "both",
            "signs.illumination": "box",
            "signs.density": 0.93,
            "signs.orientation": "mixed",
            "services.cable_density": 0.85,
            "lighting.kelvin": 2350,
            "lighting.entry": "pendant",
        },
    ),
    "nakano": (
        4,
        {
            "facade.articulation": "bands",
            "windows.layout": "strip",
            "windows.lit_ratio": 0.55,
            "storefront.awning": "fabric",
            "storefront.awning_pattern": "striped",
            "storefront.glazing_ratio": 0.9,
            "storefront.display_density": 0.95,
            "signs.format": "both",
            "signs.poster_ratio": 0.66,
            "signs.illumination": "box",
            "signs.density": 0.91,
            "signs.fascia_height_m": 0.75,
            "lighting.kelvin": 5200,
        },
    ),
    "asakusa": (
        5,
        {
            "facade.articulation": "lattice",
            "facade.base_finish": "timber",
            "facade.vertical_fins": "wood",
            "windows.frame": "wood",
            "windows.layout": "lattice",
            "windows.tint": "clear",
            "windows.lit_ratio": 0.41,
            "storefront.awning": "tile",
            "storefront.awning_depth_m": 1,
            "storefront.lanterns": 4,
            "storefront.curtain": "short",
            "signs.format": "fascia",
            "signs.orientation": "horizontal",
            "signs.illumination": "none",
            "signs.density": 0.82,
            "lighting.kelvin": 2800,
            "roof.ridge": "ornate",
            "roof.gutter": "half_round",
        },
    ),
    "yanaka": (
        6,
        {
            "facade.weathering": 0.52,
            "facade.stains": 0.34,
            "facade.base_finish": "timber",
            "windows.privacy": "curtains",
            "windows.frame": "wood",
            "windows.lit_ratio": 0.12,
            "balcony.rail": "timber",
            "balcony.occupancy": 0.78,
            "balcony.laundry": True,
            "storefront.awning": "fabric",
            "storefront.curtain": "short",
            "signs.format": "fascia",
            "signs.illumination": "none",
            "signs.density": 0.42,
            "services.cable_density": 0.6,
            "frontage.planters": 4,
            "lighting.kelvin": 3200,
        },
    ),
    "denenchofu": (
        7,
        {
            "facade.base_finish": "stone",
            "facade.weathering": 0.09,
            "windows.layout": "paired",
            "windows.frame": "bronze",
            "windows.privacy": "curtains",
            "windows.lit_ratio": 0.08,
            "entry.type": "porch",
            "entry.canopy": "tile",
            "entry.canopy_depth_m": 0.7,
            "balcony.rail": "steel",
            "balcony.occupancy": 0.3,
            "roof.ridge": "capped",
            "frontage.forecourt": "garden",
            "frontage.screen": "hedge",
            "signs.format": "none",
        },
    ),
    "danchi": (
        8,
        {
            "facade.articulation": "bands",
            "facade.base_finish": "concrete",
            "facade.stains": 0.28,
            "windows.layout": "paired",
            "windows.privacy": "curtains",
            "windows.lit_ratio": 0.18,
            "balcony.rail": "steel",
            "balcony.divider": "solid",
            "balcony.laundry": True,
            "balcony.occupancy": 0.88,
            "services.ac_position": "balcony",
            "services.tank": "box",
            "services.antenna": "mast",
            "frontage.bike_rack": True,
            "signs.format": "none",
        },
    ),
    "makuhari": (
        9,
        {
            "facade.articulation": "panels",
            "facade.corner": "wrapped",
            "windows.layout": "grid",
            "windows.tint": "green",
            "windows.frame": "white",
            "windows.lit_ratio": 0.24,
            "balcony.rail": "steel",
            "balcony.divider": "screen",
            "balcony.occupancy": 0.65,
            "signs.format": "directory",
            "signs.illumination": "backlit",
            "signs.density": 0.52,
            "entry.canopy": "slab",
            "entry.canopy_depth_m": 1,
            "frontage.paving": "brick",
        },
    ),
    "toyosu": (
        10,
        {
            "facade.articulation": "bands",
            "facade.corner": "wrapped",
            "facade.weathering": 0.04,
            "windows.layout": "ribbon",
            "windows.width_ratio": 0.91,
            "windows.lit_ratio": 0.58,
            "lighting.night_brightness": 1,
            "windows.tint": "clear",
            "balcony.rail": "glass",
            "balcony.occupancy": 0.42,
            "balcony.divider": "screen",
            "entry.canopy": "glass",
            "entry.canopy_depth_m": 1.15,
            "signs.format": "none",
            "lighting.wash": "base",
            "roof.fence": "rails",
        },
    ),
    "ginza": (
        11,
        {
            "facade.articulation": "panels",
            "facade.base_finish": "stone",
            "facade.corner": "highlighted",
            "facade.weathering": 0.02,
            "windows.frame": "bronze",
            "windows.tint": "mirror",
            "windows.height_ratio": 0.77,
            "windows.sill_m": 0.45,
            "windows.lit_ratio": 0.66,
            "storefront.glazing_ratio": 0.95,
            "storefront.awning": "none",
            "storefront.display_density": 0.25,
            "signs.format": "fascia",
            "signs.illumination": "backlit",
            "signs.density": 0.68,
            "signs.orientation": "horizontal",
            "signs.poster_ratio": 0.5,
            "lighting.wash": "cornice",
        },
    ),
    "marunouchi": (
        12,
        {
            "facade.articulation": "curtain_wall",
            "facade.base_finish": "stone",
            "facade.vertical_fins": "metal",
            "windows.layout": "grid",
            "windows.tint": "clear",
            "lighting.night_brightness": 1,
            "windows.frame": "dark",
            "windows.width_ratio": 0.88,
            "windows.lit_ratio": 0.63,
            "entry.type": "lobby",
            "entry.canopy": "glass",
            "entry.canopy_depth_m": 0.9,
            "signs.format": "directory",
            "signs.density": 0.21,
            "lighting.wash": "columns",
        },
    ),
    "chiba": (
        13,
        {
            "facade.articulation": "bands",
            "windows.layout": "strip",
            "windows.lit_ratio": 0.3,
            "storefront.glazing_ratio": 0.89,
            "storefront.display_density": 0.83,
            "storefront.awning": "metal",
            "signs.format": "fascia",
            "signs.orientation": "horizontal",
            "signs.illumination": "box",
            "signs.density": 0.83,
            "signs.fascia_height_m": 0.62,
            "frontage.forecourt": "paved",
            "frontage.paving": "asphalt",
            "lighting.kelvin": 5300,
        },
    ),
    "monorail": (
        14,
        {
            "facade.articulation": "pilasters",
            "facade.base_finish": "tile",
            "facade.soot": 0.32,
            "windows.layout": "ribbon",
            "windows.tint": "green",
            "windows.lit_ratio": 0.22,
            "signs.format": "both",
            "signs.orientation": "mixed",
            "signs.density": 0.62,
            "services.cable_density": 0.48,
            "services.fire_escape": "straight",
            "roof.fence": "mesh",
        },
    ),
    "harbor": (
        15,
        {
            "facade.articulation": "panels",
            "facade.base_finish": "metal",
            "facade.joint_pitch_m": 1.4,
            "facade.weathering": 0.58,
            "facade.stains": 0.5,
            "windows.layout": "strip",
            "windows.tint": "smoke",
            "windows.lit_ratio": 0.2,
            "services.vent_count": 6,
            "services.tank": "cylinder",
            "services.antenna": "mast",
            "roof.equipment_density": 0.65,
            "roof.solar_ratio": 0.22,
            "frontage.forecourt": "loading",
            "signs.format": "none",
        },
    ),
}


def create(r, kit, profile, world_key, info, explicit):
    from builder import choose

    def pick(key, *items):
        return choose(world_key, r["id"], r["generation_key"], "studio/" + key, items)

    style = kit.styles[r["style"]]
    palette = kit.palettes[r["district"]]
    home = info["top_use"] in ("home", "apartments")
    retail = info["ground_use"] in ("retail", "food", "entertainment", "service")
    flat = r["parts"][0].get("roof", style["roof"]) == "flat"
    values = {}

    def group(name, **items):
        values.update({name + "." + k: v for k, v in items.items()})

    group(
        "facade",
        wall=style["wall"],
        wall_color=pick("wall", *palette["walls"]),
        accent=pick("accent", *palette["accents"]),
        articulation="plain" if home else "pilasters",
        joint_pitch_m=0.6,
        base_finish="render",
        weathering=0.2,
        soot=0.1,
        stains=0.08,
        corner="plain",
        vertical_fins="none",
        band_depth_m=0.12,
    )
    group(
        "windows",
        module=style["window"],
        layout="punched",
        width_ratio=0.69,
        height_ratio=0.57,
        sill_m=0.85,
        frame=pick("frame", "silver", "white", "dark"),
        tint=pick("tint", "blue", "clear", "smoke"),
        mullions=1,
        privacy="curtains" if home else "none",
        lit_ratio=0.32,
        recess_m=0.11,
    )
    group(
        "entry",
        type="sliding" if retail else "inset",
        width_m=1.8 if retail else 1.15,
        depth_m=0.4,
        canopy="none",
        canopy_depth_m=0,
        steps=0,
        visibility="unknown",
    )
    shop = (
        "restaurant"
        if info["ground_use"] == "food"
        else "convenience"
        if r["style"] == "corner_store"
        else "display"
    )
    if any(o.get("tenant") == "konbini" and o["from"] == 1 for o in r["parts"][0]["occupancy"]):
        shop = "convenience"
    elif profile in ("omoide", "asakusa", "nakano"):
        shop = "arcade" if profile == "nakano" else "stall"
    group(
        "storefront",
        type=shop if retail else "none",
        glazing_ratio=0.74,
        awning="metal",
        awning_depth_m=0.65,
        awning_pattern="plain",
        shutters="slatted",
        display_density=0.85,
        base_panel_m=0.3,
        lanterns=0,
        curtain="none",
    )
    group(
        "signs",
        format="both" if retail else "none",
        density=0.75,
        illumination="box",
        orientation="mixed",
        roof_board=False,
        fascia_height_m=0.56,
        blade_width_m=0.78,
        panel_count=6,
        lettering="abstract",
        poster_ratio=0.4,
    )
    balcony = {
        "gallery_block": "gallery",
        "balcony_slab": "continuous",
        "residential_tower": "continuous",
    }.get(r["style"], "individual")
    group(
        "balcony",
        type=balcony if home else "none",
        depth_m=1,
        rail=pick("rail", "steel", "glass", "concrete"),
        rail_height_m=1.1,
        divider="none",
        occupancy=0.54,
        laundry=home,
    )
    group(
        "roof",
        material="ROOF" if flat else "ceramic",
        color=pick("roof", "#959B9B", "#566574", "#6A6A74"),
        eave_m=0 if flat else 0.35,
        ridge="plain",
        parapet_m=0.4 if flat else 0,
        gutter="box",
        fence="none",
        plant_room=flat and not home,
        equipment_density=0.5 if flat else 0,
        solar_ratio=0,
    )
    group(
        "services",
        ac_per_floor=1,
        ac_position="roof" if flat else "side",
        drainpipe_spacing_m=8,
        fire_escape="none",
        cable_density=0.1,
        tank="none",
        vent_count=2,
        antenna="none",
        service_door=any(f["role"] == "alley" for p in r["parts"] for f in p["faces"]),
    )
    group("lighting", kelvin=4100, entry="wall", wash="none", night_brightness=0.85)
    group(
        "frontage",
        planters=0,
        screen="none",
        bike_rack=False,
        forecourt="unknown",
        paving="unknown",
    )
    if style["generator"] == "hall_v1":
        values.update(
            {
                "lighting.entry": "pendant",
                "roof.eave_m": r["build"].get("params", {}).get("eave_m", 1.2),
            }
        )
    elif style["generator"] == "span_v1":
        values["services.ac_position"] = "rear"
    refs = []
    overrides = {}
    if profile is not None:
        enum(profile, STUDIES, "traits.profile")
        number, overrides = STUDIES[profile]
        refs = [f"study_{number:02d}{c}" for c in "abcde"]
        # Only the original fictional lettering from the reviewed street scenes.
        overrides = {**overrides, "signs.lettering": "reviewed"}
        if retail and shop in ("stall", "arcade"):
            overrides = {**overrides, "storefront.type": shop}
        values.update(overrides)
    pins = {key: explicit[k] for k, key in SLOTS.items() if k in explicit}
    values.update(pins)
    return {
        "schema": SCHEMA,
        "id": r["id"],
        "profile": profile,
        "references": refs,
        "context": info,
        "values": values,
        "origins": {"default": "generated", "profile": sorted(overrides), "authored": sorted(pins)},
    }
