# Driving surfaces without buildings

[Stage 10](ROADMAP.md#drive) · [Reviewed networks](GAMEPLAY.md) · [Studio district and controls](BAKING.md) · [Device tests](../DEBUG.md)

Use this pilot to test the road from Manseibashi toward Akihabara Station. Start on the northbound road south of the bridge, pass the railway, cross the river and turn right toward the station. No buildings, building colliders, traffic or moving trains are included.

## Reproduce a drive

Set `JH_WORLD_STORE` to the private store containing the reviewed network and its matching terrain revision. Run these commands from the checkout using Python 3.11 or later. The bake reads saved data and makes no model calls.

```sh
name=akihabara_5x5_play
python3 tools/world-store/drive_bake.py "$name"
run="$JH_WORLD_STORE/driving/$name"
map="$run/maps/tokyo.jhmap"
cargo run --locked --release -p simulation --example drive_check -- "$map" > "$run/replay.jsonl"
tail -1 "$run/replay.jsonl"
```

Repeat with `akihabara_play`, `edobashi_play` and `hachioji_play`. The baker leaves the desktop installation alone. Use `--output /private/path/tokyo.jhmap` for a second local copy. A network revision change during compilation aborts publication. The adjacent `tokyo.audit.json` maps numeric owners to the source graph. The first line of `tokyo.routes.jsonl` binds it to the complete file CRC. The client needs only the map. Never add the private files, traces or captures to Git. The manifest pins source, input and terrain revisions. Follow the [source terms](RESEARCH.md) before any redistribution.

For a device, use a local APK that accepts `JHMAP003`. Back up the previous map before running the following command. It transfers and verifies the new map before replacing the device copy.

```sh
python3 tools/world-store/install_map.py --serial SERIAL --map "$map"
```

From Tokyo Bay use **Start → D-pad Up → A → Start**. Check for **TOKYO**. Switch back to Tokyo Bay first when replacing the district during a drive. Use [the regular installation procedure](BAKING.md#android) to restore a Studio bake. Automated live tests require the separate debug build, an active claim, a visible control badge and release in cleanup.

## Build and runtime contract

1. [Pavement](../../tools/world-store/drive_surface.py) uses the solved strip mouths and junction triangles once per carrier. A maneuver adds a steering path. It contributes no surface. Remove overlapping coverage within 0.8 m and join differences below 2.8 m only for a shared node or matching road name on a common layer. Preserve higher crossings. This heuristic requires review at close stacked ramps. The overlap count is a count of face pairs.
2. Limit isolated spikes through graph neighbors. Split shared edges, reuse nearly coincident XYZ samples on a 0.1 mm lattice before slope fitting, retain locked samples and check the final single-precision faces. Report collapsed triangles, residual slopes above 18% and close projected pairs. These diagnostics cannot certify a route.
3. [Ground](../../tools/world-store/drive_terrain.py) uses the terrain grid with a shared diagonal, fills missing samples from neighbors, caps the ground below pavement and clips wet triangles to the shoreline. Each water fragment belongs to exactly one original terrain half-cell. Its centroid identifies which triangle the renderer must replace. The wet and dry pieces cover that triangle together. Wall faces close the bank. Tire contact off the road still uses the terrain grid.
4. [Details](../../tools/world-store/drive_detail.py) follow the fitted triangles. Clip stripes to the pavement, carry dash distance across cuts and leave junction mouths open. Check support boxes, bridge undersides, railway bodies, portal headers and roadside strips against the clearance envelope. Omit conflicting parts and count the omissions. Only support boxes become extra solid obstacles. Deck edges have their own collision response. Curbs, medians, railings and paint are visual in this pilot.
5. [Simulation](../../crates/simulation/src/map/pavement.rs) builds its spatial index on load. It tracks the current owner and neighbors with a shared XYZ vertex rounded to 1 mm. A short connector within 3 m can support a wheel or bumper beyond the next join. The ordinary vertical capture range is 0.8 m. A free deck edge and entry to a separated deck from terrain use a 0.15 m limit. Four contact heights determine pitch and roll when all wheels have support. The center height comes from its triangle.
6. [Presentation](../../crates/presentation/src/mesh/city.rs) streams 96 m cells around the car. Rails and paint can drop away with distance. The camera checks bridge bodies and tunnel roofs before choosing a chase position. None of these choices changes physics.

### Local binary format

`JHMAP003` is a standalone little-endian file of at most 96 MiB. Eight bytes of magic precede the CRC32 of the remaining payload. The payload starts with a u32 byte length and UTF-8 JSON manifest (`jh.local_map.v3`, at most 1 MiB). The grid, spawn and tables follow the [legacy core](BAKING.md) layout. XYZ is east, up and south in meters. Yaw is clockwise from north in radians.

| Record | Layout and bounds |
| --- | --- |
| Grid and counts | Three f32 values for X, Z and spacing, then four u32 values for columns, rows, span and box counts |
| Spawn and terrain | Six f32 values for XYZ, yaw, pitch and half-width, then row-major f32 heights, up to 513 × 513 |
| Minimap | Up to 240,000 records of two XYZ positions, half-width and u32 kind. These spans supply no physical contacts |
| Solids | Up to 64,000 boxes with XYZ center, XYZ half-extents, yaw, u32 RGB and u32 kind 1 |
| Mesh | u32 count followed by at most 2,000,000 records of three XYZ points, nonzero u32 owner and u32 kind. Each record occupies 44 bytes |

Kinds 0–3 are street, raised deck, tunnel pavement and loose surface. The remaining kinds are 4 ballast, 5 steel, 6 water, 7 concrete, 8 underside, 9 curb, 10 sidewalk or clipped bank, 11 white paint, 12 amber paint, 13 barrier, 14 embankment, 15 wall, 16 tunnel lining, 17 portal, 18 median and 19 rail web. Existing standalone `JHMAP001` and Studio `JHMAP002` files still load. A Studio archive must contain a legacy core.

## Verification

The [offline driver](../../crates/simulation/examples/drive_check.rs) uses the B600 at 120 Hz. The long route starts at 8, 16 and 25 m/s and slows for bends. Record support, four contact heights, grade, pitch and roll near each owner transition. Flag a rise larger than 0.02 m plus 15% of the horizontal distance in a tick. On the synthetic 5% ramp, compare the same inputs on a continuous surface and across a split at 8, 28 and 60 m/s. Tolerances are 0.00001 m for height, 0.00001 rad for pitch and 0.0001 m/s for speed.

Each compiled entrance-to-exit pair gets one representative lane path. Paths within 3 m of the outer boundary need adjacent coverage. The first interior attempt starts at 5 m/s. For steering, timeout, contact or exit failures, retry from the same start at 3.2 m/s with different steering lookahead. Keep the first failure and any successful retry. A passing branch must reach its outgoing owner. The last JSON line separates first attempts, recovered turns, final counts, the long route and boundary exclusions. A successful process exit means the audit ran. Read its counts before approving any routes.

## Pilot results

| Area | Long drives passed | First pass | Recovered | Still flagged | Boundary |
| --- | ---: | ---: | ---: | ---: | ---: |
| Akihabara 5 × 5 | 3/3 | 10,051 | 64 | 135 | 132 |
| Akihabara center | 3/3 | 306 | 0 | 10 | 43 |
| Edobashi | 2/3 | 493 | 8 | 8 | 43 |
| Hachioji | 3/3 | 201 | 1 | 10 | 6 |

The local 5 × 5 has 209,795 driving triangles, 833 solid boxes and zero buildings in 42,295,712 bytes. Two bakes produced identical maps, audits and routes. All three runs covered about 347 m with 18 support changes. All four tires had support at the logged transitions. The largest vertical movement per tick was 13.8 mm or less, including slopes.

The remaining 135 probes involve 108 junctions. The driver left the pavement 89 times, recorded 25 contacts, failed to place the car 15 times, flagged three level discrepancies and timed out three times. Investigate the driving path alongside the geometry. Edobashi's fastest start hits a narrow ramp. The [upstream review](GAMEPLAY.md#pilot-results) still lists 11 openings and three missing turns in Akihabara. Those turns have no compiled route. Never add these different counts together or report all roads as verified.

**Device baseline.** On AYN Thor, the 42,296,152-byte pilot completed 347.2 m in controlled eight-tick batches from rest with zero collisions or observed departures. A separate real-time acceleration test with MSAA 4× and a 120 FPS limit returned 118.5–120.0 FPS across three samples. Pause and resume worked. This check predates the integration of Tokyo Bay. The normal four-ABI APK was then installed and the practice start verified. The physical controller was not exercised. An offscreen Metal sweep on Apple M4 over 6,561 positions peaked at 30.25 MiB of static geometry. These measurements apply to this pilot only.

**Follow-up bake.** The first build had one 33 mm height step in a side turn and one 76 mm step in Edobashi. Reusing nearly coincident samples before slope fitting removed both in the offline replay. The table includes this correction. It remains to repeat that version on Thor.
