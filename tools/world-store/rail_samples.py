# SPDX-License-Identifier: GPL-3.0-only
"""Sample Tokyo's 2024 airborne returns at elevated crossings in Akihabara."""

from collections import defaultdict
from contextlib import ExitStack
from datetime import datetime, timezone
from http.client import HTTPException
import json
import math
from pathlib import Path
from statistics import median
import struct
from tempfile import TemporaryDirectory
from time import monotonic
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile

from world_store import digest_file


BASE = "https://japan-pointcloud.s3.ap-northeast-1.amazonaws.com/Tokyo/2024/01/LP/Original/LAS/09/LD/18/"
# West and south bounds (m), archive bytes, SHA-256. Only pinned pilot sheets.
TILES = {
    "09LD1815": (-6000, -33600, 104481288, "80594ec9c6d4f0c5df9ec71b1f42cbde82972a931226958a29de21d152652a0b"),
    "09LD1816": (-5600, -33600, 122012545, "c471e319c3345bf2bfe8168438c5f356af9783119df8c00c2249afc5b1103178"),
    "09LD1825": (-6000, -33900, 109410459, "929f46896f1734fe1928307660c3c36aae952df99454fb3db26044ee7088ec88"),
    "09LD1826": (-5600, -33900, 107123961, "bd5eb8bc5178e78814b5b2a121dacee0972efcadb141a89bdd7704ade3bf5efe"),
}
RADIUS_MM = 1500
CELL_MM = 5000
SHEET_WIDTH_MM = 400000
SHEET_HEIGHT_MM = 300000
HALF_LENGTH_MM = 20000
HALF_WIDTH_MM = 1000
LAS = struct.Struct("<iii22x")
POINT = struct.Struct("<HHi")  # East and north within a cell, absolute elevation. All in mm.


def _project(lon, lat):
    """GRS80 transverse Mercator near the zone IX origin, in LAS east/north order."""
    phi = math.radians(lat)
    f = 1 / 298.257222101
    e = f * (2 - f)

    def arc(p):
        return 6378137 * (
            (1 - e/4 - 3*e**2/64 - 5*e**3/256) * p
            - (3*e/8 + 3*e**2/32 + 45*e**3/1024) * math.sin(2*p)
            + (15*e**2/256 + 45*e**3/1024) * math.sin(4*p)
            - 35*e**3/3072 * math.sin(6*p)
        )

    a = math.radians(lon - (139 + 50/60)) * math.cos(phi)
    n = 6378137 / math.sqrt(1 - e * math.sin(phi)**2)
    t = math.tan(phi)
    c = e / (1 - e) * math.cos(phi)**2
    east = n * (a + (1 - t*t + c) * a**3 / 6)
    north = arc(phi) - arc(math.radians(36)) + n*t * (a*a/2 + (5 - t*t + 9*c + 4*c*c)*a**4/24)
    return east * 0.9999, north * 0.9999


def _index(source, output, tile):
    """Bin just the XYZ returns of these verified LAS 1.2 format 3 sheets."""
    west, south, _, digest = TILES[tile]
    bins = defaultdict(bytearray)
    with ZipFile(source) as raw, raw.open(tile + ".las") as las:
        header = las.read(227)
        if (header[:4] != b"LASF" or header[24:26] != b"\x01\x02"
                or struct.unpack_from("<BH", header, 104) != (3, LAS.size)
                or struct.unpack_from("<6d", header, 131) != (0.001,)*3 + (0,)*3):
            raise ValueError("Unexpected LAS header")
        offset = struct.unpack_from("<I", header, 96)[0]
        count = struct.unpack_from("<I", header, 107)[0]
        if raw.getinfo(tile + ".las").file_size != offset + count * LAS.size:
            raise ValueError("LAS size mismatch")
        las.seek(offset)
        for block in iter(lambda: las.read(LAS.size * 65536), b""):
            for x, y, z in LAS.iter_unpack(block):
                col, dx = divmod(x - west * 1000, CELL_MM)
                row, dy = divmod(y - south * 1000, CELL_MM)
                bins[col, row].extend(POINT.pack(dx, dy, z))

    provenance = {
        "source": BASE + tile + ".zip",
        "sha256": digest,
        "publisher": "Tokyo Metropolitan Government",
        "dataset": "https://catalog.data.metro.tokyo.lg.jp/dataset/t000029d0000000024",
        "mirror": "https://registry.opendata.aws/japan_pointcloud/",
        "license": "https://creativecommons.org/licenses/by/4.0/",
        "accessed_utc": datetime.now(timezone.utc).date().isoformat(),
        "changes": "Binned 2024 release LAS coordinates for local airborne elevation samples",
    }
    with ZipFile(output, "w") as index:
        index.writestr("source.json", json.dumps(provenance))
        for (col, row), data in bins.items():
            index.writestr(f"{col}-{row}", data)


