"""Fifteen fictional review locations in local meters. No gameplay or imported map data.

SPDX-License-Identifier: GPL-3.0-only
"""

from math import cos, pi, radians, sin
from random import Random

from builder import example, generate
from mesh import Mesh
from records import PROFILES
from street_props import prop
from traits import companion

# Title, lettering, local time, night mix, street and alternate views (eye, target, vertical FOV).
VIEWS = {
    "akihabara": (
        "Akihabara",
        "秋葉原",
        "18:24",
        0.71,
        (5, 2.6, 9, -3, 8, -12, 63),
        (-6, 6, -6, 13, 11, -19, 61),
    ),
    "kabukicho": (
        "Kabukicho",
        "歌舞伎町",
        "21:12",
        1,
        (1.8, 1.8, 10, -0.8, 5.2, -9, 56),
        (-2, 2.6, -7, 2, 5, -19, 62),
    ),
    "omoide": (
        "Omoide Yokocho",
        "思い出横丁",
        "19:48",
        0.98,
        (0.48, 1.56, 1.8, -0.54, 1.97, -4.2, 68),
        (-0.56, 1.43, -10, 1.16, 1.9, -13.2, 63),
    ),
    "nakano": (
        "Nakano Sun Mall",
        "中野サンモール",
        "13:15",
        0.18,
        (-0.95, 1.72, 3, 0.8, 3.45, -11, 68),
        (1.2, 2, -13, -2, 3.7, -19, 65),
    ),
    "asakusa": (
        "Asakusa",
        "浅草",
        "16:32",
        0.16,
        (-1.3, 1.85, -9, 0.5, 2.95, -25, 52),
        (2.8, 2, -27, -0.8, 4.1, -38, 62),
    ),
    "yanaka": (
        "Yanaka & Nezu",
        "谷中・根津",
        "09:42",
        0.03,
        (1.15, 1.65, 2, -0.65, 2.8, -9, 60),
        (-1, 2, -14, 2, 2.55, -22, 57),
    ),
    "denenchofu": (
        "Den-en-chofu",
        "田園調布",
        "15:36",
        0.1,
        (-2, 1.84, 6, 3, 2.85, -9, 55),
        (2, 3, -13, -6, 3, -24, 54),
    ),
    "danchi": (
        "Takashimadaira",
        "高島平団地",
        "16:22",
        0.12,
        (-5, 2.5, 13, 8, 8, -12, 63),
        (-3, 9, -9, 12, 9, -18, 48),
    ),
    "makuhari": (
        "Makuhari Bay Town",
        "幕張ベイタウン",
        "11:28",
        0.01,
        (-5, 2.35, 11, 6, 7.5, -11, 62),
        (5, 6.3, -8, -9, 7.8, -21, 57),
    ),
    "toyosu": (
        "Toyosu & Shinonome",
        "豊洲・東雲",
        "18:47",
        0.81,
        (-27, 6.6, 59, 4, 18, -36, 65),
        (47, 10, 36, 9, 18, -20, 59),
    ),
    "ginza": (
        "Ginza",
        "銀座",
        "17:52",
        0.45,
        (-8, 2.6, 12, 9, 9.4, -9, 64),
        (8, 2.4, -8, -11, 7.7, -19, 50),
    ),
    "marunouchi": (
        "Marunouchi",
        "丸の内",
        "18:36",
        0.66,
        (-37, 2.45, 76, -3, 14, -4, 47),
        (138, 4.2, 46, 99, 14, -7, 54),
    ),
    "chiba": (
        "Chiba Roadside",
        "千葉県",
        "17:02",
        0.24,
        (-12, 1.93, 15, 2, 2, -7, 44),
        (9, 1.7, 3, 0, 2.3, -8, 50),
    ),
    "monorail": (
        "Chiba Monorail",
        "千葉都市モノレール",
        "10:14",
        0.01,
        (9.1, 2, 10, -0.6, 6.2, -10, 56),
        (-7.5, 3, -14, 1, 8, -27, 60),
    ),
    "harbor": (
        "Tokyo Port",
        "東京港",
        "16:55",
        0.18,
        (-7, 3.8, 17, 4, 4, -13, 51),
        (14, 6, -11, -10, 5.3, -24, 53),
    ),
}

WHITE = "#F6F1DB"
STEEL = "#454E5A"
STONE = "#C3BFB2"
LIGHT = "#FFE4A4"


def axis(angle):
    return cos(radians(angle)), 0, sin(radians(angle))


