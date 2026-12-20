# World Store

A standalone desktop tool for exploring [Japan Horizon source data](../../docs/world/RESEARCH.md). It runs offline in Python 3.9 or later with the standard library and SQLite R*Tree support. No game, Rust build, server, API key or additional package is required.

## Open the pilot

Open the generated `akihabara.html` in a browser. Click a shape to inspect it and use **Next** at overlaps. Drag to pan, scroll to zoom and select **Fit** to reset. Compare the rail bridge and tunnel layers with the reference corridors. The switch counts refer to source features in the selected area. Several rail segments can share one viaduct.

For the command line, run from the repository root. Set `JH_WORLD_STORE` to your private data directory or use `--store DIRECTORY` before a command. The examples use the sibling folder of the world worktree. On Windows, use Python in UTF-8 mode for redirected output.

```sh
export JH_WORLD_STORE="../japan_horizon_world_data"
python3 tools/world-store/world_store.py list
python3 tools/world-store/world_store.py verify
python3 tools/world-store/world_store.py query --bbox 139.76824 35.69535 139.77376 35.69985 --kind railway --limit 3
python3 tools/world-store/world_store.py inspect rail-osm/way/1410539131
python3 tools/world-store/world_store.py preview --bbox 139.76824 35.69535 139.77376 35.69985 --title "Manseibashi" --output "$JH_WORLD_STORE/mansei.html"
```

Coordinates are west, south, east, north in degrees. Queries return compact JSON without vertices, ordered by source and ID. Check `truncated` or narrow the area. The preview accepts up to 15,000 features and needs a new output filename. The HTML contains actual data with attribution. Keep previews private pending license review.

## Import a snapshot

Place trusted local inputs outside the repository. Create a JSON manifest beside them. The following example describes a small Overpass response containing railway ways with geometry and station nodes. Replace the path, date and query with the exact values for your source. [Sample queries](../../docs/world/RAILWAYS.md) and [supported layers](../../docs/world/AKIHABARA.md) describe the pilot.

```json
{
  "sources": [{
    "key": "rail-osm",
    "path": "rail-geom.json",
    "format": "overpass",
    "publisher": "OpenStreetMap contributors",
    "version": "2026-12-20T00:34:04Z",
    "url": "https://maps.vk.com/osm/tools/overpass/api/interpreter",
    "crs": "OGC:CRS84",
    "license": "ODbL-1.0",
    "credit": "© OpenStreetMap contributors · ODbL 1.0 · https://www.openstreetmap.org/copyright",
    "query": "Record the Overpass query here"
  }]
}
```

```sh
python3 tools/world-store/world_store.py import ../inputs/sources.json
python3 tools/world-store/world_store.py manifest > "$JH_WORLD_STORE/manifest.json"
```

All fields in this example except `query` are required. Optional metadata such as survey date, retrieval date, query, archive member, permissions and terms stays with the record. Add `sha256` to pin the input before reading it. Keep credentials and personal data out of manifests. File paths resolve relative to the manifest.

| Format | CRS and accepted records |
| --- | --- |
| `citygml` | `EPSG:6697` CityGML 2.0. Buildings, roads, bridges, street furniture and water from the pilot. One uncompressed GML member per source. |
| `overpass` | `OGC:CRS84` longitude and latitude. Small JSON responses from `out geom` with street and rail ways and railway station or crossing nodes. |
| `rail-reference` | `OGC:CRS84` Chiyoda related ZIP with station Point and route LineString or MultiLineString GeoJSON. IDs use file order within the snapshot. |

**Storage.** The first import creates `catalog.sqlite3` and `objects/`. Each object contains the original bytes named by SHA-256. The database holds provenance, selected attributes and preview geometry with a spatial index. Reimporting the same manifest is safe. A changed file needs a new key. Identical content under two keys is rejected. Use a separate directory when comparing releases to avoid overlapping versions in a preview.

**Recovery.** A failed batch rolls back its catalog entries and may leave complete unreferenced objects. Keep the previous catalog. Correct the input and retry. The `manifest` command exports a sorted inventory with hashes and relative paths. Save it in the store root after successful imports. To rebuild, import that file into an empty store with the original `objects/` still beside the manifest. Run `verify` to check SQLite consistency, source bytes and index counts. An empty catalog alone does not prove any data was imported.

**Limits.** The preview tests path bounds, draws exterior rings and uses a local approximation for scale. It does not transform datums or model holes, routing, grade separation or collisions. Roof proxies are labeled. Z values refer to sampled faces. Keep full source geometry for a future compiler. Only validated, baked data should cross into the game.

## Test without maps

```sh
python3 -m unittest discover -s tools/world-store -v
```

The tests use synthetic records. The private pilot contains 13 files and 10,292 records. Its 500 m preview includes 1,077 records, with 15 reference records initially hidden. Buildings whose ground geometry or roof proxy bounds touch the window are included, so the count can exceed the [428 buildings selected by roof center](../../docs/world/AKIHABARA.md).
