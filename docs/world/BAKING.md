# Drive a local map on desktop or Android

[Map stages](ROADMAP.md) · [Generate a district](PRODUCTION.md) · [Studio and authoring](AUTHORING.md) · [Game controls](../../README.md)

## Road tests without buildings

Use the [driving surface guide](DRIVING.md) to bake a reviewed `*_play` network as a standalone `JHMAP003` and run a B600 over its junctions. This is a separate desktop command. Pass the resulting file to `install_map.py --map PATH --serial SERIAL` for Android. The standard viewer action below still builds a district with Studio models.

## From a grid to the road

1. In the [viewer](../../tools/world-store/README.md), use **Generate**, choose a saved center, enable **Build Studio models** and start the run. The number of Studio workers controls local CPU work. Qwen takes one question at a time.
2. Open **Grid**, select the desired run and wait for Studio publication. **Bake for game** verifies the saved inputs, builds a single local package and installs it. Watch the message next to the run selector. A new grid can continue generating in the background while a previous one bakes. An incomplete grid cannot replace the installed map.
3. Use a desktop game built from this branch. From the repository root run `cargo run --locked --bin japan-horizon`. The game starts at Arcade in Tokyo Bay. **Esc → Up → Enter → Esc** selects **World** and resumes driving. With the controller, use **Start → D-pad Up → A → Start**. The active label changes from **TOKYO BAY** to **TOKYO** or **LOCAL MAP**. Use **R** to respawn.
4. Repeat the sequence to return to Arcade in Tokyo Bay. Baking another grid replaces the installed file. An active drive keeps its current district until the next switch. If the menu was already open, close and reopen it to check for a new file.

The player can close the viewer after installation. Install a client with Studio map support before the first detailed bake. Subsequent map updates using the same material library require no rebuild. The game works without the source store, Qwen, Python or network access. Each world change starts a new drive and preserves the vehicle and tuning. The full-screen atlas and route planner are available in Tokyo Bay. Imported maps keep their own minimap. The practice destinations and the skidpad shortcut reset to the local start when driving on a map.

| Platform | Installed file |
| --- | --- |
| macOS | `~/Library/Application Support/JapanHorizon/maps/tokyo.jhmap` |
| Windows | `%LOCALAPPDATA%\JapanHorizon\maps\tokyo.jhmap` |
| Linux | `$XDG_CONFIG_HOME/JapanHorizon/maps/tokyo.jhmap` or `~/.config/JapanHorizon/maps/tokyo.jhmap` |

## Android

Use the local build of this branch on the intended device. The APK and the private map are installed separately. For the first installation, build with [the Android instructions](../../README.md) and use `adb -s SERIAL install -r PATH_TO_LOCAL_APK`. Once the client is installed, only the map transfer is needed after a new bake.

```sh
adb devices -l
python3 tools/world-store/install_map.py --serial SERIAL
```

Replace `SERIAL` with the device identifier. The [transfer tool](../../tools/world-store/install_map.py) checks the package name, map prefix, size and CRC, stages a file in `/sdcard/Android/data/org.japanhorizon.engine/files/maps/`, verifies its SHA-256 on the device and renames it to `tokyo.jhmap`. This targets the local development app on the primary Android user. Uninstalling that app also removes its private map. No storage or network permission is required by the game.

Open the game and press **Start → D-pad Up**. Check that **World** is selected before pressing **A**, then press **Start** to resume. The lower screen shows the street network when available. With no lower map the main screen provides the minimap. If **Return to start** is selected instead of **World**, check the installation path and reopen pause. Restart the game if storage was unavailable at startup. To reload a map while driving the old district, switch to Tokyo Bay and back.

**Recovery.** If baking fails, inspect the viewer terminal for the underlying error. The compiler checks the published result and Studio pointer again before an atomic replacement. An invalid package leaves the current drive intact and displays **INVALID MAP**. Rebuild from the selected grid or bake the previous run again. Use a single local store for installations. Only a successful bake replaces the file.

## Offline workflow

The same compiler can run from the repository root with Python 3.11 or newer. Substitute your local store and completed run ID.

