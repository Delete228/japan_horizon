"""Original low-poly skyline studies. SPDX-License-Identifier: GPL-3.0-only

Reference heights and landmark cues come from BUILDING_KIT_PLAN.md.
Footprints, intermediate profiles and details are artistic estimates.
All dimensions are in meters in a local frame, with +Z toward the street.
"""

from math import cos, pi, sin, tau

from mesh import Mesh

WHITE = 0xF4EFE1
SILVER = 0xDDE4E6
STEEL = 0x8999A6
DARK = 0x2C3743
BLUE = 0x426683
GLASS = 0x7198AC
ORANGE = 0xFC5B32
RED = 0xC43421
GOLD = 0xE9B257
SLATE = 0x495760
BRICK = 0xB75846
STONE = 0xF1DFC5
INK = 0x141A20


def lathe(m, x, z, sides, profile):
    """Connect horizontal rings. Each color applies up to the next ring."""
    last = []
    previous = None
    for y, radius, color in profile:
        ring = [
            (x + radius * sin(tau * i / sides), y, z + radius * cos(tau * i / sides))
            for i in range(sides)
        ]
        for i in range(sides):
            if last:
                m.quad(last[i - 1], last[i], ring[i], ring[i - 1], "SOLID", previous)
            else:
                m.tri((x, y, z), ring[i], ring[i - 1], "SOLID", color)
        last, previous = ring, color
    for i in range(sides):
        m.tri((x, y, z), last[i - 1], last[i], "SOLID", previous)


def skytree(m, level):
    # Ease from a triangular base to a circular crown. Subdivide the same three
    # perimeter spans differently at each level of detail.
    n = (12, 9, 6)[level]
    z = -44
    vertices = [(sin(i * tau / 3), cos(i * tau / 3)) for i in range(3)]

    def node(i, y):
        angle = tau * i / n
        side, step = divmod(i * 3, n)
        a, b = vertices[side % 3], vertices[(side + 1) % 3]
        t = min(1, y / 290)
        radius = 39 - 0.065 * y
        dx, dz = [
            radius * ((p + (q - p) * step / n) * (1 - t) + v * t)
            for p, q, v in zip(a, b, (sin(angle), cos(angle)))
        ]
        return dx, y, z + dz

    bands = (26, 15, 8)[level]
    for j in range(bands):
        lo, hi = 8 + 478 * j / bands, 8 + 478 * (j + 1) / bands
        for i in range(n):
            a, b = node(i, lo), node(i + 1, lo)
            c, d = node(i, hi), node(i + 1, hi)
            m.beam(a, c, (1.25, 1.7, 2.65)[level], "SOLID", SILVER)
            m.beam(a, b, (0.62, 1.1, 1.75)[level], "SOLID", STEEL)
            p, q = (a, d) if not j % 2 else (b, c)
            m.beam(p, q, (0.87, 1.25, 1.75)[level], "SOLID", WHITE)
            if level == 0 and j < 4:
                m.beam(*((b, c) if p == a else (a, d)), 0.75, "SOLID", WHITE)
    lathe(m, 0, z, n, [(0, 10, STEEL), (300, 7, SILVER), (486, 6, WHITE)])
    # Tembo Deck and Galleria. Keep the upper rim broader than the lower rim.
    lathe(
        m,
        0,
        z,
        n * 2,
        [
            (313, 16, WHITE),
            (326, 23, BLUE),
            (331, 25, SILVER),
            (336, 27, BLUE),
            (342, 29, WHITE),
            (344, 30, GLASS),
            (350, 32, SILVER),
            (353, 32, WHITE),
            (356, 19, DARK),
        ],
    )
    lathe(
        m,
        0,
        z,
        n * 2,
        [
            (431, 10, WHITE),
            (441, 18, BLUE),
            (445, 20, GLASS),
            (450, 21, WHITE),
            (453, 21, WHITE),
            (455, 12, SILVER),
        ],
    )
    if level < 2:
        for i in range(n * 2):
            a = pi * i / n
            m.beam(
                (29 * sin(a), 342, z + 29 * cos(a)),
                (32 * sin(a), 350, z + 32 * cos(a)),
                0.6,
                "SOLID",
                WHITE,
            )

        def ramp(k):
            a = k * tau / 24
            return (20.9 * sin(a), 444 + k / 4, z + 20.9 * cos(a))

        for j in range(24):
            m.beam(ramp(j), ramp(j + 1), 1.15, "SOLID", WHITE)
    lathe(
        m,
        0,
        z,
        n,
        [
            (483, 9, WHITE),
            (489, 9, DARK),
            (491, 7.9, WHITE),
            (500, 7.4, STEEL),
            (510, 5.5, SILVER),
            (551, 4.7, WHITE),
            (580, 4.2, STEEL),
            (584, 3.7, WHITE),
            (620, 3.1, SILVER),
            (629, 1.4, ORANGE),
            (634, 0.8, SILVER),
        ],
    )
    m.box((0, 4, z), (84, 8, 84), "CONCRETE", SILVER)
    m.box((0, 4.5, -1), (23, 7, 2), "GLASS", GLASS)
    if level == 0:
        for x in range(-39, 40, 3):
            if abs(x) > 12:
                m.box((x, 4, -1.8), (2.5, 5, 0.6), "GLASS", BLUE)