class Block:
    def __init__(self, key, kit):
        self.key, self.kit = key, kit
        self.rng = Random(key)
        self.mesh = Mesh()
        self.count = 0

    def box(self, x, y, z, w, h, d, color, material="SOLID"):
        self.mesh.box((x, y, z), (w, h, d), material, color)

    def rod(self, a, b, width=0.06, color=STEEL, material="SOLID"):
        self.mesh.beam(a, b, width, material, color)

    def put(self, kind, x, z, angle=0, y=0):
        self.mesh.add(prop(kind, self.rng.randrange(65536)), (x, y, z), axis(angle))

    def build(
        self,
        style,
        x,
        z,
        angle,
        w,
        d,
        floors,
        color,
        *,
        use=None,
        ground=None,
        sides=0.48,
        lod="near",
        corner=0,
        lit_ratio=None,
        **appearance,
    ):
        r = example(style, self.kit)
        self.count += 1
        r.update(id=f"{self.key}_{self.count}", use=use or r["use"])
        r["appearance"] = {"wall_color": color}
        r["appearance"].update(appearance)
        spec = self.kit.styles[style]
        # On wide shopping streets leave a solid end pier to carry a poster beside the glazing.
        if self.key in ("ginza", "akihabara") and use == "retail" and w >= 10:
            r["build"].setdefault("params", {})["margin_m"] = 1.95
        h = spec["floor_m"]
        outline = [[-w / 2, 0], [w / 2, 0], [w / 2, d], [-w / 2, d]]
        if corner:
            # A cut corner lets the storefront turn toward an intersection.
            outline = [
                [-w / 2 + corner, 0],
                [w / 2 - corner, 0],
                [w / 2, corner],
                [w / 2, d],
                [-w / 2, d],
                [-w / 2, corner],
            ]
        p = {"id": "main", "outer_m": outline, "floors": floors, "faces": []}
        r["parts"] = [p]
        for i in range(len(outline)):
            rear = i == len(outline) // 2
            role = "front" if i == 0 else "rear" if rear else "side"
            space = 1.55 if i == 0 or spec["generator"] == "hall_v1" else 0.42 if rear else sides
            p["faces"].append({"id": f"edge_{i}", "edge": i, "role": role, "clear_m": space})
        if spec["generator"] == "facade_v1":
            p["floor_heights_m"] = [max(h, 3.9) if ground else h] + [h] * (floors - 1)
            if ground:
                tenant = "konbini" if ground == "konbini" else "shop"
                p["occupancy"] = [
                    {
                        "from": 1,
                        "to": 1,
                        "use": "retail" if ground == "konbini" else ground,
                        "tenant": tenant,
                    }
                ]
                if use in ("retail", "entertainment", "food"):
                    for n in range(2, floors + 1):
                        p["occupancy"].append(
                            {"from": n, "to": n, "use": use, "tenant": f"floor_{n}"}
                        )
        pair = companion(r, self.key, self.kit)
        if lit_ratio is not None:
            pair["values"]["windows.lit_ratio"] = lit_ratio
            pair["origins"]["authored"].append("windows.lit_ratio")
        result = generate(r, self.kit, traits=pair, world_key="japan_horizon")
        self.mesh.add(result["geometry"][lod], (x, 0, z), axis(angle))

    def landmark(self, key, x, z):
        self.count += 1
        self.mesh.add(generate(example(key, self.kit), self.kit)["geometry"]["near"], (x, 0, z))

    def skyline(self, z, height, step=16, span=9):
        # Simple distant silhouettes with broken horizontal light bands.
        for j in range(-span, span + 1):
            x = j * step
            w = step * self.rng.uniform(0.72, 1.05)
            h = max(4, int(height * self.rng.uniform(0.28, 1.18)))
            depth = z - self.rng.uniform(0, 12)
            self.box(
                x,
                h / 2,
                depth - 8,
                w,
                h,
                16,
                self.rng.choice(["#81929D", "#6C8197", "#8D9299", "#566378"]),
            )
            self.box(x, h + 1, depth - 8, w * 0.6, 2, 9, STEEL)
            for y in range(2, h - 1, 4):
                col = self.rng.choice(["#90B1C0", "#394F69", "#587492"])
                if VIEWS[self.key][3] > 0.45 and self.rng.random() < 0.28:
                    col = self.rng.choice(["#A9A494", "#A3BDCF"])
                self.mesh.quad(
                    (x - w * 0.43, y, depth + 0.04),
                    (x + w * 0.43, y, depth + 0.04),
                    (x + w * 0.43, y + 1.6, depth + 0.04),
                    (x - w * 0.43, y + 1.6, depth + 0.04),
                    "glow" if col in ("#A9A494", "#A3BDCF") else "SOLID",
                    col,
                )

    def wires(self, x, start, n, spacing=17):
        for j in range(n):
            z = start - j * spacing
            self.put("pole", x, z)
            if not j:
                continue
            for dx, y in [(-1, 10.5), (0, 10.5), (1, 10.5), (-0.65, 8.2), (0.65, 8.2), (0.62, 7.9)]:

                def point(t, dx=dx, y=y, z=z):
                    return (x + dx, y - (2.2 if y > 10 else 3.4) * t * (1 - t), z + spacing * t)

                for k in range(6):
                    self.rod(point(k / 6), point((k + 1) / 6), 0.032, "#2A2B36")
            # A service drop needs a support at the opposite end.
            if self.key != "chiba" and j % 2:
                self.mesh.add(prop("pole", j), (-x, 0, z - 4))
                self.rod((x, 8.1, z), (-x, 8.1, z - 4), 0.034)

    def walk(self, half, people, end, start=0, offset=0):
        occupied = []
        for _ in range(people):
            x = self.rng.choice([-1, 1]) * self.rng.uniform(offset, half)
            z = self.rng.uniform(start, end)
            if any((a - x) ** 2 + (c - z) ** 2 < 0.76 for a, c in occupied):
                continue
            if any((view[0] - x) ** 2 + (view[2] - z) ** 2 < 10 for view in VIEWS[self.key][4:]):
                continue
            occupied.append((x, z))
            self.put("person", x, z, self.rng.choice([0, 180]) + self.rng.uniform(-32, 32))

    def avenue(self, lane, edge, *, cross=True, traffic=True, start=0):
        self.box(0, -0.18, -31, lane * 2, 0.22, 160, "#545763", "asphalt")
        for side in [-1, 1]:
            self.box(side * (lane + edge) / 2, -0.085, -31, edge - lane, 0.17, 160, STONE, "paving")
            self.box(side * (lane + 0.09), -0.012, -31, 0.18, 0.075, 160, "#D5D0BE")
            for z in range(-89, 20, 8):
                self.box(side * (lane - 0.24), -0.062, z, 0.38, 0.012, 0.66, STEEL)
                for j in range(5):
                    self.box(
                        side * (lane - 0.24),
                        -0.055,
                        z + j * 0.12 - 0.24,
                        0.32,
                        0.007,
                        0.04,
                        "#1F2834",
                    )
            if lane > 2:
                self.box(side * (lane - 0.44), -0.058, -30, 0.1, 0.012, 145, WHITE)
            if lane > 5:
                for z in range(-90, 28, 5):
                    if not -5 < z < 6:
                        self.box(side * 3.2, -0.058, z, 0.11, 0.012, 2.55, WHITE)
            if traffic:
                for z in range(-70, 6, 15):
                    self.put("streetlight", side * (lane + 0.53), z, side * 90)
        if lane > 3:
            self.box(0, -0.06, -46, 0.155, 0.01, 85, "#EAB343")
            self.box(0, -0.06, 20, 0.155, 0.01, 32, "#EAB343")
        if cross:
            for j in range(-int(lane) + 1, int(lane)):
                self.box(j, -0.056, 0, 0.56, 0.015, 3.4, WHITE)
            for side in (-1, 1):
                self.box(side * lane / 2, -0.055, -side * 3, lane - 0.7, 0.012, 0.23, WHITE)
            if traffic and self.key != "monorail":
                self.put("signal", -lane - 0.28, -2.25)
                self.put("signal", lane + 0.28, 2.25, 180)
        if traffic:
            for i, z in enumerate([-9, -24, -32, -41, -51, -59]):
                side = (-1, 1, 1, -1, 1, -1)[i]
                x = side * (1.72 if lane < 5 or i % 3 else 4.63)
                self.put(
                    ("taxi", "kei", "sedan", "truck", "kei", "sedan")[i],
                    x,
                    z,
                    0 if side > 0 else 180,
                    -0.07,
                )
            self.walk(edge - 1.2, 34, -59, start, lane + 0.95)

    def row(self, side, edge, first, sequence, *, gap=0.95, depth=11, setback=0):
        z = first
        for style, w, n, paint, ground, use in sequence:
            x = edge + self.rng.uniform(0, setback)
            z -= w / 2
            self.build(
                style,
                side * x,
                z,
                side * 90,
                w,
                depth,
                n,
                paint,
                ground=ground,
                use=use,
                lod="mid" if z < -43 else "near",
                corner=2.2 if self.key in ("ginza", "makuhari") and w > 14 else 0,
            )
            z -= w / 2 + gap
        return z


