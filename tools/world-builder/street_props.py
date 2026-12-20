"""Street study meshes in meters. Ground is Y=0 and the front faces +Z."""

from math import cos, sin, tau
from random import Random

from mesh import Mesh

STEEL = 0x6C7882
DARK = 0x28303A
CHROME = 0xC3CDCC


def _loop(n):
    return [tau * i / n for i in range(n)]


def _join(m, base, top, color, material="SOLID"):
    for i in range(len(base)):
        m.quad(base[i - 1], top[i - 1], top[i], base[i], material, color)


def _column(m, center, radius, height, color, taper=1, n=8, material="SOLID"):
    x, y, z = center
    base = [(x + radius * cos(a), y - height / 2, z + radius * sin(a)) for a in _loop(n)]
    top = [(x + radius * taper * cos(a), y + height / 2, z + radius * taper * sin(a)) for a in _loop(n)]
    _join(m, base, top, color, material)
    for i in range(2, n):
        m.tri(top[0], top[i], top[i - 1], material, color)
        if y > height / 2:
            m.tri(base[0], base[i - 1], base[i], material, color)


def _leaves(m, rng, center, radius, colors):
    """Create a five-sided tuft with a staggered waist and asymmetric tips."""
    x, y, z = center
    w, h, d = radius
    angle = rng.random() * tau
    rings = []
    for sign in (-1, 1):
        ring = []
        for a in _loop(5):
            a += angle + sign * 0.26
            r = rng.uniform(0.79, 1.06)
            ring.append((x + w * r * cos(a), y + h * sign * rng.uniform(0.2, 0.58), z + d * r * sin(a)))
        rings.append(ring)
    _join(m, *rings, colors[1])
    for ring, sign, color in zip(rings, (-1, 1), (colors[0], colors[2])):
        tip = (x + w * rng.uniform(-0.29, 0.29), y + sign * h, z)
        for i in range(5):
            m.tri(tip, ring[i], ring[(i - 1) % 5], color=color)


def _tree(m, rng, autumn):
    bark = rng.choice((0x665142, 0x615649, 0x635048))
    foliage = (
        (0xAE641F, 0xDD9D2F, 0xFFC94A, 0xFFE47B)
        if autumn
        else rng.choice(
            (
                (0x274C3F, 0x3D704B, 0x61904E, 0x90AC5C),
                (0x2F573A, 0x4E773B, 0x78A349, 0xABC65D),
                (0x23453F, 0x326454, 0x508461, 0x78A06A),
            )
        )
    )
    height = rng.uniform(0.92, 1.07)
    _column(m, (0, 2.35 * height, 0), 0.18, 4.7 * height, bark, 0.45, 7)
    phase = rng.random() * tau
    for i in range(10):
        a = phase + i * 2.4
        # The ginkgo narrows toward the top. Shade trees spread out near the crown.
        radius = (0.98 - 0.08 * i if autumn else 1.34 - 0.055 * i) * rng.uniform(0.84, 1.1)
        w = (1.02 if autumn else 1.26) * rng.uniform(0.88, 1.08)
        x, z = radius * cos(a), radius * sin(a)
        y = height * (3.97 + (0.28 if autumn else 0.21) * i + rng.uniform(-0.15, 0.15))
        if i < 6:
            m.beam((0, y * 0.62, 0), (x, y, z), 0.106, color=bark)
        _leaves(m, rng, (x, y, z), (w, 1.48 if autumn else 1.18, w), foliage[int(i > 5) :])
        if i < 4:
            _leaves(m, rng, (x * 1.4, y - 0.18, z * 1.4), (0.69, 0.71, 0.71), foliage)
    _leaves(m, rng, (0, (6.69 if autumn else 5.95) * height, 0), (0.97, 1.32, 1.03), foliage[1:])


def _pot(m, rng):
    glaze = rng.choice((0xAF664D, 0xBEA48C, 0x85513C, 0x617580))
    _column(m, (0, 0.12, 0), 0.129, 0.24, glaze, 1.28)
    _column(m, (0, 0.25, 0), 0.182, 0.056, glaze)
    _column(m, (0, 0.275, 0), 0.154, 0.018, 0x604235)
    bloom = rng.choice((0xFBE3DA, 0xED6B7F, 0x9687DD, None))
    for i, a in enumerate(_loop(5)):
        x, z = cos(a) * 0.115, sin(a) * 0.115
        y = rng.uniform(0.39, 0.5)
        _leaves(m, rng, (x, y, z), (0.15, y - 0.25, 0.15), (0x215339, 0x458342, 0x8BB855))
        if bloom and i % 2 == 0:
            _leaves(m, rng, (x, y * 2 - 0.28, z), (0.082, 0.072, 0.082), (bloom,) * 3)


