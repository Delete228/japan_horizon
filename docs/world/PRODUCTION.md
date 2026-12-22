# Desktop map production

[Roadmap](ROADMAP.md) · [Viewer](../../tools/world-store/README.md) · [Boundary rules](TILE_SEAMS.md) · [Queue](REVIEW_QUEUE.md) · [Qwen, Codex and MCP](REVIEW_WORKER.md) · [Landmarks and large sites](SPECIAL_SITES.md)

A run builds a fixed grid around a saved rectangle. Each cell is a draft that can be opened independently. The map builder needs no AI service. When requested, Qwen works on the outstanding choices after all cells have been collected. Progress survives closing the browser or stopping the command.

## Start in the viewer

Launch the [local viewer](../../tools/world-store/README.md) with Python 3.11 or later for Studio. Save the central rectangle with **Select area** or use a previously saved center. For Qwen, [configure OpenCode](REVIEW_WORKER.md#qwen-through-opencode) in the viewer environment or private store first.

1. Choose **Generate** or **Grid → Generate a new grid**. Select the saved center, choose 1 × 1, 3 × 3 or 5 × 5 and give the run a fresh lowercase ID. The Akihabara example uses `akihabara_5x5` for 25 cells.
2. Review the controls below. The button reads **Start with Qwen** when model requests are enabled. **Start generation** uses only local rules and reusable decisions for review.
3. Follow the active run in **Grid**. The worker collects the cells, checks shared boundaries, prepares the review queue, applies supported choices and optionally compiles Studio models. A ready tile can appear before review or compilation has finished.
4. To play a published Studio result, select its run and choose [**Bake for game**](BAKING.md). This separately replaces the local game map. The selected run can differ from the grid currently generating.

| Control | Effect |
| --- | --- |
| Fetch online data | Allows missing public source requests and enables the Qwen controls. Clear this to work from the local cache. A viewer started with `--offline` cannot start or resume an online job. |
| New photos | Up to 100 additional eligible thumbnail attempts during preparation. Zero still permits existing cached thumbnails in a Qwen run. |
| Qwen calls | 0–1,000 requests in sequence through OpenCode. A positive limit permits verified thumbnails with the questions. The queue also checks a budget of 6,000,000 tokens and 300 image attachments. Limits apply to the entire run across resumes. The worker stops when no eligible question remains. |
| Build Studio models | Compiles the checked result with the kit in this checkout. Leave this enabled for game baking. |
| Studio workers | 1–8 local CPU workers for independent model builds. The default is four. |

**Pause and recovery.** Closing the tab or stopping the viewer leaves its detached worker running. Reopen **Grid** against the same store to follow it. **Pause** takes effect at a checkpoint after the current tile, answer or processing phase. A model request already sent can still consume its reservation. The final Studio phase runs to completion. Use **Resume** for the most recent paused, failed or interrupted viewer job. Fix missing coverage or OpenCode configuration first. After an abrupt exit, an outstanding model lease may take up to five minutes to expire. Starting a different run replaces the viewer's Resume option. The earlier checkpoints remain available through the command line.

The worker retries isolated invalid replies and stops after three consecutive failed requests. Charged attempts remain in the budget. A run can finish with pending questions when the budget runs out. Check the automatic and manual counts separately. Source warnings and deferred answers remain visible.

## Run a grid from the command line

From the repository root, set `JH_WORLD_STORE` to the private data folder outside Git, or pass `--store STORE` before `--run`. Open the [viewer](../../tools/world-store/README.md) first to save the center. The default center is the original Akihabara selection. To work elsewhere, use the saved key shown in **Layers** with `--center WINDOW_KEY`.

```sh
python3 tools/world-store/production.py --run akihabara_3x3 generate --side 3
python3 tools/world-store/production.py --run akihabara_3x3 status
python3 tools/world-store/production.py --run akihabara_3x3 resume
```

- Choose a lowercase ID starting with a letter, followed by letters, digits or underscores. The maximum length is 48. Supported sides are 1, 3 and 5 tiles. The central cell comes first, then its closest neighbors. Coordinates increase east and north. All cells share exactly the same boundary coordinates.
- The command line defaults to local sources. Append `--online` to `generate` or `resume` for missing public map data. This allows the same [provider requests](../../tools/world-store/README.md#what-loads) as a new viewer selection. A temporary problem with an optional layer can leave a draft with a notice. Inspect the notices even on a finished grid. A missing street network gets a separate manual task.
- `--limit N` bounds new tile attempts. Each attempt checkpoints its state. After an interruption, `resume` reuses ready cells and prioritizes cells with fewer attempts. A failed cell leaves its neighbors available. Queue construction waits for the complete grid so a border object has one owner. A failed collection returns a nonzero exit status.
- Existing saved windows are reused. To replace a partial or old source selection, update the local catalog and the saved selection as needed, then choose a fresh run ID. A different grid, direction file or rules fingerprint also calls for a new run. The local tool retains earlier results and their audit history.

## Rebuild the same sources

```sh
python3 tools/world-store/production.py --run district_v2 reprocess --from-run district
python3 tools/world-store/production.py --run district_v2 status
```

A derived run requires a new ID. The parent must be published. The child pins the parent result and the exact source digest per window. Collection uses these objects even when saved selections or approved choices have since changed. Keep parent objects until all children finish collection. A partial run resumes using the same child ID. The child rebuilds direction, surrounding geometry, transport estimates and routine decisions. Existing results remain readable. A changed direction or compiler fingerprint needs another new run. The source layer must be complete enough to support the current transport schema.

A first pass checks the individual road cuts. The second pass compares compact records for verified boundary edges with the same source ID and chainage. It shares eligible road sections and regenerates affected environments before review. The run records repairs per window, including duplicated context. Queue counts refer to deduplicated questions. A pending diagnostic is separate from the automatic workload.

- Use `--online --photos N` with N from 1 to 100 on the initial collection to fetch eligible road previews. On a partial run include `--online` again to permit the outstanding requests. Offline completion pins only the existing cache. The limit counts unique download attempts. A fetch failure leaves a notice in the command output. Reading those images in a model requires the separate `--qwen N --image` switches.
- Reprocessing automatically settles eligible local rules and reused answers. Pass `--propose-only` to defer the checks. An original `generate` without a worker or Studio keeps its explicit `finalize` step.
- For a single desktop command append `--studio CHECKOUT --jobs 4` to `generate`, `resume` or `reprocess` with Python 3.11 or later. Use a trusted Studio checkout. Add `--focus SITE_ID` for the initial block. Studio runs after a complete result and settles eligible local choices first unless `--propose-only` is set. Reuse [the separate preview command](AUTHORING.md) to retry compilation or add projects later.

## Watch it work

Start `python3 tools/world-store/serve.py --open` and choose **Grid**. The panel polls local status every five seconds while open. The first bar counts completed windows. The second counts processed automatic tasks, including local rule proposals and abstentions. When a worker holds a lease the panel shows its type, task and tile. Area is an approximation in square kilometers using the latitude of each cell. The queue separates source diagnostics from routine choices and shows accepted and deferred decisions. **Buildings reviewed** counts sites with an applied decision. **Buildings changed** counts the subset whose values differ from the initial draft on the owning tile. Processing a question does not imply that a change was made. Hover or focus a cell for its counts. Open it to switch between the survey and generated surroundings in 2D or 3D. **Layers** shows the input and adjusted heights for repaired rail endpoints. Closing the panel stops polling. Opening a cell never dispatches a model request.

The Studio bar tracks compiled owners and cache hits. After publication it also shows the number of provisional scenes and how many have a neighborhood warning. An interrupted job leaves the last checkpoint visible. Open the tile again after publication. The grid is a map of saved drafts. Full buildings appear in neighboring previews for context. The [assembly](TILE_SEAMS.md) names one owner for each complete building and point prop and checks neighboring road, rail and terrain boundaries. Its shared vertices do not create turns or certify clearance. The [desktop bake](BAKING.md) prepares the game copy separately from these previews.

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

After a [kit 3 preview](AUTHORING.md), the same export includes the base scene records under `scenes/v1/sites` and `scenes/v1/grid.json` (`jh.grid_scenes.v1`). The index pins the result, builder fingerprint, per-scene digest, owner, source IDs, window coverage, observed and estimated sample counts, exterior ports and provisional warnings. The building grid index retains the frame and source credits even for a scene-only project. Use the bounded project’s `context` export with its matching `frames.json` for multi-window structural review. The active author overlay stays separate.

Import matching files from `sites` and `traits` together in Building Studio. With the kit installed, its Python 3.11+ CLI also discovers the companion automatically under this layout. Substitute a real ID and a new private output path. The example uses the default map world key.

```sh
python3 tools/world-builder/world_builder.py generate --record NEW_DIRECTORY/buildings/v1/sites/ID.json --world-key japan_horizon --output NEW_MODEL_DIRECTORY
```

Each grid has its own origin. Never overlay local site coordinates from two grids without transforming them. Generating a building individually does not check collision against a neighboring grid. This export contains authoring inputs. The game reads the [baked map](BAKING.md) independently of this authoring export.

## Files and reproducibility

Keep the entire store private. `automation/runs/RUN/manifest.json` is the atomic progress record. The `objects` folder contains compressed JSON addressed by the SHA-256 digest of canonical uncompressed JSON. Sources, eligible thumbnail digests, approved environment overlays and the seam report are separate. The result index names the source keys, overlays, applied choices and seam digest. Queue state and timestamps do not enter the result digest. Updating the viewer photo cache cannot silently change an existing run. Missing or damaged objects stop replay. A new run can use newly cached imagery.

`automation/queue.sqlite3` holds revisions, proposals, decisions, charges and leases. The generation and inference lock files coordinate local processes. The viewer records its latest job and pause request in `automation/generation.json` and `automation/generation.pause`. The worker lock distinguishes an interrupted process from one still running. The existing saved windows remain independent. No model, storage path, API key, imported geometry or preview belongs in Git.

## Akihabara pilot

Nine neighboring selections covered approximately 2.24 km². The assembly counted 6,549 unique buildings and suppressed 213 duplicate claims. Across 12 boundaries, 131 street and 10 rail centerlines joined. Three estimated rail joins needed adjustment. The 72 outstanding observations include 17 height conflicts, 11 missing heights, nine unmatched rail endpoints, 27 width differences, five building disagreements and three incomplete terrain strips. Separate terrain gaps and missing street furniture coverage remain in the source notices. This is a coverage check on one district. It does not measure correctness across Japan.

Building Studio at `62d3956` accepted the full set of 6,762 site and trait pairs including boundary copies on macOS ARM64 with Python 3.14.11. All 21 represented styles generated near, mid and far meshes individually. All 6,420 supplied entrance points had a matching socket within 2 mm. The builder omitted the principal entrance for 342 rows without a front and simplified upper detail on 64 rows. The map stage retained 117 unresolved input rows outside this check. Separate GLB packaging checks covered 106 representative sites. These checks do not establish cross-grid fit or runtime performance.

After the sequential Qwen pass and local dimension checks, the pilot had 309 automatic tasks. Of these, 298 passed, including three photo annotations, and 11 retained the previous values. The 295 accepted building decisions covered 290 distinct sites. Comparing exported inputs showed 121 buildings with changes to the selected values. These comprised 101 facade presets, 17 floor counts and three whole-building uses. All 294 reviewed rows including boundary copies generated three GLB levels with the same builder. All 292 supplied entrances matched within 2 mm. A repeat local finalization produced the same assembly digest without additional inference. The 1,462 remaining source diagnostics are separate from the 309 automatic tasks. These counts describe processing and consistency. No independent accuracy estimate is available for the district.

## Akihabara replay with repairs and Studio

This second pilot reused the same nine pinned source windows on macOS ARM64. Separate control and review runs preserved the original assembly. Count visible context per window separately from unique owners.

| Measure | Original | Revised |
| --- | ---: | ---: |
| Buildings with one export owner | 6,549 | 6,629 |
| Suppressed duplicate claims | 213 | 217 |
| Unresolved input rows across nine windows | 117 | 4 |
| Street width versus lane warnings | 160 | 63 |
| Street profiles with missing elevation | 156 | 153 |
| Streets with unknown surface | 274 | 274 |
| Unresolved crossing order | 111 | 34 |
| Width differences at shared boundaries | 27 | 0 |
| Resolved / conflicting endpoint heights | 3 / 17 | 5 / 15 |
| Assembly observations | 72 | 45 |
| Source diagnostics | 1,462 | 1,217 |

- The compiler retained 39 courtyard records and estimated 71 implausible story counts. It chose rectangles for 3,141 rows and simpler outlines for 727. Some restored PLATEAU buildings replaced duplicate OSM outlines. Existing geographic IDs were never transferred to unrelated sites. Four unresolved rows represent three IDs with no usable copy. Alternative site claims still disagree in seven cases.
- The road pass recovered 21 profile samples. Structure tags established relative order for 77 crossings. The remaining boundary checks include 15 height conflicts, 11 missing heights, nine unmatched endpoints, seven building disagreements and three terrain observations. Grouping can turn multiple observations into one question.
- Local rules addressed 278 of 363 automatic questions. OpenCode ran 85 Qwen calls in sequence, with 64 image attachments and 100,454 reported tokens. The worker abstained 28 times. Six surface answers described asphalt and one described paving. Every lane-count question remained uncertain. Geotags alone did not identify the surveyed street. These observations left all 274 unknown road surfaces in the source diagnostics.
- The final validation accepted 331 decisions and deferred 32. It reviewed 291 buildings and changed 122. The other 1,217 diagnostics included 828 lower-priority entries. They remain visible without entering the model queue. The outcome measures internal consistency, with no independent survey of accuracy.
- A separate offline replay of the same sources, with the decision history and identical worker profile, reproduced the same result digest and counts with zero calls. The replay used 55 verified answers, 28 prior abstentions, two rechecked use conflicts and 278 local rules. Changing evidence may require fresh decisions.
- Building Studio kit revision 2 produced all three distances for 6,629 owners. The last correction changed a single shop input. Its preview reused 6,628 existing models. The map tool checked the file digests for each exported site, appearance companion and evidence record. The pilot also prepared private project contexts for a single shop and 32 candidate buildings near the station. These studies have no active authored replacements.

## Akihabara district preview with kit 3

The same nine-window result was compiled on macOS ARM64 using Python 3.14.11 and the district kit merged at `86ac6fa`. No source or model requests were needed. Rebuilding with two CPU workers and then one reproduced the same Studio digest. The second pass reused 6,629 building models. The private export retained the original site, companion and evidence hashes.

| Local check | Result |
| --- | --- |
| Building owners | 6,629 at all three distances |
| Covered input pieces | 80 rail and 17 road pieces, including 6 confirmed window joins |
| Rail continuations | 33 shared nodes joined before constructing the deck |
| Kit outputs | 51 groups with 43 rail, 15 road and 46 bridge children, 312 structural GLBs |
| Supports and street reserves | 99 proposed piers and 7 lower roads in 5 groups |
| Neighborhood screen | 44 groups flagged, 7 without a detected conflict |

The 44 flags count **groups**, not errors. There were 22 pairs of intersecting deck volumes. Sixteen of these pairs meet at the same node but have different layer or line metadata. The other pair checks identified four track obstructions and two reserve conflicts. In addition, 26 groups had a building conflict. A group can appear in several categories. Screening stops at the first failure per pair or set of adjacent buildings. Ninety rail chains with estimates only stayed in the reconstruction layer. Seventeen missing terminal road samples stayed open.

The map owner prepared private studies of a single shop, 32 station frontages with four nearby structures, one rail crossing group and a road bridge. A temporary copy accepted a slab-to-girder edit, packaged all three levels and exposed the replacement beside the original. The working map retained its generated version. A separate synthetic test rejected a pier inside a road reserve, verified a legal pier move and restored the prior revision. These tests measure consistency of the desktop preview. They leave unresolved station envelopes, turnouts, real vertical datum corrections and gameplay checks open.