def city(b):
    key = b.key
    lane, edge = {
        "akihabara": (7, 11.7),
        "kabukicho": (2.7, 5.2),
        "ginza": (8, 13),
        "makuhari": (5.8, 10.5),
        "monorail": (7.6, 11.5),
    }[key]
    colors = {
        "akihabara": ["#DB4437", "#468ACE", "#F9DFB1", "#EBEEE9", "#3959A3", "#F6A632"],
        "kabukicho": ["#685366", "#D6B3AC", "#6A808F", "#693734", "#746D94", "#D2D3E1"],
        "ginza": ["#ECE4D2", "#3B424B", "#929EAA", "#F4EFDC", "#324456", "#D5B889"],
        "makuhari": ["#ECA384", "#F4D89A", "#F4EED3", "#ACD5C8", "#F1D1C4", "#DE935D"],
        "monorail": ["#B4B3AF", "#D4C4B8", "#DEDBD1", "#829AAD", "#CF8E72", "#9CABB5"],
    }[key]
    b.avenue(lane, edge, traffic=key != "kabukicho", cross=key != "kabukicho")
    for side in [-1, 1]:
        sequence = []
        for i in range(7 if key == "kabukicho" else 6):
            idx = (i + (3 if side == 1 else 0)) % 6
            style, ground, use = "shop_stack", "retail", "retail"
            if key == "ginza":
                style = ("tile_office", "glass_office", "glass_office")[idx % 3]
                w, n = (19, 16, 21)[idx % 3], (7, 10, 8)[idx % 3]
                if i % 2:
                    use = "office"
            elif key == "makuhari":
                style = ("balcony_slab", "gallery_block", "walkup")[idx % 3]
                w, n = (20, 16, 18)[idx % 3], (7, 5, 8, 6)[idx % 4]
                ground, use = ("food" if i % 2 else "retail"), "apartments"
            elif key == "monorail":
                style = (
                    "tile_office",
                    "shop_stack",
                    "hotel_grid",
                    "glass_office",
                    "balcony_slab",
                    "shop_stack",
                )[idx]
                w, n = (14, 10, 15, 18, 13, 11)[idx], (6, 4, 7, 9, 7, 5)[idx]
                use = None
            else:
                if key == "kabukicho":
                    ground, use = "food", "entertainment"
                    w, n = (8, 7, 10, 6, 9, 8)[idx], (5, 7, 5, 8, 6, 4)[idx]
                else:
                    w, n = (12, 8, 11, 13, 8, 10)[idx], (7, 5, 8, 6, 4, 7)[idx]
                    style = ("shop_stack", "tile_office", "shop_stack")[idx % 3]
            sequence.append((style, w, n, colors[idx], ground, use))
        first = 2 if key == "kabukicho" else -2 if key in ("ginza", "makuhari") else 9
        b.row(side, edge, first, sequence[:3], setback=0.36)
        z = first - sum(item[1] + 0.95 for item in sequence[:3])
        b.row(side, edge, z - 3.9, sequence[3:], setback=0.65)
        if key in ("ginza", "makuhari"):
            # Continue the block around the corner and across the side street.
            b.box(side * (edge + 38), -0.23, 5, 76, 0.32, 10, "#686870", "asphalt")
            b.box(side * (edge + 38), -0.15, -21, 76, 0.29, 42, STONE, "paving")
            b.box(side * (edge + 38), -0.15, 27, 76, 0.29, 34, STONE, "paving")
            for j in range(3):
                sx = side * (edge + 21 + 19 * j)
                paint = colors[(j + 2) % 6]
                b.build(
                    "tile_office" if key == "ginza" else "walkup",
                    sx,
                    -2,
                    0,
                    18,
                    14,
                    6 + j,
                    paint,
                    ground="retail",
                    lod="mid",
                )
                b.build(
                    "glass_office" if key == "ginza" else "balcony_slab",
                    sx,
                    12,
                    180,
                    17,
                    12,
                    7,
                    paint,
                    lod="mid",
                )
                b.put("tree", sx, 0.3)
            b.build("tile_office", side * 83, 6, 90 * side, 29, 11, 11, colors[0], lod="mid")
            b.put("kei", side * (edge + 18), 5, 90 * side, -0.07)
            for i in range(7):
                b.box(side * (edge + 1), -0.058, 2 + i, 3, 0.01, 0.46, WHITE)
        b.put("bike", side * (edge - 1.06), -8, 8)
        if key in ("ginza", "makuhari"):
            for z in range(-14, -80, -11):
                b.put("ginkgo" if key == "makuhari" else "tree", side * (lane + 1.3), z)
        elif key != "kabukicho":
            b.put("vending", side * (edge - 0.55), -4.5, side * 90)
    if key == "kabukicho":
        b.walk(3.2, 35, -47, -2)
        gate(b)
    if key == "monorail":
        train(b)
    b.skyline(-110, 67)
    b.skyline(-125, 96, 24)
    b.build(
        "tile_office" if key == "kabukicho" else "glass_office",
        1,
        -103,
        0,
        23,
        19,
        10,
        "#97A4AB",
        lod="mid",
        lit_ratio=0.24,
    )


