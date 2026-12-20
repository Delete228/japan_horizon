"""Closed scene inputs and a single shared profile for every transport run.

SPDX-License-Identifier: GPL-3.0-only
"""

from copy import deepcopy
from dataclasses import dataclass, field

from builder import choose, default_kit
from records import (
    closed,
    enum,
    ident,
    integer,
    key_value,
    length,
    outline,
    require,
    sequence,
    strict_json,
    vector,
)
from scene_geometry import FINISH, Run, check_patch

SURFACES = " ".join(FINISH)
CARRIERS = {"road_v1": "road", "rail_v1": "rail", "walk_v1": "walk"}
TRANSPORT = {
    "road_v1": "run class lanes surface",
    "rail_v1": "run kind gauge_m bed_m",
    "walk_v1": "run kind",
    "bridge_v1": "carrier form thickness_m piers",
    "crossing_v1": "road other kind width_m",
    "junction_v1": "patch ports turns",
    "interchange_v1": "members routes reserves",
}
SURROUNDINGS = (
    "tunnel_v1",
    "retaining_v1",
    "barrier_v1",
    "marking_v1",
    "plaza_v1",
    "terrain_v1",
    "water_v1",
    "field_v1",
    "furniture_v1",
    "vegetation_v1",
)


@dataclass
class Context:
    kit: object
    world_key: str
    ports: dict
    patches: dict
    reserves: dict
    objects: dict
    runs: dict = field(default_factory=dict)
    carriers: dict = field(default_factory=dict)
    results: dict = field(default_factory=dict)
    crossings: dict = field(default_factory=dict)
    movements: list = field(default_factory=list)
    anchors: dict = field(default_factory=dict)

    def pick(self, obj, purpose, candidates):
        name = choose(
            self.world_key,
            obj["id"],
            obj["generation_key"],
            purpose,
            candidates,
            schema="jh.scene.v1",
        )
        self.results[obj["id"]]["choices"][purpose] = name
        return name


def ids(values, path, low=1):
    for k in sequence(values, path, low, 16384, True):
        ident(k, path)
    return values


def _slope(v, path):
    require(
        type(v) in (int, float) and abs(v) <= 1e9 and round(v, 6) == v,
        path,
        "expected a signed slope with at most six decimal places",
    )


def _geometry(scene):
    for p in scene["ports"]:
        path = p["id"]
        closed(p, path, "id network level at_m heading_deg grade width_m crossfall")
        enum(p["network"], "walk road rail", path + ".network")
        ident(p["level"], path + ".level")
        vector(p["at_m"], path + ".at_m", 3, 1e9)
        length(p["heading_deg"], path + ".heading_deg", 0, 359.999)
        length(p["width_m"], path + ".width_m", 0.001)
        for k in ("grade", "crossfall"):
            _slope(p[k], path + "." + k)
    for p in scene["patches"]:
        path = p["id"]
        closed(p, path, "id vertices_m triangles")
        for v in sequence(p["vertices_m"], path + ".vertices_m", 3, 4096):
            vector(v, path + ".vertices_m", 3, 1e9)
        for t in sequence(p["triangles"], path + ".triangles", 1, 4096):
            for index in sequence(t, path + ".triangles", 3, 3, True):
                integer(index, path + ".triangles", 0, len(p["vertices_m"]) - 1)
        check_patch(p)
    for p in scene["reserves"]:
        path = p["id"]
        closed(p, path, "id owner outer_m bottom_m top_m")
        ident(p["owner"], path + ".owner")
        outline({"outer_m": p["outer_m"]}, path, 1e9)
        for key in ("top_m", "bottom_m"):
            length(p[key], path + "." + key, -1e9, 1e9)
        require(p["top_m"] > p["bottom_m"], path + ".top_m", "empty reserve")


def _carrier(name, p, path):
    if name == "road_v1":
        enum(p["class"], "street highway ramp service track", path + ".class")
        enum(p["surface"], SURFACES, path + ".surface")
        integer(p["lanes"], path + ".lanes", 1, 128)
    elif name == "rail_v1":
        enum(p["kind"], "rail tram monorail", path + ".kind")
        for key in ("gauge_m", "bed_m"):
            length(p[key], path + "." + key, 0.001)
    else:
        enum(p["kind"], "stairs ramp walkway sidewalk", path + ".kind")
        if p["kind"] == "stairs":
            integer(p.get("steps"), path + ".steps", 1, 4096)
        else:
            require("steps" not in p, path + ".steps", "only stairs have steps")