def _hedge(m, rng):
    m.box((0, 0.1, 0), (2.0, 0.2, 0.61), color=0xA29685)
    m.box((0, 0.61, 0), (1.91, 0.86, 0.63), color=0x335839)
    for x in (-0.67, -0.23, 0.23, 0.67):
        for z in (-0.2, 0.2):
            _leaves(
                m,
                rng,
                (x, rng.uniform(0.53, 0.61), z),
                (0.36, 0.41, 0.28),
                (0x22452B, 0x416937, 0x537A38),
            )
            _leaves(
                m,
                rng,
                (x, rng.uniform(0.89, 0.98), z),
                (0.35, 0.38, 0.28),
                (0x365C38, 0x50743F, 0x739C4A),
            )


def _wheel(m, sign, x, z, radius):
    def circle(dx, r):
        return [(sign * (x + dx), radius + r * cos(a), z + r * sin(a)) for a in _loop(10)]

    rim = circle(0.014, radius)
    tire = 0x22252A
    inside = circle(-0.16, radius)
    hub = circle(0.024, radius * 0.63)
    _join(m, inside, rim, tire)
    _join(m, rim, hub, tire)
    for i in range(2, len(inside)):
        m.tri(inside[0], inside[i - 1], inside[i], color=tire)
    for i in range(len(hub)):
        m.tri(hub[i - 1], hub[i], (sign * (x + 0.036), radius, z), "METAL", CHROME)


def _plate(m, x, y, z, w, h, color, material="SOLID"):
    a, b = x - w / 2, x + w / 2
    u, v = y - h / 2, y + h / 2
    m.quad((a, u, z), (b, u, z), (b, v, z), (a, v, z), material, color)


