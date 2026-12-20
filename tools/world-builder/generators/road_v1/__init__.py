# SPDX-License-Identifier: GPL-3.0-only

from scene_geometry import FINISH, surface


def draw(obj, ctx, result):
    p = obj["build"]["params"]
    run = ctx.runs[p["run"]]
    result["surfaces"].append(
        {
            "run": run.id,
            "network": "road",
            "material": p["surface"],
            "triangles": run.triangles,
            "lanes": run.lanes,
            "class": p["class"],
        }
    )
    for mesh in result["geometry"].values():
        surface(mesh, result["origin_m"], run.triangles, FINISH[p["surface"]], "#B7B7C1")