def gate(b):
    # Curved crimson steel portals and bulb strings on both faces.
    for s in (-1, 1):
        for dz in (-0.25, 0.25):
            b.box(s * 3.64, 2.73, dz, 0.25, 5.46, 0.25, "#D42C25")
            b.box(s * 3.64, 2.98, dz + 0.14, 0.08, 4.96, 0.04, "#FF452B", "glow")
        b.box(s * 3.64, 0.43, 0, 0.6, 0.86, 0.97, STEEL)
        b.box(s * 3.64, 5.74, 0, 1.1, 0.88, 1.06, "#F12328", "glow")
        b.box(s * 3.64, 6.16, 0, 1.25, 0.14, 1.18, "#EEAD50")

    def arch(x, h):
        return x, h + 0.82 * (1 - (x / 3.64) ** 2), 0.22

    for i in range(24):
        x = -3.64 + i * 7.28 / 24
        for y in (4.97, 5.85):
            b.rod(arch(x, y), arch(x + 7.28 / 24, y), 0.135, "#FD1727", "glow")
            a, h, z = arch(x, y)
            b.box(a, h, z + 0.13, 0.09, 0.09, 0.1, LIGHT, "glow")
        b.rod(arch(x, 4.97), arch(x, 5.85), 0.06, "#F24027")
    b.box(0, 6.3, 0.48, 4.7, 0.99, 0.25, "#FC2432", "glow")
    b.mesh.quad(
        (-2.22, 5.89, 0.62), (2.22, 5.89, 0.62), (2.22, 6.72, 0.62), (-2.22, 6.72, 0.62), "portal"
    )


