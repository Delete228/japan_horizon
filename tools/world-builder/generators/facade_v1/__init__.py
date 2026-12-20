"""Polygonal buildings with one principal entrance per declared street front."""

from math import floor

from records import edges, planar

from .. import placement, roofs, trait_facade, variation
from ..surfaces import EPS, Edge, overlaps

CURTAIN_GLASS = "#548299"
COMMERCIAL = {"retail", "food", "service", "entertainment"}
HOUSING = {"home", "apartments"}
TIMBER = {"farmhouse", "row_house", "timber_shop"}
HOUSES = {"tile_house", "siding_house", "compact_house", "row_house", "farmhouse"}
BANDS = {"gallery_block", "balcony_slab", "school_bar", "residential_tower"}


def bays(length, params):
    """Return bay centers and widths in meters, distributing spare mm from the left."""
    margin = round(params["margin_m"] * 1000)
    usable = floor(length * 1000 + 0.5) - 2 * margin
    if usable <= 0:
        return []
    count = max(1, usable // round(params["bay_m"] * 1000))
    width, extra = divmod(usable, count)
    result = []
    for index in range(count):
        span = width + (index < extra)
        result.append(((margin + span / 2) / 1000, span / 1000))
        margin += span
    return result


def _occupant(record, part, level):
    for entry in part["occupancy"]:
        if entry["from"] <= level <= entry["to"]:
            return entry
    return {"use": record["use"]}


def _upper_directory(record, part):
    """Reserve a single strip on mixed-use shop buildings, once per named tenant."""
    if (
        record["style"] != "shop_stack"
        or record["use"] != "mixed"
        or _occupant(record, part, 1).get("tenant") == "konbini"
    ):
        return {}
    directory = {}
    for entry in sorted(part["occupancy"], key=lambda o: o["from"]):
        name = entry.get("tenant")
        if name and name != "konbini" and entry["from"] > 1 and entry["use"] in COMMERCIAL:
            directory.setdefault(name, entry["from"])
        if len(directory) == 5:
            break
    return directory


def _recess(mesh, edge, part, rect, amount):
    """Model the four reveals only when they fit inside the shell."""
    l, b, r, t = rect
    inset = {"outer_m": [(x, -z) for x, _, z in edge.corners(rect, -amount)[:4]]}
    if not planar(inset, part, inside=True):
        return 0
    p = edge.point
    for a, c in (((l, b), (r, b)), ((r, b), (r, t)), ((r, t), (l, t)), ((l, t), (l, b))):
        mesh.quad(p(*a), p(*c), p(*c, -amount), p(*a, -amount), "SOLID", "#57514B")
    return -amount


class Wall:
    """Plan the bays of a named street or side before filling around the openings."""

    def __init__(
        self,
        mesh,
        ctx,
        record,
        part,
        face,
        edge,
        lod,
        hidden,
        service,
        params,
        balcony_ac,
        detail_limit,
    ):
        self.mesh, self.ctx, self.record, self.part = mesh, ctx, record, part
        self.balcony_ac = balcony_ac
        self.detail_limit = detail_limit
        self.style = record["style"]
        self.face, self.edge, self.lod = face, edge, lod
        self.path = f"parts.{part['id']}.faces.{face['id']}"
        self.appearance = record["appearance"]
        self.street = self.appearance.get("streetscape")
        self.signs = self.appearance["sign"] != "none" and (
            not self.street or self.street["signs"] or self.appearance["sign"] != "auto"
        )
        if ctx.traits and self.appearance["sign"] == "auto":
            self.signs = False
        self.curtain = (
            self.street
            and self.style == "glass_office"
            and not ctx.explicit_window
            and self.appearance["wall"] == "GLASS"
        )
        self.bays = bays(edge.width, params)
        self.entry = None
        self.hidden, self.service = hidden, service
        self.placed = set()
        self.reported = set()
        self.directory = {}
        if face["role"] == "front":
            self.directory = _upper_directory(record, part)
            entry = params["entrance_bay"]
            self.entry = (len(self.bays) - 1) // 2 if entry == "center" else entry
            if not 0 <= self.entry < len(self.bays):
                raise ValueError("build.params.entrance_bay: no such bay on " + self.path)

    def omit(self, family, reason):
        if family not in self.reported and self.lod == "near":
            self.ctx.warn(self.path, f"Omitted {family}. {reason}")
            self.reported.add(family)

    def choose(self, family, index, candidates):
        """Score only the available alternatives that fit this bay."""
        selected = self.appearance[family]
        if selected == "none":
            return None
        options = [m for m in candidates if m in self.ctx.modules]
        if selected != "auto":
            return selected if selected in options else None
        if not options:
            self.omit(family, "No compatible module fits the available space.")
            return None
        purpose = (
            f"part/{self.part['id']}/face/{self.face['id']}/floor/{self.level}/bay/{index}/{family}"
        )
        return self.ctx.pick(purpose, options)

    def available(self, rect):
        return (
            rect[0] >= -EPS
            and rect[2] <= self.edge.width + EPS
            and rect[1] >= self.bottom - EPS
            and rect[3] <= self.top + EPS
            and not any(overlaps(rect, cut) for cut in self.cuts)
            and not any(overlaps(rect, box) for _, box in self.service)
        )

    def panel(self, name, x, y, color="#FFFFFF", inset=0, bay_index=None):
        w, h, _ = self.ctx.modules[name]["size_m"]
        rect = (x - w / 2, y, x + w / 2, y + h)
        if not self.available(rect):
            return False
        self.placed.add(name)
        if self.lod == "far":
            return True
        self.cuts.append(rect)
        out = 0
        if inset > 0 and self.lod == "near":
            out = _recess(self.mesh, self.edge, self.part, rect, inset)
        if self.street and name.startswith("shop_"):
            variation.shop(self, name, rect, out, bay_index)
        elif name.startswith("window_"):
            variation.pane(
                self.mesh,
                self.ctx,
                self.edge,
                rect,
                name,
                self.floor_path,
                bay_index,
                self.lod,
                out,
            )
        else:
            self.edge.quad(self.mesh, rect, name, color, out)
        return True

    def projection(self, rect, depth):
        return placement.permitted(
            self.ctx, self.record, self.part, self.face, self.edge, rect, depth
        )

    def attach(self, family, index, y, color, options):
        if self.appearance[family] == "none":
            return None
        x, width = self.bays[index]
        fitting = []
        for name in options:
            if name not in self.ctx.modules:
                continue
            w, h, d = self.ctx.modules[name]["size_m"]
            rect = (x - w / 2, y, x + w / 2, y + h)
            if (
                w <= width + EPS
                and rect[3] <= self.top + EPS
                and self.projection(rect, d)
                and not any(overlaps(rect, box) for _, box in self.service)
            ):
                fitting.append(name)
        name = self.choose(family, index, fitting)
        if name:
            self.placed.add(name)
            if self.lod == "near":
                w, h, d = self.ctx.modules[name]["size_m"]
                self.ctx.reserve(self.edge.corners((x - w / 2, y, x + w / 2, y + h), d))
            if self.lod != "far":
                self.ctx.module(
                    self.mesh, name, self.edge.point(x, y), self.edge.tangent, self.lod, color=color
                )
        return name

    def fill(self, strips):
        """Paint continuous bands behind the cutouts. Heights are above this floor."""
        base = self.bottom
        for end, material, color in strips:
            y = min(self.top, self.bottom + end)
            if y > base + EPS:
                self.edge.fill(self.mesh, (0, base, self.edge.width, y), material, color, self.cuts)
                base = y
        if self.top > base + EPS:
            self.edge.fill(
                self.mesh,
                (0, base, self.edge.width, self.top),
                self.appearance["wall"],
                self.ctx.wall_color,
                self.cuts,
            )

    def entrance(self, commercial):
        if self.ctx.traits:
            trait_facade.entrance(self, commercial, _recess)
            return
        x, width = self.bays[self.entry]
        inset = 0.22 if self.style in ("civic_block", "compact_house") else 0.09
        if width < 1 or not self.panel("door_01", x, self.bottom, inset=inset):
            raise ValueError(self.path + ": the required door needs a clear 1 × 2.1 m bay")
        self.ctx.socket(
            f"{self.part['id']}_entry", self.edge.point(x, self.bottom), self.edge.normal
        )
        canopy_styles = {"tile_house", "hotel_grid", "civic_block"}
        if self.street:
            canopy_styles.update(HOUSES)
        if not commercial and self.style in canopy_styles:
            radius = min(width / 2, 1.5)
            canopy = (x - radius, self.bottom + 2.18, x + radius, self.bottom + 2.34)
            if (
                self.lod == "near"
                and canopy[3] < self.top
                and self.projection(canopy, 0.65)
                and self.appearance["awning"] == "auto"
            ):
                if self.street and self.style in TIMBER:
                    self.edge.block(self.mesh, canopy, 0, 0.65, "WOOD", "#684737")
                else:
                    self.edge.block(self.mesh, canopy, 0, 0.65, "METAL", "#505563")
                self.ctx.reserve(self.edge.corners(canopy, 0.65))
        if self.lod == "near" and "plaque_01" in self.ctx.modules and width >= 2 and self.signs:
            tenants = dict.fromkeys(self.directory)
            for occupant in sorted(self.part["occupancy"], key=lambda o: o["from"]):
                if occupant.get("tenant"):
                    tenants.setdefault(occupant["tenant"])
            top = 1.68 if len(tenants) > 3 else 1.54
            for index, name in enumerate(list(tenants)[:5]):
                self.panel(
                    "plaque_01", x - 0.77, self.bottom + top - index * 0.415, self.ctx.accent(name)
                )

    def sign(self, tenant, accent, low):
        if self.entry is None or not self.signs:
            return
        x, width = self.bays[self.entry]
        # Use one sign per business, irrespective of facade width.
        positions = {}
        if width >= 2 and low + 0.5 <= self.top + EPS:
            positions["sign_01"] = (x, low)
        if width >= 2.1 and self.level == 1:
            positions["sign_02"] = (x + 0.79, self.bottom + 0.08)
        if tenant == "konbini" and "sign_01" in positions and self.appearance["sign"] == "auto":
            positions.pop("sign_02", None)
        name = self.choose("sign", self.entry, positions)
        if name and not self.panel(name, *positions[name], accent):
            self.omit(name, "A higher priority opening occupies its strip.")

    def upper_sign(self, tenant, accent, last_balcony):
        """A cutout on the right edge shares the accent of the directory plaque."""
        if self.directory.get(tenant) != self.level or last_balcony or not self.signs:
            return
        x = self.edge.width - 0.35
        y = (self.bottom + self.top) / 2
        frame = (x - 0.32, y - 1.1, x + 0.32, y + 1.1)
        if not self.available(frame):
            self.omit("sign_02", "The tenant strip needs a free edge beside the windows.")
            return
        name = self.choose("sign", len(self.bays) - 1, ["sign_02"])
        if not name:
            return
        self.placed.add(name)
        self.cuts.append(frame)
        if self.lod == "far":
            self.edge.quad(self.mesh, frame, "SOLID", accent)
            return
        plate = (x - 0.25, y - 1, x + 0.25, y + 1)
        self.edge.fill(self.mesh, frame, "SOLID", accent, [plate])
        self.edge.quad(self.mesh, plate, name, accent)

    def shopfront(self, tenant, accent):
        if self.ctx.traits and all(
            self.appearance[key] in ("auto", "none") for key in ("shop", "awning", "sign")
        ):
            from ..trait_shop import shopfront

            shopfront(self, accent)
            return
        kiosk = tenant == "konbini"
        for i, (x, width) in enumerate(self.bays):
            if i == self.entry:
                continue
            options = ["shop_01", "shop_02"]
            if kiosk and self.appearance["shop"] == "auto":
                options = ["shop_01"]
            if width < 2 or self.top - self.bottom < 2.4 - EPS:
                options = []
            name = self.choose("shop", i, options)
            if name and self.panel(name, x, self.bottom, inset=0.05, bay_index=i):
                continue
            self.window(i)
        if self.entry is not None:
            options = ["awning_01", "awning_02"]
            if kiosk and self.appearance["awning"] == "auto":
                options = ["awning_02"]
            if self.style == "timber_shop":
                for i in range(len(self.bays)):
                    self.attach("awning", i, self.bottom + 2.4, accent, options)
            else:
                self.attach("awning", self.entry, self.bottom + 2.4, accent, options)
            shade = any(m.startswith("awning_") for m in self.placed)
            self.sign(tenant, accent, self.bottom + (2.75 if shade else 2.4))
        if self.lod == "far":
            self.fill([(2.4, "GLASS", "#587482"), (3.25, "SOLID", accent)])
        elif kiosk:
            # One glazed konbini frontage with an uninterrupted wraparound fascia.
            self.fill(
                [
                    (2.1, "GLASS", "#96BFC4"),
                    (2.4, "GLASS", "#638798"),
                    (2.55, "SOLID", "#F8F2DF"),
                    (2.70, "SOLID", "#ED9C43"),
                    (2.76, "SOLID", "#FFF3DE"),
                    (3.25, "SOLID", accent),
                    (3.35, "SOLID", "#FFF3DE"),
                ]
            )
        elif self.style in TIMBER:
            self.fill([(2.4, "slat", "#775344"), (2.86, "WOOD", "#553D32")])
        else:
            self.fill(
                [
                    (2.4, "METAL", "#41454D"),
                    (2.75, "SOLID", "#E9E3D7"),
                    (3.25, "SOLID", accent),
                    (3.38, "METAL", "#434B54"),
                ]
            )

    def curtain_bay(self, index):
        """Recess broad glazing between piers without stretching a fixed panel."""
        if self.lod == "far":
            return
        x, width = self.bays[index]
        rhythm = self.ctx.pick("mullions", ["double", "regular", "triple"])
        step = {"double": 2, "regular": 1, "triple": 3}[rhythm]
        pier = 0.085 if index % step else 0.19
        gap = 0.45 if rhythm == "regular" else 0.26
        rect = (x - width / 2 + pier, self.bottom + gap, x + width / 2, self.top - gap)
        if not self.available(rect):
            return
        self.cuts.append(rect)
        out = _recess(self.mesh, self.edge, self.part, rect, 0.05) if self.lod == "near" else 0
        variation.pane(
            self.mesh,
            self.ctx,
            self.edge,
            rect,
            "GLASS",
            self.floor_path,
            index,
            self.lod,
            out,
            True,
        )

    def window(self, index, on_balcony=False):
        if self.ctx.traits:
            trait_facade.window(self, index, on_balcony, _recess)
            return
        if self.curtain:
            self.curtain_bay(index)
            return
        name = self.appearance["window"]
        x, width = self.bays[index]
        # Glazed balcony access starts at the floor and keeps the street entrance count unchanged.
        if (
            on_balcony
            and not self.ctx.explicit_window
            and "window_03" in self.ctx.modules
            and width >= 1.4
            and self.panel("window_03", x, self.bottom, inset=0.06, bay_index=index)
        ):
            return
        w, h, _ = self.ctx.modules[name]["size_m"]
        y = (self.bottom + self.top - h) / 2
        if width < w or not self.panel(name, x, y, inset=0.06, bay_index=index):
            self.omit(name, "Insufficient clear space in a window bay.")
        elif self.street and self.style in HOUSES and not on_balcony and self.lod == "near":
            self.rain_hood(x, y + h, min(width - 0.04, w + 0.22))

    def rain_hood(self, x, y, width):
        """A shallow sunshade tucked below the main eave of a small house."""
        if self.appearance["awning"] != "auto" or y + 0.29 >= self.top:
            return
        cap = (x - width / 2, y + 0.045, x + width / 2, y + 0.145)
        if not self.available(cap) or not self.projection(cap, 0.27):
            return
        self.ctx.reserve(self.edge.corners(cap, 0.27))
        timber = self.style in TIMBER
        self.edge.block(
            self.mesh,
            cap,
            0,
            0.27,
            "WOOD" if timber else "METAL",
            "#62453A" if timber else "#6B7275",
        )

    def connect_balconies(self, left, right):
        """Join adjacent modules into a continuous gallery without stretching a GLB."""
        bottom = self.bottom
        gap = (left, bottom, right, bottom + 1.1)
        if self.lod == "far" or right <= left + EPS or not self.projection(gap, 0.9):
            return
        if self.lod == "near":
            self.ctx.reserve(self.edge.corners(gap, 0.9))
        slab = (left, bottom, right, bottom + 0.16)
        bar = (left, bottom + 1.03, right, bottom + 1.1)
        self.edge.block(self.mesh, slab, 0, 0.9, "CONCRETE", "#E6E4DA")
        self.edge.block(self.mesh, bar, 0.80, 0.9, "METAL", "#48535E")
        if self.style == "balcony_slab":
            self.edge.quad(self.mesh, (left, slab[3], right, bar[1]), "tile", "#DDDAD3", 0.89, True)
        else:
            self.edge.quad(
                self.mesh, (left, slab[3], right, bar[1]), "GLASS", "#92ADB9", 0.85, True
            )

    def upper(self, occupant, accent):
        height = self.top - self.bottom
        use = occupant["use"]
        housing = use in HOUSING
        balcony_auto = self.appearance["balcony"] == "auto"
        balcony = self.level > 1 and (housing or self.appearance["balcony"] not in ("none", "auto"))
        gallery = self.style in {"balcony_slab", "gallery_block"}
        adaptive = balcony_auto and self.street and housing
        if adaptive and self.style == "residential_tower":
            gallery = self.ctx.pick("balcony_plan", ["continuous", "paired"]) == "continuous"
        mapped = self.ctx.traits and balcony_auto and balcony
        previous_end = None
        connected = False
        last_balcony = False
        for i, (x, width) in enumerate(self.bays):
            if i == self.entry and self.level == 1:
                continue
            if use == "vacant":
                if self.level == 1 and width >= 2.4 and "shutter_01" in self.ctx.modules:
                    self.panel("shutter_01", x, self.bottom)
                continue
            if self.style == "retail_box" and self.face["role"] == "side":
                continue
            if (
                use == "parking"
                and self.level == 1
                and i == 0
                and width >= 2.4
                and "garage_01" in self.ctx.modules
                and self.panel("garage_01", x, self.bottom)
            ):
                continue
            # Stack balconies across floors and leave gaps between units.
            skip = (
                balcony_auto
                and not gallery
                and (i % 2 or (use == "home" and (i or self.entry is None)))
            )
            if adaptive and self.style == "residential_tower" and not gallery:
                skip = i % 3 == 2
            name = None
            if mapped:
                name = trait_facade.balcony(self, i, connected)
                connected = bool(name)
            elif balcony and not skip:
                if adaptive:
                    name = variation.balcony(self, i, gallery, connected)
                    connected = gallery and name
                else:
                    name = self.attach(
                        "balcony", i, self.bottom, "#FFFFFF", ["balcony_01", "balcony_02"]
                    )
                    if name and self.street and self.lod == "near":
                        room = (x - 1.2, self.bottom + 1.10, x + 1.2, self.bottom + 1.79)
                        if self.available(room) and self.projection(room, 0.9):
                            self.ctx.reserve(self.edge.corners(room, 0.9))
                            variation.dress_balcony(self, i, 2.4)
            self.has_balcony = self.has_balcony or bool(name)
            self.window(i, on_balcony=bool(name))
            last_balcony = bool(name) and i == len(self.bays) - 1
            if gallery and not adaptive and not mapped:
                if name and previous_end is not None:
                    self.connect_balconies(previous_end, x - 1.2)
                previous_end = x + 1.2 if name else None
        if (
            self.level == 1
            and self.entry is not None
            and self.appearance["awning"] not in ("auto", "none")
        ):
            self.attach("awning", self.entry, self.bottom + 2.2, accent, ["awning_01", "awning_02"])
        signed = use in COMMERCIAL and self.level == occupant.get("from", 1)
        if self.level > 1 and self.style == "shop_stack" and self.appearance["sign"] != "sign_01":
            self.upper_sign(occupant.get("tenant"), accent, last_balcony)
        elif signed or (self.level == 1 and self.appearance["sign"] not in ("auto", "none")):
            self.sign(occupant.get("tenant"), accent, self.top - 0.58)
        if self.ctx.traits:
            if self.lod == "near" and occupant["use"] in COMMERCIAL:
                from ..trait_shop import upper_signs

                upper_signs(self, accent)
            # Paint and trim may partition the wall further. Share only the openings.
            openings = len(self.cuts)
            trait_facade.surface(self)
            del self.cuts[openings:]
        elif self.lod == "far":
            # The far silhouette keeps the dominant glazing, without the mullions.
            color = (
                self.ctx.palette_color("glazing", "glass", variation.GLAZING)
                if self.curtain
                else CURTAIN_GLASS
            )
            self.fill([(height, "GLASS", color)] if self.style == "glass_office" else [])
        elif self.curtain:
            rail = self.ctx.palette_color("mullion_color", "frame", variation.FRAME)
            self.fill(
                [
                    (0.21, "METAL", "#374D59"),
                    (height - 0.22, "METAL", rail),
                    (height, "METAL", "#475E6A"),
                ]
            )
        elif self.style == "school_bar":
            self.fill(
                [
                    (0.33, "CONCRETE", "#6B6B6C"),
                    (height * 0.31, self.appearance["wall"], self.ctx.wall_color),
                    (height * 0.69, "GLASS", "#8EAAAB"),
                ]
            )
        elif self.style == "glass_office":
            self.fill([(0.18, "METAL", "#354D5B"), (height - 0.24, "GLASS", CURTAIN_GLASS)])
        elif self.style in TIMBER:
            self.fill(
                [
                    (0.24, "CONCRETE", "#645550"),
                    (height - 0.19, self.appearance["wall"], self.ctx.wall_color),
                    (height, "WOOD", "#49362F"),
                ]
            )
        elif self.style in BANDS:
            self.fill([(0.20, "CONCRETE", "#E7DFD5"), (0.32, "METAL", "#63615F")])
        elif self.style == "civic_block" and self.level == 1:
            self.fill([(1.3, "CONCRETE", "#857F75")])
        elif self.level == 1:
            self.fill([(0.28, "CONCRETE", "#6A696B")])
        else:
            self.fill([])

    def story(self, level, bottom, top):
        self.level, self.bottom, self.top = level, bottom, top
        self.floor_path = f"part/{self.part['id']}/face/{self.face['id']}/floor/{level}"
        self.cuts = self.hidden.copy()
        self.has_balcony = False
        self.reduced = level > self.detail_limit
        if self.reduced and self.lod == "near":
            self.ctx.warn(self.path, "Simplified upper facade details to fit the triangle budget.")
        occupant = _occupant(self.record, self.part, level)
        tenant = occupant.get("tenant")
        accent = occupant.get("accent") or self.ctx.accent(tenant)
        commercial = occupant["use"] in COMMERCIAL or self.appearance["shop"] not in (
            "none",
            "auto",
        )
        if level == 1 and self.entry is not None:
            self.entrance(commercial)
        if level == 1 and commercial and (self.entry is not None or self.style != "retail_box"):
            self.shopfront(tenant, accent)
        else:
            self.upper(occupant, accent)
        if self.ctx.traits and self.lod == "near" and self.face["role"] == "side":
            key = (self.part["id"], self.face["edge"])
            self.ctx.side_cuts.setdefault(key, []).extend(self.cuts)


def _plain(mesh, ctx, part, face, edge, top, appearance, cuts, service, lod):
    base = part["base_m"]
    if face.get("role") == "alley" and (not ctx.traits or ctx.traits["services.service_door"]):
        x = edge.width / 2
        door = (x - 0.5, base, x + 0.5, base + 2.1)
        if (
            "door_02" not in ctx.modules
            or edge.width < 1
            or part["floor_heights_m"][0] < 2.1
            or any(overlaps(door, cut) for cut in cuts)
        ):
            if lod == "near":
                ctx.warn("parts." + part["id"], "Service door unavailable or obstructed.")
                if ctx.traits:
                    ctx.omitted("Service door unavailable or obstructed.", "services.service_door")
        else:
            ctx.socket(
                f"{part['id']}_{face['id']}_service", edge.point(x, base), edge.normal, "service"
            )
            if ctx.traits and lod == "near":
                ctx.applied("services.service_door")
                ctx.side_cuts.setdefault((part["id"], face["edge"]), []).append(door)
            if lod != "far":
                edge.quad(mesh, door, "door_02")
                cuts.append(door)
    if lod == "near":
        for name, rect in service:
            if name == "vent_01":
                edge.quad(mesh, rect, name)
                cuts.append(rect)
    edge.fill(mesh, (0, base, edge.width, top), appearance["wall"], ctx.wall_color, cuts)


def generate(record, style, params, ctx, mesh, lod):
    appearance = record["appearance"]
    limit = trait_facade.detail_limit(ctx, params) if ctx.traits else float("inf")
    for part in record["parts"]:
        front = next((f for f in part["faces"] if f["role"] == "front"), None)
        if not front and lod == "near":
            ctx.warn(
                f"parts.{part['id']}.faces", "No front supplied. Omitted the principal entrance."
            )
        top = part["base_m"] + part["height_m"] - part["rise_m"]
        if part["roof"] == "flat":
            deck = roofs.flat(
                mesh, ctx, part, record["parts"], appearance.get("roof_material", "ROOF"), lod
            )
        else:
            deck = top
            roofs.house(record, part, front["edge"] if front else 0, mesh, ctx, lod)
        details = placement.details(mesh, ctx, record, part, lod, deck)
        placed = set()
        balcony_ac = {}
        faces = {f["edge"]: f for f in part["faces"]}
        for i, (a, b) in enumerate(edges(part["outer_m"])):
            edge = Edge.between(a, b)
            face = faces.get(i, {})
            hidden = list(edge.hidden(part, record["parts"]))
            if ctx.opening and (joint := ctx.opening.joint(part["id"], edge)):
                hidden.append(joint)
                if any(overlaps(rect, joint) for _, rect in details.get(i, [])):
                    raise ValueError(f"parts.{part['id']}: required detail hits the arch")
            if face.get("role") in ("front", "side"):
                wall = Wall(
                    mesh,
                    ctx,
                    record,
                    part,
                    face,
                    edge,
                    lod,
                    hidden,
                    details.get(i, []),
                    params,
                    balcony_ac,
                    limit,
                )
                base = part["base_m"]
                for level, h in enumerate(part["floor_heights_m"], 1):
                    wall.story(level, base, base + h)
                    base += h
                placed.update(wall.placed)
            else:
                _plain(
                    mesh, ctx, part, face, edge, top, appearance, hidden, details.get(i, []), lod
                )
            if deck > top + EPS:
                edge.fill(mesh, (0, top, edge.width, deck), "CONCRETE", "#BCB6AE", hidden)
        for ring in part["holes_m"]:
            for a, b in edges(ring):
                edge = Edge.between(a, b)
                edge.fill(
                    mesh,
                    (0, part["base_m"], edge.width, deck),
                    appearance["wall"],
                    ctx.wall_color,
                    list(edge.hidden(part, record["parts"])),
                )
        if (
            ctx.traits
            and lod == "near"
            and any(n < ctx.traits["services.ac_per_floor"] for n in balcony_ac.values())
        ):
            ctx.warn(f"parts.{part['id']}.faces", "Only some requested balcony AC units fit.")
        if ctx.explicit_window and appearance["window"] not in placed:
            raise ValueError(f"appearance.window: no eligible window bay on {part['id']}")
        for family in ("shop", "awning", "balcony", "sign"):
            name = appearance[family]
            if name not in ("none", "auto") and name not in placed:
                raise ValueError(
                    f"appearance.{family}: no eligible space for {name} on {part['id']}"
                )
    if ctx.traits:
        from ..trait_shop import decorate

        trait_facade.finish(ctx)
        decorate(record, ctx, mesh, lod)
    elif appearance.get("streetscape"):
        from ..frontage import decorate

        decorate(record, ctx, mesh, lod)