def _vehicle(m, rng, kind):
    truck = kind == "truck"
    kei = kind == "kei"
    taxi = kind == "taxi"
    if truck:
        paint = rng.choice((0x3D92C0, 0xDFE8E3, 0x478880))
        w, half, r, belt, roof = 0.95, 2.7, 0.37, 1.24, 2.28
        back, front, a, b = 1.04, 2.66, 1.08, 2.35
    elif kei:
        paint = rng.choice((0x8FC5B9, 0xE5B377, 0xC64439, 0xA1B1BA, 0xD6D6CC))
        w, half, r, belt, roof = 0.73, 1.68, 0.27, 1.02, 1.78
        back, front, a, b = -1.62, 1.21, -1.54, 0.87
    else:
        paint = (
            rng.choice((0x182334, 0x1D343B, 0xF2AD2B))
            if taxi
            else rng.choice((0x772F36, 0xF2EDE3, 0x405F7C, 0x1A242E, 0xB9C3C8, 0x415563))
        )
        w, half, r, belt, roof = 0.88, 2.24, 0.31, 0.9, 1.48
        back, front, a, b = -1.69, 1.14, -1.03, 0.53

    def band(y, width, tail, nose, bevel=0.125):
        flat = width - bevel
        return [
            (-width, y, tail + bevel),
            (-flat, y, tail),
            (flat, y, tail),
            (width, y, tail + bevel),
            (width, y, nose - bevel),
            (flat, y, nose),
            (-flat, y, nose),
            (-width, y, nose - bevel),
        ]

    def cap(ring, color):
        for j in range(2, len(ring)):
            m.tri(ring[0], ring[j - 1], ring[j], color=color)

    bumper = band(r * 1.26, w, -half, half)
    skirt = band(r * 0.77, w - 0.035, -half + 0.09, half - 0.09)
    _join(m, skirt, bumper, DARK)
    cap(skirt, DARK)
    lights = band(belt - 0.126, w, -half, half)
    sill = band(belt, w - 0.035, -half + 0.08, half - 0.08)
    _join(m, bumper, lights, paint)
    _join(m, lights, sill, paint)
    cap(sill, paint)
    frame = band(belt, w - 0.064, back, front, 0.1)
    top = band(roof - 0.065, w - 0.145, a, b, 0.085)
    roofline = band(roof, w - 0.177, a + 0.04, b - 0.045, 0.08)
    glass = rng.choice((0x284153, 0x334656, 0x3D5464))
    for i in range(8):
        color = glass if i % 2 == 0 else paint
        m.quad(frame[i - 1], top[i - 1], top[i], frame[i], color=color)
    roof_color = 0xF3E9D4 if kei else paint
    _join(m, top, roofline, roof_color)
    cap(roofline, roof_color)

    for s in (-1, 1):
        for axle in (-1.61, 1.98) if truck else (-half * 0.64, half * 0.64):
            _wheel(m, s, w, axle, r)
        if not truck:
            m.beam(
                (s * (w - 0.065), belt, -0.23),
                (s * (w - 0.148), roof - 0.067, -0.27),
                0.067,
                color=DARK,
            )
            for dz in (-1.03, -0.08):
                m.box((s * w, belt - 0.16, dz), (0.023, 0.037, 0.14), "METAL", CHROME)
        m.box((s * w, belt + 0.05, front - 0.23), (0.217, 0.095, 0.134), color=paint)
        _plate(m, s * w * 0.59, belt - 0.232, half + 0.007, 0.39, 0.14, 0xFFECB6, "glow")
        rear_z = -half - (0.084 if truck else 0.007)
        rear_y = 0.936 if truck else belt - 0.232
        _plate(m, s * w * 0.59, rear_y, rear_z, 0.39, 0.14, 0xD83429, "glow")
        _plate(m, 0, 1.4 * r + 0.048, s * (half + 0.016), 0.308, 0.134, 0xF3CA48 if kei else 0xDBE2D7)
        if taxi:
            x = s * (w + 0.006)
            m.quad((x, 0.66, -1.9), (x, 0.66, 1.9), (x, 0.736, 1.9), (x, 0.736, -1.9), color=0xE0B468)
    _plate(m, 0, belt - 0.249, half + 0.009, w * 0.59, 0.175, DARK)
    if taxi:
        m.box((0, roof + 0.083, -0.22), (0.38, 0.18, 0.18), "glow", 0xFFE291)
    if truck:
        m.box((0, 1.92, -0.865), (1.99, 2.2, 3.52), "METAL", 0xE3E5E0)
        for sign in (-1, 1):
            m.box((sign * 0.996, 1.53, -0.865), (0.012, 0.28, 3.5), color=paint)
            m.box((sign * 0.39, 1.96, -2.647), (0.041, 1.96, 0.053), "METAL", STEEL)
        m.box((0, 1.92, -2.626), (0.028, 2.15, 0.017), color=DARK)
        m.box((0, 0.936, -2.681), (1.98, 0.19, 0.195), color=DARK)


def _lamp(m):
    _column(m, (0, 3.06, 0), 0.094, 6.12, STEEL, 0.56)
    _column(m, (0, 0.32, 0), 0.15, 0.64, DARK)
    m.beam((0, 6.04, 0), (0, 6.88, 1.1), 0.109, "METAL", STEEL)
    m.beam((0, 5.72, 0), (0, 6.73, 1.0), 0.052, "METAL", STEEL)
    m.box((0, 6.89, 1.43), (0.42, 0.125, 0.86), "METAL", DARK)
    m.box((0, 6.813, 1.45), (0.34, 0.055, 0.72), "glow", 0xFFECBB)


def _pole(m):
    _column(m, (0, 5.4, 0), 0.195, 10.8, 0xAAA49A, 0.64)
    _column(m, (0, 0.91, 0), 0.196, 1.46, DARK)
    for y in (0.34, 0.81, 1.28):
        _column(m, (0, y, 0), 0.201, 0.159, 0xF2B939)
    for y, w in ((10.5, 1), (8.2, 0.65)):
        m.box((0, y - 0.18, 0), (w * 2 + 0.32, 0.117, 0.16), "METAL", STEEL)
        for s in (-1, 1):
            m.beam((0, y - 0.86, 0), (s * w * 0.81, y - 0.18, 0), 0.063, "METAL", STEEL)
            _column(m, (s * w, y - 0.094, 0), 0.077, 0.22, 0xD9E5E1, 0.73, 6)
    for s in (-1, 1):
        _column(m, (s * 0.377, 8.93, 0), 0.238, 0.85, STEEL)
        _column(m, (s * 0.377, 9.35, 0), 0.262, 0.083, CHROME)
    m.box((0, 8.74, 0), (0.76, 0.175, 0.195), "METAL", DARK)
    m.box((0, 6.89, 0.17), (0.575, 0.32, 0.292), color=DARK)
    m.box((0, 2.2, 0.149), (0.23, 0.677, 0.108), color=0xF6F2E1)
    _plate(m, 0, 2.42, 0.209, 0.212, 0.18, 0x276383)


