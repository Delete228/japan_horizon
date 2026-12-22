# SPDX-License-Identifier: GPL-3.0-only
"""Stream the published Building Studio triangle groups into a local game map."""

from collections import deque
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import zlib

import studio_store as studio


HEADER = struct.Struct("<8sIIII")
MODEL = struct.Struct("<5fIII")
CUT = struct.Struct("<7f")
LOD = struct.Struct("<III")
GROUP = struct.Struct("<64s3fI")
LEVELS = ("near", "mid", "far")
MAX_MAP = 4 << 30
MAX_SECTION = 16 << 20
MAX_PACKED = 17 << 20
ART = Path(__file__).resolve().parents[2]/"art"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def materials(textures):
    """Only refer to texture keys whose pinned albedo ships with this client kit."""
    for name, digest in textures.items():
        require(re.fullmatch("[a-zA-Z][a-zA-Z0-9_]{0,62}", name), "Invalid Studio material name")
        if name == "VENDING_ELECTRIC":
            path = ART/"props"/"vending_machine"/"electric"/"front.png"
        elif name.isupper():
            folder = "vegetation" if name in ("BARK", "FOLIAGE") else "materials"
            path = ART/folder/(name.lower()+".png")
        else:
            path = ART/"world"/"kit"/"v1"/"materials"/name/"albedo.png"
        require(path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest,
                "Studio texture differs from the game kit: "+name)
    return set(textures) | {"SOLID"}


def groups(blob, allowed):
    """Match mesh.glb_bytes and studio_mesh.js. Copy interleaved f32 XYZ/UV without conversion."""
    require(len(blob) >= 28, "Truncated Studio GLB")
    magic, version, size, length, kind = struct.unpack_from("<4sIII4s", blob)
    end = 20+length
    require((magic, version, size, kind) == (b"glTF", 2, len(blob), b"JSON")
            and end % 4 == 0 and end+8 < size and length <= 4 << 20
            and struct.unpack_from("<I4s", blob, end) == (size-end-8, b"BIN\0"),
            "Invalid Studio GLB header")
    doc = json.loads(blob[20:end])
    data = memoryview(blob)[end+8:]
    require(doc["asset"]["generator"] == "Japan Horizon building kit v1"
            and doc["asset"]["version"] == "2.0" and doc["scene"] == 0
            and doc["nodes"] == [{"mesh": 0}] and doc["scenes"] == [{"nodes": [0]}]
            and doc["buffers"] == [{"byteLength": len(data)}] and len(doc["meshes"]) == 1
            and not any(k in doc for k in ("animations", "extensionsRequired", "skins", "images", "textures")),
            "Expected one published static Studio mesh")
    parts = doc["meshes"][0]["primitives"]
    require(0 < len(parts) == len(doc["bufferViews"]) == len(doc["materials"])
            and 2*len(parts) == len(doc["accessors"])
            and len(data)+len(parts)*GROUP.size <= MAX_SECTION, "Invalid Studio LOD size")
    output = bytearray()
    offset, radius = 0, 0.
    for i, part in enumerate(parts):
        view = doc["bufferViews"][i]
        pos, uv = doc["accessors"][2*i:2*i+2]
        mat = doc["materials"][i]
        tint = mat["pbrMetallicRoughness"]["baseColorFactor"]
        name = mat["name"]
        require(name in allowed and len(tint) == 4 and tint[3] == 1
                and all(0 <= c <= 1 for c in tint) and mat.get("alphaMode", "OPAQUE") == "OPAQUE",
                "Invalid or missing Studio material")
        count = pos["count"]
        require(type(count) is int and count > 0 and count % 3 == 0
                and part == {"material": i, "attributes": {"POSITION": 2*i, "TEXCOORD_0": 2*i+1}}
                and view["byteStride"] == 20 and view["buffer"] == 0 and view["byteOffset"] == offset
                and view["byteLength"] == count*20 and offset+count*20 <= len(data)
                and pos["type"] == "VEC3" and pos.get("byteOffset", 0) == 0
                and uv["type"] == "VEC2" and uv["byteOffset"] == 12
                and all(a["bufferView"] == i and a["count"] == count and a["componentType"] == 5126
                        and "sparse" not in a and not a.get("normalized") for a in (pos, uv)),
                "Invalid Studio triangle layout")
        low, high = pos["min"], pos["max"]
        require(len(low) == len(high) == 3 and all(-4096 <= lo <= hi <= 4096 for lo, hi in zip(low, high)),
                "Invalid Studio position bounds")
        radius = max(radius, math.hypot(max(abs(low[0]), abs(high[0])), max(abs(low[2]), abs(high[2]))))
        output.extend(GROUP.pack(name.encode("ascii"), *tint[:3], count))
        output.extend(data[offset:offset+count*20])
        offset += count*20
    require(offset == len(data), "Invalid Studio vertex data")
    return output, offset//20, radius


