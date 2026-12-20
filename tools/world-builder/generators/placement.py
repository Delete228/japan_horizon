"""Place facade modules in the space left by the building, neighbors and street."""

from records import planar

from .surfaces import EPS, Edge, overlaps


def permitted(ctx, record, part, face, edge, rect, depth):
    if depth > face["clear_m"] + EPS:
        return False
    if not ctx.allows(edge.corners(rect, depth)):
        return False
    # The originating edge is on the boundary. A second wall inside the
    # projection would cross the module at a concave corner or across a gap.
    plan = {"outer_m": [(x, -z) for x, _, z in edge.corners(rect, depth)[:4]]}
    for shape in record["parts"]:
        if shape["base_m"] >= rect[3] or shape["base_m"] + shape["height_m"] <= rect[1]:
            continue
        if planar(plan, shape):
            return False
    # At a convex end of the edge, respect the adjacent wall's own allowance.
    ring = part["outer_m"]
    i = face["edge"]
    for step, x in ((-1, rect[0]), (1, rect[2])):
        adjacent = Edge.of(part, i + step)
        if step * (edge.dx * adjacent.dd - edge.dd * adjacent.dx) > EPS:
            allowance = next(
                (f["clear_m"] for f in part["faces"] if f["edge"] == (i + step) % len(ring)),
                0,
            )
            px, _, pz = edge.point(x, 0, depth)
            if adjacent.local((px, -pz))[1] > allowance + EPS:
                return False
    return True


def tank(mesh, ctx, part, parts, level, lod):
    if part["roof"] != "flat":
        raise ValueError("appearance.details: tank_01 needs a flat roof")
    width, height, depth = ctx.modules["tank_01"]["size_m"]
    xs, ds = zip(*part["outer_m"])
    axis = Edge((0, 0), 1, 0, 1)
    above = [p for p in parts if p is not part and p["base_m"] >= level]
    for u, v in ((0.73, 0.76), (0.27, 0.76), (0.5, 0.5), (0.73, 0.24), (0.27, 0.24)):
        x, d = min(xs) + u * (max(xs) - min(xs)), min(ds) + v * (max(ds) - min(ds))
        rect = (x - width / 2, level, x + width / 2, level + height)
        a, b = width / 2 + 0.2, depth / 2 + 0.2
        plan = {"outer_m": [(x - a, d - b), (x + a, d - b), (x + a, d + b), (x - a, d + b)]}
        if not planar(plan, part, inside=True) or any(planar(plan, p) for p in above):
            continue
        if ctx.allows(axis.corners(rect, -d + depth / 2, -d - depth / 2)):
            if lod == "near":
                ctx.reserve(axis.corners(rect, -d + depth / 2, -d - depth / 2))
            if lod != "far":
                ctx.module(mesh, "tank_01", (x, level, -d - depth / 2), axis.tangent, lod)
            return
    raise ValueError("appearance.details: no clear roof area for tank_01")


def details(mesh, ctx, record, part, lod, deck=None):
    """Reserve explicit fittings first. Keep the service entrance clear."""
    assigned = {}
    for item in sorted(record["appearance"].get("details", [])):
        if item == "tank_01":
            tank(mesh, ctx, part, record["parts"], deck, lod)
            continue
        w, h, depth = ctx.modules[item]["size_m"]
        stair = item == "stair_01"
        if stair and (part["floors"] < 2 or abs(part["floor_heights_m"][0] - h) > EPS):
            raise ValueError(
                "appearance.details: stair_01 needs a 3 m first floor and a floor above"
            )
        roles = ("side", "rear", "alley") if stair else ("rear", "alley")
        eligible = [f for f in part["faces"] if f["role"] in roles]
        for face in sorted(eligible, key=lambda f: (roles.index(f["role"]), f["id"])):
            i = face["edge"]
            edge = Edge.of(part, i)
            base = part["base_m"]
            y = base if stair else base + min(2.2, part["floor_heights_m"][0] - h - 0.2)
            taken = list(edge.hidden(part, record["parts"]))
            if face["role"] == "alley":
                taken.append((edge.width / 2 - 0.5, base, edge.width / 2 + 0.5, base + 2.1))
            for mid in (w / 2 + 0.2, edge.width - w / 2 - 0.2, edge.width / 2):
                box = (mid - w / 2, y, mid + w / 2, y + h)
                if box[0] < 0 or box[2] > edge.width or any(overlaps(box, r) for r in taken):
                    continue
                if any(overlaps(box, r) for _, r in assigned.get(i, [])):
                    continue
                if depth and not permitted(ctx, record, part, face, edge, box, depth):
                    continue
                assigned.setdefault(i, []).append((item, box))
                if ctx.traits and lod == "near":
                    ctx.side_cuts.setdefault((part["id"], i), []).append(box)
                if depth and lod == "near":
                    ctx.reserve(edge.corners(box, depth))
                if depth and lod != "far":
                    ctx.module(mesh, item, edge.point(mid, y), edge.tangent, lod)
                break
            else:
                continue
            break
        else:
            raise ValueError(
                f"appearance.details: no clear mounting space for {item} on {part['id']}"
            )
    return assigned
