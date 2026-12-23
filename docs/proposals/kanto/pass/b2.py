#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Generate and check the separate B2 alignment. No map data or network needed."""

from math import atan2, cos, degrees, hypot, radians, sin
from pathlib import Path
import re
import sys

from study import LOWER, alignment as original

HERE = Path(__file__).resolve().parent
STEP = 4

# Horizontal length, signed heading change in degrees, entry and exit
# curvature ramp lengths. With only two values use the original B easing.
UPPER = [(252, 0), (288, 32), (108, 0), (272, -61), (144, 0),
         (252, 87), (68, 0), (208, -58)]
SWITCHBACKS = [
    (176, 0), (200, 176, 24, 34),
    (132, 7), (80, 0), (152, -7),
    (96, -171, 13, 17),
    (112, 7), (56, 0), (100, -2),
    (136, 170, 23, 17), (80, 0),
]
TURNS = [(1768, 1968), (2332, 2428), (2696, 2832)]

# Signed grade in percent. Ease across the crest, headlands and lookout.
GRADES = [
    (0, -0.8), (112, -1.3), (304, -4.5), (624, -8.1), (932, -6.6),
    (1212, -9.2), (1448, -5.7), (1692, -8.6), (1892, -6.1),
    (2132, -9.6), (2272, -7.4), (2380, -5.3), (2584, -8.9),
    (2752, -6.4), (2924, -8.2), (3148, -6.7), (3364, -2.6),
    (3520, -2.3), (3796, -6.7), (4112, -8.8), (4292, -7.2),
    (4496, -9.5), (4652, -7.8), (4812, -5.4), (5012, -7.7),
    (5136, -6.2), (5332, -9.1), (5552, -7.3), (5700, -5.4),
    (5892, -6.8), (6024, -4.2), (6204, -1.8),
]

# Left and right each keep 3.5 m to the white line. Both barriers move
# smoothly outside it, including at the summit and lookout widenings.
SHOULDERS = [
    (0, 0.90), (32, 1.44), (108, 1.44), (208, 0.58), (380, 0.46),
    (652, 0.66), (920, 0.43), (1116, 0.62), (1344, 0.44),
    (1488, 0.54), (1668, 0.42), (1808, 0.88), (1912, 0.88),
    (2016, 0.48), (2168, 0.40), (2284, 0.64), (2364, 1.10),
    (2400, 1.10), (2492, 0.54), (2576, 0.43), (2680, 0.63),
    (2760, 0.95), (2856, 0.55), (2940, 0.47), (3028, 0.75),
    (3160, 0.47), (3316, 0.58), (3404, 1.50), (3500, 1.50),
    (3592, 0.62), (3720, 0.44), (3976, 0.72), (4200, 0.46),
    (4496, 0.57), (4680, 0.43), (4832, 0.80), (4932, 0.51),
    (5048, 0.85), (5216, 0.43), (5404, 0.55), (5624, 0.46),
    (5800, 0.66), (5920, 0.54), (6104, 1.40), (6204, 1.40),
]


def profile(keys, s):
    """Cubic interpolation with horizontal tangents and its exact integral."""
    area = 0.
    for (a, v), (b, w) in zip(keys, keys[1:]):
        if s <= b:
            t = (s - a) / (b - a)
            blend = t*t*(3 - 2*t)
            area += (b - a) * (v*t + (w-v)*t**3*(1 - 0.5*t))
            return v + (w-v)*blend, area
        area += (v + w) * (b - a) / 2
    raise ValueError("Missing endpoint in station table")


def point(s, x, y, heading):
    grade, integral = profile(GRADES, s)
    shoulder, _ = profile(SHOULDERS, s)
    return s, x, y, 1160 + integral/100, grade, degrees(heading), 3.5 + shoulder


def alignment():
    rows = []
    x = y = heading = s = 0
    for length, sweep, *ramps in UPPER + SWITCHBACKS + LOWER:
        start, end = ramps or [length/8]*2
        assert length % STEP == 0 and start + end < length
        # Integrate the trapezoid formed by the two transitions and circular core.
        rate = radians(sweep) / (length - (start + end)/2)

        def angle(t):
            if t < start:
                return heading + rate*t*t/(2*start)
            if t > length-end:
                return heading + radians(sweep) - rate*(length-t)**2/(2*end)
            return heading + rate*(t - start/2)

        for offset in range(0, length, STEP):
            rows.append(point(s, x, y, angle(offset)))
            for j in range(8*STEP):
                bearing = angle(offset + (j + 0.5)/8)
                x += cos(bearing)/8
                y += sin(bearing)/8
            s += STEP
        heading += radians(sweep)
    rows.append(point(s, x, y, heading))
    return rows


