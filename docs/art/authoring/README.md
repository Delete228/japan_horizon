# Extending Building Studio for real districts

**Start with one shop beside a rail viaduct.** An artist must be able to change the shop, move a pier within a permitted area, rebuild the district and still see both edits. The building keeps its ID and entrance. Driving under the viaduct must leave the car on the street. A failed edit must leave the previous district intact.

[Agent instructions](../../../tools/world-builder/AGENTS.md) · [Building work](BUILDINGS.md) · [Structure work](STRUCTURES.md) · [Authored places](PROJECTS.md) · [Map inputs and automation](MAP_HANDOFF.md) · [Field reference](../WORLD_GENERATOR_SPEC.md)

## Give an agent one assignment

For a named place to be treated like Akihabara, start with the [place review](PLACE_REVIEW.md). Share the agreed frame, protected views and outside connections before dividing the work below.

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

## Review a district

Run [Building Studio](../../../tools/world-builder/README.md#open-the-studio) and open **Districts ↗**. Choose **Shop & viaduct**. Switch **Original** and **Authored** with the same camera. The shop changes its variation and the west pier moves two meters away from the street. Open **Connections** for port levels and entrance positions. The shop and all four exterior ports stay in place.

1. In **Authored**, change **Variation** and set the first pier station to 8 m. Click **Apply edits**. Use **Edit files** for a full replacement or companion already declared by the project.
2. Try 20 m. The support would block the road. Studio shows the failure, keeps the last good view and disables export of the invalid draft. Use **Reset** to return to the loaded project.
3. Use **Save project** to download the reviewed edits, manifest and `camera.json`. Unzip the project. **Import** takes that directory and the matching export root, or one standalone scene JSON. The camera travels with the project. **Export build** downloads the selected assembly separately. Requests stay on the local server and have a 16 MiB limit for district review. Use the CLI for larger inputs.
4. Compare **Near**, **Mid** and **Far** in Orbit and Street, then try **Drive by**. These views simulate an approach for visual review. They do not run vehicle physics. See the [comparison captures](../RESEARCH.md#r-007).

To reproduce the review offline, use fresh output directories from the repository root.

```sh
python3 tools/world-builder/world_builder.py demo --output output/district-demo
python3 tools/world-builder/world_builder.py district \
  --project output/district-demo/project --export output/district-demo/export \
  --output output/district-review --html --focus b_shop_demo --workers 3
```

Open `output/district-review/comparison.html` directly in a browser with WebGL 2 and DecompressionStream. Switch between the selected building and the whole area. The standalone file embeds both assemblies for read-only review. Keep private comparisons with their source data.

The demo copies the exact example inputs into an invented export and pins the project copy to kit revision 3. The historical [revision 2 manifest](examples/project.json) stays intact. A real revision mismatch fails. Use `district --base` in a separate output directory to recover the unedited selection. Repeat `--project` for compatible projects with distinct owners. To inspect a changed export before a manual rebase, run the following command.

```sh
python3 tools/world-builder/world_builder.py compare \
  --project PROJECT --previous OLD_EXPORT --export NEW_EXPORT
```

The [scene command](STRUCTURES.md#start-with-one-crossing) handles an independent structure. The [district command](PROJECTS.md#review-builds) assembles linked buildings and scenes from a pinned export. The map team supplies complete source scenes, neighboring windows, elevations and external joins. It owns acceptance, activation and rollback in the map viewer. The fictional [street studies](../../../tools/world-builder/streets.py) remain independent.
