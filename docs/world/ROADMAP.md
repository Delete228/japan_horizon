# Map reconstruction roadmap

This checklist tracks the desktop map project. [PLAN.md](../../PLAN.md) covers the game. Update all seven entries at each stage handoff. A check means that the workflow runs on the pilot selections. Keep unresolved source observations visible alongside it.

- [x] **1. Research data sources.** [Map evidence](RESEARCH.md), [rail structures](RAILWAYS.md), available coverage, permitted uses, acquisition and gaps.
- [x] **2. Build the local store and tools.** [World Store](../../tools/world-store/README.md), rectangle selection, source cache, stable object identities, saved 2D and 3D views, terrain, photo references and [height checks](PROFILES.md).
- [x] **3. Reconstruct the street network.** [Roads](ROADS.md), widths, lane counts, surfaces, junctions, directed connections, height profiles, bridges, tunnels, interchange levels, proposed rail spans and pier sites. Compare Akihabara, Edobashi and Hachioji.
  - [x] **3.4. Join rail viaducts.** Compare [screened observations and continuous reconstruction](VIADUCTS.md#continuous-rail-profiles) in plan and in 3D. Keep weak estimates visible for review.
- [ ] **4. Generate the surroundings.** Use terrain, water, woodland, crops, parcels, building outlines and places. Map these to [generator inputs](../art/WORLD_GENERATOR_SPEC.md) for building forms, ground floors, roofs, landmarks, vegetation, sidewalks, barriers, lights and markings. Keep the separate model and asset work independent. Check entrances and sight lines against reconstructed streets.
- [ ] **5. Equip review agents.** Provide a compact object and evidence query, relevant licensed images, a prioritized review queue, reproducible field corrections with history and a budget for requests, images and tokens. Retest corrected objects and their neighbors.
- [ ] **6. Bake the world and integrate it into the game.** Deferred. Validate runtime surfaces, joins, level selection, offline packaging, provenance, driving and device limits before shipping anything.
- [ ] **7. Expand coverage.** Deferred. Grow contiguous Tokyo districts first, then compare regions across Japan.

The current work ends after stage 5. The preview measurements, unresolved topology and nominal structures in stage 3 remain research data. The game continues to use its own driving surfaces.
