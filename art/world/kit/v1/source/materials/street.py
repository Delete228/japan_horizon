"""Original shop lettering, graphic posters and lit glazing. SPDX-License-Identifier: GPL-3.0-only"""

import itertools
from math import cos, sin, tau

from tools.generate_starter_art import Canvas

from .surfaces import gradient, mix, panel, rim

# Brush paths, drawn on a 10 x 10 grid. Each pair of digits is one point.
STROKES = {
    "楽": "4022 3272753532 1122 1423 8172 8374 0696 5559 462809 667899",
    "空": "5051 13118183 322514 626484 2666 5659 1999",
    "カ": "13837869 41453719",
    "ラ": "2171 13837439",
    "オ": "1393 616958 622718",
    "ケ": "213314 2393 63654829",
    "ア": "11828465 43462719",
    "キ": "1372 1675 3159",
    "バ": "322618 627488 6162 8081",
    "メ": "71644629 2378",
    "ソ": "1224 81846629",
    "フ": "128274553719",
    "ト": "2129 2476",
    "ミ": "2172 2475 1779",
    "ナ": "1393 515528",
    "レ": "212986",
    "ロ": "1181881811",
    "日": "2171782821 2474",
    "月": "212608 21818979 2484 2686",
    "山": "5158 13198883",
    "三": "1181 2474 0898",
    "八": "312608 617689",
    "本": "1393 5059 433518 536588 2777",
    "屋": "218183232608 2585 453768 6777 2888 5659 1999",
    "小": "505939 2317 7387",
    "川": "111609 4147 8189",
    "串": "1282841412 1585871715 5059",
    "町": "1141471711 1444 2127 6191 717969",
    "光": "5054 1133 8163 0494 343619 64688897",
    "星": "2181842421 2282 2617 2686 5559 3787 1999",
    "音": "5051 1181 2334 7364 0494 2585892925 2787",
    "夜": "5051 0191 332516 2429 6346 54847549 5689 6565",
    "東": "0191 5059 1282861612 1484 5609 5699",
    "京": "5051 0191 1383851513 555949 2718 7788",
}

# Horizontal and vertical reading orders share the same shop identity.
SHOPS = [
    ("カメラ", "AKIBA", 0xE6303D, 0xFFFCDF, 0xFFD52B),
    ("ソフト", "ORBIT", 0x1546BD, 0xFFFCF6, 0x42E5FF),
    ("アキバ", "VOLT", 0xF7C820, 0x182345, 0xE12C38),
    ("カラオケ", "STAR", 0xCB236C, 0xFFFCDE, 0xFFCA40),
    ("月光", "LUNA", 0x0E7989, 0xFFF5CA, 0x77E6CD),
    ("ミナト", "MART", 0x158878, 0xFFFFFF, 0xFF9734),
    ("串八", "KUSHI", 0xBD3324, 0xFFF0C5, 0x301F23),
    ("山本屋", "S O B A", 0xFFF1C2, 0x32252B, 0xCE3925),
    ("三日月", "SAKE", 0x202832, 0xFFEBC5, 0xBE4637),
    ("小川", "O G A W A", 0x7A3225, 0xFFF3CB, 0xE9A848),
    ("星", "A S T R E", 0x181B20, 0xFFE7AE, 0xCDAC73),
    ("光", "L U C E", 0xFFEDCA, 0x261E27, 0xAF8252),
    ("音楽", "ECHO", 0x53239E, 0xFFF8BB, 0xFF5691),
    ("レトロ", "PLAY", 0xFC7538, 0x28203F, 0xFFF667),
    ("星空", "NOVA", 0x152D51, 0x9BF9FF, 0xFF7DD7),
    ("東京", "TOKYO", 0xF1EBD7, 0xB5242C, 0x294472),
]


def glyph(c, x, y, letter, size, ink, radius):
    for path in STROKES[letter].split():
        points = [(int(a), int(b)) for a, b in zip(*[iter(path)] * 2)]
        for (a, b), (u, v) in itertools.pairwise(points):
            for n in range(size + 1):
                c.disc(
                    x + (a * size + (u - a) * n) // 10, y + (b * size + (v - b) * n) // 10, radius, ink
                )