```sh
python3 tools/world-store/bake.py --store STORE --run akihabara_3x3_v3
```

The [baker](../../tools/world-store/bake.py) reads the production manifest, its pinned source windows, the result, seams and revised environments. It resolves the active Studio overlay against its base and checks building ownership. Generation, the review database, model credentials and source downloads stay outside this process. The game file contains transformed local geography. Keep it out of Git, CI and releases. Source credits, license fields, the grid and Studio revision are available in the manifest. Consult [source research](RESEARCH.md) before considering redistribution.

### What gets compiled

- One common frame uses the central window's longitude, latitude and meters per degree. Game XYZ means east, up and south in meters. Yaw increases clockwise in radians from north. The compiler resamples the elevation tiles, fills voids from neighboring samples and smooths the combined grid. At least half missing coverage or a missing terrain tile stops the bake.
- Ordinary street spans follow that terrain with an 8 cm offset. Width and loose surface type come from the reviewed street designs. [Deck reconstruction](../../tools/world-store/bake_grades.py) keeps sampled road deck heights, queries PLATEAU deck triangles for gaps and interpolates missing runs. An unobserved motorway end uses a nearby deck within 600 m with at least 5 m of rise, or a provisional 9 m rise. A lower bound propagated along connected approaches limits steep transitions. These are driving approximations.
- Railway reconstruction applies published seam fixes, then tapers remaining estimated ends where the same track meets across a boundary. A restored or observed end takes priority. A rail deck cannot become a driving surface. The simulation only accepts a road level within 0.8 m of the current supporting height. Buildings, supports and district limits use collision contacts. High decks have edge protection.
- The active Studio build supplies three complete visual meshes for each building, resolved obstacles, wall colors and support locations. The [exporter](../../tools/world-store/bake_studio.py) preserves triangle positions, material groups, tints and UVs and checks the shared kit texture digests. Each full building has one owner. Oriented horizontal bands approximate courtyards, setbacks and raised floors. Where generated solids obstruct a road axis, the local compiler clears a narrow passage while retaining side walls and upper floors. Authored building edits are exempt. These cuts affect both collision and rendering and leave the source records unchanged.
- The compiler searches for a clear street near the center, checking both directions and preferring 100 m of straight road. Shorter candidate distances are 48, 16 and 4 m. A failed search prevents installation. The manifest includes the chosen clearance, source revisions, coverage estimates, count of clearance cuts and original seam diagnostics.

## Local file contract

All numeric fields are little-endian. A new `JHMAP002` file contains the driving core, a range index and three compressed meshes per building. [StudioMap](../../crates/presentation/src/studio.rs) pins an open file for the drive. A legacy standalone `JHMAP001` core still works with the old building proxies.

### Studio container

| Section | Fields in order |
| --- | --- |
| Header | Eight bytes `JHMAP002`, followed by four u32 values for core length, index length, index CRC32 and building count |
| Core | Complete `JHMAP001` bytes, at most 16 MiB |
| Index | One entry per owner sorted by ID, at most 64,000 entries and 16 MiB |
| Meshes | Independent zlib streams in index order, near then mid then far for each building |

An entry starts with five f32 values for XYZ, clockwise yaw and horizontal radius, then three u32 values for first collision block, block count and cut count. Each cut stores XYZ center, XYZ half-extents and yaw as seven f32 values. Three descriptors follow, each storing packed bytes, raw bytes and vertex count as u32. Stream offsets follow by summing packed sizes. File limit is 4 GiB.

A raw stream contains groups until EOF. Each group has a zero-padded 64-byte ASCII material key, three f32 linear RGB tint values, a u32 vertex count and that many local XYZ UV vertices of five f32 values. Each three vertices form a triangle. Per level, raw size is limited to 16 MiB and compressed size to 17 MiB.

### Driving core

