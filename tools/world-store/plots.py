# SPDX-License-Identifier: GPL-3.0-only
"""Public-coordinate parcel hints and agricultural land-use polygons for local review."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
import gzip
from hashlib import sha256
from http.client import HTTPException
import json
import math
from pathlib import Path
import re
import sqlite3
from time import monotonic
from urllib.error import HTTPError
from urllib.request import Request, build_opener
import zlib

from acquire import ASSETS, MIB, PLATEAU_TERMS, _NoRedirect
from world_store import check_bounds, encode, extent


GSI = "https://mreversegeocoder.gsi.go.jp/reverse-geocoder/LonLatToAddress?"
CKAN = "https://www.geospatial.jp/ckan/"
AIGID = "https://gsic-opendata.s3.ap-northeast-1.amazonaws.com/aigid/aigid-moj/"
MVT = "https://api.plateauview.mlit.go.jp/datacatalog/mvt/"
MAFF = "https://www.maff.go.jp/j/tokei/porigon/"
ERRORS = (OSError, HTTPException, ValueError, IndexError, TypeError, KeyError,
          AttributeError, sqlite3.Error, OverflowError, EOFError, zlib.error, RecursionError)
CLASSES = {"201": "paddy", "202": "upland", "260": "unknown"}
MAX_FEATURES = 5000


def _connect(root):
    folder = root / "plots"
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(folder / "index.sqlite3")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS sources (key TEXT PRIMARY KEY, metadata TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS city (point TEXT PRIMARY KEY, code TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS shapes (
            row_id INTEGER PRIMARY KEY, source TEXT, feature TEXT);
        CREATE VIRTUAL TABLE IF NOT EXISTS bounds USING rtree(row_id, west, east, south, north);
    """)
    return db


class _Fetch:
    def __init__(self):
        self.left = 80 * MIB
        self.end = monotonic() + 90

    def get(self, url, limit):
        limit = min(limit, self.left)
        if not url.startswith((GSI, CKAN, AIGID, MVT, ASSETS)):
            raise ValueError("Unexpected plot provider")
        if limit <= 0 or monotonic() >= self.end:
            raise ValueError("Plot request budget reached")
        request = Request(url, headers={"User-Agent": "JapanHorizonWorldStore/1",
                                        "Accept-Encoding": "gzip"})
        with build_opener(_NoRedirect).open(request, timeout=12) as response:
            if int(response.headers.get("Content-Length", "0")) > limit:
                raise ValueError("Oversized plot response")
            reader = response
            if response.headers.get("Content-Encoding") == "gzip":
                reader = gzip.GzipFile(fileobj=response)
            data = bytearray()
            while len(data) <= limit:
                if monotonic() >= self.end:
                    raise ValueError("Plot request timed out")
                block = reader.read(min(MIB, limit + 1 - len(data)))
                if not block:
                    break
                self.left -= len(block)
                data.extend(block)
            if response.status != 200 or not data or len(data) > limit:
                raise ValueError("Empty or oversized plot response")
            return data


def _today():
    return datetime.now(timezone.utc).date().isoformat()


def _source(db, key):
    row = db.execute("SELECT metadata FROM sources WHERE key=?", (key,)).fetchone()
    return json.loads(row[0]) if row else None


def _save(db, source, metadata, raw, records):
    """Keep normalized, non-personal geometry plus source URL, date and digest."""
    metadata.update(sha256=sha256(raw).hexdigest(), retrieved=_today(), bytes=len(raw))
    with db:
        db.execute("INSERT INTO sources VALUES(?,?)", (source, encode(metadata)))
        for kind, fid, paths, attrs in records:
            bounds = extent(paths)
            if not (122 <= bounds[0] < bounds[1] <= 154 and 20 <= bounds[2] < bounds[3] <= 46):
                raise ValueError("Expected Japanese geographic coordinates")
            item = dict(source=source, id=f"{source}/{fid}", kind=kind, paths=paths, attrs=attrs)
            row = db.execute("INSERT INTO shapes(source,feature) VALUES(?,?)", (source, encode(item)))
            db.execute("INSERT INTO bounds VALUES(?,?,?,?,?)", (row.lastrowid, *bounds))


