"""Commercial openings and fitted graphics for resolved building traits.

SPDX-License-Identifier: GPL-3.0-only
"""

from math import ceil

from . import trait_facade
from .facade_v1 import COMMERCIAL, _occupant, _recess
from .frontage import (
    NEON,
    PAINT,
    Mounts,
    _billboard,
    _blade,
    _board,
    _convenience,
    _counter,
    _lantern,
    _noren,
)
from .variation import sample


def _limit(v):
    return ceil(v["signs.panel_count"] * v["signs.density"])


def _display(wall, i, rect, kind, accent):
    ctx, edge, mesh = wall.ctx, wall.edge, wall.mesh
    v = ctx.traits
    wall.cuts.append(rect)
    l, b, r, t = rect
    out = _recess(mesh, edge, wall.part, rect, 0.095) if wall.lod == "near" else 0
    if kind == "shutter":
        finish = {
            "slatted": "shutter_01",
            "solid": "METAL",
            "mesh": "siding",
            "none": wall.appearance["wall"],
        }[v["storefront.shutters"]]
        edge.quad(mesh, rect, finish, "#ACAFAF", out)
        ctx.applied("storefront.shutters")
        return
    seed = sample(ctx, f"{wall.floor_path}/display/{i}")
    detailed = seed[0] / 256 < v["storefront.display_density"]
    material = "shop_02" if kind in ("restaurant", "stall") else "shop_01"
    color = ["#FBE2C1", "#DEE9F2", "#D3F0EF", "#F8EDCC"][seed[1] % 4]
    edge.quad(mesh, rect, material if detailed else "GLASS", color if detailed else "#557784", out)
    ctx.applied("storefront.display_density")
    if out >= 0:
        return
    if v["storefront.shutters"] != "none":
        finish = {"slatted": "siding", "solid": "METAL", "mesh": "clad"}[v["storefront.shutters"]]
        edge.quad(mesh, (l, t - 0.11, r, t), finish, "#AFA79F", out + 0.012)
    ctx.applied("storefront.shutters")
    if v["lighting.night_brightness"]:
        edge.quad(mesh, (l, t - 0.17, r, t - 0.12), "glow", ctx.light(), out + 0.018)
    if kind in ("convenience", "arcade"):
        edge.quad(mesh, (l, b + 0.34, r, b + 0.43), "SOLID", accent, out + 0.02)


def _awning(edge, rect, depth, material, color, striped, mesh, lod):
    if lod == "far":
        return
    edge.block(mesh, rect, 0, depth - 0.01, material, color)
    if striped:
        l, b, r, t = rect
        n = max(2, min(60, round((r - l) / 0.38)))
        for i in range(0, n, 2):
            edge.quad(
                mesh,
                (l + (r - l) * i / n, b, l + (r - l) * (i + 1) / n, t),
                "SOLID",
                "#FFF3CE",
                depth,
            )


