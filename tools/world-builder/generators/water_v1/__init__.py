"""Static water and exposed banks, with no wheel support. GPL-3.0-only."""

from records import edges
from scene_surroundings_mesh import bank_face, surface, triangles

PARAMS = "patch kind"
KINDS = "river canal lake sea irrigation"


def draw(ctx, p, result):
    patch = ctx.patches[p["patch"]]
    surface(result, triangles(patch), "SOLID", "#598B9A")
    outline = set()
    for tri in patch["triangles"]:
        for a, b in edges(tri):
            if (b, a) in outline:
                outline.remove((b, a))
            else:
                outline.add((a, b))
    result["banks_m"] = [[patch["vertices_m"][i] for i in pair] for pair in sorted(outline)]
    for other in ctx.results.values():
        if other["producer"]["id"] != "terrain_v1":
            continue
        for ground in other["surfaces"]:
            for tri in ground["triangles"]:
                for edge in edges(tri):
                    for bank in result["banks_m"]:
                        bank_face(result, bank, edge, "#808B7F")
