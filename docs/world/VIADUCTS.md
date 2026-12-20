# Proposed railway viaducts

[World viewer](../../tools/world-store/README.md) · [Source profiles](PROFILES.md) · [Survey credits](POINT_CLOUD.md#credits) · [Structure contract](../art/WORLD_GENERATOR_SPEC.md#scene)

**Read the slab as a hypothesis.** It follows the screened airborne band in absolute survey meters. The viewer gives it an illustrative width, depth and proposed pier sites. The rail head, bed depth, actual underside, support geometry and usable street clearance remain unresolved. The slab stays in the desktop viewer. The game and the railway generator require a separately reviewed alignment.

## Compare two locations

- **Sōbu × Chūō-dōri**, 35.6985391° N, 139.7711992° E. Two tracks, each divided into two OSM ways, share one proposed slab approximately 51.3 m long and 7.55 m wide. Four track–street crossing records point to this slab. All trial pier locations conflict with mapped objects or their buffers. Review both approaches before adding a support.
- **JR Tōhoku × Yasukuni-dōri**, 35.6957387° N, 139.7727315° E. On way 896857988 the longer run has four proposed pier sites. A street's posted height restriction and the laser readings are independent evidence. Neither establishes the physical underside.

In the original Akihabara selection the viewer links 60 of 87 elevated rail–street candidates to **41 proposed runs** totaling 1,502.94 m. Three runs combine parallel tracks. A run can serve several street crossings or extend outside them. The trial found 24 candidate pier sites across 15 runs. The remaining 26 have no proposed support. Rejected observations and all 27 unresolved crossing records remain available in the viewer.

## Reconstruction rules

1. Read only screened airborne profiles of elevated railway ways. Skip tunnels, covered tracks and yard, siding or spur tracks. A missing sample, a horizontal step over 3.01 m or a rise in absolute value above 0.201 m plus 6% of step length breaks the slab. Keep the original observations separate.
2. Join only at a shared pair of unbranched source ends with the same line name, operator, rail type, gauge and explicit layer. Require a change of direction under about 15° and elevations within 0.2 m. Average the two readings at a join. No interpolation fills a missing section.
3. For paired tracks, compare same-line runs in either orientation, with similar endpoints and lengths. Resample corresponding fractions of each run at intervals up to 2 m. Require elevation agreement within 0.25 m, transverse spacing of 3.2–5.5 m with at most 0.6 m variation and longitudinal offset within 1.1 m. Use a centerline halfway between tracks. Near-coincident duplicate alignments use one strip. A single strip is 3.4 m wide. A pair adds the larger observed separation. All preview slabs use 1.2 m depth. None of these thresholds is a survey result or an engineering standard.
4. Try pier centers along the slab, starting 2 m inside each end. Target a pitch of up to 22 m before exclusions. Try offsets up to 5 m in 1 m steps when blocked. Short runs under 8 m have no proposals. Keep centers at least 5 m apart. Use the [terrain triangle](LANDSCAPE.md) beneath a center. Skip missing ground and sites with less than 2 m between the proposed slab bottom and ground.
5. Reserve the full 0.65 m candidate pier radius plus 1 m of horizontal margin from the selection boundary, modeled road polygons, both sides of all street centerlines at their assigned half-widths, other rail envelopes, buildings, reference outlines, bridge polygons, water and street furniture. Treat conflicting layers conservatively even when the exact elevation is unavailable. The check covers the local mapped geometry. Survey gaps, hidden structures and shared bearings still need review.

## How to audit

The viewer attaches a `passage` to each elevated crossing. Its `span_ids` refer to selection-local proposals using that exact screened crossing sample. `piers` counts all proposals on the run. An empty list or a missing support does not establish an open passage. A span's `blocked` histogram counts the first exclusion per failed trial location, including alternative offsets. It cannot be interpreted as a count of missing real piers. The `features` list holds the contributing indices into the selection's original feature array.

Run `python3 -m unittest discover -s tools/world-store -p test_viaducts.py` for offline synthetic regressions. The tests cover paired and reversed tracks, ambiguous ends, missing observations, conflicting levels, source immutability, terrain gaps and blocked pier sites. The pilot measurements depend on the exact feature and height snapshots, selection bounds and proposed road widths.