def compress(root, digest, allowed):
    blob = studio.serve(root, dict(digest=digest, kind="glb"))
    try:
        raw, count, radius = groups(blob, allowed)
    except (KeyError, IndexError, TypeError, AttributeError, OverflowError, RecursionError) as error:
        raise ValueError("Invalid Studio mesh layout") from error
    packed = zlib.compress(raw, 3)
    require(len(packed) <= MAX_PACKED, "Studio LOD exceeds the compressed size limit")
    return packed, len(raw), count, radius


def compressed(root, models, allowed):
    """Keep a bounded window of LODs in flight. Always write the sorted owner order."""
    pending = deque()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for owner in sorted(models):
            for level in LEVELS:
                pending.append(pool.submit(compress, root, models[owner][level], allowed))
                if len(pending) == 6:
                    yield pending.popleft().result()
        while pending:
            yield pending.popleft().result()


def position(x, y, z, yaw):
    require(-4096 <= x <= 4096 and -4096 <= z <= 4096 and -500 <= y <= 5000
            and abs(yaw) <= 6.29, "Invalid Studio placement")


def write(stream, root, core, kit, placements):
    """Reserve the index, stream each payload once, then fill in its sizes and checksum."""
    models = kit["models"]
    allowed = materials(kit["textures"])
    cuts = sum(len(p[-1]) for p in placements.values())
    length = len(models)*(MODEL.size+len(LEVELS)*LOD.size)+cuts*CUT.size
    require(models.keys() == placements.keys() and len(models) <= 64000 and cuts <= 64000
            and max(len(core), length) <= MAX_SECTION, "Studio index exceeds the district budget")
    stream.seek(HEADER.size)
    stream.write(core)
    stream.seek(length, 1)
    index = bytearray()
    levels = compressed(root, models, allowed)
    try:
        for owner in sorted(models):
            x, y, z, yaw, first, count, boxes = placements[owner]
            position(x, y, z, yaw)
            require(len(boxes) <= 4096, "Too many clearance cuts in one building")
            radius = 0.
            descriptors = bytearray()
            for _ in LEVELS:
                packed, size, vertices, extent = next(levels)
                radius = max(radius, extent)
                descriptors.extend(LOD.pack(len(packed), size, vertices))
                require(stream.tell()+len(packed) <= MAX_MAP, "Game map exceeds 4 GiB")
                stream.write(packed)
            require(radius+0.1 <= 2048, "Studio model radius exceeds the district budget")
            index.extend(MODEL.pack(x, y, z, yaw, radius+0.1, first, count, len(boxes)))
            for box in boxes:
                position(*box[:3], box[6])
                require(all(0 < h <= 512 for h in box[3:6]), "Invalid clearance cut")
                index.extend(CUT.pack(*box))
            index.extend(descriptors)
    finally:
        levels.close()
    require(len(index) == length, "Invalid Studio index length")
    stream.seek(0)
    stream.write(HEADER.pack(b"JHMAP002", len(core), length, zlib.crc32(index), len(models)))
    stream.seek(len(core), 1)
    stream.write(index)
