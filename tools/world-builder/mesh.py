"""Static triangles in local GLB axes. UV origins are at the top left."""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path
from types import MappingProxyType


def hex_color(value):
    return f"#{value:06X}" if isinstance(value, int) else value.upper()


def rgb(value):
    return bytes.fromhex(hex_color(value)[1:])


def tint(a, b):
    return "#" + bytes((x * y + 127) // 255 for x, y in zip(rgb(a), rgb(b))).hex().upper()


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def unit(v):
    length = math.hypot(*v)
    return tuple(x / length for x in v)


def transform(origin, tangent):
    x, _, z = tangent
    ox, oy, oz = origin
    return lambda a, b, c: (ox + x * a - z * c, oy + b, oz + z * a + x * c)


class Mesh:
    """One array of x,y,z,u,v per material and tint. No graphics context required."""

    def __init__(self):
        self.groups = {}

    def __len__(self):
        return sum(len(v) for v in self.groups.values()) // 15

    def tri(self, a, b, c, material="SOLID", color="#FFFFFF", uv=None):
        buf = self.groups.setdefault((material, hex_color(color)), [])
        u, v, w = uv if uv is not None else ((0, 1), (1, 1), (1, 0))
        buf.extend((*a, *u, *b, *v, *c, *w))

    def quad(self, a, b, c, d, material="SOLID", color="#FFFFFF", uv=None):
        u, v, w, t = uv if uv is not None else ((0, 1), (1, 1), (1, 0), (0, 0))
        self.tri(a, b, c, material, color, (u, v, w))
        self.tri(a, c, d, material, color, (u, w, t))

    def box(self, center, size, material="SOLID", color="#FFFFFF", pitch=2.0):
        self._cuboid(center, size, material, color, pitch, ((1, 0, 0), (0, 1, 0), (0, 0, 1)))

    def _cuboid(self, center, size, material, color, pitch, axes):
        half = [tuple(c * s / 2 for c in ax) for ax, s in zip(axes, size)]
        for i in range(3):
            j, k = (i + 1) % 3, (i + 2) % 3
            w, h = size[j] / pitch, size[k] / pitch
            for sign in (-1, 1):
                pts = [
                    tuple(
                        p + sign * n + sign * s * r + t * u
                        for p, n, r, u in zip(center, half[i], half[j], half[k])
                    )
                    for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))
                ]
                self.quad(*pts, material, color, ((0, h), (w, h), (w, 0), (0, 0)))

    def beam(self, a, b, width, material="SOLID", color="#FFFFFF"):
        d = math.dist(a, b)
        if d < 1e-8:
            return
        y = tuple((r - l) / d for l, r in zip(a, b))
        x = unit(cross(y, (0, 0, 1) if abs(y[2]) < 0.95 else (0, 1, 0)))
        self._cuboid(
            tuple((l + r) / 2 for l, r in zip(a, b)),
            (width, d, width),
            material,
            color,
            2,
            (x, y, cross(x, y)),
        )

    def add(self, other, origin=(0, 0, 0), tangent=(1, 0, 0), color="#FFFFFF"):
        place = transform(origin, tangent)
        for (mat, col), values in other.groups.items():
            key = mat, col if color == "#FFFFFF" else tint(col, color)
            buf = self.groups.setdefault(key, [])
            for x, y, z, u, v in zip(*[iter(values)] * 5):
                buf.extend((*place(x, y, z), u, v))

    def bounds(self):
        if not self.groups:
            raise ValueError("geometry: empty mesh")
        return [[op(op(v[i::5]) for v in self.groups.values()) for i in range(3)] for op in (min, max)]

    def batches(self):
        return [
            dict(material=key[0], color=key[1], vertices=[round(x, 6) for x in values])
            for key, values in sorted(self.groups.items())
        ]


