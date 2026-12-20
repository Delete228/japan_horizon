"""Downward wall following the selected outer edge. GPL-3.0-only."""

from scene_surroundings_mesh import band, edge_strip

PARAMS = "run side height_m thickness_m"


def draw(ctx, p, result):
    sign = -1 if p["side"] == "left" else 1
    sections = edge_strip(ctx.runs[p["run"]], sign, p["thickness_m"])
    band(result, sections, -p["height_m"], 0, "CONCRETE", "#A6ACA6", "retaining")
