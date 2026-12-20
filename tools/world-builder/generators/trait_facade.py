"""Draw map-resolved facades in the local frame of one surveyed edge.

SPDX-License-Identifier: GPL-3.0-only
"""

from mesh import tint

from . import variation
from .surfaces import EPS, Edge

FRAMES = {
    "silver": "#B2BFC4",
    "dark": "#303B45",
    "white": "#EEEDE5",
    "wood": "#76523F",
    "bronze": "#906D50",
}
GLASS = {
    "clear": "#FAFCFF",
    "blue": "#91BDDD",
    "smoke": "#818790",
    "green": "#96C7B0",
    "mirror": "#C2E5F2",
}


def _layout(v):
    layout = v["windows.layout"]
    rows = {"grid": 2, "lattice": 4, "strip": 3}.get(layout, 1)
    cols = v["windows.mullions"] + 1
    if layout == "paired":
        cols = max(2, cols)
    elif layout == "lattice":
        cols = max(3, cols)
    return rows, cols


def detail_limit(ctx, params):
    """Keep detailed lower levels on large buildings, with room for the shell and kit."""
    bays = sum(
        max(4, int(Edge.of(part, face["edge"]).width / params["bay_m"]))
        for part in ctx.r["parts"]
        for face in part["faces"]
        if face["role"] in ("front", "side")
    )
    rows, cols = _layout(ctx.traits)
    # Reserve half the 180k local triangle limit. Each additional glazed
    # cell can add two pane triangles, two shade triangles and four frame triangles.
    return 90000 // (max(1, bays) * (120 + rows * cols * 8))


def pane(mesh, ctx, edge, rect, name, path, index, lod, out=0):
    """Keep one panel UV across the opening, including when the frame is flush."""
    if lod == "far":
        return
    v = ctx.traits
    layout = v["windows.layout"]
    d = variation.sample(ctx, f"{path}/bay/{index}/pane")
    room = variation.sample(ctx, f"{path}/bank/{index // 3}") if layout == "ribbon" else d
    lit = room[0] < 256 * v["windows.lit_ratio"] and v["lighting.night_brightness"] > 0
    if lit:
        ctx.dependencies.add(f"modules/{name}/module.toml")
        name = name.replace("window_", "lit_")
        light = ctx.light(variation.COOL[room[2] % len(variation.COOL)])
    else:
        light = ("#DBE5E9", "#CDD4D7", "#FAF6EE", "#AAB6C2", "#FFFFFF")[d[2] % 5]
    color = tint(light, GLASS[v["windows.tint"]])
    ctx.applied("windows.module", "windows.layout", "windows.tint", "windows.lit_ratio")
    if lod == "mid":
        edge.quad(mesh, rect, name, color, out)
        return

    l, b, r, t = rect
    width, height = r - l, t - b
    trim = min(width / 10, height / 10, 0.047)
    frame = FRAMES[v["windows.frame"]]
    material = "WOOD" if v["windows.frame"] == "wood" else "METAL"
    # Split at mullions and transoms. Nothing sits on top of a coplanar pane.
    rows, cols = _layout(v)
    trim = min(trim, width / (cols * 4), height / (rows * 4))
    inner = trim * (1.7 if layout == "paired" else 0.65 if layout == "ribbon" else 1)
    privacy = v["windows.privacy"]
    shade = tint(variation.SHADES[d[3] % len(variation.SHADES)], light)
    holes = []
    for j in range(rows):
        low = b + height * j / rows + (inner / 2 if j else trim)
        high = b + height * (j + 1) / rows - (inner / 2 if j + 1 < rows else trim)
        for i in range(cols):
            a = l + width * i / cols + (inner / 2 if i else trim)
            c = l + width * (i + 1) / cols - (inner / 2 if i + 1 < cols else trim)
            holes.append((a, low, c, high))
            x0, y0, x1, y1 = a, low, c, high
            if privacy == "curtains" and i in (0, cols - 1):
                draw = (c - a) * (0.14 + d[5] / 1024)
                if i == 0:
                    x0 += draw
                    edge.quad(mesh, (a, low, x0, high), "SOLID", shade, out)
                if i == cols - 1:
                    x1 -= draw
                    edge.quad(mesh, (x1, low, c, high), "SOLID", shade, out)
            elif privacy == "shutters":
                y1 -= (high - low) * (0.2 + d[6] / 620)
                edge.quad(mesh, (a, y1, c, high), "siding", frame, out, True)
            elif privacy == "frosted":
                y0 += (high - low) * 0.54
                edge.quad(mesh, (a, low, c, y0), "GLASS", tint(light, "#D1E1DF"), out)
            corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
            uv = [((x - l) / width, (t - y) / height) for x, y in corners]
            mesh.quad(*(edge.point(x, y, out) for x, y in corners), name, color, uv)
    edge.fill(mesh, rect, material, frame, holes, out)
    ctx.applied("windows.frame", "windows.mullions", "windows.privacy")