def train(b):
    # Twin overhead guideways. The cars hang below the near beam.
    for z in range(16, -88, -19):
        b.box(0, 6, z, 1.08, 12, 1.18, "#B8BDB8", "CONCRETE")
        b.box(0, 12, z, 8.9, 1, 1.5, "#93A5AE")
        for side in (-1, 1):
            b.rod((0, 8.4, z), (3.5 * side, 11.9, z), 0.72, "#A1ACB6")
    for x in (-3, 3):
        b.box(x, 11, -36, 1.02, 1.4, 111, "#7794AB")
        for dx in (-0.64, 0.64):
            b.box(x + dx, 10.4, -36, 0.32, 0.28, 111, "#BFD1CE")
    for z in (-9, -22):
        b.box(3, 8.2, z, 2.65, 2.85, 12.8, "#DAEBE5", "METAL")
        b.box(3, 9.8, z, 1.56, 0.42, 11.9, STEEL)
        for dz in (-4, 4):
            b.box(3, 10.1, z + dz, 0.78, 0.66, 1.04, STEEL)
        b.box(3, 7.38, z, 2.69, 0.44, 12.83, "#2081C7")
        b.box(3, 7.08, z, 2.695, 0.12, 12.84, "#35CCDF")
        for side in (-1, 1):
            for j in range(8):
                b.box(3 + side * 1.335, 8.6, z - 5.42 + 1.55 * j, 0.07, 1.36, 1.39, "#172D41")
            b.box(3, 8.57, z + 6.42 * side, 2.49, 1.9, 0.1, "#172D41")
            b.box(3, 8.3, z + 6.48 * side, 0.1, 1.36, 0.06, STEEL)
            b.box(3, 9.24, z + 6.49 * side, 1.12, 0.32, 0.04, "#FFB144", "glow")
            b.box(3 + side * 0.93, 7.39, z + 6.44, 0.39, 0.17, 0.11, WHITE, "glow")


def arcade(b):
    def roof(z, j):
        a = pi * j / 12
        return 4.7 * cos(a), 5.7 + 3.45 * sin(a), z

    for j in range(12):
        b.mesh.quad(
            roof(9, j),
            roof(9, j + 1),
            roof(-55, j + 1),
            roof(-55, j),
            "glow",
            "#CFEBEF" if 2 <= j < 10 else "#709AAD",
        )
        b.rod(roof(9, j), roof(-55, j), 0.084, STEEL)
    for z in range(9, -55, -4):
        for j in range(12):
            b.rod(roof(z, j), roof(z, j + 1), 0.2, "#465D6D")
        for s in (-1, 1):
            b.box(s * 4.08, 5.62, z, 0.97, 0.24, 4.02, WHITE)
            b.box(s * 4.32, 2.8, z, 0.15, 5.6, 0.15, STEEL)
            b.rod((s * 4.06, 5.6, z), (s * 2.65, 5.6, z), 0.1)
            b.box(s * 2.65, 5.4, z, 0.37, 0.39, 0.37, "#FFF4BF", "glow")
        if z % 8 == 1:
            b.rod((0, 8.97, z), (0, 6.94, z))
            b.box(0, 6.5, z, 1.35, 1.7, 0.12, WHITE)
            b.mesh.quad(
                (-0.66, 5.67, z + 0.07),
                (0.66, 5.67, z + 0.07),
                (0.66, 7.33, z + 0.07),
                (-0.66, 7.33, z + 0.07),
                f"ad_p{1 + abs(z) // 8 % 6:02d}",
            )


