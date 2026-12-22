# Proposed railway viaducts

[World viewer](../../tools/world-store/README.md) · [Source profiles](PROFILES.md) · [Survey credits](POINT_CLOUD.md#credits) · [Structure contract](../art/WORLD_GENERATOR_SPEC.md#scene)

**Read the slab as a hypothesis.** It follows the screened airborne band in absolute survey meters. The viewer gives it an illustrative width, depth and proposed pier sites. The rail head, bed depth, actual underside, support geometry and usable street clearance remain unresolved. The slab stays in the desktop viewer. The game and the railway generator require a separately reviewed alignment.

## Continuous rail profiles

**Rail heights** switches between two independent layers in the same view. **Observed** draws the screened [airborne bands](PROFILES.md) with open gaps. **Reconstructed** displays an uninterrupted preview for each visible piece of elevated alignment, including weakly supported intervals in red. A gap in the survey can be filled in the display. A gap in the mapped route cannot establish a connection.

At **Crossings → Survey gaps** the first Sōbu example at 35.698721° N, 139.769032° E has a modeled street elevation of 3.91 m. The screened band is absent. The continuous preview places the proposed deck at 16.58 m. **Open section** still shows only the original survey and surface evidence. Clearance remains unknown.

### Akihabara audit

The pinned pilot has 69 elevated ways and six short embankment approaches. They give 6,556.722 m of individual track centerlines, including 166.019 m of approaches. Each parallel track contributes its own length. All 64 shared vertices agree in position and elevation. The 87 elevated rail and street sites and 16 crossings between two modeled elevated tracks pass the preview order check. At 29 other rail crossings only one partner has a reconstructed profile. Vertical separation there is unresolved.

| Color | Meaning in the continuous view | Sample rows | Track length |
|---|---|---:|---:|
| Green | Unchanged screened elevation | 677 | 1,610.315 m |
| Amber | Interpolation or short extension | 826 | 2,296.501 m |
| Red | Long or weakly supported interval, adjusted observation or prior | 946 | 2,649.906 m |

The worse supported endpoint determines the color and length class of a segment. Of 683 original screened samples, six needed a change under 0.018 m in the display solution to meet the trial gradient limit. Their source values are still available in **Observed**. Summing the table's sample counts includes endpoints on both sides of a join. The 67 trial pier sites in the new preview apply to individual track strips. The earlier grouped slab proposals remain available in **Observed → Layers → Proposed rail spans**.

### Reconstruction and review rules

1. Preserve all screened samples, including missing values. Split at exits and re-entry into the rectangle. Match the original geometry and node lists against the checksum-verified OSM snapshots. Share a height only at the same verified vertex. Isolate conflicting coordinates and incompatible through layers. Missing references leave each visible alignment independent. A positive-layer, tagged embankment can extend a matching elevated line for up to 60 visible meters between two verified ends or from one end to the selection boundary. Exclude tunnels.
2. Use along-track distances in the local horizontal meter frame. For a sample at distance *d* from an anchor of height *h*, the display bounds are *h* ± 0.045*d*. Propagate the largest lower and smallest upper bounds from all anchors in each connected component. Use their midpoint for initial estimates and for competing observations. Keep the original observations in the source profile. The 4.5% slope is a display assumption.
3. Between anchors and branch points use monotone cubic Hermite curves with bounded derivative controls. A free end can ease toward level for up to 30 m. Mark positions within 30 m of an observation and gaps bracketed by observations within 250 m along a single chain as restored. Reapply the grade envelope. Flag adjusted observations and longer unsupported regions as estimated.
4. At an unsupported remote end, a parallel observation may guide the preview if the line, operator, gauge, rail type and explicit layer agree, the transverse offset is 2–14 m, the longitudinal offset is at most 4 m and the absolute tangent dot product exceeds 0.96. If the entire component lacks observations, use such a prior or terrain plus an illustrative 7 m. Missing local terrain falls back to the selection median or a zero display base. These values remain estimates.
5. Check relative order at crossings with a screened road elevation or two distinct explicit rail layers. Target a 3.5 m display separation. Up to four passes may lift an unsupported upper alignment within its grade bounds. Flag lifts as estimates and unresolved conflicts for review. The display spacing, slope and dimensions are heuristics. They have no engineering or routing authority.
6. Build a 3.4 m wide, 1.2 m deep slab for each track with shared corner edges, capped open ends and beveled junctions. The two schematic rail strokes use the tagged gauge where supported or 1.08 m for display. Trial pier sites use the exclusions below on observed and restored portions only. Skip embankment approaches, service tracks, tunnels and covered ways. Missing supports remain unresolved.

### Production order checks

The [automatic pass](ROADS.md#automatic-transport-review) revisits unknown crossing order independently of the profile solver. Both alignments need distinct explicit integer layers and consistent structure tags. A bridge or viaduct uses a positive layer and a tunnel uses a negative layer. The higher layer supplies `upper`. The check stores `order=ordered` and `order_basis=structure-layers`. The `stats.tag_order` count is part of the ordered total. These tags cannot establish a height, resolve a failed vertical separation check, move a deck or certify clearance. [Seam corrections](TILE_SEAMS.md#join-rules) operate separately on the reconstructed display.

### Saved selections

The local window's `reconstruction` record contains a version, `runs`, `checks` and `stats`. Each run carries its selection feature index, connector flag, dimensions, trial piers, exclusion counts and path. Each row holds longitude, latitude, absolute preview elevation in meters, distance from the source way origin in meters, status and a shared node key or null. The checks link to the crossing index and supply per-alignment heights and order diagnostics. The original `profile`, crossing evidence, grouped `viaducts` and street graph remain independent. Older snapshots derive this preview offline in memory on open. Retry the selection to persist the result. Use `registry.py --full` to include the selected railway's `reconstructed_runs`.

Run the [offline checks](../../tools/world-store/README.md#test-without-maps). The rail tests exercise topology, interpolation, constrained and unsupported crossings, restoration from older snapshots, candidate supports, mesh continuity and picking. Compare the same location in both modes before accepting a correction.

## Earlier grouped slabs

The following methods and counts refer to the optional proposals built from uninterrupted runs of screened observations alone.

### Compare two locations

- **Sōbu × Chūō-dōri**, 35.6985391° N, 139.7711992° E. Two tracks, each divided into two OSM ways, share one proposed slab approximately 51.3 m long and 7.55 m wide. Four track–street crossing records point to this slab. All trial pier locations conflict with mapped objects or their buffers. Review both approaches before adding a support.
- **JR Tōhoku × Yasukuni-dōri**, 35.6957387° N, 139.7727315° E. On way 896857988 the longer run has four proposed pier sites. A street's posted height restriction and the laser readings are independent evidence. Neither establishes the physical underside.

In the original Akihabara selection the viewer links 60 of 87 elevated rail–street candidates to **41 proposed runs** totaling 1,502.94 m. Three runs combine parallel tracks. A run can serve several street crossings or extend outside them. The trial found 24 candidate pier sites across 15 runs. The remaining 26 have no proposed support. Rejected observations and all 27 unresolved crossing records remain available in the viewer.

### Grouping rules

1. Read only screened airborne profiles of elevated railway ways. Skip tunnels, covered tracks and yard, siding or spur tracks. A missing sample, a horizontal step over 3.01 m or a rise in absolute value above 0.201 m plus 6% of step length breaks the slab. Keep the original observations separate.
2. Join only at a shared pair of unbranched source ends with the same line name, operator, rail type, gauge and explicit layer. Require a change of direction under about 15° and elevations within 0.2 m. Average the two readings at a join. No interpolation fills a missing section.
3. For paired tracks, compare same-line runs in either orientation, with similar endpoints and lengths. Resample corresponding fractions of each run at intervals up to 2 m. Require elevation agreement within 0.25 m, transverse spacing of 3.2–5.5 m with at most 0.6 m variation and longitudinal offset within 1.1 m. Use a centerline halfway between tracks. Near-coincident duplicate alignments use one strip. A single strip is 3.4 m wide. A pair adds the larger observed separation. All preview slabs use 1.2 m depth. None of these thresholds is a survey result or an engineering standard.
4. Try pier centers along the slab, starting 2 m inside each end. Target a pitch of up to 22 m before exclusions. Try offsets up to 5 m in 1 m steps when blocked. Short runs under 8 m have no proposals. Keep centers at least 5 m apart. Use the [terrain triangle](LANDSCAPE.md) beneath a center. Skip missing ground and sites with less than 2 m between the proposed slab bottom and ground.
5. Reserve the full 0.65 m candidate pier radius plus 1 m of horizontal margin from the selection boundary, modeled road polygons, both sides of all street centerlines at their assigned half-widths, other rail envelopes, buildings, reference outlines, bridge polygons, water and street furniture. Treat conflicting layers conservatively even when the exact elevation is unavailable. The check covers the local mapped geometry. Survey gaps, hidden structures and shared bearings still need review.

### How to audit grouped proposals

The viewer attaches a `passage` to each elevated crossing. Its `span_ids` refer to selection-local proposals using that exact screened crossing sample. `piers` counts all proposals on the run. An empty list or a missing support does not establish an open passage. A span's `blocked` histogram counts the first exclusion per failed trial location, including alternative offsets. It cannot be interpreted as a count of missing real piers. The `features` list holds the contributing indices into the selection's original feature array.

Run `python3 -m unittest discover -s tools/world-store -p test_viaducts.py` for offline synthetic regressions. The tests cover paired and reversed tracks, ambiguous ends, missing observations, conflicting levels, source immutability, terrain gaps and blocked pier sites. The pilot measurements depend on the exact feature and height snapshots, selection bounds and proposed road widths.
