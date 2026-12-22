# Japan Horizon design agent brief

You’re shaping the look of an open world for a driving game. Judge the scene from the driver’s eye level and the chase camera. At speed, the driver should still see the next bend, pick out the road edge and recognize the character of the area. Version 0.1.12 offers three starting points. Electric has tightly packed facades and high-contrast signs. Old Town has timber, awnings and closely spaced storefronts. Rural has an open horizon, fields and scattered houses. This fictional test district gives you room to try your own ideas.

**You can change the code.** Edit PNGs, TOML and GLBs, write generators or change the geometry, UVs, lighting, WGSL, Rust, package formats and Art Workshop. If the current format cannot express your idea, demonstrate it on one block, explain the benefit and update the related tools, checks and documentation. Proposals for new techniques are welcome. If you change the drivable surface, coordinate with the physics author to keep the visible road and collision geometry aligned.

**Write in clear English for an international audience.** Follow the [project language guidelines](../AGENTS.md#language) in the Art Workshop interface, code comments, documentation, credits and pull requests. Preserve API identifiers, file paths, proper names and intentional in-world lettering such as Japanese text on street banners.

Record hypotheses, test conditions, observations and comparisons in [Research](../docs/art/RESEARCH.md). List outstanding checks. When an accepted rule changes, update the art direction and [decision log](../docs/art/DECISIONS.md) in the same PR.

For a real building, street or connected structure, use the [district authoring guide](../docs/art/authoring/README.md) and [Building Studio instructions](../tools/world-builder/AGENTS.md). Keep private map bindings separate from reusable artwork.

## Where to work

1. Read the [project guidelines](../AGENTS.md), [art direction](../ART_DIRECTION.md) and the [artist guide](../ART_GUIDE.md). Confirm the branch and scope for the task and check for other contributors’ local edits. Choose two camera angles and use the same pair for your before and after shots.
2. Explore the [palettes](styles), [facades](buildings) and [shared surfaces](materials). Start with one reusable element. Check it up close, from a distance, on a neighboring building and in motion.
3. Follow the asset through [materials and layers](../crates/art/src/lib.rs) → [import](../crates/art/src/author.rs) → [build](../crates/presentation/build.rs) → [geometry](../crates/presentation/src/mesh) → [shader](../crates/presentation/src/scene.wgsl). Use the [Art Workshop](../tools/art_viewer/index.html) for a quick preview. Check the final result in the game.
4. Include screenshots or a short video in the pull request. Record sources in [CREDITS.md](CREDITS.md) and report changes in package size and memory use, test results and ideas for further experiments. Before taking control of the game for a test, read [DEBUG.md](../docs/DEBUG.md).

## Fitting a large city on Thor

The estimates below are starting points for discussion. Measurements can justify revising any of them. The [artist guide](../ART_GUIDE.md) lists the checks the current importer enforces.

**Build families of facades.** For a hundred buildings, try a few reusable walls, window bays, bases, roofs and storefront modules. Use each building’s stable ID to vary bay width, floor count, color, window patterns, awnings and sign placement. Save unique details for landmarks. Keep bricks and windows at a consistent physical scale. At a distance, you can replace fine geometry with a simpler section that preserves the block’s silhouette and color.

**Check for flicker.** A single surface with a painted frame is often enough for a window. Windows on current buildings sit 7–9 cm out from the wall. Coplanar faces can fight over a pixel even with a reversed depth buffer. Move the camera smoothly past the facade at an angle from 30, 100 and 230 m away. If only the stripes in a texture shimmer, check the mip levels, line widths and contrast.

**Share textures.** Separate PNGs are convenient for artists. The build already combines them into a single GPU texture array, with its own mipmaps for each layer. Keep tiling walls and asphalt on separate layers to prevent neighboring materials from bleeding into the image. For dozens of small, unique stickers, plaques and signs, consider automatically packing them into a texture atlas with a UV table. A 1024² atlas is enough for a trial. Extend the edge pixels into the padding around each island and process each mip level separately. Check for halos from a distance. The atlas packer still needs to be written. You can keep the source files separate.

### Quick estimate

For a square RGBA8 texture with a full mip chain, estimate the size in bytes as `width × height × 4 × 4/3`. Divide by 1,048,576 for MiB. This covers texture data alone, excluding driver alignment, geometry, frame buffers and temporary copies during loading.

| Scenario | Texture memory |
|---|---:|
| One layer at 256² / 512² / 1024² / 2048² | 0.33 / 1.33 / 5.33 / 21.33 MiB |
| Starter set of 24 materials plus one white layer at 256² | 8,738,100 bytes ≈ 8.33 MiB |
| Starter set with the 17 Studio materials used in Tokyo Bay, 42 layers at 256² | 14,680,008 bytes ≈ 14 MiB |
| Current set with all 67 Studio materials including those 17, 92 layers at 256² | 32,156,208 bytes ≈ 30.67 MiB |
| All 92 layers increased to 512² | ≈ 122.67 MiB |
| 1,000 buildings, each with a unique 1024² facade, all loaded at once | 5.21 GiB |
| The same buildings sharing 32 layers at 256² and one separate 1024² atlas | ≈ 16 MiB |

The last row counts only facade textures. The two sizes require separate resources in the renderer. One 1024² atlas costs as much as 16 fully occupied 256² layers. Savings depend on how much space you fill and how often you reuse the textures. PNG compression reduces disk space. The GPU format determines memory use after decoding.

**Example of future streaming.** The [architecture estimates](../ARCHITECTURE.md) include a scenario with 1,000 buildings per km² and 250 × 250 m cells. A 7 × 7 window covers 3.06 km². Even one unique 1024² atlas per cell would take about 261 MiB for that window. At 250 km/h along a grid line, you would need another seven atlases every 3.6 s, about 37 MiB of decoded data. Load the shared set once and store material references and variation parameters in each cell. For occasional landmarks, you could load district packs and unload them when the player leaves. The current test area loads all at once.

For a first experiment, try to keep the shared library within 32 MiB and the visible district additions within 16–32 MiB in total. This fits within the preliminary estimate of 700 MB for materials and textures across the whole game. No memory is reserved in advance. For each proposal, compare package size from `bake`, bytes from `check`, triangle and draw call counts, p50/p95/p99 frame times and peak memory on the same route. Record the device and test duration. At 60 FPS, the entire frame has 16.7 ms. Say which measurements you could not take.
