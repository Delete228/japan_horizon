"""Hardscape with no implicit lane transfers. GPL-3.0-only."""

from records import EPS, edges, require
from scene_geometry import FINISH, area, clip, intersects
from scene_surroundings_mesh import bank_face, face, solid, surface, triangles, up

PARAMS = "patch kind surface"
KINDS = "parking forecourt platform courtyard"


def _platform(ctx, tris, result):
    """Add tactile paint and a fascia along each adjoining rail edge."""
    for run in ctx.runs.values():
        if run.network != "rail":
            continue
        bed = ctx.carriers[run.id]["build"]["params"]["bed_m"]
        for left, right in zip(run.sections, run.sections[1:]):
            for i, sign in ((0, -1), (-1, 1)):
                a, b = left[i], right[i]
                de, dn = b[0] - a[0], b[1] - a[1]
                length = (de * de + dn * dn) ** 0.5

                def offset(p, d, x=sign * dn / length, y=-sign * de / length):
                    return (p[0] + d * x, p[1] + d * y)

                for tri in tris:
                    for p, q in edges(tri):
                        bank_face(result, (up(a, -bed), up(b, -bed)), (p, q), "#9CA4AA")
                # Clip the warning strip to the platform. Paint grants no new access.
                border = [offset(a, 0.25), offset(a, 0.55), offset(b, 0.55), offset(b, 0.25)]
                if area(border) < 0:
                    border.reverse()
                for tri in tris:
                    poly = clip(tri, border)
                    for j in range(2, len(poly)):
                        fragment = [poly[0], poly[j - 1], poly[j]]
                        if area(fragment) > EPS:
                            face(
                                result,
                                [up(v, 0.002) for v in fragment],
                                "SOLID",
                                "#EFBF54",
                                ("near", "mid"),
                            )


def draw(ctx, p, result):
    tris = triangles(ctx.patches[p["patch"]])
    path = result["id"] + ".build.params.patch"
    for key, other in ctx.results.items():
        if other is result:
            continue
        for s in other["surfaces"]:
            for tri in tris:
                proxy = solid(tri, -0.001, 0.001, "plaza")
                require(
                    not any(
                        intersects(proxy, solid(t, -0.001, 0.001, "surface"))
                        for t in s["triangles"]
                    ),
                    path,
                    f"overlapping surface with {key}",
                )
        for reserve in ctx.reserves.values():
            if reserve["owner"] == key and other["producer"]["id"] == "rail_v1":
                require(
                    not any(intersects(solid(t, -0.001, 0, "platform"), reserve) for t in tris),
                    path,
                    f"platform enters rail reserve {reserve['id']}",
                )
    result["surfaces"].append({"material": p["surface"], "triangles": tris, "kind": p["kind"]})
    color = "#CBC9B8" if p["kind"] == "platform" else "#FFFFFF"
    surface(result, tris, FINISH[p["surface"]], color)
    if p["kind"] == "platform":
        _platform(ctx, tris, result)