def _shop_fittings(wall, accent):
    ctx = wall.ctx
    v = ctx.traits
    mounts = Mounts(wall.record, ctx, wall.part, wall.face)
    base = wall.bottom
    depth = v["storefront.awning_depth_m"]
    kind = v["storefront.awning"]
    awning = (0.07, base + 2.36, mounts.width - 0.07, base + 2.52)
    if kind == "none":
        ctx.applied("storefront.awning")
    elif depth > 0.02 and wall.appearance["awning"] == "auto" and wall.available(awning):
        mat, color = {
            "metal": ("METAL", "#758999"),
            "fabric": ("SOLID", accent),
            "tile": ("ceramic", "#665758"),
        }[kind]
        if mounts.mount(
            awning, depth, _awning, mat, color, v["storefront.awning_pattern"] == "striped"
        ):
            ctx.applied(
                "storefront.awning", "storefront.awning_depth_m", "storefront.awning_pattern"
            )
    curtain = v["storefront.curtain"]
    if curtain == "none":
        ctx.applied("storefront.curtain")
    if curtain != "none" and wall.entry is not None:
        x, w = wall.bays[wall.entry]
        radius = min(0.97, w * 0.49)
        rect = (x - radius, base + (2.11 if curtain == "short" else 1.86), x + radius, base + 2.34)
        if rect[3] <= wall.top and mounts.mount(rect, 0.13, _noren, accent):
            ctx.applied("storefront.curtain")
    count = v["storefront.lanterns"]
    placed = 0
    for i in range(count):
        x = (i + 0.5) * mounts.width / count
        if wall.entry is not None and abs(wall.bays[wall.entry][0] - x) < 0.78:
            continue
        rect = (x - 0.19, base + 1.76, x + 0.19, base + 2.32)
        lit = v["lighting.night_brightness"] > 0
        color = "#F94A2E" if i % 3 else "#FFF0C3"
        if rect[3] <= wall.top and mounts.mount(
            rect, 0.58, _lantern, ctx.light(color) if lit else color, lit
        ):
            placed += 1
    if placed == count:
        ctx.applied("storefront.lanterns")
    else:
        ctx.omitted(
            f"Fitted {placed} of {count} lanterns with a free entrance.", "storefront.lanterns"
        )
    if v["storefront.type"] == "stall" and v["signs.lettering"] == "reviewed" and _enabled(wall):
        for i, (mid, span) in enumerate(wall.bays):
            if i != wall.entry and span >= 1.25:
                w = min(1.1, span * 0.45)
                if mounts.mount(
                    (mid - w, base + 0.82, mid + w, base + 1.69),
                    0.42,
                    _counter,
                    "08",
                    v["lighting.night_brightness"] > 0,
                ):
                    ctx.sign_count += 1
                    break


def _enabled(wall):
    v = wall.ctx.traits
    return (
        wall.appearance["sign"] == "auto"
        and v["signs.format"] != "none"
        and wall.ctx.sign_count < _limit(v)
    )


def _graphics(wall, accent):
    ctx = wall.ctx
    v = ctx.traits
    seed = sample(ctx, wall.floor_path + "/panel")
    brand = seed[0] % 16
    if wall.level == 1 and v["storefront.type"] == "convenience":
        brand = 5
    if wall.level == 1 and v["storefront.type"] in ("stall", "restaurant"):
        brand = 6 + seed[0] % 4
    target = _occupant(wall.record, wall.part, wall.level)
    if wall.level > 1 and not target.get("accent") and target.get("tenant") not in ctx.colors:
        accent = PAINT[brand]
    mode = v["signs.illumination"]
    light = None
    if mode != "none" and v["lighting.night_brightness"]:
        light = ctx.light({"neon": NEON[brand], "box": "#FFF2D1", "backlit": accent}[mode])
    return f"{brand + 1:02}", accent, light


def _abstract(edge, rect, depth, lettering, color, light, vertical, mesh, lod):
    """Partition the surface so a zero-clearance sign needs no offset or decal."""
    l, b, r, t = rect
    if depth:
        edge.block(mesh, rect, 0, depth - 0.012, "METAL", "#3B4249")
    holes = []
    if lod != "far":

        def mark(a, y, c, h, mat, tone):
            x0, y0, x1, y1 = (y, a, h, c) if vertical else (a, y, c, h)
            box = (l + x0 * (r - l), b + y0 * (t - b), l + x1 * (r - l), b + y1 * (t - b))
            holes.append(box)
            edge.quad(mesh, box, mat, tone, depth)

        if light:
            for y in (0.02, 0.91):
                mark(0, y, 1, y + 0.07, "glow", light)
        if lettering != "none":
            for i in range(5):
                x = 0.29 + 0.09 * i
                mark(x, 0.27, x + 0.066, 0.58 if i % 2 else 0.74, "SOLID", "#FFF1CD")
            mark(0.09, 0.38, 0.23, 0.62, "SOLID", "#FFB24A")
    edge.fill(mesh, rect, "SOLID", color, holes, depth)