def _depth(wall, rect, amount, key, recess):
    if wall.lod != "near" or not amount:
        return 0
    out = recess(wall.mesh, wall.edge, wall.part, rect, amount)
    if not out:
        wall.ctx.omitted("The requested reveal would leave the footprint.", key)
    else:
        wall.ctx.applied(key)
    return out


def window(wall, index, on_balcony, recess):
    ctx = wall.ctx
    v = ctx.traits
    name = wall.appearance["window"]
    x, span = wall.bays[index]
    height = wall.top - wall.bottom
    width, h = span * v["windows.width_ratio"], height * v["windows.height_ratio"]
    ratio_keys = ("windows.width_ratio", "windows.height_ratio")
    if ctx.explicit_window:
        width, h, _ = ctx.modules[name]["size_m"]
        ctx.omitted("The site pins the original module dimensions.", *ratio_keys)
    sill = v["windows.sill_m"]
    if on_balcony and not ctx.explicit_window:
        # Keep the head height and extend the opening down to the balcony deck.
        h = min(height, h + sill)
        sill = 0
    if h + sill > height + EPS:
        ctx.omitted("Reduced the sill to fit the story.", "windows.sill_m")
        sill = height - h
    y = wall.bottom + sill
    rect = (x - width / 2, y, x + width / 2, y + h)
    if width > span + EPS or not wall.available(rect):
        wall.omit(name, "Insufficient clear space in a window bay.")
        return
    wall.placed.add(name)
    if wall.lod == "far":
        return
    wall.cuts.append(rect)
    if not ctx.explicit_window:
        ctx.applied(*ratio_keys)
    if sill == v["windows.sill_m"]:
        ctx.applied("windows.sill_m")
    inset = on_balcony and wall.appearance["balcony"] == "auto" and v["balcony.type"] == "inset"
    key = "balcony.depth_m" if inset else "windows.recess_m"
    out = 0 if wall.reduced else _depth(wall, rect, v[key], key, recess)
    if not v[key]:
        ctx.applied(key)
    pane(
        wall.mesh,
        ctx,
        wall.edge,
        rect,
        name,
        wall.floor_path,
        index,
        "mid" if wall.reduced else wall.lod,
        out,
    )
    if inset and out < 0:
        _guard(wall, rect[0], rect[2], y, min(y + h, y + v["balcony.rail_height_m"]), 0)
        ctx.applied("balcony.type")


