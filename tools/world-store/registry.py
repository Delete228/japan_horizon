# SPDX-License-Identifier: GPL-3.0-only
"""Build selection-scoped evidence records without changing the raw source catalog."""

import argparse
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
from http.client import HTTPException
import json
import math
from pathlib import Path
import re
import sqlite3
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

import context_layers
import rail_samples
from world_store import digest_file, encode, extent


def contains(ring, x, y):
    inside = False
    for a, b in zip(ring, ring[1:]):
        if (a[1] > y) != (b[1] > y) and x < a[0] + (y-a[1])*(b[0]-a[0])/(b[1]-a[1]):
            inside = not inside
    return inside


def overlap(left, right):
    """Approximate intersection over union on a fixed grid across two simple exteriors."""
    w, e, s, n = extent([left, right])
    if e == w or n == s:
        return 0
    # Rasterize one scanline at a time to keep even large urban blocks inexpensive.
    def row(ring, y):
        xs = sorted(a[0]+(y-a[1])*(b[0]-a[0])/(b[1]-a[1])
                    for a, b in zip(ring, ring[1:]) if (a[1] > y) != (b[1] > y))
        result = 0
        for x1, x2 in zip(xs[::2], xs[1::2]):
            start = round(48*(x1-w)/(e-w))
            r = round(48*(x2-w)/(e-w))
            result |= (1 << r) - (1 << start)
        return result
    union = intersection = 0
    for i in range(48):
        y = s + (i+.5)*(n-s)/48
        a, b = row(left, y), row(right, y)
        union += bin(a | b).count("1")
        intersection += bin(a & b).count("1")
    return round(intersection/union, 4) if union else 0


def enrich(building, outline, score):
    attrs, tags = building["attrs"], outline["attrs"]
    building["outline"] = dict(id=outline["id"], overlap=score, tags=tags)
    values = {k: v for k, v in tags.items() if k not in ("height", "building:levels")}
    if re.fullmatch(r"[1-9]\d{0,2}", tags.get("building:levels", "")):
        values["floors"] = int(tags["building:levels"])
    if re.fullmatch(r"\d{1,3}(\.\d+)?( m)?", tags.get("height", "")):
        height = float(tags["height"].split()[0])
        if height > 0:
            values["height_m"] = height
    for field, value in values.items():
        if field not in attrs:
            attrs[field] = value
            building.setdefault("derived_from", {})[field] = outline["id"]
        elif value != attrs[field]:
            building.setdefault("conflicts", {})[field] = value


def source_key(f, sources):
    key, _, native = f["id"].partition("/")
    fmt = sources[key].get("format")
    if fmt == "overpass" or key in ("osm-cover", "osm-sites"):
        # One OSM node can describe both a station and an amenity.
        return "osm/" + native + "/" + f["kind"]
    if fmt == "citygml":
        return "plateau/" + native
    if fmt == "rail-reference":
        return key + "/" + sources[key]["sha256"][:16] + "/" + native
    return f["id"]