def _panel(mounts, wall, rect, accent, kind, vertical=False):
    if (
        not _enabled(wall)
        or (rect[2] - rect[0] < 0.45 and kind != "blade")
        or not wall.available(rect)
    ):
        return False
    ctx = wall.ctx
    v = ctx.traits
    brand, color, light = _graphics(wall, accent)
    lettering = v["signs.lettering"]
    depth = 0.18
    if kind == "blade":
        depth = v["signs.blade_width_m"]
        if depth < 0.32:
            return False
    if lettering != "reviewed":
        ok = mounts.mount(rect, depth, _abstract, lettering, color, light, vertical)
    elif kind == "blade":
        ok = mounts.mount(rect, depth, _blade, brand, color, light)
    else:
        poster = kind == "poster"
        panel = (
            f"ad_p{(int(brand) - 1) % 8 + 1:02d}"
            if poster
            else ("ad_v" if vertical else "ad_h") + brand
        )
        draw = _convenience if kind == "convenience" else _board
        ok = mounts.mount(rect, depth, draw, panel, color, light)
    if not ok:
        return False
    ctx.sign_count += 1
    ctx.applied("signs.format", "signs.lettering", "signs.orientation", "signs.illumination")
    ctx.applied(
        {"blade": "signs.blade_width_m", "poster": "signs.poster_ratio"}.get(
            kind, "signs.fascia_height_m"
        )
    )
    return True


def shopfront(wall, accent):
    """Keep one required door. Shop glass and signage occupy only remaining bays."""
    ctx = wall.ctx
    v = ctx.traits
    kind = v["storefront.type"]
    if wall.appearance["shop"] == "none" or kind == "none":
        if kind == "none":
            ctx.applied("storefront.type")
        for i in range(len(wall.bays)):
            if i != wall.entry:
                wall.window(i)
        trait_facade.surface(wall)
        return
    closed = kind == "shutter"
    ctx.applied("storefront.type")
    base = v["storefront.base_panel_m"]
    for i, (x, span) in enumerate(wall.bays):
        if i == wall.entry:
            continue
        if (
            ctx.explicit_window
            and wall.part["floors"] == 1
            and wall.appearance["window"] not in wall.placed
        ):
            wall.window(i)
            continue
        w = (span - 0.09) * (1 if closed else v["storefront.glazing_ratio"])
        bottom = wall.bottom + (0.02 if closed else base)
        rect = (x - w / 2, bottom, x + w / 2, min(wall.top - 0.1, wall.bottom + 2.33))
        if w >= 0.24 and rect[3] - bottom > 0.6 and wall.available(rect):
            if wall.lod != "far":
                _display(wall, i, rect, kind, accent)
            if not closed:
                ctx.applied("storefront.glazing_ratio", "storefront.base_panel_m")
        elif not closed and not w:
            ctx.applied("storefront.glazing_ratio")
    if not closed and wall.entry is not None:
        if wall.lod == "near":
            _shop_fittings(wall, accent)
            fmt = v["signs.format"]
            mounts = Mounts(wall.record, ctx, wall.part, wall.face)
            if (
                _enabled(wall)
                and fmt in ("blade", "both", "stack")
                and v["signs.orientation"] != "horizontal"
            ):
                rect = (0.05, wall.bottom + 2.13, 0.29, wall.top - 0.04)
                if rect[3] - rect[1] > 0.8:
                    _panel(mounts, wall, rect, accent, "blade", True)
            if _enabled(wall) and fmt != "blade":
                h = v["signs.fascia_height_m"]
                y = wall.top - 0.06
                pad = max(0.14, (mounts.width - 3.2) / 2) if fmt == "directory" else 0.14
                rect = (pad, y - h, mounts.width - pad, y)
                if (
                    h >= 0.12
                    and rect[2] - rect[0] >= 0.45
                    and y - h >= wall.bottom + 2.34
                    and wall.available(rect)
                    and not _panel(mounts, wall, rect, accent, kind)
                ):
                    ctx.flush_signs[wall.floor_path] = (rect, _graphics(wall, accent))
                    ctx.sign_count += 1
                    ctx.applied(
                        "signs.format",
                        "signs.fascia_height_m",
                        "signs.lettering",
                        "signs.illumination",
                        "signs.orientation",
                    )
        if wall.floor_path in ctx.flush_signs:
            rect, (brand, color, light) = ctx.flush_signs[wall.floor_path]
            wall.cuts.append(rect)
            if v["signs.lettering"] == "reviewed" and wall.lod != "far":
                wall.edge.quad(wall.mesh, rect, "ad_h" + brand, color)
            else:
                _abstract(
                    wall.edge,
                    rect,
                    0,
                    v["signs.lettering"],
                    color,
                    light,
                    False,
                    wall.mesh,
                    wall.lod,
                )
    trait_facade.surface(wall)


