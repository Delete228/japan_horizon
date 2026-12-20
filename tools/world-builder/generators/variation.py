"""Shared finishes for streetscape records, in the local frame of each wall."""

from hashlib import sha256

from mesh import tint

WARM = ("#FFDEA2", "#FFEDC6", "#FBAE75", "#FDF3D8", "#FFDB8F")
COOL = ("#EDF8FF", "#C9EAF1", "#FAF8D8", "#FFE1A7")
SHADES = ("#EEE9DF", "#BBBEC2", "#F0CCAB", "#CAADA1", "#D6DFEE", "#AFC4CA")
DARK = ("#63718B", "#C3E1EE", "#DFE8F7", "#8B9CA9", "#A4BABC", "#C5AF99", "#6D777E")
FRAME = ("#3E474E", "#676767", "#77675B", "#B3BCC0", "#506074")
GLAZING = ("#587D91", "#588791", "#597588", "#7F919B", "#667582", "#56718D")
GUARD = ("#D8D6CA", "#E7DFCE", "#C5CCD0", "#8A7668", "#B8BBB4", "#DABFAD")


def sample(ctx, purpose):
    """Stable channels for continuous quantities, independent of iteration and LOD."""
    r = ctx.r
    key = f"jh.building.v1|{ctx.world}|{r['id']}|{r['generation_key']}|{purpose}|sample"
    return sha256(key.encode("ascii")).digest()


def enabled(byte, percent):
    return byte * 100 // 256 < percent


def pane(mesh, ctx, edge, rect, name, path, index, lod, out=0, curtain=False):
    """Tint one apartment or a shared bank of office desks. Respect pinned glass."""
    settings = ctx.r["appearance"].get("streetscape")
    if not settings:
        edge.quad(mesh, rect, name, out=out)
        return
    office = ctx.r["style"] in ("glass_office", "tile_office", "school_bar", "civic_block")
    purpose = f"{path}/bay/{index}"
    d = sample(ctx, purpose + "/pane")
    # Most occupants in an open office share a light switch.
    room = sample(ctx, f"{path}/office/{index // 4}") if office and d[4] < 220 else d
    lit = enabled(room[0], settings["lights"])
    varied = enabled(d[1], settings["windows"])
    if varied and not ctx.explicit_window and name in ("window_01", "window_02"):
        options = [k for k in ("window_01", "window_02") if k in ctx.modules]
        name = ctx.pick(purpose + "/window", options)
    if lit:
        colors = COOL if office else WARM
        color = colors[room[2] % len(colors)] if varied else "#FFEAC0"
        if curtain:
            # Individual office glazing remains darker than neon or a bare bulb.
            color = tint(color, ("#ACB6C7", "#CCD5D3", "#9CA4A7", "#D7CDB1")[room[3] % 4])
        else:
            ctx.dependencies.add(f"modules/{name}/module.toml")
        mat = "glow" if curtain else name.replace("window_", "lit_")
    else:
        color = DARK[d[2] % len(DARK)] if varied else "#FFFFFF"
        mat = "GLASS" if curtain else name
        if curtain:
            color = tint(color, ctx.palette_color("glazing", "glass", GLAZING))
    edge.quad(mesh, rect, mat, color, out, tile=curtain)
    if lod != "near" or out >= -0.03 or not varied or name == "window_04":
        return
    x0, y0, x1, y1 = rect
    shade = tint(SHADES[d[3] % len(SHADES)], "#AEB6BF" if not lit else color)
    if d[5] < 100 or office:
        # Roll blinds sit just inside the reveals. Offices also show a ceiling strip.
        low = y1 - (y1 - y0) * (0.13 + d[6] / 430)
        if d[5] < 174:
            edge.quad(mesh, (x0 + 0.04, low, x1 - 0.04, y1 - 0.06), "SOLID", shade, out + 0.014)
            edge.quad(mesh, (x0 + 0.04, low, x1 - 0.04, low + 0.04), "METAL", "#72767E", out + 0.022)
        elif lit:
            edge.quad(
                mesh, (x0 + 0.12, y1 - 0.22, x1 - 0.12, y1 - 0.15), "glow", "#FFFCEA", out + 0.014
            )
    elif d[5] < 208:
        for x, sign in ((x0 + 0.045, 1), (x1 - 0.045, -1)):
            w = (x1 - x0) * (0.12 + d[6] / 900)
            p = edge.point
            mesh.quad(
                p(x, y0 + 0.07, out + 0.015),
                p(x + sign * w * 0.8, y0 + 0.07, out + 0.015),
                p(x + sign * w, y1 - 0.065, out + 0.015),
                p(x, y1 - 0.065, out + 0.015),
                "SOLID",
                shade,
            )


