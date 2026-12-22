# SPDX-License-Identifier: GPL-3.0-only
"""Coarse GLCNMO v2 context. Keep source pixels and never treat them as parcel boundaries."""

from collections import deque
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import math

import island_dem
import landscape


SOURCE = "GLCNMO v2 (2008) · GSI, Chiba University and collaborating organizations"
LEGEND = "https://maps.gsi.go.jp/legend/Legend_GLCNMO.pdf"
ZOOM = 7
# Unresolved mixtures and shrubland do not imply a specific tree or crop.
PALETTE = {
    (0, 50, 0): "evergreen_broadleaf", (60, 150, 0): "deciduous_broadleaf",
    (0, 110, 0): "evergreen_conifer", (85, 110, 25): "deciduous_conifer",
    (0, 200, 0): "mixed", (140, 190, 140): "forest", (180, 230, 100): "grass",
    (240, 100, 50): "field", (240, 110, 50): "field", (145, 50, 230): "paddy",
    (180, 255, 240): "wetland", (100, 100, 100): "bare", (200, 200, 200): "bare",
    (255, 0, 0): "urban", (255, 255, 255): "snow", (90, 220, 220): "water",
}
CLASSES = ("unknown", "sea", "water", *sorted(set(PALETTE.values()) - {"water"}))
CODES = {bytes((*rgb, 255)): CLASSES.index(label) for rgb, label in PALETTE.items()}


def _decode(raw):
    pixels = bytes(landscape._png(raw, alpha=True))
    return bytes(CODES.get(pixels[i:i+4], 0) for i in range(0, len(pixels), 4))


def index(root, online=False):
    def one(job):
        _, z, x, y = job
        tile = f"gmld_glcnmo2/{z}/{x}/{y}.png"
        _, meta = landscape._snapshot(root/"landscape", tile.replace("/", "-"),
                                      landscape.GSI+tile, SOURCE, online, _decode, landscape.MIB)
        return dict(x=x, y=y, sha256=(meta or {}).get("sha256"))
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(one, island_dem.plan(island_dem.HONSHU, ZOOM)))
    return dict(zoom=ZOOM, source=SOURCE, legend=LEGEND, tiles=rows)


def _ocean(data, width):
    """Flood from the outside. Enclosed water needs its own level, never sea level by default."""
    size = len(data)
    border = (*range(width), *range(size-width, size), *range(0, size, width),
              *range(width-1, size, width))
    queue = deque(i for i in border if data[i] == 2)
    while queue:
        i = queue.popleft()
        if data[i] != 2:
            continue
        data[i] = 1
        for j in (i-width, i+width, i-1 if i % width else i, i+1 if (i+1) % width else i):
            if 0 <= j < size and data[j] == 2:
                queue.append(j)


@lru_cache(maxsize=1)
def _mosaic(folder, rows):
    if not rows:
        return 0, 0, 0, b""
    x0, y0 = min(x for x, _, _ in rows), min(y for _, y, _ in rows)
    width = (max(x for x, _, _ in rows)-x0+1)*256
    data = bytearray(width*(max(y for _, y, _ in rows)-y0+1)*256)
    for x, y, digest in rows:
        if digest is None:
            continue
        if not isinstance(digest, str) or not island_dem.DIGEST.fullmatch(digest):
            raise ValueError("Invalid cover digest")
        pixels = _decode(island_dem._raw(folder, digest))
        for row in range(256):
            start = ((y-y0)*256+row)*width+(x-x0)*256
            data[start:start+256] = pixels[row*256:(row+1)*256]
    _ocean(data, width)
    return x0*256, y0*256, width, bytes(data)


