"""Workshops and industrial buildings have a separate loading-bay layout."""

from .. import placement, roofs, trait_facade, variation
from ..surfaces import EPS, Edge


def _shutter(mesh, edge, rect, lod):
    x0, y0, x1, y1 = rect
    if abs(x1 - x0 - 2.4) < EPS and abs(y1 - y0 - 2.4) < EPS:
        edge.quad(mesh, rect, "shutter_01")
    elif lod == "near":
        for i in range(int((y1 - y0) / 0.1) + 1):
            bottom = y0 + i * 0.1
            top = min(y1, bottom + 0.1)
            groove = min(top, bottom + 0.012)
            if groove > bottom + EPS:
                edge.quad(mesh, (x0, bottom, x1, groove), "METAL", "#545960", tile=True)
            if top > groove + EPS:
                edge.quad(mesh, (x0, groove, x1, top), "METAL", "#A7AFB1", tile=True)
    else:
        edge.quad(mesh, rect, "METAL", "#929B9F", tile=True)


def _loading_trim(mesh, ctx, part, face, edge, rect, bay, lod, steel):
    l, b, r, t = rect
    # Stop tracks at the jambs. The declared opening remains fully clear.
    for start in (l - 0.16, r):
        strip = (start, b, start + 0.16, t + 0.12)
        if not placement.permitted(ctx, ctx.r, part, face, edge, strip, 0.152):
            continue
        edge.block(mesh, strip, 0, 0.14, "METAL", steel)
        if lod != "near":
            continue
        ctx.reserve(edge.corners(strip, 0.152))
        p = edge.point
        for i in range(min(6, int((t - b) / 0.24))):
            y = b + 0.24 * i
            mesh.quad(
                p(start, y, 0.152),
                p(start + 0.16, y + 0.09, 0.152),
                p(start + 0.16, y + 0.21, 0.152),
                p(start, y + 0.12, 0.152),
                "SOLID",
                "#F6B92C",
            )
    x = (l + r) / 2
    if ctx.traits and ctx.traits["lighting.entry"] not in ("wall", "spots"):
        return
    spot = ctx.traits and ctx.traits["lighting.entry"] == "spots"
    half = 0.15 if spot else 0.44
    lamp = (x - half, t + 0.015, x + half, t + 0.112)
    if placement.permitted(ctx, ctx.r, part, face, edge, lamp, 0.25):
        if lod == "near":
            ctx.reserve(edge.corners(lamp, 0.25))
        if ctx.traits:
            ctx.applied("lighting.entry")
            lit = ctx.traits["lighting.night_brightness"] > 0
            color = ctx.light() if lit else "#CCCFCE"
        else:
            lit = variation.enabled(
                variation.sample(ctx, f"loading/{bay}")[0],
                ctx.r["appearance"]["streetscape"]["lights"],
            )
            color = "#FFF1B7" if lit else "#CCCFCE"
        edge.block(mesh, lamp, 0, 0.24, "METAL", steel)
        edge.quad(
            mesh,
            (x - (half - 0.05), t + 0.025, x + (half - 0.05), t + 0.101),
            "glow" if lit else "SOLID",
            color,
            0.25,
        )


def _clerestory(mesh, ctx, edge, cuts, face, mid, spring, pitch, bay, lod):
    """Group clerestory panes into strips over individual working bays."""
    window = ctx.r["appearance"]["window"]
    w, h, _ = ctx.modules[window]["size_m"]
    total = (
        max(1, min(5, int((pitch - 0.3) / (w + 0.075))))
        if ctx.r["appearance"].get("streetscape")
        or ctx.traits
        and ctx.traits["windows.layout"] in ("ribbon", "strip", "grid")
        else 1
    )
    path = f"part/{ctx.r['parts'][0]['id']}/face/{face['id']}/floor/1"
    for i in range(total):
        center = mid + (i - (total - 1) / 2) * (w + 0.075)
        rect = (center - w / 2, spring - h - 0.3, center + w / 2, spring - 0.3)
        cuts.append(rect)
        pane = trait_facade.pane if ctx.traits else variation.pane
        pane(mesh, ctx, edge, rect, window, path, 5 * bay + i, lod)


def _ribs(mesh, ctx, part, face, edge, count, spring, steel, lod):
    base = part["base_m"]
    if edge.width / count < 1.5:
        return
    for i in range(count + 1):
        x = (edge.width - 0.10) * i / count
        panel = (x, base, x + 0.10, spring - 0.16)
        if placement.permitted(ctx, ctx.r, part, face, edge, panel, 0.08):
            if lod == "near":
                ctx.reserve(edge.corners(panel, 0.08))
            edge.block(mesh, panel, 0, 0.08, "METAL", steel)


