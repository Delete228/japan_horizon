# Honshu terrain flight

[Stage 8 checklist](ROADMAP.md#terrain) · [World Store](../../tools/world-store/README.md) · [World sources](WORLD_SOURCES.md) · [Source catalog](RESEARCH.md)

The desktop viewer reads a private terrain revision. It can fly over Honshu without running the game, a model worker or a district bake. Keep the installed Akihabara 5 × 5 as the driving reference.

## First flight

Run these commands from the repository root with Python 3.11 or later. Replace `STORE` with an existing private World Store directory outside the repository. Use the same directory for every command.

```sh
python3 tools/world-store/island.py --store STORE prepare --overview --pilots
python3 tools/world-store/serve.py --store STORE
```

Open [Honshu](http://127.0.0.1:18796/island) in a browser with WebGL 2, or choose **Honshu** in the world viewer. Start the server with `--offline` to disable downloads. Flying, changing layers and inspecting a point always use the pinned cache. The first grid may take a few seconds while the viewer decodes the sources.

| Operation | Control |
| --- | --- |
| Move horizontally, climb or descend | W A S D, E up, Q down. Shift multiplies the selected speed by five. |
| Look around, approach or jump above a point | Drag, scroll, double-click. Press N or click the compass to face north. |
| Fly to a place | Choose a preset or click the target beside it. Enter latitude, longitude and altitude in meters. |
| Inspect the nearest displayed vertex | Point at the terrain or move the pointer off the canvas for the center reading. Coordinates refer to the vertex. |
| Compare grids | Select **Sources**, change **Grid source**, then turn off **Water** to reveal raw gaps. Darker blue marks coarser DEM10B zooms. Purple hatching marks missing heights. |
| Save a working area | Choose **Select area**, drag over the ground and save the GeoJSON polygon. Pass it to the [stage 7 area selector](WORLD_SOURCES.md). Escape clears it. |
| Add detail | Choose 10, 5 or 1 m and **Load GSI detail**. The 12-tile limit counts all three 5 m candidates. Reduce the area if necessary. |
| Check adjustments | Switch **Local edits** off and on. The flight guide shows how many are present. The first survey revision has zero. |

The selection is an axis-aligned rectangle in geographic coordinates. It does not replace an existing project or start a game build. Downloaded detail extends the cached DEM inventory while retaining the pinned project, cover and overlay. The previous revision stays readable. The CLI can add intermediate zooms for longer routes.

```sh
python3 tools/world-store/island_dem.py --store STORE fetch --bbox 139.76 35.69 139.78 35.71 --zoom 14
python3 tools/world-store/island.py --store STORE prepare
python3 tools/world-store/island.py --store STORE sample 139.770965 35.697132
python3 tools/world-store/island.py --store STORE sample 139.770965 35.697132 --zoom 14 --revision DIGEST
```

CLI positions are longitude first. The last command takes the full saved revision digest. A plain `prepare` uses only cached data and refreshes the selected stage 7 project. It keeps the last overlay. On first use it includes `pilot_sources` if present. To bind a project later or change it, run `prepare --project PROJECT`. Without a project the global layers still work. Local water and parcel evidence depend on that project's coverage.

## Evidence and resolution

* [GSI elevation tiles](https://maps.gsi.go.jp/development/ichiran.html) supply native heights in meters. The source preference is DEM1A, DEM5A, DEM5B, DEM5C, DEM10B within a zoom, then a lower cached zoom if the tile is absent. A void at the best available zoom stays a void. An absent tile and a surveyed void have different model and zoom fields. Bilinear sampling stays within one model and zoom. It reverts to a measured pixel at a void. No vertical datum correction is attempted. Verify the survey date and vertical reference before combining absolute heights for construction.
* The source family, XYZ pixel spacing and preview grid spacing are distinct. The overview uses DEM10B at z8. A pixel spans approximately 500 m near Tokyo. z14, z15 and z17 pixels there span about 7.8, 3.9 and 1.0 m, respectively. This resampling does not improve survey accuracy. The viewer samples up to 257 × 257 vertices over a moving local plane. The island view is a geographic overview. Use [local metric frames](WORLD_SOURCES.md) for engineering.
* The [GLCNMO v2 global map](https://www.gsi.go.jp/kankyochiri/gm_global.html) and [legend](https://maps.gsi.go.jp/legend/Legend_GLCNMO.pdf) supply coarse 2008 context for vegetation, fields, built land and water. Credit GSI, Chiba University and collaborating organizations. Processed XYZ tiles at z7 represent about 1 km per pixel here. Unrecognized classes, mosaics and transparent pixels remain unknown. Local polygons take precedence. Bamboo requires local evidence. The relief tint is softened and snow is illustrative. **Land cover** retains the sampled classes. Reserve roads and lots before placing trees.
* The [source terms and review gates](RESEARCH.md) apply to every layer. Keep snapshots, derived grids, author overlays and survey records private. Check permissions and attribution separately for any game package.

**Storage.** `STORE/landscape/` holds source records and verified blobs. `STORE/island/v1/current.json` points to a compressed content-addressed manifest in `objects/` under the same directory. The revision pins the DEM inventory including negative responses, cover tiles, stage 7 project revision and optional GeoJSON. Retain the underlying blobs, project history and tool commit to replay it. A failed download can leave reusable source snapshots. Publication occurs only after preparation succeeds.

## Water, banks and adjustments

The base height, water level and local height change stay separate. Water polygons override the coarse mask. Holes in an authored water polygon preserve islands. A shared triangle edge inside a water body is excluded from bank distances. Signed distance is negative on the wet side within 10 m of a local bank. `Layer.check_bridge` checks a supplied deck height and clearance against the local level. An unknown level returns an unresolved result. A bridge never changes the water level.

Open sea uses the connected outside of the global water mask at 0 m. Valid coastal ground takes precedence, including low reclaimed land. At narrow inlets the viewer can follow connected z12 DEM voids from known sea cells for at most 384 steps, allowing a one-cell shoreline tolerance. This classification is an estimate. Missing tiles do not connect channels. Enclosed water uses a separate low bank estimate where there are enough samples. Only long, elongated local river polygons with a clear end-to-end gradient receive an inferred monotone profile along their dominant axis. Use explicit stations on bends or tidal reaches. Estimates do not model tides, locks or floods.

To apply authored adjustments, save a private GeoJSON FeatureCollection and run `island.py --store STORE prepare --overlay FILE`. This replaces the entire supplemental layer. An empty FeatureCollection clears it. Use unique string IDs, Polygon or MultiPolygon geometry and closed rings in longitude and latitude. Local overlays precede surveyed polygons of the same kind. Ties use the first ID in lexical order. Overlapping adjustments do not stack. An edit cannot create a missing ground measurement.

| Kind | Properties |
| --- | --- |
| `edit` | `edit` is `cut`, `fill`, `bank`, `foundation` or `portal`. Supply one of `target_m` and `delta_m`. Optional `feather_m` blends inward from every boundary. Cuts can only lower and fills can only raise ground. |
| `water` | `water` is `sea`, `lake`, `river`, `canal` or `water`. Supply a fixed `level_m` or, for a river or canal, a `profile` of downstream `[lon, lat, height_m]` stations with nonincreasing heights. |
| `cover` | `cover` is `evergreen_broadleaf`, `deciduous_broadleaf`, `evergreen_conifer`, `deciduous_conifer`, `mixed`, `forest`, `bamboo`, `grass`, `paddy`, `field`, `urban` or `unknown`. |

This invented cut demonstrates the format. Use a disposable store for experiments.

```json
{"type":"FeatureCollection","features":[
  {"type":"Feature","id":"trial_cut","properties":{"kind":"edit","edit":"cut","delta_m":-4,"feather_m":6},
   "geometry":{"type":"Polygon","coordinates":[[[139,35],[139.001,35],[139.001,35.001],[139,35.001],[139,35]]]}}
]}
```

## Pilot checks

First local revision `8350658084baf62189b1ee8d1bfd6099eee2a015f06867939084ec43dbcffa24` used project `pilot_sources` at `ffe7bac0191c`. The local cache contributed to this snapshot. A new store can produce a different digest. The 165 available DEM tiles include 40 at z8, 23 at z10, 36 at z12, 42 at z14, 15 at z15 and 9 at z17. There are 50 recorded 404s and 25 cover tiles. Unique PNG payloads total 12.2 MiB. This measures the overview and pilot data only.

* Checked Odaiba and Fuji at z14, z15 and z17 before expanding the overview. The Tokyo–Fuji corridor has extra intermediate levels. Detailed coverage is local.
* Flew west from Tokyo Bay past Mount Fuji in headless Chromium with WebGL 2 on macOS ARM64. The renderer swaps a complete indexed mesh while adjacent source resolutions share vertices. No visible cracks appeared along the checked route. Fine shoreline detail can still move with preview spacing.
* Inspected the Odaiba shoreline at about 45 and 32 m preview spacing and the Kanda River at 5.66 and 2.83 m. Near 139.770965° E, 35.697132° N the z17 DEM has a void. The inferred river level is about 0.96 m at both scales. Turn off water to reveal the void. A coarser source can have a ground sample there.
* Verified area export and a two-tile z17 request. On synthetic ground, an independent cut lowers 40 m to 36 m. Disabling it restores 40 m. No test earthworks were applied to the pilot.

The next check is a road alignment crossing water below a separate railway. Use the terrain as one input to stage 9. Keep the road deck, railway and ground independently addressable.
