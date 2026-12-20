"""Roof profiles in the frame of the front wall."""

from math import dist

from .surfaces import EPS, Edge, top_faces


def flat(mesh, ctx, part, parts, material, lod):
    """Use a recessed deck when an inset rectangular parapet fits."""
    top = part["base_m"] + part["height_m"]
    rise = part["rise_m"]
    ring = part["outer_m"]
    if (
        lod == "far"
        or not rise
        or len(ring) != 4
        or part["holes_m"]
        or len(parts) > 1
        or "parapet_01" not in ctx.modules
    ):
        top_faces(mesh, part, parts, top, material, "#939AA4")
        return top
    walls = [Edge.of(part, i) for i in range(4)]
    if min(e.width for e in walls) < 1 or any(
        abs(e.local(ring[(i + 2) % 4])[0] - e.width) > EPS for i, e in enumerate(walls)
    ):
        top_faces(mesh, part, parts, top, material, "#939AA4")
        return top
    top_faces(mesh, part, parts, top - rise, material, "#939AA4")
    for i, edge in enumerate(walls):
        width = edge.width - (0.4 if i % 2 else 0)
        ctx.module(
            mesh,
            "parapet_01",
            edge.point(edge.width / 2, top - rise, -0.2),
            edge.tangent,
            lod,
            size=(width, rise, 0.2),
            color="#CAC5BB",
        )
    return top - rise


def pitched(mesh, ctx, part, front, appearance, lod, spans=1, eave=0):
    edge = Edge.of(part, front)
    width = edge.width
    depth = Edge.of(part, front + 1).width
    roof = part["roof"]
    rise = part["rise_m"]
    peak = part["base_m"] + part["height_m"]
    base = peak - rise
    wall = appearance["wall"]
    tile = roof in ("gable", "hip", "irimoya")
    cover = appearance.get("roof_material", "ceramic" if tile else "sheet")
    color = "#FFFFFF" if tile else "#B5C5CB"

    def pt(x, d, y=base):
        return edge.point(x, y, -d)

    def slope(a, b, c, d):
        # UVs measure real distance along the lower edge and up the roof.
        def project(p):
            u = sum((x - y) * (z - y) for x, y, z in zip(p, a, b)) / dist(a, b)
            return u / 2, -(max(0, dist(a, p) ** 2 - u**2) ** 0.5) / 2

        mesh.quad(a, b, c, d, cover, color, [project(p) for p in (a, b, c, d)])

    def end(a, b, c, material=wall, tint=ctx.wall_color):
        length = dist(a, b)
        u = sum((x - y) * (z - y) for x, y, z in zip(c, a, b)) / length
        mesh.tri(
            a,
            b,
            c,
            material,
            tint,
            [(0, 0), (length / 2, 0), (u / 2, -(max(0, dist(a, c) ** 2 - u**2) ** 0.5) / 2)],
        )

    if roof == "mono":
        slope(pt(0, 0), pt(width, 0), pt(width, depth, peak), pt(0, depth, peak))
        end(pt(width, 0), pt(width, depth), pt(width, depth, peak))
        end(pt(0, depth), pt(0, 0), pt(0, depth, peak))
        Edge.of(part, front + 2).quad(mesh, (0, base, width, peak), wall, ctx.wall_color, tile=True)
        return

    if roof == "sawtooth":
        for i in range(spans):
            x, right = i * width / spans, (i + 1) * width / spans
            slope(pt(x, depth), pt(x, 0), pt(right, 0, peak), pt(right, depth, peak))
            end(pt(x, 0), pt(right, 0), pt(right, 0, peak))
            end(pt(right, depth), pt(x, depth), pt(right, depth, peak))
            mesh.quad(
                pt(right, 0),
                pt(right, depth),
                pt(right, depth, peak),
                pt(right, 0, peak),
                "GLASS",
                "#A8CCDB",
                [(0, 0), (depth / 2, 0), (depth / 2, -rise / 2), (0, -rise / 2)],
            )
        return

    l, r, f, b = -eave, width + eave, -eave, depth + eave
    if roof == "irimoya":
        # A hipped lower skirt supports a short gable above the collar.
        inset = min((r - l) * 0.21, (b - f) * 0.30)
        collar = base + rise * 0.55
        lower = [pt(l, f), pt(r, f), pt(r, b), pt(l, b)]
        l, r, f, b = l + inset, r - inset, f + inset, b - inset
        upper = [pt(l, f, collar), pt(r, f, collar), pt(r, b, collar), pt(l, b, collar)]
        for i in range(4):
            slope(lower[i - 1], lower[i], upper[i], upper[i - 1])
        base = collar
    inset = min((r - l) * 0.26, (b - f) * 0.42) if roof == "hip" else 0
    mid = depth / 2
    a, c = pt(l + inset, mid, peak), pt(r - inset, mid, peak)
    slope(pt(l, f, base), pt(r, f, base), c, a)
    slope(pt(r, b, base), pt(l, b, base), a, c)
    finish = (cover, color) if inset else (wall, ctx.wall_color)
    end(pt(r, f, base), pt(r, b, base), c, *finish)
    end(pt(l, b, base), pt(l, f, base), a, *finish)
    if lod == "near" and roof == "irimoya":
        for x in (l, r):
            # Timber king posts sit inside the gable silhouette.
            face = Edge.of(part, front + (1 if x == r else 3))
            z = r - width if x == r else -l
            ht = min(0.8, (peak - base) * 0.67)
            half = min(0.09, (mid - f) * 0.2)
            face.block(
                mesh,
                (mid - half, base, mid + half, base + ht),
                z,
                z + min(0.06, -z / 2 + eave / 2),
                "WOOD",
                "#B38B5C",
            )
