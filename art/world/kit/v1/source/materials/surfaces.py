"""Original paint recipes for the building kit. SPDX-License-Identifier: GPL-3.0-only"""

from math import cos, sin, tau
from random import Random

from tools.generate_starter_art import Canvas, grey

REPEATS = ("plaster", "tile", "siding", "brick", "slat", "clad", "ceramic", "sheet")

# Physical size in meters, shared with the module descriptors.
PANELS = {
    "window_01": (1.2, 1.2),
    "window_02": (1.2, 1.2),
    "window_03": (1.4, 2.1),
    "window_04": (1.4, 2.1),
    "door_01": (1, 2.1),
    "door_02": (1, 2.1),
    "shop_01": (2, 2.4),
    "shop_02": (2, 2.4),
    "shutter_01": (2.4, 2.4),
    "garage_01": (2.4, 2.4),
    "sign_01": (2, 0.5),
    "sign_02": (0.5, 2),
    "plaque_01": (0.4, 0.4),
    "vent_01": (0.4, 0.4),
}


def mix(a, b, t):
    def channel(i):
        return round(((a >> i) & 255) * (1 - t) + ((b >> i) & 255) * t)

    return channel(16) << 16 | channel(8) << 8 | channel(0)


def repeat(name):
    """Integer periods divide the entire image. Brick ends wrap into the next tile."""
    rng = Random(name)
    c = Canvas(grey(238), repeat=True)
    if name == "plaster":
        for _ in range(6800):
            c.rect(
                rng.randrange(256),
                rng.randrange(256),
                rng.randrange(1, 5),
                rng.randrange(1, 4),
                grey(rng.randrange(225, 250)),
            )
    elif name in ("tile", "brick"):
        tile = name == "tile"
        w = 16 if tile else 32
        for y in range(0, 256, 16):
            for x in range(0, 256, w):
                left = x if tile else x + (y // 16 % 2) * 16
                c.rect(left, y, w, 16, grey(184 if tile else 197))
                c.rect(left + 1, y + 1, w - 1, 15, grey(rng.randrange(218, 247)))
                c.rect(left + 1, y + 1, w - 1, 1, grey(251))
    elif name == "slat":
        for x in range(0, 256, 16):
            c.rect(x, 0, 16, 256, grey(rng.randrange(209, 241)))
            c.rect(x, 0, 2, 256, grey(141))
            c.rect(x + 2, 0, 1, 256, grey(245))
            for _ in range(40):
                c.rect(
                    x + rng.randrange(3, 16),
                    rng.randrange(256),
                    1,
                    rng.randrange(7, 66),
                    grey(rng.randrange(190, 240)),
                )
    elif name == "siding":
        for y in range(0, 256, 32):
            for i in range(32):
                c.rect(0, y + i, 256, 1, grey(220 + i))
            c.rect(0, y, 256, 3, grey(173))
            c.rect(0, y + 3, 256, 2, grey(202))
    elif name == "clad":
        for x in (0, 128):
            for y in range(0, 256, 64):
                c.rect(x, y, 128, 64, grey(171))
                c.rect(x + 2, y + 2, 126, 62, grey(rng.randrange(223, 241)))
                c.rect(x + 3, y + 2, 125, 1, grey(253))
    elif name == "ceramic":
        for y in range(256):
            for x in range(256):
                t = 0.42 + 0.27 * cos(tau * x / 32) + 0.19 * sin(tau * x / 16)
                c.rows[y][x] = mix(0x2F4056, 0x8899AD, t + y % 32 / 140)
            if y % 32 < 3:
                c.rect(0, y, 256, 1, 0x293848)
    elif name == "sheet":
        for x in range(0, 256, 32):
            c.rect(x, 0, 32, 256, 0xBCC7D0)
            c.rect(x, 0, 4, 256, 0xA0AABA)
            c.rect(x + 4, 0, 4, 256, 0xD6DCE5)
            c.rect(x + 8, 0, 2, 256, 0xEEF1F8)
    else:
        raise ValueError(name)
    return c


def gradient(c, top, bottom):
    for y in range(c.h):
        c.rect(0, y, c.w, 1, mix(top, bottom, y / (c.h - 1)))


def rim(c, n, color):
    c.rect(0, 0, c.w, n, color)
    c.rect(0, c.h - n, c.w, n, color)
    c.rect(0, n, n, c.h - n * 2, color)
    c.rect(c.w - n, n, n, c.h - n * 2, color)


def rail(c, x, w=9):
    c.rect(x, 0, w, c.h, 0x172738)
    c.rect(x + 2, 0, w - 3, c.h, 0x5E7182)
    c.rect(x + 2, 0, 2, c.h, 0xADBEBD)


def glaze(c, strength):
    # Broad diagonal highlights and a blue cast over the interior.
    for y, row in enumerate(c.rows):
        for x, pixel in enumerate(row):
            stripe = (x + y * 0.65) % 197
            light = 0.16 if stripe < 33 or 40 < stripe < 48 else 0
            row[x] = mix(pixel, 0xD1F1F6, strength * (1 - y / c.h) + light)


def window(c, name, rng):
    w, h = c.w, c.h
    gradient(c, 0x4F728C, 0xACCDDA)
    for x in range(-9, w, 33):
        y = rng.randrange(98, 165)
        c.rect(x, y, 34, h, 0x365570)
        c.rect(x + 12, y - 5, 16, 5, 0x365570)
        for floor in range(y + 10, h, 18):
            c.rect(x + 4, floor, 21, 5, 0x42627D)
    if name == "window_01":
        # Translucent curtains parted at the sill, with a sliding sash.
        for x in range(52):
            for y in range(h):
                t = (1 + cos(x * 0.37)) / 10 + max(0, 0.64 - x * 0.006 - y * 0.0005)
                for i in (x, w - 1 - x):
                    c.rows[y][i] = mix(c.rows[y][i], 0xE1E3D7, t)
    elif name == "window_02":
        for y in range(12, 73, 9):
            c.rect(0, y, w, 6, 0x7992A4)
            c.rect(0, y, w, 1, 0xB3CED7)
    glaze(c, 0.1)
    if name == "window_01":
        rail(c, w // 2 - 8, 14)
        c.rect(w // 2 - 3, h // 2, 7, 16, 0xC3C7C1)
        c.rect(0, h - 22, w, 9, 0x435463)
    elif name == "window_02":
        rail(c, 174)
        c.rect(174, 178, w - 174, 9, 0x25394B)
    else:
        c.rect(0, 45, w, 6, 0x25394B)
    rail(c, 2, 8)
    rail(c, w - 10, 8)
    c.rect(0, h - 13, w, 11, 0x839097)
    c.rect(0, h - 13, w, 3, 0xC5D3D5)
    c.rect(0, 2, w, 9, 0x2A3D51)
    rim(c, 3, 0x1F2C38)


def lattice(c):
    gradient(c, 0x7C573E, 0xFFC572)
    c.rect(0, 152, c.w, 104, 0x9E6841)
    for x in range(10, c.w, 13):
        c.rect(x, 0, 4, c.h, 0x43251F)
        c.rect(x, 0, 1, c.h, 0xAA7245)
    for y in (33, 67, 101, 135, 150, 232):
        c.rect(0, y, c.w, 6, 0x4D3025)
    c.rect(c.w // 2 - 5, 0, 10, c.h, 0x48281E)
    rim(c, 8, 0x432921)


def door(c, service, rng):
    w = c.w
    if service:
        gradient(c, 0x828788, 0xBEC1B8)
        c.rect(41, 52, 40, 10, 0x555F64)
        c.rect(42, 53, 38, 8, 0xE2DDD1)
        c.rect(76, 121, 28, 6, 0x424644)
        c.rect(76, 120, 28, 3, 0xD5CFC3)
        c.rect(15, 179, w - 30, 46, 0x5C6467)
        for y in range(183, 223, 6):
            c.rect(18, y, w - 36, 4, 0x9BA19B)
    else:
        window(c, "window_03", rng)
        c.rect(0, 108, w, 10, 0xA5D0CE)
        c.rect(0, 120, w, 4, 0xE0E3D6)
        c.rect(0, 225, w, 31, 0x58636A)
        c.rect(18, 85, 24, 14, 0xFAE9C2)
        c.rect(20, 87, 20, 3, 0xE58258)
        c.rect(90, 89, 7, 73, 0x263039)
        c.rect(88, 88, 5, 70, 0xDDE3DD)
    rim(c, 6, 0x313B40)


def shelves(c, rng, start, colors):
    for y in range(start, 230, 31):
        x = 6
        while x < c.w - 9:
            w, h = rng.randrange(7, 16), rng.randrange(14, 24)
            c.rect(x, y - h, w - 2, h, rng.choice(colors))
            c.rect(x + 1, y - h + 4, w - 4, 4, 0xD5CAB6)
            x += w
        c.rect(0, y, c.w, 5, 0xC3C8B0)
        c.rect(0, y + 5, c.w, 2, 0x483D37)
        for i in range(12, c.w, 20):
            c.rect(i, y, 9, 4, 0xFFE9AC)


def convenience(c, rng):
    # Shelves extend the full width. Only the separate door panel gets a handle.
    gradient(c, 0x5B6A74, 0x162A33)
    for i in (24, 80, 136):
        c.poly(0xFFF8D5, (i, 13), (i + 46, 13), (i + 36, 21), (i + 3, 21))
        c.rect(i + 17, 42, 25, 4, 0xFFEFB6)
    c.rect(0, 60, c.w, 26, 0x8EA78F)
    c.rect(0, 81, c.w, 5, 0xE6CE82)
    shelves(c, rng, 125, (0xBE6255, 0xDBB96B, 0x578783, 0x8FACC5, 0xADC7AE, 0xDC9F76))
    for x, color in ((15, 0x237972), (60, 0xDE8250)):
        c.rect(x, 61, 39, 59, 0xF9E6BD)
        c.rect(x + 2, 63, 35, 48, color)
        c.disc(x + 19, 83, 11, 0xFED474)
        c.rect(x + 6, 102, 25, 4, 0xFFF8D9)
    glaze(c, 0.17)
    c.rect(0, 234, c.w, 22, 0x425A63)
    rail(c, 113, 7)
    rim(c, 7, 0x283841)


def timber_shop(c, rng):
    gradient(c, 0x342B2A, 0xBB6E38)
    for y in (38, 115):
        c.rect(0, y, c.w, 5, 0x583426)
    shelves(c, rng, 148, (0x885638, 0xBD8050, 0x6D775D, 0xAD5843))
    for x in (43, 164):
        c.rect(x, 0, 3, 92, 0x453028)
        c.rect(x - 11, 50, 23, 43, 0x302F2D)
        c.disc(x, 71, 17, 0xFAA050)
        for y in range(59, 87, 4):
            c.rect(x - 12, y, 25, 1, 0xDF7538)
        c.disc(x, 68, 8, 0xFFE592)
    for x in range(10, c.w, 14):
        c.rect(x, 218, 3, 38, 0x43251F)
    for x in (9, 95, 104, 198):
        c.rect(x, 0, 6, 256, 0x44281F)
    c.rect(0, 215, c.w, 9, 0x4C271C)
    rim(c, 8, 0x39221A)


def shutter(c, garage):
    gradient(c, 0x828A8E, 0xC6C7BD)
    for y in range(5, c.h, 61 if garage else 11):
        c.rect(0, y, c.w, 2, 0x697376)
        c.rect(0, y + 2, c.w, 2, 0xDBDBD2)
    if garage:
        for x in (17, 94, 171):
            c.rect(x, 78, 67, 34, 0xE7E2CC)
            c.rect(x + 4, 82, 59, 26, 0x364D5A)
            c.rect(x + 6, 84, 55, 12, 0x658190)
    c.rect(103, 221, 50, 7, 0x3E494E)
    c.rect(105, 219, 45, 4, 0xEBE9DE)
    rim(c, 8, 0x48565D)


def sign(c, vertical):
    # An original sunrise symbol. The tenant supplies the tint.
    c.disc(33, 32, 22, 0xFFFFFF)
    c.poly(0x373944, (10, 43), (37, 23), (53, 49), (10, 49))
    c.poly(0xFEFAF4, (19, 49), (34, 38), (44, 49))
    if vertical:
        for y in (68, 115, 162):
            c.rect(16, y, 31, 31, 0xF5F2E8)
            c.rect(21, y + 6, 21, 19, 0x25292C)
        c.poly(0xFFFFFF, (16, 211), (32, 226), (48, 211), (48, 223), (32, 238), (16, 223))
    else:
        c.text(71, 15, "ASA", 5, 0xFFFFFF)
        c.rect(165, 14, 76, 2, 0xF8F8EC)
        c.text(166, 25, "MART", 3, 0xF9F9E8)
    rim(c, 4, 0xE7E7D8)


def grille(c, plaque):
    if plaque:
        for n in range(4):
            y = n * 60 + 15
            c.rect(12, y, 232, 48, 0xE9E5DA)
            c.text(21, y + 10, "ABCD"[n], 4, 0x31313B)
            c.rect(62, y + 8, 120 + n * 9, 12, 0x585963)
            c.rect(62, y + 26, 78 + n * 12, 6, 0x88929C)
    else:
        for y in range(14, 240, 23):
            c.rect(16, y, 224, 14, 0x96A5A7)
            c.rect(16, y + 11, 224, 4, 0xCDD7D5)
    rim(c, 7, 0x8C9290)


def panel(name):
    w, h = PANELS[name]
    c = Canvas(
        0x798685 if name.startswith("sign_") else 0x333944,
        round(256 * w / max(w, h)),
        round(256 * h / max(w, h)),
    )
    rng = Random(name)
    if name == "window_04":
        lattice(c)
    elif name.startswith("window_"):
        window(c, name, rng)
    elif name.startswith("door_"):
        door(c, name == "door_02", rng)
    elif name == "shop_01":
        convenience(c, rng)
    elif name == "shop_02":
        timber_shop(c, rng)
    elif name.startswith("sign_"):
        sign(c, name == "sign_02")
    elif name in ("shutter_01", "garage_01"):
        shutter(c, name == "garage_01")
    else:
        grille(c, name == "plaque_01")
    return c
