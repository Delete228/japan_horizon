# SPDX-License-Identifier: GPL-3.0-only

from generators.crossing_v1 import outside_road
from records import require
from scene_geometry import local, surface


def validate(obj, ctx):
    p = obj["build"]["params"]
    if p["kind"] != "stairs":
        return
    path = obj["id"] + ".build.params"
    run = ctx.runs[p["run"]]
    require(
        len(run.samples) == 2
        and abs(run.start["at_m"][2] - run.end["at_m"][2]) >= p["steps"] * 0.001
        and run.length >= p["steps"] * 0.001,
        path + ".steps",
        "expected a straight flight with a rise",
    )
    for port in (run.start, run.end):
        require(
            any(
                other is not run and port in (other.start, other.end) for other in ctx.runs.values()
            ),
            path + ".run",
            "disconnected stair at " + port["id"],
        )


def draw(obj, ctx, result):
    p = obj["build"]["params"]
    run = ctx.runs[p["run"]]
    origin = result["origin_m"]
    triangles = []
    if p["kind"] == "stairs":
        steps = p["steps"]
        for i in range(steps):
            a, b = (i * run.length / steps, (i + 1) * run.length / steps)
            l, r = run.point(a, -run.width(a) / 2), run.point(a, run.width(a) / 2)
            u, v = run.point(b, -run.width(b) / 2), run.point(b, run.width(b) / 2)
            base = [(x, y, z - 0.16) for x, y, z in (l, r, u, v)]
            if l[2] < u[2]:
                c, d = (*l[:2], u[2]), (*r[:2], v[2])
                face = (l, r, d, c)
                l, r = c, d
            else:
                c, d = (*u[:2], l[2]), (*v[:2], r[2])
                face = (u, v, d, c)
                u, v = c, d
            triangles.extend(([l, r, v], [l, v, u]))
            for top, bottom in (
                ([l, r, v], [base[0], base[1], base[3]]),
                ([l, v, u], [base[0], base[3], base[2]]),
            ):
                result["obstacles"].append(
                    {
                        "kind": "stair",
                        "outer_m": [p[:2] for p in top],
                        "bottom_m": min(p[2] for p in bottom),
                        "top_m": max(p[2] for p in top),
                        "lower_m": [p[2] for p in bottom],
                        "upper_m": [p[2] for p in top],
                    }
                )
            for mesh in result["geometry"].values():
                for strip in (
                    (l, u, base[2], base[0]),
                    (r, v, base[3], base[1]),
                    (base[0], base[2], base[3], base[1]),
                ):
                    mesh.quad(*(local(origin, t) for t in strip), "CONCRETE", "#8B8C8B")
                mesh.quad(*(local(origin, t) for t in face), "CONCRETE", "#8B8C8B")
    else:
        triangles = [piece for tri in run.triangles for piece in outside_road(ctx, run.id, tri)]
    result["surfaces"].append(
        {
            "run": run.id,
            "network": "walk",
            "material": "sidewalk",
            "kind": p["kind"],
            "triangles": triangles,
        }
    )
    for mesh in result["geometry"].values():
        surface(mesh, origin, triangles, "SIDEWALK")
