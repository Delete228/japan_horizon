"""Offline building API. The caller owns the registry snapshot and the records."""

from __future__ import annotations

import math
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256

import generators
from kit import HERE, VERSION, Kit, canonical, digest, shape_mesh
from mesh import Mesh
from records import (
    EPS,
    LODS,
    closed,
    enum,
    fields,
    ident,
    key_value,
    length,
    occupants,
    outline,
    planar,
    require,
    resolve_generator,
    sequence,
    strict_json,
)
from traits import TraitUsage

FIXTURES = HERE / "fixtures/buildings"
ESCAPES = {"spiral_escape": "spiral", "switchback_escape": "switchback"}


@lru_cache(maxsize=1)
def default_kit():
    return Kit()


def example(name, kit=None):
    ident(name, "example")
    if name in ESCAPES:
        # Show the service wall in the default Studio orbit for both examples.
        r = example("walkup", kit)
        r.update(id=name, appearance={"wall_color": "#DECDB8", "accent": "#385968"})
        r["parts"][0].update(
            floor_heights_m=[3] * 4,
            faces=[
                {"id": "back", "edge": 0, "role": "rear", "clear_m": 3},
                {"id": "right", "edge": 1, "role": "side", "clear_m": 1.4},
                {"id": "street", "edge": 2, "role": "front", "clear_m": 1.4},
                {"id": "left", "edge": 3, "role": "side", "clear_m": 1.4},
            ],
        )
        return r
    if name == "shop_front":
        from traits import EXAMPLES

        return strict_json((EXAMPLES / "shop_front.site.json").read_bytes())
    path = FIXTURES / (name + ".json")
    if path.is_file():
        return strict_json(path.read_bytes())
    kit = kit or default_kit()
    category = "models" if name in kit.catalog["models"] else "landmarks"
    model = kit.model(category, name)
    landmark = category == "landmarks"
    return dict(
        schema="jh.building.v1",
        id="b_" + name,
        grid="demo_grid",
        anchor_m=[0, 0, 0],
        yaw_deg=0,
        style=model["styles"][0],
        use="unknown" if landmark else "religious",
        tags=["landmark"] if landmark else [],
        parts=deepcopy(model["parts"]),
        build=dict(mode="landmark" if landmark else "fixed", id=name),
    )


def choose(world_key, object_id, variation, purpose, candidates, *, schema="jh.building.v1"):
    prefix = f"{schema}|{world_key}|{object_id}|{variation}|{purpose}|".encode("ascii")
    # max retains the first candidate on a tie.
    return max(
        sorted(set(candidates)), key=lambda key: sha256(prefix + key.encode("ascii")).digest()
    )


def grid_transform(r):
    angle = math.radians(r["yaw_deg"])
    cos, sin = math.cos(angle), math.sin(angle)
    east, north, up = r["anchor_m"]

    def apply(p, vector=False):
        x, y, z = p
        return [
            round(a + b, 6)
            for a, b in zip(
                (x * cos - z * sin, -x * sin - z * cos, y),
                (0, 0, 0) if vector else (east, north, up),
            )
        ]

    return apply


def hull(points):
    def side(pts):
        q = []
        for p in pts:
            while len(q) > 1:
                a, b = q[-2:]
                if (b[0] - a[0]) * (p[1] - a[1]) > (b[1] - a[1]) * (p[0] - a[0]) + EPS:
                    break
                q.pop()
            q.append(p)
        return q[:-1]

    pts = sorted(set(points))
    return side(pts) + side(reversed(pts))


def box_corners(bounds):
    a, b = bounds
    return [(x, y, z) for x in (a[0], b[0]) for y in (a[1], b[1]) for z in (a[2], b[2])]


def _below(volume, top):
    """Clip a sloping shoulder to the part below a horizontal test plane."""
    if "floor_m" not in volume or max(volume["floor_m"]) <= top:
        return volume
    a, b = volume["floor_m"]
    fraction = (top - a) / (b - a)

    def lerp(p, q):
        return [v + (w - v) * fraction for v, w in zip(p, q)]

    p, q, r, s = volume["outer_m"]
    left = lerp(p, q)
    right = lerp(s, r)
    return {"outer_m": [p, left, right, s] if a < b else [left, q, r, right]}


def intersects(a, b):
    """Positive-volume overlap of two grid prisms, including sloping lower faces."""
    top = min(a["top_m"], b["top_m"])
    return top > max(a["bottom_m"], b["bottom_m"]) + EPS and planar(_below(a, top), _below(b, top))