def csv_data(rows):
    lines = ["station_m,east_m,north_m,elevation_m,grade_pct,heading_deg,half_width_m"]
    for s, x, y, h, g, angle, width in rows:
        lines.append(f"{s},{x:.4f},{y:.4f},{h:.4f},{g:.4f},{angle:.5f},{width:.4f}")
    return "\n".join(lines) + "\n"


def check(rows):
    assert rows[0][0] == 0 and rows[-1][0] == 6204
    rates = []
    for p, q in zip(rows, rows[1:]):
        s, x, y, h, g, angle, width = p
        dx, dy = q[1]-x, q[2]-y
        assert q[0]-s == STEP and 3.99 < hypot(dx, dy) <= 4.001
        assert abs(q[3]-h - (g+q[4])*0.02) < 0.0003
        bearing = radians((angle + q[5])/2)
        assert cos(atan2(dy, dx) - bearing) > 0.99998
        rates.append(radians(q[5]-angle)/STEP)
        assert abs(q[6]-width) <= 0.11
        # Neither side can fold back. Test the two edges of the road quad
        # along both local tangents, not just against the mean direction.
        a, b = radians(angle), radians(q[5])
        for side in (-1, 1):
            u = dx + side*(width*sin(a) - q[6]*sin(b))
            v = dy + side*(q[6]*cos(b) - width*cos(a))
            assert min(u*cos(t) + v*sin(t) for t in (a, b)) > 3.2
    assert 1/max(map(abs, rates)) >= 26
    assert max(abs(u-v) for u, v in zip(rates, rates[1:])) < 0.013
    assert all(-10 <= p[4] < 0 and 3.9 <= p[6] <= 5 for p in rows)
    # Every point on a segment is within 2 m of a sample. The largest
    # pair of half widths totals 10 m, so 14 m excludes remote overlap.
    for i, p in enumerate(rows):
        for q in rows[i+4:]:
            assert (p[1]-q[1])**2 + (p[2]-q[2])**2 > 14**2, (p, q)
    for start, end in TURNS:
        radius = 1/max(map(abs, rates[start//STEP:end//STEP]))
        print(f"{start:4}..{end:4} m   minimum radius {radius:.2f} m")
    print(f"B2   {rows[-1][0]:.0f} m   drop {rows[0][3]-rows[-1][3]:.1f} m   "
          f"max grade {min(p[4] for p in rows):.1f}%   "
          f"max rail taper {max(abs(q[6]-p[6])/STEP for p,q in zip(rows, rows[1:])):.3%}")


def comparison(svg, rows):
    """Keep B and B2 north-up, registered at turn one, with a common scale."""
    b = original("B")

    def draw(name, points):
        nonlocal svg
        data = "M" + " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
        svg, n = re.subn(f'id="{name}" d="[^"]+"', f'id="{name}" d="{data}"', svg)
        assert n == 1

    def register(line, start, end, first, second, name):
        _, x, y, *_ = line[first//STEP]
        draw(name, ((760 + 1.1*(p[1]-x), 458 - 1.1*(p[2]-y))
                    for p in line[start//STEP:end//STEP+1]))
        apex = line[second//STEP]
        return apex[1]-x, apex[2]-y

    bx, by = register(b, 2000, 3440, 2276, 2848, "previous")
    x, y = register(rows, 1592, 2912, 1868, 2380, "revision")
    assert abs(x - bx - 60) < 2 and abs(y - by) < 2
    print(f"Second bend relative to first   {x-bx:+.2f} m east   {y-by:+.2f} m north")
    for route, name in [(b, "profileB"), (rows, "profileB2")]:
        draw(name, ((90 + p[0]*0.19, 681 + (1200-p[3])*0.33) for p in route[::3]))
    return svg


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] not in ([], ["--write"]):
        sys.exit("Run python3 b2.py [--write] without -O")
    samples = alignment()
    data = csv_data(samples)
    check([tuple(map(float, line.split(","))) for line in data.splitlines()[1:]])
    drawing = HERE / "b2.svg"
    artwork = comparison(drawing.read_text(encoding="utf8"), samples)
    for path, text in [(HERE / "b2.csv", data), (drawing, artwork)]:
        if "--write" in sys.argv:
            path.write_bytes(text.encode())
        elif path.read_bytes() != text.encode():
            sys.exit(f"{path.name} differs. Run with --write and review the changes.")
