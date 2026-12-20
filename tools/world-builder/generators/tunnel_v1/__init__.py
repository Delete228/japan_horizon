"""An open-ended lining extruded along the finished carrier. GPL-3.0-only."""

from itertools import pairwise

from scene_surroundings_mesh import band, edge_strip, solid

PARAMS = "carrier clear_height_m side_margin_m lining_m"


def draw(ctx, p, result):
    run = ctx.runs[p["carrier"]]
    height, margin, lining = p["clear_height_m"], p["side_margin_m"], p["lining_m"]
    bed = ctx.carriers[p["carrier"]]["build"]["params"].get("bed_m", 0)
    result["carrier"] = run.id
    result["carrier_id"] = ctx.carriers[run.id]["id"]
    result["excavation"] = []
    result["portals"] = [run.start["id"], run.end["id"]]
    # Preserve every transverse cut so the soffit matches the carrier across bends.
    left, right = (edge_strip(run, sign, margin + lining) for sign in (-1, 1))
    rows = [[l[0], *row, r[1]] for row, l, r in zip(run.sections, left, right)]
    for i, (a, b) in enumerate(pairwise(zip(*rows))):
        strip = list(zip(a, b))
        band(result, strip, height, height + lining, "CONCRETE", "#BCC3C3", "ceiling")
        band(
            result,
            strip,
            -bed - lining,
            -bed,
            "CONCRETE",
            "#949B9E",
            "foundation",
            lid=i in (0, len(rows[0]) - 2),
        )
        for (u, v), (w, x) in pairwise(strip):
            for tri in ((u, v, x), (u, x, w)):
                result["excavation"].append(
                    solid(tri, -bed - lining, height + lining, "excavation")
                )
    for sign in (-1, 1):
        inner = edge_strip(run, sign, margin)
        outer = left if sign < 0 else right
        wall = [(o[0], i[0]) if sign < 0 else (i[1], o[1]) for i, o in zip(inner, outer)]
        # The guide stripe is part of the lining so the full opening stays clear.
        band(result, wall, -bed, height, "CONCRETE", "#CDD0C6", "lining", lods=("far",))
        for lo, hi, mat, tint in (
            (-bed, height * 0.16, "CONCRETE", "#707D81"),
            (height * 0.16, height * 0.22, "SOLID", "#E7A448"),
            (height * 0.22, height * 0.84, "CONCRETE", "#CDD0C6"),
            (height * 0.84, height * 0.88, "SOLID", "#FFF0C9"),
            (height * 0.88, height, "CONCRETE", "#9CAAAD"),
        ):
            band(result, wall, lo, hi, mat, tint, lods=("near", "mid"))