def lanes(b):
    key = b.key
    edge = {"nakano": 4.65, "omoide": 2.02, "asakusa": 4.95, "yanaka": 3.67, "denenchofu": 5.5}[key]
    quiet = key in ("yanaka", "denenchofu")
    if quiet:
        b.avenue(edge - 1, edge, cross=False, traffic=False)
        b.wires(-edge + 0.47, 7, 5)
    else:
        b.box(
            0,
            -0.09,
            -24,
            edge * 2 + 6,
            0.18,
            85,
            "#82746E" if key == "omoide" else "#D1B89E",
            "paving",
        )
        for s in (-1, 1):
            for x in (edge * 0.58, edge * 0.63):
                b.box(s * x, 0.008, -22, 0.085, 0.014, 80, "#75493F")
    if key == "nakano":
        arcade(b)
    end = {"asakusa": -30, "nakano": -49, "omoide": -31}.get(key, -54)
    for side in (-1, 1):
        z = 7
        i = 0
        while z > end + 3:
            houses = key == "denenchofu"
            w = (
                b.rng.randrange(7, 11)
                if houses
                else b.rng.choice([4.5, 5, 6, 7])
                if key != "omoide"
                else b.rng.choice([4.5, 4, 5])
            )
            depth = 8
            x = edge
            style = "timber_shop"
            floors, ground, use = 2, ("food" if key == "omoide" or i % 2 else "retail"), "home"
            paint = b.rng.choice(["#BB8756", "#7E5A4F", "#61483D", "#CFA379", "#D8CBAD"])
            if quiet:
                if houses or i % 4 != 1:
                    style = b.rng.choice(
                        ["tile_house", "siding_house", "compact_house", "row_house", "farmhouse"]
                    )
                    ground = None
                paint = b.rng.choice(["#D9C0AB", "#E3DCCE", "#ABC0C8", "#F8E9CC", "#BE9173"])
                x += b.rng.uniform(2.8, 4.8) if houses else b.rng.uniform(0.15, 1.5)
                if style == "compact_house":
                    floors = 3
            if key == "nakano":
                style = "shop_stack"
                paint = b.rng.choice(["#CA8462", "#F2C877", "#A1C8DF", "#DDDBC6"])
                floors = 3
            if key == "asakusa":
                floors = 1
            z -= w / 2
            b.build(style, x * side, z, 90 * side, w, depth, floors, paint, use=use, ground=ground)
            if houses:
                b.box(side * edge, 0.57, z - 1, 0.38, 1.14, w - 2, "#C2BCB1", "brick")
                for j in range(int((w - 2) / 2)):
                    b.put("hedge", side * (edge + 0.37), z - w / 2 + 1 + j * 2, 90 * side, 0.48)
                b.put("ginkgo" if i % 3 == 1 else "tree", side * (edge + 1.47), z - 1)
                if i % 2:
                    b.put("kei", side * (edge + 1.42), z + w / 2 - 0.35, side * 90)
            elif quiet:
                b.put("pot", side * (x - 0.49), z - 1.3)
                b.put("pot", side * (x - 0.5), z - 1.9)
                if i % 3 == 1:
                    b.put("vending", side * (x - 0.47), z + 1.5, 90 * side)
                elif i % 3 == 2:
                    b.put("bike", side * (x - 0.5), z + 1.24, 12)
                if i % 2:
                    b.put("tree", side * (edge + 2.3), z - w / 2 - 0.83)
            elif key == "omoide":
                for j in (-1.36, 1.36):
                    b.box(side * (x - 0.74), 0.5, z + j, 0.32, 0.09, 0.32, "#9F3522")
                    b.box(side * (x - 0.74), 0.25, z + j, 0.17, 0.5, 0.19, "#624939")
            elif i % 2:
                b.put("pot", side * (x - 0.86), z - 1.22)
            z -= w / 2 + (2.6 if houses else 1.7 if quiet else 0.38)
            i += 1
    if key == "asakusa":
        b.landmark("kaminarimon", 0, -39)
        b.build("temple_hall", 0, -54, 0, 19, 14, 1, "#C94124")
        for s in (-1, 1):
            b.build("timber_shop", s * 15, -40, 0, 9, 7, 2, "#A6734F", ground="retail")
            b.put("tree", s * 8.4, -39)
            b.put("ginkgo", s * 10.7, -37)
    elif quiet:
        b.build("shrine_hall", 0, -65, 0, 11, 9, 1, "#9B5139")
        for x in (-9, -5, 6, 10):
            b.put("tree", x, -61)
    elif key == "omoide":
        for z in range(6, -31, -4):
            b.rod((-edge, 3.9, z), (edge, 3.52, z - 1), 0.033)
            for j in range(5):
                x = (j - 2) * 0.69
                b.box(
                    x,
                    3.48 - x * 0.095,
                    z - 0.5 - x * 0.25,
                    0.23,
                    0.32,
                    0.23,
                    "#FF7244" if j % 2 else "#FFCF80",
                    "glow",
                )
                b.box(x, 3.68 - x * 0.095, z - 0.5 - x * 0.25, 0.16, 0.1, 0.16, STEEL)
                b.box(x, 3.29 - x * 0.095, z - 0.5 - x * 0.25, 0.16, 0.08, 0.16, STEEL)
        b.build("shop_stack", 0, -38, 0, 10, 8, 4, "#775956", ground="food")
    if key == "asakusa":
        b.walk(3.55, 15, -34, -14, 1.12)
    else:
        b.walk(edge * 0.57, 5 if quiet else 8 if key == "omoide" else 26, end, -5)
    b.skyline(-87, 14 if quiet else 26)