class Context(TraitUsage):
    def __init__(self, kit, record, world_key, reserves, traits=None):
        self.begin(record, traits, kit)
        self.kit = kit
        self.modules = kit.modules
        self.r = record
        self.world = key_value(world_key, "world_key")
        self.choices = {}
        self.sockets = {}
        self.warnings = set()
        self.palette = kit.palettes[record["district"]]
        self.colors = {}
        self.projected = []
        self.frontage = []
        self.sign_count = 0
        self.flush_signs = {}
        self.side_cuts = {}
        self.roof_details = []
        self.dependencies = {"code", "catalog.toml"}
        self.reserves = reserves
        self.opening = None
        self.transform = grid_transform(record)
        self.wall_color = None
        self.explicit_window = "window" in record.get("appearance", {})

    def pick(self, purpose, candidates):
        choice = choose(self.world, self.r["id"], self.r["generation_key"], purpose, candidates)
        self.choices[purpose] = choice
        return choice

    def palette_color(self, purpose, prefix, colors):
        name = self.pick(purpose, [prefix + "_" + str(i) for i in range(len(colors))])
        return colors[int(name.split("_")[-1])]

    def accent(self, tenant=None):
        if tenant in self.colors:
            return self.colors[tenant]
        if "accent" in self.r.get("appearance", {}):
            return self.r["appearance"]["accent"]
        purpose = f"tenant/{tenant}/accent" if tenant else "accent"
        return self.palette_color(purpose, "accent", self.palette["accents"])

    def socket(self, id, xyz, outward_xyz, kind="entrance"):
        self.sockets.setdefault(
            id,
            dict(
                id=id,
                kind=kind,
                position=list(xyz),
                direction=list(outward_xyz),
                grid_m=self.transform(xyz),
                direction_enu=self.transform(outward_xyz, True),
            ),
        )

    def warn(self, path, message):
        self.warnings.add((path, message))

    def allows_volume(self, footprint, bottom, top):
        if self.r.get("site") and not planar(footprint, self.r["site"], inside=True):
            return False
        if not self.reserves:
            return True
        z = self.r["anchor_m"][2]
        grid = {
            k: [[self.transform((x, 0, -d))[:2] for x, d in ring] for ring in rings]
            for k, rings in (
                ("outer_m", [footprint["outer_m"]]),
                ("holes_m", footprint.get("holes_m", [])),
            )
        }
        grid["outer_m"] = grid["outer_m"][0]
        grid.update(bottom_m=bottom + z, top_m=top + z)
        if "floor_m" in footprint:
            grid["floor_m"] = [h + z for h in footprint["floor_m"]]
        return not any(intersects(grid, v) for v in self.reserves)

    def allows(self, corners_xyz):
        if not self.reserves and "site" not in self.r and not self.opening:
            return True
        points = hull((x, -z) for x, _, z in corners_xyz)
        heights = [p[1] for p in corners_xyz]
        plan = {"outer_m": points}
        low, high = min(heights), max(heights)
        if self.opening and self.opening.occupies(plan, low, high):
            return False
        return self.allows_volume(plan, low, high)

    def reserve(self, corners_xyz):
        points = hull((x, -z) for x, _, z in corners_xyz)
        y = [p[1] for p in corners_xyz]
        self.projected.append(
            dict(outer_m=points, holes_m=[], base_m=min(y), height_m=max(y) - min(y))
        )

    def module(self, mesh, id, origin_xyz, tangent_xyz, lod, size=None, color="#FFFFFF"):
        spec = self.modules[id]

        self.dependencies.add(f"modules/{id}/module.toml")
        if spec["kind"] == "shape":
            self.dependencies.add(f"modules/{id}/shape.toml")
            item = shape_mesh(self.kit.shapes[id], size or spec["size_m"], spec["size_m"])
        else:
            require(size is None or list(size) == spec["size_m"], id, "fixed module cannot stretch")
            item = self.kit.mesh("modules", id, lod)
            self.dependencies.add(f"modules/{id}/{lod}.glb")
        mesh.add(item, origin_xyz, tangent_xyz, color)


def same_ring(a, b):
    if len(a) != len(b) or a[0] not in b:
        return False
    i = b.index(a[0])
    return a == b[i:] + b[:i]


