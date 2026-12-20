"""Semicircular passage through three otherwise ordinary, flat-roof parts.

SPDX-License-Identifier: GPL-3.0-only
"""

from dataclasses import dataclass
from itertools import pairwise
from math import cos, floor, pi, sin

from records import planar, require

from .. import facade_v1


def _rectangle(a, b, front, back):
    return [[a, front], [b, front], [b, back], [a, back]]


@dataclass(frozen=True)
class Opening:
    front: float
    back: float
    crown: float
    points: tuple[tuple[float, float], ...]

    def occupies(self, footprint, low, high):
        """Keep fittings out of both the shoulders and the passage below them."""
        if low >= self.crown or high <= 0:
            return False
        ring = _rectangle(self.points[0][0], self.points[-1][0], self.front, self.back)
        return planar(footprint, {"outer_m": ring})

    def joint(self, part_id, edge):
        """Hide the wall above the spring line on each jamb."""
        if part_id == "lintel" or edge.dx:
            return None
        x, spring = self.points[0 if part_id == "left" else -1]
        if edge.start[0] == x:
            return (0, spring, edge.width, self.crown)
        return None

    def obstacles(self):
        # Heights vary from the first edge's start to its end, constant in depth.
        for i, ((x, a), (y, b)) in enumerate(pairwise(self.points)):
            yield {
                "id": f"shoulder_{i:02d}",
                "base_m": min(a, b),
                "height_m": round(self.crown - min(a, b), 3),
                "outer_m": _rectangle(x, y, self.front, self.back),
                "holes_m": [],
                "floor_m": [a, b],
            }


def resolve(parts, spring):
    by_id = {p["id"]: p for p in parts}
    require(set(by_id) == {"left", "right", "lintel"}, "parts", "expected left, right and lintel")
    bounds = {}
    for name, part in by_id.items():
        path = "parts." + name
        xs, depths = zip(*part["outer_m"])
        require(
            len(set(xs)) == len(set(depths)) == 2,
            path + ".outer_m",
            "expected an axis-aligned rectangle",
        )
        require(part["rise_m"] == 0, path + ".rise_m", "a passage needs zero rise")
        bounds[name] = min(xs), max(xs), min(depths), max(depths)
    left, right = bounds["left"], bounds["right"]
    outer, end, front, back = bounds["lintel"]
    require(
        left[0] == outer and right[1] == end and left[2:] == right[2:] == (front, back),
        "parts.lintel.outer_m",
        "the lintel must span both sides at their common depth",
    )
    crown = by_id["lintel"]["base_m"]
    for name in ("left", "right"):
        side = by_id[name]
        require(side["base_m"] == 0, f"parts.{name}.base_m", "side must start at ground level")
        require(side["height_m"] == crown, f"parts.{name}.height_m", "side must meet the lintel")
    start = round(left[1] * 1000)
    gap = round(right[0] * 1000) - start
    require(gap > 0 and gap % 2 == 0, "parts", "expected a positive even opening width in mm")
    radius = gap // 2
    base = round(spring * 1000)
    require(
        base + radius == round(crown * 1000),
        "build.params.spring_m",
        "spring plus radius must equal the lintel base",
    )

    def meters(mm):
        return (floor(mm + 0.5) if mm >= 0 else -floor(-mm + 0.5)) / 1000

    points = tuple(
        (
            meters(start + radius - radius * cos(i * pi / 16)),
            meters(base + radius * sin(i * pi / 16)),
        )
        for i in range(17)
    )
    require(
        all(x < y and a != b for (x, a), (y, b) in pairwise(points)),
        "parts",
        "arch segments collapse at millimeter precision",
    )
    return Opening(front, back, crown, points)


def _caps(mesh, opening, left, right, material, tint):
    """Triangulate one course at both ends, including the single triangle at the crown."""
    x, a, top_a = left
    y, b, top_b = right
    for d in (opening.front, opening.back):
        p, q = (x, a, -d), (y, b, -d)
        for tri, height in (
            ((p, q, (y, top_b, -d)), top_b - b),
            ((p, (y, top_b, -d), (x, top_a, -d)), top_a - a),
        ):
            if height > 0:
                if d == opening.back:
                    tri = tri[::-1]
                mesh.tri(*tri, material, tint, [(u / 2, -v / 2) for u, v, _ in tri])


def _shoulders(mesh, opening, wall, color, lod):
    """Extrude the same chords used by collision. Cap only the two exposed ends."""
    for i, ((x, a), (y, b)) in enumerate(pairwise(opening.points)):
        vertices = [
            (x, a, -opening.back),
            (y, b, -opening.back),
            (y, b, -opening.front),
            (x, a, -opening.front),
        ]
        mesh.quad(
            *vertices,
            "CONCRETE",
            "#787677",
            [(u / 2, z / 2) for u, _, z in vertices],
        )
        if lod != "far":
            # A contrasting course follows the curve without projecting beyond the site.
            u, v = min(opening.crown, a + 0.22), min(opening.crown, b + 0.22)
            shade = "#ADABA4" if i % 2 else "#BFBAB1"
            _caps(mesh, opening, (x, a, u), (y, b, v), "CONCRETE", shade)
            a, b = u, v
        _caps(mesh, opening, (x, a, opening.crown), (y, b, opening.crown), wall, color)


def generate(record, style, params, ctx, mesh, lod):
    # The facade's own defaults stay private to this invocation. Only spring_m is authored.
    facade = {"bay_m": style["bay_m"], "margin_m": 0.3, "entrance_bay": "center"}
    local = dict(record, build=dict(record["build"], params=facade))
    facade_v1.generate(local, style, facade, ctx, mesh, lod)
    _shoulders(mesh, ctx.opening, record["appearance"]["wall"], ctx.wall_color, lod)
