"""Exterior steel stairs in wall-local meters. Positive Z points out of the wall.

SPDX-License-Identifier: GPL-3.0-only
"""

from itertools import accumulate, pairwise
from math import ceil, cos, pi, sin, sqrt

from mesh import Mesh

# Full mounts include the wall connection, inclined rails and platform posts.
SIZE = {"spiral": (2.2, 2.4), "switchback": (4.4, 2.1)}
STEEL = "#445263"
ZINC = "#A7B5BF"
RAIL = "#D88C43"
GUARD = 1.02
DETAILED_STORIES = 24
LANDING_CLEARANCE = 2.06


def _door(mesh, x, y, detailed):
    """A flush upper landing door is visual only. It adds no ground entry socket."""
    if detailed:
        mesh.box((x, y + 1.02, 0.026), (1.01, 2.04, 0.05), "METAL", STEEL)
    front = 0.054 if detailed else 0.025
    mesh.quad(
        (x - 0.45, y, front),
        (x + 0.45, y, front),
        (x + 0.45, y + 1.98, front),
        (x - 0.45, y + 1.98, front),
        "door_02",
    )


def _rail(mesh, start, end, detailed):
    """Handrail over a straight section of a landing or stair."""
    x, y, z = start
    u, v, w = end
    if not detailed:
        # Broad strips retain the outline from a distance without thin tube geometry.
        mesh.quad(
            (x, y + 0.88, z), (u, v + 0.88, w), (u, v + GUARD, w), (x, y + GUARD, z), "METAL", RAIL
        )

        def post(t, h):
            return (x + (u - x) * t, y + (v - y) * t + h, z + (w - z) * t)

        for a, b in ((0, 0.04), (0.96, 1)):
            mesh.quad(post(a, 0), post(b, 0), post(b, 0.88), post(a, 0.88), "METAL", STEEL)
        return
    mesh.beam((x, y + GUARD, z), (u, v + GUARD, w), 0.054, "METAL", RAIL)
    mesh.beam((x, y + 0.52, z), (u, v + 0.52, w), 0.038, "METAL", STEEL)
    for t in (0, 0.5, 1):
        a, b, c = x + (u - x) * t, y + (v - y) * t, z + (w - z) * t
        mesh.beam((a, b, c), (a, b + GUARD, c), 0.047, "METAL", STEEL)


def _flight(mesh, x0, x1, z, bottom, top, detailed):
    """One straight run. The other flight reverses X on the far lane."""
    rise = top - bottom
    if detailed:
        n = max(6, ceil(rise / 0.19))
        for i in range(n):
            x = x0 + (x1 - x0) * (i + 0.5) / n
            y = bottom + rise * (i + 1) / n
            mesh.box((x, y - 0.037, z), (abs(x1 - x0) / n, 0.074, 0.89), "METAL", ZINC)
    else:
        mesh.quad(
            (x0, bottom, z - 0.45),
            (x0, bottom, z + 0.45),
            (x1, top, z + 0.45),
            (x1, top, z - 0.45),
            "METAL",
            ZINC,
        )
    for side in (-0.43, 0.43):
        a, b = (x0, bottom, z + side), (x1, top, z + side)
        mesh.beam((x0, max(0.066, bottom), z + side), b, 0.126, "METAL", STEEL)
        _rail(mesh, a, b, detailed)


def _switchback(mesh, levels, detailed):
    # The outer flight climbs to the right, the inner one returns to the door.
    high = levels[-1]
    for x in (0.12, 0.99, 3.41, 4.28):
        for z in (0.13, 1.97):
            end = high if x < 2 else (high + levels[-2]) / 2
            mesh.box((x, end / 2, z), (0.105, end, 0.105), "METAL", STEEL)
            if detailed:
                mesh.box((x, 0.045, z), (0.21, 0.09, 0.21), "METAL", ZINC)
    for i, (bottom, top) in enumerate(pairwise(levels)):
        half = (bottom + top) / 2
        for x, y in ((3.85, half), (0.55, top)):
            mesh.box((x, y - 0.078, 1.05), (0.98, 0.156, 1.98), "METAL", STEEL)
            if detailed:
                mesh.box((x, y - 0.022, 1.05), (1, 0.05, 2), "METAL", ZINC)
            _rail(mesh, (x - 0.43, y, 1.97), (x + 0.43, y, 1.97), detailed)
        _door(mesh, 0.55, top, detailed)
        _rail(mesh, (0.12, top, 0.13), (0.12, top, 1.97), detailed)
        _rail(mesh, (4.28, half, 1.97), (4.28, half, 0.13), detailed)
        _rail(mesh, (4.28, half, 0.13), (3.42, half, 0.13), detailed)
        _flight(mesh, 1.04, 3.36, 1.54, bottom, half, detailed)
        _flight(mesh, 3.36, 1.04, 0.56, half, top, detailed)
        if detailed:
            previous_half = (levels[i - 1] + bottom) / 2 if i else 0
            for x, low, y in ((0.12, bottom, top), (4.28, previous_half, half)):
                mesh.beam((x, low + 0.04, 0.13), (x, y - 0.16, 1.97), 0.068, "METAL", STEEL)
    # Close the unused opening above the last return flight.
    _rail(mesh, (0.98, high, 1.11), (0.98, high, 1.97), detailed)


