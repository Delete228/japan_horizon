"""Workshops and industrial buildings have a separate loading-bay layout."""

from .. import placement, roofs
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
        elif style["id"] == "workshop" and bay == office and width >= 1 and spring - base >= 2.26:
            ctx.socket(f"{part['id']}_office", street.point(mid, base), street.normal, "service")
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
            holes.append((mid - w / 2, spring - h - 0.3, mid + w / 2, spring - 0.3))
            street.quad(mesh, holes[-1], window)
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
                    cuts.append((mid - w / 2, spring - h - 0.3, mid + w / 2, spring - 0.3))
                    wall.quad(mesh, cuts[-1], window)
                    fitted_window = True
        if lod != "far":
            for item, rect in service.get(i, []):
                if item == "vent_01":
                    wall.quad(mesh, rect, item)
                    cuts.append(rect)
            band = (0, spring - 0.16, wall.width, spring)
            wall.quad(mesh, band, "METAL", "#445764", tile=True)
            cuts.append(band)
        wall.fill(mesh, (0, base, wall.width, spring), appearance["wall"], ctx.wall_color, cuts)
    if lod == "near" and ctx.explicit_window and not fitted_window:
        raise ValueError(f"appearance.window: no bay accepts {window} above the loading doors")
    roofs.pitched(mesh, ctx, part, front, appearance, lod, spans=count)
