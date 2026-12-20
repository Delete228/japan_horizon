# Building Studio work order

[Agent guide](README.md) · [Building input](../WORLD_GENERATOR_SPEC.md#record) · [Placement](../WORLD_GENERATOR_SPEC.md#geometry) · [Studio commands](../../../tools/world-builder/README.md)

**Goal.** Keep ordinary blocks cheap to describe. Give an artist control over a particular frontage, passage or landmark. A repeat build must preserve the same opening, entrance and skyline. Work offline on synthetic cases first.

## Choose the smallest change

| Request | Route in kit revision 3 | Work to do |
| --- | --- | --- |
| Ordinary shop, office or apartment | `facade_v1` with a site and optional `jh.traits.v1` companion | Keep a plain record working. Preserve all 85 settings, including values with no current visual treatment. |
| Courtyard or setback | Flat roof with `holes_m` or stacked `parts` | Exercise the map handoff and Studio round trip. The kit already supports these shapes. |
| Straight opening under a building | Separate side volumes with a spanning upper part | Add the passage fixture below. Check the underside, entrances and protected volume at all three detail levels. |
| Curved opening | `arch_passage_v1` | Implement the specialist and its collision checks together. Keep ordinary buildings on their existing routes. |
| One specific site | Explicit generator and settings, or `landmark` for an exact whole model | Complete the private design and the fit check. Use `fixed` or `pool` for reusable designs. |

The map agent owns identity, the simplified footprint, orientation, base elevation, survey conflicts, nearby routes and one owner per complete building. For ordinary sites prefer a rotated rectangle or a few straight edges. Omit decorative curves. Preserve occupied space, useful courtyards, passages, party walls, street clearance and neighboring sites. When a rectangle would close a gap, retain the simplest valid recess or split. Keep the detailed source privately for later authoring. A tile edge never creates a wall.

The map agent may estimate ordinary floor counts from usable height and the preset story height under [section 6](../WORLD_GENERATOR_SPEC.md#geometry). Preserve evidence and mark estimates. An uncertain use can remain `unknown`. A missing verified approach can leave a facade without a declared front. Keep low-priority uncertainties out of the artist's queue. The builder must still reject contradictory explicit dimensions, a blocked required entrance or an incompatible specialist. Report the ID, field and reason. Leave the measured anchor and street geometry intact.

## Where to implement

Paths in this table are relative to [tools/world-builder](../../../tools/world-builder/). Kit paths start at [art/world/kit/v1](../../../art/world/kit/v1/). Coordinate shared files with the lead before editing.

| Existing files | Responsibility |
| --- | --- |
| `records.py`, `kit.py`, `generators/__init__.py` | Validate the closed record and versioned generator parameters. Register the new dispatch explicitly. Scope the single-part and single-story checks to the specialists that need them. Preserve hall and industrial span constraints. |
| `generators/facade_v1/__init__.py`, `generators/surfaces.py`, `generators/roofs.py`, `mesh.py` | Reuse wall, roof and shared-face logic. Check soffits, seams and inward-facing courtyard walls. Avoid projecting modules into openings. |
| `builder.py`, `batch.py`, `traits.py` | Check reserves and neighbors, propagate dependencies, bounds, obstacle shapes and sockets. Preserve companion provenance and report unsynchronized values before packaging. |
| `world_builder.py`, `gallery.py`, `test/server.py`, `test/model.js`, `test/plan.js`, `test/studio.js`, `test/traits.js` | Expose each supported route in the CLI and Studio. Preserve parts, holes, face IDs, generator parameters and trait values through import, edit, undo, save and reopen. Leave an unsupported record unchanged and explain the limitation. |
| `test_geometry.py`, `test_builder.py`, `test_art.py`, `test_frontend.js`, `test_traits_frontend.js` | Extend regressions for the cases below. Keep the existing tests for the open gate, balconies and fire escapes passing. |

**Map handoff.** Tell the map owner which new IDs, openings, projections and reservation checks the builder supports. The map branch's `tools/world-store/building_records.py` currently restricts the automatic draft to a single exterior and lists allowed whole models. Its owner must extend validation, preview, approach and collision handling before enabling richer drafts there. A manual builder edit can already target a published site separately.

## First fixtures

1. Start with [b_courtyard](../../../tools/world-builder/fixtures/buildings/b_courtyard.json) and [b_setback](../../../tools/world-builder/fixtures/buildings/b_setback.json). Add a synthetic flat-roof case with two clockwise holes in one counterclockwise exterior. Omit closing vertices. Reject an outside, touching or intersecting hole. Check that courtyards stay open in roof triangles and collision. Parts may share a boundary. Reject positive-volume overlap.
2. Add `fixtures/buildings/b_passage.json`. Use one `facade_v1` record with three flat parts in local right/depth meters. All span depth 0–12. Parts `left` and `right` span right 0–6 and 12–18, with base 0 and height 5. Part `lintel` spans right 0–18, with base 5 and height 9. Set one story per side, three above, zero rise and no named faces. Use style `tile_office`, use `office`, grid `demo_grid`, zero anchor and zero yaw.
3. Protect right 6.2–11.8 and depth −1–13 from 0 to 4.8 m above the anchor. The opening must remain clear. A 5.2 m top must fail. Repeat after rotating and translating the site **and** reserve to the same grid. Try anchor `[-60,45,-4]` with yaw 90°. Normalize the transformed coordinates and reserve heights to millimeters before validation. Add a street-facing entrance on a side volume and verify that signs, doors and stairs stay out of the passage. The scene owns the pavement, legal access and graph movement.

## New specialist for a true arch

Kit revision 3 adds [arch_passage_v1](../../../tools/world-builder/generators/arch_passage_v1/) under the [registered generator interface](../WORLD_GENERATOR_SPEC.md#dispatch). Try [the fixture](../../../tools/world-builder/fixtures/buildings/b_arch_passage.json) in Studio. Keep the `jh.building.v1` envelope closed. Existing generator IDs retain their parameter sets and defaults.

- Add `generators/arch_passage_v1/__init__.py`, `fixtures/buildings/b_arch_passage.json` and `test_arch_passage.py`. Add the kit descriptor `generators/arch_passage_v1.toml` with `jh.generator.v1`, parameter version 1, rectangle shape, flat roof and the supported module slots. The catalog owner adds the ID to `catalog.toml`. Keep selection explicit. Update the parameter table and tests in the same change.
- Require exactly three axis-aligned rectangular parts named `left`, `right`, `lintel` without holes, with the placement pattern above, arbitrary positive widths and equal depth intervals. Both side bases are zero and both tops equal the lintel base. The lintel covers their combined outside span. Require flat roofs and zero rise. Reject overlapping or inverted sides. Use the existing floor rules on each part.
- The only parameter is required `spring_m`, the positive vertical distance from the building base to the start of the curve. The opening width is the clear gap between the sides. Require an even width in millimeters, radius R equal to half the width, and lintel base equal to `spring_m + R`. The fixture uses `{"mode":"generator","id":"arch_passage_v1","params":{"spring_m":2}}` and the same parts as the straight passage.
- Extrude the upper semicircle through the common depth. With gap midpoint C, sample local right and height at `[C − R cos(t), spring_m + R sin(t)]` for `t = iπ/16`, i from 0 through 16. Round once to millimeters, reject collapsed segments and use identical chords at every detail level. Fill the two shoulders above the curve up to the lintel. Remove shared faces.
- Use the same extruded chord profile for the solid and clearance tests. A box around the entire opening would block the center. The existing three part prisms alone miss the shoulders. Extend obstacle export and neighbor checks together before publishing this route. Version any incompatible output change. Verify a centered 1 m wide reserve up to 4.8 m passes, a full-width reserve above the spring fails and a reserve above the crown fails. Keep an unobstructed center visible at distance.

### Obstacle handoff

Only the arch uses `jh-buildings-4`. It adds 16 shoulder prisms with an optional `floor_m: [a,b]` on each rectangular obstacle. Interpolate the bottom linearly from height a at corners 0 and 3 to height b at corners 1 and 2. The top remains level. The lowest corner defines the conservative base. These heights are local to the anchor in the resolved building and use grid up in transformed neighbor checks. A reader must support this profile before accepting an arch. The three older routes retain their plain and paired output versions.

## Author one landmark

1. Begin with the approved site and synchronized traits. Use the same ID, grid, anchor, yaw and world key throughout. Check the station-facing silhouette and entrance before tuning surface detail. For Radio Kaikan start with a shop study. Escalate to a unique mesh when its shape or key frontage cannot be represented. The current kit includes `tokyo_skytree`. Inspect its actual descriptor and footprint before proposing a binding.
2. Reuse the landmark source pattern in `art/world/kit/v1/source/landmarks/tokyo.py`. For a new asset, keep editable originals under `source/landmarks/<id>/` in the kit. Extend `tools/world-builder/make_art.py` where appropriate, including its style mapping. Register the ID and supply `landmarks/<id>/model.toml`, `near.glb`, `mid.glb` and `far.glb` with matching origins, entrances and bounds. Follow the [whole-model contract](../WORLD_GENERATOR_SPEC.md#dispatch). Credit cleared source art in `art/CREDITS.md`. Keep the actual site binding private.
3. Use exactly `{"mode":"landmark","id":"tokyo_skytree"}` for an eligible Skytree site. Remove generator-only `appearance` when making a whole-model replacement. The asset owns its finish. Fail on a mismatched allowed style, part, hole, dimension, protected volume or duplicate binding. Never stretch a landmark. Suppress the generic building and its attachments once at every distance.
4. Check the base digest before applying a replacement. The file CLI uses the exact site bytes. The current in-memory `Batch.run` uses canonical bytes and checks neighbors in the same grid only. Preserve the file check at import. Transform cross-grid neighbors and reserves into one frame before acceptance. A missing, moved or split site requires explicit review.

Run [Studio verification](../../../tools/world-builder/README.md#verification) and compare the same approaches at 30, 100 and 230 m. Report all three mesh levels, entrance and clearance results, changes to dependencies, unchanged neighboring IDs and unresolved cases. Repeat with shuffled input and worker counts. Keep real inputs, edited site records and private measurements out of the game repository.