def _index_path(folder, tile):
    return folder / f"{tile}-{TILES[tile][3][:12]}-v1.cells.zip"


def _cache(folder, tile, download, progress):
    _, _, size, digest = TILES[tile]
    archive = folder / (tile + ".zip")
    index = _index_path(folder, tile)
    if index.exists():
        return index
    if not download and not archive.exists():
        return None
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as tmp:
        if not archive.exists():
            progress(f"Downloading Tokyo LiDAR {tile} ({size / 1e6:.0f} MB)")
            part = Path(tmp) / "source"
            deadline = monotonic() + 240
            with urlopen(BASE + tile + ".zip", timeout=20) as response, part.open("wb") as stream:
                for block in iter(lambda: response.read(1024 * 512), b""):
                    if stream.tell() + len(block) > size or monotonic() > deadline:
                        raise ValueError("Download limit exceeded")
                    stream.write(block)
        else:
            part = archive
        if part.stat().st_size != size or digest_file(part) != digest:
            raise ValueError("LAS archive does not match the pinned release")
        if part != archive:
            part.replace(archive)
        progress(f"Indexing Tokyo LiDAR {tile}")
        derived = Path(tmp) / "index"
        _index(archive, derived, tile)
        derived.replace(index)
    return index


def cover(root: Path, bbox: tuple, progress, download=False) -> list[str]:
    """Ensure the pilot sheets touching the requested window are available."""
    w, s, e, n = bbox
    if e < 139.76 or w > 139.78 or n < 35.69 or s > 35.71:
        return []
    corners = [_project(x, y) for x in (w, e) for y in (s, n)]
    xs, ys = zip(*corners)
    warnings = []
    for tile, (west, south, _, _) in TILES.items():
        if (max(xs) < west or min(xs) > west + SHEET_WIDTH_MM / 1000 or
                max(ys) < south or min(ys) > south + SHEET_HEIGHT_MM / 1000):
            continue
        try:
            path = _cache(root / "tokyo-lidar", tile, download, progress)
            if path is None:
                warnings.append(f"Tokyo LiDAR {tile} is missing from the offline cache")
        except (OSError, HTTPException, BadZipFile, ValueError, struct.error, KeyError) as exc:
            warnings.append(f"Tokyo LiDAR {tile} unavailable ({exc})")
    return warnings