def linear(c):
    v = c / 255
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def glb_bytes(mesh):
    """Export an opaque self-contained geometry file, retaining the kit material IDs."""
    if not mesh:
        raise ValueError("geometry: cannot export an empty model")
    data = bytearray()
    views, accessors, materials, primitives = [], [], [], []
    for (mat, color), values in sorted(mesh.groups.items()):
        if len(values) % 15 or not all(map(math.isfinite, values)):
            raise ValueError("geometry: invalid vertices")
        start = len(data)
        data.extend(struct.pack(f"<{len(values)}f", *values))
        views.append(
            dict(buffer=0, byteOffset=start, byteLength=len(values) * 4, byteStride=20, target=34962)
        )
        base = dict(bufferView=len(views) - 1, componentType=5126, count=len(values) // 5)
        attrs = dict(POSITION=len(accessors), TEXCOORD_0=len(accessors) + 1)
        # Compute bounds from the serialized floats, including rounding to float32.
        points = list(struct.iter_unpack("<5f", data[start:]))
        dims = [[op(v[i] for v in points) for i in range(3)] for op in (min, max)]
        accessors.append(dict(**base, type="VEC3", min=dims[0], max=dims[1]))
        accessors.append(dict(**base, type="VEC2", byteOffset=12))
        primitives.append(dict(attributes=attrs, material=len(materials)))
        materials.append(
            dict(
                name=mat,
                doubleSided=True,
                pbrMetallicRoughness=dict(
                    baseColorFactor=[*(linear(c) for c in rgb(color)), 1],
                    metallicFactor=0,
                    roughnessFactor=1,
                ),
            )
        )
    doc = dict(
        asset={"version": "2.0", "generator": "Japan Horizon building kit v1"},
        scenes=[dict(nodes=[0])],
        scene=0,
        nodes=[dict(mesh=0)],
        meshes=[dict(primitives=primitives)],
        buffers=[dict(byteLength=len(data))],
        bufferViews=views,
        accessors=accessors,
        materials=materials,
    )
    info = json.dumps(doc, separators=(",", ":"), allow_nan=False).encode()
    info += b" " * (-len(info) % 4)
    return (
        struct.pack("<4sIII4s", b"glTF", 2, len(data) + len(info) + 28, len(info), b"JSON")
        + info
        + struct.pack("<I4s", len(data), b"BIN\0")
        + data
    )


def write_glb(path, mesh):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(glb_bytes(mesh))


def read_glb(path, allowed):
    """Read bounded, baked triangle meshes with indexed or sequential primitives."""
    try:
        if path.stat().st_size > (16 << 20):
            raise ValueError("GLB exceeds 16 MiB")
        raw = path.read_bytes()
        magic, version, size, length, kind = struct.unpack_from("<4sIII4s", raw)
        if (magic, version, size, kind) != (b"glTF", 2, len(raw), b"JSON"):
            raise ValueError("invalid GLB header")
        doc = json.loads(raw[20 : 20 + length])
        count, kind = struct.unpack_from("<I4s", raw, 20 + length)
        data = memoryview(raw)[28 + length :]
        if (
            len(data) != count
            or kind != b"BIN\0"
            or len(doc["buffers"]) != 1
            or "uri" in doc["buffers"][0]
            or doc["asset"]["version"] != "2.0"
            or any(
                doc.get(k) for k in ("animations", "skins", "images", "textures", "extensionsRequired")
            )
        ):
            raise ValueError("expected one static embedded buffer without images")
        if doc["buffers"][0]["byteLength"] not in range(count - 3, count + 1):
            raise ValueError("incorrect buffer size")

        def lookup(items, i):
            if type(i) is not int or i < 0:
                raise ValueError("invalid GLB index")
            return items[i]

        def array(i, kind):
            a = lookup(doc["accessors"], i)
            view = lookup(doc["bufferViews"], a["bufferView"])
            t = a["componentType"]
            if (
                a["type"] != kind
                or view["buffer"] != 0
                or "sparse" in a
                or t not in ((5121, 5123, 5125) if kind == "SCALAR" else (5126,))
            ):
                raise ValueError("use float positions and UVs and unsigned indices")
            fmt = struct.Struct(
                "<"
                + {"SCALAR": {5121: "B", 5123: "H", 5125: "I"}.get(t), "VEC2": "2f", "VEC3": "3f"}[kind]
            )
            offset, start = a.get("byteOffset", 0), view.get("byteOffset", 0)
            stride = view.get("byteStride", fmt.size)
            total = a["count"]
            if (
                not 1 <= total <= 800000
                or stride < fmt.size
                or start < 0
                or offset < 0
                or start + view["byteLength"] > len(data)
                or offset + (total - 1) * stride + fmt.size > view["byteLength"]
            ):
                raise ValueError("invalid GLB accessor bounds")
            return [fmt.unpack_from(data, start + offset + n * stride) for n in range(total)]

        result = Mesh()
        scene = lookup(doc["scenes"], doc.get("scene", 0))
        for idx in scene["nodes"]:
            node = lookup(doc["nodes"], idx)
            if set(node) - {"mesh", "name", "extras"}:
                raise ValueError("bake GLB node transforms and flatten the scene")
            for p in lookup(doc["meshes"], node["mesh"])["primitives"]:
                mat = lookup(doc["materials"], p["material"])
                key = mat["name"]
                if (
                    key not in allowed
                    or p.get("mode", 4) != 4
                    or mat.get("alphaMode", "OPAQUE") != "OPAQUE"
                    or p.get("targets")
                    or p.get("extensions")
                ):
                    raise ValueError(f"unsupported primitive or material {key}")
                rgba = mat.get("pbrMetallicRoughness", {}).get("baseColorFactor", [1] * 4)
                if len(rgba) != 4 or rgba[-1] != 1 or not all(0 <= c <= 1 for c in rgba):
                    raise ValueError("invalid material color")
                tint_rgb = bytes(
                    round(255 * (c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055))
                    for c in rgba[:3]
                )
                buf = result.groups.setdefault((key, "#" + tint_rgb.hex().upper()), [])
                attrs = p["attributes"]
                pts = array(attrs["POSITION"], "VEC3")
                uv = (
                    [(0, 0)] * len(pts)
                    if key == "SOLID" and "TEXCOORD_0" not in attrs
                    else array(attrs["TEXCOORD_0"], "VEC2")
                )
                indices = (
                    [i for (i,) in array(p["indices"], "SCALAR")] if "indices" in p else range(len(pts))
                )
                if len(uv) != len(pts) or len(indices) % 3 or len(result) * 3 + len(indices) > 800000:
                    raise ValueError("invalid triangle count or UV length")
                for i in indices:
                    buf.extend((*pts[i], *uv[i]))
        if not result or not all(math.isfinite(x) for v in result.groups.values() for x in v):
            raise ValueError("empty or non-finite mesh")
        result.groups = MappingProxyType({k: tuple(v) for k, v in result.groups.items()})
        return result
    except (OSError, ValueError, KeyError, IndexError, TypeError, struct.error, OverflowError) as error:
        raise ValueError(f"{path.parent.name}/{path.name}: invalid GLB ({error})") from error
