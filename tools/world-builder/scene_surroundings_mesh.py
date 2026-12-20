"""Grid-space strips, surfaces and module instances for scene attachments.

SPDX-License-Identifier: GPL-3.0-only
"""

from itertools import pairwise
from math import cos, radians, sin

from kit import ART, digest
from mesh import Mesh, read_glb
from records import EPS, require, turn
from scene_geometry import lerp, local


def up(point, amount):
    e, n, u = point
    return (e, n, u + amount)


def face(result, points, material, color, lods=None):
    vertices = [local(result["origin_m"], point) for point in points]

    # Use physical distances for the dominant projection of each plane.
    def projected_area(axes):
        i, j = axes
        return abs(turn(*[(p[i], p[j]) for p in vertices[:3]]))

    i, j = max(((0, 2), (0, 1), (2, 1)), key=projected_area)
    uv = [(point[i] / 2, point[j] / 2) for point in vertices]
    for lod in lods or result["geometry"]:
        mesh = result["geometry"][lod]
        draw = mesh.quad if len(points) == 4 else mesh.tri
        draw(*vertices, material, color, uv)


def triangles(patch):
    return [[patch["vertices_m"][k] for k in tri] for tri in patch["triangles"]]


def surface(result, tris, material, color="#FFFFFF", lift=0):
    for tri in tris:
        face(result, [up(p, lift) for p in tri], material, color)


def bank_face(result, bottom, top, color):
    """Close a vertical gap only where two supplied edges coincide in plan."""
    a, b = bottom
    p, q = top
    if abs(turn(a, b, p)) > EPS or abs(turn(a, b, q)) > EPS:
        return
    dx, dy = b[0] - a[0], b[1] - a[1]

    def station(v):
        return ((v[0] - a[0]) * dx + (v[1] - a[1]) * dy) / (dx * dx + dy * dy)

    u, v = station(p), station(q)
    lo, hi = max(0, min(u, v)), min(1, max(u, v))
    if hi - lo <= EPS:
        return
    base = [lerp(a, b, t) for t in (lo, hi)]
    rim = [lerp(p, q, (t - u) / (v - u)) for t in (lo, hi)]
    if all(high[2] > low[2] + EPS for high, low in zip(rim, base)):
        face(result, [*base, *reversed(rim)], "CONCRETE", color)


def solid(tri, low, high, kind):
    return {
        "kind": kind,
        "outer_m": [list(p[:2]) for p in tri],
        "lower_m": [p[2] + low for p in tri],
        "upper_m": [p[2] + high for p in tri],
        "bottom_m": min(p[2] for p in tri) + low,
        "top_m": max(p[2] for p in tri) + high,
    }


def band(result, sections, low, high, material, color, kind=None, lods=None, lid=True):
    """Sweep ordered left/right edges. All offsets are vertical in meters."""
    for a, b in pairwise(sections):
        points = [*a, *reversed(b)]
        for i in (1, 2):
            tri = [points[0], points[i], points[i + 1]]
            require(turn(*tri) > EPS, result["id"] + ".build.params", "folded attachment")
            if kind:
                result["obstacles"].append(solid(tri, low, high, kind))
        face(result, [up(p, low) for p in points], material, color, lods)
        if lid:
            face(result, [up(p, high) for p in points], material, color, lods)
    for row in (sections[0], sections[-1]):
        side(result, row, low, high, material, color, lods)
    for line in zip(*sections):
        for edge in pairwise(line):
            side(result, edge, low, high, material, color, lods)


def side(result, edge, low, high, material, color, lods):
    a, b = edge
    face(result, [up(a, low), up(b, low), up(b, high), up(a, high)], material, color, lods)


def outside(run, s, sign, extra=0):
    # Crossfall stops at the edge. Keep an outside wall vertical.
    e, n, u = run.point(s, sign * run.width(s) / 2)
    de, dn = run.tangent(s)
    return (e + dn * extra * sign, n - de * extra * sign, u)


def edge_strip(run, sign, width):
    return [
        tuple(outside(run, s, sign, off) for off in ((0, width) if sign > 0 else (width, 0)))
        for s in run.stations
    ]


def instance(ctx, result, model, at, yaw=0, size=None):
    """Keep the starter prop's rear pivot, center the base of catalog modules."""
    vending = model == "vending_machine"
    dependencies = result["dependencies"]
    if vending:
        source = ART / "props/vending_machine/model.glb"
        prop = read_glb(source, ("VENDING_ELECTRIC", "METAL"))
        dependencies["props/vending_machine/model.glb"] = digest(source.read_bytes())
        lo, hi = prop.bounds()
        w, h, d = (round(b - a, 3) for a, b in zip(lo, hi))
        shift = 0
    else:
        w, h, d = size or ctx.kit.modules[model]["size_m"]
        shift = d / 2
        descriptor = f"modules/{model}/module.toml"
        dependencies[descriptor] = ctx.kit.hashes[descriptor]
    a = radians(yaw)
    c, s = cos(a), sin(a)
    x, y, z = local(result["origin_m"], at)
    for lod, mesh in result["geometry"].items():
        if not vending:
            level = "mid" if lod == "far" else lod
            prop = ctx.kit.mesh("modules", model, level)
            path = f"modules/{model}/{level}.glb"
            dependencies[path] = ctx.kit.hashes[path]
        if size:
            scaled = Mesh()
            for key, buf in prop.groups.items():
                scaled.groups[key] = [value * (w, h, d, 1, 1)[i % 5] for i, value in enumerate(buf)]
            prop = scaled
        mesh.add(prop, (x + s * shift, y, z - c * shift), (c, 0, s))
    # A tree's visual crown may overhang the street. Its trunk is the solid part.
    radius = 0.065 * w if size else w / 2
    back, front = (-radius, radius) if size else (-shift, d - shift)
    ring = [
        [at[0] + r * c - q * s, at[1] - r * s - q * c]
        for r, q in ((-radius, front), (radius, front), (radius, back), (-radius, back))
    ]
    result["obstacles"].append(
        {
            "kind": "trunk" if size else model,
            "outer_m": ring,
            "bottom_m": at[2],
            "top_m": at[2] + h,
        }
    )