def court(b):
    b.box(0, -0.105, -26, 220, 0.18, 160, "#BABC85", "CONCRETE")
    b.box(0, -0.05, -12, 8, 0.1, 78, "#929393", "paving")
    b.box(0, -0.055, -4, 34, 0.1, 3, "#C2B9A6", "paving")
    for s in (-1, 1):
        b.build(
            "balcony_slab",
            s * 15,
            -12,
            s * 90,
            43,
            11,
            9 if s < 0 else 11,
            "#DDD3BE" if s > 0 else "#D2DDDA",
            sides=1.1,
        )
        b.build("gallery_block", s * 33, -51, 0, 31, 11, 8, "#DBDDCE", lod="mid")
        for z in (6, -13, -28, -37):
            b.put("tree", s * 7, z)
            b.put("hedge", s * 8.2, z + 1.85, 90)
            b.put("bench", s * 5.55, z - 2.1, s * 90)
        for j in range(5):
            b.put("bike", s * (9 + j * 0.78), -7.2)
    b.build("gallery_block", -1, -48, 0, 29, 12, 6, "#E4CCAA")
    b.walk(3.4, 9, -37, -7)
    b.skyline(-96, 33)


def waterfront(b):
    b.box(0, -0.7, -69, 320, 1.4, 139, "#877F79", "paving")
    b.box(0, -1.22, 33, 320, 0.12, 69, "#3B617E", "water")
    b.box(0, -0.5, 69, 245, 1, 9, "#AAA8AC", "paving")
    for i, x in enumerate([-69, -34, -6, 26, 58, 86]):
        z = [-21, -28, -43, -21, -34, -24][i]
        w = [19, 19, 23, 22, 21, 18][i]
        b.build(
            "residential_tower",
            x,
            z,
            0,
            w,
            19,
            [21, 26, 16, 23, 25, 15][i],
            ["#C8C4B5", "#BFD3DD", "#B6C6D3"][i % 3],
            sides=1.24,
            corner=2.2 if i in (1, 3) else 0,
            lod="mid",
        )
        b.build("gallery_block", x, -9, 0, w - 3, 8, 2, "#D2C4B1", ground="food", lod="mid")
        b.put("tree", x, -4)
        b.put("streetlight", x + 5, -2)
    for x in range(-95, 96, 3):
        b.box(x, 0.58, -0.4, 0.083, 1.16, 0.08, STEEL)
        b.box(x, 1.14, -0.4, 3, 0.09, 0.08, STONE)
        b.box(x, 0.48, -0.4, 3, 0.048, 0.04, STEEL)
    b.build("glass_office", -106, -20, 0, 33, 25, 20, "#8496AD", lod="mid")
    b.build("residential_tower", -143, -11, 0, 29, 23, 19, "#B0B3CD", lod="mid")
    b.skyline(-105, 96, 21)
    b.skyline(-144, 148, 27)


def station(b):
    b.box(0, -0.11, -8, 480, 0.22, 228, "#AFA899", "paving")
    b.landmark("tokyo_station_marunouchi", 0, 0)
    for i, x in enumerate([-154, -108, -60, -11, 38, 86, 146]):
        b.build(
            "glass_office",
            x,
            -45 - i % 3 * 7,
            0,
            38,
            29,
            [19, 33, 18, 22, 14, 26, 27][i],
            "#AAB6C2",
            lod="mid",
        )
    b.skyline(-111, 118, 33)
    for side in (-1, 1):
        for i in range(3):
            b.build(
                "glass_office",
                side * 201,
                42 - i * 42,
                side * 90,
                35,
                31,
                11 + i * 4,
                "#9AA3B7",
                lod="mid",
            )
    for s in (-1, 1):
        for i in range(9):
            x = s * (35 + i * 8)
            b.box(x, 0.16, 33, 7.95, 0.32, 6, "#8F9788")
            b.put("tree", x, 33, y=0.31)
            b.put("bench", x, 37)
            b.put("streetlight", x - 2, 39)
        for x in range(0, 167, 4):
            b.box(s * x, 0.23, 13, 0.15, 0.46, 0.15, STEEL)
    b.walk(53, 43, 8, 45)
    for i in range(6):
        b.put("taxi" if i % 2 else "sedan", i * 21 - 68, 9, 90)


