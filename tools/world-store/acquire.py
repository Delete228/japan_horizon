# SPDX-License-Identifier: GPL-3.0-only
"""Fill missing World Store layers for one small, explicitly selected area."""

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
from tempfile import TemporaryDirectory
import time
from typing import Callable
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPRedirectHandler, Request
from zipfile import BadZipFile
import zlib

import world_store


CATALOG = "https://api.plateauview.mlit.go.jp/datacatalog/citygml/m:"
ASSETS = "https://assets.cms.plateau.reearth.io/assets/"
OVERPASS = "https://maps.vk.com/osm/tools/overpass/api/interpreter"
PLATEAU_TERMS = "https://www.mlit.go.jp/plateau/site-policy/"
OSM_TERMS = "https://www.openstreetmap.org/copyright"
MIB = 1024 * 1024
LAYERS = ("brid", "tran", "wtr", "frn", "bldg")
ERRORS = (EOFError, zlib.error, BadZipFile, HTTPException, OSError, ValueError, TypeError,
          KeyError, AttributeError, sqlite3.Error)
RAIL = ('way["railway"~"^(rail|subway|light_rail|tram|monorail|narrow_gauge|funicular)$"];'
        'node["railway"~"^(station|halt|level_crossing|crossing|tram_stop)$"];')
STREET = ('way["highway"~"^(motorway|trunk|primary|secondary|tertiary|unclassified|'
          'residential|living_street|service|track|road|motorway_link|trunk_link|'
          'primary_link|secondary_link|tertiary_link)$"]')


def _meshes(bbox):
    """Third-level Japanese mesh codes. Treat east and north as exclusive."""
    w, s, e, n = world_store.check_bounds(bbox)
    if not (122 <= w < e <= 154 and 20 <= s < n <= 46):
        raise ValueError("Select an area in Japan")
    xs = range(math.floor(w * 80), math.ceil(e * 80))
    ys = range(math.floor(s * 120), math.ceil(n * 120))
    if len(xs) * len(ys) > 9:
        raise ValueError("Select a smaller area covering up to nine PLATEAU meshes")
    return [f"{y//80:02}{x//80-100:02}{y//10%8}{x//10%8}{y%10}{x%10}"
            for x in xs for y in ys]


def _layers(meshes):
    layers = {f"{mesh}-{kind}" for mesh in meshes for kind in LAYERS if kind != "wtr"}
    layers.update(f"{mesh[:6]}-wtr" for mesh in meshes)
    # Kanda River runs through Akihabara but its water geometry is filed to the west.
    if "53394631" in meshes:
        layers.add("533945-wtr")
    return layers


def _missing_osm(sources, bbox):
    """Recognize our generated queries and the two original pilot queries."""
    w, s, e, n = bbox
    missing = {"rail", "street"}
    for item in sources:
        if item["format"] != "overpass":
            continue
        query = str(item.get("query", ""))
        box = re.search(r"(?:bbox:|\()((?:[0-9]+(?:\.[0-9]+)?,){3}[0-9]+(?:\.[0-9]+)?)[\])]", query)
        if box:
            bottom, left, top, right = map(float, box[1].split(","))
            # Sub-meter rounding differences from drawing the selection on a canvas.
            if left <= w + 1e-6 and bottom <= s + 1e-6 and right >= e - 1e-6 and top >= n - 1e-6:
                if RAIL in query:
                    missing.discard("rail")
                if STREET in query:
                    missing.discard("street")
    return missing


