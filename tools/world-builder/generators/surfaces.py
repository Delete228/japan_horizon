"""Building-local meters. Plan coordinates are right, depth. GLB uses right, up, -depth."""

from dataclasses import dataclass
from math import hypot

from records import edges, rings

EPS = 1e-7


@dataclass(frozen=True)
class Edge:
    """Right-handed wall frame. The first vertex is the bottom left corner."""

    start: tuple
    dx: float
    dd: float
    width: float

    @classmethod
    def between(cls, a, b):
        x, d = b[0] - a[0], b[1] - a[1]
        length = hypot(x, d)
        return cls(a, x / length, d / length, length)

    @classmethod
    def of(cls, part, i):
        ring = part["outer_m"]
        return cls.between(ring[i % len(ring)], ring[(i + 1) % len(ring)])

    @property
    def tangent(self):
        return self.dx, 0, -self.dd

    @property
    def normal(self):
        return self.dd, 0, self.dx

    def point(self, x, y, out=0):
        return (
            self.start[0] + x * self.dx + out * self.dd,
            y,
            -self.start[1] - x * self.dd + out * self.dx,
        )

    def local(self, p):
        x, d = p[0] - self.start[0], p[1] - self.start[1]
        return x * self.dx + d * self.dd, x * self.dd - d * self.dx

    def corners(self, rect, depth, back=0):
        lo, y, hi, top = rect
        return [
            self.point(x, h, z)
            for h in (y, top)
            for x, z in ((lo, back), (hi, back), (hi, depth), (lo, depth))
        ]

    def quad(self, mesh, rect, material, tint="#FFFFFF", out=0, tile=False):
        left, bottom, right, top = rect
        uv = (
            [
                (x / 2, -y / 2)
                for x, y in ((left, bottom), (right, bottom), (right, top), (left, top))
            ]
            if tile
            else None
        )
        mesh.quad(
            self.point(left, bottom, out),
            self.point(right, bottom, out),
            self.point(right, top, out),
            self.point(left, top, out),
            material,
            tint,
            uv,
        )

    def fill(self, mesh, rect, material, tint, holes=(), out=0):
        """Partition a wall into horizontal strips. Both cuts and UVs use wall coordinates."""
        left, bottom, right, top = rect
        cuts = {bottom, top}
        for _, y0, _, y1 in holes:
            cuts.update(y for y in (y0, y1) if bottom < y < top)
        ys = sorted(cuts)
        for y0, y1 in zip(ys, ys[1:]):
            if y1 - y0 < EPS:
                continue
            leftmost = left
            spans = sorted((l, r) for l, b, r, t in holes if b < y1 - EPS and t > y0 + EPS)
            for l, r in spans + [(right, right)]:
                if min(l, right) > leftmost + EPS:
                    self.quad(mesh, (leftmost, y0, min(l, right), y1), material, tint, out, True)
                leftmost = max(leftmost, r)
                if leftmost >= right:
                    break

    def block(self, mesh, rect, back, front, material, tint):
        """Oriented trim box. Leave the hidden face at the mounting plane open."""
        l, b, r, t = rect
        self.quad(mesh, rect, material, tint, front, True)
        p = self.point
        mesh.quad(p(l, t, front), p(r, t, front), p(r, t, back), p(l, t, back), material, tint)
        mesh.quad(p(l, b, back), p(r, b, back), p(r, b, front), p(l, b, front), material, tint)
        mesh.quad(p(l, b, back), p(l, b, front), p(l, t, front), p(l, t, back), material, tint)
        mesh.quad(p(r, b, front), p(r, b, back), p(r, t, back), p(r, t, front), material, tint)

    def hidden(self, part, parts):
        """Cut away only the coincident portions of adjacent parts."""
        for other in parts:
            if other is part:
                continue
            y0 = max(part["base_m"], other["base_m"])
            y1 = min(p["base_m"] + p["height_m"] for p in (part, other))
            if y1 - y0 < EPS:
                continue
            for ring in rings(other):
                for a, b in edges(ring):
                    right, az = self.local(a)
                    left, bz = self.local(b)
                    if abs(az) < EPS and abs(bz) < EPS:
                        if min(right, self.width) > max(0, left) + EPS:
                            yield max(0, left), y0, min(self.width, right), y1


def overlaps(a, b):
    return min(a[2], b[2]) > max(a[0], b[0]) + EPS and min(a[3], b[3]) > max(a[1], b[1]) + EPS


def top_faces(mesh, part, parts, y, material, tint, *, underside=False):
    """Partition a horizontal face at every change in edge order.

    Between consecutive right coordinates, every boundary is linear. Each inside
    interval becomes a trapezoid, including those beside a hole or a setback.
    """
    covered = [
        p
        for p in parts
        if p is not part and abs(p["base_m"] + (p["height_m"] if underside else 0) - y) < EPS
    ]
    lines, cuts = [], set()
    for index, shape in enumerate([part, *covered]):
        for ring in rings(shape):
            for a, b in edges(ring):
                cuts.add(a[0])
                if a[0] == b[0]:
                    continue
                slope = (b[1] - a[1]) / (b[0] - a[0])
                offset = a[1] - slope * a[0]
                start, end = sorted((a[0], b[0]))
                # Edges of the same valid polygon never cross.
                if index:
                    for lo, hi, m, c, i in lines:
                        if i != index and m != slope:
                            cross = (offset - c) / (m - slope)
                            if max(start, lo) < cross < min(end, hi):
                                cuts.add(cross)
                lines.append((start, end, slope, offset, index))
    grid = sorted(cuts)
    for x0, x1 in zip(grid, grid[1:]):
        if x1 - x0 < EPS:
            continue
        mid = (x0 + x1) / 2
        hits = sorted((m * mid + c, m, c, i) for lo, hi, m, c, i in lines if lo < mid < hi)
        inside = set()
        for (_, m, c, i), (_, n, d, _) in zip(hits, hits[1:]):
            inside.symmetric_difference_update((i,))
            if inside != {0}:
                continue
            a, b = (x0, y, -m * x0 - c), (x1, y, -m * x1 - c)
            e, f = (x1, y, -n * x1 - d), (x0, y, -n * x0 - d)
            for tri in ((a, b, e), (e, f, a)):
                if abs(tri[2][2] - tri[1][2]) > EPS:
                    if underside:
                        tri = tri[::-1]
                    mesh.tri(*tri, material, tint, [(x / 2, z / 2) for x, _, z in tri])