class Cover:
    def __init__(self, root, manifest, ground, dem):
        rows = tuple((r["x"], r["y"], r["sha256"]) for r in manifest["tiles"])
        self.left, self.top, self.width, self.data = _mosaic(root/"landscape", rows)
        self.ground = ground
        self.lakes = {}
        self.estuary = set()
        self.coast = {(r["x"], r["y"]): r["sha256"] for r in dem.index["tiles"]
                      if r["z"] == 12 and r["model"] == "DEM10B"}
        self.decode = dem._pixels
        self.inlets = lru_cache(maxsize=16)(self._inlet_tile)

    def _inlet_tile(self, tx, ty):
        """Follow connected DEM voids from open sea across a fixed halo, independent of view."""
        reach = 384  # At most ~12 km at z12. No wrap or crossing an absent tile.
        width = 256+2*reach
        cells = bytearray(width*width)
        queue = deque()
        # One z7 cover pixel represents 32 x 32 cells at z12.
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                digest = self.coast.get((tx+dx, ty+dy))
                if not digest:
                    continue
                pixels = self.decode(digest)
                for row in range(max(0, -dy*256-reach), min(256, 256+reach-dy*256)):
                    start = ((ty+dy)*256+row)//32-self.top
                    if not 0 <= start*self.width < len(self.data):
                        continue
                    base = (row+reach+dy*256)*width+reach+dx*256
                    for col in range(max(0, -dx*256-reach), min(256, 256+reach-dx*256)):
                        x = ((tx+dx)*256+col)//32-self.left
                        if not 0 <= x < self.width:
                            continue
                        k = 3*(256*row+col)
                        if pixels[k] != 128 or pixels[k+1] or pixels[k+2]:
                            continue
                        i = base+col
                        if self.data[start*self.width+x] == 1:
                            cells[i] = 2
                            queue.append(i)
                        else:
                            cells[i] = 1
        for _ in range(reach):
            if not queue:
                break
            for _ in range(len(queue)):
                i = queue.popleft()
                for j in (i-width, i+width, i-1 if i % width else i, i+1 if (i+1) % width else i):
                    if 0 <= j < len(cells) and cells[j] == 1:
                        cells[j] = 2
                        queue.append(j)
        return b"".join(cells[j*width+reach:j*width+reach+256] for j in range(reach, reach+256))

    def _inlet(self, u, v):
        x, y = int(u*8192), int(v*8192)
        tile = x//256, y//256
        if tile not in self.coast:
            return False
        pixels = self.inlets(*tile)
        col, row = x % 256, y % 256
        i = row*256+col
        # Allow at most one coarse cell of disagreement on an observed fine shoreline.
        return pixels[i] == 2 or (0 < col < 255 and 0 < row < 255 and
                                    any(pixels[k] == 2 for k in (i-1, i+1, i-256, i+256)))

    def _lake(self, start):
        if start in self.lakes:
            return self.lakes[start]
        group, border, queue = {start}, set(), [start]
        w, length = self.width, len(self.data)
        while queue:
            i = queue.pop()
            for j in (i-w, i+w, i-1 if i % w else i, i+1 if (i+1) % w else i):
                if not 0 <= j < length:
                    continue
                if self.data[j] == 2:
                    if j not in group:
                        queue.append(j)
                        group.add(j)
                elif self.data[j] > 2:
                    border.add(j)
        # The coarse mask can cut a port off from the ocean. If the finer
        # voids connect it to the sea, keep measured land inside that port dry.
        if any(self._inlet((i % w+self.left+.5)/256, (i//w+self.top+.5)/256) for i in group):
            self.estuary.update(group)
            self.lakes.update(dict.fromkeys(group, None))
            return None
        # A single level per enclosed body. Only indicative at this scale.
        heights = []
        n = 256 << ZOOM
        probes = sorted(border)
        for k in range(min(24, len(probes))):
            y, x = divmod(probes[k*len(probes)//min(24, len(probes))], w)
            lon = (x+self.left+.5)/n*360-180
            lat = math.degrees(math.atan(math.sinh(math.pi*(1-2*(self.top+y+.5)/n))))
            z = self.ground(lon, lat)
            if z is not None:
                heights.append(z)
        level = sorted(heights)[len(heights)//10] if len(heights) >= 3 else None
        self.lakes.update(dict.fromkeys(group, level))
        return level

    def apply(self, lon, lat, z, surface, *, surveyed=True):
        if surface["water"] or surface["cover_id"] or surface["island"]:
            return
        u, v = island_dem._xy(lon, lat, ZOOM)
        x, y, w = int(u*256)-self.left, int(v*256)-self.top, self.width
        i = y*w+x
        if not (0 <= x < w and 0 <= i < len(self.data)):
            return
        label = CLASSES[self.data[i]]
        # A valid ground cell wins over coarse coastal water even below sea level.
        if z is None and (label == "sea" or (surveyed and label not in ("unknown", "water")
                and 0 < x < w-1 and w <= i < len(self.data)-w
                and any(self.data[j] == 1 for j in (i-1, i+1, i-w, i+w)))):
            surface.update(water="sea", level_m=0., level_basis="sea", water_id="glcnmo2")
        elif z is None and surveyed and self._inlet(u, v):
            surface.update(water="sea", level_m=0., level_basis="estimated", water_id="dem_inlet")
        elif label == "water":
            level = self._lake(i)
            if i in self.estuary:
                if z is None:
                    surface.update(water="sea", level_m=0., level_basis="estimated", water_id="dem_inlet")
            elif z is None or (level is not None and z <= level):
                surface.update(water="water", level_m=level, water_id="glcnmo2",
                               level_basis="estimated" if level is not None else None)
        elif label not in ("sea", "unknown"):
            surface.update(cover=label, cover_id="glcnmo2")