def bind(root, features):
    """Allocate opaque IDs once in the private registry before building reproducible selections."""
    with closing(sqlite3.connect(root / "identities.sqlite3")) as db:
        db.execute("CREATE TABLE IF NOT EXISTS bindings (key TEXT PRIMARY KEY, world_id TEXT NOT NULL)")
        with db:
            db.execute("BEGIN IMMEDIATE")

            def known(key):
                row = db.execute("SELECT world_id FROM bindings WHERE key=?", (key,)).fetchone()
                return row[0] if row else None

            primary = {f["source_key"] for f in features}
            occupied = set()
            # Give shells priority over superseded aliases, independent of query order.
            for f in sorted(features, key=lambda row: (row["kind"] == "outline", row["id"])):
                key = f["source_key"]
                wid = known(key)
                alias = f.get("outline", {}).get("key")
                fallback = known(alias) if alias else None
                if not wid:
                    # Reuse a linked shell across GML revisions only if the old shell is absent.
                    if fallback:
                        existing = db.execute("SELECT key FROM bindings WHERE world_id=?", (fallback,))
                        if any(row[0] in primary for row in existing):
                            f["identity_review"] = fallback
                            fallback = None
                    wid = fallback or "obj_" + uuid4().hex
                    db.execute("INSERT INTO bindings VALUES(?,?)", (key, wid))
                if alias:
                    previous = known(alias)
                    if previous and previous != wid:
                        f["identity_review"] = previous
                    elif not previous:
                        db.execute("INSERT INTO bindings VALUES(?,?)", (alias, wid))
                if wid in occupied:
                    # Two once-linked records now coexist. Preserve both for manual review.
                    f["identity_review"] = wid
                    review = "review/" + f["id"]
                    wid = known(review) or "obj_" + uuid4().hex
                    db.execute("INSERT OR IGNORE INTO bindings VALUES(?,?)", (review, wid))
                occupied.add(wid)
                f["world_id"] = wid


def reconcile(root, features, sources):
    """Return one main shell per accepted pair. Preserve ambiguous alternatives as references."""
    for f in features:
        f["source_key"] = source_key(f, sources)
    buildings = [f for f in features if f["kind"] == "building"]
    bounds = [(extent(b["paths"]), b) for b in buildings]
    candidates, reverse = defaultdict(list), defaultdict(list)
    places, ambiguous = [], []
    for item in features:
        if item["kind"] not in ("outline", "place"):
            continue
        xmin, xmax, ymin, ymax = extent(item["paths"])
        hits = []
        for (w, e, s, n), b in bounds:
            if w > xmax or e < xmin or s > ymax or n < ymin:
                continue
            if item["kind"] == "place":
                if any(contains(p, xmin, ymin) for p in b["paths"]):
                    hits.append(b)
                continue
            if b["attrs"].get("geometry") != "GroundSurface" or len(b["paths"]) != 1:
                continue
            score = overlap(item["paths"][0], b["paths"][0])
            if score >= .30:
                candidates[item["id"]].append((score, b))
                reverse[b["id"]].append(item["id"])
        if len(hits) == 1:
            places.append((item, hits[0]))
        elif hits:
            ambiguous.append((item, hits))

    retained = []
    for item in features:
        matches = candidates.get(item["id"])
        if matches:
            score, b = matches[0]
            if score >= .75 and len(matches) == len(reverse[b["id"]]) == 1:
                enrich(b, item, score)
                b["outline"]["key"] = item["source_key"]
                continue
        retained.append(item)
    bind(root, retained)
    for item, b in places:
        item["within"] = b["world_id"]
        b.setdefault("places", []).append(item["world_id"])
    for item, hits in ambiguous:
        item["ambiguous"] = [b["world_id"] for b in hits]
    for item in retained:
        if item["id"] in candidates:
            item["alternatives"] = {b["world_id"]: score for score, b in candidates[item["id"]]}
    return retained


def neighbors(features, bbox):
    """Proximity and containment of a probe are review hints only."""
    photos = [f for f in features if f["kind"] == "photo"]
    parcels = [(extent(f["paths"]), f) for f in features if f["kind"] == "parcel"]
    mx = 111320*math.cos(math.radians((bbox[1]+bbox[3])/2))
    for f in features:
        if f["kind"] not in ("building", "outline", "street", "railway", "bridge"):
            continue
        w, e, s, n = extent(f["paths"])
        x, y = (w+e)/2, (s+n)/2
        if f["kind"] == "building" and any(contains(p, x, y) for p in f["paths"]):
            for (l, r, b, t), parcel in parcels:
                if l <= x <= r and b <= y <= t and sum(contains(p, x, y) for p in parcel["paths"]) % 2:
                    f.setdefault("parcel_hints", []).append(parcel["world_id"])
        distances = []
        for photo in photos:
            u, v = photo["paths"][0][0]
            d = math.hypot((x-u)*mx, (y-v)*110950)
            if d <= 100:
                distances.append((round(d, 1), photo["world_id"]))
        if distances:
            f["nearby"] = sorted(distances)[:2]


