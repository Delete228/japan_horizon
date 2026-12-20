#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Local source snapshots and spatial previews for Japan Horizon. No network access."""

import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
from zipfile import BadZipFile

from sources import READERS


SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE sources (
    key TEXT PRIMARY KEY, metadata TEXT NOT NULL, digest TEXT NOT NULL UNIQUE,
    bytes INTEGER NOT NULL, records INTEGER NOT NULL
);
CREATE TABLE features (
    row_id INTEGER PRIMARY KEY, source TEXT REFERENCES sources(key),
    id TEXT NOT NULL, kind TEXT NOT NULL, paths TEXT NOT NULL, attrs TEXT NOT NULL,
    UNIQUE (source, id)
);
CREATE VIRTUAL TABLE bounds USING rtree(row_id, west, east, south, north);
PRAGMA user_version = 1;
COMMIT;
"""


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def connect(root, create=False):
    if create:
        root.mkdir(parents=True, exist_ok=True)
    path = root / "catalog.sqlite3"
    if not create and not path.is_file():
        raise ValueError("No catalog here. Import a manifest first.")
    db = sqlite3.connect(path.as_uri() + ("?mode=rwc" if create else "?mode=ro"), uri=True)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if create and not version and not db.execute("SELECT 1 FROM sqlite_master").fetchone():
            db.executescript(SCHEMA)
        elif version != 1:
            raise ValueError("Unsupported catalog version")
        return db
    except Exception:
        db.close()
        raise


def digest_file(path, target=None):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
            if target is not None:
                target.write(chunk)
    return digest.hexdigest()


def check_bounds(values):
    w, s, e, n = values
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise ValueError("Expected west south east north in degrees")
    return values


def extent(paths):
    w, s, e, n = 180, 90, -180, -90
    if not paths or not all(paths):
        raise ValueError("Empty geometry")
    for path in paths:
        for x, y in path:
            if type(x) not in (int, float) or type(y) not in (int, float):
                raise ValueError("Expected numeric coordinates")
            if not (-180 <= x <= 180 and -90 <= y <= 90):
                raise ValueError("Invalid longitude or latitude")
            w, s, e, n = min(w, x), min(s, y), max(e, x), max(n, y)
    return w, e, s, n


def import_one(db, root, manifest_dir, entry):
    metadata = dict(entry)
    path = manifest_dir / metadata.pop("path")
    expected = metadata.pop("sha256", None)
    if "bytes" in metadata or "records" in metadata:
        raise ValueError("Source metadata cannot override catalog counts")
    for name in ("key", "format", "publisher", "url", "version", "crs", "license", "credit"):
        if not isinstance(metadata.get(name), str) or not metadata[name].strip():
            raise ValueError(f"Missing {name} for {path.name}")
    key = metadata["key"]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", key):
        raise ValueError("Use only letters, digits, underscores and hyphens in a source key")
    if metadata["format"] not in READERS:
        raise ValueError("Unknown source format")
    crs, reader = READERS[metadata["format"]]
    if crs != metadata["crs"]:
        raise ValueError(f"Expected {crs} for {key}")

    # Index the bytes we actually copied. A failed batch may leave a complete
    # unreferenced blob. A retry can safely reuse it. No partial file is cataloged.
    objects = root / "objects"
    objects.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=objects) as tmp:
        temp = Path(tmp) / "copy"
        with temp.open("wb") as target:
            digest = digest_file(path, target)
        if expected is not None and digest != expected:
            raise ValueError(f"Checksum mismatch for {key}")
        blob = objects / digest
        if blob.exists():
            if digest_file(blob) != digest:
                raise ValueError(f"Damaged object for {key}")
        else:
            temp.replace(blob)

    previous = db.execute("SELECT * FROM sources WHERE key=? OR digest=?", (key, digest)).fetchone()
    if previous:
        if previous["digest"] == digest and previous["metadata"] == encode(metadata):
            return
        raise ValueError(f"Conflicting key or duplicate content for {key}. Use a new key for new data.")
    db.execute("INSERT INTO sources VALUES (?,?,?,?,0)",
               (key, encode(metadata), digest, blob.stat().st_size))
    count = 0
    for kind, feature_id, paths, attrs in reader(blob):
        box = extent(paths)
        row = db.execute("INSERT INTO features(source,id,kind,paths,attrs) VALUES(?,?,?,?,?)",
                         (key, feature_id, kind, encode(paths), encode(attrs)))
        db.execute("INSERT INTO bounds VALUES(?,?,?,?,?)", (row.lastrowid, *box))
        count += 1
    if not count:
        raise ValueError(f"No features for {key}")
    db.execute("UPDATE sources SET records=? WHERE key=?", (count, key))


def ingest(db, root, manifest):
    entries = json.loads(manifest.read_bytes())["sources"]
    if not isinstance(entries, list) or not entries:
        raise ValueError("Expected a non-empty sources list")
    with db:
        db.execute("BEGIN IMMEDIATE")
        for entry in entries:
            import_one(db, root, manifest.parent, entry)


def inventory(db):
    for row in db.execute("SELECT * FROM sources ORDER BY key"):
        yield {**json.loads(row["metadata"]), "sha256": row["digest"],
               "path": "objects/" + row["digest"], "bytes": row["bytes"], "records": row["records"]}


def snapshot_manifest(db):
    entries = []
    for row in inventory(db):
        entries.append({k: v for k, v in row.items() if k not in ("bytes", "records")})
    return {"sources": entries}


def verify(db, root):
    if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
        raise ValueError("Damaged catalog")
    count = 0
    for source in inventory(db):
        path = root / source["path"]
        if path.stat().st_size != source["bytes"] or digest_file(path) != source["sha256"]:
            raise ValueError(f'Damaged object for {source["key"]}')
        total = db.execute("SELECT count(*) FROM features JOIN bounds USING(row_id) WHERE source=?",
                           (source["key"],)).fetchone()[0]
        if total != source["records"]:
            raise ValueError(f'Index count mismatch for {source["key"]}')
        count += total
    return count


def feature(row):
    item = {"id": row["source"] + "/" + row["id"], "source": row["source"],
            "kind": row["kind"], "attrs": json.loads(row["attrs"])}
    return item


def query(db, bbox, kind=None, limit=20, geometry=False):
    w, s, e, n = check_bounds(bbox)
    sql = """SELECT features.* FROM bounds JOIN features USING(row_id)
             WHERE west<=? AND east>=? AND south<=? AND north>=?
             AND (? IS NULL OR kind=?) ORDER BY source,id"""
    rows = db.execute(sql, (e, w, n, s, kind, kind))
    result = []
    for row in rows:
        # A single river can have thousands of disconnected triangles. Its
        # overall envelope can span neighborhoods without water.
        paths = []
        for path in json.loads(row["paths"]):
            left, right, bottom, top = extent([path])
            if left <= e and right >= w and bottom <= n and top >= s:
                paths.append(path)
        if paths:
            if len(result) == limit:
                return {"features": result, "truncated": True}
            item = feature(row)
            if geometry:
                item["paths"] = paths
            result.append(item)
    return {"features": result, "truncated": False}


def preview(db, bbox, title, output):
    result = query(db, bbox, limit=15000, geometry=True)
    if result["truncated"]:
        raise ValueError("Select a smaller area for preview")
    if not result["features"]:
        raise ValueError("Nothing intersects this area")
    keys = {item["source"] for item in result["features"]}
    credits = sorted({s["credit"] for s in inventory(db) if s["key"] in keys})
    payload = encode(dict(result, bbox=bbox, title=title, credits=credits)).replace("<", r"\u003c")
    template = Path(__file__).with_name("viewer.html").read_text(encoding="utf-8")
    if template.count("__WORLD_DATA__") != 1:
        raise ValueError("Invalid viewer template")
    with output.open("x", encoding="utf-8") as file:
        file.write(template.replace("__WORLD_DATA__", payload))
    return len(result["features"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=os.getenv("JH_WORLD_STORE"),
                        help="Data directory outside Git, or set JH_WORLD_STORE")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("import", help="Add a batch of local sources").add_argument("manifest", type=Path)
    commands.add_parser("list", help="Show source keys, counts and digests")
    commands.add_parser("manifest", help="Write a portable source manifest to stdout")
    commands.add_parser("verify", help="Check archived bytes and index counts")
    commands.add_parser("inspect", help="Look up a source/id").add_argument("id")
    find = commands.add_parser("query", help="Find features by bounding box")
    find.add_argument("--kind")
    find.add_argument("--limit", type=int, default=20)
    render = commands.add_parser("preview", help="Write a standalone HTML map")
    render.add_argument("--output", type=Path, required=True)
    render.add_argument("--title", default="Japan Horizon")
    for sub in (find, render):
        sub.add_argument("--bbox", type=float, nargs=4, required=True, metavar=("W", "S", "E", "N"))

    args = parser.parse_args()
    if not args.store:
        parser.error("Specify --store or set JH_WORLD_STORE")
    root = args.store.expanduser().resolve()
    try:
        with closing(connect(root, args.command == "import")) as db:
            if args.command == "import":
                ingest(db, root, args.manifest)
            db.execute("BEGIN")  # Keep the feature list and credits on one read snapshot.
            if args.command in ("import", "list"):
                for row in inventory(db):
                    print(row["key"], row["records"], row["bytes"], row["sha256"])
            elif args.command == "manifest":
                print(json.dumps(snapshot_manifest(db), ensure_ascii=False, indent=2))
            elif args.command == "verify":
                print("Verified feature count", verify(db, root))
            elif args.command == "inspect":
                key, _, ident = args.id.partition("/")
                row = db.execute("SELECT * FROM features WHERE source=? AND id=?", (key, ident)).fetchone()
                if not row:
                    raise ValueError("Unknown source/id")
                print(encode(feature(row)))
            elif args.command == "query":
                if not 1 <= args.limit <= 1000:
                    raise ValueError("Query limit must be between 1 and 1000")
                print(encode(query(db, args.bbox, args.kind, args.limit)))
            else:
                print("Preview feature count", preview(db, args.bbox, args.title, args.output))
    except (OSError, sqlite3.Error, BadZipFile, ValueError, TypeError, KeyError, AttributeError) as exc:
        parser.exit(1, f"World store error — {exc}\n")


if __name__ == "__main__":
    main()
