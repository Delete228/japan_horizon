# SPDX-License-Identifier: GPL-3.0-only
"""Compile a local, reproducible draft of a saved window, without provider or AI requests."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from math import cos, radians
import os
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory

import building_records
import building_traits as traits
import environment_checks
import environment_land
import registry
import streetscape
import transport_repair
from world_store import encode

HERE = Path(__file__).resolve().parent
SCHEMA = "jh.environment.v1"
RULES = 2
DEFAULT = dict(schema="jh.direction.v1", world_key="japan_horizon", profiles=[], sites={})


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def grid_for(bbox, world_key):
    w, s, e, n = bbox
    lat = (s+n)/2
    return dict(id="grid_"+digest(bbox)[:20], origin_lon_lat=[(w+e)/2, lat],
                meters_per_degree=[111320*cos(radians(lat)), 110950],
                axes=["east", "north", "up"], elevation="source meters, no datum correction",
                world_key=world_key)


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate direction key")
    return obj


def configuration(root):
    path = root / "environment" / "v1" / "direction.json"
    spec = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique) if path.exists() else DEFAULT
    if (not isinstance(spec, dict) or spec.keys() != DEFAULT.keys() or spec["schema"] != DEFAULT["schema"]
            or not isinstance(spec["world_key"], str) or not re.fullmatch("[a-z0-9_]{1,64}", spec["world_key"])
            or not isinstance(spec["sites"], dict)):
        raise ValueError("Expected jh.direction.v1 with a world key, profiles and sites")
    for key, site in spec["sites"].items():
        if (not traits.identifier(key) or not isinstance(site, dict)
                or not {"base_sha256", "reason"} < site.keys() <= {
                    "base_sha256", "reason", "build", "generation_key", "values", "style", "district"}
                or not isinstance(site["reason"], str) or not site["reason"].strip()
                or not isinstance(site["base_sha256"], str)
                or not re.fullmatch("[0-9a-f]{64}", site["base_sha256"])):
            raise ValueError("Missing or invalid direction for site " + key)
        traits.validate(site.get("values", {}))
    return dict(spec, profiles=traits.profiles(spec["profiles"]))


def fingerprint(spec):
    return digest([RULES, spec, traits.CATALOG, traits.PALETTES])


def direct(row, grid, spec):
    r = row["record"]
    row["traits"] = traits.generate(r, grid, spec["profiles"])
    building_records.validate(r)
    row["base_sha256"] = digest([r, row["traits"]])
    edit = spec["sites"].get(r["id"])
    if edit:
        if edit["base_sha256"] != row["base_sha256"]:
            row["issues"].append("stale_direction")
        else:
            updated = {k: v for k, v in r.items() if k != "appearance"}
            for key in ("build", "generation_key", "style", "district"):
                if key in edit:
                    updated[key] = edit[key]
            building_records.validate(updated)
            row["traits"] = traits.generate(updated, grid, spec["profiles"], edit.get("values"))
            building_records.validate(updated)
            row["record"] = updated
            row["direction"] = edit
            if building_records.entrance(updated) != building_records.entrance(r):
                row["approach"] = None
                row["issues"].append("recheck_entrance")
            r = updated
    if r["build"]["mode"] != "generator":
        row["issues"].append("check_asset_fit")
    for key in ("build", "generation_key", "style", "district"):
        if key in row.get("direction", {}):
            row["evidence"].setdefault(key, []).append(
                dict(state="authored", source="jh.direction.v1", record=r["id"], confidence="high"))
    for key, path in traits.BRIDGE.items():
        if key in r.get("appearance", {}):
            origins = row["traits"]["origins"]
            authored = path in origins["authored"] or path in origins["profile"]
            ref = r["id"] if path in origins["authored"] else row["traits"]["profile"] or r["id"]
            row["evidence"]["appearance."+key] = [dict(
                state="authored" if authored else "generated", source="jh.traits.v1",
                record=ref, confidence="unknown")]


def build(result, spec, reviews=None):
    grid = grid_for(result["bbox"], spec["world_key"])
    rows = building_records.build(result, grid, reviews, protected=spec["sites"])
    applied = {}
    ids, landmarks = set(), set()
    for row in rows:
        row["owner"] = result["features"][row["feature"]]["world_id"]
        if "review" in row:
            if row["owner"] in spec["sites"]:
                raise ValueError("Building reviews cannot override explicit site direction")
            applied[row["owner"]] = row["review"]
        if row.get("approach"):
            road = result["features"][row["approach"]["feature"]]
            row["approach"]["road_id"] = road["world_id"]
        if not row["record"]:
            continue
        direct(row, grid, spec)
        r = row["record"]
        if r["id"] in ids:
            raise ValueError("Duplicate building identity")
        ids.add(r["id"])
        if r["build"]["mode"] == "landmark":
            model = r["build"]["id"]
            if model in landmarks:
                raise ValueError("Duplicate landmark assignment for " + model)
            landmarks.add(model)
    items = environment_land.build(result, grid) + streetscape.build(result, grid)
    if len({o["id"] for o in items}) != len(items):
        raise ValueError("Duplicate environment object identity")
    items, rejected = environment_checks.resolve(result, grid, rows, items)
    for o in items:
        o["owner"] = result["features"][o["feature"]]["world_id"]
    items.sort(key=lambda o: o["id"])
    rows.sort(key=lambda r: result["features"][r["feature"]]["world_id"])
    stats = dict(buildings=len(ids), unresolved=len(rows)-len(ids),
                 styles=dict(Counter(r["record"]["style"] for r in rows if r["record"])),
                 generators=dict(Counter(r["record"]["build"]["id"] for r in rows if r["record"])),
                 profiles=sum(bool(r.get("traits", {}).get("profile")) for r in rows),
                 traits=len(traits.FIELDS), objects=dict(Counter(o["kind"] for o in items)),
                 states=dict(Counter(o["state"] for o in items)), rejected=rejected,
                 issues=dict(Counter(issue for r in rows for issue in r["issues"])))
    draft = dict(schema=SCHEMA, rules=RULES, inputs=fingerprint(spec), grid=grid, stats=stats,
                 buildings=rows, objects=items)
    if applied:
        draft["review_sha256"] = digest(applied)
    return draft


def ensure(root, result, progress, force=False):
    spec = configuration(root)
    old = result.get("environment", {})
    repaired = transport_repair.repair(result)
    if force or repaired or old.get("schema") != SCHEMA or old.get("inputs") != fingerprint(spec):
        progress("Generating land, buildings and street details")
        result["environment"] = build(result, spec)
    return result["environment"]


def write_site(folder, row):
    """Write one site and its separate appearance and provenance records."""
    key = row["record"]["id"]
    if not traits.identifier(key) or row["traits"]["id"] != key:
        raise ValueError("Unsafe or mismatched building ID")
    hashes = {}
    for sub, field in (("sites", "record"), ("evidence", "evidence"), ("traits", "traits")):
        value = row[field]
        with (folder/sub/(key+".json")).open("xb") as handle:
            handle.write(encode(value).encode())
        hashes[sub] = digest(value)
    return hashes


def export(result, target):
    """Publish a fresh snapshot as a directory. Never mix two overlapping selections."""
    if target.is_relative_to(HERE.parents[1]) or target.exists():
        raise ValueError("Choose a new output folder outside the repository")
    target.parent.mkdir(parents=True, exist_ok=True)
    data = result["environment"]
    with TemporaryDirectory(dir=target.parent) as tmp:
        root = Path(tmp)
        folder = root / "buildings" / "v1"
        for sub in ("sites", "evidence", "traits"):
            (folder / sub).mkdir(parents=True)
        entries = {}
        for row in data["buildings"]:
            if not row["record"]:
                continue
            entries[row["record"]["id"]] = write_site(folder, row)
        (folder / "catalog.json").write_bytes(encode(traits.CATALOG).encode())
        (folder / "draft.json").write_bytes(encode(dict(
            schema="jh.draft.v1", world_key=data["grid"]["world_key"], grid=data["grid"],
            rules=data["rules"], inputs=data["inputs"], entries=entries, sources=result.get("sources", {}),
            terrain_sha256=digest(result.get("terrain", {})), catalog_sha256=digest(traits.CATALOG),
            bbox=result["bbox"], environment_sha256=digest(data))).encode())
        (root / "terrain.json").write_bytes(encode(result.get("terrain", {})).encode())
        (root / "environment.json").write_bytes(encode(data).encode())
        root.rename(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=os.getenv("JH_WORLD_STORE"),
                        help="Private data directory outside Git, or set JH_WORLD_STORE")
    parser.add_argument("--window", required=True, help="Saved selection key from the Layers tab")
    parser.add_argument("--export", type=Path, help="Write a new private snapshot directory")
    parser.add_argument("--save", action="store_true", help="Update the saved environment for this selection")
    args = parser.parse_args()
    if not args.store:
        parser.error("Specify --store or set JH_WORLD_STORE")
    root = args.store.expanduser().resolve()
    try:
        if root.is_relative_to(HERE.parents[1]):
            raise ValueError("Choose a data directory outside the repository")
        result = registry.restore(root, args.window, False)
        if "reconstruction" not in result or "graph" not in result:
            raise ValueError("Refresh the transport selection in the viewer first")
        previous = result.get("environment")
        data = ensure(root, result, lambda _: None, force=True)
        if args.export:
            export(result, args.export.expanduser().resolve())
        if args.save:
            registry.save_environment(root, result, previous)
        print(encode(dict(window=args.window, sha256=digest(data), stats=data["stats"])))
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.exit(1, f"Environment error — {exc}\n")


if __name__ == "__main__":
    main()
