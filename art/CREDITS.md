# Japan Horizon · Artwork credits

© 2026 [Delete228](https://github.com/Delete228) and Japan Horizon contributors. The original artwork in 0.1.12 and the code share the [GPL-3.0-only](../LICENSE) license. See [AUTHORS](../AUTHORS) and the Git history.

| Source files | Origin and editing |
|---|---|
| 24 PNGs covering surfaces, windows, vegetation, signs, car paint and vending machines | Original project artwork. The [generator](../tools/generate_starter_art.py) created the starter set. Make further edits directly in the PNGs |
| Three TOML files | Original color palettes for the fictional districts |
| `props/vending_machine/model.glb` | Original geometry for a wall-mounted vending machine in an editable GLB |
| `vehicles/*/template.glb` | Car body geometry exported from the [project’s procedural models](../crates/presentation/src/mesh.rs) as editable GLBs |
| `docs/electric.png`, `docs/old-town.png` | Frames of the Japan Horizon test district from the game renderer |
| `docs/agent-control.png`, `docs/bridge-debug.png`, `docs/circuit.png` | In-game captures from the Japan Horizon 0.1.13 debug client on macOS, showing the English HUD |

The six [Kanto screenshots](../docs/kanto/) are original Japan Horizon captures by the project contributors under [GPL-3.0-only](../LICENSE). The [camera notes](../docs/art/RESEARCH.md#r-009) identify the game sources and views. The PNGs come directly from the game renderer with the HUD hidden.

For each new work, record the path, author, source, license and changes. Include the source file in a format that others can edit. For third-party material, keep the terms and permissions for redistribution.

## Building kit v1

Japan Horizon contributors created the [building kit](world/kit/v1) and [local studio](../tools/world-builder) under GPL-3.0-only. All assets here are original project work. The same license covers redistribution and modification with the source. See the [license](../LICENSE) and Git history.

| Source files under the kit root | Origin and editing |
|---|---|
| `materials/` and `source/materials/surfaces.py` | Eight seamless surfaces and fourteen opaque panel designs. The authoring script reuses the original rasterizer and lettering in [generate_starter_art.py](../tools/generate_starter_art.py). |
| `modules/` and `source/modules/fittings.py` | Original dimensions, attachment descriptors, six shape recipes and seven sets of near and mid meshes for the [module sheet](../docs/art/WORLD_GENERATOR_SPEC.md#modules). |
| `landmarks/` and `source/landmarks/tokyo.py` | Original low-poly geometry for four Tokyo exteriors and a fictional observation tower. The [reference list](../docs/art/BUILDING_KIT_PLAN.md#tokyo-landmarks) records the published heights and visual cues. Other proportions, foundation outlines and entrances are estimates. No photographs, scanned geometry, logos or map records were imported. |
| `styles/`, `generators/`, `pools/`, `models/` and `source/models/` | Presets and test collections from the project specification. [freeze.py](../tools/world-builder/freeze.py) builds the fifty model variants with the original hall generator. Each source folder records the input, key, version, author and license. |

[Rebuilding the editable originals](../tools/world-builder/README.md#rebuild-the-source-artwork) leaves the shared game materials unchanged.

The [offline review captures](../docs/art/comparisons/R-003/) are original exports from Building Studio by Japan Horizon contributors, shared under the same license. The chase reference silhouette is drawn in [viewer.js](../tools/world-builder/test/viewer.js).

Kit revision 2 adds original, GPL-3.0-only [hand-drawn shop lettering, posters and illuminated panes](world/kit/v1/source/materials/street.py) by Japan Horizon contributors. The [street props](../tools/world-builder/street_props.py), [review locations](../tools/world-builder/streets.py) and [contact sheets](../docs/art/comparisons/R-004/) are original project work under the same terms. The [visual references](../docs/art/RESEARCH.md#r-004) informed scale, colors, signs and lighting. The project includes no photographic pixels, external fonts, brand logos or imported geometry from those references.

The [procedural fire escapes](../tools/world-builder/generators/fire_escape.py) and [comparison views](../docs/art/comparisons/R-006/) are original work by Japan Horizon contributors under GPL-3.0-only. The stairs reuse the kit's `METAL` and `door_02` materials.

Kit revision 3 adds nine original [street furniture and vegetation modules](world/kit/v1/source/modules/streets.py), the procedural [building and scene generators](../tools/world-builder/generators/) and [synthetic review captures](../docs/art/comparisons/R-007/) by Japan Horizon contributors under GPL-3.0-only. The modules use starter materials and original dimensions. The captures use invented layouts in Building Studio. No private district imagery or map inputs are included.

The fictional practice map uses [twelve reusable building meshes](world/practice) by Japan Horizon contributors under GPL-3.0-only. The [export script](../tools/world-builder/practice.py) runs the original [synthetic fixtures](../tools/world-builder/fixtures/buildings) through kit revision 3, changes shop floor counts and tenants, and centers the models on their lots. The [game renderer](../crates/presentation/src/mesh/district/kit.rs) adds original signs from the kit, glazing, roof fixtures and shrine gates. The [station square](../crates/presentation/src/mesh/district/station.rs) adds three original storefronts by Japan Horizon contributors under the same license. The clock tower, signs, electronics hall and department store use project geometry, lettering and kit textures. [Rebuild instructions](../ART_GUIDE.md#practice-map-buildings).
