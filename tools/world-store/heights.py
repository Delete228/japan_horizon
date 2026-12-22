# SPDX-License-Identifier: GPL-3.0-only
"""Attach PLATEAU elevation triangles to local preview features."""

from contextlib import closing
import json
import math
from pathlib import Path
import sqlite3
import tempfile

import plateau
import world_store


GML = plateau.GML
HREF = "{http://www.w3.org/1999/xlink}href"
BRIDGE = "{*}boundedBy/{*}%s/{*}lod2MultiSurface"
SELECTORS = {
    # LOD1/2 road footprints can have placeholder zeros. LOD3 references
    # traffic areas, which may also include sidewalks and median strips.
    "road": {"deck": "{*}lod3MultiSurface"},
    "bridge": {
        "deck": BRIDGE % "OuterFloorSurface",
        "underside": BRIDGE % "OuterCeilingSurface",
    },
}


def _triangle(polygon):
    """Only expose faces that admit unambiguous linear interpolation in XY."""
    if polygon.find(GML + "interior") is not None:
        return None
    values = polygon.findtext(f"{GML}exterior/{GML}LinearRing/{GML}posList", "").split()
    if len(values) != 12:
        return None
    try:
        coords = list(map(float, values))
    except ValueError:
        return None
    if coords[:3] != coords[-3:] or not all(map(math.isfinite, coords)):
        return None
    # EPSG:6697 is latitude, longitude, elevation in meters.
    ring = [[lon, lat, z] for lat, lon, z in zip(coords[::3], coords[1::3], coords[2::3])]
    if any(abs(x) > 180 or abs(y) > 90 or abs(z) >= 9999 for x, y, z in ring):
        return None
    (x, y, _), (u, v, _), (a, b, _), _ = ring
    if (u - x) * (b - y) == (v - y) * (a - x):
        return None
    return ring


def _surfaces(obj):
    selectors = SELECTORS.get(plateau.KINDS[obj.tag], {})
    result = {}
    by_id = None
    for label, selector in selectors.items():
        polygons = {}
        for group in obj.findall(selector):
            for polygon in group.iter(GML + "Polygon"):
                polygons[polygon] = None
            for member in group.iter(GML + "surfaceMember"):
                href = member.get(HREF, "")
                if href.startswith("#"):
                    # Resolve polygon IDs only inside this CityObject. Never follow a URL.
                    if by_id is None:
                        by_id = {p.get(GML + "id"): p for p in obj.iter(GML + "Polygon")}
                    if href[1:] in by_id:
                        polygons[by_id[href[1:]]] = None
        rings = [ring for polygon in polygons if (ring := _triangle(polygon))]
        # Keep isolated zero elevations on a modeled face group, e.g. a bridge
        # support reaching sea level. An entirely flat zero group is ambiguous.
        if any(z != 0 for ring in rings for _, _, z in ring):
            result[label] = rings
    return result


def _cache(root, source):
    """Build one disposable index per immutable object, published only when complete."""
    cache = root / "derived" / f"surfaces-v1-{source['sha256']}.sqlite3"
    if cache.is_file():
        return cache
    path = root / source["path"]
    if world_store.digest_file(path) != source["sha256"]:
        raise ValueError(f"Damaged object for {source['key']}")
    cache.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache.parent) as tmp:
        target = Path(tmp) / "index"
        with closing(sqlite3.connect(target)) as db, db, path.open("rb") as raw:
            db.execute("CREATE TABLE surfaces(id TEXT PRIMARY KEY, faces TEXT NOT NULL)")
            for obj in plateau._members(raw):
                faces = _surfaces(obj)
                if faces:
                    db.execute("INSERT INTO surfaces VALUES(?,?)",
                               (obj.get(GML + "id"), world_store.encode(faces)))
        target.replace(cache)
    return cache


def _overlaps(ring, bbox):
    west, south, east, north = bbox
    x, y, _ = zip(*ring)
    return min(x) <= east and max(x) >= west and min(y) <= north and max(y) >= south


def enrich(root: Path, features: list, bbox: tuple) -> None:
    """Add closed lon/lat/z_m rings with facet envelopes touching the selection."""
    selected = {}
    for feature in features:
        if feature["kind"] in SELECTORS:
            feature.pop("surfaces", None)
            selected.setdefault(feature["source"], []).append(feature)
    if not selected:
        return
    with closing(world_store.connect(root)) as db:
        sources = [s for s in world_store.inventory(db)
                   if s["key"] in selected and s["format"] == "citygml"]
    for source in sources:
        cache = _cache(root, source)
        with closing(sqlite3.connect(cache.as_uri() + "?mode=ro", uri=True)) as db:
            for feature in selected[source["key"]]:
                ident = feature["id"].partition("/")[2]
                row = db.execute("SELECT faces FROM surfaces WHERE id=?", (ident,)).fetchone()
                if row:
                    for label, rings in json.loads(row[0]).items():
                        visible = [ring for ring in rings if _overlaps(ring, bbox)]
                        if visible:
                            feature.setdefault("surfaces", {})[label] = visible