def generate(record, style, params, ctx, mesh, lod):
    part = record["parts"][0]
    faces = {f["edge"]: f for f in part["faces"]}
    front = next(i for i, f in faces.items() if f["role"] == "front")
    street = Edge.of(part, front)
    count = params["spans"]
    width = street.width / count
    dw, dh = params["door_m"]
    base = part["base_m"]
    spring = base + part["floor_heights_m"][0]
    if params["door_spans"] and (dw > width - 0.4 + EPS or base + dh > spring - 0.3 + EPS):
        raise ValueError("build.params.door_m: allow 0.2 m at each side and 0.3 m above the door")
    appearance = record["appearance"]
    window = appearance["window"]
    w, h, _ = ctx.modules[window]["size_m"]
    details = appearance.get("streetscape")
    steel = (
        ctx.palette_color("steel", "steel", ("#456478", "#994B39", "#507A71", "#546475"))
        if details
        else "#445764"
    )
    if ctx.traits:
        steel = ctx.accent()
        details = True
        if ctx.traits["lighting.entry"] == "none":
            ctx.applied("lighting.entry")
        else:
            ctx.omitted("Loading bays need clearance for wall lamps or spots.", "lighting.entry")
    service = placement.details(mesh, ctx, record, part, lod)
    office = next((i for i in range(count) if i not in params["door_spans"]), -1)
    holes = []
    fitted_window = False
    for bay in range(count):
        mid = (bay + 0.5) * width
        if bay in params["door_spans"]:
            rect = (mid - dw / 2, base, mid + dw / 2, base + dh)
            ctx.socket(f"{part['id']}_loading_{bay}", street.point(mid, base), street.normal)
            if lod != "far":
                _shutter(mesh, street, rect, lod)
                holes.append(rect)
                top = (rect[0] - 0.1, rect[3], rect[2] + 0.1, rect[3] + 0.12)
                street.quad(mesh, top, "METAL", ctx.accent(), tile=True)
                holes.append(top)
                if details:
                    _loading_trim(mesh, ctx, part, faces[front], street, rect, bay, lod, steel)
        elif style["id"] == "workshop" and bay == office and width >= 1 and spring - base >= 2.26:
            ctx.socket(
                f"{part['id']}_office",
                street.point(mid, base),
                street.normal,
                "service",
            )
            if lod != "far":
                holes.append((mid - 0.5, base, mid + 0.5, base + 2.1))
                street.quad(mesh, holes[-1], "door_02")
        if lod == "far":
            continue
        if lod == "near" and Edge.of(part, front + 1).width >= 0.3 and width > 0.2:
            ctx.module(
                mesh,
                "truss_01",
                street.point(mid, spring - 0.8, -0.25),
                street.tangent,
                lod,
                size=(width, 0.8, 0.2),
                color="#546878",
            )
        lower = dh + 0.3 if bay in params["door_spans"] else 0.4
        if style["id"] == "workshop" and bay == office:
            lower = 2.3
        if width >= w + 0.4 and spring - base >= lower + h + 0.3:
            _clerestory(mesh, ctx, street, holes, faces[front], mid, spring, width, bay, lod)
            fitted_window = True
    for i in range(4):
        wall = Edge.of(part, i)
        cuts = holes if i == front else []
        face = faces.get(i, {})
        if face.get("role") == "side" and lod != "far":
            n = int(wall.width / max(2, style["bay_m"]))
            for bay in range(n):
                mid = (bay + 0.5) * wall.width / n
                if spring - base >= h + 0.5:
                    _clerestory(
                        mesh,
                        ctx,
                        wall,
                        cuts,
                        face,
                        mid,
                        spring,
                        wall.width / n,
                        bay,
                        lod,
                    )
                    fitted_window = True
        if lod != "far":
            for item, rect in service.get(i, []):
                if item == "vent_01":
                    wall.quad(mesh, rect, item)
                    cuts.append(rect)
            band = (0, spring - 0.16, wall.width, spring)
            wall.quad(mesh, band, "METAL", steel, tile=True)
            if details and i == front and width >= max(dw + 0.56, 1.24):
                _ribs(mesh, ctx, part, face, wall, count, spring, steel, lod)
            if details and face.get("role") == "side":
                _ribs(mesh, ctx, part, face, wall, max(n, 1), spring, steel, lod)
            cuts.append(band)
            if ctx.traits and lod == "near":
                ctx.side_cuts.setdefault((part["id"], i), []).extend(cuts)
        wall.fill(
            mesh,
            (0, base, wall.width, spring),
            appearance["wall"],
            ctx.wall_color,
            cuts,
        )
    if lod == "near" and ctx.explicit_window and not fitted_window:
        raise ValueError(f"appearance.window: no bay accepts {window} above the loading doors")
    roofs.pitched(mesh, ctx, part, front, appearance, lod, spans=count)
