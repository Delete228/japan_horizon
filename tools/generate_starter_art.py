"""Original Japan Horizon starter textures. Python 3.9+, standard library only.

Optional design tool. Writes a fresh set under output/ by default. Never reads
or replaces artwork. Edit the exported PNGs directly for normal game work.
"""

import argparse
import math
from pathlib import Path
from random import Random
import struct
import zlib


def chunk(name, data):
    return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))


def grey(value):
    return max(0, min(255, int(value))) * 0x010101


class Canvas:
    """Tiny RGB rasterizer. A material wraps brush strokes across both seams."""

    def __init__(self, background, w=256, h=256, repeat=False):
        self.w, self.h, self.repeat = w, h, repeat
        self.rows = [[background] * w for _ in range(h)]

    def rect(self, x, y, w, h, color):
        if self.repeat:
            x, y = x % self.w, y % self.h
            xs, ys = [x], [y]
            if x + w > self.w:
                xs.append(x - self.w)
            if y + h > self.h:
                ys.append(y - self.h)
        else:
            xs, ys = [x], [y]
        for left in xs:
            a, b = max(0, left), min(self.w, left + w)
            if b <= a:
                continue
            band = [color] * (b - a)
            for top in ys:
                for j in range(max(0, top), min(self.h, top + h)):
                    self.rows[j][a:b] = band

    def disc(self, cx, cy, r, color):
        for dy in range(-r, r + 1):
            dx = math.isqrt(r * r - dy * dy)
            self.rect(cx - dx, cy + dy, 2 * dx + 1, 1, color)

    def poly(self, color, *points):
        edges = list(zip(points, points[1:] + points[:1]))
        ys = [p[1] for p in points]
        for y in range(min(ys), max(ys)):
            xs = sorted(round(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
                        for (x0, y0), (x1, y1) in edges if min(y0, y1) <= y < max(y0, y1))
            for left, right in zip(xs[::2], xs[1::2]):
                self.rect(left, y, right - left, 1, color)

    def text(self, x, y, label, size, ink):
        for letter in label:
            for col, bits in enumerate(bytes.fromhex(LETTERS[letter])):
                for row in range(7):
                    if bits & (1 << row):
                        self.rect(x + col * size, y + row * size, size, size, ink)
            x += 6 * size

    def write(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        header = struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0)
        rgb = b"".join(b"\0" + b"".join(v.to_bytes(3, "big") for v in row) for row in self.rows)
        with path.open("xb") as f:
            f.write(b"\x89PNG\r\n\x1a\n")
            f.write(chunk(b"IHDR", header) + chunk(b"sRGB", b"\0"))
            f.write(chunk(b"IDAT", zlib.compress(rgb, 9)) + chunk(b"IEND", b""))


# Hand-drawn five-column lettering for the shop fronts and the contact print.
LETTERS = {
    "A": "7c1211127c", "B": "7f49494936", "C": "3e41414122", "D": "7f4141413e",
    "E": "7f49494941", "F": "7f09090901", "G": "3e4141493a", "H": "7f0808087f",
    "I": "41417f4141", "J": "2040413f01", "K": "7f08142241", "L": "7f40404040",
    "M": "7f020c027f", "N": "7f0408107f", "O": "3e4141413e", "P": "7f09090906",
    "Q": "3e4151215e", "R": "7f09192946", "S": "4649494931", "T": "01017f0101",
    "U": "3f4040403f", "V": "1f2040201f", "W": "7f2018207f", "X": "6314081463",
    "Y": "0304780403", "Z": "6151494543", " ": "0000000000",
}


def tile(value):
    return Canvas(grey(value), repeat=True)


def flecks(im, rng, count, low, high, width=2, height=1):
    for _ in range(count):
        im.rect(rng.randrange(256), rng.randrange(256), rng.randint(1, width),
                rng.randint(1, height), grey(rng.randint(low, high)))


def ground(kind):
    rng = Random(kind)
    im = tile(224)
    # Broad facets behind the fine detail keep the ground legible at distance.
    for _ in range(95):
        x, y = rng.randrange(256), rng.randrange(256)
        r = rng.randint(7, 30)
        im.poly(grey(rng.randrange(212, 236)), (x, y), (x + r, y - r),
                (x + 2 * r, y), (x + r, y + r // 2))
    if kind == "asphalt":
        flecks(im, rng, 7400, 180, 254)
        for x, y in [(20, 81), (197, 168)]:
            for _ in range(7):
                dx, dy = rng.randint(-9, 8), rng.randint(5, 10)
                im.poly(grey(171), (x, y), (x + 2, y), (x + dx + 1, y + dy), (x + dx, y + dy))
                x, y = x + dx, y + dy
    elif kind == "gravel":
        flecks(im, rng, 2900, 149, 255, 4, 2)
        for _ in range(530):
            x, y, r = rng.randrange(256), rng.randrange(256), rng.randint(2, 7)
            lit = rng.randint(196, 255)
            im.poly(grey(lit - 56), (x - r, y + 1), (x, y - r), (x + r, y), (x + 2, y + r))
            im.poly(grey(lit), (x - r, y), (x - 1, y - r), (x + r, y - 1), (x, y + 2))
    elif kind == "grass":
        flecks(im, rng, 1500, 178, 255, 2, 4)
        for _ in range(420):
            x, y, r = rng.randrange(256), rng.randrange(256), rng.randint(3, 8)
            im.poly(grey(rng.choice((166, 193, 254))), (x, y), (x - 4, y - r),
                    (x, y - 3), (x + 4, y - r - 2), (x + 2, y))
    return im


def masonry(kind):
    rng = Random(kind)
    im = tile(178)
    w, h = {"concrete": (128, 128), "sidewalk": (64, 32),
            "electric": (32, 16), "metal": (128, 64)}[kind]
    for y in range(0, 256, h):
        for col in range(256 // w):
            x = col * w + (w // 2 if kind == "sidewalk" and (y // h) % 2 else 0)
            im.rect(x + 1, y + 2, w - 1, h - 2, grey(rng.randint(218, 246)))
            im.rect(x + 1, y + 1, w - 1, 1, grey(255))
            if kind in ("concrete", "metal"):
                d = w // 5 if kind == "concrete" else 6
                for cx in [x + d, x + w - d]:
                    for cy in [y + d, y + h - d]:
                        im.disc(cx, cy + 1, 2, grey(255))
                        im.disc(cx, cy, 2, grey(172))
    if kind == "metal":
        flecks(im, rng, 450, 211, 248, 35)
    elif kind != "electric":
        flecks(im, rng, 2000, 192, 255)
    return im


def timber(kind):
    rng = Random(kind)
    im = tile(162)
    bark = kind == "bark"
    step = 16 if bark else 32
    for x in range(0, 256, step):
        bend = rng.randint(2, step // 2)
        im.rect(x + 2, 0, step - 2, 256, grey(rng.randint(202, 246)))
        im.rect(x + 2, 0, 2, 256, grey(248))
        for _ in range(12):
            px, y = x + rng.randint(4, step - 3), rng.randrange(256)
            h = rng.randint(16, 85)
            im.poly(grey(rng.randint(154 if bark else 195, 251)), (px, y),
                    (px + bend // 2, y + h // 3), (px, y + h), (px - 1, y + h // 4))
        if kind == "rural":
            im.rect(x, 0, 4, 256, grey(243))
            im.rect(x + 4, 0, 3, 256, grey(151))
            for y in [12, 140]:
                im.rect(x + 1, y, 2, 2, grey(166))
    return im


def surfaces():
    roof, rubber, glass = tile(211), tile(233), tile(217)
    for y in range(0, 256, 32):
        for x in range(0, 256, 32):
            for off, width, shade in [(0, 5, 162), (5, 12, 241), (5, 4, 255), (17, 6, 228)]:
                roof.rect(x + off, y, width, 32, grey(shade))
            for side in (-1, 1):
                start = x + (16 if side == 1 else 0)
                rubber.poly(grey(156), (start, y), (start + 12, y + 10 * side),
                            (start + 12, y + 10 * side + 6), (start, y + 6))
            rubber.rect(x + 14, y, 2, 32, grey(181))
        roof.rect(0, y, 256, 3, grey(136))
        roof.rect(0, y + 29, 256, 2, grey(248))
    for x, w, v in [(14, 52, 234), (74, 14, 247), (133, 34, 227), (203, 6, 239)]:
        glass.poly(grey(v), (x, 0), (x + w, 0), (x + w - 256, 256), (x - 256, 256))
    paint = tile(248)
    for y in range(256):
        paint.rect(0, y, 256, 1, grey(246 + 8 * math.cos(y * math.tau / 256)))
    flecks(paint, Random("paint"), 1100, 233, 255)
    return {"materials/roof": roof, "materials/rubber": rubber, "materials/glass": glass,
            "vehicles/paint": paint}


def natural(kind):
    rng = Random(kind)
    im = tile(232)
    if kind == "mountains":
        for _ in range(48):
            x, y, h = rng.randrange(256), rng.randrange(256), rng.randrange(28, 106)
            im.poly(grey(rng.randint(173, 215)), (x, y), (x + h, y + h),
                    (x + h // 3, y + 2 * h // 3))
            im.poly(grey(rng.randint(238, 254)), (x, y), (x - h // 2, y + h),
                    (x - h // 3, y + h // 3))
    elif kind == "foliage":
        for _ in range(830):
            x, y = rng.randrange(256), rng.randrange(256)
            dx, dy = rng.randint(8, 23), rng.choice((-10, 10))
            im.poly(grey(rng.randint(158, 242)), (x, y), (x + dx // 2, y + 7),
                    (x + dx, y + dy), (x + dx // 2, y - 7))
            im.poly(grey(255), (x, y), (x + dx, y + dy), (x + dx // 2, y - 7))
    else:  # Lime plaster
        flecks(im, rng, 370, 217, 247, 15, 6)
        flecks(im, rng, 4500, 207, 255, 2, 1)
    return im


INK, CREAM = 0x162742, 0xFFF1CF
CYAN, PEACH, PINK = 0x55E4E1, 0xFFAD61, 0xFC4974


def window(style):
    electric = style == "electric"
    old = style == "old_town"
    frame = INK if electric else 0x50343A
    im = Canvas(frame)
    if old:
        # Warm backlit shoji and the silhouette of a plant behind the paper.
        im.rect(10, 10, 236, 228, 0xFFDC98)
        im.rect(10, 10, 236, 43, 0xEFA85D)
        im.rect(10, 53, 236, 8, 0xFBC777)
        im.rect(10, 167, 236, 71, 0xFFC678)
        for x, y in [(173, 156), (206, 137), (225, 156)]:
            im.poly(0xDF9960, (199, 215), (x, y), (x + 8, y + 11))
        im.poly(0xC38359, (175, 203), (221, 203), (216, 238), (181, 238))
        for i in range(1, 6):
            im.rect(10, 10 + 38 * i, 236, 5, 0x956049)
            im.rect(10 + 39 * i, 10, 4, 228, 0x82513F)
    else:
        # Opaque painted reflection with silhouetted roofs beyond the glass.
        im.rect(9, 10, 238, 232, 0x72ACC4 if electric else 0xAFC8C9)
        im.rect(9, 10, 238, 57, 0x61849F if electric else 0xA0B2B8)
        im.rect(9, 151, 238, 91, 0x44748E)
        im.rect(9, 171, 238, 71, 0x31536F)
        for x, h in [(18, 98), (62, 86), (145, 77), (201, 111)]:
            im.rect(x, 239 - h, 35, h, 0x35617B)
            im.rect(x + 5, 246 - h, 23, 5, 0x557991)
        im.poly(0xB0DBDF, (55, 10), (96, 10), (9, 133), (9, 75))
        im.poly(0x96C4CE, (108, 10), (120, 10), (9, 168), (9, 148))
        im.poly(0x96C4CE, (223, 10), (246, 10), (157, 136), (134, 136))
        if electric:
            im.rect(9, 11, 238, 13, 0x284464)
            im.rect(9, 59, 238, 9, frame)
            im.rect(9, 68, 238, 4, 0xC4E1DB)
            for x in [24, 145]:
                im.rect(x, 35, 80, 5, 0xEBFFFF)
        else:
            for x, side in [(9, 1), (247, -1)]:
                edge = x + 72 * side
                im.poly(0xFFE1A8, (x, 12), (edge, 12), (x + 26 * side, 148),
                        (edge, 241), (x, 241))
                im.poly(0xEEB477, (x, 10), (x + 30 * side, 10), (x, 149))
            im.rect(9, 144, 238, 9, 0x654A44)
    im.rect(121, 7, 14, 238, frame)
    im.rect(123, 10, 3, 233, 0x987465 if not electric else 0x8CADBC)
    im.rect(0, 246, 256, 7, 0xAB8E74 if not electric else 0x8CA6B7)
    return im


def cat(im, x, y):
    # An original little shop mascot with a power-indicator ear.
    im.poly(INK, (x - 39, y + 24), (x - 39, y - 38), (x - 15, y - 21),
            (x + 15, y - 21), (x + 39, y - 38), (x + 39, y + 24))
    im.rect(x - 32, y + 19, 64, 12, INK)
    im.rect(x - 32, y - 14, 64, 34, CYAN)
    for dx in (-20, 12):
        im.rect(x + dx, y - 6, 8, 14, INK)
    im.rect(x - 8, y + 10, 16, 4, INK)
    im.rect(x + 24, y - 26, 8, 7, PINK)


def peak(im, x, y):
    im.disc(x, y, 44, 0xD8553D)
    im.disc(x + 13, y - 14, 14, CREAM)
    im.poly(0x204A50, (x - 45, y + 21), (x - 12, y - 20), (x, y - 20),
            (x + 43, y + 21))
    im.poly(CREAM, (x - 26, y - 2), (x - 12, y - 20), (x, y - 20),
            (x + 19, y - 2), (x, y - 7), (x - 6, y - 3), (x - 15, y - 8))
    im.rect(x - 58, y + 27, 94, 5, CREAM)
    im.rect(x - 28, y + 37, 66, 4, CREAM)


def sign(electric):
    if electric:
        im = Canvas(INK, 512, 128)
        im.rect(4, 4, 504, 120, 0x244381)
        for x in range(-39, 600, 57):
            im.poly(0x2B5292, (x, 4), (x + 22, 4), (x - 40, 124), (x - 62, 124))
        im.rect(4, 4, 504, 5, CYAN)
        im.rect(4, 119, 504, 5, PINK)
        im.disc(68, 64, 50, PEACH)
        cat(im, 68, 67)
        im.text(144, 30, "RETRO PC", 7, PINK)
        im.text(139, 25, "RETRO PC", 7, 0xF5FFFF)
        im.rect(139, 85, 143, 23, CYAN)
        im.text(153, 89, "ELECTRIC", 2, INK)
        for i in range(6):
            xx = 307 + i * 28
            im.poly(PEACH if i < 3 else PINK, (xx, 85), (xx + 20, 85),
                    (xx + 8, 108), (xx - 12, 108))
    else:
        im = Canvas(0x633B39, 512, 128)
        im.rect(6, 6, 500, 116, CREAM)
        peak(im, 65, 62)
        im.text(131, 25, "HANA TEA", 7, 0x204A50)
        im.rect(131, 97, 90, 2, 0xB1906A)
        im.rect(377, 97, 82, 2, 0xB1906A)
        im.text(237, 90, "TEA HOUSE", 2, 0xA93D2D)
        im.rect(475, 23, 19, 54, 0xD8553D)
        for yy in [29, 45, 61]:
            im.disc(484, yy + 2, 4, CREAM)
    return im


def vending(electric):
    rng = Random("drinks")
    wall = 0x1871BF if electric else CREAM
    trim = CYAN if electric else 0x928665
    im = Canvas(INK, 360, 515)
    im.rect(5, 4, 350, 487, wall)
    im.rect(5, 4, 350, 7, trim)
    im.rect(13, 21, 334, 262, INK)
    im.rect(18, 27, 324, 249, trim)
    im.rect(22, 32, 316, 241, 0xDAF5ED if electric else 0xFFE1B8)
    colors = [0x117CB5, 0x2E4849, 0xD64337, 0xDD8D36, 0x659D57, 0x249B94]
    for row, y in enumerate([96, 168, 240]):
        im.rect(23, y - 9, 314, 30, INK)
        im.rect(23, y - 7, 314, 14, 0xF29969 if row == 2 else 0x4098D5)
        for i in range(6):
            x = 55 + 50 * i
            fill = colors[(i + row * 2 + i // 2) % 6]
            h = rng.randrange(29, 39)
            im.rect(x - 13, y - 11 - h, 26, h, fill)
            im.rect(x - 12, y - h - 13, 24, 3, 0x7D9098)
            im.rect(x - 13, y - 13, 26, 2, 0xA0ACA8)
            if h < 34:
                im.rect(x - 9, y - h - 19, 18, 9, fill)
                im.rect(x - 7, y - h - 23, 14, 5, INK)
            im.rect(x - 10, y - h - 8, 3, h - 9, 0xFFDDB7)
            im.disc(x + 2, y - 28, 7, CREAM)
            im.rect(x - 5, y - 2, 11, 2, INK)
            im.rect(x - 11, y + 11, 22, 6, trim)
    if electric:
        im.poly(0x094499, (5, 395), (245, 283), (355, 283), (355, 491), (5, 491))
        im.disc(70, 345, 47, PEACH)
        cat(im, 70, 349)
        im.text(130, 321, "SORA", 4, 0xFFFFF6)
        im.text(131, 359, "SODA", 3, CYAN)
    else:
        im.rect(5, 385, 350, 106, 0x28585A)
        peak(im, 68, 337)
        im.text(131, 314, "HANA", 4, 0x204A50)
        im.text(131, 350, "TEA", 4, 0xC4462E)
    im.rect(242, 292, 76, 81, INK)
    im.rect(254, 312, 51, 16, 0x5DE6C7)
    im.rect(268, 316, 33, 7, 0x255B5B)
    im.rect(253, 340, 27, 5, 0xCFBA9E)
    im.disc(300, 347, 8, PEACH)
    im.rect(65, 400, 230, 76, trim)
    im.rect(70, 405, 220, 66, INK)
    im.rect(77, 414, 206, 46, 0x385164)
    im.rect(77, 414, 206, 9, 0x23374B)
    im.rect(28, 497, 304, 7, 0x495057)
    return im


def library():
    for name in ["asphalt", "gravel", "grass"]:
        yield "materials/" + name, ground(name)
    for name in ["concrete", "sidewalk", "metal"]:
        yield "materials/" + name, masonry(name)
    yield "materials/wood", timber("wood")
    yield from surfaces().items()
    yield "vegetation/bark", timber("bark")
    yield "vegetation/foliage", natural("foliage")
    yield "environment/mountains", natural("mountains")
    yield "buildings/electric/wall", masonry("electric")
    yield "buildings/old_town/wall", natural("plaster")
    yield "buildings/rural/wall", timber("rural")
    for style in ["electric", "old_town", "rural"]:
        yield f"buildings/{style}/window", window(style)
    for style in ["electric", "old_town"]:
        yield f"buildings/{style}/sign", sign(style == "electric")
        yield f"props/vending_machine/{style}/front", vending(style == "electric")


def sheet(entries):
    result = Canvas(0x172333, 1000, 6 * 237 + 22)
    for i, (name, image) in enumerate(entries):
        x, y = 19 + (i % 4) * 246, 20 + (i // 4) * 237
        ratio = min(208 / image.w, 192 / image.h)
        w, h = round(image.w * ratio), round(image.h * ratio)
        result.rect(x - 2, y, 222, 222, 0x233549)
        for j in range(h):
            row = image.rows[int(j / ratio)]
            xx = x + (218 - w) // 2
            result.rows[y + 5 + (192 - h) // 2 + j][xx:xx + w] = [row[int(k / ratio)] for k in range(w)]
        _, zone, part = name.rsplit("/", 2) if name.count("/") > 1 else ("", "", name.split("/")[-1])
        label = f"{zone} {part}".replace("_", " ").strip().upper()
        result.text(x + 109 - 6 * len(label), y + 202, label, 2, CREAM)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("output/starter-art"))
    parser.add_argument("--sheet", type=Path, help="optional contact print outside art/")
    args = parser.parse_args()
    entries = list(library())
    paths = [args.out / (name + ".png") for name, _ in entries]
    for path in paths + ([args.sheet] if args.sheet else []):
        if path.exists():
            parser.error(f"{path} already exists. Choose a fresh destination.")
    for (_, image), path in zip(entries, paths):
        image.write(path)
    if args.sheet:
        sheet(entries).write(args.sheet)
    print(f"Wrote {len(entries)} original textures to {args.out}")


if __name__ == "__main__":
    main()
