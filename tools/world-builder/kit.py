"""A read-only, versioned registry for building assets, separate from jh-art."""

from __future__ import annotations

import json
import math
import struct
import tomllib
import zlib
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from mesh import Mesh, read_glb
from records import (
    DISTRICTS,
    LODS,
    ROOFS,
    SCENE_STARTER,
    STARTER,
    closed,
    color,
    enum,
    ident,
    integer,
    length,
    no_overlap,
    outline,
    require,
    sequence,
    vector,
)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ART = ROOT / "art"
DEFAULT = ART / "world/kit/v1"
FAMILIES = "styles materials modules models pools landmarks generators"
VERSION = "jh-buildings-2"


def digest(data):
    return sha256(data).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def validate_png(path, size=None):
    require(path.stat().st_size <= 20 << 20, path.name, "PNG exceeds 20 MiB")
    data = path.read_bytes()
    require(data.startswith(b"\x89PNG\r\n\x1a\n"), path, "invalid PNG")
    offset = 8
    chunks = bytearray()
    info = None
    while offset + 12 <= len(data):
        n, typ = struct.unpack_from(">I4s", data, offset)
        end = offset + 8 + n
        require(
            end + 4 <= len(data)
            and zlib.crc32(data[offset + 4 : end]) == int.from_bytes(data[end : end + 4], "big"),
            path,
            "bad PNG chunk",
        )
        payload = data[offset + 8 : end]
        if typ == b"IHDR":
            require(info is None and n == 13, path, "bad image header")
            info = struct.unpack(">IIBBBBB", payload)
        elif typ == b"IDAT":
            chunks += payload
        elif typ in (b"acTL", b"tRNS"):
            raise ValueError(f"{path.name}: animated or transparent PNG")
        elif typ == b"IEND":
            break
        offset = end + 4
    require(info and chunks and typ == b"IEND", path, "incomplete PNG")
    w, h, bits, mode, compression, filters, interlace = info
    require(
        bits == 8
        and mode in (2, 6)
        and 0 < max(w, h) <= 2048
        and min(w, h) > 0
        and not (compression or filters or interlace),
        path,
        "use a non-interlaced RGB8 or opaque RGBA8 PNG",
    )
    if size:
        require((w, h) == size, path, f"expected {size[0]} x {size[1]} pixels")
    stride = (3 if mode == 2 else 4) * w + 1
    reader = zlib.decompressobj()
    raw = reader.decompress(chunks, h * stride + 1)
    require(reader.eof and len(raw) == h * stride, path, "invalid PNG scanlines")
    for y in range(h):
        f = raw[y * stride]
        require(f <= 4, path, "invalid PNG filter")
        if mode == 6:
            # All prior alpha samples must be 255, so no RGB reconstruction is needed.
            for x, a in enumerate(raw[y * stride + 4 : (y + 1) * stride : 4]):
                left, up = (255 if x else 0), (255 if y else 0)
                predicted = (0, left, up, (left + up) // 2, max(left, up))[f]
                require(a + predicted == 255, path, "transparent pixels are unsupported")
    return digest(data)


class Kit:
    def __init__(self, root=DEFAULT):
        self.path = Path(root)
        self.hashes = {}
        self.catalog = self.load("catalog.toml")
        c = self.catalog
        closed(c, "catalog", "schema revision " + FAMILIES)
        enum(c["schema"], ["jh.kit.v1"], "catalog.schema")
        self.revision = integer(c["revision"], "catalog.revision", 1)
        for family in FAMILIES.split():
            for k in sequence(c[family], "catalog." + family, 0, 2000, True):
                ident(k, family)
        self.materials = {k: self.path / "materials" / k / "albedo.png" for k in c["materials"]}
        for key in STARTER + SCENE_STARTER:
            base = "vegetation" if key in {"BARK", "FOLIAGE"} else "materials"
            self.materials[key] = ART / base / (key.lower() + ".png")
        self.materials["SOLID"] = None
        self.materials["VENDING_ELECTRIC"] = ART / "props/vending_machine/electric/front.png"

        from generators import GENERATORS

        self.building_generators = {}
        self.scene_generators = {}
        self.generators = self.entries("generators", "schema params_version shapes roofs slots")
        for name, g in self.generators.items():
            require(
                g["schema"] == "jh.generator.v1" and g["params_version"] == 1,
                name,
                "unsupported generator",
            )
            building = name in GENERATORS
            registry = self.building_generators if building else self.scene_generators
            registry[name] = g
            for roof in sequence(
                g["roofs"], name, int(building), len(ROOFS) if building else 0, True
            ):
                enum(roof, ROOFS, name)
            shapes = "rectangle polygon" if building else "port run patch reserve object point"
            for shape in sequence(g["shapes"], name, 1, distinct=True):
                enum(shape, shapes, name)
            for slot in sequence(g["slots"], name, distinct=True):
                ident(slot, name + ".slots")
        self.modules = self.entries("modules", "kind size_m mount materials", "/module")
        self.shapes = {}
        for name, m in self.modules.items():
            kind = enum(m["kind"], "panel glb shape", name)
            enum(m["mount"], "wall base roof", name)
            w, h, d = vector(m["size_m"], name)
            require(
                min(w, h) > 0 and (d == 0 if kind == "panel" else d > 0),
                name,
                "invalid module size",
            )
            for k in sequence(m["materials"], name, 1, 128, True):
                enum(k, self.materials, name)
            if kind == "panel":
                require(m["materials"] == [name] and m["mount"] == "wall", name, "invalid panel")
            elif kind == "shape":
                shape = self.load(f"modules/{name}/shape.toml")
                closed(shape, name, "resize pieces")
                for axis in sequence(shape["resize"], name, 0, 3, True):
                    enum(axis, "x y z", name)
                for piece in sequence(shape["pieces"], name, 1):
                    closed(piece, name, "min max primitive material")
                    enum(piece["primitive"], "box post8", name)
                    enum(piece["material"], m["materials"], name)
                    require(
                        all(
                            0 <= a < b <= 1
                            for a, b in zip(vector(piece["min"], name), vector(piece["max"], name))
                        ),
                        name,
                        "invalid shape bounds",
                    )
                self.shapes[name] = shape
        self.styles = self.entries(
            "styles", "district generator floors floor_m bay_m roof wall window"
        )
        for k, s in self.styles.items():
            enum(s["generator"], self.building_generators, k)
            enum(s["district"], DISTRICTS, k)
            integer(s["floors"], k, 1, 200)
            length(s["floor_m"], k, 2)
            length(s["bay_m"], k, 1, 6)
            enum(s["roof"], self.generators[s["generator"]]["roofs"], k)
            enum(s["wall"], self.materials, k)
            enum(s["window"], [m for m in self.modules if m.startswith("window_")], k)
        self.pools = self.entries("pools", "members")
        for k, p in self.pools.items():
            for member in sequence(p["members"], k, 1, 2000, True):
                enum(member, c["models"], k)
        self.palettes = {}
        for k in DISTRICTS:
            data = (ART / "styles" / (k + ".toml")).read_bytes()
            self.hashes["starter/" + k + ".toml"] = digest(data)
            t = tomllib.loads(data.decode())
            for key, n in (("walls", 6), ("accents", 5)):
                for v in sequence(t[key], k, n, n):
                    color(v, k)
            self.palettes[k] = t
        for k, path in self.materials.items():
            if path:
                self.hashes["albedo/" + k] = validate_png(path)
        sources = [*HERE.glob("*.py"), *(HERE / "generators").rglob("*.py")]
        self.hashes["code"] = digest(
            canonical(
                {
                    str(p.relative_to(HERE)): digest(p.read_bytes())
                    for p in sources
                    if not p.name.startswith("test_")
                }
            )
        )

    @property
    def trait_fields(self):
        from traits import read_catalog

        if not hasattr(self, "_trait_fields"):
            fields, self.trait_digest = read_catalog()
            self._trait_fields = fields
        return self._trait_fields

    def load(self, relative):
        blob = (self.path / relative).read_bytes()
        self.hashes[relative] = digest(blob)
        return tomllib.loads(blob.decode("utf-8"))

    def entries(self, category, fields, suffix=""):
        result = {}
        for key in self.catalog[category]:
            item = self.load(f"{category}/{key}{suffix}.toml")
            closed(item, key, "id " + fields)
            require(item["id"] == key, key, "mismatched asset ID")
            result[key] = item
        return result

    @lru_cache(maxsize=256)
    def model(self, category, key):
        enum(category, "models landmarks", "category")
        enum(key, self.catalog[category], "model")
        data = self.load(f"{category}/{key}/model.toml")
        closed(data, key, "id styles bounds_m parts entrances_m")
        require(data["id"] == key, key, "invalid model ID")
        for s in sequence(data["styles"], key, 1, 128, True):
            enum(s, self.styles, key)
        lo, hi = sequence(data["bounds_m"], key, 2, 2)
        require(
            all(a < b for a, b in zip(vector(lo, key), vector(hi, key))),
            key,
            "invalid model bounds",
        )
        for p in sequence(data["entrances_m"], key):
            vector(p, key)
        seen = set()
        for p in sequence(data["parts"], key, 1):
            closed(p, key, "id outer_m holes_m base_m height_m roof", "floors rise_m")
            require(ident(p["id"], key) not in seen, key, "duplicate part")
            seen.add(p["id"])
            outline(p, key)
            length(p["base_m"], key)
            length(p["height_m"], key, 0.001)
            enum(p["roof"], ROOFS, key)
            if "floors" in p:
                integer(p["floors"], key, 1)
            if "rise_m" in p:
                length(p["rise_m"], key, 0)
        no_overlap(data["parts"])
        return data

    @lru_cache(maxsize=256)
    def mesh(self, category, key, lod):
        enum(category, "modules models landmarks", "category")
        enum(key, self.catalog[category], "model")
        enum(lod, LODS, "lod")
        if category == "modules":
            m = self.modules[key]
            require(m["kind"] == "glb" and lod != "far", key, "no mesh for this module")
            w, h, d = m["size_m"]
            bounds = [[-w / 2, 0, 0], [w / 2, h, d]]
            allowed = m["materials"]
        else:
            bounds = self.model(category, key)["bounds_m"]
            allowed = self.materials
        relative = f"{category}/{key}/{lod}.glb"
        path = self.path / relative
        mesh = read_glb(path, allowed)
        self.hashes[relative] = digest(path.read_bytes())
        actual = mesh.bounds()
        require(
            all(
                a - 0.00101 <= b <= c <= d + 0.00101
                for a, b, c, d in zip(bounds[0], *actual, bounds[1])
            ),
            relative,
            "mesh outside declared bounds",
        )
        return mesh

    def validate_all(self):
        for key, m in self.modules.items():
            if m["kind"] == "glb":
                for lod in LODS[:2]:
                    self.mesh("modules", key, lod)
        for category in ("models", "landmarks"):
            for key in self.catalog[category]:
                for lod in LODS:
                    self.mesh(category, key, lod)


def shape_mesh(recipe, size, nominal):
    for axis, a, b in zip("xyz", size, nominal):
        require(
            a > 0 and (axis in recipe["resize"] or abs(a - b) < 1e-6),
            "shape",
            "unauthorized resize",
        )
    mesh = Mesh()
    offset = (-size[0] / 2, 0, 0)
    for piece in recipe["pieces"]:
        low, high = ([x * f + o for x, f, o in zip(size, piece[k], offset)] for k in ("min", "max"))
        cx, cy, cz = center = [(a + b) / 2 for a, b in zip(low, high)]
        w, h, d = delta = [b - a for a, b in zip(low, high)]
        mat = piece["material"]
        if piece["primitive"] == "box":
            mesh.box(center, delta, mat)
        else:
            for i in range(8):
                a, b = [(n + 0.5) * math.pi / 4 for n in (i, i + 1)]
                p, q = [(cx + w * 0.5 * math.cos(t), cz + d * 0.5 * math.sin(t)) for t in (a, b)]
                u = math.dist(p, q) / 2
                x, z = p
                y, t = q
                mesh.quad(
                    (y, low[1], t),
                    (x, low[1], z),
                    (x, high[1], z),
                    (y, high[1], t),
                    mat,
                    uv=((0, h / 2), (u, h / 2), (u, 0), (0, 0)),
                )
                for j in (0, 1):
                    level = (low, high)[j][1]
                    ends = [(x, level, z), (y, level, t)]
                    mesh.tri((cx, level, cz), *ends[:: 1 - 2 * j], mat)
    return mesh