def _approach(wall, x, width, commercial):
    ctx, edge, mesh = wall.ctx, wall.edge, wall.mesh
    v = ctx.traits
    base = wall.bottom
    steps = v["entry.steps"]
    if steps:
        # Only an existing raised threshold can support steps. Keep grade at zero.
        run = 0.3 * steps
        stairs = (x - width / 2, 0, x + width / 2, base)
        if base <= 0 or base > 0.18 * steps + EPS or not wall.projection(stairs, run):
            ctx.omitted("No clear approach to a raised threshold.", "entry.steps")
        else:
            ctx.reserve(edge.corners(stairs, run))
            ctx.applied("entry.steps")
            for i in range(steps):
                riser = (stairs[0], 0, stairs[2], base * (steps - i) / steps)
                edge.block(mesh, riser, i * 0.3, (i + 1) * 0.3, "CONCRETE", "#B7B6B0")
    else:
        ctx.applied("entry.steps")

    canopy, depth = v["entry.canopy"], v["entry.canopy_depth_m"]
    if canopy == "none":
        ctx.applied("entry.canopy")
        ctx.omitted("No entry canopy requested.", "entry.canopy_depth_m")
        return
    rect = (x - width / 2, base + 2.31, x + width / 2, base + 2.39)
    keys = ("entry.canopy", "entry.canopy_depth_m")
    if (
        not depth
        or wall.appearance["awning"] != "auto"
        or (commercial and v["storefront.awning"] != "none")
        or not wall.available(rect)
        or not wall.projection(rect, depth)
    ):
        ctx.omitted("No available entry canopy volume.", *keys)
        return
    material, color = {
        "slab": ("CONCRETE", "#DED9D1"),
        "glass": ("GLASS", "#8BABB5"),
        "fabric": ("SOLID", ctx.accent()),
        "tile": ("ceramic", "#594D48"),
    }[canopy]
    edge.block(mesh, rect, 0, depth, material, color)
    ctx.reserve(edge.corners(rect, depth))
    ctx.applied(*keys)


def entrance(wall, commercial, recess):
    """Dress one required door. Keep its dimensions, socket, threshold and bay."""
    ctx, mesh, edge = wall.ctx, wall.mesh, wall.edge
    v = ctx.traits
    x, span = wall.bays[wall.entry]
    base = wall.bottom
    top = base + 2.1
    door = (x - 0.5, base, x + 0.5, top)
    if span < 1 or not wall.available(door):
        raise ValueError(wall.path + ": the required door needs a clear 1 × 2.1 m bay")
    wall.placed.add("door_01")
    ctx.socket(f"{wall.part['id']}_entry", edge.point(x, base), edge.normal)
    if wall.lod == "far":
        return
    width = min(span, max(1, v["entry.width_m"]))
    opening = (x - width / 2, base, x + width / 2, top)
    if wall.appearance["sign"] == "sign_02" or not wall.available(opening):
        width, opening = 1, door
    if width != v["entry.width_m"]:
        ctx.omitted("Fit the surround to the required door and clear bay.", "entry.width_m")
    else:
        ctx.applied("entry.width_m")
    wall.cuts.append(opening)
    out = _depth(wall, opening, v["entry.depth_m"], "entry.depth_m", recess)
    if not v["entry.depth_m"]:
        ctx.applied("entry.depth_m")
    kind = v["entry.type"]
    material, color = {
        "unknown": ("SOLID", ctx.wall_color),
        "lobby": ("GLASS", "#DDEAF0"),
        "inset": ("METAL", "#596473"),
        "sliding": ("GLASS", "#91BCD2"),
        "double": ("GLASS", "#BBD1CB"),
        "shutter": ("siding", "#AAA8A4"),
        "porch": ("WOOD", "#A07C63"),
        "gate": ("slat", "#725344"),
    }[kind]
    screened = v["entry.visibility"] == "screened"
    edge.quad(mesh, door, "door_01", "#ABB0B4" if screened else "#FFFFFF", out)
    if width > 1 + EPS:
        edge.fill(mesh, opening, "slat" if screened else material, color, [door], out)
    header = (opening[0], top, opening[2], top + 0.19)
    lamp = v["lighting.entry"]
    if wall.available(header):
        wall.cuts.append(header)
        lights = []
        if lamp != "none" and v["lighting.night_brightness"] > 0:
            for offset in {"wall": [-0.36], "pendant": [0], "spots": [-0.31, 0, 0.31]}[lamp]:
                half = 0.043 if lamp == "spots" else 0.082
                light = (x + offset - half, top + 0.04, x + offset + half, top + 0.14)
                edge.quad(mesh, light, "glow", ctx.light())
                lights.append(light)
        edge.fill(mesh, header, material, color, lights)
        ctx.applied("lighting.entry")
    else:
        ctx.omitted("No clear strip above the entrance.", "lighting.entry")
    ctx.applied("entry.type", "entry.visibility")
    if wall.lod == "near":
        _approach(wall, x, width, commercial)