def _profiles(ctx, records):
    for obj in ctx.objects.values():
        b = obj["build"]
        path = obj["id"] + ".build.params"
        name = b["id"]
        if name in TRANSPORT:
            closed(b["params"], path, TRANSPORT[name], "steps" if name == "walk_v1" else "")
        if name in CARRIERS:
            p = b["params"]
            _carrier(name, p, path)
            key = enum(p["run"], records, path + ".run")
            require(key not in ctx.carriers, path + ".run", "duplicate carrier")
            ctx.carriers[key] = obj
    for key, run in records.items():
        closed(run, key, "id start end via")
        for k in ("start", "end"):
            enum(run[k], ctx.ports, key + "." + k)
        require(run["start"] != run["end"], key + ".end", "expected two distinct ports")
        require(key in ctx.carriers, key, "missing carrier")
        b = ctx.carriers[key]["build"]
        network = CARRIERS[b["id"]]
        for k in ("start", "end"):
            require(ctx.ports[run[k]]["network"] == network, key + "." + k, "wrong carrier network")
        for i, sample in enumerate(sequence(run["via"], key + ".via", 0, 1024)):
            path = f"{key}.via[{i}]"
            sequence(sample, path, 5, 5)
            vector(sample[:3], path, 3, 1e9)
            length(sample[3], path + ".width_m", 0.001)
            _slope(sample[4], path + ".crossfall")
        ctx.runs[key] = Run(run, ctx.ports, b["params"].get("lanes", 1))


def prepare(scene, kit=None, world_key="world_demo"):
    """Resolve references and validate all inputs before any visual mesh is built."""
    from generators import (
        bridge_v1,
        crossing_v1,
        interchange_v1,
        junction_v1,
        rail_v1,
        walk_v1,
    )

    if isinstance(scene, bytes):
        scene = scene.decode("utf-8")
    data = strict_json(scene, metric_precision=False) if isinstance(scene, str) else deepcopy(scene)
    closed(data, "scene", "schema id grid objects", "ports runs patches reserves buildings")
    enum(data["schema"], ["jh.scene.v1"], "scene.schema")
    for k in ("id", "grid"):
        ident(data[k], "scene." + k)
    data["buildings"] = sorted(ids(data.setdefault("buildings", []), "buildings", 0))

    def collection(name):
        entries = {}
        for item in sequence(data.setdefault(name, []), name, int(name == "objects"), 16384):
            require(isinstance(item, dict), name, "expected an object")
            key = ident(item.get("id"), name + ".id")
            require(key not in entries, key, "duplicate " + name + " ID")
            entries[key] = item
        data[name] = sorted(entries.values(), key=lambda x: x["id"])
        return {obj["id"]: obj for obj in data[name]}

    ctx = Context(
        kit or default_kit(),
        key_value(world_key, "world_key"),
        collection("ports"),
        collection("patches"),
        collection("reserves"),
        collection("objects"),
    )
    runs = collection("runs")
    _geometry(data)
    for key, r in ctx.reserves.items():
        enum(r["owner"], ctx.objects, key + ".owner")
    for key, obj in ctx.objects.items():
        require(key not in data["buildings"] and key != data["id"], key, "object ID reused")
        closed(obj, key, "id build", "generation_key")
        key_value(obj.setdefault("generation_key", "0"), key + ".generation_key")
        build = obj["build"]
        closed(build, key + ".build", "mode id params")
        enum(build["mode"], ["generator"], key + ".build.mode")
        name = enum(build["id"], ctx.kit.scene_generators, key + ".build.id")
        require(
            name in TRANSPORT or name in SURROUNDINGS, key + ".build.id", "unregistered generator"
        )
        require(isinstance(build["params"], dict), key + ".build.params", "expected parameters")
    _profiles(ctx, runs)
    seen = set()
    patch_owners = {}
    for key, obj in ctx.objects.items():
        name = obj["build"]["id"]
        p = obj["build"]["params"]
        path = key + ".build.params"
        if name in ("bridge_v1", "tunnel_v1"):
            k = enum(p.get("carrier"), ctx.runs, path + ".carrier")
            require(k not in seen, path + ".carrier", "duplicate span or tunnel")
            seen.add(k)
        if name in ("terrain_v1", "plaza_v1", "junction_v1"):
            patch = enum(p.get("patch"), ctx.patches, path + ".patch")
            if patch in patch_owners:
                raise ValueError(
                    f"{patch_owners[patch]}.build.params.patch: duplicate physical patch with {key}"
                )
            patch_owners[patch] = key
        if name in SURROUNDINGS:
            import scene_surroundings

            scene_surroundings.validate(obj, ctx)
        elif name == "bridge_v1":
            bridge_v1.validate(obj, ctx)
        elif name == "crossing_v1":
            crossing_v1.validate(obj, ctx)
        elif name == "rail_v1":
            rail_v1.validate(obj, ctx)
        elif name == "walk_v1":
            walk_v1.validate(obj, ctx)
    junction_v1.connect(ctx)
    interchange_v1.validate(ctx)
    return data, ctx


def validate(scene, kit=None):
    return prepare(scene, kit)[0]
