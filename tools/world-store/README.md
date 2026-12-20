# World Store

A standalone desktop tool for exploring [Japan Horizon source data](../../docs/world/RESEARCH.md). It uses Python 3.9 or later with the standard library and SQLite R*Tree support. The browser viewer runs on a local server. The command-line importer and standalone HTML previews work offline. Both tools are independent of the game and Rust workspace.

## Explore a live selection

On macOS, double-click `WorldViewer.command`. On any desktop run the following from the repository root. On Windows use `py -3` in place of `python3`.

```sh
python3 tools/world-store/serve.py --open
```

The viewer opens [on this computer](http://127.0.0.1:18796/) at Akihabara. Keep the terminal open. Press Ctrl+C there to stop. The default store is the sibling folder `japan_horizon_world_data` next to the repository. Set `JH_WORLD_STORE` or pass `--store DIRECTORY` to override it. Use `--port 0` to choose a free port. Use `--offline` to prevent provider requests and disable online locator tiles.

1. Pan the **2D map** and use the wheel to zoom. Faded [GSI tiles](https://maps.gsi.go.jp/development/ichiran.html) outside the rectangle provide context online. Choose **Select area**, then drag a rectangle. Release to fetch missing data. Escape cancels drawing. **Locate** accepts latitude, longitude and side length, and can restore the original Akihabara window.
2. Choose **3D scene**. Drag to orbit, Shift-drag or right-drag to pan. **Fit** restores the whole selection. Hide buildings to see the crossing. The Z slider exaggerates vertical distance only in the scene. WebGL uses depth testing. The software fallback sorts triangles and can misorder overlapping geometry.
3. Open **Crossings** and select a category. Use arrows or click a marker. **Focus** frames the crossing. **Open section** shows a 40 m profile along the street or second track, or west to east for a bridge sample. Hover over a point for its position and elevation. Previous and Next follow the active category.
4. **Layers** controls geometry and markers. **Inspect** shows attributes and source IDs. Click a shape in either view and use **Next** to inspect overlapping objects. **Data credits** lists the sources used. The retry button near the area name checks the last requested rectangle again.

### What loads

The local server binds to IPv4 loopback. Only the viewer assets and JSON endpoints are served. Online mode sends selected coordinates to the VK Maps Overpass endpoint and mesh codes to the [PLATEAU catalog](https://api.plateauview.mlit.go.jp/datacatalog/citygml/m:53394631). The browser requests visible locator tiles directly from GSI. Successful sources stay in the local catalog. A partial failure leaves a source notice and the usable layers. A cached source is a snapshot. To compare newer releases use a separate store.

- OpenStreetMap covers street and railway ways plus railway stations and crossings in the supported queries. A way can be missed if every vertex lies outside the request. For duplicates among overlapping extracts the live viewer keeps the latest returned version per OSM type and ID. This cannot detect deletions.
- PLATEAU supplies supported CityGML roads, buildings, bridges, water and furniture where published. The downloader takes one file per mesh and layer, preferring recent releases and then record counts and detail. The pilot also includes the neighboring Kanda River water file and the Chiyoda route and station archive. Unsupported files and missing layers are reported. Empty provider results expire after 24 hours.
- Two [Tokyo LiDAR sheets](../../docs/world/POINT_CLOUD.md) cover part of Akihabara. A crossing or section touching them can trigger a further 226.5 MB of downloads. The separate point cache and derived triangle indexes are outside the source manifest. Keep the original ZIPs with their credits.
- Select 5 m to 1 km per side and up to 15,000 displayed features. The budget per request is 768 MiB decoded for OSM and PLATEAU combined, including at most 384 MiB per CityGML file and 24 MiB for Overpass. First loading can take minutes. Continued exploration accumulates source files on disk.

### Reading height evidence

The local projection approximates east and north in meters. Only usable nonvertical CityGML triangles contribute road and bridge elevations. The viewer resolves local LOD3 road polygon links and samples LOD2 outer floor and ceiling faces by linear interpolation. It skips missing geometry, holes, nontriangular faces and all-zero groups. A road can include a sidewalk or median. A bridge underside can include a support. Road samples every 0.5 m stop at the rectangle. Airborne sections can extend beyond it into the available sheets.

The **Schematic rails** checkbox controls visual guides in 3D. There are two display planes for elevated rail. An upper guide requires a direct plan crossing with a lower tagged viaduct or a same-name continuation from that crossing. Equal, missing or conflicting levels can overlap. The offsets and ribbon widths are illustrative. OSM layers describe order only. Airborne points are an independent overlay and can show through buildings. Compare the measured bands in the section before deciding what a structure represents.

The scene extrudes building outlines by known height, using the median local building base where ground is missing. Missing heights stay flat. Water, street centerlines, furniture, reference lines and outlines without elevation faces use display planes. Geometry is clipped for inspection and can have open sides. No resulting value certifies a passage or enters driving physics.

## Open a standalone 2D preview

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
node tools/world-store/test_scene.js
```

The tests use synthetic records. Node.js is only needed for the scene tests. The original private pilot contains 13 files and 10,292 records. Its 500 m preview includes 1,077 records, with 15 reference records initially hidden. Buildings whose ground geometry or roof proxy bounds touch the window are included, so the count can exceed the [428 buildings selected by roof center](../../docs/world/AKIHABARA.md).