def _guard(wall, left, right, deck, top, out):
    edge, mesh = wall.edge, wall.mesh
    rail = wall.ctx.traits["balcony.rail"]
    hand = top - min(0.07, (top - deck) / 4)
    edge.quad(mesh, (left, hand, right, top), "METAL", "#48545C", out)
    if rail == "steel" and wall.lod == "near" and not wall.reduced:
        n = max(1, round((right - left) / 0.26))
        for i in range(n):
            u = left + (i + 0.5) * (right - left) / n
            half = min(0.024, (right - left) / (4 * n))
            edge.quad(mesh, (u - half, deck, u + half, hand), "METAL", "#55616B", out)
    else:
        finish = {
            "steel": ("METAL", "#68717A"),
            "glass": ("GLASS", "#89AFBE"),
            "concrete": ("CONCRETE", "#D4D3CB"),
            "timber": ("slat", "#92654A"),
        }[rail]
        edge.quad(mesh, (left, deck, right, hand), *finish, out, True)
    wall.ctx.applied("balcony.rail", "balcony.rail_height_m")


def _belongings(wall, index, left, right, deck, depth):
    ctx, edge, mesh = wall.ctx, wall.edge, wall.mesh
    v = ctx.traits
    if v["services.ac_position"] == "balcony" and "ac_01" in ctx.modules:
        count = wall.balcony_ac.setdefault(wall.level, 0)
        if count < v["services.ac_per_floor"] and depth >= 0.55 and right - left >= 1.15:
            ctx.module(mesh, "ac_01", edge.point(right - 0.55, deck, 0.1), edge.tangent, "mid")
            wall.balcony_ac[wall.level] = count + 1
            ctx.applied("services.ac_position", "services.ac_per_floor")
            right -= 1.05
    d = variation.sample(ctx, f"{wall.floor_path}/bay/{index}/belongings")
    ctx.applied("balcony.occupancy")
    if d[0] >= 256 * v["balcony.occupancy"] or depth < 0.67:
        return
    if v["balcony.laundry"] and d[1] < 150 and right - left >= 1.58:
        variation._laundry(
            mesh, edge, (left + right) / 2, deck, variation.SHADES[d[2] % len(variation.SHADES)]
        )
        ctx.applied("balcony.laundry")
    elif right - left >= 0.9:
        variation._plant(mesh, edge, left + 0.44, deck, 0.37, 0.87 + d[3] / 560)


