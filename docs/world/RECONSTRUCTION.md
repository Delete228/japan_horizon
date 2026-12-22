# Transport reconstruction and the manual queue

[World roadmap](ROADMAP.md#network) · [Original scene](NETWORK.md) · [Repair baseline](NETWORK_REPAIR.md) · [Open the inspector](http://127.0.0.1:18796/network#akihabara_5x5_deep)

The factory can run on a server with Qwen alone. It stores every validated change locally. Unfinished jobs wait in a separate Codex queue until the maintainer explicitly requests a review. The server has no Codex worker loop, API client or key. The game has no dependency on this service.

For a published `*_play` area, use the [driving review](GAMEPLAY.md) first. Its `pending` command filters work by impact and validated changes. The historical queue below still describes the parent revision.

## Operator workflow

Use Python 3.11+ with the matching checkout, Studio kit and private `JH_WORLD_STORE`. Start with the four [repaired parent runs](NETWORK_REPAIR.md#run-and-inspect). Run commands from the repository root. Replace `pilots` with one parent name to operate on one area.

```sh
python3 tools/world-store/reconstruct.py prepare pilots
python3 tools/world-store/reconstruct.py work pilots --calls 1400 --attempts 3
python3 tools/world-store/reconstruct.py status pilots
python3 tools/world-store/reconstruct.py publish pilots
python3 tools/world-store/network.py verify akihabara_5x5_deep
python3 tools/world-store/reconstruct.py report pilots
```

- **Prepare** groups nearby problems into one work order. Include at most six cases within 30 m of the seed or within 75 m if they share a carrier with the group. Avoid a chain of adjacent cases extending across a city. Keep all observations and local case IDs. Repeating this command never resets progress.
- **Work** seeds missing tasks and uses one serial OpenCode worker with the existing local model selection. `--calls` limits live generations across the invocation, including retries, evidence requests and handoff summaries. `--attempts` limits the dialogue per operation. Use `--max-jobs 1` or `--task JOB_ID` for a pilot. `--images` includes a local diagram with the initial question. The worker can request extra diagrams on demand. Use the same command after interruption. A budget stop or unavailable provider leaves the task for Qwen.
- **Publish** replays the ordered journal and validates the whole network. It writes a separate `*_deep` pointer. A concurrent edit or changed parent prevents a stale publication. A checkpoint can contain unresolved jobs. The original, `*_fixed` and `*_deep` snapshots are separate. The inspector's publication time excludes earlier model work.
- **Verify** regenerates a published revision from the frozen parent and validated numerical edits. It needs neither OpenCode nor the queue database. A mismatch blocks verification. **Report** gives JSON lines for the queue counts, proposal types, remaining observations, rejections, model calls, tokens, inference time and pending publication.
- **Inspect** the [network viewer](http://127.0.0.1:18796/network). Expand **Reconstruction queue** and select **Codex pending** or **Active**. **Locate** centers the map. Read the attempts in reverse order. **View repairs here** and **View reconstruction here** switch snapshots without changing the camera. The open panel refreshes every five seconds. Viewing never starts or claims work.

## What a worker can change

Each edit is a `jh.world_patch.v1` record with an ordered sequence number, the task and case, actor, numeric operation, short rationale and validated result. Only the dispatcher assigns the sequence and actor. Local case indices are scoped to a single job. Use the case's current constraints for units and valid dimensions. Do not reuse array indices after another edit without inspecting the remaining observations.

| Operation | Fields | Guard |
| --- | --- | --- |
| `cuts` | `cuts_m` in approach order | One length per arm. Rebuild both ends. Retain every prior road strip, legal pair, neighboring patch and protected grade crossing. |
| `slab` | `thickness_m` to 0.001 m | Only an assumed slab with no fixed bearings. Minimum 0.45 m for rail and 0.35 m for road. Preserve deck heights and 0.02 m opening margin. |
| `ramp` | positive `shift_m`, `reach_m` | Move a connected inferred rail profile with cubic transitions. Shared terminal chords keep their grade. Stop at measured samples, branches, changes of structure and free ends. Limit cumulative displacement to 4 m. Check other crossings, caps, posts and Studio tracks. |
| `supports` | `gap`, `posts` rows of station and signed lateral offset in meters, or station and two portal offsets | Increasing stations, positive to the right. Preserve dry foundations, clear roads and bridge envelopes, and fill the entire selected gap. |
| `bed` | `depth_m` | Estimate only below known water over a tunnel, from 2 to 8 m. Preserve the required opening plus 1 m of cover. |
| `terrain` | `radius_m`, `power` | Infer a small dry void from at least three surrounding dry directions, radius 4–16 m, exponent 1–3. Reject more than 2 m of variation. Validate the adverse terrain bound with a 0.25 m margin. |

These dimensions are game assumptions. The solver marks reconstruction as estimated. It preserves the source survey. A proposed post reserves space for the next stage. It does not certify a bridge or wheel contact. A plausible explanation alone cannot close a case. Missing survey evidence, arbitrary realignment, changes of access, moving a surveyed height, replacing a junction topology and merging decks across a branch require a separate reviewed change to the producer or its inputs.

A job may be **partly improved**. Each accepted patch persists even if another case in the same area fails. `submit_batch` is available for coupled edits that must all succeed. It stages up to twelve operations in order on a private copy, with valid intermediate geometry. One rejection leaves the entire batch unpublished. Global validation compares the compiled lane connections and Studio scene with the original movement graph, measured profiles, support gaps and clearance identities.

## Qwen and evidence

The automatic worker uses a restricted JSON dialogue through OpenCode. It presents a local task, constraints, surrounding context and a field layout. The model can request observations, return its own numerical parameters or decline. A rejected edit provides feedback for the next attempt. The host dispatches only the scoped observation and validation functions shared with the MCP service. Generic repository, shell and web tools are disabled. A final handoff suggestion is untrusted text. It can describe a larger redesign even if no safe operation is currently available.

The evidence tools use per-case aliases such as `e0` and `n0`. Coordinates are local distances in meters. Use `item` to select an observation. `get_area`, `get_object`, `get_neighbors`, `get_source_evidence` and `get_elevation_profile` return data. `get_map_image` shows a north-up plan. `get_cross_section` accepts `image: true`. `get_3d_view` offers an oblique view or a schematic 1.5 m approach with `street: true`. The approach may face against traffic. These views are projections of the solved inputs and proposals.

MCP source-photo access is off by default. If permitted for the selected client, start it with `--photos`. `get_street_photos` and `get_aerial_image` check licensed local thumbnails from the pinned snapshots. A nearby camera is only a lead. The pilot has no verified aerial coverage. No downloads occur. Keep source, photo and queue records private and follow the [source rules](RESEARCH.md).

Validated parameters are cached by model, prompt, case type and constraints. Matching dry fill and bed patterns can inherit a unanimous numerical template after two independent edge sets and two request contexts. A failed cache hit falls back to live work. Every reuse goes through the same checks. Imported geodata, task journals, model settings, source credits, images and credentials stay outside version control.

## Manual Codex handoff

Qwen failures retain the job, original revision, local cases, observations, attempts, tool names, rejected proposals and reasons. A complete job moves to `solved`. A job with anything left moves to `codex`. A manual reviewer who still lacks evidence can mark it `blocked`. These states survive a restart.

```sh
python3 tools/world-store/reconstruct.py queue akihabara_5x5_fixed
python3 tools/world-store/reconstruct.py queue akihabara_5x5_fixed --task JOB_ID
python3 tools/world-store/reconstruct.py mcp akihabara_5x5_fixed --owner reviewer_1
```

The last command starts one MCP stdio session. It reads newline-delimited JSON-RPC and writes responses to stdout. It does not require a model on the machine holding the data. A local client may start that same command through an existing SSH connection to a trusted host with the checkout and private store configured. Use a non-interactive connection with no pseudo-terminal. No public listener, exposed database or server-side Codex login is required. Store authority stays on the worker host. A separate native Qwen client can use `--lane qwen` with its own owner name. That session only sees the Qwen lane. The automatic OpenCode command already handles its own dialogue and requires no second service.

### Instructions for the next Codex session

Only start manual processing when the maintainer asks. The lead selects the parent run and inspects priority and scope. Use one MCP process and a unique owner name per subagent. Give each agent one task ID. Share the same store on the server through the command transport. Never copy or edit the live SQLite database.

1. Call `list_codex` and `claim_task` with the assigned ID. A busy task is unavailable. An idle process holds no assignment. Each lease lasts 900 s. `get_task` and scoped calls refresh it. Disconnecting releases the lease. A crash returns expired work to its previous lane on the next queue operation.
2. Inspect `get_task` and `get_constraints` for each open case. Treat the recorded model rationale as a suggestion. Check independent source data, profiles, position at each crossing and related approaches. Keep the neighboring levels and all forbidden connections separate.
3. Call `validate_patch` and `preview_patch`. For example, the arguments for a possible bed estimate are `{"case":0,"patch":{"op":"bed","depth_m":3.125}}`. Only use the value if locally justified. For an ordered set use `validate_batch` with `changes` containing case, patch and reason for each operation.
4. Use `submit_patch` with a short reason, or `submit_batch`. The writer checks the parent and the latest accepted journal. A conflicting concurrent change requires a fresh local inspection. Do not bypass failed validation. Do not edit a saved result.
5. Call `finish_task` with the outcome. The program derives solved or blocked from the remaining observations. Give a precise blocker if the case needs a new source, a larger operational scope or a new generator capability. Use `release_task` to leave it for another reviewer without marking an outcome.
6. After joining subagents, the lead runs `publish`, `network.py verify NAME_deep`, checks the viewer and reports the counts. To revisit an unclaimed case after a capability change, the operator can requeue one task explicitly.

```sh
python3 tools/world-store/reconstruct.py requeue edobashi_fixed JOB_ID --lane qwen
python3 tools/world-store/reconstruct.py work edobashi_fixed --task JOB_ID --calls 20
```

### Persistence

Under `$JH_WORLD_STORE/network/v1/`, `dispatch/queue.sqlite3` holds tasks, hashed lease capabilities and append-only events. `dispatch/experience/` holds validated proposal templates. Back up the private store as a unit with the queue idle. Each generation binds to one original digest. A changed parent starts a new queue and stale claims cannot write to it. `runs/NAME.json` and `objects/` hold the published snapshots and accepted edits. The terminal, web inspector and public repository never need a lease token.

## Pilot results

All four published reconstructions replayed offline from their repaired parents. The area runs overlap. Treat queue counts as work orders per revision. A work order can include several cases and each case can include several observations.

| Area | Observations before → after | Jobs closed / total | Codex pending | Accepted edits | Qwen calls | Inference |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Akihabara | 64 → 55 | 3 / 18 | 15 | 9 | 43 | 112.8 s |
| Edobashi | 83 → 70 | 3 / 33 | 30 | 10 | 70 | 163.5 s |
| Hachioji | 0 → 0 | 0 / 0 | 0 | 0 | 0 | 0 s |
| [Akihabara 5 × 5](http://127.0.0.1:18796/network#akihabara_5x5_deep) | 485 → 396 | 14 / 147 | 133 | 57 | 284 | 665.8 s |

The grid started with [685 observations](NETWORK_REPAIR.md#pilot-results) before the first repair pass. This pass removed 89 of the remaining 485 observations (18.4%). Of these, 55 relied on estimated water depths and five on dry terrain estimates. The other changes restored three movements, filled 16 support gaps, changed seven slab estimates and corrected three connected rail profiles. The worker reused 23 validated proposals. Twenty-two pending jobs retained partial improvements.

| Grid issue | Before | After | Pending jobs classified by primary issue |
| --- | ---: | ---: | ---: |
| Missing movements | 56 | 53 | 12 |
| Insufficient clearance | 178 | 168 | 58 |
| Missing evidence | 110 | 50 | 20 |
| Support gaps | 141 | 125 | 43 |

The compiler now builds **10,332 / 10,385** expected movements (99.49%). All 58 explicit blocks remain closed. Ten junctions still lack every expected movement. There are 318 open case groups. Another 220 profile warnings and 22 unresolved turn relations remain outside the four counters. Hachioji has seven profile warnings even with an empty work queue.

Four grid tasks were shortlisted for connected rail profiles. Three remained eligible when the worker checked the latest geometry. Qwen proposed three adjustments and all passed. The fourth needs further evidence or a joint redesign. One adjustment moved six connected segments through five joins by up to 0.534 m with a 50 m reach. Across all three adjustments the recomputed openings were 4.550, 5.331 and 5.330 m against local minima of 4.5, 5.3 and 5.3 m. One model explanation gave an incorrect clearance. Use the compiled measurements. These profiles remain estimates. No road collision or driving test is implied.

**Timing.** On macOS with an Apple M4 and Python 3.14.11, the grid took 727.57 s for the initial serial worker and 17.21 s for the follow-up pass. Publishing took 54.55 s and offline replay took 54.99 s. This adds up to about 14 min 14 s with prepared inputs, excluding tuning and pauses. Across the four runs the worker made 397 calls with 423,729 reported tokens and 942.14 s of inference. It left 178 pending jobs and no active leases. No automatic Codex processing ran.

The [earlier area estimates](NETWORK_REPAIR.md#time-and-scope) exclude this pass. Matching the grid's inference density over 627.51 km² would add roughly 18.6 hours of serial inference alone. This is a sensitivity calculation. Neighborhood mix, repeated cases and complex interchanges can substantially change the rate. Measure new districts before scheduling a regional run.

The private pilot report is `$JH_WORLD_STORE/network/v1/reports/stage9_reconstruction.json`. For current results use `reconstruct.py report pilots`. Prioritize connected routes and repeated failure patterns when the maintainer requests manual review.