| Section | Fields in order |
| --- | --- |
| Prefix | Eight ASCII bytes `JHMAP001`, CRC32 of all subsequent bytes as u32, UTF-8 JSON byte count as u32, JSON manifest up to 1 MiB with schema `jh.local_map.v1` |
| Grid | Minimum X and Z, cell spacing as three f32, then columns, rows, span count, block count as four u32 |
| Start | XYZ, yaw, pitch, half-width as six f32 |
| Terrain | Row-major f32 absolute heights from the northwest corner, increasing Z. Each cell shares the northeast to southwest diagonal with the mesh |
| Spans | Two XYZ endpoints and half-width as seven f32 followed by one u32 kind. Values 0 through 4 represent pavement, elevated road, rail, loose road and water |
| Blocks | XYZ center, XYZ half-extents and yaw as seven f32 followed by two u32 values for RGB and kind. Kinds 0 through 2 represent buildings, supports and decorative trees |

The [reader](../../crates/simulation/src/baked.rs) checks lengths, finite coordinates, sizes, checksum and start clearance before switching. Maximum dimensions are 513 × 513 samples, 120,000 spans and 64,000 blocks. Physics and collision indices remain resident. The [renderer](../../crates/presentation/src/mesh/city.rs) owns 96 m cells with whole objects, a 32 m camera update interval, a 150 m detail radius and a 530 m visibility radius extended for object bounds. The upload budget is 16 MiB per cell and 128 MiB in total. Extremely dense geometry can be omitted by these limits. These uploads are synchronous for the terrain, transport, supports, trees and legacy map geometry.

### Building detail

The [building renderer](../../crates/presentation/src/mesh/buildings.rs) selects detail by horizontal distance from the camera to a conservative building bound. It replans after 8 m of camera movement. The near model covers approximately 55 m, the middle model 140 m and the far model 465 m. An additional 8 m or 12 m on retreat keeps the first two levels stable. The renderer can fall back to a lighter model to respect a separate 128 MiB building vertex budget. Frustum culling skips buildings outside the camera view. A building hidden behind another may still be submitted.

A background worker reads selected models, checks zlib data, transforms the triangles and [clips driving passages](../../crates/presentation/src/mesh/clearance.rs). Nearby buildings can be prefetched behind the driver. The previous level or a compact silhouette covers loading. A failed level allows another detail level or the silhouette to be used. The installer verifies each compressed payload before transfer. Loading a different world drops the previous render queue.

## Pilot limits

This is a private free-roam test. Facade detail follows the published Studio model. A blank facade or omitted sign in that model stays that way. Decorations remain visual while the simulation uses clearance-adjusted obstacles. Individual shop interiors, routing restrictions, trains, underground roads, traffic and races remain outside this version. Water and trees are visual. Some elevated road supports, unpaired rail ends, uncertain grades and short service crossings need more evidence. The original Studio checks remain visible in **Grid**. Passing the start check does not verify every route.

The Akihabara 3 × 3 test exercised 6,629 building owners, 99 supports and 1,329 trees. The original Studio report flags 44 of 51 groups. The local bake omitted nine tunnel features. The Mac check used Metal on an Apple M4 at 1280 × 720 and a separate fixed-step B600 drive. Windows, Linux, Android gameplay, controller testing, frame pacing during sustained drives and distribution approval remain open.

The Akihabara 5 × 5 comparison used a 1,136,038,785-byte file with 18,492 buildings and 55,476 meshes. Its driving core matched the old 3,178,961 bytes exactly. Allow space for both the installed file and its replacement. See [the rendering comparison](../art/RESEARCH.md#r-008).

## Recheck a private installation

The ordinary test suite uses synthetic fixtures only. To exercise a local installation, set `JH_TEST_MAP` to the absolute installed file for these commands.

```sh
cargo test --locked -p client --lib switch_installed_map_from_pause_and_return -- --ignored
cargo test --locked -p simulation installed_map_drive -- --ignored --nocapture
cargo test --locked -p presentation private_map_geometry_budget -- --nocapture
# For a detailed map, verify all three meshes of every building.
cargo test --release --locked -p presentation --lib verify_installed_studio_geometry -- --ignored --nocapture
```

For a live game follow the [agent control protocol](../DEBUG.md). Keep captures and local packages private.
