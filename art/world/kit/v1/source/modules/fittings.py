"""Original facade and roof modules. SPDX-License-Identifier: GPL-3.0-only"""

from math import cos, sin, tau

from mesh import Mesh

# Wall sockets are at the center of the lower rear edge. Local +Z points out.
FITTINGS = {
    "awning_01": (2, 0.35, 0.8),
    "awning_02": (2, 0.35, 0.8),
    "balcony_01": (2.4, 1.1, 0.9),
    "balcony_02": (2.4, 1.1, 0.9),
    "stair_01": (3.6, 3, 1.2),
    "ac_01": (0.8, 0.6, 0.35),
    "tank_01": (1.5, 1.8, 1.5),
}

# Parametric pieces use fractions of the authored module box.
SHAPES = {
    "parapet_01": ((2, 0.4, 0.2), "xy", "CONCRETE"),
    "column_01": ((0.3, 3, 0.3), "xyz", "WOOD"),
    "column_02": ((0.3, 3, 0.3), "xyz", "WOOD"),
    "beam_01": ((3, 0.24, 0.3), "x", "WOOD"),
    "eave_01": ((3, 0.2, 1.2), "xz", "WOOD"),
    "truss_01": ((6, 0.8, 0.2), "x", "METAL"),
}


def pieces(name):
    if name == "truss_01":
        yield "box", [0, 0, 0], [1, 0.15, 1]
        yield "box", [0, 0.85, 0], [1, 1, 1]
        for x in (0, 0.24, 0.49, 0.74, 0.98):
            yield "box", [x, 0.15, 0.25], [round(x + 0.02, 2), 0.85, 0.75]
    else:
        yield "post8" if name == "column_02" else "box", [0, 0, 0], [1, 1, 1]


WHITE, SLATE, ALLOY, DARK = 0xFFFDF8, 0x48535E, 0xBDBFBB, 0x343C43


def fabric(m, near):
    # Alternating panels on a sloped retractable shade with a short valance.
    count = 9 if near else 5
    for i in range(count):
        left, right = -1 + 2 * i / count, -1 + 2 * (i + 1) / count
        color = WHITE if i % 2 else 0xAEABA5
        m.quad((left, 0.1, 0.8), (right, 0.1, 0.8), (right, 0.35, 0), (left, 0.35, 0), "SOLID", color)
        m.quad((left, 0, 0.8), (right, 0, 0.8), (right, 0.1, 0.8), (left, 0.1, 0.8), "SOLID", color)
    if near:
        for x in (-0.94, 0.94):
            m.beam((x, 0.03, 0.002), (x, 0.07, 0.77), 0.033, "METAL", ALLOY)


def canopy(m, near):
    m.box((0, 0.245, 0.397 if near else 0.4), (2, 0.21, 0.794 if near else 0.8), "METAL", WHITE)
    m.box((0, 0.08 if near else 0.07, 0.4), (1.97, 0.12 if near else 0.14, 0.77), "METAL", ALLOY)
    if near:
        m.box((0, 0.28, 0.797), (2, 0.04, 0.006), "SOLID", SLATE)
        for x in (-0.5, 0.5):
            m.box((x, 0.01, 0.4), (0.6, 0.02, 0.12), "SOLID", 0xFFF7D2)


def balcony(m, near, solid):
    m.box((0, 0.08, 0.45), (2.4, 0.16, 0.9), "CONCRETE", 0xE6E4DA)
    if not near:
        # A two-sided sheet keeps railing openings at a fraction of the cost.
        def strip(left, low, right, high, color):
            m.quad(
                (left, low, 0.9),
                (right, low, 0.9),
                (right, high, 0.9),
                (left, high, 0.9),
                "SOLID",
                color,
            )

        strip(-1.2, 1.03, 1.2, 1.1, SLATE)
        if solid:
            strip(-1.2, 0.16, 1.2, 1.03, 0xCDCAC3)
        else:
            for x in (-1.15, -0.38, 0.38, 1.15):
                strip(x - 0.05, 0.16, x + 0.05, 1.03, SLATE)
        for x in (-1.2, 1.2):
            m.quad((x, 0.16, 0), (x, 0.16, 0.9), (x, 1.1, 0.9), (x, 1.1, 0), "SOLID", ALLOY)
        return
    m.box((0, 1.065, 0.85), (2.4, 0.07, 0.1), "METAL", SLATE)
    if solid:
        m.box((0, 0.595, 0.825), (2.4, 0.87, 0.13), "tile", 0xDDDAD3)
        m.box((0, 0.21, 0.895), (2.37, 0.065, 0.01), "METAL", SLATE)
    else:
        count = 11
        for i in range(count):
            x = (i / (count - 1) - 0.5) * 2.32
            m.box((x, 0.595, 0.85), (0.038, 0.87, 0.06), "METAL", SLATE)
        m.box((0, 0.325, 0.85), (2.39, 0.05, 0.07), "METAL", SLATE)
    for x in (-1.15, 1.15):
        m.box((x, 0.595, 0.38), (0.1, 0.87, 0.76), "METAL", 0xA7B3BC)
        m.box((x, 1.065, 0.4), (0.1, 0.07, 0.8), "METAL", SLATE)


