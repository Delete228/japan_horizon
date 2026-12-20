# SPDX-License-Identifier: GPL-3.0-only
"""Local, bounded snapshots of building tags, places, street objects and photo references."""

from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
from time import time
from urllib.parse import urlencode
from urllib.request import build_opener, Request

import acquire
from world_store import encode, extent


COMMONS = "https://commons.wikimedia.org/w/api.php"
PHOTO_HOSTS = ("https://thumb.wikimedia.org/wikipedia/commons/thumb/",
               "https://upload.wikimedia.org/wikipedia/commons/")
CREDITS = {
    "commons": dict(publisher="Wikimedia Commons contributors", license="Per photo",
                    url=COMMONS, credit="Wikimedia Commons · see each photo for author, date and license"),
    "osm-sites": dict(publisher="OpenStreetMap contributors", license="ODbL-1.0",
                      url=acquire.OVERPASS, credit="© OpenStreetMap contributors · ODbL 1.0 · "
                      + acquire.OSM_TERMS + " · selected site tags and outlines"),
}


def connect(root):
    db = sqlite3.connect(root / "context.sqlite3")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS windows (
            source TEXT, w REAL, s REAL, e REAL, n REAL, version TEXT, fetched REAL,
            data TEXT, digest TEXT, PRIMARY KEY(source,w,s,e,n));
        CREATE TABLE IF NOT EXISTS photos (
            key TEXT PRIMARY KEY, url TEXT, body BLOB, digest TEXT);
    """)
    return db


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def clean(field):
    text = PlainText()
    text.feed(field.get("value", ""))
    text.close()
    return " ".join(" ".join(text.parts).split())


def photo(page):
    if not page.get("imageinfo"):
        return
    info = page["imageinfo"][0]
    coords = next((c for c in page.get("coordinates", []) if c.get("primary")), None)
    url, link = info.get("thumburl", ""), info.get("descriptionurl", "")
    if (not coords or info["mime"] != "image/jpeg" or not url.startswith(PHOTO_HOSTS)
            or not link.startswith("https://commons.wikimedia.org/wiki/File:")):
        return
    fields = info.get("extmetadata", {})
    name = clean(fields.get("LicenseShortName", {}))
    license_url = clean(fields.get("LicenseUrl", {})).replace("http://", "https://", 1)
    if name == "CC0":
        expected = "https://creativecommons.org/publicdomain/zero/1.0"
    elif re.fullmatch(r"CC BY(-SA)? (2\.0|2\.5|3\.0|4\.0)", name):
        _, license_id, version = name.lower().split()
        expected = f"https://creativecommons.org/licenses/{license_id}/{version}"
    else:
        return
    credit = clean(fields.get("Attribution", {})) or clean(fields.get("Artist", {}))
    if not credit or license_url.rstrip("/") not in (expected, expected + "/deed.en"):
        return
    key = sha256(url.encode()).hexdigest()
    attrs = dict(name=page["title"][5:], credit=credit, license=name, license_url=expected + "/",
                 source_url=link, preview=key, taken=clean(fields.get("DateTimeOriginal", {})) or "Unknown")
    return dict(source="commons", id=f"commons/{int(page['pageid'])}", kind="photo",
                paths=[[[coords["lon"], coords["lat"]]]], attrs=attrs), (key, url)


def fetch(url, limit):
    if not url.startswith(PHOTO_HOSTS + (COMMONS + "?",)):
        raise ValueError("Unrecognized Wikimedia URL")
    request = Request(url, headers={
        "User-Agent": "JapanHorizonResearch/0.2 (https://github.com/Delete228/japan_horizon)"})
    with build_opener(acquire._NoRedirect).open(request, timeout=15) as response:
        data = response.read(limit + 1)
        if response.status != 200 or len(data) > limit:
            raise ValueError("Unexpected Wikimedia response")
        return data


def thumbnail(root, key, online):
    """Only serve a JPEG selected by the metadata reader. Never take a URL from a client."""
    if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{64}", key):
        return
    with closing(connect(root)) as db:
        row = db.execute("SELECT url,body,digest FROM photos WHERE key=?", (key,)).fetchone()
        if not row:
            return
        url, body, digest = row
        if body is not None:
            if sha256(body).hexdigest() != digest:
                raise ValueError("Photo checksum mismatch")
            return body
        if not online or not url.startswith(PHOTO_HOSTS) or sha256(url.encode()).hexdigest() != key:
            return
        body = fetch(url, 2 * acquire.MIB)
        if not body.startswith(b"\xff\xd8\xff") or not body.endswith(b"\xff\xd9"):
            raise ValueError("Expected a JPEG preview")
        with db:
            db.execute("UPDATE photos SET body=?,digest=? WHERE key=?", (body, sha256(body).hexdigest(), key))
        return body


def photos(bbox, db):
    w, s, e, n = bbox
    params = dict(action="query", format="json", formatversion=2, generator="geosearch",
                  ggsnamespace=6, colimit=50, ggslimit=40, ggsbbox=f"{n:.7f}|{w:.7f}|{s:.7f}|{e:.7f}",
                  prop="imageinfo|coordinates", iiprop="url|extmetadata|mime|timestamp", iiurlwidth=500,
                  iiextmetadatafilter="LicenseShortName|LicenseUrl|Artist|Attribution|DateTimeOriginal")
    data = json.loads(fetch(COMMONS + "?" + urlencode(params), 4 * acquire.MIB))
    if "error" in data or "warnings" in data or not ("query" in data or "batchcomplete" in data):
        raise ValueError("Incomplete photo search")
    result = []
    for page in data.get("query", {}).get("pages", []):
        record = photo(page)
        if record:
            result.append(record[0])
            db.execute("INSERT OR IGNORE INTO photos(key,url) VALUES(?,?)", record[1])
    return result, datetime.now(timezone.utc).date().isoformat()


def sites(bbox, db):
    w, s, e, n = bbox
    query = (f"[out:json][timeout:25][bbox:{s:.7f},{w:.7f},{n:.7f},{e:.7f}];"
             '(way["building"];node["shop"];node["amenity"];'
             'node["highway"~"^(street_lamp|traffic_signals|crossing|bus_stop)$"];'
             'node["power"="pole"];node["traffic_sign"];);out geom;')
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "sites.json"
        acquire._Downloads().get(acquire.OVERPASS + "?" + urlencode({"data": query}), path, 16 * acquire.MIB)
        data = json.loads(path.read_bytes())
    if "remark" in data:
        raise ValueError("Incomplete Overpass site extract")
    result = []
    for item in data["elements"]:
        tags = item["tags"]
        if item["type"] == "way":
            kind = "outline"
            shape = [[p["lon"], p["lat"]] for p in item["geometry"]]
            if len(shape) < 4 or shape[0] != shape[-1] or tags["building"] == "no":
                continue
        else:
            kind = "place" if "amenity" in tags or "shop" in tags else "furniture"
            shape = [[item["lon"], item["lat"]]]
        keys = {"building", "building:levels", "height", "roof:shape", "historic", "amenity", "shop", "level"}
        if kind != "outline":
            keys.update(("highway", "traffic_sign", "power", "crossing", "crossing:markings",
                         "layer", "location", "indoor"))
        if kind == "place" or tags.get("building") in ("retail", "commercial", "public", "temple"):
            keys.update(("name", "name:en"))
        attrs = {k: v for k, v in tags.items() if k in keys}
        result.append(dict(source="osm-sites", id=f"osm-sites/{item['type']}/{int(item['id'])}",
                           kind=kind, attrs=attrs, paths=[shape]))
    return result, data["osm3s"]["timestamp_osm_base"]


def touches(paths, bbox):
    left, right, bottom, top = extent(paths)
    w, s, e, n = bbox
    return left <= e and right >= w and bottom <= n and top >= s


def load(root: Path, bbox, progress, online):
    rows, sources, warnings = [], {}, []
    w, s, e, n = bbox
    with closing(connect(root)) as db:
        for source, reader in (("osm-sites", sites), ("commons", photos)):
            try:
                progress("Reading " + CREDITS[source]["publisher"])
                # A capped geosearch for a larger box can miss every photo in a small box.
                exact = online and source == "commons"
                match = db.execute("""SELECT version,data,digest,fetched FROM windows
                    WHERE source=? AND w<=? AND s<=? AND e>=? AND n>=?
                    AND (?=0 OR (w=? AND s=? AND e=? AND n=?))
                    ORDER BY (e-w)*(n-s), fetched DESC LIMIT 1""", (source, *bbox, exact, *bbox)).fetchone()
                if match and not (online and match[1] == "[]" and time()-match[3] > 86400):
                    version, data, digest, _ = match
                    if sha256(data.encode()).hexdigest() != digest:
                        raise ValueError("Damaged context snapshot")
                    features = json.loads(data)
                elif online:
                    with db:
                        features, version = reader(bbox, db)
                        features = [f for f in features if touches(f["paths"], bbox)]
                        data = encode(features)
                        digest = sha256(data.encode()).hexdigest()
                        db.execute("INSERT OR REPLACE INTO windows VALUES(?,?,?,?,?,?,?,?,?)",
                                   (source, w, s, e, n, version, time(), data, digest))
                else:
                    warnings.append(f"{source} · selection outside cached coverage")
                    continue
                sources[source] = dict(CREDITS[source], version=version, sha256=digest)
                rows.extend(f for f in features if touches(f["paths"], bbox))
            except acquire.ERRORS + (IndexError, OverflowError) as exc:
                warnings.append(f"{source} · {exc}")
    return rows, sources, warnings