def shop(wall, name, rect, out, index):
    """Give each display its own shade. The tenant switches the lights together."""
    l, _, r, t = rect
    d = sample(wall.ctx, f"{wall.floor_path}/bay/{index}/display")
    color = "#FFFFFF"
    if enabled(d[0], wall.street["windows"]):
        color = ("#F5EDD2", "#E0F0EA", "#D0D8E6", "#FCE0CD")[d[1] % 4]
    wall.edge.quad(wall.mesh, rect, name, color, out)
    if out > -0.03 or not enabled(sample(wall.ctx, "shop_light")[0], wall.street["lights"]):
        return
    light = "#FFFCD6" if name == "shop_01" else "#FFAF59"
    wall.edge.quad(wall.mesh, (l + 0.10, t - 0.16, r - 0.10, t - 0.08), "glow", light, out + 0.02)


def _plant(mesh, edge, x, y, z, h):
    edge.block(mesh, (x - 0.14, y, x + 0.14, y + 0.24), z - 0.13, z + 0.13, "SOLID", "#A55F40")
    p = edge.point
    for i, color in enumerate(("#678048", "#5D7947", "#8DAB5A")):
        tip = p(x + (i - 1) * 0.21, y + h - abs(i - 1) * 0.23, z + (i % 2) * 0.12)
        mid = p(x + (i - 1) * 0.14, y + h * 0.65, z - 0.12)
        foot = p(x, y + 0.22, z)
        for sign in (-1, 1):
            c = p(x + (i - 1) * 0.14 + sign * 0.14, y + h * 0.62, z + 0.15)
            mesh.tri(foot, c, mid, "SOLID", color)
            mesh.tri(mid, c, tip, "SOLID", color)


def _laundry(mesh, edge, x, y, dye):
    # A rack rests on the slab, clear of the sliding door and railing.
    for post in (x - 0.62, x + 0.62):
        edge.quad(mesh, (post - 0.02, y, post + 0.02, y + 1.58), "METAL", "#C6C9CA", 0.53)
    edge.quad(mesh, (x - 0.68, y + 1.54, x + 0.68, y + 1.58), "METAL", "#93969A", 0.54)
    edge.quad(mesh, (x - 0.54, y + 0.79, x - 0.05, y + 1.58), "SOLID", "#F4F2E8", 0.56)
    edge.quad(mesh, (x + 0.04, y + 0.91, x + 0.51, y + 1.58), "SOLID", dye, 0.56)
    edge.quad(mesh, (x + 0.04, y + 1.02, x + 0.51, y + 1.10), "SOLID", "#F6EDE3", 0.57)