def balcony(wall, index, connected):
    ctx, mesh, edge = wall.ctx, wall.mesh, wall.edge
    v = ctx.traits
    kind, depth = v["balcony.type"], v["balcony.depth_m"]
    if kind == "none":
        ctx.applied("balcony.type")
        return False
    if not depth:
        ctx.omitted("A balcony needs positive depth.", "balcony.type", "balcony.depth_m")
        return False
    if kind == "inset":
        # The window recess provides the loggia walls. Stay inside the perimeter.
        return True
    x, span = wall.bays[index]
    continuous = kind in ("continuous", "gallery")
    width = span if continuous else min(2.85, span - 0.26)
    left, right = x - width / 2, x + width / 2
    base = wall.bottom
    deck = base + (0.23 if kind == "gallery" else 0.15)
    top = deck + v["balcony.rail_height_m"]
    divider = v["balcony.divider"]
    partition = max(top, deck + 1.62) if divider != "none" else top
    # Include plants, condensers and drying racks in the same checked volume.
    rect = (left, base, right, max(partition, deck + 1.58))
    if width < 1.2 or not wall.available(rect) or not wall.projection(rect, depth):
        ctx.omitted("No clear residential balcony volume.", "balcony.type", "balcony.depth_m")
        return False
    if wall.lod == "far":
        return True
    # Narrow expansion joints keep adjoining concrete end faces distinct.
    seam = 0.002 if continuous else 0
    edge.block(mesh, (left + seam, base, right - seam, deck), 0, depth, "CONCRETE", "#E2E1D8")
    _guard(wall, left, right, deck, top, depth * 0.98)
    p = edge.point
    for end in (left, right):
        if continuous and connected and end == left:
            continue
        outer = end == left or index + 1 == len(wall.bays)
        if continuous and not outer and (divider == "none" or kind == "gallery"):
            continue
        h = top if outer and continuous else partition
        mat = "slat" if divider == "screen" else "SOLID"
        mesh.quad(p(end, deck), p(end, deck, depth), p(end, h, depth), p(end, h), mat, "#D3D2CF")
    if wall.lod == "near":
        ctx.reserve(edge.corners(rect, depth))
        if not wall.reduced:
            _belongings(wall, index, left, right, deck, depth)
    ctx.applied("balcony.type", "balcony.depth_m")
    if kind != "gallery":
        ctx.applied("balcony.divider")
    return True


def _trim(wall, rect, material, color, depth=0):
    """Clip flush paint to the remaining wall. Only project complete clear pieces."""
    edge, mesh, ctx = wall.edge, wall.mesh, wall.ctx
    if depth and wall.lod == "near":
        if not wall.has_balcony and wall.available(rect) and wall.projection(rect, depth):
            edge.block(mesh, rect, 0, depth, material, color)
            ctx.reserve(edge.corners(rect, depth))
            ctx.applied("facade.band_depth_m")
            wall.cuts.append(rect)
            return
        ctx.omitted("Kept trim flush at an opening or clearance limit.", "facade.band_depth_m")
    edge.fill(mesh, rect, material, color, wall.cuts)
    wall.cuts.append(rect)


def _aged(color, amount):
    shade = round(255 * (1 - amount))
    return tint(color, "#" + f"{shade:02X}" * 3)


