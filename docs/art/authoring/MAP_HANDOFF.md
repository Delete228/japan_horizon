# Map inputs, storage and district review

[Generator handoff](README.md) · [Authored projects](PROJECTS.md) · [Building Studio](../../../tools/world-builder/README.md) · [Spatial precision](../../../ARCHITECTURE.md#world)

A building index supports a building-only study. For street work supply the complete `jh.scene.v1` files, shared outside ports, measured elevations, reserves and prepared terrain openings in the [project layout](PROJECTS.md#project-files). See [source frames](PROJECTS.md#source-frames-for-offline-review) for adjacent windows and [arch obstacles](BUILDINGS.md#obstacle-handoff) before consuming a curved passage. Building Studio never infers a street or station entrance from a nearby building.

## Generated files

**Use the right checkout.** The combined `codex/world-viewer` checkout includes kit 3 and the [map authoring tools](../../world/AUTHORING.md). A designer with only Building Studio may use the `context` folder of a prepared project as the export. Leave the original context and map queue untouched.

Use `JH_WORLD_STORE` for the absolute private store path and `EXPORT` for the chosen export root. Keep both outside any source checkout. The map owner supplies those locations and the run ID privately. `RUN` below is the durable name of a collection, for example `akihabara_3x3`. There is no hard-coded store path in a building record.

| Relative to `JH_WORLD_STORE` | Purpose and owner |
| --- | --- |
| `automation/runs/<run>/manifest.json` | Map checkpoint. Read the current `result` digest and tile windows here. |
| `automation/runs/<run>/objects/<digest>.json.gz` | Immutable compressed source snapshots, environment results and seam reports. The key hashes canonical uncompressed JSON. Read through the producer. |
| `automation/queue.sqlite3`, `identities.sqlite3` | Local decisions, leases, budgets and stable source identities. The map producer owns both. Do not hand-edit or merge these files. |
| `environment/v1/direction.json` | Optional early profiles and site directions. A later [project edit](PROJECTS.md#single-building) has a different base. |
| `automation/exports/<run>_<result-prefix>/` | Recommended `EXPORT` location. The current CLI allows any **new** private directory. The folder name is a convenience. Compare the full digest in the index. |
| `authoring/<run>_<result-prefix>_kit3/<project_id>/` | Suggested private `PROJECT` folder. `init` accepts a fresh path. The context includes building evidence and optional scene inputs. |
| `automation/runs/<run>/studio/<result>/` | Pinned previews, progress and the active and previous revision pointers. |
| `automation/studio/` | Private content-addressed GLBs, PNGs and resolved records. Use `bundle` for an ordinary review directory. |

The following commands work in the **map checkout**. Set `RUN` and `JH_WORLD_STORE` first. Skip export when the required revision already exists. Use a new `EXPORT` for a fresh copy. The building agent only needs the files listed below.

```sh
python3 tools/world-store/production.py --store "$JH_WORLD_STORE" --run "$RUN" status
python3 tools/world-store/production.py --store "$JH_WORLD_STORE" --run "$RUN" export --output "$EXPORT"
```

In `EXPORT/buildings/v1/` read `grid.json` (`jh.grid_sites.v1`). Check `result` against the requested snapshot. Look up `entries[ID].window`, then `grids[window]`. Its `id` must equal the site's `grid`. The window key and the grid ID differ. Keep `world_key` from the index. The CLI default is `world_demo`.

- `sites/<id>.json` supplies geometry, orientation, height, occupancy, style, construction route and variation key. `traits/<id>.json` supplies the 85 settings. `evidence/<id>.json` records field sources. Match the ID in both the site and the companion to their filenames. Evidence is a field dictionary bound by filename and index digest. Each complete building exports once. An unresolved outline has no site file.
- Verify each file against `entries[id].hashes` for its directory. Check `catalog.json` against `catalog_sha256`. Compare the parsed catalog to [building_traits.json](../../../tools/world-store/building_traits.json). Their formatting may differ. Check each file against its own byte digest. Keep all source credits with the export.
- Read `entries[id].review` for applied decisions. This is the final building pair, including accepted corrections. To look up a name or compare entrances, use the map viewer and the corresponding source evidence. Geometry and tags alone do not guarantee identity.

From the **Building Studio checkout** use the selected `ID`, `WORLD_KEY` and a new `NEW_DIR` outside the repository. With this layout the CLI discovers the matching companion. Supply `--edit` and `--traits` explicitly for a study with replacement files.

```sh
python3 tools/world-builder/world_builder.py generate \
  --record "$EXPORT/buildings/v1/sites/$ID.json" \
  --world-key "$WORLD_KEY" --output "$NEW_DIR"
```

## Storage decision

Use text and stable IDs for editable intent. Retain the original geometry or an immutable reference to it. Tags alone cannot reproduce the footprint, frame, elevation, port locations or exact placement. Store an edit only for an object that changes. A full edited record must still match its immutable base. A build consumes the approved revision with no network or model dependency.

| Location | Keep here |
| --- | --- |
| Game Git repository | Contracts, agent instructions, code, cleared reusable art, synthetic examples and tests. |
| Proposed separate private Git repository for authoring | Reviewable, redistributable author-written recipes, design choices, project revision references and checksums. One project per folder. Prefer small text commits. Use reviewed branches and tag accepted versions. Exclude private site associations and any file containing imported geometry, including a replacement that copies an outline. |
| Private store and optional restricted Nextcloud backup | Actual district inputs, full private projects, real site mappings, evidence, licensed imagery, attribution, large binaries and immutable build snapshots. Keep local machine paths and credentials out of tracked files. Snapshot SQLite consistently before copying. Never synchronize a live queue between writers. |

Before moving a district, restore its referenced data and stable identity registry and verify digests. A Git revision alone cannot recreate missing evidence. The brief creates no remote, upload or synchronization job.

## Map team responsibilities

The [map production report](../../world/PRODUCTION.md#akihabara-district-preview-with-kit-3) records the actual pilot coverage. The transport inputs are provisional studies. Every map-based structural change must pass the neighborhood checks before activation. All filenames below are relative to `tools/world-store/`.

| Stage | Files and scope | Acceptance |
| --- | --- | --- |
| 5.5 · Repair the common cases | `building_records.py`, `environment_checks.py`, `carriageways.py`, `rail_profile.py`, `roadgraph.py`, `tile_seams.py` | Prioritize usable routes, overhead clearance, intersections, overlaps and visible seams. Track corrected, estimated and unresolved counts separately. |
| 5.6 · Ask fewer visual questions | `review_tasks.py`, `review_queue.py`, `review_worker.py`, `automatic.py` | Reuse exact evidence and approved rules. Send one bounded question at a time through Qwen. Report unique calls, cache hits, abstentions and reversals. |
| 5.7 · Select and author places | `production.py`, `authoring.py`, `map_scenes.py`, `studio_scenes.py` and `district_gate.py` | Export complete sites and a connected scene with stable child IDs, shared transforms, reserves, credits and outside connections. Apply [projects](PROJECTS.md) after the automatic pass. |
| 5.8 · Inspect actual meshes | `atlas.js`, `world_panel.js`, `batch_panel.js`, `environment.js`, `scene.js` and the local server | Compare source, automatic draft and authored result from the same camera. Display the resolved kit meshes and materials. Replace proxies once. Surface missing assets and stale edits. Keep a working previous view on failure. |

### Routine defaults and exceptions

- **Shape.** Work on the whole footprint before partitioning. Prefer a rotated rectangle aligned to the main frontage. Replace decorative curves with short straight runs. If the rectangle would cross a road, close a passage, swallow a useful court or overlap a neighbor, try a small orthogonal polygon or separate parts. Retain the least complex valid candidate. Keep the detailed base for nominated sites. Compare area, frontage, entry and clearances before accepting. Preserve holes with opposite winding. Reject self-intersections that cannot be repaired unambiguously.
- **Height and use.** Keep credible measured dimensions. For inconsistent ordinary floor counts, round usable height divided by preset story height to the nearest positive integer, ties upward. Check kit limits, required door height and known occupied levels. Preserve original facts and flag inferred values. Missing entrances, uncertain use and small floor differences can remain low priority. They must never create public access or invalidate a protected volume.
- **Tile edges.** Include context beyond the window. Never clip a building into two walls. Assign one complete owner by the anchor under the existing half-open west/south rule with deterministic ties. Neighboring windows reference it. The builder's local 250 m cell index serves a different purpose. Check four-way corners, negative coordinates, conflicting copies and stable IDs after retiling. Solve transport continuously, then share boundary coordinates, tangents, levels, widths and materials.
- **Transport.** Reconcile repeated sections by source ID and position along the way. Check explicit lanes, directional counts and multiple cross sections before inferring width. Bridge, tunnel and layer tags may resolve order without measuring clearance. Recover short supported gaps along the same continuous level. Keep jumps, unsupported endpoints, datum changes and tunnel transitions unresolved. Preserve measured anchors. Recheck both sides of every join.
- **Decision reuse.** Check trusted local rules first. Cache by task type, normalized alternatives, feature class, coarse locality, evidence digest, schema, prompt, model and rule revisions. Keep site-specific evidence bound to the correct object and revision. Never transfer one building's visual answer to another. Reuse across objects only through a separately validated rule with explicit eligibility, exceptions, held-out checks and a reversible version. Conflicts invalidate the rule for the affected class. Recheck each proposed application locally.
- **Visual questions.** Use a licensed crop with the target marked, coarse context such as an urban shopping district, known measurements and closed choices plus `unknown`. Ask for observable pavement, lane boundaries or visible stories. Distinguish likely asphalt from observed asphalt. Location alone cannot prove a surface. Never infer metric heights or access rights from a single photo. Keep Qwen serial and outside the build loop. Author choices always win within their verified scope.

For each map acceptance run compare the same pinned 3 × 3 grid before and after, including previously unresolved inner rings, conflicting heights and tile-edge copies. Repeat with a different ordering, verify the combined digest and check that replay makes zero new inference calls. Game baking and nationwide rollout remain separate stages.