def _spiral(mesh, levels, detailed):
    # Leave the wall-facing quarter of each turn for a level exit and landing.
    x, z, r = 1.1, 1.3, 0.98
    half = r / sqrt(2)
    mast = levels[-1] + GUARD
    mesh.box((x, mast / 2, z), (0.17, mast, 0.17), "METAL", STEEL)
    mesh.box((x, 0.04, z), (0.34, 0.08, 0.34), "METAL", ZINC)

    def point(angle, y, radius):
        return (x + cos(angle) * radius, y, z + sin(angle) * radius)

    for bottom, top in pairwise(levels):
        _door(mesh, x, top, detailed)
        mesh.box(
            (x, top - 0.065, (z - half + 0.05) / 2),
            (2 * half, 0.13, z - half - 0.05),
            "METAL",
            STEEL,
        )
        a, b, c = (x - half, top, z - half), (x + half, top, z - half), (x, top, z)
        mesh.tri(a, c, b, "METAL", ZINC)
        for side in (-half, half):
            _rail(mesh, (x + side, top, 0.08), (x + side, top, z - half), detailed)
            if detailed:
                mesh.beam(
                    (x + side, top - 0.68, 0.1),
                    (x + side, top - 0.1, z - half),
                    0.07,
                    "METAL",
                    STEEL,
                )
                mesh.beam(
                    (x + side, top - 0.035, z - half), (x, top - 0.035, z), 0.07, "METAL", STEEL
                )
        n = max(12, ceil((top - bottom) / 0.185)) if detailed else 9
        for i in range(n):
            angle = -pi / 4 + 1.5 * pi * i / n
            end = angle + 1.5 * pi / n
            low = bottom + (top - bottom) * i / n
            high = bottom + (top - bottom) * (i + 1) / n
            start = high if detailed else low
            inner, outer = point(angle, start, 0.075), point(angle, start, r)
            tip, root = point(end, high, r), point(end, high, 0.075)
            mesh.quad(inner, root, tip, outer, "METAL", ZINC)
            if detailed:
                mesh.quad(
                    inner,
                    outer,
                    point(angle, high - 0.075, r),
                    point(angle, high - 0.075, 0.075),
                    "METAL",
                    STEEL,
                )
                mesh.quad(
                    outer,
                    tip,
                    point(end, high - 0.075, r),
                    point(angle, high - 0.075, r),
                    "METAL",
                    STEEL,
                )
            else:
                _rail(mesh, outer, tip, False)
                if low:
                    mesh.quad(
                        outer,
                        tip,
                        point(end, high - 0.09, r),
                        point(angle, low - 0.09, r),
                        "METAL",
                        STEEL,
                    )
                else:
                    mesh.tri(outer, tip, point(end, high - 0.09, r), "METAL", STEEL)
                continue
            for h in (0, GUARD):
                mesh.beam(
                    point(angle, max(low + h, 0.045), r),
                    point(end, high + h, r),
                    0.062,
                    "METAL",
                    RAIL if h else STEEL,
                )
            if i % 2 == 0 or i == n - 1:
                mesh.beam(point(end, high, r), point(end, high + GUARD, r), 0.043, "METAL", STEEL)
    _rail(mesh, (x, levels[-1], z), (x + half, levels[-1], z - half), detailed)


def draw(heights, edge, rect, depth, kind, ctx, mesh, lod):
    levels = list(accumulate(heights[:-1], initial=0))
    local = Mesh()
    build = _spiral if kind == "spiral" else _switchback
    build(local, levels, lod == "near" and len(levels) <= DETAILED_STORIES)
    mesh.add(local, edge.point(rect[0], rect[1]), edge.tangent)