def dress_balcony(wall, index, width):
    """Add belongings only in the checked volume above a near balcony."""
    if wall.lod != "near":
        return
    d = sample(wall.ctx, f"{wall.floor_path}/bay/{index}/belongings")
    if not enabled(d[0], wall.street["balconies"]):
        return
    mesh, edge = wall.mesh, wall.edge
    x, y = wall.bays[index][0], wall.bottom + 0.16
    # Keep plants and drying racks inside the rail. A small condenser uses its
    # simplified grille because the lower half is hidden behind the guard.
    if d[1] < 92:
        _laundry(mesh, edge, x, y, ("#7094BB", "#E3AD9C", "#697981", "#D1DBC0")[d[2] % 4])
    elif d[1] < 146 and width >= 2.36 and "ac_01" in wall.ctx.modules:
        wall.ctx.module(mesh, "ac_01", edge.point(x + width / 2 - 0.58, y, 0.20), edge.tangent, "mid")
    else:
        side = -1 if d[2] < 128 else 1
        _plant(mesh, edge, x + side * (width / 2 - 0.45), y, 0.42, 1.02 + d[3] / 550)
        if d[4] < 100:
            _plant(mesh, edge, x - side * (width / 2 - 0.45), y, 0.42, 0.81)


def guard_style(ctx, profile):
    if profile == "toyosu":
        options = ["glass", "frosted"]
    elif profile == "danchi":
        options = ["tile", "rail", "slatted"]
    elif profile in ("yanaka", "asakusa"):
        options = ["wood", "rail"]
    else:
        options = ["tile", "rail", "glass", "slatted"]
    return ctx.pick("guard", options)


def balcony(wall, index, gallery, connected):
    """Build an adaptive balcony. Use full bay widths on continuous galleries."""
    mesh, edge, ctx = wall.mesh, wall.edge, wall.ctx
    x, span = wall.bays[index]
    width = span if gallery else min(2.85, span - 0.12)
    if width < 1.62:
        return False
    l, r = x - width / 2, x + width / 2
    bottom = wall.bottom
    rect = (l, bottom, r, bottom + 1.79)
    if not wall.available(rect) or not wall.projection(rect, 0.9):
        return False
    if wall.lod == "far":
        return True
    if wall.lod == "near":
        ctx.reserve(edge.corners(rect, 0.9))
    style = guard_style(ctx, wall.street["profile"])
    rail = ctx.palette_color("rail_color", "frame", FRAME)
    finish = ctx.palette_color("guard_color", "guard", GUARD)
    if style in ("glass", "frosted"):
        finish = "#68919C" if style == "glass" else "#ADBFC7"
    deck, hand = bottom + 0.16, bottom + 1.03
    edge.block(mesh, (l, bottom, r, deck), 0, 0.9, "CONCRETE", "#E5E1D8")
    edge.quad(mesh, (l, hand, r, hand + 0.07), "METAL", rail, 0.89)
    if style in ("rail", "slatted"):
        if style == "rail":
            n = round(width / (0.24 if wall.lod == "near" else 0.61))
            for i in range(n):
                u = l + width * (i + 0.5) / n
                edge.quad(mesh, (u - 0.026, deck, u + 0.026, hand), "METAL", rail, 0.85)
        else:
            for i in range(4):
                low = deck + 0.22 * i
                edge.quad(mesh, (l, low, r, low + 0.15), "METAL", finish, 0.85)
    else:
        material = {"wood": "slat", "tile": "tile"}.get(style, "GLASS")
        edge.quad(mesh, (l, deck, r, hand), material, finish, 0.85, True)
    p = edge.point
    for end in (l, r):
        # Each gallery bay owns its right divider. Close the left end after gaps.
        if connected and end == l:
            continue
        top = bottom + (1.78 if gallery and index % 2 == 0 else 1.1)
        mesh.quad(p(end, deck), p(end, deck, 0.85), p(end, top, 0.85), p(end, top), "SOLID", finish)
    if wall.lod == "near":
        for u in (l + 0.05, x, r - 0.05):
            edge.quad(mesh, (u - 0.035, deck, u + 0.035, hand), "METAL", rail, 0.876)
        mesh.quad(p(l, hand, 0.80), p(r, hand, 0.80), p(r, hand, 0.89), p(l, hand, 0.89), "METAL", rail)
        dress_balcony(wall, index, width)
    return True