def _sample(index, tile, east, north, preview=True):
    """Return a dominant local band, leaving mixed heights unresolved."""
    returns = []
    for col in range((east - RADIUS_MM) // CELL_MM, (east + RADIUS_MM) // CELL_MM + 1):
        for row in range((north - RADIUS_MM) // CELL_MM, (north + RADIUS_MM) // CELL_MM + 1):
            try:
                data = index.read(f"{col}-{row}")
            except KeyError:
                continue
            x0 = col * CELL_MM - east
            y0 = row * CELL_MM - north
            for x, y, z in POINT.iter_unpack(data):
                dx, dy = x0 + x, y0 + y
                if dx*dx + dy*dy <= RADIUS_MM**2:
                    returns.append((dx, dy, z))
    if len(returns) < 20:
        return None
    zs = [p[2] for p in returns]
    center = median(zs)
    band = [z for z in zs if abs(z - center) <= 250]
    if len(band) < 0.65 * len(zs):
        return None
    # Flag narrow support such as a single cable. A broad band can still be a roof.
    quadrants = [0] * 4
    for dx, dy, z in returns:
        if abs(dx) >= 350 and abs(dy) >= 350 and abs(z - center) <= 250:
            quadrants[(dx > 0) + 2 * (dy > 0)] += 1
    distributed = sum(count >= 4 for count in quadrants) >= 3
    # Include outliers so a visually convincing band remains open to inspection.
    size = min(80, len(returns)) if preview else 0
    samples = [[v / 1000 for v in returns[i * len(returns) // size]] for i in range(size)]
    return {"tile": tile, "z_m": round(median(band) / 1000, 2),
            "count": len(band), "total": len(zs), "samples": samples, "distributed": distributed}


def enrich(root: Path, crossings: list, progress=print, download=False) -> list[str]:
    """Attach airborne evidence to elevated candidates only. No network by default."""
    warnings = []
    requests = defaultdict(list)
    for crossing in crossings:
        crossing.pop("lidar", None)
        lon, lat = crossing["lon"], crossing["lat"]
        if not (139.76 <= lon <= 139.78 and 35.69 <= lat <= 35.71):
            continue
        x, y = _project(lon, lat)
        for tile, (west, south, _, _) in TILES.items():
            east, north = round((x - west) * 1000), round((y - south) * 1000)
            if "axis" in crossing:
                ux, uy = crossing["axis"]
                dx = HALF_LENGTH_MM * abs(ux) + HALF_WIDTH_MM * abs(uy)
                dy = HALF_LENGTH_MM * abs(uy) + HALF_WIDTH_MM * abs(ux)
                if (-dx <= east <= SHEET_WIDTH_MM + dx and
                        -dy <= north <= SHEET_HEIGHT_MM + dy):
                    requests.setdefault(tile, [])  # A strip can reach a neighboring sheet.
            if (crossing.get("kind", "elevated") == "elevated"
                    and RADIUS_MM <= east < SHEET_WIDTH_MM - RADIUS_MM
                    and RADIUS_MM <= north < SHEET_HEIGHT_MM - RADIUS_MM):
                requests[tile].append((crossing, east, north))
    for tile, points in requests.items():
        try:
            path = _cache(root / "tokyo-lidar", tile, download, progress)
            if path is None:
                continue
            with ZipFile(path) as index:
                for crossing, east, north in points:
                    observation = _sample(index, tile, east, north)
                    if observation:
                        crossing["lidar"] = observation
        except (OSError, HTTPException, BadZipFile, ValueError, struct.error, KeyError) as exc:
            warnings.append(f"Tokyo LiDAR {tile} unavailable ({exc})")
    return warnings


def _strip(index, east, north, ux, uy):
    """Read a 40 × 2 m section, culling whole 5 m cells before testing returns."""
    def cells(origin, radius, extent):
        start = max(0, math.floor((origin - radius) / CELL_MM))
        end = min(extent // CELL_MM, math.floor((origin + radius) / CELL_MM) + 1)
        return range(start, end)

    dx = HALF_LENGTH_MM * abs(ux) + HALF_WIDTH_MM * abs(uy)
    dy = HALF_LENGTH_MM * abs(uy) + HALF_WIDTH_MM * abs(ux)
    reach = HALF_WIDTH_MM + CELL_MM / 2 * (abs(ux) + abs(uy))
    for col in cells(east, dx, SHEET_WIDTH_MM):
        for row in cells(north, dy, SHEET_HEIGHT_MM):
            x0, y0 = col * CELL_MM - east, row * CELL_MM - north
            if abs((x0 + CELL_MM / 2) * uy - (y0 + CELL_MM / 2) * ux) > reach:
                continue
            try:
                data = index.read(f"{col}-{row}")
            except KeyError:
                continue
            for x, y, z in POINT.iter_unpack(data):
                x += x0
                y += y0
                if abs(x * uy - y * ux) <= HALF_WIDTH_MM:
                    along = x * ux + y * uy
                    if abs(along) <= HALF_LENGTH_MM:
                        yield along, z


def profile(root: Path, points: list, bbox: tuple) -> list[str]:
    """Attach sampled airborne sections along local street or rail axes, cache only."""
    w, s, e, n = bbox
    selected = []
    for p in points:
        p.pop("profile", None)
        if p["kind"] not in ("elevated", "tracks") or "axis" not in p:
            continue
        x, y = p["lon"], p["lat"]
        if w <= x <= e and s <= y <= n and 139.76 <= x <= 139.78 and 35.69 <= y <= 35.71:
            selected.append(p)
    if not selected:
        return []
    warnings = []
    with ExitStack() as files:
        sheets = {}
        for tile, (west, south, _, _) in TILES.items():
            path = _index_path(root / "tokyo-lidar", tile)
            try:
                if path.exists():
                    sheets[tile] = (west, south, files.enter_context(ZipFile(path)))
            except (OSError, BadZipFile) as exc:
                warnings.append(f"Tokyo LiDAR {tile} unavailable ({exc})")
        for p in selected:
            x, y = _project(p["lon"], p["lat"])
            ux, uy = p["axis"]
            samples = []
            for tile, (west, south, index) in list(sheets.items()):
                east, north = round((x - west) * 1000), round((y - south) * 1000)
                try:
                    samples.extend(_strip(index, east, north, ux, uy))
                except (OSError, BadZipFile, struct.error) as exc:
                    warnings.append(f"Tokyo LiDAR {tile} unavailable ({exc})")
                    del sheets[tile]
            if samples:
                samples.sort()
                if len(samples) > 350:
                    samples = [samples[i * (len(samples) - 1) // 349] for i in range(350)]
                p["profile"] = [[round(d / 1000, 3), z / 1000] for d, z in samples]
    return warnings