def roadside(b):
    b.box(0, -0.102, -28, 280, 0.2, 139, "#878587", "asphalt")
    b.build("corner_store", 1, -9, 0, 20, 10, 1, "#F7EDD5", ground="konbini")
    b.build("retail_box", -25, -12, -13, 19, 16, 1, "#D6D9D4", ground="retail")
    b.build("workshop", 22, -17, 0, 14, 13, 1, "#B2B9BD")
    b.build("tile_house", -8, -27, 0, 12, 9, 2, "#BDB29A")
    b.build("siding_house", 12, -24, 0, 9, 10, 2, "#F3EADB")
    b.wires(16, 16, 5)
    for i in range(9):
        x = i * 2.8 - 10
        b.box(x, 0.011, -4, 0.11, 0.018, 5.45, WHITE)
        if i in (1, 5, 6):
            b.put("kei" if i == 5 else "sedan", x + 1.4, -4, 180 if i == 6 else 0)
    b.put("truck", 15, 1, 8)
    b.put("vending", 11.6, -8.4)
    b.put("bike", -9.65, -7.4)
    b.put("person", 2, -7.1)
    b.put("person", -1, -6.2, 180)
    for x in (-17, 14):
        b.put("tree", x, -13)
    b.box(10, 4, 4, 0.35, 8, 0.35, "#E8E3DD")
    b.box(10, 7.25, 4, 4.4, 1.42, 0.48, "#148971")
    b.mesh.quad(
        (7.84, 6.7, 4.26), (12.16, 6.7, 4.26), (12.16, 7.8, 4.26), (7.84, 7.8, 4.26), "ad_h06"
    )
    b.box(10, 5.84, 4, 2.3, 0.78, 0.48, "#E77037")
    for z in (10, 18):
        b.box(0, 0.007, z, 150, 0.01, 0.13, WHITE)
    b.box(0, 0.007, 14, 150, 0.011, 0.12, "#FFAF52")
    for side in (-1, 1):
        for j in range(4):
            b.put("tree", side * (38 + j * 4), 5 - j * 7)
            b.build(
                "siding_house", side * 61, 4 - j * 12, side * 90, 10, 8, 2, "#DDCFBE", lod="mid"
            )
    b.skyline(-75, 17)


def port(b):
    b.box(-23, -0.13, -47, 104, 0.26, 162, "#8A8890", "asphalt")
    b.box(68, -1, -45, 78, 0.1, 183, "#638499", "water")
    b.build("warehouse", -16, -7, -90, 40, 28, 1, "#E1DDD1")
    b.build("factory", -16, -44, -90, 31, 23, 1, "#C8C4BC")
    b.build("warehouse", 4, -58, 0, 31, 17, 1, "#B3C7D3")
    for j in range(3):
        z = -j * 26 - 6
        for x in [21, 28]:
            for s in (-1, 1):
                b.rod((x, 0, z + 4 * s), (x, 15, z + 1.6 * s), 0.75, "#EA5032")
            b.box(x, 15, z, 1, 1, 8, "#D64023")
        for s in (-1, 1):
            b.rod((11, 15, z + 1.7 * s), (45, 15, z + 1.7 * s), 0.69, "#E0472B")
            for x in (12, 42):
                b.rod((x, 15, z + 1.7 * s), (25, 24, z + 1.7 * s), 0.1, STEEL)
            b.rod((21, 15, z + 1.7 * s), (25, 24, z + 1.7 * s), 0.53, "#E0472B")
            b.rod((28, 15, z + 1.7 * s), (25, 24, z + 1.7 * s), 0.53, "#E0472B")
        b.box(32, 14, z, 2.5, 2.3, 3, "#EDD4A2")
        b.box(32, 14.3, z, 2.6, 0.88, 3.2, "#2C4251")
        for row in range(3):
            for i in range(b.rng.randint(1, 3)):
                x = 11 + row * 2.63
                y = i * 2.63 + 1.3
                color = b.rng.choice(["#BD5234", "#396C8D", "#E4AF62", "#368F87"])
                b.box(x, y, z, 2.57, 2.6, 10, color, "sheet")
                for dx in (-0.89, -0.19, 0.19, 0.89):
                    b.box(x + dx, y, z + 5.025, 0.052, 2.51, 0.05, STONE)
        b.put("truck", -10, z - 2, -90)
    for i in range(24):
        b.box(-4, 0.014, 16 - i * 3, 0.15, 0.021, 1.6, "#FBD479")
        b.box(-14, 0.018, 16 - i * 3, 2.6, 0.02, 0.11, WHITE)
    b.skyline(-117, 36, 27)


def scene(key, kit):
    if key not in VIEWS or key not in PROFILES:
        raise ValueError("unknown review location")
    b = Block(key, kit)
    b.box(0, -1.75, 0, 680, 0.12, 520, "#81818A", "ground")
    if key in ("akihabara", "kabukicho", "ginza", "makuhari", "monorail"):
        city(b)
    elif key in ("omoide", "yanaka", "asakusa", "nakano", "denenchofu"):
        lanes(b)
    else:
        {
            "danchi": court,
            "toyosu": waterfront,
            "marunouchi": station,
            "chiba": roadside,
            "harbor": port,
        }[key](b)
    return b.mesh, b.count
