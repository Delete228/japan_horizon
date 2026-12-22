# SPDX-License-Identifier: GPL-3.0-only
"""Small GSI relief windows, Tokyo street trees and OSM vegetation for research."""

from datetime import datetime, timezone
from hashlib import sha256
from http.client import HTTPException
from io import BytesIO
import json
import math
import re
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from time import monotonic, time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import build_opener, Request
from zipfile import BadZipFile, ZipFile
import zlib

from acquire import MIB, OVERPASS, OSM_TERMS, _NoRedirect
from rail_samples import _project
from world_store import check_bounds, encode, extent


GSI = "https://cyberjapandata.gsi.go.jp/xyz/"
TILES = "https://maps.gsi.go.jp/development/ichiran.html"
TOKYO = "https://data.storage.data.metro.tokyo.lg.jp/toshiseibi/02_gairoju.zip"
CATALOG = "https://catalog.data.metro.tokyo.lg.jp/dataset/t000008d2000000024"
TREE_SHA = "a700ab4e5caa05ca706db29f2b9bb271c01fb9f4885ab98ef78c39e74c7eee52"
DEM = dict(publisher="Geospatial Information Authority of Japan", url=TILES,
           license="GSI content terms", terms="https://www.gsi.go.jp/kikakuchousei/kikakuchousei40182.html",
           credit=f"国土地理院 · GSI elevation tiles · cropped for local preview · {TILES}")
TREES = dict(publisher="Tokyo Metropolitan Government, Bureau of Urban Development",
             version="Green open data · 2026-02-02", url=CATALOG, license="CC BY",
             credit=f"Tokyo Metropolitan Government · street trees · clipped and reprojected · CC BY · {CATALOG}")
OSM = dict(publisher="OpenStreetMap contributors", url=OVERPASS, license="ODbL-1.0",
           credit=f"© OpenStreetMap contributors · ODbL 1.0 · {OSM_TERMS} · selected land cover")
ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError, HTTPException,
          struct.error, BadZipFile, zlib.error, EOFError)


def _fetch(url, limit):
    if not url.startswith((GSI, OVERPASS + "?")) and url != TOKYO:
        raise ValueError("Unexpected landscape provider")
    request = Request(url, headers={"User-Agent": "JapanHorizonWorldStore/1 (+https://github.com/Delete228/japan_horizon)"})
    with build_opener(_NoRedirect).open(request, timeout=15) as response:
        data = response.read(limit + 1)
        if response.status != 200 or not data or len(data) > limit:
            raise ValueError("Empty response or transfer limit exceeded")
        return data


def _snapshot(folder, key, url, source, online, parse, limit, **extra):
    """Publish only a complete parsed response, with independent content and source records."""
    path = folder / (key + ".json")
    old = json.loads(path.read_bytes()) if path.is_file() else None
    if old and old["url"] != url:
        raise ValueError("Snapshot URL mismatch")
    if old and "sha256" in old:
        if not re.fullmatch("[a-f0-9]{64}", old["sha256"]):
            raise ValueError("Invalid landscape digest")
        blob = folder / old["sha256"]
        if blob.stat().st_size > limit:
            raise ValueError("Landscape snapshot too large")
        data = blob.read_bytes()
        if blob.name != sha256(data).hexdigest():
            raise ValueError("Damaged landscape snapshot")
        return parse(data), old
    if not online or (old and time() - path.stat().st_mtime < 86400):
        return None, None

    folder.mkdir(parents=True, exist_ok=True)
    record = dict(source=source, url=url, retrieved=datetime.now(timezone.utc).isoformat(), **extra)
    with TemporaryDirectory(dir=folder) as tmp:
        temp = Path(tmp) / "copy"
        try:
            data = _fetch(url, limit)
        except HTTPError as exc:
            if not url.startswith(GSI) or exc.code != 404:
                raise
            exc.close()
            record["status"] = 404
            value = None
        else:
            value = parse(data)
            record["sha256"] = sha256(data).hexdigest()
            temp.write_bytes(data)
            temp.replace(folder / record["sha256"])
        temp.write_text(encode(record), encoding="utf-8")
        temp.replace(path)
    return value, record