def fits(ctx, model):
    r = ctx.r
    exact = r["build"].get("fit", "exact") == "exact"
    if r["style"] not in model["styles"] or len(model["parts"]) != len(r["parts"]):
        return False
    if not exact and ("site" not in r or len(r["parts"]) != 1):
        return False
    for target in r["parts"]:
        p = next((a for a in model["parts"] if a["id"] == target["id"] or not exact), None)
        if p is None or p["base_m"] != target["base_m"]:
            return False
        if any(k in target and target[k] != p.get(k) for k in ("roof", "rise_m", "floors")):
            return False
        if "floor_heights_m" in target and (
            "rise_m" not in p
            or round(p["height_m"] * 1000)
            != sum(round(h * 1000) for h in target["floor_heights_m"]) + round(p["rise_m"] * 1000)
        ):
            return False
        if "height_m" in target and (
            p["height_m"] > target["height_m"] or exact and p["height_m"] != target["height_m"]
        ):
            return False
        if exact:
            if (
                not same_ring(p["outer_m"], target["outer_m"])
                or len(p["holes_m"]) != len(target["holes_m"])
                or not all(any(same_ring(h, k) for k in p["holes_m"]) for h in target["holes_m"])
            ):
                return False
        elif not planar(p, target, inside=True):
            return False
        if not ctx.allows_volume(p, p["base_m"], p["base_m"] + p["height_m"]):
            return False
        # Whole-model projections are authored. Explicit party walls remain hard boundaries.
        for f in target["faces"]:
            if f["role"] == "party":
                ring = target["outer_m"]
                x, z = ring[f["edge"]]
                u, v = ring[(f["edge"] + 1) % len(ring)]
                if any(
                    (v - z) * (a - x) + (u - x) * (c + z) > EPS
                    for a, _, c in box_corners(model["bounds_m"])
                ):
                    return False
    return ctx.allows(box_corners(upper_envelope(model)))


def upper_envelope(model):
    # Keep the two jambs as separate obstacles. The reviewed lantern and
    # lintel envelope begins 2.65 m up, just below the lantern at every LOD.
    low, high = model["bounds_m"]
    if model["id"] == "kaminarimon":
        low = [low[0], 2.65, low[2]]
    return low, high


def resolve_model(ctx):
    r, kit = ctx.r, ctx.kit
    b = r["build"]
    category = "landmarks" if b["mode"] == "landmark" else "models"
    names = [b["id"]]
    if b["mode"] == "pool":
        names = kit.pools[b["id"]]["members"]
        ctx.dependencies.add(f"pools/{b['id']}.toml")
    valid = []
    for key in sorted(names):
        descriptor = kit.model(category, key)
        ctx.dependencies.add(f"{category}/{key}/model.toml")
        if fits(ctx, descriptor):
            valid.append(key)
    if not valid and "on_empty" in b:
        r["build"] = b["on_empty"]
        ctx.warn("build.on_empty", "No compatible model. Used the specified generator.")
        return None
    require(valid, "build.id", "no compatible model fits this site, style and part layout")
    key = ctx.pick("prefab", valid) if b["mode"] == "pool" else valid[0]
    model = kit.model(category, key)
    ctx.reserve(box_corners(upper_envelope(model)))
    previous = {p["id"]: p for p in r["parts"]}
    r["parts"] = deepcopy(model["parts"])
    for p in r["parts"]:
        original = next(iter(previous.values())) if b.get("fit") == "inside" else previous[p["id"]]
        p["occupancy"] = original["occupancy"]
    occupants(r)
    for i, anchor in enumerate(model["entrances_m"]):
        ctx.socket(f"entry_{i}", anchor, (0, 0, 1))
    for lod in LODS:
        ctx.dependencies.add(f"{category}/{key}/{lod}.glb")
    return key, {lod: kit.mesh(category, key, lod) for lod in LODS}


def resolve_edit(record, edit, original_bytes=None):
    closed(edit, "edit", "id base_sha256 reason replacement")
    require(
        edit["id"] == record.get("id")
        and isinstance(edit["replacement"], dict)
        and edit["replacement"].get("id") == edit["id"],
        "edit.id",
        "building missing or renamed, review required",
    )
    require(
        digest(original_bytes if original_bytes is not None else canonical(record))
        == edit["base_sha256"],
        "edit.base_sha256",
        "base changed, review required",
    )
    require(
        isinstance(edit["reason"], str) and edit["reason"].strip(), "edit.reason", "reason required"
    )
    return edit["replacement"]


