# Desktop map production

[Roadmap](ROADMAP.md) · [Viewer](../../tools/world-store/README.md) · [Boundary rules](TILE_SEAMS.md) · [Queue](REVIEW_QUEUE.md) · [Qwen, Codex and MCP](REVIEW_WORKER.md) · [Landmarks and large sites](SPECIAL_SITES.md)

A run builds a fixed grid around a saved rectangle. Each cell is a draft that can be opened independently. The map builder needs no AI service. When requested, Qwen works on the outstanding choices after all cells have been collected. Progress survives closing the browser or stopping the command.

## Run a grid

From the repository root, set `JH_WORLD_STORE` to the private data folder outside Git, or pass `--store STORE` before `--run`. Open the [viewer](../../tools/world-store/README.md) first to save the center. The default center is the original Akihabara selection. To work elsewhere, use the saved key shown in **Layers** with `--center WINDOW_KEY`.

```sh
python3 tools/world-store/production.py --run akihabara_3x3 generate --side 3
python3 tools/world-store/production.py --run akihabara_3x3 status
python3 tools/world-store/production.py --run akihabara_3x3 resume
```

- Choose a lowercase ID starting with a letter, followed by letters, digits or underscores. The maximum length is 48. Supported sides are 1, 3 and 5 tiles. The central cell comes first, then its closest neighbors. Coordinates increase east and north. All cells share exactly the same boundary coordinates.
- The default reads local sources. Append `--online` to `generate` or `resume` for missing public map data. This allows the same [provider requests](../../tools/world-store/README.md#what-loads) as a new viewer selection. A temporary problem with an optional layer can leave a draft with a notice. Inspect the notices even on a finished grid. A missing street network gets a separate manual task.
- `--limit N` bounds new tile attempts. Each attempt checkpoints its state. After an interruption, `resume` reuses ready cells and prioritizes cells with fewer attempts. A failed cell leaves its neighbors available. Queue construction waits for the complete grid so a border object has one owner. A failed collection returns a nonzero exit status.
- Existing saved windows are reused. To replace a partial or old source selection, update the local catalog and the saved selection as needed, then choose a fresh run ID. A different grid, direction file or rules fingerprint also calls for a new run. The local tool retains earlier results and their audit history.

## Watch it work

Start `python3 tools/world-store/serve.py --open` and choose **Grid**. The panel polls local status every five seconds while open. The first bar counts completed windows. The second counts processed automatic tasks, including local rule proposals and abstentions. When a worker holds a lease the panel shows its type, task and tile. Area is an approximation in square kilometers using the latitude of each cell. The queue separates source diagnostics from routine choices and shows accepted and deferred decisions. **Buildings reviewed** counts sites with an applied decision. **Buildings changed** counts the subset whose values differ from the initial draft on the owning tile. Processing a question does not imply that a change was made. Hover or focus a cell for its counts. Open it to switch between the survey and generated surroundings in 2D or 3D. **Layers** shows the input and adjusted heights for repaired rail endpoints. Closing the panel stops polling. Opening a cell never dispatches a model request.

The grid is a map of saved drafts. Full buildings appear in neighboring previews for context. The [assembly](TILE_SEAMS.md) names one owner for each complete building and point prop and checks neighboring road, rail and terrain boundaries. Its shared vertices do not create turns or certify clearance. The game still uses its own test road. Stage 6 covers baking and runtime verification.

## Add Qwen to a run

Configure [OpenCode](REVIEW_WORKER.md#qwen-through-opencode) once. The following commands send questions to the selected model. Each waits for one answer before taking the next item. The same store allows a single OpenCode or direct API dispatcher across all runs. Another dispatcher exits before claiming anything. Continue using `resume` to take more tasks. By default, production checks the answers and applies routine choices to the draft at the end of each batch. Uncertain answers leave the existing value in place. A person can revoke a decision later.

```sh
python3 tools/world-store/production.py --run akihabara_3x3 budget --calls 256 --tokens 600000 --images 32
python3 tools/world-store/production.py --run akihabara_3x3 resume --qwen 20 --image
python3 tools/world-store/production.py --run next_grid generate --center WINDOW_KEY --side 3 --online --qwen 3
```

Limits are absolute per run, including previous usage. The first command is an example of increasing the initial limits for a longer queue. `--qwen N` authorizes up to N questions, from 1 to 1,000. `--image` separately permits eligible cached JPEGs. `--online` controls public map downloads independently. Use `--propose-only` for prompt calibration. A model failure stops inference with earlier answers intact. Unless calibration mode is active, production still attempts to finalize completed answers across this run, including earlier ones. Use `finalize` for a local pass without new requests. See [eligibility, leases and accounting](REVIEW_QUEUE.md).

## What goes to a worker

| Conflict | Handling |
| --- | --- |
| Floor count or total height | Compare two source choices against the other independently available dimension and the highest known occupied floor. When only one fits the provisional range of 2.6 to 5 m per floor, the local rule proposes it without an AI call. Automatic finalization can adjust floor counts and confirm a survey height. It preserves the original height if only an alternative value fits. Skip height differences up to 0.25 m. Keep ambiguous pairs for manual inspection. |
| Whole-building use | Offer the two source labels only with supporting upper-floor evidence. A ground-floor tenant alone cannot settle the dispute. Offer mixed use only for multiple observed categories or an explicitly mixed floor. Automatic approval requires at least two known floors, coverage of at least half the building and consistent evidence for the chosen label. |
| Facade | A ground-level business under an office preset can receive a shop stack or office suggestion. Supply frontage in meters, floor count, known uses and the current preset. The 8 m threshold is an art heuristic. |
| Photograph | A cached licensed image can supply a sign placement observation. This annotation belongs to the image. A nearby camera cannot identify the building by itself. |
| Geometry, street evidence, elevation order, access and boundary issues | Keep a manual task with the relevant owners and facts. A confirmed gap records a diagnosis. It leaves the geometry unchanged. |

Every question allows `unknown`. Unsupported dimensions stay out of automatic prompts. Source identity changes and explicit site direction block automatic building edits. The queue excludes open-ended model patches, imported names, source text and geometry from prompts.

## Inspect a result or override a decision

Open **Grid**, select a ready tile, then choose **World → Explore buildings → Changed buildings**. **Inspect building → Accepted decisions** shows the original and current values. **All reviewed** also includes sites where the source value was confirmed. These filters appear when the tile contains matching records. Every decision stays in the queue history. To finish an interrupted batch locally, run the following command.

```sh
python3 tools/world-store/production.py --run RUN finalize
```

The [automatic checks](REVIEW_QUEUE.md#eligible-choices) skip protected buildings. If a validation failure identifies individual sites, the compiler removes their new choices and retries the rest. Source diagnostics can remain open through this process. The queue does not attempt to resolve a bridge clearance, an ambiguous parcel or the design of a [major landmark](SPECIAL_SITES.md) by asking for a facade choice.

For a snapshot of outstanding building suggestions, open **Grid**, select a tile and choose **World → Explore buildings → Review proposals**. Use **Inspect building** to compare the current and proposed values, origin and facts. Reopen the cell for the latest answers. Each proposal appears on its owning tile. Inspect the task, the site in its saved window and independent supporting evidence. Substitute the exact ID, revision, answer and a specific reason from the review. These commands illustrate separate decisions.

```sh
python3 tools/world-store/production.py --run RUN tasks --status proposed --limit 10
python3 tools/world-store/production.py --run RUN tasks --manual --status pending
python3 tools/world-store/production.py --run RUN tasks --id TASK
python3 tools/world-store/production.py --run RUN approve --id TASK --revision REV --answer CHOICE --reason "Evidence checked"
python3 tools/world-store/production.py --run RUN apply
python3 tools/world-store/production.py --run RUN history --id TASK
python3 tools/world-store/production.py --run RUN revoke --id TASK --revision REV --reason "Source superseded"
python3 tools/world-store/production.py --run RUN apply
```

Use `reject` with the same arguments as `approve` to reject a proposal. Use `retry` with the same arguments as `revoke` for deferred, exhausted or rejected tasks. A human can record a diagnosis using `propose` on a pending manual task with the same arguments as `approve`. Never store private information in notes.

Apply reconstructs from pinned inputs. Only accepted, current, typed choices for use, style, height and floors can change the environment. Every cell containing the site is regenerated. Site validity, neighboring approaches, new issues, street objects and all grid seams are checked again. An unresolved failure leaves the previous published manifest available. Inspect the error, revoke the unsafe decision and apply again. Approved values and task references appear in the building inspector. The Studio building schema stays unchanged.

## Send a grid to Building Studio

After applying any approved changes, export the last published result to a fresh folder outside the repository. This takes neither leases nor model calls.

```sh
python3 tools/world-store/production.py --store STORE --run RUN export --output NEW_DIRECTORY
```

The export contains one file per unique resolved building in each of `buildings/v1/sites`, `traits` and `evidence`. The three share an ID and filename. The separate `grid.json` index records the owning window, per-window transform and credits, per-file digests and applied review references. Use its `world_key` when building. Unresolved outlines and unapproved suggestions stay out of the pairs. Keep the export private.

Import matching files from `sites` and `traits` together in Building Studio. With the kit installed, its Python 3.11+ CLI also discovers the companion automatically under this layout. Substitute a real ID and a new private output path. The example uses the default map world key.

```sh
python3 tools/world-builder/world_builder.py generate --record NEW_DIRECTORY/buildings/v1/sites/ID.json --world-key japan_horizon --output NEW_MODEL_DIRECTORY
```

Each grid has its own origin. Never overlay local site coordinates from two grids without transforming them. Generating a building individually does not check collision against a neighboring grid. This export contains authoring inputs. Runtime meshes and game packaging are separate work.

## Files and reproducibility

Keep the entire store private. `automation/runs/RUN/manifest.json` is the atomic progress record. The `objects` folder contains compressed JSON addressed by the SHA-256 digest of canonical uncompressed JSON. Sources, eligible thumbnail digests, approved environment overlays and the seam report are separate. The result index names the source keys, overlays, applied choices and seam digest. Queue state and timestamps do not enter the result digest. Updating the viewer photo cache cannot silently change an existing run. Missing or damaged objects stop replay. A new run can use newly cached imagery.

`automation/queue.sqlite3` holds revisions, proposals, decisions, charges and leases. The generation and inference lock files coordinate local processes. The existing saved windows remain independent. No model, storage path, API key, imported geometry or preview belongs in Git.

## Akihabara pilot

Nine neighboring selections covered approximately 2.24 km². The assembly counted 6,549 unique buildings and suppressed 213 duplicate claims. Across 12 boundaries, 131 street and 10 rail centerlines joined. Three estimated rail joins needed adjustment. The 72 outstanding observations include 17 height conflicts, 11 missing heights, nine unmatched rail endpoints, 27 width differences, five building disagreements and three incomplete terrain strips. Separate terrain gaps and missing street furniture coverage remain in the source notices. This is a coverage check on one district. It does not measure correctness across Japan.

Building Studio at `62d3956` accepted the full set of 6,762 site and trait pairs including boundary copies on macOS ARM64 with Python 3.14.11. All 21 represented styles generated near, mid and far meshes individually. All 6,420 supplied entrance points had a matching socket within 2 mm. The builder omitted the principal entrance for 342 rows without a front and simplified upper detail on 64 rows. The map stage retained 117 unresolved input rows outside this check. Separate GLB packaging checks covered 106 representative sites. These checks do not establish cross-grid fit or runtime performance.

After the sequential Qwen pass and local dimension checks, the pilot had 309 automatic tasks. Of these, 298 passed, including three photo annotations, and 11 retained the previous values. The 295 accepted building decisions covered 290 distinct sites. Comparing exported inputs showed 121 buildings with changes to the selected values. These comprised 101 facade presets, 17 floor counts and three whole-building uses. All 294 reviewed rows including boundary copies generated three GLB levels with the same builder. All 292 supplied entrances matched within 2 mm. A repeat local finalization produced the same assembly digest without additional inference. The 1,462 remaining source diagnostics are separate from the 309 automatic tasks. These counts describe processing and consistency. No independent accuracy estimate is available for the district.