def surface(wall):
    ctx, edge = wall.ctx, wall.edge
    v = ctx.traits
    width = edge.width
    base, top = wall.bottom, wall.top
    ground = wall.level == 1
    style = v["facade.articulation"]
    color = _aged(ctx.wall_color, 0.23 * v["facade.weathering"])
    material = wall.appearance["wall"]
    if wall.lod == "far" or wall.reduced:
        edge.fill(wall.mesh, (0, base, width, top), material, color, wall.cuts)
        return
    depth = v["facade.band_depth_m"]
    if not depth:
        ctx.applied("facade.band_depth_m")
    corner = v["facade.corner"]
    wash = v["lighting.wash"]
    if wash != "none" and v["lighting.night_brightness"]:
        if wash == "columns":
            for x, span in wall.bays:
                left = x - span / 2
                _trim(wall, (left, base, left + 0.045, top), "glow", ctx.light())
        elif (wash == "base" and ground) or (
            wash == "cornice" and wall.level == wall.part["floors"]
        ):
            y = top - 0.09 if wash == "cornice" else base + 0.14
            _trim(wall, (0, y, width, y + 0.06), "glow", ctx.light())
    ctx.applied("lighting.wash")
    if ground:
        finish = {
            "render": "plaster",
            "tile": "tile",
            "stone": "CONCRETE",
            "timber": "slat",
            "metal": "METAL",
            "concrete": "CONCRETE",
        }[v["facade.base_finish"]]
        tone = "#827F76" if v["facade.base_finish"] == "stone" else _aged(color, 0.23)
        _trim(wall, (0, base, width, base + 0.36), finish, tone)
        ctx.applied("facade.base_finish")
    if corner != "plain":
        band = min(0.24 if corner == "wrapped" else 0.095, width / 5)
        tone = ctx.accent() if corner == "highlighted" else _aged(color, 0.26)
        for l in (0, width - band):
            _trim(wall, (l, base, l + band, top), "SOLID", tone)
    band = {"bands": 0.24, "panels": 0.048, "curtain_wall": 0.15}.get(style, 0)
    if band:
        _trim(wall, (0, top - band, width, top), "METAL", _aged(color, 0.36), depth)
    fin = v["facade.vertical_fins"]
    if style in ("pilasters", "curtain_wall") or fin != "none":
        mat = {"metal": "METAL", "concrete": "CONCRETE", "wood": "WOOD"}.get(fin, material)
        half = 0.085 if style == "pilasters" else 0.037
        for x, span in wall.bays:
            center = x - span / 2
            foot = base + 0.36 if ground else base
            rect = (max(0, center - half), foot, min(width, center + half), top - band)
            _trim(wall, rect, mat, _aged(color, 0.35), depth)
    if wall.lod == "near":
        pitch = v["facade.joint_pitch_m"]
        if style != "plain":
            # Thin lines are sampled at a whole multiple of their pitch on wide fronts.
            count = int(width / pitch)
            stride = 1 + count // 48
            for i in range(stride, count + 1, stride):
                x = i * pitch
                w = min(pitch / 4, 0.056 if style == "lattice" else 0.015)
                rect = (x - w, base, min(width, x + w), top)
                _trim(wall, rect, "WOOD" if style == "lattice" else "SOLID", _aged(color, 0.22))
            ctx.applied("facade.joint_pitch_m")
        soot = v["facade.soot"]
        if soot:
            _trim(wall, (0, top - 0.32, width, top), material, _aged(color, 0.5 * soot))
        stains = v["facade.stains"]
        if stains:
            for i, (x, span) in enumerate(wall.bays):
                d = variation.sample(ctx, f"{wall.floor_path}/bay/{i}/weather")
                left = x - span * 0.45
                rect = (left, top - 0.43 - d[0] / 280, left + span * (0.035 + 0.16 * stains), top)
                _trim(wall, rect, material, _aged(color, stains * (0.11 + d[1] / 850)))
        ctx.applied("facade.soot", "facade.stains")
    edge.fill(wall.mesh, (0, base, width, top), material, color, wall.cuts)
    ctx.applied("facade.articulation", "facade.corner", "facade.vertical_fins", "facade.weathering")


def finish(ctx):
    """Distinguish disabled treatments and missing opportunities from unsupported fields."""
    v = ctx.traits
    if not v["services.service_door"]:
        ctx.applied("services.service_door")
    else:
        ctx.omitted("No clear alley entrance.", "services.service_door")
    if v["services.ac_position"] == "balcony":
        if not v["services.ac_per_floor"]:
            ctx.applied("services.ac_position", "services.ac_per_floor")
        ctx.omitted(
            "No room on residential balconies.", "services.ac_position", "services.ac_per_floor"
        )
    if v["balcony.type"] == "none" and ctx.r["appearance"]["balcony"] in ("auto", "none"):
        ctx.applied("balcony.type")
    for group, reason in (
        ("balcony", "No eligible automatic residential balcony."),
        ("entry", "No clear principal entrance for this treatment."),
        ("windows", "No matching exposed window opening."),
        ("facade", "No eligible wall area for this treatment."),
        ("lighting", "No matching illuminated surface."),
    ):
        ctx.omitted(reason, *(key for key in v if key.startswith(group + ".")))