def _signal(m, red):
    _column(m, (0, 2.61, 0), 0.119, 5.22, STEEL, 0.8)
    m.box((1.37, 4.96, 0), (2.76, 0.129, 0.125), "METAL", STEEL)
    m.beam((0, 4.26, 0), (1.76, 4.96, 0), 0.079, "METAL", STEEL)
    m.box((2.5, 4.96, 0.178), (1.27, 0.51, 0.261), color=DARK)
    for i, x in enumerate((2.1, 2.5, 2.9)):
        active = i == (2 if red else 0)
        color = (0xF62A21 if red else 0x13F4AF) if active else 0x14202B
        circle = [(x + 0.155 * cos(a), 4.96 + 0.155 * sin(a), 0.32) for a in _loop(12)]
        for j in range(2, len(circle)):
            m.tri(circle[0], circle[j - 1], circle[j], "glow" if active else "SOLID", color)
        for j in range(6):
            a, b = circle[j], circle[j + 1]
            m.quad(a, b, (*b[:2], 0.475), (*a[:2], 0.475), "METAL", STEEL)


def _vending(m, rng):
    paint = rng.choice((0xCE3031, 0x2764B2, 0xE0E6DD))
    m.box((0, 0.078, 0), (1, 0.156, 0.61), color=DARK)
    m.box((0, 0.975, 0), (1.1, 1.73, 0.7), "METAL", paint)
    _plate(m, 0, 1.325, 0.354, 0.998, 0.87, 0xFFF6E0, "glow")
    for y in (1.065, 1.335, 1.605):
        m.box((0, y - 0.103, 0.367), (0.989, 0.058, 0.043), color=0x56728E)
        for i in range(9):
            x = (i - 4) * 0.106
            color = rng.choice((0x2D956B, 0xEA5634, 0xEDA83D, 0x48A1C0, 0x608BB9))
            _plate(m, x, y, 0.361, 0.078, 0.15, color, "glow")
            _plate(m, x, y - 0.104, 0.393, 0.047, 0.024, 0x90E8F7, "glow")
    _plate(m, 0, 0.335, 0.356, 0.795, 0.183, DARK)
    m.box((0, 0.235, 0.365), (0.818, 0.035, 0.081), "METAL", CHROME)
    m.box((0.343, 0.695, 0.373), (0.228, 0.265, 0.074), color=DARK)
    _plate(m, 0.343, 0.759, 0.413, 0.157, 0.076, 0x83EBA4, "glow")
    _plate(m, -0.138, 0.7, 0.355, 0.608, 0.066, 0xF6EEDD)


def _person(m, rng):
    coat = rng.choice((0x384258, 0xD4B285, 0x576870, 0xB04933, 0xEAE3DC, 0x394A3C, 0x9E6378))
    pants = rng.choice((0x263149, 0x596176, 0x36343A, 0x826C58))
    skin = rng.choice((0xC88A6A, 0xF1B790, 0xBC8268, 0xE4AC84))
    hair = rng.choice((0x252226, 0x48332C, 0x57403D, 0x221C20, 0x342628))
    height = rng.uniform(0.92, 1.06)
    stride = rng.choice((0, 0.112, 0.2))
    for s in (-1, 1):
        x = s * 0.098
        m.beam((x, 0.897 * height, 0), (x, 0.089, s * stride), 0.143, color=pants)
        m.box((x, 0.063, s * stride + 0.04), (0.143, 0.126, 0.253), color=DARK)
        elbow = (s * 0.238, 1.146 * height, -s * stride * 0.49)
        hand = (s * 0.249, 0.895 * height, 0.093 - s * stride)
        m.beam((s * 0.179, 1.395 * height, 0), elbow, 0.118, color=coat)
        m.beam((elbow[0], elbow[1] + 0.03, elbow[2]), hand, 0.105, color=coat)
        m.box(hand, (0.083, 0.138, 0.089), color=skin)

    def jacket(y, w, d):
        return [(s * w, y * height, t * d) for s, t in ((1, 1), (-1, 1), (-1, -1), (1, -1))]

    hem = jacket(0.838, 0.182, 0.133)
    shoulders = jacket(1.381, 0.204, 0.119)
    collar = jacket(1.458, 0.098, 0.089)
    _join(m, hem, shoulders, coat)
    _join(m, shoulders, collar, coat)
    m.quad(*hem, color=coat)
    m.quad(*collar, color=coat)
    m.box((0, 1.47 * height, 0), (0.136, 0.133, 0.114), color=skin)
    _column(m, (0, 1.602 * height, 0.023), 0.099, 0.236, skin, 1.3)
    _column(m, (0, 1.716 * height, 0.013), 0.147, 0.117, hair, 0.75)
    m.box((0, 1.615 * height, -0.062), (0.194, 0.18, 0.115), color=hair)
    if rng.random() < 0.45:
        m.box((0, 1.194 * height, -0.185), (0.312, 0.409, 0.166), color=pants)
        m.box((0, 1.157 * height, -0.264), (0.247, 0.181, 0.089), color=DARK)
    elif not stride:
        m.box((0.265, 0.666 * height, 0.089), (0.167, 0.362, 0.337), color=0xDFB876)