def deduplicate(features, inventory):
    """Retain the newest returned geometry for each OSM type/id across overlapping extracts."""
    versions = {row["key"]: row["version"] for row in inventory if row["format"] == "overpass"}
    latest = {}
    for item in features:
        source = item["source"]
        if source in versions:
            osm_id = item["id"].split("/", 1)[1]
            if osm_id not in latest or versions[source] > versions[latest[osm_id]["source"]]:
                latest[osm_id] = item
    return [item for item in features
            if item["source"] not in versions or item is latest[item["id"].split("/", 1)[1]]]


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class _Downloads:
    """Limit decompressed bytes across transfers, including partial downloads."""

    def __init__(self):
        self.remaining = 768 * MIB
        self.opener = build_opener(_NoRedirect)

    def get(self, url, path, limit):
        if not url.startswith((ASSETS, CATALOG, OVERPASS + "?")):
            raise ValueError("Unexpected data provider")
        request = Request(url, headers={
            "User-Agent": "JapanHorizonWorldStore/1 (+https://github.com/Delete228/japan_horizon)",
            "Accept-Encoding": "gzip",
        })
        deadline = time.monotonic() + 180
        for attempt in range(2):
            try:
                with self.opener.open(request, timeout=30) as response, path.open("wb") as output:
                    size = int(response.headers.get("Content-Length", "-1"))
                    if response.status != 200 or size > min(limit, self.remaining):
                        raise ValueError("Unexpected status or download too large")
                    compressed = response.headers.get("Content-Encoding") == "gzip"
                    source = gzip.GzipFile(fileobj=response) if compressed else response
                    while True:
                        if time.monotonic() > deadline:
                            raise ValueError("Download timed out")
                        chunk = source.read(min(MIB, self.remaining + 1, limit - output.tell() + 1))
                        if not chunk:
                            break
                        self.remaining -= len(chunk)
                        if self.remaining < 0 or output.tell() + len(chunk) > limit:
                            raise ValueError("Download too large")
                        output.write(chunk)
                    if not compressed and size >= 0 and output.tell() != size:
                        raise ValueError("Incomplete download")
                    return
            except HTTPError as error:
                if attempt or error.code not in (502, 503, 504):
                    raise
                error.close()
                time.sleep(1)


def _save(db, root, path, **entry):
    """Commit each completed source independently so failed neighbors are retryable."""
    entry.update(path=path.name, scope="Local research only",
                 retrieved=datetime.now(timezone.utc).date().isoformat())
    manifest = path.with_name("manifest.json")
    manifest.write_text(world_store.encode({"sources": [entry]}), encoding="utf-8")
    world_store.ingest(db, root, manifest)


def osm_query(bbox, missing):
    """Return the snapshot key and query so saved surveys can prove empty layers."""
    w, s, e, n = bbox
    ways = (RAIL if "rail" in missing else "") + (STREET + ";" if "street" in missing else "")
    query = f"[out:json][timeout:25][bbox:{s:.7f},{w:.7f},{n:.7f},{e:.7f}];({ways});out geom;"
    key = "osm-" + sha256(query.encode()).hexdigest()[:20]
    return key, query


def _osm(db, root, path, downloads, bbox, missing, empty):
    key, query = osm_query(bbox, missing)
    if key in empty:
        return
    downloads.get(OVERPASS + "?" + urlencode({"data": query}), path, 24 * MIB)
    data = json.loads(path.read_bytes())
    if "remark" in data:
        raise ValueError("Overpass returned an incomplete extract")
    version = data["osm3s"]["timestamp_osm_base"]
    if data["elements"] == []:
        empty[key] = time.time()
        return
    _save(db, root, path, key=key, format="overpass", crs="OGC:CRS84", query=query,
          url=OVERPASS, publisher="OpenStreetMap contributors", version=version,
          license="ODbL-1.0", terms=OSM_TERMS,
          credit=f"© OpenStreetMap contributors · ODbL 1.0 · {OSM_TERMS} · clipped for local research")


def _reference(db, root, path, downloads):
    # The related ZIP sits outside the CityGML catalog. Only the pilot snapshot
    # has been checked against the station and corridor reader.
    page = "https://www.geospatial.jp/ckan/dataset/plateau-13101-chiyoda-ku-2025"
    archive = ASSETS + "73/7dcd3e-a845-4331-b013-1542449f7e5e/13101_chiyoda-ku_2025_related.zip"
    downloads.get(archive, path, MIB)
    _save(db, root, path, key="rail-reference", format="rail-reference", crs="OGC:CRS84",
          url=page, archive=archive, version="FY2025 v5", terms=PLATEAU_TERMS,
          publisher="Tokyo Metropolitan Government / MLIT Project PLATEAU",
          license="PLATEAU / PDL 1.0 subject to third-party rights",
          sha256="94c91004cd00b4f0a4f24a7276215685f63dc40664072d1cd217449e6ebbd15f",
          credit=f"Processed from Tokyo / MLIT Project PLATEAU, Chiyoda FY2025 · {page} · {PLATEAU_TERMS}")


