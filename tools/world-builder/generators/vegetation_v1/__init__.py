"""Place only the supplied slots. Scale trees around the center of the planting.

SPDX-License-Identifier: GPL-3.0-only
"""

from records import closed, ident, length, require, sequence, vector
from scene_geometry import height, mm
from scene_surroundings_mesh import instance, surface, triangles

PARAMS = "patch kind slots"
KINDS = "evergreen_broadleaf deciduous_broadleaf evergreen_conifer deciduous_conifer bamboo mixed grass unknown"


def validate(ctx, p, path):
    tris = triangles(ctx.patches[p["patch"]])
    seen = set()
    for i, slot in enumerate(sequence(p["slots"], path + ".slots", 0, 2048)):
        key = f"{path}.slots[{i}]"
        closed(slot, key, "id at_m height_m crown_m")
        id_ = ident(slot["id"], key + ".id")
        require(id_ not in seen, key + ".id", "duplicate planting slot")
        seen.add(id_)
        for field in ("height_m", "crown_m"):
            length(slot[field], key + "." + field, 0.001)
        e, n, u = vector(slot["at_m"], key + ".at_m", limit=1e9)
        require(
            any((z := height(t, e, n)) is not None and mm(z) == u for t in tris),
            key + ".at_m",
            "planting base must lie on the patch",
        )


def draw(ctx, p, result):
    color = "#BCD2A3" if p["kind"] != "unknown" else "#D1CAAB"
    surface(result, triangles(ctx.patches[p["patch"]]), "GRASS", color, 0.004)
    if p["kind"] in ("grass", "unknown"):
        return
    family = p["kind"].split("_")[-1]
    for slot in sorted(p["slots"], key=lambda s: s["id"]):
        purpose = f"placement/{slot['id']}/model"
        model = (
            ctx.pick(ctx.objects[result["id"]], purpose, ("broadleaf_01", "conifer_01"))
            if family == "mixed"
            else family + "_01"
        )
        result["choices"][purpose] = model
        d = slot["crown_m"]
        instance(ctx, result, model, slot["at_m"], size=(d, slot["height_m"], d))
