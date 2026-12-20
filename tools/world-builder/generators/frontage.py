"""Street-facing shop fittings. Plan the mounts once and reuse them at every LOD."""

from functools import partial
from math import cos, sin, tau

from records import planar

from .facade_v1 import COMMERCIAL, _occupant, bays
from .placement import permitted
from .surfaces import EPS, Edge
from .variation import enabled, sample

NIGHTLIFE = {"akihabara", "kabukicho"}
MARKET = {"omoide", "asakusa", "yanaka"}
PAINT = (
    "#E6303D",
    "#1546BD",
    "#F7C820",
    "#CB236C",
    "#0E7989",
    "#158878",
    "#BD3324",
    "#FFF1C2",
    "#202832",
    "#7A3225",
    "#181B20",
    "#FFEDCA",
    "#53239E",
    "#FC7538",
    "#152D51",
    "#F1EBD7",
)
NEON = (
    "#FF534C",
    "#46BAFF",
    "#FFCF28",
    "#FF52B4",
    "#35FFE9",
    "#71FDB8",
    "#FF7C41",
    "#FFE6A5",
    "#FFCDA9",
    "#FFB462",
    "#FDE0B1",
    "#FFF1CE",
    "#EA74FF",
    "#FF9D3F",
    "#41DAFC",
    "#FF7661",
)


def _board(edge, rect, depth, panel, color, light, mesh, lod):
    """A printed face, colored fascia and inset trim on a shallow metal box."""
    l, b, r, t = rect
    if lod == "far":
        edge.quad(mesh, rect, "SOLID", color, depth)
        return
    edge.block(mesh, rect, 0, depth - 0.022, "METAL", "#303845")
    pad = min((t - b) * 0.07, 0.135)
    edge.quad(mesh, (l + 0.02, b + 0.02, r - 0.02, t - 0.02), "SOLID", color, depth - 0.012)
    if panel:
        # Keep one masthead at the center of a long wraparound shop band.
        margin = (
            max(pad, ((r - l) - 4.7 * (t - b - 2 * pad)) / 2) if panel.startswith("ad_h") else pad
        )
        edge.quad(mesh, (l + margin, b + pad, r - margin, t - pad), panel, out=depth)
    if light:
        for y in (b, t - pad * 0.72):
            edge.quad(mesh, (l, y, r, y + pad * 0.72), "glow", light, depth)


def _convenience(edge, rect, depth, panel, color, light, mesh, lod):
    """Twin stripes continue around the corner beside one centered sign."""
    _board(edge, rect, depth - 0.015, panel, color, light, mesh, lod)
    if lod == "far":
        return
    l, b, r, t = rect
    margin = ((r - l) - 4.7 * (t - b)) / 2
    spans = [(l, l + margin), (r - margin, r)] if panel else [(l, r)]
    for x1, x2 in spans:
        if x2 - x1 > 0.1:
            y = b + 0.20 * (t - b)
            edge.quad(mesh, (x1, y, x2, y + 0.26 * (t - b)), "SOLID", "#FFF5E8", depth - 0.005)
            edge.quad(mesh, (x1, y, x2, y + 0.16 * (t - b)), "SOLID", "#FF9F36", depth)


