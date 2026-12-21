# Road and rail network

[World roadmap](ROADMAP.md#network) · [Source projects](WORLD_SOURCES.md) · [Terrain](ISLAND.md) · [Scene contract](../art/WORLD_GENERATOR_SPEC.md#scene)

Stage 9 turns a local survey into directed movements, fitted profiles, trimmed strips and shared junction triangles. Use the result to find route gaps **before** building collision. The [playable district](BAKING.md) still uses the previous bake. Stage 10 will test wheel contact, bridge structure and continuity.

For stages 9.12–9.19, follow the [repair guide](NETWORK_REPAIR.md). It preserves these original results and produces a separately named network with a replayable decision log.

## Run locally

Use Python 3.11+ and a trusted checkout with Building Studio. Set `JH_WORLD_STORE` to a private directory outside the repository. The [seven examples](../../tools/world-store/network_examples.py) run without a store. All commands start at the repository root.

```sh
python3 tools/world-store/network_examples.py
python3 tools/world-store/network.py pilots
python3 tools/world-store/network.py build akihabara_5x5 --project akihabara_sources
python3 tools/world-store/network.py build akihabara_5x5_graph --project akihabara_sources --graph-only
python3 tools/world-store/network.py verify akihabara_5x5
python3 tools/world-store/network_bench.py akihabara_5x5 akihabara_5x5_graph --density 0.5
python3 tools/world-store/serve.py --offline
```

- The first time, prepare the [three saved selections and grid](WORLD_SOURCES.md#build-a-project) and the [island revision](ISLAND.md). The pilot command uses the three original window IDs in `pilot_sources`. A different project can supply one window or many with repeated `--window ID`. The default uses the whole project. Keep each batch local, within 0.45° longitude and 0.36° latitude. Never group distant pilots into one local frame.
- `--graph-only` skips the terrain, model, fit, crossing and Studio stages. Use a different run name for this result. The estimator requires matching projects, revisions, windows, restrictions and graph counts.
- The compiler uses existing surveys only. A pinned turn survey must match its checksum. A missing survey can be supplemented from the local turn cache. This becomes part of the new input digest. Refresh missing turn data in the source viewer before rebuilding. An absent survey and a survey with zero restrictions have different meanings.
- Open **Network** in the world viewer or use [the inspector](http://127.0.0.1:18796/network). Select a full run. Toggle **Measured heights** and **Fitted network**, inspect the station plot and use **Oblique** for a 3× vertical exaggeration. Road lines are blue and rail lines green. Dashed lines indicate tunnels. **Junction geometry** displays directed strips at their initial widths and draws the actual patch triangles in amber. Use the arrows for missing turns, clearance checks, support gaps and profile warnings. The inspector draws a diagnostic projection and never dispatches work.
- Set up [OpenCode](REVIEW_WORKER.md#qwen-through-opencode) before adding `--qwen 8` to a full build. This caps **new** requests across the command, including all three pilots. The default is zero. Reuse does not consume the budget. The existing per-store inference lock prevents another review worker from sending concurrent questions.

## Inspect or edit

```sh
python3 tools/world-store/network.py status NAME
python3 tools/world-store/network.py export NAME --output NEW_PRIVATE_FILE
python3 tools/world-store/network.py export NAME --scene --output NEW_PRIVATE_SCENE
python3 tools/world-store/network.py route NAME START_EDGE END_EDGE
python3 tools/world-store/network.py route NAME START_EDGE END_EDGE --compiled
python3 tools/world-store/network.py build revised --project PROJECT --edit PRIVATE_EDITS
```

Use the same selection options as the original build. The route command returns an edge path or null. Compare the logical graph with the emitted directed transitions. A route can still have a clearance or grade warning. Scene export requires a validated Studio record and can contain partial coverage. Use the full result alongside it for missing movements and unresolved crossings.

The private `network/v1/runs/NAME.json` pointer names two checksummed objects under `network/v1/objects`. Each object is canonical JSON in a gzip container. A successful build replaces only the named pointer after both objects have been written. Use a new run name to retain an earlier pointer. Timings and review usage live outside the result digest.

| Record | Fields to inspect |
| --- | --- |
| `jh.network_inputs.v1` | Project revision, terrain digest, local frame, boxes, reconciled owners, observation snapshots, turn provenance, missing and disputed relations |
| `jh.network.v1` | Input digest, edits, nodes, edges, logical movements, withheld turns, evidence, questions, decisions, checks, junctions and audit. Graph-only runs stop after topology. |
| Edge | `owner` identifies the source object. `a` and `b` follow source order. `path` and `observed` keep input plan vertices and height hints. `s_m`, `samples` and `basis` share one station index. |
| Junction | `runs` reference directed strips and ports. Each `patch` owns its surface, triangle indices, turn references and lane evidence. `scene` contains the Studio export. |
| Audit | `expected` counts permitted movements, `compiled` counts emitted movements and `missing` lists undelivered triples. A newly granted or explicitly forbidden movement fails compilation. |

Use stage 7 edits for shared horizontal geometry and source attributes. Use a private `jh.network_edit.v1` file for local alignment schedules and explicit closures. Substitute the full **input** digest and actual IDs from the export. Remove unused keys. The following values are illustrative.

```json
{
  "schema": "jh.network_edit.v1",
  "input": "INPUT_DIGEST",
  "edges": {
    "EDGE_ID": {
      "anchors": [[12.0, 8.4], [32.0, 8.6]],
      "sections": [[0.0, 7.0, 0.0], [28.0, 7.4, 0.015]]
    }
  },
  "closed": [["NODE_ID", "INCOMING_EDGE_ID", "OUTGOING_EDGE_ID"]]
}
```

Distances increase in horizontal meters from `a`. Anchors give station and elevation in meters. Sections give station, total width in meters and dimensionless crossfall, positive up on the right looking toward `b`. The sample format is `[east_m, north_m, elevation_m, width_m, crossfall]`. Null elevation means unknown. Local east and north use the stage 7 frame. Source elevations retain the survey vertical reference. Confirm compatibility before combining additional sources. A stale digest, unknown ID or attempted new movement fails the edit. The full fit checks the station bounds. An authored anchor can supersede an observation and retains a conflict diagnostic. The input stays available.

For an editable synthetic case, run `network_examples.py --case tee --output NEW_DIR`. Change `tee.inputs.json` and rerun with `--case tee --input NEW_DIR/tee.inputs.json --output OTHER_NEW_DIR`. The expected connectivity is independently defined in the example. A change that creates a shortcut fails.

## Solving rules

1. **Topology.** Reconcile repeated ways under one world owner. Split on shared node identities within a network. Quarantine conflicting positions. A plan crossing alone grants no turn. Keep road and rail graphs disjoint. Track genuine, restricted, unresolved and outside ends. Preserve full approaches. Withhold turns outside surveyed coverage. Count lengths only inside the union of window boxes. Selecting a different set of surveys can change the available evidence.
2. **Movement.** A turn is `[node, incoming_edge, outgoing_edge]`. Preserve one-way direction, vehicle access and [turn restrictions](CONNECTIVITY.md). Unknown access is a pilot assumption. Explicitly restricted, conditional, unverified and direction-ambiguous edges cannot supply routable turns. Conflicting rule variants withhold affected movements. Via-way restrictions conservatively block entry pending more history. Test directed reachability using the last arrival end of each edge.
3. **Profiles.** Fit cubic Hermite segments, limiting relaxation of unsupported plan vertices to 0.6 m. Sample at most 3 m apart along the input chords. Align tangents on two-arm continuations. Blend elevation, grade, width and signed crossfall at ports. Label stations observed, authored, inferred, terrain or unknown. Observations are [screened PLATEAU road and airborne railway samples](PROFILES.md), with uncertainty. Reconcile competing values and flag incompatible ones. Never treat the terrain below a deck as a deck measurement. Use pilot grade limits of 12% on roads and 4.5% on railways. Preserve conflicting survey evidence and report the violation.
4. **Separation.** Estimate swept vertical envelopes with crossfall, rail bed, deck and tunnel lining. Test nominal 4.5 m road and 5 m rail openings. Check terrain and water at intervals up to 5 m. Bed depth, portals and abutments remain provisional. Test bounded changes of up to 4 m only on inferred bridge or tunnel interiors. Preserve measured and authored stations and end chords. Reject a new conflict, a worse clearance or an excessive grade. Choose the smallest successful total displacement and record its changed stations. Candidate support locations screen transport, ground and water. Keep them outside the Studio pier list until the structure and lot checks. Static rail groups describe potential shared carriers.
5. **Junctions.** Trim all incident approaches at a node together. Fit left-hand traffic strips with a common edge on Studio's millimeter grid. Keep a shared narrow road flagged even if two directional strips are needed. Retry a folded strip with bounded simplification up to 0.35 m while retaining observed and authored stations. Split long tracks on shared ports. Triangulate a single junction surface and attach lane movements using directional tags or labeled estimates. Invalid strips, overlapping mouths and incompatible lane tags can remove turns. Never fill the gap with a new link.
6. **Replay.** `verify` reads the pinned input, edit and answers, rebuilds with the same terrain and Studio library and compares the canonical result digest. It needs no model, online surveys or current project pointer.

Qwen receives only a road class, a coarse setting and two local observation counts. Apply class priors and unanimous evidence from at least three distinct local owners before grouping unanswered roads. The allowed answers are `paved`, `unpaved` and `unknown`. Keep each decision in `network/v1/answers` keyed by prompt and facts. A malformed reply stops additional calls for that run. Only the first two answers can supply a provisional surface. This worker cannot alter elevations, open routes or approve structures.

## Pilot results

On macOS with Apple M4 and Python 3.14, all seven invented scenes validated in Studio. The through street, T-junction, split, merge, roundabout, elevated ramp and declared rail crossing retained 19 direct movements. Of 94 ordered edge pairs, the expected 44 were reachable and 50 stayed unreachable in both graphs. Moving the selection boundary with the evidence held fixed preserved each scene and audit. The rail fixture supplies an explicit crossing declaration. It does not test discovering crossing node tags in a national import.

Each real scene passed the Studio input validator. A three-edge path in each crossed two junctions through the compiled route command. The inspector was checked in Chromium in fitted, measured, junction and issue modes. All four full results and the grid graph replayed with identical digests offline. The pilot snapshots remain private.

| Selection | Road km | Rail km | Emitted / expected turns | Blocked turns | Clearance conflicts / unresolved checks | Observed stations |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Akihabara | 9.013 | 8.726 | 343 / 359 | 6 | 19 / 4 | 3,910 |
| Edobashi | 17.222 | 3.379 | 550 / 556 | 3 | 34 / 25 | 3,081 |
| Hachioji | 4.042 | 0 | 202 / 218 | 0 | 0 / 0 | 0 |
| Akihabara 5 × 5 | 224.559 | 83.141 | 10,291 / 10,385 | 58 | 263 / 113 | 28,240 |

The single Akihabara area overlaps the grid. Lengths count tracks and mapped carriageways separately. Station and diagnostic totals include extended approaches. Hachioji's empty measured view is intentional. Its 2,406 profile stations use terrain or inference. The grid uses two supplemental turn surveys, excludes 260 outside movements and retains 22 unresolved turn relations. None of the 58 explicitly blocked transitions leaked into the output. This check cannot establish that every real-world restriction is known.

**Grid review before repair.** Of the expected turns, 99.1% compiled. The baseline has 94 missing movements. The [repair pass](NETWORK_REPAIR.md#pilot-results) recovers 38 of them. The grid has 3,017 junction patches and 7,423 strips. Thirteen accepted profile changes cleared 15 checks. Of the remaining clearance conflicts, 115 involve roads and railways, 91 involve railways, 40 involve terrain and 17 involve two roads. Some checks can refer to the same physical structure. There are also 215 support gaps and 976 candidate sites. Before driving, review the Manseibashi route, clear the selected support and approach conflicts and test the **actual wheel surface**. Passing Studio validation alone does not indicate a playable area.

**Model cost.** With empty decision caches the three small selections needed 1, 2 and 3 calls respectively. The large grid added one more. The seven requests took 12.36 s and reported 2,434 tokens together. Five replies were unknown. Two provisional paved decisions covered 14 Edobashi edges and 206 grid edges. Repeating all four runs required zero new calls. This measures a grouped surface task only. Do not use its rate for image analysis or complex junction review.

## Stage 9.11 estimate

```sh
python3 tools/world-store/network_bench.py akihabara_5x5 akihabara_5x5_graph \
  --density 0.5 --qwen-calls 100 --qwen-seconds-per-call 1.766
```

Three serial runs on the same Apple M4 and local 6.235786 km² input took **34.02, 33.81 and 33.44 s**. The corresponding graph-only runs took **2.96, 3.01 and 3.08 s**. The output was identical across repeats. Fitting junction geometry and validating the scene took 18.43–18.51 s per full run. The graph-only total includes reading source owners and writing or verifying compressed objects. It includes a graph computation phase of about 0.76 s.

The local Tokyo estimate multiplies the grid time by the area ratio. The lower scenario halves graph, profile, crossing and junction work per km² while retaining setup, local I/O and remaining overhead per km². These are sensitivity scenarios. Neither predicts actual district density. Areas come from [Tokyo Metropolitan Government statistics](https://www.toukei.metro.tokyo.lg.jp/kurasi/2026/ku26-23.htm).

| Area | Half the variable work | Same workload per km² as the grid |
| --- | ---: | ---: |
| Tokyo's 23 wards, 627.51 km² | 33–34 min | 56–58 min |
| Tokyo Metropolis including islands, 2,199.94 km² | 1 h 54 min–1 h 58 min | 3 h 16 min–3 h 21 min |

The projections assume prepared local source projects and serial batches. They exclude source acquisition and reconciliation, national indexing, batch seam checks, retries, manual corrections, Studio mesh generation, game baking and installation. At the observed mean, 100 **additional** short serial model requests would take about 177 s. A new area can reuse decisions. Its number of distinct questions is unknown. The first full Tokyo run has no measured end-to-end duration. Only the pilot and Akihabara source projects were available. A city run was not started.

**Japan, logical graph only.** The [MLIT road table, section 2](https://www.mlit.go.jp/road/toukei_chousa/road_db/pdf/2025/1-1.pdf) lists 1,221,850 km of general roads as of March 31, 2023. Multiply the observed graph-only cost by 1,221,850 / 224.559. This gives **4.48–4.66 hours including local I/O**, of which about **1.15 hours** is the graph computation. No Qwen calls are needed at this step. This is an order-of-magnitude proxy. The inventory excludes expressways and counts differently from mapped service roads and individual carriageways. The sample also includes rail work. Urban track density, rural roads, national restrictions and cross-region merges have different costs.

For a first country import, budget **5–9 engineering days** as a planning allowance for one developer. Allow 2–3 days for streaming the [Geofabrik Japan PBF](https://download.geofabrik.de/asia/japan/) and indexing node, way and relation references, 2–4 for stable regional ownership, turn history and safe resumable joins, and 1–2 for representative regional benchmarks and connectivity checks. The PBF was about 2.4 GB at review. Measure import and storage on a mixed urban and rural sample before scheduling a national pass. No nationwide download, reconstruction, collision, approval or publication is included here.

## Verification and provenance

Use `python3 -B -m unittest discover -s tools/world-store -p 'test_network*.py'` and the full [repository checks](../../README.md#checking-changes). Set `JH_STUDIO_ROOT` to the trusted checkout and `JH_TEST_LOOPBACK=1` to include the store's optional integration tests. Retain the survey credits and the input hash with any local export. Transport sources include © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). See [profile evidence](PROFILES.md), [terrain evidence](ISLAND.md) and the [source register](RESEARCH.md) for PLATEAU, Tokyo point clouds, GSI, coverage and redistribution checks. Keep derived networks, model settings and downloaded data outside Git.
