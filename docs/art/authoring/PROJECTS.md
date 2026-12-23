# Author a building or street after generation

[Start here](README.md) · [Map export](MAP_HANDOFF.md#generated-files) · [Edit contract](../WORLD_GENERATOR_SPEC.md#choices) · [Scene geometry](../WORLD_GENERATOR_SPEC.md#scene)

**The maintainer chooses the place and the permitted changes.** A delegated artist or agent records those changes against stable IDs. The map owner checks the resulting scene. A verified, accepted project takes precedence over generated choices for the objects it owns. All other objects continue following map generation. Neither a model answer nor a place name can grant ownership.

## Single building

**Available today.** Select a published building in the map export. Locate the site by ID, check its owning window, compare the evidence and load the site and appearance pair together. Draw a distinction between the three inputs below.

| Input | When to use it | How the base is checked |
| --- | --- | --- |
| Private `environment/v1/direction.json` under the map store | Early art direction, prior to routine automatic review. An approved profile can cover a district. A site can pin `style`, `district`, `generation_key`, `build` or trait `values`. | `sites[owner].base_sha256` covers the map compiler's canonical array of the unedited record and generated companion. A stale direction is withheld. A direction change needs a new map run. |
| `buildings/v1/edits/<id>.json` under the project | A final, full replacement after the map has resolved routine decisions. The existing `generate --edit` command reads one explicitly supplied edit. | `base_sha256` covers **exact bytes** of the exported original site. Whitespace matters. The original `id` must equal the edit and replacement IDs. |
| `buildings/v1/traits/<id>.json` under the project | Optional full replacement companion, passed using `--traits`. Preserve all fields and identify authored values. | Check the exported companion's own digest independently. Validate the replacement against the effective site and resolve conflicts before packaging. |

Use a fresh copy for the study. An edit contains exactly `id`, `base_sha256`, `reason` and `replacement`. Give the reason in plain text and supply the complete new building record. Studio's Save site and Save traits controls write full inputs. Wrap the saved site in the edit object before first import. The [district editor](README.md#review-a-district) can update an existing edit and its project digest. A change to a mirrored finish must agree in both files. If only the companion changes, omit the site edit. See the [working shop example](README.md#run-the-working-example-now).

For Radio Kaikan, start from the reviewed shopping building, preserve its position and check the entrance facing the station. A dedicated [landmark](BUILDINGS.md#author-one-landmark) can replace its generic assembly after exact fit validation. Tokyo Skytree already has kit artwork. A site binding still needs verified identity and fit. Never bind by nearest name, stretch a mesh or hide unrelated neighbors.

A later edit is applied to the final exported site, even when an earlier map direction exists. Keep the two base digests separate. The current builder does not send edits back to the map preview.

## Whole area

**Offline project review.** The maintainer can name one connected place. For a close match, follow the [place review](PLACE_REVIEW.md). The team derives the boundary, exclusions, proposed objects and reference views from available evidence and any specific directions. Collect complete buildings, spans, supporting structures and attached details across intersecting windows. Include read-only context out to the next unchanged connections and all nearby clearance volumes. A boundary selects candidates. The reviewed ID list controls substitution.

| Place | What to include | What stays independent |
| --- | --- | --- |
| Akihabara station exit | Radio Kaikan, the visible shopfronts, station entrances, overhead structure, signs, sidewalk and furniture | Through tracks and outside street connections unless the brief includes them |
| Shibuya crossing | Street approaches, zebra markings, islands, plazas, screens and the frontages seen from the chosen drive | Lane connectivity and access outside the agreed junction |
| Imperial Palace complex | One project with selected structures, gates, walls, landscape, water and explicit exclusions | Public roads and unrelated sites inside the selection. Unknown access stays unknown. |

### Project files

Use the [synthetic project](examples/project.json) as the first parser fixture. `EXPORT` is the immutable published input. `PROJECT` is one private authoring directory. `NEW_DIR` is a fresh derived output. Paths below are relative to those roots. Never place edits in a generated export.

```text
EXPORT/buildings/v1/{grid.json,catalog.json,sites/<id>.json,traits/<id>.json,evidence/<id>.json}
EXPORT/scenes/v1/sites/<id>.json                 normalized scene base supplied by the map owner
PROJECT/project.json
PROJECT/brief.md                                references, scope and review notes
PROJECT/buildings/v1/edits/<id>.json             optional full site replacement
PROJECT/buildings/v1/traits/<id>.json            optional synchronized companion
PROJECT/scenes/v1/edits/<id>.json                full scene replacement
NEW_DIR/build.json
NEW_DIR/buildings/<id>/{resolved.json,traits.json,near.glb,mid.glb,far.glb}
NEW_DIR/scenes/<id>/{resolved.json,objects/<child_id>/...}
```

The `jh.district_edit.v1` manifest is a separate index. Keep `jh.building.v1`, `jh.traits.v1` and `jh.scene.v1` closed. Require every top-level field shown below. Use the [identifier and JSON rules](../WORLD_GENERATOR_SPEC.md#files), UTF-8, lowercase SHA-256 hex of the exact named bytes and fixed paths derived from IDs. Reject duplicate keys, unexpected fields, path escapes, conflicting IDs and unlisted files in edit directories. Notes and references never become executable inputs.

| Field | Meaning and validation |
| --- | --- |
| `schema`, `id` | Literal `jh.district_edit.v1` and a persistent project ID. Retain it across retiling. |
| `grid`, `world_key`, `kit_revision` | Target assembly grid ID, the world variation key from the export and a positive integer kit revision. Pin the actual code revision, asset digests, transforms, vertical reference and input hashes in [build.json](../WORLD_GENERATOR_SPEC.md#files). |
| `boundary` | `outer_m` and `holes_m` in target grid east/north meters. Exterior counterclockwise, holes clockwise, no closing vertex. Reject self-intersections and touching holes. Keep complete members across the edge. |
| `buildings` | Map from stable ID to required `site_sha256` and `traits_sha256` of the exported pair. Optional `edit_sha256` and `replacement_traits_sha256` pin the respective project files. Absence of both means read-only context. |
| `scenes` | Map from stable ID to required `site_sha256`, `external_ports` (sorted unique port IDs) and optional `edit_sha256`. A scene edit uses the same four fields as a building edit, with a full replacement `jh.scene.v1`. Every referenced building must appear in `buildings`. |

Allow an empty collection on either side. Require at least one edit or replacement companion for an edited build. A whole scene owns its children once. Preserve stable child IDs for retained objects. Show additions and removals as an explicit diff. Replacing a child retires its old geometry, attached props and collision at all distances. Detached public objects survive. A building reference never duplicates the building mesh. If two active projects write the same ID or both claim an affected child, fail with both project IDs. Resolve overlaps with one agreed revision, independent of file order.

### Applying a project

1. Validate the original files, world key, ownership, kit revision and all edit digests **before** coordinate conversion. Resolve once in the native source frame. For file edits use `original_bytes`. The dictionary path in `Batch.run` uses canonical bytes and checks same-grid neighbors only.
2. Transform selected records, sockets, axes and reserves into a common project grid. The map owner supplies the pinned horizontal transform and a compatible vertical datum for each input grid. Reject missing transforms and unresolved elevation references. Retain source IDs and round once at the agreed precision. A scene resolves in one frame.
3. Diff base and replacement. Preserve every external port ID, network, level, position, heading, grade, width, crossfall, lane layout and permitted outside connection. If an exterior join needs moving, expand the project to include the adjoining runs and agree on new boundaries. Do not silently snap roads or railways.
4. Resolve transport and reserved openings, terrain, buildings, props and vegetation in [assembly order](../WORLD_GENERATOR_SPEC.md#output). Recheck neighbors, approaches, both sides of seams and all three levels of detail. A changed passage or physical surface requires route and clearance checks. Keep evidence separate from design choices.
5. Stage one complete revision in a fresh folder. Only switch the active project set after all affected windows pass and the designated reviewer accepts the change. Retain the previous pointer for rollback. A missing, split, renamed or changed base blocks that replacement. Show a three-way comparison of old base, new base and authored version. Require explicit rebase and new hashes. Keep the last accepted result visible through failure or interruption.

## Review builds

The [district compiler](../../../tools/world-builder/district.py) checks project membership and transforms before dispatch. Use a new directory for every review.

```sh
python3 tools/world-builder/world_builder.py district \
  --project PROJECT --export EXPORT --output NEW_DIR
```

The compiler uses `builder.py` and `batch.py` for buildings and [scene_builder.generate_scene](STRUCTURES.md) for scene contents. [Studio](README.md#review-a-district) accepts uploaded file contents and returns previews or downloads. It never accepts output paths. The map agent owns selection, preparation of source scenes, integration into the viewer and atomic activation. Marker data and fictional street study geometry are insufficient inputs for a real scene.

**Acceptance fixture.** In the parser test, stage the existing [shop](../examples/shop_front.site.json) and [companion](../examples/shop_front.traits.json) verbatim under their export names for `b_shop_demo`. Use the [invented base scene](examples/scenes/v1/sites/s_underpass.json), [scene edit](examples/scenes/v1/edits/s_underpass.json) and [building edit](examples/buildings/v1/edits/b_shop_demo.json). Supply an identity transform for `demo_grid` and the fixture's world key. The fixture pins the existing revision 2 for the building test. The demo stages a temporary copy targeting kit revision 3. A revision mismatch must fail in normal use. This is a synthetic unit test with supplied context. A live district requires a real grid index and pinned transforms.

The edited scene references the shop once and moves the west pier from station 10 to 8 m (east −12 m). The road still has 7 m of vertical clearance and all four ports stay fixed. Reject station 20 m, a changed outer port, a stale companion, a duplicate landmark, wrong grid, unknown child or interrupted transaction. Rebuilding unchanged inputs after reordering independent files must give the same results. Reverting the project must recover the base outputs.

### Source frames for offline review

Every project reads `EXPORT/buildings/v1/grid.json`, even for a scene-only selection. Each entry of `grids` holds a frame directly or under `grid`. Use axes `["east","north","up"]` and a resolved `elevation` reference. A single target grid uses identity. For another window the map owner must supply its frame and a rigid transform in `EXPORT/frames.json`. This optional sidecar belongs to the review export. The example is synthetic.

```json
{
  "target": "demo_grid",
  "datum": "synthetic datum",
  "transforms": {
    "east_grid": {"offset_m": [200, 0, 0], "yaw_deg": 90}
  }
}
```

Keys are source grid IDs. Apply the clockwise horizontal rotation first and then add the east, north and up offsets in meters. Both frames must use the stated vertical reference. Bake surveyed reprojection and any vertical datum conversion upstream. Missing, conflicting or unknown frames block assembly. The compiler pins the original file digests and transforms, checks the converted records at millimeter precision and retains the source IDs. Use the standalone `scene` command for a single self-contained scene without a project.

The offline builder stages one complete directory and refuses an existing destination. It performs a fresh assembly on each request. Building work can use 1–32 workers. Scene objects resolve in dependency order. For an interrupted or rejected build, keep the prior directory and its project together. The private brief and reference material stay outside the project download.