def _geojson(raw, city=None):
    data = json.loads(raw)
    crs = data.get("crs", {}).get("properties", {}).get("name", "CRS84")
    if data["type"] != "FeatureCollection" or not crs.endswith(("CRS84", "4326")):
        raise ValueError("Expected geographic GeoJSON in longitude, latitude order")
    for feature in data["features"]:
        fields, geo = feature["properties"], feature["geometry"]
        if not geo or geo["type"] not in ("Polygon", "MultiPolygon"):
            continue
        parts = geo["coordinates"] if geo["type"] == "MultiPolygon" else [geo["coordinates"]]
        paths = [part[0] for part in parts if part]
        if not paths or any(len(p) < 4 or p[0] != p[-1] for p in paths):
            raise ValueError("Missing closed plot ring")
        if city:
            if not re.fullmatch(r"公共座標[0-9]+系", str(fields.get("座標系", ""))):
                continue
            # The same parcel ID can occur on many different map sheets.
            ref = encode([city, fields["地図名"], fields["ID"]])
            attrs = dict(municipality=city, geometry="Public-coordinate parcel outline")
            yield "parcel", sha256(ref.encode()).hexdigest()[:24], paths, attrs
        else:
            # Only local, cleared MAFF extracts. Never use another file's identifier fields.
            code = str(fields["land_type"])
            attrs = dict(land_type={"100": "paddy", "200": "upland"}.get(code, "unknown"),
                         geometry="MAFF field outline")
            if not re.fullmatch(r"[a-fA-F0-9-]{32,36}", fields["polygon_uuid"]):
                raise ValueError("Expected MAFF polygon_uuid")
            yield "field", fields["polygon_uuid"], paths, attrs


def import_maff(root, path, version, license_name):
    if path.stat().st_size > 48 * MIB or not version.strip() or not license_name.strip():
        raise ValueError("Provide a cleared MAFF extract up to 48 MiB with its version and license")
    raw = path.read_bytes()
    key = "maff-" + sha256(raw).hexdigest()[:16]
    metadata = dict(url=MAFF, publisher="Ministry of Agriculture, Forestry and Fisheries",
                    version=version, license=license_name,
                    credit=f"Processed MAFF field polygons · {version} · {_today()} · {MAFF}")
    with closing(_connect(root)) as db:
        if not _source(db, key):
            _save(db, key, metadata, raw, _geojson(raw))


def _parcels(db, city, fetch):
    key = "moj-" + city
    if _source(db, key):
        return
    dataset = "aigid-moj-" + city
    page = CKAN + "dataset/" + dataset
    index = json.loads(fetch.get(CKAN + "api/3/action/package_show?id=" + dataset, MIB))["result"]
    if index["license_id"] != "cc-by":
        raise ValueError("Review the new AIGID terms")
    files = []
    for item in index["resources"]:
        match = re.fullmatch(city + r"_.+_公共座標[0-9]+系_筆R_(20[0-9]{2})\.geojson", item["name"])
        if match and item["url"].startswith((AIGID, CKAN + "dataset/")):
            files.append((match[1], item["url"]))
    if not files:
        raise ValueError("No public-coordinate GeoJSON release for " + city)
    year, url = max(files)
    raw = fetch.get(url, 48 * MIB)
    metadata = dict(url=url, catalog=page, publisher="Ministry of Justice / AIGID",
                    license="CC BY", version=year,
                    credit=f"Processed MOJ registration map {city} · AIGID · CC BY · {_today()} · {page}"
                           " · municipality lookup by 国土地理院 (GSI)")
    _save(db, key, metadata, raw, _geojson(raw, city))


# Minimal MVT reader for PLATEAU luse polygons. Bounded varints, no code execution.
def _number(data, index):
    value = 0
    for n in range(10):
        byte = data[index]
        index += 1
        value |= (byte & 127) << (n * 7)
        if byte < 128:
            return value, index
    raise ValueError("Oversized MVT integer")


