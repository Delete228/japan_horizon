# Japan Horizon artist guide · 0.1.12

[Art direction](ART_DIRECTION.md) · [Research](docs/art/RESEARCH.md) · [Decision log](docs/art/DECISIONS.md)

[Design agent brief, techniques and memory budget](art/AGENTS.md) · [Artwork credits](art/CREDITS.md) · [Building the game](README.md)

![A street in Electric with in-game materials](docs/electric.png)

## Start with one window

1. On your branch, open the [Electric window](art/buildings/electric/window.png). Widen the frame or change the reflection. Save your test version under a different name.
2. Open `art-viewer.html` from the artist kit in a browser. The file runs entirely in the browser. Select Electric and the `ELECTRIC_WINDOW` material, click **Try PNG** and compare **A · Original** with **B · Preview**. To try a GLB, click **Open GLB** or drag it onto the scene. Previews last only for the current tab.
3. When you’re happy with the result, save the PNG at the original path in `art/`. Check it in the game on a nearby building and at the far end of the street. The Art Workshop shows a simplified block layout. Perspective, lighting and scale differ in the game. The HTML file captures the source assets at the time you generate it. You can rebuild it after editing.
4. Include the changed source file, before and after shots and attribution in your pull request. The game takes its assets directly from the repository. Release builds include them automatically.

### Commands to run from the repository root

```sh
cargo run --locked -p jh-art --features authoring -- check
cargo run --locked -p jh-art --features authoring -- view
cargo run --locked -p jh-art --features authoring -- bake
```

`check` validates the active set. `view` creates a standalone `target/art-viewer.html`. You can pass a path to a test GLB after `view`. `bake` reports the size of the compressed package, `target/starter.jha`. A regular build packs the assets automatically. Run `cargo test --locked -p jh-art --features authoring` to check all four templates and package integrity as well.

### Preview changes in the game

On macOS or Linux, run this command from the project root.

```sh
JH_ART_DIR="$PWD/art" cargo run --locked -p client --features art-dev --bin japan-horizon
```

On Windows, use PowerShell.

```powershell
$env:JH_ART_DIR = (Resolve-Path art).Path
cargo run --locked -p client --features art-dev --bin japan-horizon
```

Save the file. The game checks for changes in the background roughly every 0.6 s. If an error occurs, it keeps the last loaded scene and prints diagnostics to the terminal. Rust and WGSL changes require a rebuild. On Android, install the rebuilt APK. Run automated drives separately under the [debugging guidelines](docs/DEBUG.md).

## Materials and districts

Editing a shared material changes every instance. Use seamless textures with gentle contrast for walls, road surfaces and wood. Give tintable details a light base color. The game multiplies it by the surface color. Draw windows and signs edge to edge. Signs appear at a 4:1 aspect ratio and vending machine fronts measure 1.44 × 2.06 m. The current packer puts each image in its own 256² layer and generates mipmaps. Source images can be rectangular.

[Electric](art/styles/electric.toml), [Old Town](art/styles/old_town.toml) and [Rural](art/styles/rural.toml) each define six `walls` colors and five `accents` in `#RRGGBB` format, plus material names for `wall`, `window`, `sign` and `vending`. The `sign_every` field controls sign spacing (1–1024). Rural, for example, uses the Old Town sign and vending machine alongside its own walls and windows.

