#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Build the original Haruna road experiment using only the standard library."""

from math import atan2, cos, degrees, hypot, radians, sin
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent

# Plan length in meters, signed heading change in degrees. Left is positive.
UPPER = [(536, 0), (352, 32), (108, 0), (300, -61), (160, 0), (252, 87),
         (68, 0), (224, -58)]
TRIAL = {
    "A": [(160, 0), (144, 180), (344, 0), (144, -180), (344, 0), (144, 180), (160, 0)],
    "B": [(176, 0), (200, 180), (424, 0), (96, -180), (328, 0), (136, 180), (80, 0)],
}
LOWER = [(172, -152), (220, 0), (268, 62), (152, 0), (300, -96), (196, 0),
         (376, 58), (80, 0), (168, -114), (64, 0), (236, 137), (92, 0),
         (352, -65), (124, 0), (268, 43), (224, 0)]

# Continuous signed percent grade at horizontal stations in meters.
GRADES = [(0, -1), (360, -2), (800, -7), (1260, -8), (1760, -5),
          (2080, -9), (2280, -6), (2580, -10), (2792, -6), (3092, -9),
          (3280, -5), (3620, -7), (3832, -2), (4140, -2), (4640, -8),
          (5060, -9), (5480, -5), (5800, -9), (6180, -6), (6800, -2)]


def profile(station):
    h = 1160.
    for (s, g), (t, end) in zip(GRADES, GRADES[1:]):
        run = min(t, station) - s
        slope = g + (end - g) * run / (t - s)
        h += run * (g + slope) / 200
        if station <= t:
            return h, slope
    raise ValueError("Missing grade")


def turn(t):
    # Normalized heading integral of a trapezoidal curvature profile.
    if t > 0.5:
        return 1 - turn(1 - t)
    return (4*t*t if t < 0.125 else t - 0.0625) / 0.875


def alignment(variant):
    x = y = heading = s = 0
    rows = []
    for length, angle in UPPER + TRIAL[variant] + LOWER:
        assert length % 4 == 0
        assert not angle or length * 0.875 / abs(radians(angle)) >= 26
        for offset in range(0, length, 4):
            def angle_at(u):
                return heading + radians(angle) * turn((offset + u) / length)
            rows.append((s, x, y, *profile(s), degrees(angle_at(0))))
            # Midpoint quadrature, 125 mm working intervals.
            for j in range(32):
                a = angle_at((j + 0.5) / 8)
                x += cos(a) / 8
                y += sin(a) / 8
            s += 4
        heading += radians(angle)
    rows.append((s, x, y, *profile(s), degrees(heading)))
    return rows


def check(a, b):
    assert len(a) == len(b) == 1684
    for p, q in zip(a, b):
        if p[0] <= 2000 or p[0] >= 3440:
            assert all(abs(u-v) < 0.0001 for u, v in zip(p, q)), (p, q)
        assert p[3:5] == q[3:5]

    for label, rows in zip("AB", (a, b)):
        rates = []
        for p, q in zip(rows, rows[1:]):
            s, x, y, h, g, angle = p
            assert q[0]-s == 4 and 3.99 < hypot(q[1]-x, q[2]-y) <= 4.00001
            assert abs(q[3]-h - (g+q[4])*0.02) < 0.00001
            bearing = atan2(q[2]-y, q[1]-x)
            mean = radians((angle + q[5]) / 2)
            assert cos(bearing - mean) > 0.99998
            rates.append(radians(q[5]-angle)/4)
        assert 1/max(map(abs, rates)) >= 26
        assert max(abs(u-v) for u, v in zip(rates, rates[1:])) < 0.013
        assert max(abs(p[4]) for p in rows) <= 10
        # Every point on a chord is at most 2 m from a sample. Reject
        # nonlocal pairs within 4 m of the 8 m pavement width, plus margin.
        for i, p in enumerate(rows):
            for q in rows[i+4:]:
                assert (p[1]-q[1])**2 + (p[2]-q[2])**2 > 14**2, (p, q)
        print(f"{label}   {rows[-1][0]} m   drop {rows[0][3]-rows[-1][3]:.1f} m   "
              f"minimum radius {1/max(map(abs, rates)):.2f} m   max grade {min(p[4] for p in rows):.1f}%")


def csv_data(a, b):
    lines = ["variant,station_m,east_m,north_m,elevation_m,grade_pct,heading_deg"]
    for variant, rows in zip("AB", (a, b)):
        for s, x, y, h, g, angle in rows:
            lines.append(f"{variant},{s},{x:.4f},{y:.4f},{h:.4f},{g:.4f},{angle:.5f}")
    return "\n".join(lines) + "\n"


def plan(svg, a, b):
    # The surrounding cartography and callouts are hand-drawn in pass.svg.
    # Rebuild the five measured paths without rewriting the artwork.
    def path(name, rows, project):
        nonlocal svg
        points = [project(*p[:4]) for p in rows]
        data = "M" + " ".join(f"{u:.1f},{v:.1f}" for u, v in points)
        svg, changes = re.subn(f'id="{name}" d="[^"]*"', f'id="{name}" d="{data}"', svg)
        assert changes == 1

    def route(s, x, y, h):
        return 75 + 0.193*x, 608 - 0.193*y

    path("descent", b[::3], route)
    path("switchbacks", b[500:861], route)
    for name, rows, base in [("control", a, 377), ("test", b, 618)]:
        path(name, rows[500:861], lambda s, x, y, h: (963+0.6*(x-1480), base-0.6*(y-299)))
    path("profile", a[::3], lambda s, x, y, h: (75+s*1254/6732, 753+0.32*(1160-h)))
    return svg


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] not in ([], ["--write"]):
        sys.exit("Run python3 study.py [--write] without -O")
    a, b = alignment("A"), alignment("B")
    check(a, b)
    drawing = HERE / "pass.svg"
    for file, content in [(HERE / "centerline.csv", csv_data(a, b)),
                          (drawing, plan(drawing.read_text(encoding="utf8"), a, b))]:
        if "--write" in sys.argv:
            file.write_bytes(content.encode())
        elif file.read_bytes() != content.encode():
            sys.exit(f"{file.name} differs. Run with --write and review the changes.")
