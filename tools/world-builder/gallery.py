"""Local review scenes. Positions are synthetic, with no imported map data."""

from __future__ import annotations

from builder import ESCAPES, example, generate
from mesh import Mesh
from records import LODS, PROFILES, enum, require, strict_json
from trait_presets import STUDIES
from traits import EXAMPLES, companion

STREETS = {
    "akihabara": [
        ("glass_office", 2),
        ("b_shop", 0.6),
        ("shop_stack", 0.5),
        ("b_shop", 0.4),
        ("tile_office", 1),
        ("shop_stack", 0.6),
    ],
    "asakusa": [
        ("tile_house", 3),
        ("timber_shop", 2),
        ("compact_house", 1),
        ("kaminarimon", 3),
        ("timber_shop", 2),
        ("walkup", 1),
    ],
    "chiba": [
        ("siding_house", 5),
        ("corner_store", 9),
        ("retail_box", 18),
        ("workshop", 5),
        ("farmhouse", 7),
    ],
}
FIXTURE_IDS = "b_shop b_hall b_loading b_0001 b_fixed b_tower b_courtyard b_setback".split()


def escape_traits(record, kind, kit):
    """Compare stairs against the same finishes and a clear service wall."""
    doc = companion(record, kit=kit)
    edits = {
        "windows.frame": "dark",
        "windows.tint": "clear",
        "balcony.rail": "steel",
        "roof.color": "#566574",
        "services.fire_escape": kind,
        "services.cable_density": 0,
        "services.vent_count": 0,
        "services.drainpipe_spacing_m": 12,
    }
    doc["values"].update(edits)
    doc["origins"]["authored"] = sorted(set(doc["origins"]["authored"]) | edits.keys())
    return doc


def catalog(kit):
    groups = {
        "Styles": list(kit.styles),
        "Landmarks": [k for k in kit.catalog["landmarks"] if k != "harbor_observatory"],
        "Fixtures": [
            *FIXTURE_IDS,
            "shop_front",
            *ESCAPES,
            "b_courtyards",
            "b_passage",
            "b_arch_passage",
        ],
        "Streets": list(STREETS),
    }
    records = {
        k: ({"street": k} if k in STREETS else example(k, kit))
        for ids in groups.values()
        for k in ids
    }
    pairs = {
        "shop_front": strict_json(
            (EXAMPLES / "shop_front.traits.json").read_bytes(), metric_precision=False
        )
    }
    for name, kind in ESCAPES.items():
        pairs[name] = escape_traits(records[name], kind, kit)
    records["tile_office"]["use"] = "retail"
    # The examples in the editor opt in. User-supplied records keep their own settings.
    for profile, names in {
        "akihabara": "tile_office",
        "asakusa": "temple_hall shrine_hall timber_shop",
        "yanaka": "row_house compact_house walkup",
        "denenchofu": "siding_house tile_house farmhouse",
        "danchi": "gallery_block balcony_slab",
        "toyosu": "residential_tower",
        "marunouchi": "glass_office civic_block",
        "makuhari": "shop_stack school_bar",
        "ginza": "hotel_grid",
        "chiba": "corner_store retail_box workshop",
        "harbor": "warehouse factory farm_shed",
    }.items():
        for name in names.split():
            record = records[name]
            appearance = record.setdefault("appearance", {})
            for slot in ("balcony", "shop", "awning"):
                appearance.pop(slot, None)
            pairs[name] = companion(record, profile, kit)
    return dict(
        profiles=PROFILES,
        traitFields=kit.trait_fields,
        traitProfiles=list(STUDIES),
        traitExamples=pairs,
        styles=list(kit.styles.values()),
        materials={k: f"/assets/{k}.png" for k, p in kit.materials.items() if p},
        examples=records,
        groups=groups,
    )


