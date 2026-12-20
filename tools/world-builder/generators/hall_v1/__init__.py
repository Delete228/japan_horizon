"""Single-story timber halls fitted to the surveyed rectangle."""

from math import ceil

from .. import roofs
from ..surfaces import EPS, Edge


def _timber_doors(mesh, edge, mid, floor, beam, spacing, post, trim, lod):
    """Two wooden leaves, set back between the two middle posts."""
    half = min(0.96, (spacing - post) / 2)
    top = min(beam, floor + 2.5)
    back = -post / 2
    seam = (mid - 0.016, floor, mid + 0.016, top)
    edge.quad(mesh, seam, "WOOD", "#382424", back, True)
    for left, right in ((mid - half, seam[0]), (seam[2], mid + half)):
        edge.quad(mesh, (left, floor, right, top), "WOOD", "#C37B48", back, True)
        if lod != "near":
            continue
        for y in (floor + 0.08, floor + 0.97, top - 0.12):
            edge.block(mesh, (left, y, right, y + 0.10), back, back + 0.03, "WOOD", trim)
        for i in range(6):
            x = left + 0.04 + i * (right - left - 0.08) / 5
            edge.block(
                mesh, (x - 0.019, floor + 1.07, x + 0.019, top - 0.12), back, back + 0.022, "WOOD", trim
            )
        x = mid + (0.10 if left > mid else -0.10)
        edge.block(
            mesh,
            (x - 0.052, floor + 0.88, x + 0.052, floor + 1.13),
            back + 0.03,
            back + 0.05,
            "METAL",
            "#F2C679",
        )
    return mid - half, floor, mid + half, top


def generate(record, style, params, ctx, mesh, lod):
    part = record["parts"][0]
    path = f"parts.{part['id']}"
    front = next(f for f in part["faces"] if f["role"] == "front")
    start = front["edge"]
    clearances = {f["edge"]: f["clear_m"] for f in part["faces"]}
    post, platform, overhang = (params[k] for k in ("post_m", "platform_m", "eave_m"))
    across, deep = params["bays_x"], params["bays_d"]
    color = "#BB4937" if style["id"] == "shrine_hall" else "#965438"
    trim = "#472F2C" if style["id"] == "shrine_hall" else "#533B34"
    base = part["base_m"]
    floor = base + platform
    spring = base + part["floor_heights_m"][0]
    beam = spring - 0.24
    door = Edge.of(part, start)
    width = door.width
    depth = Edge.of(part, start + 1).width
    if beam - floor < 2 - EPS:
        raise ValueError(f"{path}.height_m: allow 2 m of clear height under the beam")
    if (width - post) / across - post < 1.2 - EPS:
        raise ValueError("build.params.bays_x: reserve 1.2 m between the center posts")
    if (depth - post) / deep <= post + EPS:
        raise ValueError("build.params.bays_d: the posts need positive gaps")
    if any(clearances.get(i, 0) < overhang for i in range(4)):
        raise ValueError(f"{path}.faces: all four walls need clearance for the roof overhang")
    roof_rect = (-overhang, spring - 0.2, width + overhang, spring + part["rise_m"])
    if overhang:
        roof_volume = door.corners(roof_rect, overhang, -depth - overhang)
        if not ctx.allows(roof_volume):
            raise ValueError("build.params.eave_m: the roof exceeds the available site")
        if lod == "near":
            ctx.reserve(roof_volume)
    center = width / 2
    ctx.socket(f"{part['id']}_entry", door.point(center, floor), door.normal)
    if platform > 0:
        steps = ceil(platform * 1000 / 180)
        stair = (center - 0.6, base, center + 0.6, floor)
        stair_volume = door.corners(stair, steps * 0.3)
        if steps * 0.3 > front["clear_m"] + EPS or not ctx.allows(stair_volume):
            raise ValueError("build.params.platform_m: insufficient clearance for the stairs")
        if lod == "near":
            ctx.reserve(stair_volume)
        # Progress out from the platform toward the street.
        for i in range(steps):
            step = (center - 0.6, base, center + 0.6, floor - i * platform / steps)
            door.block(mesh, step, i * 0.3, (i + 1) * 0.3, "CONCRETE", "#ADA396")
    appearance = record["appearance"]
    window = appearance["window"]
    w, h, _ = ctx.modules[window]["size_m"]
    fitted_window = False
    for side, count in enumerate((across, deep, across, deep)):
        edge = Edge.of(part, start + side)
        spacing = (edge.width - post) / count
        if platform > 0:
            edge.quad(mesh, (0, base, edge.width, floor), "CONCRETE", "#80796E", tile=True)
            p = edge.point
            mesh.quad(
                p(0, floor),
                p(edge.width, floor),
                p(edge.width, floor, -post),
                p(0, floor, -post),
                "CONCRETE",
                "#BCB4A4",
            )
        if overhang and lod != "far":
            # Long edges own the four corners of the eaves.
            length = edge.width + (2 * overhang if side % 2 == 0 else 0)
            ctx.module(
                mesh,
                "eave_01",
                edge.point(edge.width / 2, spring - 0.2),
                edge.tangent,
                lod,
                size=(length, 0.2, overhang),
                color=trim,
            )
        if lod == "far":
            edge.quad(
                mesh, (0, floor, edge.width, spring), appearance["wall"], ctx.wall_color, tile=True
            )
            continue
        if lod == "mid":
            edge.quad(mesh, (0, beam, edge.width, spring), "WOOD", trim, tile=True)
        for bay in range(count):
            left = post / 2 + spacing * bay
            mid = left + spacing / 2
            # Each edge owns its first corner, never its last.
            ctx.module(
                mesh,
                params["column"],
                edge.point(left, floor, -post),
                edge.tangent,
                lod,
                size=(post, beam - floor, post),
                color=color,
            )
            if lod == "near":
                ctx.module(
                    mesh,
                    "beam_01",
                    edge.point(mid, beam, -max(0.3, post / 2 + 0.15)),
                    edge.tangent,
                    lod,
                    size=(spacing, 0.24, 0.3),
                    color=trim,
                )
                if overhang > 0.1:
                    # Gilt plates mark the beam joints underneath the eaves.
                    half = min(0.085, post / 2)
                    edge.block(
                        mesh,
                        (left - half, beam - 0.16, left + half, beam - 0.02),
                        -0.01,
                        0.03,
                        "METAL",
                        "#EABF7C",
                    )
            holes = []
            if side == 0 and bay == across // 2:
                holes.append(_timber_doors(mesh, edge, mid, floor, beam, spacing, post, trim, lod))
            elif spacing - post >= w - EPS and beam - floor >= h - EPS:
                fitted_window = True
                y = (floor + beam - h) / 2
                holes.append((mid - w / 2, y, mid + w / 2, y + h))
                edge.quad(mesh, holes[0], window, out=-post / 2)
            edge.fill(
                mesh,
                (left, floor, left + spacing, beam),
                appearance["wall"],
                ctx.wall_color,
                holes,
                -post / 2,
            )
    if lod == "near" and ctx.explicit_window and not fitted_window:
        raise ValueError(f"appearance.window: no bay accepts {window} between the posts")
    roofs.pitched(mesh, ctx, part, start, appearance, lod, eave=overhang)