def _bike(m, rng):
    paint = rng.choice((0x798695, 0xD4AB56, 0x8C3935, 0x3C655E))
    for z in (-0.522, 0.522):

        def rim(radius, x, z=z):
            return [(x, 0.325 + radius * cos(a), z + radius * sin(a)) for a in _loop(16)]

        left, right = rim(0.325, -0.022), rim(0.325, 0.022)
        _join(m, left, right, DARK)
        _join(m, left, rim(0.28, -0.013), DARK)
        _join(m, right, rim(0.28, 0.013), DARK)
        spokes = rim(0.294, 0)
        for i in (0, 2, 4, 6):
            m.beam(spokes[i], spokes[i + 8], 0.009, "METAL", CHROME)
    back, front = (0, 0.325, -0.522), (0, 0.325, 0.522)
    pedal, seat, neck = (0, 0.325, 0), (0, 0.898, -0.157), (0, 0.835, 0.343)
    for start, end in (
        (back, seat),
        (back, pedal),
        (pedal, seat),
        (pedal, neck),
        (front, neck),
        (neck, (0, 0.667, -0.093)),
        (neck, (0, 1.06, 0.32)),
    ):
        m.beam(start, end, 0.032, "METAL", paint)
    m.beam((0, 0.325, -0.141), (-0.217, 0.017, -0.15), 0.022, "METAL", STEEL)
    m.box(seat, (0.154, 0.057, 0.237), color=DARK)
    m.box((0, 1.06, 0.32), (0.547, 0.036, 0.036), "METAL", STEEL)
    m.box((0, 0.873, 0.541), (0.36, 0.241, 0.324), "METAL", STEEL)
    m.box((0, 0.992, 0.541), (0.316, 0.023, 0.27), color=DARK)


def _bench(m):
    for x in (-0.654, 0.654):
        m.box((x, 0.215, 0), (0.107, 0.43, 0.547), "METAL", DARK)
        m.beam((x, 0.4, -0.2), (x, 0.849, -0.291), 0.068, "METAL", DARK)
    for i in range(4):
        m.box((0, 0.455, 0.226 - i * 0.139), (1.8, 0.061, 0.119), color=0xB08560)
    for i in range(2):
        m.box((0, 0.669 + i * 0.144, -0.203 - i * 0.028), (1.8, 0.115, 0.063), color=0xA67654)


def prop(kind: str, seed: int = 0) -> Mesh:
    """Keep variation local to this instance. Even seeds give a green traffic light."""
    m = Mesh()
    rng = Random(seed)
    if kind in ("sedan", "kei", "taxi", "truck"):
        _vehicle(m, rng, kind)
    elif kind in ("tree", "ginkgo"):
        _tree(m, rng, kind == "ginkgo")
    elif kind == "pole":
        _pole(m)
    elif kind == "signal":
        _signal(m, seed % 2)
    elif kind == "streetlight":
        _lamp(m)
    elif kind == "bench":
        _bench(m)
    elif kind == "pot":
        _pot(m, rng)
    elif kind == "hedge":
        _hedge(m, rng)
    elif kind == "vending":
        _vending(m, rng)
    elif kind == "person":
        _person(m, rng)
    elif kind == "bike":
        _bike(m, rng)
    else:
        raise ValueError(f"Unknown street prop {kind!r}")
    return m
