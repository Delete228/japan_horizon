"""Optional roof fittings and exposed utilities, planned once after openings and signs.

SPDX-License-Identifier: GPL-3.0-only
"""

from functools import partial
from math import ceil, cos, sin, tau

from records import planar

from . import fire_escape, placement, roofs
from .surfaces import EPS, Edge, overlaps


def _reserve(ctx, corners, draw, *args):
    """Use the same envelope for collision checks and all levels of detail."""
    plan = {"outer_m": [(x, -z) for x, _, z in corners[:4]]}
    bottom, top = corners[0][1], corners[4][1]
    # Most fittings in a roof array are disjoint. Only sweep nearby polygons.
    xs, zs = zip(*plan["outer_m"])
    left, right, front, rear = min(xs), max(xs), min(zs), max(zs)
    for item in ctx.projected:
        y = item["base_m"]
        if y >= top - EPS or y + item["height_m"] <= bottom + EPS:
            continue
        xs, zs = zip(*item["outer_m"])
        if min(xs) >= right or max(xs) <= left or min(zs) >= rear or max(zs) <= front:
            continue
        if planar(plan, item):
            return False
    ctx.reserve(corners)
    ctx.roof_details.append(partial(draw, *args))
    return True


def _deck_mount(ctx, part, edge, rect, back, front, draw, *args):
    corners = edge.corners(rect, front, back)
    plan = {"outer_m": [(x, -z) for x, _, z in corners[:4]]}
    if not planar(plan, part, inside=True) or not ctx.allows(corners):
        return False
    for other in ctx.r["parts"]:
        if (
            other is part
            or other["base_m"] >= rect[3]
            or other["base_m"] + other["height_m"] <= rect[1]
        ):
            continue
        if planar(plan, other):
            return False
    return _reserve(ctx, corners, draw, edge, rect, back, front, *args)


def _equipment(edge, rect, back, front, kind, ctx, mesh, lod):
    l, b, r, t = rect
    x, z = (l + r) / 2, (back + front) / 2
    p = edge.point

    def box(left, low, right, high, near, far, color):
        edge.block(mesh, (left, low, right, high), near, far, "METAL", color)
        edge.quad(mesh, (left, low, right, high), "METAL", color, near)

    if kind in ("tank_01", "ac_01"):
        ctx.module(mesh, kind, p(x, b, back), edge.tangent, "mid" if kind == "ac_01" else lod)
    elif kind == "cylinder":
        ring = [(x + 0.72 * cos(i * tau / 12), z + 0.72 * sin(i * tau / 12)) for i in range(12)]
        for (u, v), (a, d) in zip(ring, ring[1:] + ring[:1]):
            for low, high, tint in (
                (b, b + 0.18, "#545C69"),
                (b + 0.18, t - 0.12, "#DAD9CF"),
                (t - 0.12, t, "#7D8891"),
            ):
                mesh.quad(
                    p(u, low, v),
                    p(u, high, v),
                    p(a, high, d),
                    p(a, low, d),
                    "METAL",
                    tint,
                )
            mesh.tri(p(x, t, z), p(a, t, d), p(u, t, v), "METAL", "#B1B8B8")
    elif kind in ("mast", "dish"):
        box(x - 0.04, b, x + 0.04, t - 0.24, z - 0.04, z + 0.04, "#485260")
        if kind == "mast":
            for h in (t - 0.24, t - 0.46, t - 0.68):
                box(l, h, r, h + 0.032, z - 0.015, z + 0.015, "#BEC3CA")
        else:
            ring = [
                p(
                    x + 0.37 * cos(i * tau / 10),
                    t - 0.38 + 0.32 * sin(i * tau / 10),
                    z + 0.14 - 0.16 * sin(i * tau / 10),
                )
                for i in range(10)
            ]
            for i in range(10):
                mesh.tri(p(x, t - 0.38, z), ring[i], ring[i - 1], "METAL", "#DBDCD5")
    elif kind == "solar":
        box(l, b, r, t - 0.02, back, front, "#ACB6C0")
        for i in range(4):
            a = l + 0.4 * i
            mesh.quad(
                p(a + 0.02, t, front - 0.04),
                p(a + 0.38, t, front - 0.04),
                p(a + 0.38, t, back + 0.04),
                p(a + 0.02, t, back + 0.04),
                "GLASS",
                "#294361",
            )
    else:
        box(l, b, r, t - 0.08, back, front - 0.02, "#B7BEBE")
        box(l, t - 0.08, r, t, back, front, "#58616D")
        if kind == "plant":
            edge.quad(mesh, (l + 0.2, b, l + 1.2, b + 2.1), "door_02", out=front)
        if lod == "near":
            edge.quad(mesh, (r - 0.5, t - 0.58, r - 0.1, t - 0.18), "vent_01", out=front)