def _fields(data):
    i = 0
    while i < len(data):
        key, i = _number(data, i)
        wire = key & 7
        if wire == 0:
            value, i = _number(data, i)
        else:
            if wire == 2:
                size, i = _number(data, i)
            elif wire in (1, 5):
                size = 8 if wire == 1 else 4
            else:
                raise ValueError("Unsupported MVT wire type")
            value = data[i:i+size]
            i += size
            if i > len(data):
                raise ValueError("Truncated MVT")
        yield key >> 3, value


def _packed(data):
    i = 0
    while i < len(data):
        value, i = _number(data, i)
        yield value


def _clip(points, size):
    """Trim the tile buffer before drawing neighboring MVT fragments."""
    for axis, sign, bound in ((0, -1, 0), (0, 1, size), (1, -1, 0), (1, 1, size)):
        result = []
        for i, b in enumerate(points):
            a = points[i - 1]
            u, v = sign * a[axis] - bound, sign * b[axis] - bound
            if (u < 0 < v) or (v < 0 < u):
                result.append([p + (q - p) * u / (u - v) for p, q in zip(a, b)])
            if v <= 0:
                result.append(b)
        points = result
    return points


def _rings(data, x, y, z, size):
    values = iter(_packed(data))
    u = v = 0
    ring = []
    for command in values:
        op, count = command & 7, command >> 3
        if op in (1, 2):
            for _ in range(count):
                a, b = next(values, None), next(values, None)
                if b is None:
                    raise ValueError("Truncated MVT coordinates")
                u += (a >> 1) ^ -(a & 1)
                v += (b >> 1) ^ -(b & 1)
                ring.append([u, v])
        elif op == 7:
            # MVT outer rings wind clockwise in screen coordinates.
            path = _clip(ring, size)
            if sum(p[0]*path[i-1][1] - p[1]*path[i-1][0] for i, p in enumerate(path)) < 0:
                yield [[(x+a/size) * 360 / 2**z - 180,
                        math.degrees(math.atan(math.sinh(math.pi * (1-2*(y+b/size) / 2**z))))]
                       for a, b in path + path[:1]]
            ring = []
        else:
            raise ValueError("Unsupported MVT geometry")


def _land_use(raw, x, y, z):
    for tag, layer in _fields(raw):
        if tag != 3:
            continue
        if not isinstance(layer, (bytes, bytearray)):
            raise ValueError("Invalid MVT layer")
        content = list(_fields(layer))
        head = dict(content)
        if head[1] != b"luse":
            continue
        size = head.get(5, 4096)
        if not isinstance(size, int) or not 1 <= size <= 2**24:
            raise ValueError("Invalid MVT extent")
        keys = [v for t, v in content if t == 3]
        if any(isinstance(k, int) for k in keys):
            raise ValueError("Invalid MVT keys")
        values = [dict(_fields(v)).get(1, b"") for t, v in content if t == 4]
        for tag, feature in content:
            if tag != 2:
                continue
            geometry = dict(_fields(feature))
            if geometry.get(3) != 3:
                continue
            tags = iter(_packed(geometry[2]))
            attrs = {bytes(keys[k]): values[v] for k, v in zip(tags, tags)}
            props = json.loads(attrs.get(b"attributes", b"{}"))
            code = str(props.get("luse:class_code"))
            if code in CLASSES:
                paths = list(_rings(geometry[4], x, y, z, size))
                if paths:
                    yield "field", props["gml:id"], paths, dict(
                        land_type=CLASSES[code], land_use_code=code, geometry="PLATEAU land-use fragment")


def _xyz(lon, lat, z):
    n = 2**z
    return int((lon + 180) / 360 * n), int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) * n / 2)