def shopping_street(r, i):
    # Distinct fictional occupants keep tenant signs and entrances consistent.
    p = r["parts"][0]
    tenants = (
        ("sound", "retail", "#20A497"),
        ("arcade", "entertainment", "#EB4655"),
        ("yuzu", "food", "#ECA631"),
        ("cafe", "food", "#8E415C"),
        ("lens", "retail", "#267BB6"),
        ("books", "retail", "#D75328"),
    )
    r["use"] = "mixed"
    r["appearance"] = {
        "wall_color": ["#DAE6E4", "#AFBAC3", "#E6D1BE", "#E3DACC", "#F8E0BD", "#BEC8D5"][i],
        "sign": "auto",
    }
    p["faces"] = [
        dict(id="street", edge=0, role="front", clear_m=1.4),
        dict(id="right", edge=1, role="side", clear_m=0.3),
    ]
    n = p.get("floors", 6)
    if i == 5:
        n = p["floors"] = 4
    bands = [(1, 1), (2, 3)] + [(j, j) for j in range(4, n + 1)]
    p["occupancy"] = []
    for idx, (start, end) in enumerate(bands):
        tenant, use, accent = tenants[(idx + i) % len(tenants)]
        p["occupancy"].append(
            {"from": start, "to": end, "use": use, "tenant": tenant, "accent": accent}
        )


def street(key, kit, lod):
    """The road is a scale reference for the artist and carries no game data."""
    enum(key, STREETS, "street")
    m = Mesh()
    sockets, diagnostics, items = [], [], []
    x = 0
    for i, (name, gap) in enumerate(STREETS[key]):
        r = example(name, kit)
        r.update(id=f"{key}_{i}", generation_key=str(i), anchor_m=[0, 0, 0], yaw_deg=0)
        if key == "akihabara" and r["style"] == "shop_stack":
            shopping_street(r, i)
        pair = companion(r, key, kit) if r["build"]["mode"] == "generator" else None
        item = generate(r, kit, traits=pair, world_key="japan_horizon")
        mesh = item["geometry"][lod]
        lo, hi = item["bounds_m"]
        x += gap - lo[0]
        items.append((x, mesh, item))
        x += hi[0]
    width = x + 4
    for offset, mesh, item in items:
        shift = offset - width / 2 + 2
        setback = 5 if key == "chiba" and item["parts"][0]["height_m"] > 6 else 0
        m.add(mesh, (shift, 0, -setback))
        if key == "chiba" and setback:
            w = item["bounds_m"][1][0] - item["bounds_m"][0][0]
            for n in range(int(w / 3)):
                m.box(
                    (shift - w * 0.5 + 1.5 + n * 3, 0.005, -1.3),
                    (0.09, 0.01, 4.6),
                    "SOLID",
                    "#FAF3D1",
                )
        for s in item["sockets"]:
            right, height, z = s["position"]
            sockets.append(
                dict(
                    id=item["id"] + "_" + s["id"],
                    kind=s["kind"],
                    position=[right + shift, height, z - setback],
                    direction=s["direction"],
                )
            )
        diagnostics.extend(item["diagnostics"])
    m.box((0, -0.21, -11), (width, 0.4, 27), "CONCRETE", "#C9C3B5")
    m.box((0, -0.37, 6.5), (width, 0.4, 8), "CONCRETE", "#515761")
    for pos in range(2, int(width) - 2, 5):
        m.box((pos - width / 2, -0.165, 6.5), (2.25, 0.01, 0.12), "SOLID", "#FFF2C2")
    for pos in (3, 10):
        m.box((0, -0.165, pos), (width, 0.01, 0.1), "SOLID", "#EEEEEE")
    return dict(
        id=key,
        geometry={lod: m},
        sockets=sockets,
        choices={},
        diagnostics=diagnostics,
        producer={"id": "gallery", "revision": kit.revision},
        parts=[],
    )


def preview(record, kit, lod, traits=None):
    enum(lod, LODS, "lod")
    if isinstance(record, dict) and set(record) == {"street"}:
        require(traits is None, "traits", "a street is not a single site")
        return street(record["street"], kit, lod)
    return generate(
        record,
        kit,
        traits=traits,
        world_key="japan_horizon" if traits is not None else "world_demo",
    )


def response(result, lod):
    mesh = result["geometry"][lod]
    visible = ("id", "sockets", "diagnostics", "choices", "parts", "producer")
    return dict(
        **{k: result[k] for k in visible},
        **{
            k: result[k]
            for k in ("traits", "trait_status", "trait_conflicts", "frontage_requests")
            if k in result
        },
        bounds=mesh.bounds(),
        triangles=len(mesh),
        mesh=mesh.batches(),
    )
