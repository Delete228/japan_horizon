# World synthesis roadmap

[Game milestones](../../PLAN.md) · [World architecture](../../ARCHITECTURE.md#world) · [Source catalog](RESEARCH.md) · [Pilot checklist](#pilot)

**Next up is [route acceptance](#drive).** Review the [B600 replay results](DRIVING.md#pilot-results) before placing buildings. The Manseibashi route passed on Thor. Inspect the remaining departures, collisions and start placements by junction. Keep the [network review](GAMEPLAY.md#pilot-results) and the driving results separate.

## How the parts fit together

| Part | Responsibility |
| --- | --- |
| Geographic database | Keep original maps, elevation grids, surveys and permitted photos with their dates, coordinate systems, coverage, checksums and terms of use. |
| World factory | Select an area, reconcile evidence, schedule independent CPU jobs, ask Qwen about exceptions, validate edits and publish a revision of the world sources. |
| World sources | Store the editable, consistent description of the world at 1:1 scale. Keep stable IDs, geometry, relationships, evidence, estimates, approved decisions and authored changes. |
| World synthesis | Compile a pinned revision and shared asset library offline. Resolve layout, build surfaces and collision, validate the result and then divide it into game chunks. A rebuild needs no model calls. |
| Game | Install selected regions and routes. Stream nearby data, use the same driving geometry at every graphics setting and keep the practice track available. |

The [concept](../../CONCEPT.md) sets Honshu as the geographic goal. Build a coarse island first. Expand playable coverage through connected Tokyo districts. Use other parts of Japan to test whether the same methods transfer.

**Source policy.** Base the workflow on open data. Choose the best compatible survey for each layer and location. Check date, datum and accuracy alongside grid spacing. Use [the source catalog and permissions](RESEARCH.md) for acquisition, automated analysis, transfer to a model and distribution. Keep paid datasets and Google imagery out of the production workflow. Confirm any leads from external visual checks against permitted evidence.

## Delivery checklist

A check on stages 1–6 records a **working pilot**. Keep release checks open until measured. For stages 7–15, check a stage after its acceptance test passes. At each handoff, record the area, revision, checks, unresolved issues and next task. Map stages are independent of game version numbers.

- [x] **1–6.** [Source research through the local driving pilot](#pilot).
- [x] **7.** [World sources and area selection](#sources)
- [x] **8.** [Honshu terrain, water and land cover](#terrain)
- [x] **9.** [Road and rail network](#network) · [9.30–9.38 pilot results](#gameplay)
- [ ] **10.** [Continuous driving surfaces and structures](#drive)
- [ ] **11.** [Districts, lots and building shapes](#districts)
- [ ] **12.** [Factory automation and Qwen review](#factory)
- [ ] **13.** [Street character and authored places](#streets)
- [ ] **14.** [Reproducible synthesis and regional packages](#synthesis)
- [ ] **15.** [Streaming, device tests and expansion](#expansion)

Bring forward parts of stage 12 as repeated questions appear in the [existing queue](REVIEW_QUEUE.md). Use small test packages throughout. Large production runs come after the driving checks.

<a id="sources"></a>
## 7. World sources and area selection

- [x] **7.1.** Specify a revision manifest, one synthetic example and a coverage report for the three [pilot selections](CONNECTIVITY.md). Distinguish missing coverage, an empty survey, blocked use and conflicting evidence. For each field, distinguish observations, estimates, generated values and unknowns. Track author approval separately.
- [x] **7.2.** Extend the existing identity registry with persistent IDs and mappings for splits and merges. Preserve horizontal and vertical references, high-precision global positions, local metric frames and exact boundary transforms.
- [x] **7.3.** Accept a polygon or route. Extend the working area until it contains whole features, junctions and reliable approach anchors. Start with a 100–300 m margin and grow it as needed. [Survey windows](TILE_SEAMS.md), object ownership and game chunks have independent boundaries.
- [x] **7.4.** Version dependencies, shared boundaries, approved edits and locks. Rebuild affected neighbors. Report a stale or ambiguous edit before changing its target. Follow the [private storage rules](../art/authoring/MAP_HANDOFF.md#storage-decision).

**Checked on the pilot.** The [offline report](WORLD_SOURCES.md#pilot-results) covers all seven layers. The three saved windows and the Akihabara 5 × 5 each replayed from pinned inputs. Identification conflicts and missing heights remain visible.

| First comparison | Baseline from the saved street graph | What to verify |
| --- | --- | --- |
| Akihabara | 172 of 189 nodes have sampled road heights | Match the river, bridge, rail and roads across neighboring windows. |
| Edobashi | 50 crossings without connections, three with unresolved order | Keep separate levels disconnected even where the order needs review. |
| Hachioji | 0 of 64 nodes have sampled road heights | Display the ground model and the missing road evidence independently. Label inferred profiles. |

**Verified.** Overlapping selections resolve the same ID to one owner. Reversing input order preserves the revision. A shared point edit on a two-window test rebuilt 9 of 1,337 objects, matched a clean rebuild and preserved a locked neighbor. [Reproduce the checks and review limitations](WORLD_SOURCES.md#acceptance-tests-and-limits).

<a id="terrain"></a>
## 8. Honshu terrain, water and land cover

- [x] **8.1.** Index GSI ground grids. Start with a 10 m base and prefer compatible 5 m, 1 m or finer local surveys where available. Preserve voids and resolution boundaries. Test one coastal and one mountainous sample before processing the island.
- [x] **8.2.** Stream a terrain preview in the browser. Support WASD flight, mouse look, speed control, jumping to a place, selecting an area and inspecting elevation, source, resolution and gaps.
- [x] **8.3–8.4.** Align land and sea, then solve lakes, rivers and canals with their own water levels, banks and downstream profiles. Preserve islands, embankments and space below bridges.
- [x] **8.5–8.6.** Map broadleaf and conifer forests, evergreen and deciduous groups, bamboo, grass, rice paddies, other fields and built land. Fall back to broader classes or unknown where needed. Place individual trees after roads and lots are reserved.
- [x] **8.7.** Store cuts, fills, banks, portals and foundation adjustments as reversible local changes to the base terrain.

**Pass when** the viewer can fly from Tokyo Bay to the mountains without visible cracks at resolution changes. Inspect the same river, shoreline and missing-data sample at two scales. Turning off local adjustments restores the original ground.

**Checked on the pilot.** The [stage 8 report](ISLAND.md#pilot-checks) covers the browser flight from Tokyo Bay past Fuji, two-scale shoreline and river checks, the raw DEM void and the reversible cut. The full island has a coarse overview. Review fine coverage per site, water estimates and survey compatibility before using the terrain for a road deck.

<a id="network"></a>
## 9. Road and rail network

- [x] **9.1.** Specify editable alignments and junctions that compile into the existing [`jh.scene.v1` contract](../art/WORLD_GENERATOR_SPEC.md#scene). Include small examples of a through street, a T-junction, a split, a merge, a roundabout, a ramp above a road and a rail crossing.
- [x] **9.2–9.3.** Reconcile overlapping surveys. Keep directed lanes, access and explicit movements in the road graph. Keep rail connectivity separate. Classify ends as genuine, restricted, outside coverage or unresolved.
- [x] **9.4–9.6.** Fit curves in plan. Use horizontal distance in meters for elevation, width, lane transitions and crossfall. Preserve measured anchors. Join position, tangent, grade and cross section at shared ports. Bound changes in grade and curvature.
- [x] **9.7.** Solve each junction with all approaches. Trim approach strips at shared edges. A same-level junction owns one continuous surface. Lane movements define paths across it and add no asphalt. Only explicit links connect levels.
- [x] **9.8–9.10.** Solve static [railways](RAILWAYS.md), roads, water crossings, bridge undersides, tunnels and support clearances together. Compare candidate repairs against the evidence and all affected routes. Save the selected reconstruction and uncertainty.
- [x] **9.11.** [Estimate the workload](NETWORK.md#stage-911-estimate) on matching full and graph-only batches. Separate Tokyo geometry, serial model calls, Japan graph time and engineering effort. Leave the national import for a separate decision.
- [x] **9.12.** Group missing movements by junction, crossings by carrier pair and support gaps by deck. Keep every individual observation and expose its local evidence.
- [x] **9.13.** Recheck the swept road and rail footprints, fit eligible inferred heights, retry short approach strips and search for complete support layouts.
- [x] **9.14.** Generate bounded alternatives for the same legal movements and structures. Check neighboring intersections, observed samples and existing supports.
- [x] **9.15.** Let one serial Qwen worker rank valid lane and support options. Cap requests, admit an unknown answer and keep geographic identifiers local.
- [x] **9.16.** Audit the compiled scene, roll back regressions, keep the original run intact and replay each repair offline.
- [x] **9.17.** Cache exact decisions. Transfer only unanimous preferences from separate sites, cells and prompt contexts. Revalidate each use.
- [x] **9.18.** Regenerate all three pilots and the Akihabara grid. Compare cases at the same camera position and report the remaining issues separately.
- [x] **9.19.** [Estimate processing time](NETWORK_REPAIR.md#time-and-scope) including local repair. Record serial inference separately and retain the national import allowance.
- [x] **9.20.** Combine related observations into bounded work orders on a pinned revision.
- [x] **9.21.** Expose scoped measurements, previews and submissions through [MCP](RECONSTRUCTION.md#manual-codex-handoff). Keep source files and the game isolated.
- [x] **9.22.** Provide plan, oblique, approach and section diagrams, local evidence and explicit missing-image results.
- [x] **9.23.** Define the first numeric World Patch operations and support atomic batches. Preserve measured anchors and the legal graph.
- [x] **9.24.** Run Qwen serially. Let it ask for evidence, propose numbers, see the rejected constraint and retry.
- [x] **9.25.** Validate protected routes, terminal grades, clearance, neighboring approaches, support envelopes and the Studio scene. Reject stale or partial batches.
- [x] **9.26.** Revalidate saved proposals and unanimous templates. Retain failed attempts with their reason.
- [x] **9.27.** Leave unfinished work in a durable Codex queue. Require a manual claim. Support independent subagents with separate leases.
- [x] **9.28.** Follow the live queue and compare a published result with its repaired parent in the network viewer.
- [x] **9.29.** [Measure all four areas](RECONSTRUCTION.md#pilot-results), inspect the residual cases and verify offline reproduction.

**Simplification rule.** Approximate lane counts, curves and the layout of an interchange when evidence is weak. A simpler junction is acceptable if it preserves required routes, access, separation and clearances. Compare the allowed entrance-to-exit pairs before and after. If a shortcut would join independent roads, keep them separate and flag the gap. Qwen can rank alternatives and propose numerical edits within the local constraints.

**Acceptance for 9.1–9.29.** Every expected movement in the examples is reachable, forbidden pairs stay unreachable and changing the selection boundary leaves the solved junction intact. Inspect measured and reconstructed profiles separately in all three pilot areas.

**Baseline through 9.29.** The [original solver](NETWORK.md#pilot-results) passed the seven examples and all 94 ordered edge pairs. The [repair pass](NETWORK_REPAIR.md) regenerated and replayed four local areas. In the [Akihabara grid](http://127.0.0.1:18796/network#akihabara_5x5_fixed), 10,329 of 10,385 expected movements compiled. Of 685 observations, 485 remained in 371 groups before [agent reconstruction](RECONSTRUCTION.md#pilot-results). After reconstruction, 10,332 movements compiled and 396 observations remained across 133 pending jobs.

<a id="gameplay"></a>
### 9.30–9.38. Decide what matters to the driver

Keep Tokyo recognizable at 1:1 scale. Prioritize connected routes, smooth driving, distinct levels and familiar landmarks. Keep the survey intact. Save local adjustments in a separate, replayable layer of game geometry.

- [x] **9.30. Classify every observation before scheduling a repair.** Apply deterministic rules first. Tag the cause, affected objects, road or rail level, route and collision impact, visibility, evidence quality and any measured deviation with its units. Keep unknown values explicit. Group repeated causes and send only ambiguous cases to Qwen with compact tags, local context and the relevant game rules.
- [x] **9.31. Fit whole approaches.** Let the solver adjust connected profiles and terrain together. Blend position, slope and curvature into unchanged neighbors. Prefer moving decorative railways over disturbing a good driving surface. Protect authored connections.
- [x] **9.32. Resolve routine conflicts automatically.** Smooth width changes, preserve real lane transitions, relocate supports, adjust road edges and reshape local terrain. Recheck every affected crossing and approach.
- [x] **9.33. Simplify interchanges.** Allow different curves, lane counts and ramp layouts. Preserve required entrances, exits, directions, forbidden movements and separation between levels.
- [x] **9.34. Extend MCP to whole sites.** Give Qwen the surrounding approaches, boundaries and constraints. Let it propose coordinated changes. The solver computes the smooth geometry and validates the complete proposal before saving it.
- [x] **9.35. Let Qwen inspect and retry.** Compare before and after views, sections and measured failures. Retrieve [permitted reference images](RESEARCH.md) when they can change a decision. Run one request at a time and revalidate reused solutions.
- [x] **9.36. Audit decisions in the viewer.** Filter by impact, tags and action. Show the evidence, rule version and reason for each decision. Sample accepted deviations, test against known failures and reopen decisions when geometry, evidence or rules change.
- [x] **9.37. Reassess the full backlog.** Replay all four pilots from the pinned baseline in a separate revision. Classify first, then run automatic repairs and Qwen. Preserve prior history. Reserve the manual Codex queue for exceptional sites and unresolved blockers. Processing that queue requires a separate maintainer request.
- [x] **9.38. Estimate Tokyo coverage.** Test several dozen districts including stacked stations, major interchanges, waterfront and hills. Measure remaining blockers per 100 road km, Qwen calls, elapsed time and manual workload. Forecast the 23 wards and Tama separately before scheduling a citywide run.

**Decision rules for 9.30.** Keep impact and action separate from queue state. A mixed job retains every observation and the highest unresolved risk.

| Impact | Example | Action |
| --- | --- | --- |
| Driving blocker | A required turn is missing, a support obstructs a lane or water crosses a dry deck | Repair and recheck. Block route approval until the check passes. |
| Visual defect | A decorative rail support floats clear of all traffic | Schedule a visual fix by visibility and importance. |
| Acceptable deviation | Riverbed depth is unknown under a dry bridge and no playable surface, tunnel or foundation depends on it | Record the reason and skip repair. |
| Uncertain | Missing depth could affect a tunnel below the river | Ask Qwen for a recommendation. Keep possible driving blockers open until the relevant checks pass. |

**Acceptance.** Account for all 396 Akihabara observations in 133 pending jobs by original kind (`turn`, `conflict`, `unresolved`, `support`). Track the 220 profile warnings and 22 unresolved turn relations separately. Count verified repairs, accepted deviations, deferred visuals and unresolved cases independently. Never count a waiver as a repair. Require repeatable decisions from saved inputs, no missed blockers in regression cases and no lost routes. Stage 10 verifies wheel contact on the Manseibashi drive.

**Planning targets.** For jobs that require repairs, aim for 85–95% resolved by algorithms, 5–15% with Qwen and under 0.1% requiring Codex. Track the final resolver once per job and report open jobs separately. Validate these estimates on new districts.

**Verified on the pilot.** The [driving review](GAMEPLAY.md#pilot-results) classified all 396 observations. Of 121 blockers and 14 uncertain observations, 107 blockers and all 14 uncertain observations were resolved. Eleven openings and three turns still need work in nine jobs. Keep 146 visual observations and 115 accepted deviations separate. All four pilot networks and [36 additional Tokyo windows](REGION_SAMPLE.md#driving-review) reproduced offline with no lost movements or new forbidden turns. The automation targets remain open. Hold citywide production until the station and interchange backlog is smaller.

<a id="drive"></a>
## 10. Continuous driving surfaces and structures

- [x] **10.1.** Generate the physical surface and visible road from the same solved sections and junction triangles. Give each piece of pavement one owner at its level. Track the current supporting surface and valid neighbors while allowing the driver to leave the road.
- [x] **10.2.** Build bridge bodies, viaducts, portals, embankments, retaining walls and openings around the carrier. Preserve the ground and lower road under a bridge. Reject water above a dry deck and supports inside the driving envelope.
- [x] **10.3.** Fit markings to that surface. Trace curbs, sidewalks, barriers and deliberate medians along actual boundaries. Keep entrances, crossings and lane transitions clear.
- [x] **10.4.** Replay the same inputs over joins at several speeds. Log support ID, contact height, grade change and body motion around each seam. Compare a continuous control road with the same road split at a chunk edge. Set numeric tolerances from these runs.
- [x] **10.5.** [Bake the reviewed pilot without buildings](DRIVING.md). Replay directed movements on all four pilots, report boundary exclusions separately and test the 5 × 5 in the Android client. Keep the previous detailed pilot available for comparison.

**Pilot status.** The tools are implemented. The B600 completed 347 m through 18 changes of supporting surface in the desktop simulations. The same route passed on AYN Thor. A subsequent offline seam correction removed one height step each in Akihabara and Edobashi. Of 10,250 interior movements in Akihabara 5 × 5, 135 still need investigation at 108 junctions. An automated driving failure may be a steering error. Stage acceptance remains open.

**Acceptance drive.** Start at Manseibashi and head toward Akihabara Station with buildings hidden. Then test a split and merge at Edobashi and reconstructed gradients at Hachioji. Drive every intended branch headlessly and inspect the same route in game. Require no holes, duplicate tops, unintended steps, false level switches, blocked lanes or recovery onto the wrong deck.

<a id="districts"></a>
## 11. Districts, lots and building shapes

- [ ] **11.1.** Reserve road, rail, water, platform and access space before placing lots. Infer district and street profiles from land use, density, building use and surroundings. Ask Qwen about ambiguous groups of blocks.
- [ ] **11.2.** Keep whole footprints across work boundaries. Simplify ordinary buildings to rectangles or short outlines where they fit. Preserve important courtyards, setbacks and openings. Fit foundations and entrances to the terrain. Permit approximate floor counts and uses.
- [ ] **11.3.** Review stations and other dense sites as linked structures. Resolve a road through a building by checking the level, route, evidence and opening first. An automatic cut through a wall is a pilot workaround. Require matching visible and physical openings for approved passages.

**Pass when** rebuilding a neighboring area leaves a boundary building whole and unique. Inspect the station from both approaches. Every street under it has a continuous drivable passage or an explicit unresolved conflict.

<a id="factory"></a>
## 12. Factory automation and Qwen review

- [ ] **12.1.** Extend [production](PRODUCTION.md) to a desktop or server worker. Show coverage, revisions, remaining work, failures, pause and resume. Separate generated, checked and playable areas. Run independent CPU jobs in parallel and one Qwen request at a time.
- [ ] **12.2.** Apply rules and reuse verified answers first. Group repeated questions. Give the [review worker](REVIEW_WORKER.md) a bounded choice, local context, permitted images, evidence IDs and an unknown option. Start with zoning, surface type and exposed facades.
- [ ] **12.3.** For a complex site, let the agent inspect neighbors, compare permitted viewpoints and trial renders and propose a versioned edit. Check geometry, access, routes, evidence and locked features before acceptance. Automatically accept supported routine choices. Escalate unresolved structural conflicts and artistic decisions.
- [ ] **12.4.** Track questions per km² and road km, elapsed time, reuse, acceptance, errors in sampled decisions and remaining blockers. Test a learned rule on a different district before applying it broadly.

**Pass when** an interrupted run resumes without duplicate accepted decisions. A replay uses saved answers with Qwen offline. An unsupported proposal leaves the previous revision intact. Missing decorative detail can use an explicit fallback. A failed route check blocks approval of that route.

<a id="streets"></a>
## 13. Street character and authored places

- [ ] **13.1.** Select [building traits](BUILDING_TRAITS.md) by district, street, use and building. Assign a role to every exposed side. Vary shopfronts, window rhythm, signs, stairs, balconies and roof equipment. Keep independent variation keys for unrelated details.
- [ ] **13.2.** Place trees, vending machines, utility poles, fences and other street details around entrances and sightlines. Separate breakable props and their restorable play state from permanent protection on bridges.
- [ ] **13.3.** Support standard generators, specialist generators, repeatable model pools and unique assets. Apply [authored edits](AUTHORING.md) to a building, a street or a whole site. Test the station exit and Akihabara Radio Kaikan first. Keep Tokyo Skytree as a skyline test.

**Pass when** players can distinguish Akihabara, Asakusa and suburban Chiba from the road with lettering hidden. Verify that an authored frontage survives a rebuild, can be rolled back and leaves adjacent streets unchanged.

<a id="synthesis"></a>
## 14. Reproducible synthesis and regional packages

- [ ] **14.1.** Resolve each layout once. Keep compact parameters, placements and references to shared assets. Compare the result with the [5 × 5 pilot](BAKING.md#pilot-limits) of 18,492 buildings, 55,476 meshes and 1,136,038,785 bytes.
- [ ] **14.2.** Test one shell for ordinary buildings. Remove small details with distance and use texture mipmaps. Reserve separate simplified geometry for complex landmarks and authored streets. Preserve entrances, silhouettes and collision across settings.
- [ ] **14.3.** Split validated geometry into game chunks. Package versioned regional data, shared dependencies, credits and checksums. Provide a single action to synthesize, validate and install a region with rollback.

**Pass when** clean builds with different worker counts match an incremental rebuild of the same revision. Graphics settings preserve gameplay data. Measure installed bytes per building, road km and km² across city, suburb, farmland and mountains. Count the shared library once and report temporary working space separately. For a possible all-Japan edition, test a provisional 250–300 GB target and revisit the design at 400 GB against a 500 GB ceiling. These are planning budgets.

<a id="expansion"></a>
## 15. Streaming, device tests and expansion

- [ ] **15.1.** Follow the [game milestones](../../PLAN.md). Test a long route on AYN Thor for 30 minutes. Record frame times, memory, heat and loading delays. Cross boundaries at speed, reverse direction, leave the road, restart and test rewind when available.
- [ ] **15.2.** Connect Akihabara and Asakusa offline. Check gates above and below a bridge, district boundaries, package replacement and operation with only the selected regions installed.
- [ ] **15.3.** Test Shibuya and Shinjuku for stacked stations, Odaiba for reclaimed waterfront, rural Chiba for fields, and Okutama and Haruna for mountain roads. Compare a district in Osaka before generalizing Tokyo rules.
- [ ] **15.4.** Extend connected coverage through Tokyo’s 23 wards and Tama. Grow along routes across Honshu as coverage, device tests and distribution permissions allow.

**Pass for each expansion when** its intended routes pass driving checks, authored work survives regeneration, costs fit the measured device and storage budgets, and source credits and distribution permissions have been verified.

<a id="pilot"></a>
## Pilot history

Stages 1–6 record the local prototype. Use these links to reproduce it and compare results as the new workflow develops.

- [x] **1. Research data sources.** [Map evidence](RESEARCH.md), [rail structures](RAILWAYS.md), available coverage, permitted uses, acquisition and gaps.
- [x] **2. Build the local store and tools.** [World Store](../../tools/world-store/README.md), rectangle selection, source cache, stable object identities, saved 2D and 3D views, terrain, photo references and [height checks](PROFILES.md).
- [x] **3. Reconstruct the street network.** [Roads](ROADS.md), widths, lane counts, surfaces, junctions, directed connections, height profiles, bridges, tunnels, interchange levels, proposed rail spans and pier sites. Compare Akihabara, Edobashi and Hachioji.
  - [x] **3.4. Join rail viaducts.** Compare [screened observations and continuous reconstruction](VIADUCTS.md#continuous-rail-profiles) in plan and in 3D. Keep weak estimates visible for review.
- [x] **4. Generate the surroundings.** [Offline drafts and checks](ENVIRONMENT.md) in the viewer and as private JSON. Verify building records with Building Studio independently of its artwork.
  - [x] **4.1–4.3.** [Land, water, land use and planting](ENVIRONMENT_LAND.md). Retain unknown cover, elevation gaps and provisional boundaries.
  - [x] **4.4.** [Building inputs](BUILDING_RECORDS.md), 24 presets, three generator routes and [85 appearance settings](BUILDING_TRAITS.md). Leave future photo studies unassigned until reviewed.
  - [x] **4.5–4.6.** [Street surroundings and city objects](STREETSCAPE.md), with separate mapped and generated detail.
  - [x] **4.7.** Reviewed site choices for generators, model pools, fixed models and unique landmarks. Asset fit stays with the builder.
  - [x] **4.8.** Check ground approaches, site overlaps, street axes, visibility near junctions, rail clearances, supports and wire endpoints. Retain unresolved cases.
- [x] **5. Automate production and equip review agents.** [Production and progress](PRODUCTION.md), [queue](REVIEW_QUEUE.md) and [Qwen or local agents](REVIEW_WORKER.md). Batch windows, reconcile seams, automatically apply supported Qwen and rule decisions, validate changed objects and their neighbors, and keep [special sites](SPECIAL_SITES.md) separate. Provide compact evidence and licensed image queries, correction history and budgets for requests, images and tokens.
  - [x] **5.1–5.4.** Process neighboring windows, save checkpoints, expose progress and settle routine choices with reversible checks.
  - [x] **5.5.** Reprocess pinned sources, simplify ordinary footprints, preserve courtyards, reconcile supported road sections and taper estimated rail joins.
  - [x] **5.6.** Apply repeatable facade rules and reuse exact verified decisions. Keep unmatched photo observations separate from road properties.
  - [x] **5.7.** Prepare [private projects](AUTHORING.md) for individual buildings and street frontages. Stage, inspect, accept and undo compatible visual revisions.
  - [x] **5.8.** Preview actual Studio buildings at three distances. Cache unchanged models and track compiled owners in the viewer.
  - [x] **5.7–5.8 district preview.** Assemble supported rail and street structures with kit 3, screen neighboring envelopes, export complete scene inputs, stage constrained structural and passage edits, inspect three detail levels and retain rollback. Keep provisional spans, route changes and [unresolved district conflicts](AUTHORING.md#coverage-and-clearance) separate from runtime approval.
  - [x] **5.9.** [Launch a grid in the viewer](PRODUCTION.md#start-in-the-viewer), follow each phase, pause and resume from saved work. Use one serial Qwen queue and a separate CPU pool for Studio.
- [x] **6. Bake and drive a local district.** [Driving pilot](BAKING.md) on the Akihabara 3 × 3. Keep the practice track available.
  - [x] **6.1–6.2.** Compile one versioned package from a published grid and active Studio revision. Include coordinates, terrain, shared road and rail profiles, building volumes, supports, water, trees, credits and source revisions.
  - [x] **6.3–6.4.** Reject malformed files. Select the driving level by height continuity and resolve contacts with walls, supports and map edges.
  - [x] **6.5–6.6.** Build and cull nearby chunks, switch between the installed district and the test grounds from the pause menu. The optional Android transfer keeps the district outside the APK.
  - [x] **6.7.** Check the pilot package in simulation and the Mac renderer. Keep unresolved clearances, provisional facades and missing tunnel geometry visible in the [limitations](BAKING.md#pilot-limits).
  - [x] **Studio building pilot.** [Stream three levels of detail](BAKING.md#building-detail) from one local package. Verify the 5 × 5 building meshes and compare the same views on Metal.
  - [ ] **Release validation.** Full artwork and landmark fidelity, route checks, portable data rights, device budgets, long drives and Android gameplay tests remain open.

A successful pilot bake makes a district available for a driving test. Routing and distribution need separate checks.