def _fields_for_area(db, city, bbox, fetch, warnings):
    index = f"luse-{city}"
    meta = _source(db, index)
    if not meta:
        catalog = MVT + city + "-luse-latest/tilejson.json"
        raw = fetch.get(catalog, MIB)
        spec = json.loads(raw)
        url = spec["tiles"][0]
        if (spec.get("scheme", "xyz") != "xyz" or not url.startswith(ASSETS)
                or not url.endswith("/{z}/{x}/{y}.mvt")):
            raise ValueError("Unsupported land-use tiles")
        match = re.search(r"_(20\d\d)_citygml", url)
        version = match[1] if match else "snapshot " + _today()
        meta = dict(publisher=f"{spec['name']} / MLIT Project PLATEAU", license="PDL 1.0",
                    credit=f"Processed land-use tiles · {spec['name']} · {version} · {PLATEAU_TERMS}",
                    terms=PLATEAU_TERMS, url=url, catalog=catalog, version=version,
                    zoom=min(int(spec["maxzoom"]), 16))
        _save(db, index, meta, raw, [])
    z = meta["zoom"]
    if not 12 <= z <= 16:
        raise ValueError("Unexpected land-use tile zoom")
    w, s, e, n = bbox
    x0, y0 = _xyz(w, n, z)
    x1, y1 = _xyz(e, s, z)
    if (x1 - x0 + 1) * (y1 - y0 + 1) > 16:
        raise ValueError("Select at most sixteen land-use tiles")
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            key = f"{index}-{z}-{x}-{y}"
            if _source(db, key):
                continue
            url = meta["url"].format(x=x, y=y, z=z)
            try:
                raw = fetch.get(url, 4 * MIB)
            except HTTPError as exc:
                if exc.code != 404:
                    raise
                warnings.append(f"PLATEAU land-use tile {x}/{y} has no coverage.")
                continue
            tile = dict(meta, url=url)
            _save(db, key, tile, raw, _land_use(raw, x, y, z))


def _update(db, bbox, progress, warnings):
    w, s, e, n = bbox
    point = f"lat={(s+n)/2:.6f}&lon={(w+e)/2:.6f}"
    fetch = _Fetch()
    cached = db.execute("SELECT code FROM city WHERE point=?", (point,)).fetchone()
    if cached:
        city = cached[0]
    else:
        progress("Finding the central municipality for parcels")
        city = str(json.loads(fetch.get(GSI + point, 16384))["results"]["muniCd"]).zfill(5)
        if not re.fullmatch(r"[0-9]{5}", city):
            raise ValueError("No municipal code at the selection center")
        with db:
            db.execute("INSERT INTO city VALUES(?,?)", (point, city))
    progress("Checking public-coordinate parcels")
    try:
        _parcels(db, city, fetch)
    except ERRORS as exc:
        warnings.append(f"MOJ parcels · {exc}")
    progress("Checking agricultural land use")
    try:
        _fields_for_area(db, city, bbox, fetch, warnings)
    except ERRORS as exc:
        warnings.append(f"PLATEAU agricultural land use · {exc}")


def load(root: Path, bbox: tuple, progress, online: bool) -> tuple:
    """Fill one central municipality online, then read all cached plots in view."""
    w, s, e, n = check_bounds(bbox)
    if not (122 <= w < e <= 154 and 20 <= s < n <= 46):
        raise ValueError("Expected a Japanese location")
    if not online and not (root / "plots" / "index.sqlite3").is_file():
        return [], {}, []
    features, sources, warnings = {}, {}, []
    with closing(_connect(root)) as db:
        if online:
            try:
                _update(db, bbox, progress, warnings)
            except ERRORS as exc:
                warnings.append(f"Parcel coverage · {exc}")
        rows = db.execute("""
            SELECT feature, source FROM shapes JOIN bounds USING(row_id)
            WHERE west<=? AND east>=? AND south<=? AND north>=?
            ORDER BY source, row_id LIMIT ?
        """, (e, w, n, s, MAX_FEATURES + 1))
        for number, (feature, key) in enumerate(rows):
            if number >= MAX_FEATURES:
                warnings.append("Plot limit reached. Select a smaller area for all outlines.")
                break
            if key not in sources:
                sources[key] = _source(db, key)
            item = json.loads(feature)
            # A tile can split a multipart polygon into several records.
            if item["id"] in features:
                features[item["id"]]["paths"].extend(item["paths"])
            else:
                features[item["id"]] = item
    return list(features.values()), sources, warnings


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Index a cleared agricultural field extract.")
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--maff", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--license", required=True)
    args = parser.parse_args()
    root = args.store.expanduser().resolve()
    if root.is_relative_to(Path(__file__).resolve().parents[2]):
        parser.error("Keep source data outside the repository")
    import_maff(root, args.maff, args.version, args.license)