def upper_signs(wall, accent):
    """Fit a tenant strip after the window cuts, within the shared panel limit."""
    if wall.entry is None or wall.level <= 1 or not _enabled(wall):
        return
    ctx = wall.ctx
    mounts = Mounts(wall.record, ctx, wall.part, wall.face)
    v = ctx.traits
    fmt = v["signs.format"]
    w = mounts.width
    a, b = wall.bottom, wall.top
    if fmt in ("both", "stack", "blade") and v["signs.orientation"] != "horizontal":
        for x in (w - 0.23, 0.23):
            if _panel(mounts, wall, (x - 0.12, a + 0.1, x + 0.12, b - 0.11), accent, "blade", True):
                break
    if (
        v["signs.poster_ratio"]
        and wall.bays
        and sample(ctx, wall.floor_path + "/poster")[0] / 256 < v["signs.poster_ratio"]
    ):
        # Use the end pier between the corner and the first opening. A poster never replaces a window.
        edge = min(
            (l for l, low, r, t in wall.cuts if t > a + 0.1 and low < b - 0.1 and r > 0), default=0
        )
        width = min(edge - 0.17, (b - a - 0.20) * 0.75)
        if width >= 0.55:
            rect = (0.06, a + 0.09, 0.06 + width, a + 0.09 + width / 0.75)
            _panel(mounts, wall, rect, accent, "poster", True)
    if fmt not in ("blade", "directory"):
        h = v["signs.fascia_height_m"]
        if h >= 0.12 and w > 1.4:
            for y in (a + 0.04, b - 0.05 - h):
                pad = 2.6 if wall.bays and wall.bays[0][0] - wall.bays[0][1] / 2 > 1.5 else 0.43
                rect = (pad, y, w - 0.43, y + h)
                if _panel(mounts, wall, rect, accent, "fascia"):
                    break


def decorate(record, ctx, mesh, lod):
    v = ctx.traits
    if lod == "near":
        if v["signs.format"] == "none":
            ctx.applied("signs.format")
        elif record["appearance"]["sign"] == "auto":
            if v["signs.roof_board"]:
                for p in record["parts"]:
                    face = next((f for f in p["faces"] if f["role"] == "front"), None)
                    if not face or p["roof"] != "flat" or ctx.sign_count >= _limit(v):
                        continue
                    top = _occupant(record, p, p["floors"])
                    if top["use"] not in COMMERCIAL:
                        continue
                    mounts = Mounts(record, ctx, p, face)
                    w = min(mounts.width - 0.4, 16)
                    if w < 3:
                        continue
                    x = (mounts.width - w) / 2
                    y = p["base_m"] + p["height_m"]
                    rect = (x, y - 0.16, x + w, y + 0.7 + w / 4)
                    color = top.get("accent") or ctx.accent(top.get("tenant"))
                    light = (
                        ctx.light()
                        if v["signs.illumination"] != "none" and v["lighting.night_brightness"]
                        else None
                    )
                    if v["signs.lettering"] == "reviewed":
                        brand = f"{1 + sample(ctx, p['id'] + '/roof/sign')[0] % 16:02}"
                        ok = mounts.mount(rect, 0.6, _billboard, brand, color, light)
                    else:
                        ok = mounts.mount(
                            rect, 0.26, _abstract, v["signs.lettering"], color, light, False
                        )
                    if ok:
                        ctx.sign_count += 1
                        ctx.applied(
                            "signs.roof_board",
                            "signs.format",
                            "signs.illumination",
                            "signs.lettering",
                        )
            else:
                ctx.applied("signs.roof_board")
            ctx.applied("signs.panel_count", "signs.density")
        for prefix, reason in (
            ("signs.", "No eligible commercial strip within the panel budget and clearance."),
            ("storefront.", "No exposed automatic shop bay or insufficient clear space."),
        ):
            ctx.omitted(reason, *(k for k in v if k.startswith(prefix)))
    for draw in ctx.frontage:
        draw(mesh, lod)
