# Japan Horizon · Building Studio

Sketch a footprint, try a different shop or roof and export the result. The same Python generators run in the browser preview and from the command line. Everything runs locally using Python 3.11 or later and its standard library. The standalone studio does not load the game, the survey database or remote assets.

[Building specification](../../docs/art/WORLD_GENERATOR_SPEC.md) · [Implementation plan](../../docs/art/BUILDING_KIT_PLAN.md) · [Kit](../../art/world/kit/v1) · [Artwork credits](../../art/CREDITS.md) · [Review and measurements](../../docs/art/RESEARCH.md#r-003)

## Browse the 15 street studies

Build a single offline file from the repository root.

```sh
python3 tools/world-builder/street_review.py output/street-scenes/tokyo-streets.html
```

Open the result directly in a browser with WebGL 2 and DecompressionStream. All meshes, materials and controls are embedded. Use the arrow keys to change places, **View** to switch angles and **All scenes** to compare the whole set. Drag to look around, scroll to zoom and press R to reset the camera. **Save sheet** exports a contact sheet for the selected camera. [See the two comparison sheets](../../docs/art/RESEARCH.md#r-004).

[streets.py](streets.py) assembles fictional blocks with the regular building API. [street_props.py](street_props.py) supplies scale references such as utility poles, trees, cars and people. The road, transit structures, props, times of day, shadows and reflections belong to this art review. The scenes have no gameplay, routes or surveyed positions. The HTML output stays under the ignored output directory.

## Open the studio

On macOS, double-click [BuildingStudio.command](test/BuildingStudio.command). It finds a compatible Python interpreter, opens a free local port and launches your browser. Closing that terminal stops the server.

Alternatively, run the following from the repository root. Substitute your Python 3.11+ executable for `python3`. On Windows use `py -3`.

```sh
python3 tools/world-builder/test/server.py --open
```

The default address is [127.0.0.1:18797](http://127.0.0.1:18797/). Use `--port 0` to choose a free port. Press Ctrl+C to stop the server. A modern browser with WebGL 2 is recommended. Software preview is available with simpler shading.

### Try a street profile

Open **Materials → Streetscape**. Try **Tile office** for stacked retail signs, **Balcony slab** for household details or **Warehouse** for loading bays. Pick **Off** to compare with the base building at the same camera position. The 24 editable style examples start with a profile. The original JSON fixtures keep their original defaults.

The profile sets defaults for window variety, lit windows, balcony contents, sign density and neon trim. Values range from 0 to 100. Keep the balcony module on **Auto** to vary its construction. Lights can vary across rooms or across groups of office windows. A sign needs an eligible occupant, a permitted projection and a free mount. Changing the profile preserves the use of the building. To advertise upstairs, set **Facade → Building use** to **Retail** and leave **Sign** on **Auto**. Halls and industrial spans expose window and light controls.

In a headless build, include an optional block like `"appearance": {"streetscape": {"profile": "akihabara", "signs": 85, "neon": 70}}`. The [specification](../../docs/art/WORLD_GENERATOR_SPEC.md#street-profiles) lists the profile IDs. The same record and world key recreate the same windows, balconies and storefronts.

### Try a street corner

1. Start on **Shop stack**. The first floor has a convenience store and the apartments above it have balconies. Increase **Width** or drag a corner in **Footprint**. The shop gains display windows and keeps one principal entrance. An alley can have a separate service door.
2. Try **L shape** and **Court**. Use **Draw** for a new outline, then close the ring. Drag a point, click a plus to split an edge or enter coordinates under **Points**. Change **Front edge** to move the principal entrance. Set another edge to **Party wall** to leave it blank. Use the undo and redo arrows to compare changes.
3. A flat roof supports concave outlines and courtyards. Pitched roofs, halls and industrial spans use rectangles. The editor switches an irregular facade to a flat roof. The Python API rejects incompatible input. If a required detail cannot fit, review the error and change the corresponding clearance, height or detail.
4. Change **Ground floor**, the structure, materials or variation key. A key change can repeat a choice. **Library** includes 24 editable styles, four Tokyo landmarks, eight test buildings and three fictional street studies. The temple pool picks a compatible frozen model. **Fixed temple** lets you pin one of 50 choices. A landmark retains its authored proportions.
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
```

Use a new output directory for each export. With `--output`, the builder writes `near.glb`, `mid.glb`, `far.glb` and `resolved.json`. It prints the resolved record to standard output and structured errors to standard error. An optional `--edit PATH` applies a reviewed replacement with matching ID and SHA-256 of the original record bytes. Real site records and edits stay in private storage.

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

The three generators live in [facade_v1](generators/facade_v1), [hall_v1](generators/hall_v1) and [span_v1](generators/span_v1). The common entry point applies the [record and choice rules](../../docs/art/WORLD_GENERATOR_SPEC.md#record) first. JSON points use local right and depth in meters. The exterior runs counterclockwise and holes run clockwise, without a closing point. The front follows the named edge. Mesh axes are right, up and negative depth. Use the anchor and yaw for placement. Bounds and socket `grid_m` use grid east, north and up.

- Pass `reserves=[{"outer_m": [...], "bottom_m": 0, "top_m": 5}]` to protect a volume in grid coordinates. Overlapping required volumes fail. A projected optional detail can be omitted with a warning.
- `Batch().run(records, edits=(), workers=1)` checks neighboring volumes and duplicate landmark bindings. Reuse the same batch for incremental edits with a pinned kit. Treat results as read-only. For in-memory edits use `digest(canonical(record))` from `kit.py`. The file interface uses exact bytes.
- The default context uses `world_demo` and the catalog revision. To load a changed library, create a new `Kit(root)` and pass it to `generate(record, kit)`. Dependencies and selected IDs are recorded. A change to a texture keeps the physical footprint, entrances and variation keys intact.
- The local editor caps requests at 128 KiB. The prototype accepts up to 24 parts, 96 points per ring, 16 courtyards per part and 200 stories. It guards against excessively dense facades and meshes. Split large sites into their actual buildings. The builder assumes resolved heights, lot boundaries and exposed faces. It does not survey terrain, infer tenants from the map or compile a playable road network.

## Rebuild the source artwork

```sh
python3 tools/world-builder/make_art.py output/building-art
python3 tools/world-builder/freeze.py output/temple-collection
```

The first command generates the 67 original PNGs, 27 modules and five landmark assets, including the synthetic tower. The second freezes 50 reproducible hall designs with inputs, credits, descriptors and all three mesh levels. Compare the resulting folders with the active kit before adopting a change. Both commands protect existing files by default. A normal build reads frozen models directly.

Panel texture paths are `materials/<module_id>/albedo.png` under the kit root. Replace an image at the same dimensions to redesign a panel. Use the original physical size and mounting point for replacement geometry. Each asset must be present in [catalog.toml](../../art/world/kit/v1/catalog.toml). Existing starter tokens resolve to the shared materials under `art/materials/`.

## Verification

```sh
python3 -m unittest discover -s tools/world-builder -v
node --test tools/world-builder/test_frontend.js
```

The server tests use a temporary loopback socket. To run without a socket, change to this directory and run `python3 -m unittest test_builder test_geometry test_art`. Node is only needed for the JavaScript tests. The existing [workspace checks](../../README.md#checking-changes) still cover the game and starter pack. The 3D previews use their own lighting, camera and local geometry. Device frame times and game integration require a separate comparison.
