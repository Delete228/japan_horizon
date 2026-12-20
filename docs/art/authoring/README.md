# Extending Building Studio for real districts

**Start with one shop beside a rail viaduct.** An artist must be able to change the shop, move a pier within a permitted area, rebuild the district and still see both edits. The building keeps its ID and entrance. Driving under the viaduct must leave the car on the street. A failed edit must leave the previous district intact.

[Agent instructions](../../../tools/world-builder/AGENTS.md) · [Building work](BUILDINGS.md) · [Structure work](STRUCTURES.md) · [Authored places](PROJECTS.md) · [Map inputs and automation](MAP_HANDOFF.md) · [Field reference](../WORLD_GENERATOR_SPEC.md)

## Give an agent one assignment

| Assignment | Start here | Deliverable |
| --- | --- | --- |
| Extend the generators | [Buildings](BUILDINGS.md), then [Structures](STRUCTURES.md) | Synthetic examples, validated meshes at three distances, sockets, obstacles and failure tests. Preserve the current kit, including fire escapes. |
| Recreate a specific building | [Single building](PROJECTS.md#single-building) | A separate edit, matching appearance settings, references and before/after views. Register original artwork separately if a dedicated landmark is needed. |
| Recreate an exit, street or palace complex | [Whole area](PROJECTS.md#whole-area) | One project across the required windows with explicit members, preserved outside connections and a reversible review build. |
| Supply or refresh map data | [Map handoff](MAP_HANDOFF.md) | Stable IDs, complete footprints, a shared frame, pinned evidence and independent validation. |

### Implementation order

1. **Keep the current building path working.** Run the example below. Verify courtyards, multi-part openings and exact landmark fit. Then extend the generator for curved passages. The map team can develop simplified footprints and clearance checks independently.
2. **Build the shared scene reader and the underpass.** Then add footbridges, station approaches, elevated highways, ramps, intersections and tunnels. A road surface, its visible markings and its lane movements must agree at every join.
3. **Import a project.** Add the project reader and district command in [Projects](PROJECTS.md). Validate the synthetic shop and underpass together. Reject a stale edit or a pier in the street. Add an editor workflow for saving a separate project and reproducing the same camera.
4. **Try one real street privately.** The station exit at Akihabara is the first suggested study. Review Radio Kaikan, the visible shops, station entrance and overhead structures from the same two views. The map team owns the viewer integration. Stop before game baking.

## Run the working example now

Use Python 3.11 or later from the Building Studio checkout. Substitute that interpreter for `python3`. Use a fresh output directory for each run. This example uses only synthetic files.

```sh
python3 tools/world-builder/world_builder.py check
python3 tools/world-builder/world_builder.py generate \
  --record docs/art/examples/shop_front.site.json \
  --traits docs/art/examples/shop_front.traits.json \
  --world-key japan_horizon --output output/shop-before
python3 tools/world-builder/world_builder.py generate \
  --record docs/art/examples/shop_front.site.json \
  --traits docs/art/examples/shop_front.traits.json \
  --edit docs/art/authoring/examples/buildings/v1/edits/b_shop_demo.json \
  --world-key japan_horizon --output output/shop-after
```

Expect `near.glb`, `mid.glb`, `far.glb`, `resolved.json` and `traits.json` in each folder. The [edit](examples/buildings/v1/edits/b_shop_demo.json) changes `generation_key` from `0` to `corner_02`. Compare the resolved input digest, grid, anchor, obstacles and entrance sockets. The new result must record the edit dependency. Reformatting the source bytes should fail the edit check. For a visual comparison in [Studio](../../../tools/world-builder/README.md), import the original pair, then import the replacement record extracted from the edit with its companion. The editor reads the building itself.

## What ships today

The implementation baseline is main at `ba9f181`. It has the offline Python building CLI, editor, three building generators, four build modes, 24 styles, the 85-field companion and the kit at revision 2. The [street studies](../../../tools/world-builder/streets.py) are fictional art comparisons. The separate map checkout at `codex/world-viewer` supplies the grid exporter. See [where to find generated files](MAP_HANDOFF.md#generated-files).

The scene and district commands, project import, full street overlays and authoring controls described here are **implementation targets**. The [scene record](../WORLD_GENERATOR_SPEC.md#scene) and [generator register](../WORLD_GENERATOR_SPEC.md#register) define their geometry. No new engine dependency, game release, data download or model call is required for the synthetic cases.