def stairs(m, near):
    # Rise over the full 3.6 m run. Keep handrails within the module height.
    if near:
        m.box((-1.7, 0.04, 0.6), (0.14, 0.08, 0.9), "METAL", DARK)
        for i in range(18):
            m.box((-1.7 + i * 0.2, (i + 1) / 6 - 0.045, 0.6), (0.2, 0.09, 1.2), "METAL", ALLOY)
    else:
        m.quad((-1.8, 0, 1.2), (1.8, 3, 1.2), (1.8, 3, 0), (-1.8, 0, 0), "METAL", ALLOY)
    for z in (0.12, 1.08):
        m.beam((-1.64, 0.09, z), (1.68, 2.86, z), 0.14, "METAL", SLATE)
    if near:
        m.beam((-1.68, 0.77, 1.17), (0.94, 2.96, 1.17), 0.05, "METAL", DARK)
        m.beam((0.94, 2.96, 1.17), (1.67, 2.96, 1.17), 0.05, "METAL", DARK)
        for i in range(5):
            x = -1.68 + i * 0.65
            y = (x + 1.8) / 1.2
            m.beam((x, y, 1.17), (x, y + 0.67, 1.17), 0.04, "METAL", DARK)


def condenser(m, near):
    m.box((0, 0.32, 0.1625), (0.8, 0.56, 0.325), "METAL", 0xE0DED2)
    for x in (-0.27, 0.27):
        m.box((x, 0.02, 0.175), (0.09, 0.04, 0.35), "METAL", SLATE)
    for radius, depth, color in [(0.227, 0.33, SLATE), (0.188, 0.332, DARK), (0.048, 0.334, ALLOY)]:
        count = 16 if near else 8
        center = (-0.12, 0.32, depth)
        ring = [
            (-0.12 + radius * cos(tau * i / count), 0.32 + radius * sin(tau * i / count), depth)
            for i in range(count)
        ]
        for a, b in zip(ring, ring[1:] + ring[:1]):
            m.tri(center, a, b, "SOLID", color)
    if near:
        for i in range(-6, 7):
            y = i * 0.031
            w = (0.209**2 - y**2) ** 0.5
            m.box((-0.12, y + 0.32, 0.34), (w * 2, 0.012, 0.011), "SOLID", 0x7F868A)
        m.box((0.24, 0.49, 0.327), (0.21, 0.056, 0.006), "SOLID", 0x467B91)


def tank(m, near):
    for x in (-0.53, 0.53):
        m.box((x, 0.11, 0.75), (0.13, 0.22, 1.25), "METAL", SLATE)
    m.box((0, 0.95, 0.75), (1.46, 1.46, 1.46), "METAL", 0xE2DDD1)
    m.box((0, 1.73, 0.75), (1.5, 0.1, 1.5), "METAL", ALLOY)
    m.box((0.42, 1.79, 0.4), (0.36, 0.02, 0.36), "METAL", SLATE)
    if near:
        for y in (0.36, 1.51):
            m.box((0, y, 0.75), (1.49, 0.07, 1.49), "METAL", SLATE)
        for x in (-0.56, -0.26):
            m.box((x, 0.91, 1.49), (0.025, 1.54, 0.02), "METAL", DARK)
        for i in range(7):
            m.box((-0.41, 0.21 + 0.215 * i, 1.49), (0.275, 0.027, 0.02), "METAL", DARK)


def fitting(name, lod):
    draw = {
        "awning_01": fabric,
        "awning_02": canopy,
        "balcony_01": lambda m, near: balcony(m, near, True),
        "balcony_02": lambda m, near: balcony(m, near, False),
        "stair_01": stairs,
        "ac_01": condenser,
        "tank_01": tank,
    }
    m = Mesh()
    draw[name](m, lod == "near")
    return m