def tower(m, level):
    z = -49
    # Each leg curves inwards toward the narrow upper mast.
    profile = [
        (4, 44),
        (27, 33),
        (48, 25),
        (72, 18),
        (102, 13),
        (140, 10),
        (180, 8.2),
        (219, 6),
        (251, 4.8),
    ]
    if level == 0:
        dense = []
        for (y, r), (yy, rr) in zip(profile, profile[1:]):
            dense.extend([(y, r), ((y + yy) / 2, (r + rr) / 2)])
        profile = dense + [profile[-1]]
    elif level == 2:
        profile = [profile[i] for i in (0, 2, 4, 5, 7, 8)]

    def point(k, u, y, radius):
        dx, dz = ((u, 1), (1, -u), (-u, -1), (-1, u))[k]
        return (dx * radius, y, z + dz * radius)

    for k in range(4):
        x, _, zz = point(k, -1, 0, 44)
        m.box((x, 2, zz), (9, 4, 9), "CONCRETE", WHITE)
        for side in (-1, 1):
            xx, _, dz = point(k, side * 0.69, 0, 44)
            m.box((xx, 2, dz), (5, 4, 5), "CONCRETE", WHITE)
        for (y, r), (yy, rr) in zip(profile, profile[1:]):
            a, b = point(k, -1, y, r), point(k, 1, y, r)
            c, d = point(k, -1, yy, rr), point(k, 1, yy, rr)
            color = WHITE if 48 <= y < 72 or 140 <= y < 180 or y >= 219 else ORANGE
            width = max(1.4, r * 0.128) * (1 + 0.26 * level)
            m.beam(a, c, width, "SOLID", color)
            if y < 48:
                for sign in (-1, 1):
                    e, f = point(k, 0.69 * sign, y, r), point(k, 0.69 * sign, yy, rr)
                    m.beam(e, f, width * 0.43, "SOLID", color)
                    m.beam(e, c if sign < 0 else d, width * 0.24, "SOLID", color)
                    m.beam(a if sign < 0 else b, f, width * 0.26, "SOLID", color)
                if yy == 48:
                    m.beam(c, d, width * 0.58, "SOLID", color)
            else:
                m.beam(c, d, width * 0.58, "SOLID", color)
                m.beam(a, d, width * 0.47, "SOLID", color)
                m.beam(b, c, width * 0.47, "SOLID", color)
        # Bowed cross members form the arch between the four feet.
        count = (12, 8, 4)[level]

        def arch(j):
            u = 2 * j / count - 1
            return point(k, u, 42 - 32 * u**2, 27 + 14 * u**2)

        for i in range(count):
            m.beam(arch(i), arch(i + 1), 1.9, "SOLID", ORANGE)
        m.beam(arch(count // 2), point(k, 0, 48, 25), 1.9, "SOLID", ORANGE)
    m.box((0, 6, z), (55, 12, 55), "CONCRETE", WHITE)
    m.box((0, 7, -21.4), (48, 8, 0.4), "GLASS", BLUE)
    m.box((0, 76, z), (7, 128, 7), "SOLID", RED)
    # Main Deck and Top Deck.
    for y, h, w, color in [
        (138, 4, 36, ORANGE),
        (142, 4, 40, WHITE),
        (146, 4, 40, BLUE),
        (149, 2, 40, WHITE),
        (152, 4, 40, GLASS),
        (156, 4, 41, WHITE),
    ]:
        m.box((0, y, z), (w, h, w), "SOLID", color)
    if level == 0:
        for i in range(-19, 20, 2):
            for s in (-1, 1):
                m.box((i, 149, z + 20 * s), (0.31, 10, 0.35), "SOLID", WHITE)
                m.box((20 * s, 149, z + i), (0.35, 10, 0.31), "SOLID", WHITE)
    lathe(
        m,
        0,
        z,
        (16, 12, 8)[level],
        [
            (238, 6, ORANGE),
            (244, 10, WHITE),
            (246, 10, BLUE),
            (251, 10, WHITE),
            (253, 10, WHITE),
            (255, 6, ORANGE),
        ],
    )
    for i in range(7):
        y, r = 255 + i * 11, 3.6 - 0.43 * i
        high = y + (12 if i == 6 else 11)
        m.box((0, (y + high) / 2, z), (2 * r, high - y, 2 * r), "SOLID", ORANGE if i % 2 == 0 else WHITE)


def harbor(m, level):
    n = (16, 10, 6)[level]
    m.box((0, 4, -15.1), (30, 8, 29.8), "CONCRETE", WHITE)
    m.box((0, 3, -0.2), (12, 6, 0.4), "GLASS", BLUE)
    lathe(
        m,
        0,
        -15,
        n,
        [
            (8, 9, WHITE),
            (84, 5, WHITE),
            (128, 6, ORANGE),
            (135, 13, BLUE),
            (150, 15, WHITE),
            (155, 15, WHITE),
            (160, 8, BLUE),
            (171, 8, ORANGE),
            (180, 3, WHITE),
        ],
    )
    if level < 2:
        for i in range(n):
            x, z = sin(tau * i / n), cos(tau * i / n)
            m.beam((13 * x, 135, -15 + 13 * z), (14.65 * x, 150, -15 + 14.65 * z), 0.56, "SOLID", WHITE)


def lantern(m, level):
    z = -3.5
    n = (28, 20, 12)[level]
    # A 3.9 m lantern above an open passage. Retain a broad, nearly straight
    # center for the two hand-drawn characters 雷門 on the front.
    lathe(
        m,
        0,
        z,
        n,
        [
            (2.68, 0.85, INK),
            (2.78, 1.03, GOLD),
            (2.96, 1.08, INK),
            (3.11, 1.16, RED),
            (3.32, 1.48, RED),
            (3.64, 1.65, 0xEB3923),
            (5.65, 1.65, RED),
            (5.97, 1.48, RED),
            (6.15, 1.16, INK),
            (6.36, 1.08, GOLD),
            (6.45, 1, INK),
            (6.58, 0.94, INK),
        ],
    )
    if level == 2:
        return
    # Grid of strokes in reading order. Curved decal strips follow the lantern.
    glyphs = [
        [
            (1, 0, 9, 0),
            (5, 0, 5, 4),
            (0, 1.4, 10, 1.4),
            (0, 1.4, 0, 3.2),
            (10, 1.4, 10, 3.2),
            (1.4, 2.6, 3.6, 2.6),
            (1.4, 3.8, 3.6, 3.8),
            (6.4, 2.6, 8.6, 2.6),
            (6.4, 3.8, 8.6, 3.8),
            (1.4, 5.2, 8.6, 5.2),
            (1.4, 5.2, 1.4, 10),
            (8.6, 5.2, 8.6, 10),
            (5, 5.2, 5, 9.8),
            (1.4, 7.5, 8.6, 7.5),
            (1.4, 9.8, 8.6, 9.8),
        ],
        [
            (0.5, 0, 0.5, 10),
            (9.5, 0, 9.5, 10),
            (7.5, 10, 9.5, 10),
            (0.5, 0, 4, 0),
            (0.5, 2.2, 4, 2.2),
            (0.5, 4.4, 4, 4.4),
            (4, 0, 4, 4.4),
            (6, 0, 9.5, 0),
            (6, 2.2, 9.5, 2.2),
            (6, 4.4, 9.5, 4.4),
            (6, 0, 6, 4.4),
        ],
    ]
    for j, strokes in enumerate(glyphs):

        def pt(u, v):
            angle = (u - 5) * 0.076
            return 1.664 * sin(angle), 5.72 - j * 1.19 - v * 0.102, z + 1.664 * cos(angle)

        for x0, y0, x1, y1 in strokes:
            for i in range(4):
                left = x0 - 0.38 + i * (x1 - x0 + 0.76) / 4
                right = left + (x1 - x0 + 0.76) / 4
                m.quad(
                    pt(left, y1 + 0.42),
                    pt(right, y1 + 0.42),
                    pt(right, y0 - 0.42),
                    pt(left, y0 - 0.42),
                    "SOLID",
                    INK,
                )


def gate(m, level):
    n = (12, 8, 6)[level]
    for side in (-1, 1):
        x = side * 4
        m.box((x, 0.16, -3.5), (3.4, 0.32, 5.2), "CONCRETE", WHITE)
        m.box((x, 2.81, -3.5), (2.8, 4.98, 2.9), "WOOD", 0x6B352A)
        for xx in (side * 2.62, side * 5.28):
            for z in (-1.25, -5.75):
                lathe(
                    m,
                    xx,
                    z,
                    n,
                    [
                        (0.32, 0.36, INK),
                        (0.51, 0.36, GOLD),
                        (0.6, 0.32, RED),
                        (5.19, 0.32, GOLD),
                        (5.28, 0.36, RED),
                        (6.6, 0.36, RED),
                    ],
                )
        for face in (-1, 1):
            z = -3.5 + face * 1.9
            m.box((x, 0.86, z), (2.61, 1.08, 0.19), "WOOD", RED)
            m.box((x, 1.45, z), (2.62, 0.1, 0.24), "SOLID", GOLD)
            m.box((x, 2.93, z - 0.23 * face), (2.4, 2.8, 0.15), "SOLID", DARK)
            if level < 2:
                for i in range(-5, 6):
                    m.box((x + i * 0.226, 2.98, z), (0.043, 2.96, 0.06), "SOLID", 0xA54829)
                m.box((x, 3.01, z), (2.56, 0.062, 0.085), "SOLID", GOLD)
            m.box((x, 4.92, z), (2.72, 0.84, 0.26), "WOOD", WHITE)
    for y, h, width, color in (
        (5.54, 0.48, 11.28, RED),
        (6.11, 0.66, 11.14, WHITE),
        (6.68, 0.48, 11.32, RED),
        (7.35, 0.86, 10.76, WHITE),
        (7.94, 0.32, 11.34, RED),
    ):
        if y < 6.4:
            for side in (-1, 1):
                m.box((side * (width + 4.6) / 4, y, -3.5), (width / 2 - 2.3, h, 5.26), "SOLID", color)
        else:
            m.box((0, y, -3.5), (width, h, 5.26), "SOLID", color)
    for x in (-5.24, -2.62, 2.62, 5.24):
        m.box((x, 6.68, -3.5), (0.52, 2.76, 5.6), "SOLID", RED)
        m.box((x, 7.69, -3.5), (0.88, 0.25, 5.95), "SOLID", WHITE)
        if level < 2:
            m.box((x, 7.68, -3.5), (0.5, 0.19, 6.17), "SOLID", GOLD)
    # A hanging plaque masks the crossbeam only above the lantern.
    m.box((0, 7.22, -0.66), (2.09, 1.16, 0.44), "SOLID", GOLD)
    m.box((0, 7.22, -0.41), (1.95, 1.02, 0.09), "SOLID", DARK)
    for x in (-0.5, 0, 0.5):
        m.box((x, 7.22, -0.34), (0.23, 0.47, 0.06), "SOLID", GOLD)
    # Curved eaves with tiled gable ends, ridge caps and projecting rafter tails.
    columns = (22, 10, 4)[level]
    for side in (-1, 1):

        def eave(i, t):
            s = 2 * i / columns - 1
            rise = 0.64 * s**4
            return (5.65 * s, 8.02 + rise + t * (3 - rise), -3.5 + side * 3.47 * (1 - t))

        for i in range(columns):
            a, b, c, d = eave(i, 0), eave(i + 1, 0), eave(i + 1, 1), eave(i, 1)
            # Keep the same tile pitch in all three roof meshes.
            u, v = (a[0] + 5.65) / 2, (b[0] + 5.65) / 2
            m.quad(a, b, c, d, "ceramic", SILVER, ((u, 2.2), (v, 2.2), (v, 0), (u, 0)))
            if level == 0:
                m.beam(a, d, 0.083, "SOLID", 0x68768A)
            low = [(p[0], p[1] - 0.25, p[2]) for p in (a, b)]
            m.quad(*low, b, a, "SOLID", DARK)
            m.quad(*low, c, d, "SOLID", 0x763025)
        x = side * 5.6
        m.tri((x, 7.98, -0.87), (x, 7.98, -6.13), (x, 10.84, -3.5), "SOLID", WHITE)
        for face in (-1, 1):
            m.beam((x, 8.28, -3.5 + face * 3.13), (x, 10.85, -3.5), 0.19, "SOLID", RED)
        m.box((side * 5.31, 11.39, -3.5), (0.57, 0.62, 0.73), "SOLID", DARK)
    m.box((0, 11.16, -3.5), (11.38, 0.43, 0.54), "SOLID", SLATE)
    lantern(m, level)


def station(m, level):
    # The broad central bay and two domed halls interrupt a repeating brick wing.
    for side in (-1, 1):
        for x, width, front in [(62, 88, -10), (145.75, 43.5, -11)]:
            x *= side
            depth = 32 + front
            center = (front - 32) / 2
            m.box((x, 8.5, center), (width, 17, depth), "brick", BRICK)
            for y in (0.6, 6, 11.5, 16.9):
                m.box((x, y, center), (width, 0.5, depth + 0.66), "SOLID", STONE)
            m.box((x, 18.8, center), (width, 3.3, depth - 1), "ROOF", SLATE)
            if level == 2:
                for y in (3.3, 8.7, 14.2):
                    m.box((x, y, front), (width - 2, 2.6, 0.19), "SOLID", DARK)
                continue
            bays = round(width / 5.3)
            for i in range(bays):
                xx = x + width * ((i + 0.5) / bays - 0.5)
                for y in (3.1, 8.8, 14.2):
                    m.box((xx, y, front), (2.68, 3.84, 0.35), "SOLID", STONE)
                    m.box((xx, y, front + 0.19), (2.12, 3.26, 0.06), "SOLID", BLUE)
                    if level == 0:
                        m.box((xx, y, front + 0.23), (0.1, 3.26, 0.05), "SOLID", STONE)
                        m.box((xx, y + 0.67, front + 0.24), (2.15, 0.12, 0.05), "SOLID", STONE)
                        m.box((xx, y, -32), (2.08, 3.24, 0.15), "SOLID", BLUE)
                if i % 3 == 1:
                    m.box((xx, 18.88, front + 0.1), (3.3, 2.8, 1.82), "SOLID", SLATE)
                    m.box((xx, 18.88, front + 1.05), (2.01, 2.34, 0.14), "SOLID", STONE)
                    m.box((xx, 18.88, front + 1.13), (1.66, 1.99, 0.05), "SOLID", DARK)
        x = side * 115
        # North and South Domes. Octagonal drums frame a broad entrance.
        lathe(
            m,
            x,
            -17,
            8,
            [
                (0, 16, BRICK),
                (5.8, 16, STONE),
                (6.2, 16, BRICK),
                (11.3, 16, STONE),
                (11.8, 16, BRICK),
                (17.7, 16, STONE),
                (18.4, 16.5, SLATE),
                (19.4, 16, SLATE),
                (22, 14, SLATE),
                (26.7, 12, SLATE),
                (29.6, 8, SLATE),
                (30.5, 4, STONE),
                (33.4, 3.5, SLATE),
                (35, 0.77, DARK),
            ],
        )
        m.box((x, 4.63, -3), (16, 9.26, 5.7), "brick", BRICK)
        m.box((x, 8.96, -2.98), (17.5, 0.64, 5.88), "SOLID", STONE)
        for j in (-1, 0, 1):
            m.box((x + 4.6 * j, 3.5, -0.22), (3.72, 7, 0.44), "SOLID", DARK)
        if level < 2:
            for j in range(8):
                angle = (j + 0.5) * pi / 4
                dx, dz = sin(angle), cos(angle)
                panel = Mesh()
                for column in range(-1, 2):
                    panel.box((column * 3.75, 13.6, 0), (2.78, 5.06, 0.35), "SOLID", STONE)
                    panel.box((column * 3.75, 13.6, 0.19), (2.34, 4.55, 0.07), "SOLID", BLUE)
                m.add(panel, (x + dx * 14.8, 0, -17 + dz * 14.8), (dz, 0, -dx))
                m.beam(
                    (x + dx * 14.68, 19, -17 + dz * 14.68),
                    (x + dx * 10.9, 26.7, -17 + dz * 10.9),
                    0.32,
                    "SOLID",
                    STEEL,
                )
                m.beam(
                    (x + dx * 10.9, 26.7, -17 + dz * 10.9),
                    (x + dx * 3.67, 30.55, -17 + dz * 3.67),
                    0.32,
                    "SOLID",
                    STEEL,
                )
    # Projecting central entrance with a pediment and a pale stone portico.
    m.box((0, 9.2, -18), (36, 18.4, 29.5), "brick", BRICK)
    m.box((0, 17.8, -17.75), (36.3, 1.2, 31), "SOLID", STONE)
    m.box((0, 10.5, -3.49), (33.43, 0.73, 6.98), "SOLID", STONE)
    for i in range(-2, 3):
        m.box((i * 6.1, 4.74, -3.1), (4.63, 9.48, 0.4), "SOLID", DARK)
        m.box((i * 6.1, 14, -3.14), (3.1, 4.8, 0.4), "SOLID", BLUE)
    for i in range(6):
        m.box(((i - 2.5) * 6.1, 5.1, -0.76), (1.1, 10.2, 1.45), "SOLID", STONE)
    for z in (-2.7, -32.5):
        m.tri(
            (-18, 18.4, z),
            (18, 18.4, z),
            (0, 27.75, z),
            "brick",
            BRICK,
            ((0, 4.675), (18, 4.675), (9, 0)),
        )
    for side in (-1, 1):
        x = 18.4 * side
        m.quad(
            (x, 18.4, -2.27),
            (x, 18.4, -33),
            (0, 27.8, -33),
            (0, 27.8, -2.27),
            "ROOF",
            SLATE,
            ((0, 10.33), (15.365, 10.33), (15.365, 0), (0, 0)),
        )
        m.beam((x, 18.4, -2.27), (0, 27.8, -2.27), 0.56, "SOLID", STONE)
    if level < 2:
        for i in range(16):
            a, b = tau * i / 16, tau * (i + 1) / 16
            m.tri(
                (0, 22, -2.45),
                (1.95 * cos(a), 22 + 1.95 * sin(a), -2.45),
                (1.95 * cos(b), 22 + 1.95 * sin(b), -2.45),
                "SOLID",
                WHITE,
            )
        m.beam((0, 22, -2.33), (1, 22.77, -2.33), 0.24, "SOLID", DARK)
        m.beam((0, 22, -2.33), (-0.67, 22.52, -2.33), 0.19, "SOLID", DARK)


# Envelope values are synthetic. Structural heights exclude the two antenna masts.
LANDMARKS = {
    "tokyo_skytree": (skytree, 84, 86, 489, [[0, 0, 0]]),
    "tokyo_tower": (tower, 98, 98, 255, [[0, 0, -21.2]]),
    "kaminarimon": (gate, 11.4, 7, 11.7, [[0, 0, 0]]),
    "tokyo_station_marunouchi": (station, 335, 34, 35, [[-115, 0, 0], [0, 0, 0], [115, 0, 0]]),
    "harbor_observatory": (harbor, 30, 30, 180, [[0, 0, 0]]),
}


def landmark(name, lod):
    m = Mesh()
    draw = LANDMARKS[name][0]
    draw(m, ("near", "mid", "far").index(lod))
    return m


def model_parts(name):
    _, width, depth, height, _ = LANDMARKS[name]
    half = width / 2
    is_gate = name == "kaminarimon"
    parts = [("left", -half, -2.3), ("right", 2.3, half)] if is_gate else [("main", -half, half)]
    for key, left, right in parts:
        yield dict(
            id=key,
            outer_m=[[left, 0], [right, 0], [right, depth], [left, depth]],
            holes_m=[],
            base_m=0,
            height_m=height,
            roof="gable" if is_gate else "flat",
        )
