# Japan Horizon · Building Studio

Sketch a footprint, try a different shop or roof and export the result. The same Python generators run in the browser preview and from the command line. Everything runs locally using Python 3.11 or later and its standard library. The standalone studio does not load the game, the survey database or remote assets.

[Building specification](../../docs/art/WORLD_GENERATOR_SPEC.md) · [Implementation plan](../../docs/art/BUILDING_KIT_PLAN.md) · [Kit](../../art/world/kit/v1) · [Artwork credits](../../art/CREDITS.md) · [Review and measurements](../../docs/art/RESEARCH.md#r-003)

For the next generator tasks, read the [agent instructions](AGENTS.md) and [district authoring guide](../../docs/art/authoring/README.md). Try the [shop and viaduct](../../docs/art/authoring/README.md#review-a-district) to edit a building and a connected structure in one project.

## Browse the 15 street studies

Build a single offline file from the repository root.

```sh
python3 tools/world-builder/street_review.py output/street-scenes/tokyo-streets.html
```

Open the result directly in a browser with WebGL 2 and DecompressionStream. All meshes, materials and controls are embedded. Use the arrow keys to change places, **View** to switch angles and **All scenes** to compare the whole set. Drag to look around, scroll to zoom and press R to reset the camera. **Save sheet** exports a contact sheet for the selected camera. [See the two comparison sheets](../../docs/art/RESEARCH.md#r-005).

[streets.py](streets.py) assembles fictional blocks with the regular building API. [street_props.py](street_props.py) supplies scale references such as utility poles, trees, cars and people. The road, transit structures, props, times of day, shadows and reflections belong to this art review. The scenes have no gameplay, routes or surveyed positions. The HTML output stays under the ignored output directory.

## Open the studio

On macOS, double-click [BuildingStudio.command](test/BuildingStudio.command). It finds a compatible Python interpreter, opens a free local port and launches your browser. Closing that terminal stops the server.

Alternatively, run the following from the repository root. Substitute your Python 3.11+ executable for `python3`. On Windows use `py -3`.

```sh
python3 tools/world-builder/test/server.py --open
```

The default address is [127.0.0.1:18797](http://127.0.0.1:18797/). Use `--port 0` to choose a free port. Press Ctrl+C to stop the server. A modern browser with WebGL 2 is recommended. Software preview is available with simpler shading.

### Try an opening or a district

Choose **Library → Fixtures** and try **Twin courts**, **Straight passage** and **Arched passage**. Use **Shape** to change the spring height on the arch. The crown follows the opening radius and the lintel moves with the crown. The editor locks the linked footprint. For different widths edit all three rectangles in the [source record](fixtures/buildings/b_arch_passage.json) together and reimport.

Open **Districts ↗** for the [editable shop and viaduct](../../docs/art/authoring/README.md#review-a-district) and seven independent scene studies. Review ports and lane movements, compare editions, save projects or export the meshes. See the [transport contracts](../../docs/art/authoring/STRUCTURES.md) and [review captures](../../docs/art/RESEARCH.md#r-007).

### Try a street profile

Open **Traits** and choose an appearance profile or one of the ten field groups. All 24 editable forms start with a separate companion. Try **Tile office** for upper shop signs, **Balcony slab** for laundry and railings or **Warehouse** for loading bays. See the [15 study sheets and sources](../../docs/art/RESEARCH.md#r-005).

1. Pick **Fixtures → Shop front** or import [the site](../../docs/art/examples/shop_front.site.json) and [its companion](../../docs/art/examples/shop_front.traits.json) together in either order. A companion alone attaches to the current matching site. A site alone opens without traits. Invalid input leaves the current preview intact.
2. Under **Traits → Windows** change **Tint** and compare the same 10 m frontage and entrance. Expand a field's status for its origin and any placement reason. The counts describe the near view. The shop has no projection allowance, so its fascia stays flush.
3. Change **Width**. The preview follows the site. Choose **Use site values** to synchronize the measured context before exporting. Explicit site finishes also win. Change a matching field in Traits to edit both together. A preset window stays implicit unless the site pins it.
4. Use **Save site** and **Save traits** for separate JSON files. Import keeps all 85 values, including unsupported treatments, opaque references and authored choices. Switching profiles is an explicit edit and preserves authored fields. Expand the context summary to detach the companion. Undo restores the previous pair.

The editor uses the shared [catalog](../world-store/building_traits.json). Profile and reference IDs never load images or scripts. The local studies use stable IDs from `study_01a` through `study_15e`, corresponding to plates 01A through 15E in the private photo index. Only the synthetic studies use the kit's reviewed fictional sign panels by default. Incoming abstract graphics have no lettering.

The earlier **Materials → Streetscape** controls remain available on plain records. For example, `"appearance": {"streetscape": {"profile": "akihabara", "signs": 85, "neon": 70}}` uses the original percentages. A companion supersedes those controls without editing the input site.

### Compare fire escapes

Open **Library → Fixtures → Spiral escape** or **Switchback escape**. The rear wall faces the camera. To keep the same building ID and window variations, stay on one fixture and change **Traits → Services → Fire escape**. Compare [both views](../../docs/art/RESEARCH.md#r-006), then reduce **Clearance** on edge 1 → 2 to see the omission reason.

The spiral needs a clear wall 2.2 m wide and 2.4 m of free space in front of it. The switchback needs 4.4 m and 2.1 m respectively. Both reach the highest occupied floor. **Straight** uses the original single 3 m flight. A required site stair takes priority.

The CLI supplies the matching companion for these two examples unless you pass `--traits`. To export the other shape, replace `spiral_escape` with `switchback_escape` and choose a fresh directory.

```sh
python3 tools/world-builder/world_builder.py generate --example spiral_escape \
  --world-key japan_horizon --output output/spiral
```

### Try a street corner

1. Start on **Shop stack**. The first floor has a convenience store and the apartments above it have balconies. Increase **Width** or drag a corner in **Footprint**. The shop gains display windows and keeps one principal entrance. An alley can have a separate service door.
2. Try **L shape** and **Court**. Use **Draw** for a new outline, then close the ring. Drag a point, click a plus to split an edge or enter coordinates under **Points**. Change **Front edge** to move the principal entrance. Set another edge to **Party wall** to leave it blank. Use the undo and redo arrows to compare changes.
3. A flat roof supports concave outlines and courtyards. Pitched roofs, halls and industrial spans use rectangles. The editor switches an irregular facade to a flat roof. The Python API rejects incompatible input. If a required detail cannot fit, review the error and change the corresponding clearance, height or detail.
4. Change **Ground floor**, the structure, materials or variation key. A key change can repeat a choice. **Library** includes 24 editable styles, four Tokyo landmarks, 14 test buildings and three fictional street studies. The temple pool picks a compatible frozen model. **Fixed temple** lets you pin one of 50 choices. A landmark retains its authored proportions.
5. Drag the model to orbit, Shift-drag to pan and scroll to zoom. Press **F** to fit. Compare **Near**, **Mid** and **Far** with the same camera. Use **Street** to compare approach distances or frame the skyline at 1.2 km. **Chase** places a car silhouette in front of the building using the stationary chase camera height and lens. Both views replay a straight approach from 230 to 30 m at 30 or 90 km/h. The guide is visible in PNGs and excluded from GLB geometry. The studio does not simulate driving.
6. **Save JSON** preserves the editable input. **Import** validates it before changing the current view. The camera button saves a PNG. **Export GLB** saves the selected level at full scale with named material slots and UVs. Kit GLBs reference separate textures. A generic model viewer shows the color multipliers until you bind the PNGs.

The browser sends JSON to the loopback process. Files only leave the editor through the browser's download controls. Save your edits before reloading. Restart the server after changing kit files. A street study saves a small studio selection such as `{"street":"chiba"}`.

## Use the generators without graphics

```sh
python3 tools/world-builder/world_builder.py list
python3 tools/world-builder/world_builder.py check
python3 tools/world-builder/world_builder.py example shop_stack > shop.json
python3 tools/world-builder/world_builder.py generate --record shop.json --output output/my-shop
python3 tools/world-builder/world_builder.py generate --example b_hall --world-key demo_2
python3 tools/world-builder/world_builder.py generate \
  --record docs/art/examples/shop_front.site.json \
  --traits docs/art/examples/shop_front.traits.json \
  --world-key japan_horizon --output output/map-shop
```

Use a new output directory for each export. With `--output`, the builder writes `near.glb`, `mid.glb`, `far.glb` and `resolved.json`. It prints the resolved record to standard output and structured errors to standard error. An optional `--edit PATH` applies a reviewed replacement with matching ID and SHA-256 of the original record bytes. Real site records and edits stay in private storage.

Pass `--traits PATH` to use a [map companion](../../docs/art/WORLD_GENERATOR_SPEC.md#traits). With `sites/<id>.json` the CLI also looks for a sibling `traits/<id>.json`. An explicit path wins. The export adds a separate `traits.json`. The dependency hashes in `resolved.json` cover the input bytes and the shared field catalog. A mismatch with the site prevents publishing.

The Python API accepts plain dictionaries. From `tools/world-builder/` run the following example.

```python
from builder import example, generate
from batch import package

record = example("shop_stack")
part = record["parts"][0]
part["outer_m"] = [[0, 0], [28, 0], [28, 8], [18, 8], [18, 12], [0, 12]]
record["generation_key"] = "shop_b"
result = generate(record)
print(result["sockets"], result["diagnostics"])
print(len(result["geometry"]["near"]), "triangles")
files = package(result)
```

The four building generators live in [facade_v1](generators/facade_v1), [hall_v1](generators/hall_v1), [span_v1](generators/span_v1) and [arch_passage_v1](generators/arch_passage_v1). The common entry point applies the [record and choice rules](../../docs/art/WORLD_GENERATOR_SPEC.md#record) first. JSON points use local right and depth in meters. The exterior runs counterclockwise and holes run clockwise, without a closing point. The front follows the named edge. Mesh axes are right, up and negative depth. Use the anchor and yaw for placement. Bounds and socket `grid_m` use grid east, north and up.

- Pass `traits=raw_bytes` or `traits=doc` and `world_key="japan_horizon"` to `generate` for the example pair. Use bytes when exact file digests matter. A dictionary is hashed in canonical form. For batches use `Batch(world_key="japan_horizon").run(records, traits={site_id: raw_bytes})`. Missing entries retain their plain site behavior.
- Inspect `trait_status`, `trait_conflicts` and `frontage_requests` on a paired result. The companion stays intact in `result["traits"]`. Apply the reported site values before calling `package`. Profiles are resolved only on an explicit authoring request such as `traits.companion(record, "akihabara")`. The [local presets](trait_presets.py) serve the editor and review scenes. The map supplies its own resolved choices.
- Pass `reserves=[{"outer_m": [...], "bottom_m": 0, "top_m": 5}]` to protect a volume in grid coordinates. Overlapping required volumes fail. A projected optional detail can be omitted with a warning.
- `Batch().run(records, edits=(), workers=1)` checks neighboring volumes and duplicate landmark bindings. Reuse the same batch for incremental edits with a pinned kit. Treat results as read-only. For in-memory edits use `digest(canonical(record))` from `kit.py`. The file interface uses exact bytes.
- The default context uses `world_demo` and the catalog revision. To load a changed library, create a new `Kit(root)` and pass it to `generate(record, kit)`. Dependencies and selected IDs are recorded. A change to a texture keeps the physical footprint, entrances and variation keys intact.
- The editor accepts a combined preview of up to 128 KiB. Import allows additional space for escaping the two files. The prototype accepts up to 24 parts, 96 points per ring, 16 courtyards per part and 200 stories. It guards against excessively dense facades and meshes. Split large sites into their actual buildings. The builder assumes resolved heights, lot boundaries and exposed faces. It does not survey terrain, infer tenants from the map or compile a playable road network.

## Rebuild the source artwork

```sh
python3 tools/world-builder/make_art.py output/building-art
python3 tools/world-builder/freeze.py output/temple-collection
```

The first command generates the 67 original PNGs, 36 modules and five landmark assets, including the synthetic tower. The second freezes 50 reproducible hall designs with inputs, credits, descriptors and all three mesh levels. Compare the resulting folders with the active kit before adopting a change. Both commands protect existing files by default. A normal build reads frozen models directly.

Panel texture paths are `materials/<module_id>/albedo.png` under the kit root. Replace an image at the same dimensions to redesign a panel. Use the original physical size and mounting point for replacement geometry. Each asset must be present in [catalog.toml](../../art/world/kit/v1/catalog.toml). Existing starter tokens resolve to the shared materials under `art/materials/`.

## Verification

```sh
python3 -m unittest discover -s tools/world-builder -v
node --test tools/world-builder/test*.js
```

The server tests use a temporary loopback socket. To run without a socket, change to this directory and run `python3 -m unittest test_builder test_geometry test_art`. Node is only needed for the JavaScript tests. The existing [workspace checks](../../README.md#checking-changes) still cover the game and starter pack. The 3D previews use their own lighting, camera and local geometry. Device frame times and game integration require a separate comparison.
