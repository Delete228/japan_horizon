"""Roof profiles in the frame of the front wall."""

from math import dist

from .surfaces import EPS, Edge, top_faces


def house(record, part, front, mesh, ctx, lod):
    eave = 0
    if part["roof"] in ("gable", "hip") and len(record["parts"]) == 1 and len(part["faces"]) == 4:
        width = Edge.of(part, front).width
        depth = Edge.of(part, front + 1).width
        requested = ctx.traits["roof.eave_m"] if ctx.traits else 0.38
        eave = min(requested, *(f["clear_m"] for f in part["faces"]))
        top = part["base_m"] + part["height_m"]
        y = top - part["rise_m"] - 0.13
        rect = (-eave, y, width + eave, top)
        if eave <= 0 or not ctx.allows(Edge.of(part, front).corners(rect, eave, -depth - eave)):
            eave = 0
        if eave:
            if lod == "near":
                ctx.reserve(Edge.of(part, front).corners(rect, eave, -depth - eave))
            for i in range(4):
                edge = Edge.of(part, i)
                end = eave if i % 2 == 0 else 0
                brim = (-end, y, edge.width + end, y + 0.13)
                edge.block(mesh, brim, 0, eave, "WOOD", "#514541")
    if ctx.traits:
        if eave == ctx.traits["roof.eave_m"]:
            ctx.applied("roof.eave_m")
        else:
            ctx.omitted("The roof shape or wall clearance limits the eaves.", "roof.eave_m")
    pitched(mesh, ctx, part, front, record["appearance"], lod, eave=eave)


def parapet(ctx, part, parts):
    """An inset rectangular parapet uses only the surveyed rise."""
    rise = part["rise_m"]
    ring = part["outer_m"]
    if (
        not rise
        or len(ring) != 4
        or part["holes_m"]
        or len(parts) > 1
        or "parapet_01" not in ctx.modules
    ):
        return 0
    walls = [Edge.of(part, i) for i in range(4)]
    if min(e.width for e in walls) < 1 or any(
        abs(e.local(ring[(i + 2) % 4])[0] - e.width) > EPS for i, e in enumerate(walls)
    ):
        return 0
    return min(rise, ctx.traits["roof.parapet_m"]) if ctx.traits else rise


def flat(mesh, ctx, part, parts, material, lod):
    top = part["base_m"] + part["height_m"]
    rise = 0 if lod == "far" else parapet(ctx, part, parts)
    color = ctx.traits["roof.color"] if ctx.traits else "#939AA4"
    if ctx.traits:
        ctx.applied("roof.color")
        if rise == ctx.traits["roof.parapet_m"]:
            ctx.applied("roof.parapet_m")
        else:
            ctx.omitted("The outline or structural rise limits the parapet.", "roof.parapet_m")
    top_faces(mesh, part, parts, top - rise, material, color)
    # Elevated parts expose a soffit wherever the supporting footprints leave a gap.
    # The arched lintel instead joins a continuous curved underside.
    if part["base_m"] > 0 and ctx.r["build"]["id"] != "arch_passage_v1":
        top_faces(mesh, part, parts, part["base_m"], "CONCRETE", "#807D78", underside=True)
    if not rise:
        return top
    for i in range(4):
        edge = Edge.of(part, i)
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

    if ctx.traits:
        color = ctx.traits["roof.color"]
        ctx.applied("roof.color")

    def pt(x, d, y=base):
        return edge.point(x, y, -d)

    def mix(a, b, ratio):
        return tuple(x + (y - x) * ratio for x, y in zip(a, b))

    def slope(a, b, c, d, tint=color):
        # UVs measure real distance along the lower edge and up the roof.
        def project(p):
            u = sum((x - y) * (z - y) for x, y, z in zip(p, a, b)) / dist(a, b)
            return u / 2, -(max(0, dist(a, p) ** 2 - u**2) ** 0.5) / 2

        mesh.quad(a, b, c, d, cover, tint, [project(p) for p in (a, b, c, d)])

    def bank(a, b, c, d):
        # Inset the solar bank into the slope. No floating glass or change to the roof height.
        ratio = ctx.traits["roof.solar_ratio"] if ctx.traits else 0
        length = min(dist(a, b), dist(c, d))
        if (
            not ratio
            or lod == "far"
            or length < 1.8
            or dist(a, d) < 1.2
            or ctx.r["build"]["id"] == "hall_v1"
        ):
            slope(a, b, c, d)
            return
        half = 0.45 * ratio
        l, r = mix(a, d, 0.5 - half), mix(b, c, 0.5 - half)
        h, k = mix(a, d, 0.5 + half), mix(b, c, 0.5 + half)
        slope(a, b, r, l)
        slope(h, k, c, d)
        count = min(20, int(length / 1.4))
        start = 0
        for i in range(count):
            u, v = (i + 0.04) / count, (i + 0.96) / count
            slope(mix(l, r, start), mix(l, r, u), mix(h, k, u), mix(h, k, start))
            mesh.quad(
                mix(l, r, u),
                mix(l, r, v),
                mix(h, k, v),
                mix(h, k, u),
                "GLASS",
                "#294361",
            )
            start = v
        slope(mix(l, r, start), r, k, mix(h, k, start))
        ctx.applied("roof.solar_ratio")

    def end(a, b, c, material=wall, tint=ctx.wall_color):
        length = dist(a, b)
        u = sum((x - y) * (z - y) for x, y, z in zip(c, a, b)) / length
        mesh.tri(
            a,
            b,
            c,
            material,
            tint,
            [
                (0, 0),
                (length / 2, 0),
                (u / 2, -(max(0, dist(a, c) ** 2 - u**2) ** 0.5) / 2),
            ],
        )

    if roof == "mono":
        bank(pt(0, 0), pt(width, 0), pt(width, depth, peak), pt(0, depth, peak))
        end(pt(width, 0), pt(width, depth), pt(width, depth, peak))
        end(pt(0, depth), pt(0, 0), pt(0, depth, peak))
        Edge.of(part, front + 2).quad(mesh, (0, base, width, peak), wall, ctx.wall_color, tile=True)
        return

    if roof == "sawtooth":
        for i in range(spans):
            x, right = i * width / spans, (i + 1) * width / spans
            bank(pt(x, depth), pt(x, 0), pt(right, 0, peak), pt(right, depth, peak))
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

    def finish_slope(left, right, end, start):
        # Split the ceramic cap out of the roof surface to preserve the surveyed peak.
        if not ctx.traits or ctx.traits["roof.ridge"] == "plain" or lod == "far":
            bank(left, right, end, start)
            return
        ornate = ctx.traits["roof.ridge"] == "ornate"
        fraction = min(0.3, (0.32 if ornate else 0.16) / dist(left, start))
        lo, hi = mix(start, left, fraction), mix(end, right, fraction)
        bank(left, right, hi, lo)
        if ornate:
            # Brass finials flank the dark ridge tiles.
            tip = min(0.22, 0.34 / dist(start, end))
            for lower, upper in ((0, tip), (1 - tip, 1)):
                slope(
                    mix(lo, hi, lower),
                    mix(lo, hi, upper),
                    mix(start, end, upper),
                    mix(start, end, lower),
                    "#EABB63",
                )
            lo, hi = mix(lo, hi, tip), mix(hi, lo, tip)
            start, end = mix(start, end, tip), mix(end, start, tip)
        slope(lo, hi, end, start, "#435060")

    if ctx.traits:
        ctx.applied("roof.ridge")
    finish_slope(pt(l, f, base), pt(r, f, base), c, a)
    finish_slope(pt(r, b, base), pt(l, b, base), a, c)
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