| Material name in GLB or TOML | Editable PNG |
|---|---|
| `ASPHALT` | [materials/asphalt.png](art/materials/asphalt.png) |
| `GRAVEL` | [materials/gravel.png](art/materials/gravel.png) |
| `CONCRETE` | [materials/concrete.png](art/materials/concrete.png) |
| `GLASS` | [materials/glass.png](art/materials/glass.png) |
| `WOOD` | [materials/wood.png](art/materials/wood.png) |
| `ROOF` | [materials/roof.png](art/materials/roof.png) |
| `GRASS` | [materials/grass.png](art/materials/grass.png) |
| `METAL` | [materials/metal.png](art/materials/metal.png) |
| `RUBBER` | [materials/rubber.png](art/materials/rubber.png) |
| `ELECTRIC_WALL` | [buildings/electric/wall.png](art/buildings/electric/wall.png) |
| `ELECTRIC_WINDOW` | [buildings/electric/window.png](art/buildings/electric/window.png) |
| `ELECTRIC_SIGN` | [buildings/electric/sign.png](art/buildings/electric/sign.png) |
| `OLD_WALL` | [buildings/old_town/wall.png](art/buildings/old_town/wall.png) |
| `OLD_WINDOW` | [buildings/old_town/window.png](art/buildings/old_town/window.png) |
| `OLD_SIGN` | [buildings/old_town/sign.png](art/buildings/old_town/sign.png) |
| `RURAL_WALL` | [buildings/rural/wall.png](art/buildings/rural/wall.png) |
| `RURAL_WINDOW` | [buildings/rural/window.png](art/buildings/rural/window.png) |
| `VENDING_ELECTRIC` | [props/vending_machine/electric/front.png](art/props/vending_machine/electric/front.png) |
| `VENDING_OLD` | [props/vending_machine/old_town/front.png](art/props/vending_machine/old_town/front.png) |
| `BARK` | [vegetation/bark.png](art/vegetation/bark.png) |
| `FOLIAGE` | [vegetation/foliage.png](art/vegetation/foliage.png) |
| `PAINT` | [vehicles/paint.png](art/vehicles/paint.png) |
| `MOUNTAINS` | [environment/mountains.png](art/environment/mountains.png) |
| `SIDEWALK` | [materials/sidewalk.png](art/materials/sidewalk.png) |
| `AD_H01`–`AD_H04`, `AD_H08`, `AD_V01`–`AD_V04` | [Building Studio signs](art/world/kit/v1/materials), horizontal 4∶1 and vertical 1∶4 |
| `AD_P01`, `AD_P02`, `AD_P04` | [Building Studio posters](art/world/kit/v1/materials), 3∶4 |
| `SHOP_01`, `SHOP_02`, `DOOR_01`, `WINDOW_03`, `LIT_03` | [Building Studio storefronts, door and glazing](art/world/kit/v1/materials) |

For Building Studio slots, open the lowercase material folder and edit `albedo.png`. The game and the offline kit share those images. The Art Workshop shows them in the **Building Studio** section of its texture library.

