"""Bake a self-contained WebGL street review with the offline building generators.

SPDX-License-Identifier: GPL-3.0-only
"""

import argparse
import base64
import json
import struct
import zlib
from pathlib import Path

from kit import HERE, Kit
from make_art import portal
from mesh import rgb
from streets import VIEWS, scene

REVIEW = HERE / "review"
PROCEDURAL = {"paving", "asphalt", "water", "ground", "SOLID"}
VERTEX = struct.Struct("<5f3sx")


def encoded(data):
    return base64.b64encode(data).decode("ascii")


def pack(mesh):
    """Group triangles by material. Store RGB8 in the final word of each vertex."""
    blocks = []
    stream = bytearray()
    for (material, color), values in sorted(mesh.groups.items()):
        if not blocks or blocks[-1][0] != material:
            blocks.append([material, len(stream) // VERTEX.size, 0])
        blocks[-1][2] += len(values) // 5
        tint = rgb(color)
        for point in zip(*[iter(values)] * 5):
            stream += VERTEX.pack(*point, tint)
    return blocks, encoded(zlib.compress(stream, 3))


def bake(destination):
    kit = Kit()
    pages = []
    images = {}
    for key, (name, japanese, time, night, *views) in VIEWS.items():
        mesh, count = scene(key, kit)
        batches, data = pack(mesh)
        pages.append(
            {
                "key": key,
                "name": name,
                "japanese": japanese,
                "time": time,
                "night": night,
                "views": views,
                "buildings": count,
                "batches": batches,
                "data": data,
            }
        )
        for material, _, _ in batches:
            if material in images or material in PROCEDURAL:
                continue
            image = portal() if material == "portal" else kit.materials[material].read_bytes()
            images[material] = "data:image/png;base64," + encoded(image)
        print(f"{name}: {count} buildings, {len(mesh):,} triangles")
    template = (REVIEW / "index.html").read_text(encoding="utf-8")
    script = (REVIEW / "viewer.js").read_text(encoding="utf-8")
    payload = json.dumps({"images": images, "pages": pages}, separators=(",", ":"))
    html = template.replace("/*VIEWER*/", script).replace("/*SCENES*/", payload)
    destination.parent.mkdir(exist_ok=True, parents=True)
    destination.write_text(html, encoding="utf-8")
    print(f"Wrote {destination} ({destination.stat().st_size:,} bytes)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    bake(parser.parse_args().destination)