def _fence(edge, rect, back, front, kind, ctx, mesh, lod):
    l, b, r, t = rect
    count = min(32, ceil((r - l) / 1.6))
    for i in range(count + 1):
        x = l + (r - l - 0.04) * i / count
        edge.block(mesh, (x, b, x + 0.04, t), back, front - 0.005, "METAL", "#48565F")
    for y in (t - 0.04, b + 0.4):
        edge.block(mesh, (l, y, r, y + 0.04), back, front, "METAL", "#9CA6A8")
    if kind == "mesh" and lod == "near":
        for i in range(count * 6):
            x = l + (r - l - 0.02) * i / (count * 6)
            edge.quad(
                mesh,
                (x, b + 0.06, x + 0.02, t - 0.04),
                "METAL",
                "#728187",
                front - 0.02,
            )


def _deck(ctx, part, vents):
    v = ctx.traits
    edge = Edge.of(part, next((f["edge"] for f in part["faces"] if f["role"] == "front"), 0))
    xs, zs = zip(*(edge.local(point) for point in part["outer_m"]))
    width, depth = max(xs) - min(xs), max(zs) - min(zs)
    y = part["base_m"] + part["height_m"] - roofs.parapet(ctx, part, ctx.r["parts"])
    kind = v["roof.fence"]
    if kind == "none":
        ctx.applied("roof.fence")
    elif not part["holes_m"] and len(part["outer_m"]) == 4:
        for i in range(4):
            wall = Edge.of(part, i)
            rect = (0.33, y, wall.width - 0.33, y + 1.1)
            if wall.width > 1 and _deck_mount(ctx, part, wall, rect, -0.32, -0.26, _fence, kind):
                ctx.applied("roof.fence")

    def place(key, count, kind, size):
        if not count:
            ctx.applied(key)
            return
        # Snap a grid to the rear of the roof. Keep a clearance strip around the rim.
        w, h, d = size
        columns, rows = int((width - 0.6) / (w + 0.2)), int((depth - 0.6) / (d + 0.2))
        if columns <= 0 or rows <= 0:
            return
        for index in range(min(192, rows * columns)):
            row, col = divmod(index, columns)
            x = min(xs) + (width - columns * (w + 0.2)) / 2 + col * (w + 0.2) + 0.1
            z = min(zs) + (depth - rows * (d + 0.2)) / 2 + row * (d + 0.2) + 0.1
            rect = (x, y, x + w, y + h)
            if not _deck_mount(ctx, part, edge, rect, z, z + d, _equipment, kind):
                continue
            ctx.applied(key)
            if kind == "ac_01":
                ctx.applied("services.ac_position")
            count -= 1
            if not count:
                break

    details = ctx.r["appearance"]["details"]
    place("roof.plant_room", v["roof.plant_room"], "plant", (3.2, 2.45, 2.5))
    tank = v["services.tank"]
    if "tank_01" in details:
        ctx.omitted("The site specifies a tank module.", "services.tank")
    elif tank != "box" or "tank_01" in ctx.modules:
        place(
            "services.tank",
            tank != "none",
            "tank_01" if tank == "box" else tank,
            (1.5, 1.8, 1.5),
        )
    antenna = v["services.antenna"]
    place(
        "services.antenna",
        antenna != "none",
        antenna,
        (0.8, 2.2 if antenna == "mast" else 1.3, 0.7),
    )
    if v["services.ac_position"] == "roof" and "ac_01" in ctx.modules:
        count = v["services.ac_per_floor"] * part["floors"]
        if count > 64:
            ctx.warn("traits.services.ac_per_floor", "Limited the rooftop array to 64 AC units.")
        place(
            "services.ac_per_floor",
            min(64, count),
            "ac_01",
            (0.8, 0.6, 0.35),
        )
    if vents > 0:
        place("services.vent_count", vents, "vent", (0.64, 0.64, 0.54))
    place(
        "roof.equipment_density",
        ceil(v["roof.equipment_density"] * min(12, width * depth / 32)),
        "extractor",
        (1.3, 0.9, 1.0),
    )
    place(
        "roof.solar_ratio",
        ceil(v["roof.solar_ratio"] * min(64, width * depth / 2.16)),
        "solar",
        (1.6, 0.16, 1.0),
    )


