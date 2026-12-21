# World Store

A standalone desktop tool for exploring [Japan Horizon source data](../../docs/world/RESEARCH.md). Use Python 3.11 or later for the full workflow including Studio. The basic viewer needs Python 3.9 or later, the standard library and SQLite R*Tree support. The browser viewer runs on a local server. The command-line importer and standalone HTML previews work offline. Both tools are independent of the game and Rust workspace.

## Prepare world sources offline

With a saved selection, run `python3 tools/world-store/world_sources.py --store STORE coverage` from the repository root. Replace `STORE` with the private data directory. The [world sources guide](../../docs/world/WORLD_SOURCES.md) covers polygon and route selection, overlapping windows, revisions, shared points and protected edits. This stage leaves the viewer, published Studio grid and installed map unchanged.

## Fly over Honshu

Use the [terrain flight guide](../../docs/world/ISLAND.md) to prepare a private overview, inspect elevation sources, water, land cover and local edits, or save a polygon for stage 7. With an existing store, run `python3 tools/world-store/island.py --store STORE prepare --overview --pilots` once to download the initial grids. Start the viewer with the same store and choose **Honshu** or open [the flight view](http://127.0.0.1:18796/island). Flight uses local data. Only **Load GSI detail** requests additional grids.

## Reconstruct a transport node

Use the [reconstruction and manual queue guide](../../docs/world/RECONSTRUCTION.md). Start with `python3 tools/world-store/reconstruct.py prepare pilots`, then `work pilots --calls 100` for a bounded batch or `status pilots` to inspect progress. Qwen jobs are serial. The separate Codex lane waits for an explicit review request. Use `publish pilots` and verify the resulting `*_deep` snapshots before relying on them.

## Review the driving network

Run `python3 tools/world-store/gameplay.py verify pilots` to replay saved driving revisions offline. Open **Network → Driving review → Needs work** for an existing `*_play` run. The [driving review guide](../../docs/world/GAMEPLAY.md) covers generating a revision, serial Qwen review and a private MCP trial. The [Tokyo sample](../../docs/world/REGION_SAMPLE.md) measures 36 further areas.

## Test the pavement in game

After the driving review, run `python3 tools/world-store/drive_bake.py akihabara_5x5_play` with `JH_WORLD_STORE` set. Use the [driving surface guide](../../docs/world/DRIVING.md) to run the offline B600 probes, inspect failures and install just the road map. The private output keeps the Studio district on the desktop intact.

## Inspect road and rail networks

Follow the [stage 9 network guide](../../docs/world/NETWORK.md) with prepared world sources, a terrain revision and Python 3.11+. Run `python3 tools/world-store/network_examples.py` for the seven offline examples or `python3 tools/world-store/network.py --store STORE pilots` to compile the three saved surveys. Open **Network** in the viewer to compare measured and fitted profiles, junction geometry, missing turns, support gaps and clearances. The [timing estimator](../../docs/world/NETWORK.md#stage-911-estimate) compares matched batches. These commands leave the installed map unchanged.

Follow [network repair](../../docs/world/NETWORK_REPAIR.md) to group cases and compare alternatives. With the four original runs ready, use `python3 tools/world-store/network_repair.py pilots --fresh` to publish separate `*_fixed` runs. Add `--qwen N` for at most N live serial requests across the batch. Open **Repaired cases** in the network viewer and use **View original here** to compare the same location.

## Explore a live selection

On macOS, double-click `WorldViewer.command`. On any desktop run the following from the repository root. On Windows use `py -3` in place of `python3`.

```sh
python3 tools/world-store/serve.py --open
```

The viewer opens [on this computer](http://127.0.0.1:18796/) at Akihabara. Keep the terminal open. Press Ctrl+C there to stop. The default store is the sibling folder `japan_horizon_world_data` next to the repository. Set `JH_WORLD_STORE` or pass `--store DIRECTORY` to override it. Use `--port 0` to choose a free port. Use `--offline` to disable provider requests, online locator tiles and new Qwen jobs in this viewer. A previously started online worker continues independently.

1. Pan the **2D map** and use the wheel to zoom. Faded [GSI tiles](https://maps.gsi.go.jp/development/ichiran.html) outside the rectangle provide context online. Choose **Select area**, then drag a rectangle. Release to fetch missing data. Escape cancels drawing. **Locate** accepts latitude, longitude and side length, and can restore the original Akihabara window.
2. Choose **3D scene**. Drag to orbit, Shift-drag or right-drag to pan. **Fit** restores the whole selection. Hide buildings to see the crossing. The Z slider exaggerates vertical distance only in the scene. WebGL uses depth testing. The software fallback sorts triangles and can misorder overlapping geometry.
3. Open **Crossings** and select a category. Use arrows or click a marker. **Focus** frames the crossing. **Open section** shows a 40 m profile along the street or second track, or west to east for a bridge sample. Hover over a point for its position and elevation. Previous and Next follow the active category.
4. **Layers** controls geometry and markers. **Inspect** shows attributes and source IDs. Click a shape in either view and use **Next** to inspect overlapping objects. **Data credits** lists the sources used. The retry button near the area name checks the last requested rectangle again.
5. **Aerial** switches the 2D background to GSI photography and dims the fill. **Photos** marks geotagged Wikimedia Commons files in blue. Select a marker or a nearby photo in an object's card for a credited preview. A photo can look in another direction or show a different year.
6. Choose **Locate → Hachioji** to compare a hillside with 35 agricultural fragments. Use **Layers → Parcel boundaries** to check lots. Open **Locate → Saved areas** to restore a stored selection with its original object order, profiles and source notices. The retry button rebuilds from source layers. The viewer reopens a recent nonempty Akihabara snapshot on startup.

### Build and monitor a grid

1. Choose **Generate**. Select a saved center, a grid size and a fresh run ID. For the pilot choose **Akihabara**, **5 × 5** and `akihabara_5x5`.
2. Enable **Fetch online data** for missing sources and **Build Studio models** to prepare a game bake. The four default Studio workers build geometry locally. They never run Qwen in parallel.
3. If [OpenCode and Qwen](../../docs/world/REVIEW_WORKER.md#qwen-through-opencode) are configured, **Start with Qwen** allows the model to receive individual questions and eligible cached thumbnails. **New photos** limits additional downloads. Set **Qwen calls** to zero for **Start generation** without model requests.
4. Open **Grid** for [production progress, pause and resume](../../docs/world/PRODUCTION.md#start-in-the-viewer). Open a cell in either 2D or 3D. Wait for Studio to publish the selected run before choosing [**Bake for game**](../../docs/world/BAKING.md). This replaces the desktop game map with a single file including all three Studio levels per building. Update older clients before loading this format. For Android, [copy it over ADB](../../docs/world/BAKING.md#android).

For the command-line workflow use the private store path in place of `STORE`.

```sh
python3 tools/world-store/production.py --store STORE --run akihabara_3x3 generate --side 3
python3 tools/world-store/production.py --store STORE --run akihabara_3x3 resume
```

Add `--online` for missing public map sources. After [configuring Qwen through OpenCode](../../docs/world/REVIEW_WORKER.md#qwen-through-opencode), append `--qwen 10` to send ten or fewer questions sequentially. Add `--image` to allow verified cached thumbnails. The default Qwen run checks and applies routine choices automatically. Add `--propose-only` to keep the answers for inspection. Use `finalize` for a local check without new model calls. Open a grid tile and choose **World → Explore buildings → Changed buildings** for the differences, or **All reviewed** for decisions that also include confirmations. The commands above collect a draft. Add `--studio CHECKOUT --jobs 4` to `resume` to compile the preview for baking.

Reuse a published grid with `python3 tools/world-store/production.py --store STORE --run district_v2 reprocess --from-run district`. The new run keeps the previous results available. Add `--online --photos 20` at collection time to request a bounded set of eligible road images.

### Preview Studio buildings and structures

Choose **Grid → ready tile → World → Studio block**. Select **Near**, **Mid** or **Far**, or use **Inspect → Load Studio block** for any other building. For a bridge or viaduct use **Explore structures → View in 3D → Isolate structure**. For initial compilation use Python 3.11 or later and a trusted checkout with Studio kit 3. Follow the [project workflow](../../docs/world/AUTHORING.md) to inspect possible overlaps, stage changes to a building, street or structural scene and roll back an accepted revision.

```sh
python3 tools/world-store/authoring.py --store STORE --run RUN --studio CHECKOUT preview --jobs 4
python3 tools/world-store/authoring.py --store STORE --run RUN scenes
```

### Generate the surroundings

Choose **World** in either view to see [the stage 4 preview](../../docs/world/ENVIRONMENT.md). Compare **Source layers** with **Generated** at the same camera position. Select a building style or issue, then choose **Inspect building → View facade**. **Show neighborhood** restores the street view. **Studio JSON** downloads the strict building input. **Appearance** lists the [85 map settings](building_traits.json) and offers a separate download. **Crossings** and **Roads** return to the transport diagnostics.

Rebuild an existing window entirely offline. Use the key from **Layers**. Omit `--save` to leave the saved selection unchanged. An optional `--export` takes a new private directory outside the repository.

```sh
python3 tools/world-store/environment.py --store STORE --window WINDOW_KEY --save --export NEW_DIRECTORY
```

### Check streets and structures

Open [Roads](../../docs/world/ROADS.md) to follow the [third map stage](../../docs/world/ROADMAP.md). **Route → Example** checks a path through the current window. Choose two dots to change the endpoints. **Reverse** checks the opposite direction. **Surface** shows materials, estimated widths and lane counts. Click a road for its sources and profile. **Locate → Edobashi** opens **Levels** for a schematic interchange with 50 crossings. Use **Review** to examine unresolved levels. Switch to **3D scene** to see the separation.

### Compare rail heights

In Akihabara select **Crossings → Survey gaps**, switch to **3D scene** and hide **Buildings**. Change **Rail heights** without moving the camera. The same controls work in **2D map** and on the selected **Rail profile**.

- **Observed** shows the screened airborne returns. Missing readings leave holes. The raw cross section remains available under **Open section**.
- **Reconstructed** is the default. Green marks unchanged observations, amber marks restored intervals and red marks estimates for review. Hover over the legend for lengths. Try **Piers** to see trial supports. Use **Layers → Continuous rail decks** to hide the model.

The [height model](../../docs/world/VIADUCTS.md#continuous-rail-profiles) follows visible elevated tracks and short qualifying embankments. The measurements describe reflecting surfaces. Actual rail head elevation, underside and usable clearance remain unknown. The schematic interchange in **Roads → Levels** stays separate.

### What loads

The local server binds to IPv4 loopback. It serves the viewer, local JSON endpoints and approved JPEG previews. Online mode sends selected coordinates to the VK Maps Overpass endpoint and mesh codes to the [PLATEAU catalog](https://api.plateauview.mlit.go.jp/datacatalog/citygml/m:53394631). The browser requests visible locator and aerial tiles directly from GSI. The local loader sends selected bounds to Wikimedia Commons and the selection center to the GSI reverse geocoder. Further requests use municipality codes, public dataset IDs or tile locations. Successful sources stay in the local catalog. A partial failure leaves a source notice and the usable layers. A cached source is a snapshot. To compare newer releases use a separate store.

- OpenStreetMap provides a separately cached selection of turn restrictions. It also covers street and railway ways plus railway stations and crossings in the supported queries. A way can be missed if every vertex lies outside the request. For duplicates among overlapping extracts the live viewer keeps the latest returned version per OSM type and ID. This cannot detect deletions.
- PLATEAU supplies supported CityGML roads, buildings, bridges, water and furniture where published. The downloader takes one file per mesh and layer, preferring recent releases and then record counts and detail. The pilot also includes the neighboring Kanda River water file and the Chiyoda route and station archive. Unsupported files and missing layers are reported. Empty provider results expire after 24 hours.
- [GSI terrain, Tokyo street trees and OSM land cover](../../docs/world/LANDSCAPE.md) provide ground elevation, tree dimensions and woodland or crop tags. Hiding the relief mesh leaves terrain lookups available.
- [Public-coordinate registration maps and agricultural polygons](../../docs/world/PLOTS.md) use a separate spatial index. Only the central municipality is fetched. The MAFF importer requires an independently cleared extract.
- [Building outlines, shops and photos](#inspect-a-local-object) have separate sanitized snapshots. A selection can add a 16 MiB site extract and 4 MiB of photo metadata. A JPEG preview is limited to 2 MiB and fetched on demand. Locator and aerial tiles require online mode.
- Four [Tokyo LiDAR sheets](../../docs/world/POINT_CLOUD.md) cover the pilot except for a narrow strip along the northern edge. A new selection can trigger a further 443 MB of downloads. The separate point cache and derived triangle indexes are outside the source manifest. Keep the original ZIPs with their credits.
- Select 5 m to 1 km per side and up to 15,000 displayed features. The budget per request is 768 MiB decoded for the core OSM transport and PLATEAU CityGML requests combined, including at most 384 MiB per CityGML file and 24 MiB for Overpass. First loading can take minutes. Continued exploration accumulates source files on disk.

### Reading height evidence

The local projection approximates east and north in meters. Only usable nonvertical CityGML triangles contribute road and bridge elevations. The viewer resolves local LOD3 road polygon links and samples LOD2 outer floor and ceiling faces by linear interpolation. It skips missing geometry, holes, nontriangular faces and all-zero groups. A road can include a sidewalk or median. A bridge underside can include a support. Road samples every 0.5 m stop at the rectangle. Airborne sections can extend beyond it into the available sheets.

Use the **Sōbu**, **Chūō** and **Yasukuni** shortcuts to frame three observed crossings. **Survey gaps** steps through unsupported positions. **Rail profile** and **Road profile** show the selected ways along their length and explain rejected samples. The green strips represent continuous screened airborne observations. Blue strips use supported road elevations. Open [the measurement notes](../../docs/world/PROFILES.md) for the thresholds, profile coverage and examples.

The **Diagram guides** checkbox controls schematic rails, street centerlines and route lines in 3D. Select **Observed** before enabling elevated rail guides. Changing the rail comparison turns guides off. There are two display planes for elevated rail. An upper guide requires a direct plan crossing with a lower tagged viaduct or a same-name continuation from that crossing. Equal, missing or conflicting levels can overlap. The offsets and ribbon widths are illustrative. OSM layers describe order only. Airborne points are an independent overlay and can show through buildings. Compare the measured bands in the section before deciding what a structure represents.

The scene extrudes building outlines by known height, falling back to local relief at the first vertex or the scene base where a ground face is missing. Missing heights stay flat. The relief mesh starts hidden where measured road profiles are available, since independent ground samples may obscure a road surface. Toggle **Relief** to compare. Gray roads without surface models, fields and cover use approximate vertex draping. Water, schematic routes, furniture and unmeasured bridge outlines use display planes. Geometry is clipped for inspection and can have open sides. These display choices do not certify clearance. The game reads a separately baked district.

## Inspect a local object

`world_store.py` queries the original catalog. `registry.py` queries the combined records saved by the viewer. Run from the repository root, using your store path. These examples show an original pilot source ID. You can substitute the `obj_…` ID displayed in **Inspect**.

```sh
export JH_WORLD_STORE="../japan_horizon_world_data"
python3 tools/world-store/registry.py --store "$JH_WORLD_STORE"
python3 tools/world-store/registry.py --store "$JH_WORLD_STORE" rail-osm/way/1410539132
python3 tools/world-store/registry.py --store "$JH_WORLD_STORE" --full rail-osm/way/1410539132
python3 tools/world-store/registry.py --store "$JH_WORLD_STORE" --photo rail-osm/way/1410539132
python3 tools/world-store/registry.py --store "$JH_WORLD_STORE" --verify
```

The default output lists the 50 most recent windows. An ID returns its most recent compact evidence record. Add `--window KEY` to select a particular rectangle. Use `--full` for geometry, source credits, metric frame and samples. Only `--photo` enables a network request in this CLI. It returns `preview_file` for the nearest candidate and writes a JSON credit file alongside the JPEG in `previews/`. With no suitable photo, retain unknown appearance.

### Matching and limitations

- **Buildings.** Compare simple PLATEAU ground exteriors with closed OSM building ways using a 48 × 48 approximate intersection-over-union grid. Require 75% overlap and no competing match at 30% or above in either direction. Only fill missing attributes. Keep original tags, overlap, per-field origin and differences. Reject ambiguous height units and floor ranges. Unpaired OSM outlines stay visible through a separate layer. Multiple exterior parts, holes, missed ways and boundary clipping limit the match.
- **Nearby features.** Associate shop and amenity nodes only with a unique containing footprint. Preserve explicit level tags. A parcel hint tests the footprint bounding-box center if inside the building. Photo distances also use bounding-box centers. Retain up to two nearby photos within 100 m. None of these tests establishes a tenant's floor, ownership or a camera's subject.
- **Photo sources.** A [Commons geosearch](https://www.mediawiki.org/wiki/API:Geosearch) requests up to 40 files. Filter [image metadata](https://www.mediawiki.org/wiki/API:Imageinfo) to geotagged JPEGs with creator or attribution and a matching CC BY, CC BY-SA or CC0 link. Review the [individual file and reuse conditions](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia) before further use. The browser receives a local thumbnail by cache key. Source links open external sites only when followed.
- **Pilot.** Our original 499 m selection returned 463 PLATEAU shells, 481 OSM outlines, 607 place nodes and 40 photo references. The matcher combined 208 outline pairs and flagged differences on 41. Of the shells, 196 contained at least one unambiguous place node. These figures describe the local snapshot. The 2,289 displayed records include reference layers and unmerged alternatives.

### Back up the store

Stop the server and copy the entire private store. Do not add any of it to Git. The core manifest alone covers only `catalog.sqlite3` and `objects/`. Keep `context.sqlite3` for sanitized OSM and Commons windows and JPEGs, `landscape/` for terrain and vegetation, `plots/` for registration and agriculture, and `tokyo-lidar/` for the survey archives and indexes. Use both verification commands. The registry check covers SQLite consistency, stored selection and object hashes, context and cached JPEG hashes, landscape payload hashes, survey archive digests and cell ZIP checks. It cannot recheck transient parcel downloads.

`identities.sqlite3` is the durable mapping from source keys to opaque object IDs. Allocate a new ID once during ingestion, then pin this registry for reproducible work. Reuse a matching secondary outline when a primary ID changes and its old primary is absent. Preserve conflicts for review. Independent empty stores allocate independent IDs. Keep the registry across source refreshes and review splits before feeding the [generator pipeline](../../docs/art/WORLD_GENERATOR_SPEC.md). The viewer emits research records with native elevation references. The builder still needs reviewed anchors, datum transforms and style decisions.

`world.sqlite3` stores each selection by its exact bounds. A rebuild replaces that window atomically. Nearby rectangles coexist and may contain different samples of one way. The same selection can have different data after a source refresh. Keep a separate backup before comparing releases. `--offline` suppresses provider requests, including uncached thumbnails. It can still write derived snapshots locally.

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

**Limits.** The preview tests path bounds, draws exterior rings and uses a local approximation for scale. It does not transform datums or model holes, routing, grade separation or collisions. Roof proxies are labeled. Z values refer to sampled faces. Keep full source geometry for reproducible builds. Only validated, baked data should cross into the game.

## Test without maps

```sh
python3 -m unittest discover -s tools/world-store -v
node tools/world-store/test_scene.js
node tools/world-store/test_roads.js
node tools/world-store/test_reconstructed.js
node tools/world-store/test_terrain.js
node tools/world-store/test_environment.js
node tools/world-store/test_batch_panel.js
node tools/world-store/test_proposal_panel.js
node tools/world-store/test_transport_panel.js
node tools/world-store/test_studio_mesh.js
node tools/world-store/test_studio_view.js
JH_STUDIO_ROOT=CHECKOUT python3 -B -m unittest discover -s tools/world-store
```

The tests use synthetic records. Node.js is only needed for the scene tests. The original private pilot contains 13 files and 10,292 records. Its 500 m preview includes 1,077 records, with 15 reference records initially hidden. Buildings whose ground geometry or roof proxy bounds touch the window are included, so the count can exceed the [428 buildings selected by roof center](../../docs/world/AKIHABARA.md).