def generate(
    record,
    kit=None,
    *,
    world_key="world_demo",
    reserves=(),
    edit=None,
    original_bytes=None,
    traits=None,
):
    """Generate all levels together. Return local meshes, world bounds and stable metadata.

    Reserves use grid [east, north] polygons and bottom_m/top_m in grid up.
    Pass original_bytes for reviewed edits to external JSON documents.
    """
    kit = kit or default_kit()
    raw = canonical(record) if original_bytes is None else original_bytes
    require(isinstance(record, dict), "record", "expected an object")
    if original_bytes is not None:
        require(
            strict_json(original_bytes) == record,
            "record",
            "source bytes do not match the supplied record",
        )
    r = fields(resolve_edit(record, edit, raw) if edit is not None else record, kit)
    search_envelope = deepcopy(r["parts"]) if r["build"].get("fit") == "inside" else None
    ctx = Context(kit, r, world_key, tuple(deepcopy(list(reserves))), traits)
    for v in ctx.reserves:
        closed(v, "reserve", "outer_m bottom_m top_m", "id owner holes_m floor_m")
        outline(v, "reserve", limit=1e9)
        for key in ("bottom_m", "top_m"):
            length(v[key], "reserve." + key, -1e9, 1e9)
        require(v["top_m"] > v["bottom_m"], "reserve", "inverted vertical interval")
        if "floor_m" in v:
            floor = sequence(v["floor_m"], "reserve.floor_m", 2, 2)
            for h in floor:
                length(h, "reserve.floor_m", v["bottom_m"], v["top_m"])
            require(
                len(v["outer_m"]) == 4 and not v["holes_m"] and min(floor) == v["bottom_m"],
                "reserve.floor_m",
                "expected a four-corner shoulder starting at the lower bound",
            )
    style = kit.styles[r["style"]]
    ctx.dependencies.add(f"styles/{r['style']}.toml")
    selected = resolve_model(ctx) if r["build"]["mode"] != "generator" else None
    shoulders = []
    if selected:
        producer, geometry = selected
        ctx.bind(r, True)
    else:
        params = resolve_generator(r, style, kit)
        ctx.bind(r, False)
        ctx.colors = occupants(r)
        producer = r["build"]["id"]
        ctx.dependencies.update([f"generators/{producer}.toml", f"starter/{r['district']}.toml"])
        ctx.wall_color = r["appearance"].get("wall_color") or ctx.palette_color(
            "wall_color", "wall", ctx.palette["walls"]
        )
        ctx.opening = params.get("opening")
        if ctx.opening:
            shoulders = list(ctx.opening.obstacles())
        for p in [*r["parts"], *shoulders]:
            require(
                ctx.allows_volume(p, p["base_m"], p["base_m"] + p["height_m"]),
                "parts." + p["id"],
                "foundation or building intersects a protected volume",
            )
        geometry = {}
        for lod in LODS:
            mesh = Mesh()
            ctx.trait_near = lod == "near"
            generators.generate(r, style, params, ctx, mesh, lod)
            require(
                0 < len(mesh) <= 180000, "geometry", "empty mesh or exceeded local triangle budget"
            )
            geometry[lod] = mesh
    for mesh in geometry.values():
        for mat, _ in mesh.groups:
            enum(mat, kit.materials, "geometry.material")
            if mat != "SOLID":
                ctx.dependencies.add("albedo/" + mat)
            if mat in kit.modules:
                ctx.dependencies.add(f"modules/{mat}/module.toml")
    coords = [ctx.transform(p) for mesh in geometry.values() for p in box_corners(mesh.bounds())]
    bounds = [[op(c[i] for c in coords) for i in range(3)] for op in (min, max)]
    dependencies = {k: kit.hashes[k] for k in sorted(ctx.dependencies)}
    dependencies.update(ctx.trait_dependencies)
    if edit is not None:
        dependencies["edit"] = digest(canonical(edit))
    if ctx.reserves:
        dependencies["reserves"] = digest(canonical(sorted(ctx.reserves, key=canonical)))
    obstacles = [
        {k: p[k] for k in ("id", "base_m", "height_m", "outer_m", "holes_m")} for p in r["parts"]
    ]
    return dict(
        id=r["id"],
        grid=r["grid"],
        mode=r["build"]["mode"],
        world_key=world_key,
        input_sha256=digest(raw),
        generation_key=r["generation_key"],
        selected_id=producer,
        producer={"id": producer, "revision": kit.revision},
        builder_version="jh-buildings-4"
        if shoulders
        else "jh-buildings-3"
        if ctx.traits
        else VERSION,
        parts=r["parts"],
        **({"search_envelope": search_envelope} if search_envelope else {}),
        geometry=geometry,
        bounds_m=bounds,
        anchor_m=r["anchor_m"],
        yaw_deg=r["yaw_deg"],
        owner=[math.floor(v / 250) for v in r["anchor_m"][:2]],
        sockets=[ctx.sockets[k] for k in sorted(ctx.sockets)],
        obstacles=obstacles + shoulders,
        projections=ctx.projected,
        surfaces=[],
        movements=[],
        dependencies=dependencies,
        choices=dict(sorted(ctx.choices.items())),
        **ctx.report(),
        diagnostics=[
            dict(object_id=r["id"], severity="warning", path=path, reason=msg)
            for path, msg in sorted(ctx.warnings)
        ],
    )
