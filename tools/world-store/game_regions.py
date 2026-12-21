#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Build small Tokyo benchmark networks from pinned OSM and GSI snapshots."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
from urllib.parse import urlencode

import acquire
import authoring
import island
import island_dem
import movements
import network
import network_graph
import production
import roadgraph
import source_area
from world_store import encode


AREA_KM2 = {"wards": 627.51, "tama": 1159.81}
# Hand-selected study centers in degrees. Each center identifies a stress test.
SITES = {
    "game_"+key: dict(region=region, kind=kind, lon=x, lat=y)
    for region, sites in (
        ("wards", (
            ("shinjuku", "station", 139.700, 35.691),
            ("shibuya", "station", 139.702, 35.658),
            ("ueno", "station", 139.777, 35.713),
            ("tokyo_station", "station", 139.767, 35.681),
            ("ginza", "retail", 139.765, 35.671),
            ("hamazakibashi", "interchange", 139.762, 35.656),
            ("ohashi", "interchange", 139.686, 35.651),
            ("oi", "interchange", 139.751, 35.594),
            ("kasai", "interchange", 139.860, 35.648),
            ("ariake", "waterfront", 139.793, 35.631),
            ("haneda", "waterfront", 139.753, 35.550),
            ("oshiage", "station", 139.813, 35.710),
            ("ikebukuro", "station", 139.711, 35.730),
            ("sangenjaya", "retail", 139.670, 35.644),
            ("koenji", "residential", 139.648, 35.709),
            ("nakano", "residential", 139.669, 35.712),
            ("nerima", "residential", 139.641, 35.740),
            ("itabashi", "interchange", 139.714, 35.748),
            ("akabane", "residential", 139.721, 35.778),
            ("kitasenju", "station", 139.805, 35.749),
            ("machiya", "residential", 139.780, 35.743),
            ("kameari", "residential", 139.847, 35.768),
            ("korakuen", "retail", 139.751, 35.708),
        )),
        ("tama", (
            ("kichijoji", "station", 139.580, 35.703),
            ("mitaka", "residential", 139.561, 35.690),
            ("chofu", "interchange", 139.534, 35.658),
            ("fuchu", "retail", 139.480, 35.672),
            ("tachikawa", "station", 139.414, 35.698),
            ("machida", "station", 139.446, 35.543),
            ("tama_center", "hills", 139.425, 35.625),
            ("hino", "hills", 139.397, 35.659),
            ("takao", "hills", 139.269, 35.633),
            ("ome", "hills", 139.258, 35.790),
            ("mizuho", "rural", 139.346, 35.771),
            ("itsukaichi", "hills", 139.228, 35.732),
            ("okutama", "hills", 139.096, 35.809),
        )),
    ) for key, kind, x, y in sites
}
SCHEMA = "jh.region_sample.v1"


def bounds(site):
    lon, lat = site["lon"], site["lat"]
    dx, dy = (250 / scale for scale in source_area._scale(lat))
    return [round(v, 7) for v in (lon-dx, lat-dy, lon+dx, lat+dy)]


def query(box):
    w, s, e, n = box
    return (f"[out:json][timeout:20][bbox:{s:.7f},{w:.7f},{n:.7f},{e:.7f}];"
            f"({acquire.STREET};{acquire.RAIL.split(';')[0]};way[natural=water];);"
            "out geom;rel[type=restriction];out body;")


def parse(raw, box):
    data = json.loads(raw)
    relations = [row for row in data["elements"] if row["type"] == "relation"]
    rules, version = movements.read(dict(data, elements=relations))
    objects = {}
    attrs = roadgraph.FIELDS | {"railway", "water", "waterway", "natural"}
    for row in data["elements"]:
        if row["type"] != "way":
            continue
        tags = {k: v for k, v in row["tags"].items() if k in attrs}
        kind = "street" if "highway" in tags else "railway" if "railway" in tags else "water"
        path = [[p["lon"], p["lat"]] for p in row["geometry"]]
        if (len(path) != len(row["nodes"]) or len(path) < 2 or
                any(type(ref) is not int or ref <= 0 for ref in row["nodes"])):
            raise ValueError("Incomplete OSM way")
        for point in path:
            source_area._point(point)
        if kind == "water" and (len(path) < 4 or path[0] != path[-1]):
            continue
        source = f"osm/way/{row['id']}/{kind}"
        wid = network_graph.key("world", source)
        if wid in objects:
            raise ValueError("Duplicate OSM way")
        objects[wid] = dict(world_id=wid, source_key=source, kind=kind, attrs=tags,
                            node_ids=row["nodes"], paths=[path])
    if not any(o["kind"] == "street" for o in objects.values()):
        raise ValueError("No roads in this window")
    return dict(schema=SCHEMA, objects=objects, rules=rules, bbox=box,
                osm=dict(url=acquire.OVERPASS, query=query(box), sha256=sha256(raw).hexdigest(),
                         version=version, license="ODbL-1.0", credit="© OpenStreetMap contributors",
                         terms=acquire.OSM_TERMS))


def window(root, name, online=False):
    box = bounds(SITES[name])
    path = network.base(root)/"regions"/(name+".json")
    if path.exists():
        digest = json.loads(path.read_bytes())["snapshot"]
        data = production.read(network.base(root), digest)
        if data["schema"] != SCHEMA or data["bbox"] != box or data["osm"]["query"] != query(box):
            raise ValueError("Different selection already cached for "+name)
        return digest, data
    if not online:
        raise ValueError("Missing region source. Use fetch first.")
    with TemporaryDirectory() as temp:
        target = Path(temp)/"osm"
        url = acquire.OVERPASS+"?"+urlencode({"data": query(box)})
        acquire._Downloads().get(url, target, 8*acquire.MIB)
        data = parse(target.read_bytes(), box)
    digest = production.pin(network.base(root), data)
    production.atomic(path, encode(dict(snapshot=digest)).encode())
    return digest, production.read(network.base(root), digest)