def label(i, vertical):
    name, roman, base, ink, accent = SHOPS[i]
    c = Canvas(base, 64, 256) if vertical else Canvas(base, 256, 64)
    rim(c, 2, accent)
    if vertical:
        if i < 6:
            c.disc(32, 30, 21, accent)
            c.text(22, 16, roman[0], 4, base)
        stride = min(60, 196 // len(name))
        y = (256 - len(name) * stride + (52 if i < 6 else 0)) // 2
        for j, letter in enumerate(name):
            glyph(c, 9, y + j * stride + 3, letter, 46, ink, 2 if i >= 6 else 3)
        c.rect(10, 245, 44, 5, accent)
    else:
        stride = min(50, 158 // len(name))
        for j, letter in enumerate(name):
            glyph(c, 11 + j * stride, 32 - (stride - 6) // 2, letter, stride - 6, ink, 2)
        step = min(4, (235 - len(name) * stride) // (len(roman) * 6))
        x = 249 - (len(roman) * 6 - 1) * step
        c.rect(x - 5, 6, 254 - x, 4, accent)
        c.rect(x - 5, 54, 254 - x, 4, accent)
        c.text(x, 32 - 7 * step // 2, roman, step, ink)
    return c


def poster(i):
    jp, title, base, ink, accent = SHOPS[[0, 1, 4, 3, 2, 5, 10, 11][i]]
    c = Canvas(base, 192, 256)
    gradient(c, base, mix(base, 0x121639, 0.65))
    for n in range(16 if i < 6 else 0):
        angle = tau * n / 16
        rays = [(96 + round(cos(a) * 260), 119 + round(sin(a) * 260)) for a in (angle, angle + 0.16)]
        c.poly(mix(base, accent, 0.25), (96, 119), *rays)
    c.disc(96, 118, 70, accent)
    if i >= 6:
        c.disc(96, 118, 67, base)
        c.disc(96, 118, 59, accent)
    if i == 0:
        c.rect(37, 82, 118, 78, 0x151E32)
        c.rect(54, 69, 48, 18, 0x151E32)
        c.rect(123, 90, 22, 13, ink)
        for r, color in [(40, ink), (34, 0x203C57), (27, 0x498D9C), (22, 0x202046)]:
            c.disc(87, 122, r, color)
        c.disc(77, 110, 8, 0xFFFFFF)
    elif i == 1:
        # Portable console with an inset screen and a four-way pad.
        c.rect(26, 82, 140, 79, ink)
        c.rect(53, 87, 86, 69, 0x202446)
        c.rect(58, 92, 76, 59, base)
        c.poly(accent, (58, 143), (83, 110), (105, 132), (117, 122), (134, 141), (134, 151), (58, 151))
        c.disc(111, 106, 9, 0xFFCC53)
        c.rect(30, 118, 19, 7, base)
        c.rect(36, 112, 7, 19, base)
        c.disc(149, 125, 5, 0xD63845)
        c.disc(158, 115, 5, 0x292F47)
    elif i == 3:
        # A microphone over diagonal sound waves.
        for x in range(30, 166, 9):
            h = round(20 + 14 * sin(x * 0.5))
            c.rect(x, 118 - h, 5, 2 * h, ink)
        c.poly(0x252135, (56, 159), (100, 95), (125, 122), (69, 172))
        c.disc(115, 102, 32, 0x252135)
        c.disc(115, 102, 27, ink)
        for j in range(5):
            c.rect(100, 88 + j * 6, 31, 3, base)
    elif i == 5:
        c.poly(ink, (35, 128), (161, 128), (137, 155), (65, 155))
        c.poly(base, (91, 65), (91, 122), (42, 122))
        c.poly(ink, (98, 59), (98, 122), (146, 122))
        for j in range(5):
            c.rect(30 + j * 26, 159, 20, 5, base)
    elif i == 7:
        # Faceted stone for a flagship display.
        c.poly(ink, (23, 105), (52, 78), (140, 78), (169, 105), (96, 176))
        c.poly(0xB0884C, (23, 105), (69, 105), (96, 176))
        c.poly(0xEAC99D, (169, 105), (123, 105), (96, 176))
        c.poly(0xFFFFFF, (69, 105), (96, 78), (123, 105))
    elif i in (2, 6):
        c.disc(88, 110, 54, base)
        c.disc(69, 94, 42, mix(base, accent, 0.38))
        c.poly(ink, (8, 150), (146, 107), (185, 97), (154, 114), (27, 156))
        c.disc(126, 76, 14, ink)
    else:
        c.poly(base, (104, 61), (140, 61), (112, 110), (149, 110), (67, 181), (86, 129), (50, 129))
        c.poly(ink, (97, 61), (133, 61), (105, 110), (142, 110), (60, 181), (79, 129), (43, 129))
    for j, letter in enumerate(jp):
        glyph(c, 96 - len(jp) * 22 + j * 44, 7, letter, 39, ink, 2)
    step = min(6, 180 // (len(title) * 6))
    c.text(96 - (len(title) * 6 - 1) * step // 2, 220 - step * 7 // 2, title, step, ink)
    rim(c, 4, ink)
    return c


def arch():
    c = Canvas(0xE1212B, 384, 72)
    for j, letter in enumerate("東京夜光町"):
        glyph(c, 17 + j * 74, 7, letter, 60, 0xFFF3CD, 3)
    return c


def street_paint():
    yield "glow", Canvas(0xFFFFFF, 1, 1)
    for i in range(1, 5):
        c = panel(f"window_{i:02d}")
        for y, row in enumerate(c.rows):
            for x, pixel in enumerate(row):
                value = (pixel >> 8) & 255
                row[x] = mix(0x231D2A, 0xFFFFF2, min(1, (value / 135) ** 1.5))
        yield f"lit_{i:02d}", c
    for i in range(len(SHOPS)):
        yield f"ad_v{i + 1:02d}", label(i, True)
        yield f"ad_h{i + 1:02d}", label(i, False)
    for i in range(8):
        yield f"ad_p{i + 1:02d}", poster(i)