def save(root, result):
    """Atomically replace only the selected window. A source way may span several windows."""
    window = sha256(encode(result["bbox"]).encode()).hexdigest()[:20]
    features = result["features"]
    metadata = {k: v for k, v in result.items() if k not in ("features", "online")}
    w, s, e, n = result["bbox"]
    latitude = (s+n)/2
    metadata.update(count=len(features), schema=1,
                    frame=dict(origin_lon_lat=[(w+e)/2, latitude], axes=["east", "north", "up"],
                               meters_per_degree=[111320*math.cos(math.radians(latitude)), 110950],
                               elevation="source meters, no datum correction"))
    with closing(sqlite3.connect(root / "world.sqlite3")) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS windows (
                id TEXT PRIMARY KEY, data TEXT, updated TEXT);
            CREATE TABLE IF NOT EXISTS descriptions (
                id TEXT PRIMARY KEY, bbox TEXT, count INTEGER, digest TEXT);
            CREATE TABLE IF NOT EXISTS objects (
                window TEXT, world_id TEXT, source_id TEXT, data TEXT, digest TEXT,
                PRIMARY KEY(window,source_id));
            CREATE INDEX IF NOT EXISTS identities ON objects(world_id);
        """)
        with db:
            db.execute("INSERT OR REPLACE INTO windows VALUES(?,?,strftime('%Y-%m-%dT%H:%M:%fZ','now'))",
                       (window, encode(metadata)))
            db.execute("INSERT OR REPLACE INTO descriptions VALUES(?,?,?,?)",
                       (window, encode(result["bbox"]), len(features), sha256(encode(metadata).encode()).hexdigest()))
            db.execute("DELETE FROM objects WHERE window=?", (window,))
            for index, f in enumerate(features):
                data = encode(dict(f, index=index))
                db.execute("INSERT INTO objects VALUES(?,?,?,?,?)",
                           (window, f["world_id"], f["id"], data, sha256(data.encode()).hexdigest()))
    return window


def save_environment(root, result, previous):
    """Replace the attachment only if the source selection is still the same."""
    window = result["window"]
    with closing(sqlite3.connect((root/"world.sqlite3").as_uri()+"?mode=rw", uri=True)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        current = restore(root, window, result["online"])
        if current.get("environment") != previous:
            raise ValueError("Environment changed during generation. Retry the selection.")
        current.pop("environment", None)
        if current != {k: v for k, v in result.items() if k != "environment"}:
            raise ValueError("Sources changed during generation. Retry the selection.")
        metadata = {k: v for k, v in result.items() if k not in ("window", "online", "features", "saved")}
        data = encode(metadata)
        db.execute("UPDATE windows SET data=? WHERE id=?", (data, window))
        db.execute("UPDATE descriptions SET digest=? WHERE id=?", (sha256(data.encode()).hexdigest(), window))


def has_window(root, window):
    path = root / "world.sqlite3"
    if not path.exists():
        return False
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)) as db:
        return db.execute("SELECT 1 FROM windows WHERE id=?", (window,)).fetchone() is not None


def recent(root, limit=50):
    path = root / "world.sqlite3"
    if not path.exists():
        return []
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)) as db:
        rows = db.execute("""SELECT id,bbox,count,updated FROM windows JOIN descriptions USING(id)
                             ORDER BY updated DESC,id LIMIT ?""", (limit,))
        return [dict(window=wid, bbox=json.loads(bounds), count=count, updated=date)
                for wid, bounds, count, date in rows]


def restore(root, window, online):
    if not isinstance(window, str) or not re.fullmatch("[0-9a-f]{20}", window):
        raise ValueError("Invalid selection key")
    with closing(sqlite3.connect((root/"world.sqlite3").as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        row = db.execute("SELECT data,digest FROM windows JOIN descriptions USING(id) WHERE id=?",
                         (window,)).fetchone()
        if not row or sha256(row[0].encode()).hexdigest() != row[1]:
            raise ValueError("Missing or damaged selection")
        metadata = json.loads(row[0])
        features = []
        for data, digest in db.execute("SELECT data,digest FROM objects WHERE window=?", (window,)):
            if sha256(data.encode()).hexdigest() != digest:
                raise ValueError("Object checksum mismatch")
            features.append(json.loads(data))
        features.sort(key=lambda f: f["index"])
        if metadata["count"] != len(features) or any(f.pop("index") != i for i, f in enumerate(features)):
            raise ValueError("Incomplete selection")
        return dict(metadata, window=window, online=online, features=features, saved=True)


def verify(root):
    """Audit local snapshots and the supplementary caches that have durable digests."""
    counts = dict(windows=0, objects=0, photos=0, landscape=0, surveys=0)
    for name in ("world.sqlite3", "identities.sqlite3", "context.sqlite3", "plots/index.sqlite3"):
        path = root/name
        if not path.exists():
            continue
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)) as db:
            if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError(f"Damaged database {name}")
            if name == "context.sqlite3":
                for data, digest in db.execute("SELECT data,digest FROM windows"):
                    if sha256(data.encode()).hexdigest() != digest:
                        raise ValueError("Damaged context snapshot")
                for key, url, body, digest in db.execute("SELECT key,url,body,digest FROM photos"):
                    if sha256(url.encode()).hexdigest() != key:
                        raise ValueError("Damaged photo URL")
                    if body is not None:
                        if sha256(body).hexdigest() != digest:
                            raise ValueError("Photo checksum mismatch")
                        counts["photos"] += 1
            if name == "world.sqlite3":
                for (window,) in db.execute("SELECT id FROM windows"):
                    result = restore(root, window, False)
                    if len({f["world_id"] for f in result["features"]}) != result["count"]:
                        raise ValueError("Multiple objects share a world ID")
                    counts["windows"] += 1
                    counts["objects"] += len(result["features"])
    for path in (root/"landscape").glob("*.json"):
        info = json.loads(path.read_bytes())
        if "sha256" in info:
            key = info["sha256"]
            if not re.fullmatch("[0-9a-f]{64}", key) or digest_file(path.with_name(key)) != key:
                raise ValueError("Damaged landscape snapshot")
            counts["landscape"] += 1
    folder = root/"tokyo-lidar"
    for tile, (_, _, size, digest) in rail_samples.TILES.items():
        archive = folder/(tile+".zip")
        index = rail_samples._index_path(folder, tile)
        if not (archive.exists() or index.exists()):
            continue
        if archive.stat().st_size != size or digest_file(archive) != digest:
            raise ValueError("Damaged survey archive " + tile)
        if index.exists():
            with ZipFile(index) as cells:
                if cells.testzip() is not None:
                    raise ValueError("Damaged cell index " + tile)
        counts["surveys"] += 1
    return counts


def inspect(root, identity, window=None, full=False, photo=False):
    with closing(sqlite3.connect((root/"world.sqlite3").as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        row = db.execute("""SELECT window, objects.data, digest, windows.data
            FROM objects JOIN windows ON windows.id=objects.window
            WHERE (world_id=? OR source_id=?) AND (? IS NULL OR window=?)
            ORDER BY updated DESC,window,source_id LIMIT 1""", (identity, identity, window, window)).fetchone()
        if not row:
            raise ValueError("Object not found in the selected snapshots")
        window, data, digest, metadata = row
        if sha256(data.encode()).hexdigest() != digest:
            raise ValueError("Object checksum mismatch")
        f, meta = json.loads(data), json.loads(metadata)
        if not full:
            if f.get("design"):
                f["design"].pop("profile", None)
            for key in ("paths", "surfaces", "profile"):
                f.pop(key, None)
        f.update(window=window, bbox=meta["bbox"], publisher=meta["sources"][f["source"]]["publisher"])
        draft = meta.get("environment", {})
        site = next((r for r in draft.get("buildings", []) if r["feature"] == f["index"]), None)
        if site:
            record = site.get("record")
            f["building"] = site if full else dict(
                style=record and record["style"], build=record and record["build"]["id"],
                profile=site.get("traits", {}).get("profile"), issues=site["issues"])
        if full and draft:
            f["objects"] = [o for o in draft["objects"] if o["feature"] == f["index"]]
        if full:
            f["frame"] = meta["frame"]
            if f.get("network"):
                ids = set(f["network"]["edge_ids"])
                graph = meta.get("graph", {})
                f["edges"] = [edge for edge in graph.get("edges", []) if edge["id"] in ids]
                f["movements"] = [m for m in graph.get("movements", []) if m[1] in ids]
                f["blocked"] = [m for m in graph.get("turns", {}).get("blocked", []) if m[1] in ids]
            if f["kind"] == "railway":
                f["reconstructed_runs"] = [run for run in meta.get("reconstruction", {}).get("runs", [])
                                             if f["index"] == run["feature"]]
                f["spans"] = [span for span in meta.get("viaducts", {}).get("spans", [])
                              if f["index"] in span["features"]]
            keys = {f["source"]}
            if site:
                keys.update(v["source"] for evidence in site["evidence"].values() for v in evidence)
            if f.get("network"):
                keys.add("osm-turns")
            if f.get("outline"):
                keys.add("osm-sites")
            keys.update(key.partition("/")[0] for key in f.get("evidence", {}).get("matches", {}))
            if f.get("reconstructed_runs"):
                # Adjacent tracks, road surfaces and terrain may supply context across a join.
                keys.update(k for k, s in meta["sources"].items()
                            if s.get("format") in ("overpass", "citygml") or k == "tokyo-lidar")
                source = meta.get("terrain", {}).get("source")
                if isinstance(source, str):
                    keys.add(source)
            if f.get("evidence", {}).get("tiles"):
                keys.add("tokyo-lidar")
            f["sources"] = {k: meta["sources"][k] for k in keys if k in meta["sources"]}
        if f.get("nearby"):
            f["photos"] = []
            for _, wid in f["nearby"]:
                row = db.execute("SELECT data,digest FROM objects WHERE window=? AND world_id=?",
                                 (window, wid)).fetchone()
                if not row or sha256(row[0].encode()).hexdigest() != row[1]:
                    raise ValueError("Missing or damaged photo record")
                f["photos"].append(json.loads(row[0])["attrs"])
        if photo:
            options = [f["attrs"]] if f["kind"] == "photo" else f.get("photos", [])
            if not options:
                raise ValueError("No photo reference near this object")
            attrs = options[0]
            jpeg = context_layers.thumbnail(root, attrs["preview"], True)
            if not jpeg:
                raise ValueError("Preview unavailable")
            folder = root/"previews"
            folder.mkdir(exist_ok=True)
            path = folder/(attrs["preview"]+".jpg")
            path.with_suffix(".json").write_text(encode(attrs), encoding="utf-8")
            path.write_bytes(jpeg)
            f["preview_file"] = str(path)
        return f


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--window")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--photo", action="store_true", help="Fetch one nearby Commons preview with credit")
    parser.add_argument("id", nargs="?")
    args = parser.parse_args()
    try:
        root = args.store.expanduser().resolve()
        if args.verify:
            print(encode(verify(root)))
        elif args.id:
            print(encode(inspect(root, args.id, args.window, args.full, args.photo)))
        else:
            print(encode(recent(root)))
    except (sqlite3.Error, ValueError, OSError, BadZipFile, HTTPException) as error:
        parser.error(str(error))
