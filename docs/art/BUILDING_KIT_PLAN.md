# Building kit v1 · Implementation plan

**Offline prototype available.** [Open the studio or run the Python tools](../../tools/world-builder/README.md). Game integration remains separate.

**Next work.** Follow the [district handoff](authoring/README.md) for the file assignments, passage fixtures, transport generators and authored street workflow. The original plan below describes the building foundation.

**Original goals.** The first review should let an artist replace a window texture, rebuild a street and see the same buildings, tenants, entrances and skyline. The final review covers every [building style](WORLD_GENERATOR_SPEC.md#styles), four ways to place a building and four original Tokyo landmarks. The [world generator specification](WORLD_GENERATOR_SPEC.md) defines the formats and dimensions.

## What the first review will show

Open a local gallery with a street view and a turntable. Pick a building, switch between near, mid and far, hide lettering, inspect the footprint and see which parts were omitted and why. Save the camera for repeat comparisons. Start with four synthetic lots in the same local grid.

| Example | What to look for | Check |
|---|---|---|
| Proposed `b_house` · `tile_house` | Plaster, low eaves, ceramic hip roof and an upper balcony | Use a 5.4 × 8 m rectangle, a 0.9 m front allowance and a clear approach. Two 2.4 m bays fit after margins. The balcony stays at its authored size. |
| [`b_shop`](WORLD_GENERATOR_SPEC.md#examples) · `shop_stack` | Glazed shop below offices, one entrance, an awning, a different tenant upstairs and a plain shared wall | Three bays, entrance index 1, roof at grid elevation 28.75 m. Keep the 0.8 m awning out of the 0.5 m alley. Warn about the missing optional service door until the second pass. |
| `b_hall` · `temple_hall` | Raised timber hall, centered steps and a deep hip-and-gable roof | 16 perimeter posts, west-facing entry, 17.4 × 12.4 m roof. Test a rejected overhang too. |
| `b_loading` · `warehouse` | Wide loading doors and a simple pitched roof | 12 × 18 m, four spans. Doors in spans 0 and 3 face north. Use metal slats for the 2.4 × 2.6 m openings. |

The existing [district](../../crates/presentation/src/mesh/district.rs) draws shops and farmhouses on [square plots](../../crates/simulation/src/district.rs). Its tower and pagoda remain in the fictional map. The [starter GLB importer](../../crates/art/src/author/glb.rs) uppercases material names and limits coordinates to ±8 m. Give the new kit its own full-size reader and preview. Preserve the existing artist workflow and game assets.

## Order of work

1. **Agree on file ownership and load the examples.** Check current branches and active assignments before editing. Coordinate the shared catalog and validators with their owner. Read `jh.building.v1` JSON and allowlisted `jh.kit.v1` TOML. Check references, units, ring winding, holes, parts and clearances. Normalize distances once to integer millimeters. Use the [selection rule](WORLD_GENERATOR_SPEC.md#choices) per object and purpose. Produce a JSON list of errors and warnings with object IDs and field paths.
2. **Build the four examples.** Keep the generator offline, with no dependency on wgpu, the game loop or a network. Start with the [first handoff](WORLD_GENERATOR_SPEC.md#modules) of ten PNGs, four GLBs and three parametric shapes for the house, shop and hall. Use the existing `ROOF`, `WOOD` and `METAL` where specified. Then add the industrial truss and cladding for the warehouse. Render the actual generator output in the gallery so the preview and exported geometry agree.
3. **Complete the style and module matrix.** Give every preset a compatible example. Add narrow and wide frontages, an alley, a shared wall, a courtyard and a setback. Check all six roof forms. For each family, change a single variation key and compare neighboring buildings. Keep evidence and deliberate edits separate from generated choices.
4. **Exercise whole models.** Place one frozen temple twice using `fixed`. Build a separate synthetic `pool` of 50 fitting hall models from reproducible recipes. Freeze the results with their inputs and tool versions. Check that `b_0001` selects `temple_30`, then `temple_04` when 30 is excluded. Keep temple and shrine pools separate. Test the synthetic `b_tower` with its own 180 m `harbor_observatory` before adding real landmarks.
5. **Make the landmark models and compare streets.** Start with Skytree and Kaminari-mon to test both the skyline and street level. Add Tokyo Tower and the Marunouchi building. Use separate synthetic sites. Keep real site bindings, measurements from restricted sources and compiled districts outside Git.
6. **Hand over a tested package.** Supply the editable sources, inventory, gallery, diagnostics, size report and reproduction steps. Coordinate game integration with the renderer and collision owners after the offline examples pass. Keep gameplay surfaces independent of rendering detail.

## Coverage

| Generator | Presets | Distinguishing features |
|---|---|---|
| `facade_v1` · small buildings | `tile_house`, `siding_house`, `compact_house`, `farmhouse`, `row_house`, `timber_shop` | Roof pitch, low eaves, cladding direction, repeated entries, timber lattice |
| `facade_v1` · apartments | `walkup`, `gallery_block`, `balcony_slab`, `residential_tower` | Landings, access galleries, balcony bands, stepped volumes |
| `facade_v1` · commerce and services | `shop_stack`, `tile_office`, `glass_office`, `hotel_grid`, `corner_store`, `retail_box` | Shop bays, office window rhythm, curtain wall, lobby and fascia widths |
| `facade_v1` · public buildings | `school_bar`, `civic_block` | Long classroom windows, end volumes, a pronounced base and entrance |
| `hall_v1` | `temple_hall`, `shrine_hall` | Post grid, platform, steps, projecting roof and distinct roof profiles |
| `span_v1` | `workshop`, `warehouse`, `factory`, `farm_shed` | Span width, loading bays, high windows, sawtooth or single-slope roof |

Use the [geometry rules](WORLD_GENERATOR_SPEC.md#geometry) for fit. Preserve polygon parts and holes under flat roofs. Validate rectangular footprints for pitched roofs and the two specialist generators. A concave hall cannot be silently widened to its bounding box. A 3 m stair needs a compatible floor height. Test a 3 m floor and an incompatible 2.9 m floor separately. Keep explicit dimensions, reject impossible required placements and explain optional omissions. Give the front, alley, rear and party wall different treatment. Place each entrance before competing details.

### Replaceable artwork

- **22 PNG sources.** Eight seamless 2 × 2 m repeats at 256 × 256 pixels cover plaster, facade tile, siding, brick, timber slats, cladding, ceramic roof tile and sheet metal. Fourteen panels, each mapped once over its own face, cover windows, doors, shopfronts, shutters, garage doors, signs, plaques and vents. Use 256 pixels along the longer edge. Keep the original aspect ratio, neutral tints and opaque glazing.
- **27 modules.** Each of the 14 panels has a descriptor. The two awnings, two balconies, stair, air conditioner and tank each have near and mid GLBs. The parapet, two columns, beam, eave and truss use parametric recipes. Model projecting awnings, balconies and eaves. Paint small frames and fittings. Use one surface for each window to avoid flicker.
- **Redesign test.** Replace `materials/window_01/albedo.png` in a scratch copy. Keep its ID, size and mounting point. Verify that the preview changes while the footprints, entrances, obstacles and unrelated choices keep their original values. Save editable originals and record authorship, licenses and changes in [credits](../../art/CREDITS.md).

### Tokyo landmarks

Build original low-poly geometry using published dimensions as reference. Record uncertain proportions as estimates. Keep observation levels and antenna tips distinct from structural height. Each landmark has one `model.toml`, a common origin and three meshes. The far mesh keeps the identifying outline. Match the foundation exactly with one site. Suppress all generic copies, including distant ones.

| Proposed ID | Reference | Shape to preserve |
|---|---|---|
| `tokyo_skytree` | [Tokyo Skytree overview](https://www.tokyo-skytree.jp/about/outline/) | Slender taper, decks around 350 and 450 m, mast reaching 634 m overall |
| `kaminarimon` | [Sensō-ji gate dimensions](https://www.senso-ji.jp/guide/guide01.html) | Broad gable, red posts and a 3.9 m lantern. Check the pedestrian opening separately from the bounding box. |
| `tokyo_tower` | [GO TOKYO](https://www.gotokyo.org/en/story/walks-and-tours/tokyo-tower/) and [Tokyo Tower decks](https://ticket.tokyotower.co.jp/en/) | Splayed legs, orange and white lattice, decks at 150 and 250 m, 333 m overall |
| `tokyo_station_marunouchi` | [Tokyo Station City restoration guide](https://www.tokyostationcity.com/en/learning/station_building/pdf/marunouchiguide_en.pdf) | Long red-brick building, paired domes and a central entrance. Limit the model to the building exterior. |

## Boundaries for parallel work

Use a separate worktree per contributor. Assign each path to one writer before work starts. Where an owner already exists, send them the proposed IDs, sizes, materials, mounts and fallback rules. The following split is proposed for the building work.

| Owner | Write scope |
|---|---|
| Building generator authors | One directory each under `tools/world-builder/generators/{facade_v1,hall_v1,span_v1}/`, the matching generator descriptor and assigned synthetic examples under `tools/world-builder/fixtures/buildings/` |
| Building artists | Assigned IDs under `art/world/kit/v1/materials/`, `modules/`, `models/`, `pools/`, `landmarks/` and the matching editable source paths where applicable |
| Preview author | Building gallery and tests under `tools/world-builder/`, consuming the [shared result](WORLD_GENERATOR_SPEC.md#output) from `generate(record, context)` |
| One shared integrator | Catalog, style bindings, common reader and selection code, credits, build manifests and lockfile where needed. Review the combined diff and run checks. |

Leave the other 17 generator contracts, their nine starter modules, map survey tools, private world store, existing Art Workshop, simulation and client with their owners. Consume supplied footprints and protected volumes. Report a conflict with a road or walkway to its owner.

## Review and acceptance

- **Rebuilds.** Compare normalized output with shuffled inputs and different worker counts. Compare a clean build with an incremental change at a cell seam and a negative coordinate. A landmark survives its neighbor's rebuild exactly once. A missing or changed source binding goes to review.
- **Street views.** Stage fictional examples of busy Akihabara, quiet Asakusa and roadside Chiba. Compare the same approach with lettering hidden at 30, 100 and 230 m. Add a longer skyline view for towers. Use a street-level and a chase view, then two speeds. Check the turn, car outline, repeated patterns, flicker, open courtyards and roof silhouettes across detail levels.
- **Costs.** Report triangles per level, texture bytes, package size and build time. With the game integration, measure draw calls, peak memory and p50/p95/p99 frame times on the same drive. Check the [haze](../../crates/presentation/src/scene.wgsl) and [camera range](../../crates/presentation/src/camera.rs) before judging tall landmarks.
- **Verification.** Run the [building acceptance cases](WORLD_GENERATOR_SPEC.md#checks) and [workspace checks](../../README.md#checking-changes). Check the starter pack separately. For live game comparisons on macOS ARM64 and AYN Thor, follow the [device ownership rules](../DEBUG.md). Record settings, devices and any untested paths.
