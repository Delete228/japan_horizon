"""Seasonal cover over the supplied terrain. GPL-3.0-only."""

from records import enum, require
from scene_surroundings_mesh import surface, triangles

PARAMS = "patch kind state"
KINDS = "paddy upland orchard unknown"
COVER = {
    "dry": "#BDAB77",
    "flooded": "#739894",
    "planted": "#89A55D",
    "unknown": "#A49F77",
}


def validate(ctx, p, path):
    enum(p["state"], COVER, path + ".state")
    require(
        p["state"] != "flooded" or p["kind"] == "paddy",
        path + ".state",
        "only a paddy can be flooded",
    )


def draw(ctx, p, result):
    surface(result, triangles(ctx.patches[p["patch"]]), "SOLID", COVER[p["state"]], 0.004)