def _utility(edge, rect, depth, kind, ctx, mesh, lod):
    l, b, r, t = rect
    if kind in ("ac_01", "stair_01"):
        ctx.module(
            mesh,
            kind,
            edge.point((l + r) / 2, b),
            edge.tangent,
            "mid" if kind == "ac_01" else lod,
        )
    elif kind == "vent":
        edge.block(mesh, rect, 0, depth - 0.008, "METAL", "#939899")
        edge.quad(mesh, rect, "vent_01", out=depth)
    elif kind == "pipe":
        edge.block(mesh, rect, 0, depth - 0.02, "METAL", "#92989A")
        if lod == "near":
            for i in range(min(12, ceil((t - b) / 3))):
                y = b + 0.1 + 3 * i
                if y + 0.055 < t:
                    edge.block(
                        mesh,
                        (l, y, r, y + 0.055),
                        depth - 0.02,
                        depth,
                        "METAL",
                        "#545C65",
                    )
    elif kind == "cable":
        edge.block(mesh, rect, 0, depth, "SOLID", "#373B41")
    elif kind == "half_round":
        p = edge.point
        for i in range(4):
            a, c = i * tau / 8, (i + 1) * tau / 8
            y, h = t - 0.09 * sin(a), t - 0.09 * sin(c)
            z, out = depth - 0.09 * (1 + cos(a)), depth - 0.09 * (1 + cos(c))
            mesh.quad(p(l, y, z), p(r, y, z), p(r, h, out), p(l, h, out), "METAL", "#606B79")
    else:
        edge.block(mesh, rect, 0, depth, "METAL", "#606B79")


def _wall_mount(ctx, part, face, edge, spring, rect, depth, kind, draw=_utility):
    l, low, r, high = rect
    if r <= l or l < 0 or r > edge.width or low < part["base_m"] or high > spring + EPS:
        return False
    cuts = ctx.side_cuts.get((part["id"], face["edge"]), [])
    if any(overlaps(rect, cut) for cut in cuts):
        return False
    if not placement.permitted(ctx, ctx.r, part, face, edge, rect, depth):
        return False
    return _reserve(ctx, edge.corners(rect, depth), draw, edge, rect, depth, kind)


def _escape(ctx, part, kind):
    """One complete service stair per part, fitted before optional pipes and AC."""
    key = "services.fire_escape"
    heights = part["floor_heights_m"]
    if len(heights) < 2 or abs(part["base_m"]) > EPS:
        ctx.omitted("A stair needs a ground-level base and an upper story.", key)
        return
    if any(h < 2.25 or h > 4.5 for h in heights[:-1]) or heights[-1] < 2.1:
        ctx.omitted("The floor heights leave no room for this stair and its landing doors.", key)
        return
    width, depth = fire_escape.SIZE[kind]
    base = part["base_m"]
    spring = base + sum(heights)
    top = spring - heights[-1] + fire_escape.LANDING_CLEARANCE
    draw = partial(fire_escape.draw, heights)
    for face in sorted(part["faces"], key=lambda item: item["edge"]):
        if face["role"] not in ("rear", "alley") or face["clear_m"] + EPS < depth:
            continue
        edge = Edge.of(part, face["edge"])
        if edge.width < width:
            continue
        gap = edge.width - width
        margin = min(0.18, gap / 2)
        for x in dict.fromkeys([gap / 2, margin, gap - margin, gap / 4, 3 * gap / 4]):
            if _wall_mount(
                ctx, part, face, edge, spring, (x, base, x + width, top), depth, kind, draw
            ):
                ctx.applied(key)
                if len(heights) > fire_escape.DETAILED_STORIES:
                    ctx.warn("traits." + key, "Simplified the stair on a tall building.")
                return
    ctx.omitted(
        f"Needs a clear {width:g} m rear or alley wall with {depth:g} m of clearance through all landings.",
        key,
    )


