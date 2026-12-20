# Transport structures for the desktop builder

[Authoring guide](README.md) · [Scene inputs](../WORLD_GENERATOR_SPEC.md#scene) · [Generator parameters](../WORLD_GENERATOR_SPEC.md#register) · [Shared results](../WORLD_GENERATOR_SPEC.md#output) · [World compilation](../../../ARCHITECTURE.md#builder)

**Implementation brief.** Start with a street beneath a static railway viaduct. The opening must remain visible at every detail level. Keep the lanes clear between supports and trace its path on the lower road. Extend the same geometry to a footbridge, tunnel and interchange. Train movement, game loading and driving physics remain separate work.

[Building Studio](../../../tools/world-builder/README.md) and the CLI share the [scene builder](../../../tools/world-builder/scene_builder.py). Kit revision 3 registers 17 scene generators. Try [Districts](README.md#review-a-district) for the underpass and [six more fixtures](../../../tools/world-builder/fixtures/scenes/). The separate `streets.py` and `street_review.py` compose fictional art studies. Sections 9–12 of the world generator specification define the fields, legal values, required modules, examples and acceptance cases.

## Start with one crossing

Paths in this table are relative to `tools/world-builder/` unless they start with `art/`. Coordinate changes to shared files with their owners.

| Files | Work |
| --- | --- |
| Existing `records.py`, new `scene_records.py` | Reuse strict field, ID, duplicate key and finite number checks. Parse scene decimals with field-specific precision. The building reader defaults to three decimal places, while grades and crossfalls allow six. Keep the building checks intact. Validate references, networks and ownership before generating meshes. |
| Existing `kit.py`, `generators/__init__.py`, `records.py` | Keep a separate scene dispatch table of trusted implementations. The current kit expects building shapes and validates roofs. Accept scene shape types and empty roofs per [section 4](../WORLD_GENERATOR_SPEC.md#dispatch). Restrict styles, building records and pool fallbacks to building generators. Reject scene objects naming a building generator. |
| Existing `art/world/kit/v1/catalog.toml`, new `art/world/kit/v1/generators/<id>.toml` | The catalog owner lists each implemented generator and increments the kit revision. Use `jh.generator.v1`, `params_version = 1`, consumed shapes, `roofs = []` and explicit `slots`. For example, the procedural `bridge_v1` consumes `run` and needs no module slots. Register the starter materials required by section 11. The scene kit needs the missing starter tokens in `records.py` and the corresponding material lookups in `kit.py`. |
| New `scene_builder.py`, `scene_geometry.py`, `generators/<id>/__init__.py` | Coordinate the scene, resolve sections and shared vertices once, then dispatch the generators below. Reuse `mesh.py` for opaque geometry and `builder.py` for linked buildings. Keep survey matching and height reconstruction upstream. |
| Existing `builder.py`, `generators/variation.py` | The current choice helpers use the building schema. Follow the [selection rule](../WORLD_GENERATOR_SPEC.md#choices) with `jh.scene.v1` and the stable child ID for scene decisions. Preserve `jh.building.v1` and existing test vectors for building choices. |
| Existing `world_builder.py`, `gallery.py`, `review/viewer.js`, new `scene_package.py` | Add the standalone command below and package group and child results. Reuse the digest and GLB helpers. Keep the building `generate` command and `batch.py` output compatible. Expose the same resolved meshes, ports and diagnostics in the local preview. |
| New `test_scene.py`, `test_structures.py`, `fixtures/scenes/`, existing `test_builder.py` | Use invented geometry. Exercise invalid inputs and all three levels. Update inventory assertions to distinguish the four building generators from newly registered scene generators. Keep the building examples passing. |

The first three scene generator IDs are `road_v1`, `rail_v1` and `bridge_v1`. Use the [underpass example](examples/scenes/v1/sites/s_underpass.json) as a regression input. Run this command from the repository root with Python 3.11 or later and a fresh output directory.

```sh
python3 tools/world-builder/world_builder.py scene \
  --record docs/art/authoring/examples/scenes/v1/sites/s_underpass.json \
  --world-key japan_horizon --output output/underpass
```

## Input, placement and ownership

Implement `scene_builder.generate_scene(scene, context)` for a validated `jh.scene.v1` document. The read-only context supplies a pinned build and kit, grid transform, stable selector, approved edits, neighboring volumes and any referenced building records with their matching traits. A synthetic standalone scene can omit buildings. Report missing dependencies explicitly. The district caller supplies the connected area, both approaches, roads below, margin and any external joins.

1. Resolve one grid in meters, ordered east, north, up. Preserve level IDs and the vertical reference. Transform adjacent windows to the common frame before passing them to the builder. Unresolved rail elevations belong in evidence. A known order alone cannot establish clearance.
2. Consume solved ports, runs, patches and reserves exactly. Validate lengths and angles to the precision of [section 2](../WORLD_GENERATOR_SPEC.md#record). Use 64-bit transforms and round derived lengths once to millimeters, ties away from zero. Preserve measured anchors. Never fit a deck to the local terrain underneath it.
3. Accumulate station `s_m` along the horizontal run. At unit tangent `[e,n]`, positive `t_m` is right, with offset `[t_m × n, −t_m × e]` and height change `t_m × crossfall`. Heading increases clockwise from north. Use port headings at joins. Reject mismatched grades, reversed tangents and folded strips.
4. Cut the strip at the edges, center and lane lines and share the resulting triangles with the physical surface, decals and visuals. Use the triangulation and interpolation in section 9. Reserve the full passage, including shoulders and bends. Boundary contact is allowed. Reject foreign solids inside a reserve. Check supports, arch intrusions, overhead fixtures and building projections along its whole length.
5. Solve before partitioning. A continuous span has one ID across windows. Split runs at the actual structure ends. Assign each complete object one owner per [section 11](../WORLD_GENERATOR_SPEC.md#output), including the run start for a carrier attachment. Use floor division for negative cell coordinates. Other cells retain references and shared boundary vertices. A second window must never introduce an extra deck, pier or collider.

## Expand in order

Add synthetic fixtures `s_footbridge.json`, `s_tunnel.json`, `s_crossing.json`, `s_interchange.json` and `s_station.json` to `tools/world-builder/fixtures/scenes/`. For each passing case, change one input to trigger a specific validation error. Assert the object ID and field path. Use the shared underpass example directly to avoid maintaining a second copy.

| Target | Assembly and failure cases |
| --- | --- |
| Rail viaduct | One static `rail_v1` per track run. Grid up is rail head. Lower the structural top by `bed_m` once, then subtract `thickness_m` for a flat underside. Keep paired rails at the inside-face gauge. For monorail, use the guide beam width. A road or walk carrier uses its finished top directly. |
| Spans and openings | A `bridge_v1` references the carrier run. It owns the body, underside and supports. The carrier owns the alignment and top treatment. Keep one owner for shared supports. For slab and girder, test vertical depth and pier footprints. For arch and truss, use maximum depth for screening and test the actual underside and lateral openings against the full protected volume. |
| Pedestrian overpass | Carry a `walk_v1` walkway on `bridge_v1`. Connect a straight stair flight with equal treads and risers or a ramp to each approach. Give landings their own runs and match named ports. Preserve sidewalk breaks at vehicle entries. Reject floating stairs and disconnected landings. |
| Underground passage | Pair `tunnel_v1` with a walk, road or rail run. Construct both portals and the continuous shell, preserve the carrier, reserve the outer excavation and cut terrain only at approved openings. Keep full clear height and lateral margins through the bore. Test `retaining_v1` against drainage and portal reserves. |
| At-grade crossing | Use `crossing_v1` for a zebra crossing or flush rails at one interior crossing with matching heights. Trim to the road edge and retain a single road contact surface. Grade-separated crossings produce no at-grade movement. Keep road, rail and walking graphs distinct. |
| Junction and interchange | Orient `road_v1` strips with traffic, number lanes from the left starting at zero and use class `ramp` for actual ramps. Connect consecutive strips directly only at the same named port with matching lanes. Match one `junction_v1` patch to its approach edges and allow only explicit lane turns. `interchange_v1` groups members and validates every route through the permitted lane transitions. It emits no geometry. Never infer a connection from overlap. |
| Street surroundings | Use `barrier_v1` with collision and openings, `marking_v1` on the carrier triangles, `furniture_v1` with declared bounds and `plaza_v1` for platforms and forecourts. Preserve material evidence including unknowns. Keep space for entrances and track clearances. Coordinate the [terrain and water](../WORLD_GENERATOR_SPEC.md#environment) cuts with the map team. |

## Result and checks

Return the scene group and one [result](../WORLD_GENERATOR_SPEC.md#output) per child, sorted by stable ID. Write the group to `NEW_DIR/resolved.json`. Reference each child's `objects/<id>/resolved.json` by relative path and digest. Place `near.glb`, `mid.glb` and `far.glb` beside that file for mesh producers. Keep coordinators free of duplicate geometry. The district command uses its `scenes/<id>/` directory as `NEW_DIR`. Link buildings by ID to their own results.

Keep grid coordinates for bounds and sockets. Record the placement origin for local GLB positions in meters along east, up and negative north. Preserve ports, clearances, surfaces, obstacles and movements across all visual levels. Report errors with object ID, field path and reason. An error leaves the last valid assembly intact.

- **Underpass.** The invented street is at 4 m and the rail reference at 13 m. Verify a 12.4 m structural top, 11 m underside, 7 m gap and piers at east −10 m and +10 m. Moving the first pier to station 20 m must fail against reserve `free`. Also test a clear span without piers.
- **Axes and seams.** A northbound run with a 2 m right offset and +0.02 crossfall moves 2 m east and rises 0.04 m. Check a westbound run, a negative slope, a port shared across a cell boundary, matching triangles and identical port positions at every detail level.
- **Routing.** Test two levels with a split, ramp, merge and street below. Traverse all legal branches headlessly. Reject a missing ramp end, an invalid lane or an unlisted turn. Verify the lower street has no path to the upper run. Reserve actual driving, checkpoint and recovery tests for game integration.
- **Replay.** Shuffle independent objects and vary worker count. Compare normalized digests. A changed support must trigger adjacent clearance checks. Incremental and clean builds must agree. Compare the same approaches from 30, 100 and 230 m at two speeds and report any untested paths.
- Run the [Building Studio checks](../../../tools/world-builder/README.md#verification) and [workspace checks](../../../README.md#checking-changes). Record the tested platform, commands, diagnostics and evidence of successful and rejected cases.