def _candidates(index, needed):
    # Multiple municipalities often publish the same mesh. Pick one release per
    # layer, preferring recent data, more features and higher detail, in that order.
    choices = {}
    for city in index["cities"]:
        for kind in LAYERS:
            for asset in city["files"].get(kind, []):
                key = f'{asset["code"]}-{kind}'
                if key not in needed:
                    continue
                score = tuple(map(int, (city["year"], asset["features"], asset.get("maxLod", 0))))
                if key not in choices or score > choices[key][0]:
                    choices[key] = score, city, asset
    return choices


def _plateau(db, root, path, downloads, meshes, needed, progress, empty, warnings):
    codes = list(meshes)
    if "533945-wtr" in needed and not any(m.startswith("533945") for m in meshes):
        codes.append("53394539")
    url = CATALOG + ",".join(codes)
    progress("Finding PLATEAU meshes")
    downloads.get(url, path, 8 * MIB)
    candidates = _candidates(json.loads(path.read_bytes()), needed)
    for key in needed - candidates.keys():
        empty[key] = time.time()
    for key in sorted(candidates, key=lambda k: (LAYERS.index(k.split("-")[1]), k)):
        _, city, asset = candidates[key]
        try:
            size = int(asset["fileSize"])
            limit = min(downloads.remaining, 384 * MIB)
            if size > limit:
                raise ValueError("File exceeds download budget")
            source = asset["url"]
            code, kind = key.split("-")
            member = f"udx/{kind}/{code}_{kind}_6697_op.gml"
            if not source.startswith(ASSETS) or not source.endswith("/" + member):
                raise ValueError("Unsupported CityGML source")
            progress(f"Loading PLATEAU {key} · {size / MIB:.1f} MiB")
            downloads.get(source, path, limit)
            progress(f"Indexing PLATEAU {key}")
            publisher = f'{city["cityName"]} / MLIT Project PLATEAU'
            year = city["year"]
            _save(db, root, path, key=key, format="citygml", crs="EPSG:6697", publisher=publisher,
                  url=source, archive=city["url"], member=member, catalog=url,
                  version=f'FY{year} v{city["spec"]}', terms=PLATEAU_TERMS,
                  license="PLATEAU / PDL 1.0 subject to third-party rights",
                  credit=f"Processed from {publisher}, FY{year} · {city['url']} · {PLATEAU_TERMS}")
        except ERRORS as error:
            warnings.append(f"PLATEAU {key} · {error}")


def ensure(root: Path, bbox: tuple[float, float, float, float],
           progress: Callable[[str], None]) -> list[str]:
    """Fetch missing supported layers. Return diagnostics and preserve usable partial data."""
    meshes = _meshes(bbox)
    root = root.resolve()
    cache = root / "empty-layers.json"
    try:
        empty = {k: t for k, t in json.loads(cache.read_bytes()).items() if 0 <= time.time() - t < 86400}
    except (OSError, AttributeError, ValueError, TypeError):
        empty = {}
    warnings = []
    with closing(world_store.connect(root, create=True)) as db, TemporaryDirectory(dir=root) as tmp:
        sources = list(world_store.inventory(db))
        stored = set()
        for row in sources:
            if row["format"] == "citygml":
                member = re.search(r"/([0-9]{6,8})_([a-z]+)_6697_op[.]gml$", str(row.get("member", "")))
                stored.add(f"{member[1]}-{member[2]}" if member else row["key"])
        missing = _missing_osm(sources, bbox)
        wanted = _layers(meshes) - stored
        needed = wanted - empty.keys()
        downloads = _Downloads()
        path = Path(tmp) / "download"
        if missing:
            progress("Checking OpenStreetMap · " + " / ".join(sorted(missing)))
            try:
                _osm(db, root, path, downloads, bbox, missing, empty)
            except ERRORS as error:
                warnings.append(f"OpenStreetMap · {error}")
        if ({"53394631", "53394641"}.intersection(meshes)
                and not any(row["format"] == "rail-reference" for row in sources)):
            progress("Loading Chiyoda station and corridor references")
            try:
                _reference(db, root, path, downloads)
            except ERRORS as error:
                warnings.append(f"PLATEAU rail references · {error}")
        if needed:
            try:
                _plateau(db, root, path, downloads, meshes, needed, progress, empty, warnings)
            except ERRORS as error:
                warnings.append(f"PLATEAU catalog · {error}")
        if empty:
            path.write_text(world_store.encode(empty), encoding="utf-8")
            path.replace(cache)
        unavailable = wanted & empty.keys()
        if unavailable:
            warnings.append("No PLATEAU file listed for " + ", ".join(sorted(unavailable)))
    return warnings