def _screen(edge, rect, depth, tones, seed, settings, mesh, lod):
    """A second skin of glass blocks. Light falls on clusters from behind."""
    if lod == "far":
        edge.quad(mesh, rect, "GLASS", tones[1], depth)
        return
    l, b, r, t = rect
    edge.block(mesh, rect, 0, depth - 0.055, "METAL", tones[0])
    pitch = 0.72 if lod == "near" else 1.42
    cols = min(28, max(1, round((r - l) / pitch)))
    rows = min(7, max(1, round((t - b) / pitch)))
    dx, dy = (r - l) / cols, (t - b) / rows
    for j in range(rows):
        y = b + j * dy
        for i in range(cols):
            x = l + i * dx
            lit = enabled(seed[i // 4 + (j // 3) * 7], settings["lights"])
            varied = enabled(seed[(i + 5 * j) % 32], settings["windows"])
            tone = 1 + (seed[(i * 3 + j) % 32] % 2 if varied else 0)
            glass = (x + 0.021, y + 0.021, x + dx - 0.021, y + dy - 0.021)
            edge.quad(mesh, glass, "glow" if lit else "GLASS", tones[tone + 2 * lit], depth)
    if lod == "near":
        for i in range(cols + 1):
            x = l + i * dx
            edge.quad(
                mesh, (max(x - 0.015, l), b, min(x + 0.015, r), t), "METAL", tones[2], depth - 0.02
            )


def _blade(edge, rect, depth, brand, color, light, mesh, lod):
    """Double-sided projecting light box. Text faces traffic in each direction."""
    l, b, r, t = rect
    p = edge.point
    if lod == "far":
        edge.block(mesh, rect, 0.16, depth, "SOLID", color)
        return
    for y in (b + 0.22, t - 0.32):
        edge.block(mesh, (l + 0.04, y, r - 0.04, y + 0.10), 0, 0.16, "METAL", "#353944")
    edge.block(mesh, (l + 0.012, b, r - 0.012, t), 0.16, depth - 0.01, "SOLID", color)
    for x, z1, z2 in ((l, 0.21, depth - 0.06), (r, depth - 0.06, 0.21)):
        mesh.quad(
            p(x, b + 0.07, z1),
            p(x, b + 0.07, z2),
            p(x, t - 0.07, z2),
            p(x, t - 0.07, z1),
            "ad_v" + brand,
        )
    if light:
        edge.quad(mesh, (l + 0.05, b + 0.02, r - 0.05, t - 0.02), "glow", light, depth)


def _billboard(edge, rect, depth, brand, color, light, mesh, lod):
    """The lower brackets fasten to the street side of the parapet."""
    l, b, r, t = rect
    t -= 0.10
    depth -= 0.01
    base = b + 0.82
    for x in (l + 0.18, r - 0.18):
        edge.block(mesh, (x - 0.08, b, x + 0.08, base), 0, 0.17, "METAL", "#3D4350")
    if lod == "near":
        p = edge.point
        mesh.beam(p(l + 0.20, b + 0.22, 0.09), p(r - 0.20, base, 0.09), 0.08, "METAL", "#404655")
        mesh.beam(p(l + 0.20, base, 0.09), p(r - 0.20, b + 0.22, 0.09), 0.08, "METAL", "#404655")
        for i in range(3):
            x = l + (r - l) * (i + 0.5) / 3
            edge.block(mesh, (x - 0.045, t, x + 0.045, t + 0.10), 0.07, depth, "METAL", "#374253")
            edge.block(
                mesh,
                (x - 0.16, t - 0.09, x + 0.16, t + 0.04),
                depth - 0.17,
                depth,
                "METAL",
                "#2E3540",
            )
            if light:
                edge.quad(
                    mesh, (x - 0.13, t - 0.075, x + 0.13, t + 0.01), "glow", "#FFE9CB", depth + 0.01
                )
    edge.quad(mesh, (r, base, l, t), "METAL", "#626771")
    _board(edge, (l, base, r, t), 0.25, "ad_h" + brand, color, light, mesh, lod)


def _lantern(edge, rect, depth, paper, lit, mesh, lod):
    """Faceted paper shade with two lacquered caps."""
    if lod == "far":
        return
    l, y, r, _ = rect
    x, out = (l + r) / 2, depth - 0.19
    if lod == "mid":
        edge.block(mesh, rect, depth - 0.33, depth, "glow" if lit else "SOLID", paper)
        return

    def ring(h, radius):
        return [
            edge.point(x + radius * cos(i * tau / 8), y + h, out + radius * sin(i * tau / 8))
            for i in range(8)
        ]

    previous = ring(0, 0.09)
    for i in range(1, 7):
        mesh.tri(previous[0], previous[i], previous[i + 1], "SOLID", "#352B29")
    for height, radius, cap in (
        (0.06, 0.09, True),
        (0.14, 0.18, False),
        (0.42, 0.18, False),
        (0.50, 0.09, False),
        (0.56, 0.09, True),
    ):
        points = ring(height, radius)
        material = "glow" if lit and not cap else "SOLID"
        for i in range(8):
            mesh.quad(
                previous[i - 1],
                points[i - 1],
                points[i],
                previous[i],
                material,
                "#352B29" if cap else paper,
            )
        previous = points
    p = edge.point
    z = out + 0.185
    mesh.quad(
        p(x, y + 0.14, z),
        p(x + 0.1, y + 0.28, z),
        p(x, y + 0.42, z),
        p(x - 0.1, y + 0.28, z),
        "SOLID",
        "#33242A",
    )
    edge.quad(mesh, (x - 0.022, y + 0.215, x + 0.022, y + 0.345), "SOLID", "#FFDB9A", depth)


def _rail(edge, rect, depth, mesh, lod):
    if lod != "far":
        edge.block(mesh, rect, 0, depth, "WOOD", "#633B27")


def _noren(edge, rect, depth, color, mesh, lod):
    if lod == "far":
        return
    l, b, r, t = rect
    for i in range(4):
        x = l + i * (r - l) / 4
        end = x + (r - l) / 4 - 0.035
        edge.quad(mesh, (x, b, end, t), "SOLID", color, depth - 0.01)
        if lod == "near":
            mid = (x + end) / 2
            edge.quad(mesh, (mid - 0.05, b + 0.04, mid + 0.05, b + 0.14), "SOLID", "#EBD5AC", depth)


def _counter(edge, rect, depth, brand, lit, mesh, lod):
    if lod == "far":
        return
    l, b, r, t = rect
    # Open serving hatch with a timber sill and the menu hanging beside it.
    edge.block(mesh, (l, b, r, b + 0.10), 0, depth, "WOOD", "#A67648")
    edge.quad(mesh, (l, b + 0.10, r, t), "glow" if lit else "SOLID", "#DA8D43", 0.025)
    edge.quad(mesh, (l + 0.04, b + 0.12, l + 0.30, t), "ad_v" + brand, out=0.09)
    if lod == "near":
        edge.block(mesh, (l + 0.30, b + 0.17, r, b + 0.46), 0, 0.055, "WOOD", "#513A32")
        for i, c in enumerate(("#254C46", "#FAEAD5", "#8B4127", "#405647")):
            x = l + 0.40 + i * 0.17
            if x + 0.11 > r:
                break
            edge.block(mesh, (x, b + 0.10, x + 0.10, b + 0.35), 0.07, 0.18, "SOLID", c)
            edge.block(mesh, (x + 0.03, b + 0.35, x + 0.07, b + 0.43), 0.10, 0.15, "SOLID", c)
            edge.quad(mesh, (x, b + 0.15, x + 0.10, b + 0.26), "SOLID", "#FFF0CB", 0.19)


class Mounts:
    def __init__(self, record, ctx, part, face):
        self.record, self.ctx, self.part, self.face = record, ctx, part, face
        self.edge = Edge.of(part, face["edge"])
        self.width = self.edge.width
        self.front = face["role"] == "front"

    def mount(self, rect, depth, draw, *args):
        """Check the entire envelope once, including earlier awnings and balconies."""
        l, b, r, t = rect
        if l < 0 or r > self.width or r - l < 0.12 or t - b < 0.05:
            return False
        if not permitted(self.ctx, self.record, self.part, self.face, self.edge, rect, depth):
            return False
        corners = self.edge.corners(rect, depth)
        plan = {"outer_m": [(x, -z) for x, _, z in corners[:4]]}
        for item in self.ctx.projected:
            y = item["base_m"]
            if y < t - EPS and y + item["height_m"] > b + EPS and planar(plan, item):
                return False
        self.ctx.reserve(corners)
        self.ctx.frontage.append(partial(draw, self.edge, rect, depth, *args))
        return True


class _Front(Mounts):
    def __init__(self, record, ctx, part, face):
        super().__init__(record, ctx, part, face)
        self.settings = record["appearance"]["streetscape"]
        self.profile = self.settings["profile"]
        self.campaign_top = self.campaign_width = 0
        self.key = f"part/{part['id']}/face/{face['id']}/frontage/"

    def chance(self, kind, key, fraction=1):
        value = sample(self.ctx, self.key + key + "/" + kind)[0]
        return enabled(value, self.settings[kind] * fraction)

    def identity(self, level, occupant):
        tenant = occupant.get("tenant")
        if tenant == "konbini":
            brand = "06"
        else:
            if self.profile in MARKET:
                options = ("07", "08", "09", "10")
            elif self.profile in {"ginza", "marunouchi"}:
                options = ("11", "12")
            elif self.profile == "kabukicho":
                options = ("04", "05", "07", "08", "09", "10", "11", "13", "15", "16")
            elif self.profile == "nakano" or occupant["use"] == "food":
                options = ("01", "04", "05", "07", "08", "09", "10")
            else:
                options = ("01", "02", "03", "04", "05", "13", "14", "15", "16")
            key = f"tenant/{tenant}" if tenant else f"part/{self.part['id']}/floor/{level}"
            brand = self.ctx.pick(key + "/art", options)
        index = int(brand) - 1
        color = occupant.get("accent") or self.ctx.colors.get(tenant)
        color = color or self.record["appearance"].get("accent")
        if not color:
            # Match the plaques on a mixed-use directory to the upper light boxes.
            directory = self.record["use"] == "mixed" and tenant and tenant != "konbini"
            color = self.ctx.accent(tenant) if directory else PAINT[index]
        light = NEON[index] if self.chance("neon", f"floor/{level}") else None
        return brand, color, light

    def market(self, brand, color):
        if not self.front or self.record["appearance"]["shop"] == "none":
            return
        base = self.part["base_m"]
        door = self.ctx.sockets[self.part["id"] + "_entry"]["position"]
        x = self.edge.local((door[0], -door[2]))[0]
        lit = self.chance("lights", "market")
        if self.width >= 2 and self.record["appearance"]["awning"] != "none":
            paper = self.ctx.pick(self.key + "paper", ["#FF5937", "#FFD599", "#F34427"])
            count = min(6, max(2, round(self.width / (1.4 if self.profile == "omoide" else 2.6))))
            rail = (0.10, base + 2.30, self.width - 0.10, base + 2.39)
            if self.mount(rail, 0.73, _rail):
                # Keep the doorway clear even in the conservative projection volumes.
                self.mount(
                    (
                        max(0.10, x - 0.78),
                        base + 2.11,
                        min(self.width - 0.10, x + 0.78),
                        base + 2.30,
                    ),
                    0.31,
                    _noren,
                    color,
                )
                for i in range(count):
                    mid = 0.35 + i * (self.width - 0.70) / (count - 1)
                    if abs(mid - x) > 0.98:
                        self.mount(
                            (mid - 0.19, base + 1.74, mid + 0.19, base + 2.30),
                            0.73,
                            _lantern,
                            paper,
                            lit,
                        )
        if self.profile == "yanaka":
            return
        positions = bays(self.width, self.record["build"]["params"])
        if len(positions) == 1:
            # Narrow bars have one wide bay. Keep a full meter each side of
            # the door center free for the handle, a plaque and the jambs.
            span = x - 1.1
            positions = [(0.1 + span / 2, span), (self.width - 0.1 - span / 2, span)]
        for i, (mid, span) in enumerate(positions[:12]):
            if abs(mid - x) < EPS or span < 0.85:
                continue
            if not self.chance("signs", f"counter/{i}", 1 if self.profile == "omoide" else 0.65):
                continue
            w = min(1.10, 0.46 * span)
            self.mount((mid - w, base + 0.84, mid + w, base + 1.71), 0.42, _counter, brand, lit)

    def ground(self, height, brand, color, light):
        if self.profile in MARKET and height >= 2.55:
            self.market(brand, color)
        base = self.part["base_m"]
        top = (
            base
            + height
            - (0.17 if self.part["roof"] != "flat" and self.part["floors"] == 1 else 0.04)
        )
        low = max(base + (2.76 if self.front else 2.43), top - 1.55)
        if self.part["floors"] == 1 and self.part["roof"] == "flat":
            top += min(0.20, self.part["rise_m"])
        if top - low < 0.19:
            return
        # Fewer, larger signs above the arcade shops. Keep the konbini stripe continuous.
        wide = self.profile in NIGHTLIFE | {"nakano", "chiba", "monorail", "ginza"} or brand == "06"
        pad = 0.045 if wide else max(0.1, (self.width - (top - low) * 5) / 2)
        rect = (pad, low, self.width - pad, top)
        renderer = _convenience if brand == "06" else _board
        self.mount(rect, 0.24, renderer, "ad_h" + brand if self.front else None, color, light)

    def poster(self, level, bottom, space, color, light):
        """Leave a strip of bare wall between a large print and the lit signs."""
        luxury = self.profile == "ginza"
        if self.profile not in NIGHTLIFE | {"ginza"}:
            return 0
        if not luxury and not self.chance(
            "signs", "poster", 0.75 if self.profile == "akihabara" else 0.36
        ):
            return 0
        # Only commercial stories can be covered by a continuous campaign.
        height = 0
        for floor in range(level, min(self.part["floors"], level + (3 if luxury else 2)) + 1):
            if _occupant(self.record, self.part, floor)["use"] not in COMMERCIAL:
                break
            height += self.part["floor_heights_m"][floor - 1]
        width = min(space if luxury else space * 0.67, (height - 0.4) * 0.75)
        if width < 1.45:
            return 0
        x = (self.width + space) / 2 - width if self.front else (self.width - space) / 2
        y = bottom + (height - width / 0.75) / 2
        options = ("07", "08") if luxury else ("01", "02", "03", "04", "05", "06")
        panel = "ad_p" + self.ctx.pick(self.key + "campaign", options)
        if self.mount((x, y, x + width, y + width / 0.75), 0.19, _board, panel, color, light):
            self.campaign_top = y + width / 0.75
            return width + 0.15
        return 0

    def upper(self, level, bottom, height, brand, color, light):
        if self.profile not in NIGHTLIFE | {"ginza", "nakano", "monorail"}:
            return
        prefix = f"floor/{level}"
        street = self.profile in NIGHTLIFE
        if self.front and street and self.face["clear_m"] >= 0.78 and height > 2.25:
            # Stack double-sided blades at a consistent X. Leave dark gaps between tenants.
            sides = (0.34, self.width - 0.34)
            side = int(self.ctx.pick(self.key + "column", ["0", "1"]))
            for i in range(2 if self.width >= 5 else 1):
                if not self.chance("signs", f"{prefix}/blade/{i}", 1 if not i else 0.42):
                    continue
                x = sides[side ^ i]
                depth = min(self.face["clear_m"], 1.53, 0.27 + height / 3.2)
                rect = (x - 0.14, bottom + 0.07, x + 0.14, bottom + height - 0.19)
                self.mount(rect, depth, _blade, brand, color, light)
        inset = 0.55 if street else 0.15
        width = self.width - 2 * inset
        if width < 1.4 or height < 2.35:
            return
        if level == 2:
            self.campaign_width = self.poster(level, bottom, width, color, light)
        if bottom < self.campaign_top:
            width -= self.campaign_width
            if not self.front:
                inset += self.campaign_width
        if width < 1.4 or self.profile == "ginza":
            return
        thick = self.ctx.pick(self.key + prefix + "/size", ("low", "tall", "full"))
        h = min(width / 3.2, height - 0.48, {"low": 0.9, "tall": 1.5, "full": 2.8}[thick])
        rect = (inset, bottom + height - 0.20 - h, inset + width, bottom + height - 0.20)
        self.mount(rect, 0.2, _board, "ad_h" + brand, color, light)

    def glazing(self, level, bottom, height):
        if self.ctx.explicit_window or not 2 <= level <= 5:
            return
        l, r = 0.045, self.width - 0.045
        if bottom < self.campaign_top:
            if self.front:
                r -= self.campaign_width
            else:
                l += self.campaign_width
        if r - l < 1.2:
            return
        finishes = {
            "pearl": ("#686462", "#A8A29A", "#B9B9B1", "#E1D5B1", "#F4ECDC"),
            "steel": ("#384757", "#678598", "#98ADBD", "#A1C9D5", "#D0E8EE"),
        }
        name = self.ctx.pick(f"part/{self.part['id']}/blocks", finishes)
        seed = sample(self.ctx, self.key + f"floor/{level}/blocks")
        rect = (l, bottom + 0.01, r, bottom + height - 0.01)
        self.mount(rect, 0.18, _screen, finishes[name], seed, self.settings)

    def rooftop(self, brand, color, light):
        if self.part["roof"] != "flat" or not self.front or self.width < 3.1:
            return
        if self.profile not in NIGHTLIFE | {"chiba"} or not self.chance("signs", "roof", 0.74):
            return
        top = self.part["base_m"] + self.part["height_m"]
        width = min(self.width - 0.45, 16)
        x = (self.width - width) / 2
        self.mount(
            (x, top - 0.20, x + width, top + 0.73 + width / 4),
            0.60,
            _billboard,
            brand,
            color,
            light,
        )

    def plan(self):
        if self.width < 1.5 or self.face["clear_m"] < 0.19:
            return
        if not self.front and self.profile not in NIGHTLIFE | {"ginza", "chiba", "asakusa"}:
            return
        bottom = self.part["base_m"]
        seen = set()
        for level, height in enumerate(self.part["floor_heights_m"], 1):
            occupant = _occupant(self.record, self.part, level)
            tenant = occupant.get("tenant")
            commercial = occupant["use"] in COMMERCIAL
            if commercial and level <= 12 and (tenant is None or tenant not in seen):
                if tenant:
                    seen.add(tenant)
                density = 1.26 if level == 1 else 1
                if not self.front and tenant != "konbini":
                    density = 0.65
                if self.chance("signs", f"floor/{level}", density):
                    identity = self.identity(level, occupant)
                    if level == 1:
                        self.ground(height, *identity)
                    else:
                        self.upper(level, bottom, height, *identity)
            if commercial and self.profile == "ginza":
                self.glazing(level, bottom, height)
            if commercial and self.front and level == self.part["floors"]:
                self.rooftop(*self.identity(level, occupant))
            bottom += height


def decorate(record, ctx, mesh, lod):
    """Keep explicit kit sign overrides intact. Only commercial occupants get ads."""
    appearance = record["appearance"]
    if appearance["sign"] != "auto" or not appearance["streetscape"]["signs"]:
        return
    if lod == "near":
        for part in record["parts"]:
            for face in sorted(part["faces"], key=lambda f: f["edge"]):
                if face["role"] in {"front", "side"}:
                    _Front(record, ctx, part, face).plan()
    for draw in ctx.frontage:
        draw(mesh, lod)