def _walls(ctx, part):
    v = ctx.traits
    details = ctx.r["appearance"]["details"]
    base = part["base_m"]
    spring = base + part["height_m"] - part["rise_m"]
    heights = part["floor_heights_m"]
    vents = v["services.vent_count"] - int("vent_01" in details)
    # Keep repeated mechanical units within the local mesh budget, even on a 200-story tower.
    count = v["services.ac_per_floor"]
    if v["services.ac_position"] in ("side", "rear") and count * len(heights) > 256:
        count = 256 // len(heights)
        ctx.warn(
            "traits.services.ac_per_floor", f"Limited the tower to {count} wall AC units per floor."
        )
    ac = [count] * len(heights)
    ac[0] -= int("ac_01" in details)
    escape = v["services.fire_escape"]
    if "stair_01" in details:
        ctx.omitted("The site supplies an exterior stair.", "services.fire_escape")
    elif escape in fire_escape.SIZE:
        _escape(ctx, part, escape)
    stair = (
        escape == "straight"
        and "stair_01" not in details
        and "stair_01" in ctx.modules
        and len(heights) > 1
        and abs(heights[0] - 3) < EPS
    )

    if "vent_01" in details and v["services.vent_count"] == 1:
        ctx.applied("services.vent_count")
    for face in part["faces"]:
        role = face["role"]
        if role == "party" or not face["clear_m"]:
            continue
        edge = Edge.of(part, face["edge"])
        width = edge.width
        mount = partial(_wall_mount, ctx, part, face, edge, spring)
        gutter = v["roof.gutter"]
        top = spring - (
            0.16
            if ctx.r["build"]["id"] == "span_v1"
            else 0.13
            if part["roof"] in ("gable", "hip")
            else 0
        )
        if gutter != "none" and mount((0, top - 0.11, width, top), 0.18, gutter):
            ctx.applied("roof.gutter")
        if role == "front":
            continue
        if (
            stair
            and role in ("alley", "rear")
            and mount((0.15, base, 3.75, base + 3), 1.2, "stair_01")
        ):
            ctx.applied("services.fire_escape")
            stair = False
        spacing = v["services.drainpipe_spacing_m"]
        for i in range(min(16, ceil(width / spacing))):
            x = 0.16 + i * spacing
            if mount((x - 0.05, base + 0.12, x + 0.05, top - 0.11), 0.14, "pipe"):
                ctx.applied("services.drainpipe_spacing_m")
        for i in range(ceil(4 * v["services.cable_density"])):
            y = base + heights[0] - 0.36 - 0.07 * i
            end = min(width - 0.4, spacing - 0.04)
            if y >= base + 2.2 and mount((0.4, y, end, y + 0.028), 0.062, "cable"):
                ctx.applied("services.cable_density")
        if v["services.ac_position"] == role and "ac_01" in ctx.modules:
            y = base
            for idx, h in enumerate(heights):
                for n in range(min(32, int((width - 0.3) / 1.0))):
                    if ac[idx] <= 0:
                        break
                    x = 0.3 + n
                    bottom = y + (min(2.12, h - 0.96) if idx == 0 else 0.06)
                    if mount((x, bottom, x + 0.8, bottom + 0.6), 0.35, "ac_01"):
                        ac[idx] -= 1
                        ctx.applied("services.ac_position", "services.ac_per_floor")
                y += h
        if role in ("rear", "alley"):
            for n in range(min(64, int((width - 0.3) / 0.72))):
                if vents <= 0:
                    break
                x = 0.35 + 0.72 * n
                if mount((x, spring - 0.88, x + 0.4, spring - 0.48), 0.07, "vent"):
                    vents -= 1
                    ctx.applied("services.vent_count")
    return vents


def decorate(record, ctx, mesh, lod):
    """Keep small mechanical parts out of the distant silhouette."""
    if lod == "near":
        v = ctx.traits
        for key in (
            "roof.eave_m",
            "roof.parapet_m",
            "roof.fence",
            "roof.plant_room",
            "roof.equipment_density",
            "roof.solar_ratio",
            "roof.ridge",
        ):
            if v[key] in (0, "none", "plain") and key not in ctx.trait_status:
                ctx.applied(key)
        if record["build"]["id"] != "hall_v1":
            for part in record["parts"]:
                vents = _walls(ctx, part)
                if part["roof"] == "flat":
                    _deck(ctx, part, vents)
            if v["services.ac_position"] == "none":
                ctx.applied("services.ac_position")
                ctx.omitted("No AC units requested.", "services.ac_per_floor")
            elif not v["services.ac_per_floor"]:
                ctx.applied("services.ac_position", "services.ac_per_floor")
            for key in (
                "services.fire_escape",
                "roof.gutter",
                "services.cable_density",
                "services.vent_count",
                "services.tank",
                "services.antenna",
            ):
                if v[key] in ("none", 0):
                    ctx.applied(key)
            ctx.omitted(
                "Straight stair modules need a clear wall, a 3 m first story and a floor above.",
                "services.fire_escape",
            )
            ctx.omitted(
                "No clear mounting space on eligible surfaces.",
                "services.ac_position",
                "services.ac_per_floor",
                "services.vent_count",
                "services.drainpipe_spacing_m",
                "services.cable_density",
                "roof.gutter",
            )
        ctx.omitted("No suitable roof area for solar panels.", "roof.solar_ratio")
        ctx.omitted("This roof has no separate ridge.", "roof.ridge")
        ctx.omitted("No compatible projecting eave.", "roof.eave_m")
        ctx.omitted("Parapets require a flat roof.", "roof.parapet_m")
        ctx.omitted(
            "No unobstructed flat roof patch fits this equipment.",
            "roof.fence",
            "roof.plant_room",
            "roof.equipment_density",
            "services.tank",
            "services.antenna",
        )
    if lod != "far":
        for draw in ctx.roof_details:
            draw(ctx, mesh, lod)