def fetch(root, names):
    failed = []
    with production.lock(root, "region_fetch"):
        for name in names:
            try:
                _, data = window(root, name, True)
                terrain = island_dem.fetch(root, data["bbox"], 14)
                if terrain["errors"]:
                    raise ValueError(terrain["errors"][0]["error"])
                print(encode(dict(name=name, objects=len(data["objects"]), tiles=terrain["available"])),
                      flush=True)
            except acquire.ERRORS as exc:
                print(f"{name} failed: {exc}", file=sys.stderr, flush=True)
                failed.append(name)
            time.sleep(1)
    if failed:
        raise ValueError("Retry fetch for " + ", ".join(failed))


def terrain(root, names):
    """Pin an independent atlas without changing the island viewer's current revision."""
    parent = island._current(root)
    if parent is None:
        raise ValueError("Prepare the island overview first")
    record = production.read(island._base(root), parent)
    record["dem"] = island_dem.Atlas(root).index
    have = {(r["model"], r["z"], r["x"], r["y"])
            for field in ("tiles", "missing") for r in record["dem"][field]}
    for name in names:
        for tile in island_dem.plan(bounds(SITES[name]), 14):
            if tile not in have:
                raise ValueError("Fetch missing elevation coverage for "+name)
    return production.pin(island._base(root), record)


def freeze(name, digest, data, terrain_revision):
    objects = data["objects"]
    features = [dict(world_id=key, kind=obj["kind"]) for key, obj in sorted(objects.items())
                if obj["kind"] in ("street", "railway")]
    box = data["bbox"]
    frame = network_graph.frame_for([box])
    shot = dict(features=features, bbox=box, window=digest[:20], snapshot=digest,
                turns=data["osm"])
    return dict(schema="jh.network_inputs.v1", project=name, sources=digest,
                terrain=terrain_revision, frame=frame, boxes=[network_graph.local_box(frame, box)],
                shots=[shot], objects=objects, missing_turns=[], disputed_turns=[], rules=data["rules"])


def build(root, name, atlas, studio):
    start = time.perf_counter()
    digest, data = window(root, name)
    pointer = network.pointer(root, name)
    store = network.base(root)
    if pointer.exists():
        row = network.read(root, name)
        if (row.get("sample") != SITES[name] or row["source_revision"] != digest
                or row["project"] != name or row["graph_only"]):
            raise ValueError("Existing run conflicts with "+name)
        check = production.read(store, row["input"])
        if check != freeze(name, digest, data, row["terrain"]):
            raise ValueError("Different inputs already published for "+name)
        production.read(store, row["result"])
        return row
    inputs = freeze(name, digest, data, atlas.revision)
    timings = dict(sources=network.elapsed(start))
    output, review = network.assemble(root, inputs, name, None, 0, timings, atlas, studio, replay=[])
    stats = network.summary(output)
    if not stats["road_km"] or not stats["compiled"] or stats["forbidden"]:
        raise ValueError("Check study window and access rules for "+name)
    publish = time.perf_counter()
    source = production.pin(store, inputs)
    result = production.pin(store, output)
    timings["publish"] = network.elapsed(publish)
    record = dict(schema=network.SCHEMA, name=name, project=name, sample=SITES[name],
                  input=source, result=result, source_revision=digest,
                  terrain=atlas.revision, graph_only=False, stats=stats, timings=timings,
                  review=review, seconds=network.elapsed(start),
                  bytes=(store/"objects"/(result+".json.gz")).stat().st_size)
    with production.lock(root, "network"):
        if pointer.exists():
            raise ValueError("Concurrent publication for "+name)
        production.atomic(pointer, encode(record).encode())
    return record


def run(root, names):
    atlas = island.Island(root, terrain(root, names))
    studio = authoring.open_studio(Path(network.__file__).resolve().parents[2])
    for name in names:
        item = build(root, name, atlas, studio)
        stats = item["stats"]
        print(encode(dict(name=name, seconds=item["seconds"], road_km=stats["road_km"],
                          rail_km=stats["rail_km"], compiled=stats["compiled"],
                          crossing=stats["crossings"])), flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=os.getenv("JH_WORLD_STORE"))
    parser.add_argument("action", choices=("list", "fetch", "build", "verify"))
    parser.add_argument("names", nargs="*", help="Defaults to all study windows")
    args = parser.parse_args(argv)
    names = list(dict.fromkeys(args.names or SITES))
    if not set(names).issubset(SITES):
        parser.error("Unknown study window. Run list for the available names.")
    if args.action == "list":
        for name in names:
            print(encode(dict(name=name, **SITES[name])))
        return
    if not args.store:
        parser.error("Use --store or JH_WORLD_STORE")
    root = args.store.expanduser().resolve()
    if not root.is_dir() or root.is_relative_to(Path(network.__file__).resolve().parents[2]):
        parser.error("Choose an existing private store outside the repository")
    try:
        if args.action == "fetch":
            fetch(root, names)
        elif args.action == "build":
            run(root, names)
        else:
            for name in names:
                print(encode(network.run(root, name, name, replay=True)), flush=True)
    except production.ERRORS + (KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