The client embeds all 67 [Studio kit materials](art/world/kit/v1/materials) as `KIT_` slots. The 17 short Rust names above are aliases for those same layers in Tokyo Bay. Look for the prefixed names in the Art Workshop. A model names the kit texture by its lowercase directory name. For example, `window_01` maps to `KIT_WINDOW_01`. Shared uppercase names retain their existing slots. A new or revised texture requires matching art in the client and the offline compiler. [Building detail](docs/world/BAKING.md#building-detail) follows the three published Studio levels.

The current importer accepts single-frame PNGs with 8-bit RGB or fully opaque RGBA, up to 2048 × 2048 pixels and 20 MiB. Add a new slot to [SLOTS](crates/art/src/lib.rs) and to the relevant surface or style. To experiment separately, run `python3 tools/generate_starter_art.py` to recreate the starter set in `output/`. This leaves the artists’ PNGs in `art/` untouched.

![Timber facades in Old Town](docs/old-town.png)

## Models from Blender and other editors

Export a static GLB in meters with triangles and opaque materials. Keep the names from the table and the first UV channel, `TEXCOORD_0`. The material color acts as a multiplier. Use `SOLID` for flat colors and `BRAKE_LIGHT` for brake lights on the car body. Blender suffixes such as `PAINT.001` work. The game uses images from the shared library. The importer currently accepts GLBs up to 16 MiB without embedded images, animation, skeletons, morph targets or sparse data. The Art Workshop gives you a preview. The Rust importer performs the final checks.

**Vending machine.** Edit [model.glb](art/props/vending_machine/model.glb). Place the origin at the midpoint of the bottom rear edge. In meters, the bounds are ±0.72 on X, 0 to 2.06 on Y and 0 to 0.16 on Z toward the street. Use up to 48 triangles. The `VENDING_ELECTRIC` front automatically takes the district’s material.

**Cars.** Import `template.glb` from the appropriate folder. Export only the body as `body.glb` alongside the template. To restore the procedural model, move your `body.glb` to a drafts folder outside `art/`. The wheels move independently. Leave room for steering and suspension travel. Test braking and all camera views in the game. The current limit per body is 32,000 triangles and ±8 m on each axis. The front points toward −Z, up is +Y and right is +X. Place the origin on the ground below the center of mass.

Five playable profiles use four body templates. Rally AWD shares the [B600 body slot](art/vehicles/b600). Its procedural body has blue paint and plate `04-19`. A custom `art/vehicles/b600/body.glb` supplies the body and colors for both profiles. Check both in the game after changing it.

Use these in-game hub positions when sizing wheel arches. Each template leaves 0.06 m ahead of and behind the tire with the wheels pointing straight ahead.

| Template | Hub X, m | Hub Y and tire radius, m | Front axle Z, m | Rear axle Z, m |
|---|---:|---:|---:|---:|
| [B600 and Rally AWD](art/vehicles/b600/template.glb) | ±0.75 | 0.310 | −1.1844 | 1.3356 |
| [Supercar](art/vehicles/supercar/template.glb) | ±0.75 | 0.340 | −1.5344 | 1.2056 |
| [SUV](art/vehicles/suv/template.glb) | ±0.79 | 0.310 | −1.4250 | 1.4250 |
| [Drift](art/vehicles/drift/template.glb) | ±0.75 | 0.324 | −1.3356 | 1.1844 |

The [district generator](crates/presentation/src/mesh/district.rs) currently assembles individual buildings. You can change both the generator and the renderer to try new shapes, assembly rules or effects. Check any format changes against the game, the Art Workshop and the tests.

## Practice map buildings

The [practice map](crates/presentation/src/mesh/district/kit.rs) uses twelve reusable models from [Building Studio](tools/world-builder/README.md). The inputs are synthetic fixtures from kit revision 3 on grid `demo_grid`. The electronics street mixes four-, six- and nine-story shops on narrow, deep lots. The waterfront has glass offices, hotels and apartment towers. Tiled homes and timber shops frame the temple halls and five-story pagoda. Farmhouses and siding houses line the country roads. The [station square](crates/presentation/src/mesh/district/station.rs) has three custom landmarks. Edit their geometry in Rust.

The [lot layout](crates/simulation/src/district/lots.rs) supplies the same oriented footprint for contact, map symbols and rendering. Use `Plot::width` along the facade and `Plot::depth()` toward the street. The street-facing lots use the Studio shells. Apartments and offices inside the blocks use simpler meshes. The baker joins adjacent shop wall panels that share a horizontal edge and continuous UVs.

Edit the [model list and profiles](tools/world-builder/practice.py), then run these commands with Python 3.11 or later. The first replaces both generated files. The second only checks for differences.

```sh
python3 tools/world-builder/practice.py
python3 tools/world-builder/practice.py --check
cargo test -p presentation --locked studio_models_fit
```

The [model table](art/world/practice/models.rs) binds byte ranges in `geometry.bin` to materials and colors. Each vertex stores five little-endian 32-bit floats for local X, Y, Z and UV, centered on the lot with +Z toward the road. The game fits each shell to the lot and selects colors, glazing and signs by plot ID. The halls use the middle detail level to keep their steps and columns. The other models use the far silhouette with separate street details. Rebuild the game after changing geometry. Playing requires no Python or external map files.