def _png(data, *, alpha=False):
    """Decode just GSI's 256 × 256 noninterlaced RGB8 elevation or RGBA8 cover format."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Expected a PNG elevation tile")
    offset, packed = 8, bytearray()
    while offset < len(data):
        length, tag = struct.unpack_from(">I4s", data, offset)
        start = offset + 8
        end = start + length
        if zlib.crc32(data[offset+4:end]) != struct.unpack_from(">I", data, end)[0]:
            raise ValueError("Bad PNG checksum")
        if offset == 8:
            if tag != b"IHDR" or data[start:end] != struct.pack(">II5B", 256, 256, 8, 6 if alpha else 2, 0, 0, 0):
                raise ValueError("Unexpected GSI PNG format")
        elif tag == b"IDAT":
            packed.extend(data[start:end])
        elif tag == b"IEND":
            break
        offset = end + 4
    else:
        raise ValueError("Incomplete PNG")
    decoder = zlib.decompressobj()
    channels = 4 if alpha else 3
    stride = 256 * channels
    size = 256 * (stride + 1)
    rows = decoder.decompress(packed, size + 1)
    if len(rows) != size or not decoder.eof:
        raise ValueError("Wrong PNG scanline count")
    pixels = bytearray(256 * stride)
    for row in range(256):
        mode = rows[row * (stride + 1)]
        if mode > 4:
            raise ValueError("Unknown PNG filter")
        for i in range(stride):
            j = row * stride + i
            left = pixels[j-channels] if i >= channels else 0
            above = pixels[j-stride] if row else 0
            if mode == 4:  # Paeth
                corner = pixels[j-stride-channels] if row and i >= channels else 0
                a, b = abs(above - corner), abs(left - corner)
                c = abs(above + left - 2 * corner)
                delta = left if a <= b and a <= c else above if b <= c else corner
            elif mode == 3:
                delta = (left + above) // 2
            else:
                delta = left if mode == 1 else above if mode == 2 else 0
            pixels[j] = (rows[row*(stride + 1) + 1 + i] + delta) & 255
    return pixels


def _height(pixels, x, y):
    i = ((y % 256) * 256 + (x % 256)) * 3
    cm = int.from_bytes(pixels[i:i+3], "big")
    if cm == 0x800000:
        return None
    return (cm - 0x1000000 if cm > 0x800000 else cm) / 100


# Pixel coordinates at z15. Use pixel centers to bracket the requested rectangle.
WIDTH = 256 * 2**15


def _pixel(lon, lat):
    return ((lon / 360 + 0.5) * WIDTH - 0.5,
            (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * WIDTH - 0.5)


def _geo(x, y):
    return ((x + 0.5) / WIDTH * 360 - 180,
            math.degrees(math.atan(math.sinh(math.pi * (1 - 2*(y + 0.5)/WIDTH)))))


def _terrain(folder, bbox, online, warnings):
    w, s, e, n = bbox
    x0, y0 = map(math.floor, _pixel(w, n))
    x1, y1 = map(math.ceil, _pixel(e, s))
    cols, rows = x1 - x0 + 1, y1 - y0 + 1
    if max(cols, rows) > 320:
        raise ValueError("Choose a smaller elevation window")
    elevations = [None] * (cols * rows)
    tiles = {}
    used = {}
    deadline = monotonic() + 35
    for x in range(x0//256, x1//256 + 1):
        for y in range(y0//256, y1//256 + 1):
            for name, zoom in (("dem5a", 15), ("dem5b", 15), ("dem5c", 15), ("dem", 14)):
                stride = 1 << (15 - zoom)
                tile = f"{name}_png/{zoom}/{x//stride}/{y//stride}.png"
                if tile not in tiles:
                    try:
                        tiles[tile] = _snapshot(folder, tile.replace("/", "-"), GSI + tile, DEM,
                                                online and monotonic() < deadline, _png, MIB)
                    except ERRORS as exc:
                        warnings.append(f"GSI {tile} · {exc}")
                        tiles[tile] = None, None
                pixels, meta = tiles[tile]
                if pixels is None:
                    continue
                valid = 0
                for j in range(max(y0, y*256), min(y1+1, (y+1)*256)):
                    for i in range(max(x0, x*256), min(x1+1, (x+1)*256)):
                        z = _height(pixels, i//stride, j//stride)
                        if z is not None:
                            elevations[(j-y0)*cols + i-x0] = z
                            valid += 1
                if valid:
                    used[tile] = meta
                    break  # Retain no-data pixels in a partially covered tile.
    if not used:
        warnings.append("No GSI terrain samples available in this selection.")
        return {}, {}
    if None in elevations:
        warnings.append(f"GSI terrain has {elevations.count(None)} gaps, which can include water.")
    left, top = _geo(x0, y0)
    right, bottom = _geo(x1, y1)
    modes = sorted({"DEM10B" if k.startswith("dem_") else k.split("_")[0].upper() for k in used})
    spacing = 40075016.686 * math.cos(math.radians((n+s)/2)) / WIDTH
    grid = dict(bbox=[left, bottom, right, top], cols=cols, rows=rows, z_m=elevations, source="gsi-dem",
                spacing_m=round(spacing, 3), models=modes, missing=elevations.count(None))
    return grid, {"gsi-dem": dict(DEM, version=" / ".join(modes),
                                  tiles={k: v["sha256"] for k, v in used.items()})}


def _lonlat(x, y):
    """Invert the existing Zone IX projection only within the Tokyo wards."""
    lon, lat = 139 + 50/60, 36
    for _ in range(4):
        u, v = _project(lon, lat)
        lon += (x-u) / (111320 * math.cos(math.radians(lat)))
        lat += (y-v) / 110950
    return [round(lon, 9), round(lat, 9)]


def _tree_attrs(record, fields):
    attrs = {}
    for key, name in (("樹種", "species"), ("区分", "tree_class"), ("通称道路名", "street")):
        value = record[fields[key]].decode("cp932", "replace").strip()
        if value not in ("", "-", "不明"):
            attrs[name] = value
    for key, name in (("樹高m", "height_m"), ("枝張ｍ", "crown_diameter_m"), ("幹周cm", "trunk_circumference_cm")):
        value = record[fields[key]].strip()
        if value and value.strip(b"*") and 0 < float(value) < 9999:
            attrs[name] = float(value)
    return attrs


def _trees(raw, bbox):
    if sha256(raw).hexdigest() != TREE_SHA:
        raise ValueError("Tokyo street tree archive differs from the checked release")
    w, s, e, n = bbox
    east, north = zip(*(_project(x, y) for x in (w, e) for y in (s, n)))
    xmin, xmax, ymin, ymax = min(east)-1, max(east)+1, min(north)-1, max(north)+1
    found = []
    with ZipFile(BytesIO(raw)) as archive:
        stem, = [k[:-4] for k in archive.namelist() if k.endswith("_pt.shp")]
        if b"JGD_2011_Japan_Zone_9" not in archive.read(stem + ".prj"):
            raise ValueError("Unexpected street tree coordinates")
        points = archive.read(stem + ".shp")
        # This pinned point file has fixed 28-byte records. Read just the
        # relevant attribute rows in increasing order from the 304 MB DBF.
        with archive.open(stem + ".dbf") as dbf:
            count, start, stride = struct.unpack_from("<IHH", dbf.read(32), 4)
            if len(points) != 100 + 28 * count or struct.unpack_from("<i", points, 32)[0] != 1:
                raise ValueError("Unexpected point table")
            fields, offset = {}, 1
            for _ in range((start-33)//32):
                column = dbf.read(32)
                key = column[:11].split(b"\0")[0].decode("cp932")
                fields[key] = slice(offset, offset+column[16])
                offset += column[16]
            for i, (_, _, kind, x, y) in enumerate(struct.iter_unpack("<iii2d", memoryview(points)[100:])):
                if kind != 1 or not (xmin <= x <= xmax and ymin <= y <= ymax):
                    continue
                lon, lat = _lonlat(x, y)
                if w <= lon <= e and s <= lat <= n:
                    dbf.seek(start + i * stride)
                    row = dbf.read(stride)
                    if row[0:1] == b" ":
                        found.append(dict(source="tokyo-trees", id=f"tokyo-trees/20260202/{i+1}", kind="tree",
                                          paths=[[[lon, lat]]], attrs=_tree_attrs(row, fields)))
    return found


FILTERS = ('way["natural"~"^(wood|grassland|scrub|heath|wetland)$"];'
           'way["landuse"~"^(forest|grass|meadow|farmland|orchard|vineyard|allotments|plant_nursery)$"];'
           'way["leisure"~"^(park|garden)$"];node["natural"="tree"];')
FIELDS = {"farmland", "orchard", "vineyard", "allotments", "plant_nursery"}
TAGS = {"name", "name:en", "natural", "landuse", "leisure", "crop", "species", "genus",
        "leaf_type", "leaf_cycle", "wood", "trees", "height", "diameter_crown", "wetland"}


def _overlap(a, b):
    return a[0] <= b[2] and a[2] >= b[0] and a[1] <= b[3] and a[3] >= b[1]


def _parse_cover(raw, bbox):
    data = json.loads(raw)
    if "remark" in data or not isinstance(data["elements"], list):
        raise ValueError("Incomplete vegetation response")
    found = []
    for row in data["elements"]:
        tags = {k: v for k, v in row["tags"].items() if k in TAGS and isinstance(v, str)}
        cover = tags.get("natural") or tags.get("landuse") or tags.get("leisure")
        if row["type"] == "node" and cover == "tree":
            path = [[row["lon"], row["lat"]]]
            kind = "tree"
        elif row["type"] == "way" and cover:
            path = [[p["lon"], p["lat"]] for p in row["geometry"]]
            if len(path) < 4 or path[0] != path[-1]:
                continue
            kind = "field" if tags.get("landuse") in FIELDS else "vegetation"
        else:
            continue
        w, e, s, n = extent([path])
        if _overlap((w, s, e, n), bbox):
            found.append(dict(source="osm-cover", id=f"osm-cover/{row['type']}/{int(row['id'])}",
                              kind=kind, paths=[path], attrs=dict(tags, cover=cover)))
    return found, data["osm3s"]["timestamp_osm_base"]


def _cover(folder, bbox, online):
    # A buffer captures park outlines with no vertices inside the rectangle.
    w, s, e, n = bbox
    box = (round(w-.002, 7), round(s-.002, 7), round(e+.002, 7), round(n+.002, 7))
    for file in sorted(folder.glob("cover-v1-*.json")):
        cache = json.loads(file.read_bytes())
        a, b, c, d = cache["bbox"]
        if a <= w and b <= s and c >= e and d >= n:
            box = a, b, c, d
            break
    a, b, c, d = box
    query = f"[out:json][timeout:12][bbox:{b},{a},{d},{c}];({FILTERS});out geom;"
    url = OVERPASS + "?" + urlencode({"data": query})
    key = "cover-v1-" + sha256(query.encode()).hexdigest()[:20]
    rows, meta = _snapshot(folder, key, url, OSM, online, lambda raw: _parse_cover(raw, bbox),
                           8*MIB, bbox=box)
    if rows is None:
        raise ValueError("No cached coverage")
    features, version = rows
    return features, dict(OSM, version=version, sha256=meta["sha256"])


def _link_trees(trees, cover):
    """Retain both records when proximity alone cannot establish identity."""
    nearby = {}
    for tree in trees:
        x, y = tree["paths"][0][0]
        nearby.setdefault((int(x*20000), int(y*20000)), []).append(tree)
    for point in cover:
        if point["kind"] != "tree":
            continue
        x, y = point["paths"][0][0]
        matches = []
        for col in range(int(x*20000)-1, int(x*20000)+2):
            for row in range(int(y*20000)-1, int(y*20000)+2):
                for tree in nearby.get((col, row), ()):
                    u, v = tree["paths"][0][0]
                    if math.hypot((x-u)*90500, (y-v)*110950) <= 1.5:
                        matches.append(tree["id"])
        if len(matches) == 1:
            point["attrs"]["possible_match"] = matches[0]


def load(root: Path, bbox: tuple, progress, online: bool):
    """Load each layer independently so offline gaps do not block other evidence."""
    w, s, e, n = check_bounds(bbox)
    if not (122 <= w < e <= 154 and 20 <= s < n <= 46 and e-w < .015 and n-s < .01):
        raise ValueError("Expected a small selection in Japan")
    folder = root / "landscape"
    terrain, sources, warnings, trees, cover = {}, {}, [], [], []
    progress("Reading GSI terrain")
    try:
        terrain, sources = _terrain(folder, bbox, online, warnings)
    except ERRORS as error:
        warnings.append(f"GSI terrain · {error}")
    if _overlap((139.55, 35.54, 139.92, 35.82), bbox):
        progress("Reading Tokyo street trees")
        try:
            found, meta = _snapshot(folder, "trees-20260202", TOKYO, TREES, online,
                                    lambda raw: _trees(raw, bbox), 8*MIB)
            if found is None:
                raise ValueError("No cached survey")
            trees = found
            sources["tokyo-trees"] = dict(TREES, sha256=meta["sha256"])
        except ERRORS as error:
            warnings.append(f"Tokyo street trees · {error}")
    progress("Reading OpenStreetMap vegetation")
    try:
        cover, sources["osm-cover"] = _cover(folder, bbox, online)
    except ERRORS as error:
        warnings.append(f"OpenStreetMap vegetation · {error}")
    if trees:
        _link_trees(trees, cover)
    return terrain, trees + cover, sources, warnings
