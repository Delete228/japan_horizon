# Map reconstruction roadmap

This checklist tracks the desktop map project. [PLAN.md](../../PLAN.md) covers the game. Update all seven entries at each stage handoff. A check means that the workflow runs on the pilot selections. Keep unresolved source observations visible alongside it.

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
- [ ] **7. Expand coverage.** Deferred. Grow contiguous Tokyo districts first, then compare regions across Japan.

The checklist covers the local pilot. A successful bake makes a district available for a driving test. It does not certify the network for routing or distribution.
