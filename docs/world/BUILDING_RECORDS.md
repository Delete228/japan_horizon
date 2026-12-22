# Building sites for the environment preview

[Generator specification](../art/WORLD_GENERATOR_SPEC.md) · [Source check](AKIHABARA.md) · [Map code](../../tools/world-store/building_records.py)

The desktop map produces a resolved **single volume with optional courtyards** subset of `jh.building.v1` for kit revision 1. A site is a proposed input to the building generator. A generated front does not establish public access. The current selection has local east/north coordinates and source elevations. Check the vertical datum before baking.

## From the map to a site

1. Start with the registry's stable ID. The matched CityGML object owns its OSM tags. Keep ambiguous alternative outlines for inspection only. Prefer the survey shell over a remaining OSM outline with overlapping interior. An outline wholly in a courtyard can represent a separate building. Keep protected outlines visible for inspection if they conflict with the survey.
2. Join triangulated ground surfaces along exact reverse edges. Trace every closed boundary. Require one counterclockwise exterior and up to 16 disjoint clockwise holes strictly inside it, all with 3–96 distinct vertices. Reject split exteriors, duplicate edges, self-intersections, touching rings and nested courts. Retain surveyed voids with a flat roof and plain interior walls. A source containing only an exterior provides no courtyard evidence.
3. Use the first **survey** exterior vertex as the horizontal anchor, even if a simpler shape starts elsewhere. Omit closing vertices. Use local meters at millimeter precision, clockwise yaw from north and absolute source height in the selection grid. Recover a rotated rectangle within 1 mm of the measured vertices. A marked roof proxy allows up to 3 cm. The next pass can simplify eligible shells under the limits below.
4. Use the minimum ground-surface elevation or the median of available terrain samples at exterior vertices. Keep a site unresolved without either. Preserve measured height and compatible above-ground counts. Fill missing dimensions from the [kit presets](../art/WORLD_GENERATOR_SPEC.md#styles). Adjust an estimated roof before reducing a floor band. Use the ordinary repair below only when even a zero-rise roof would leave less than 2 m per reported story.
5. Use the 24 art presets and three district palettes independently from occupancy. Select by use, height, footprint area and nearby agricultural context. The rural hint uses the first vertex of a mapped field fragment within 80 m of the anchor or agricultural use. Electric favors taller and commercial buildings. These are initial art choices. Reviewed profiles can refine finishes separately from the site.
6. Measure each eligible door bay against ground street segments within 32 m. Ignore elevated and underground routes, ramps, motorways and explicit access restrictions. Rank outward-facing approaches by distance, alignment and edge length. Reject approaches crossing indexed buildings or water. Name a front and up to two side faces. A facade without an approach retains its shell and a review issue. No automatic face grants projection clearance.
7. Design hints include roadside within 12 m, a station on the outward side within 50 m, distinct nonparallel street fronts at a corner and an exact shared edge for a party wall. The entrance point matches the generator's bay subdivision, including the left center of even rows. It remains an estimate until verified.

## Automatic repairs

Work on the complete source before tile assignment. A row's optional `repairs` array records the applied operations. Preserve the source and its evidence separately from the generated record. Explicit site directions, uncertain identities, historic sites, landmarks, heritage and attraction tags and religious buildings keep their detailed base. Recheck a direction against the unsimplified base hash. A stale direction needs review.

| Operation | Acceptance |
| --- | --- |
| `courtyard` | Closed inner rings survive the millimeter validation above. Plan rendering, proxy roofs, picking, access lines and overlap checks all leave the courts open. |
| `footprint_rectangle` | Align to the supported front or the longest edge. Try inward offsets up to 0.5 m when the enclosing rectangle adds at most 8% area. Retain at least 92% of the original area and require full containment. |
| `footprint_simplified` | If a rectangle fails, remove shallow convex or collinear vertices. Require full containment, at least 92% retained area and a maximum distance of 0.5 m from each original vertex to the new boundary. |
| `estimated_floors` | Retain measured height and allow up to 0.4 m for a flat roof. Divide usable height by the preset story height in millimeters, rounding ties upward with a minimum of one. Require at most 200 stories, at least 2.1 m per story and room for every known occupied level. Keep the source reference to the reported count and mark the new estimate as generated. A reviewed height or count prevents this correction. |
| `wider_bays` | Widen ordinary facade bays only as far as required by the 5,000-bay complexity budget, rounded up to a millimeter and capped at 6 m. Recompute approaches with the selected width. |

Only ordinary flat facade shells without courts or exact party walls qualify for shape reduction. A new shape cannot occupy space outside the original shell. Test open strips between all vertex and intersection heights, including the interior of narrow notches. Recheck street access against the original neighborhood. A supported front must remain on the same street with at most 2 m displacement of the inferred entrance. Fall back to the detailed shell when no candidate passes. Existing street-axis intersections remain diagnostics. Positive plan overlap requires overlapping vertical intervals for a building conflict. A shared wall or a stacked pair with a common horizontal face is allowed.

In the generated view an entire building remains visible and selectable across the window boundary. Loaded Building Studio triangles replace the corresponding proxy once. The decoder accepts the kit's own static interleaved GLB output. It transforms right, up and negative depth into local east, north and elevation above the viewer base. WebGL multiplies the sRGB tint and directional shade by the material image using the kit's top-left UV origin. Software rendering retains the shaded tint. Missing or invalid geometry should leave the previous preview intact.

## Use and provenance

The mapping follows [MLIT Building_usage](https://www.mlit.go.jp/plateaudocument/toc4/toc4_02/toc4_02_04/toc4_02_04_01/_building_usage_xml/) for the pilot. Check the code list before accepting a different release. The mapped use is a game category inferred from the source. Codes 401 and 402 cover wider activities than the office and retail presets.

| Source code | Site use |
| --- | --- |
| 401, 402, 403 | Office, retail, lodging respectively |
| 404, 413, 414, 415 | Mixed |
| 411, 412 | Home, apartments respectively |
| 421, 441, 451 | Civic, industrial, agriculture respectively |
| 422, 431, other or missing | Use an explicit building or activity tag when available. Otherwise keep unknown |

Only a uniquely linked place with an explicit nonnegative integer level contributes a floor assignment. Semicolon-separated levels are supported. Level 0 becomes story 1. Several activities on the same level can yield mixed use. Out-of-range floors raise a review issue. No POI names or contact details enter the record. Unassigned levels follow the overall use under the kit rules. Mixed and unknown buildings leave gaps unresolved. Era and construction material remain unknown.

Each row contains the source feature index, a validated record or an unresolved result, a field-path evidence map, issues and an optional approach. The approach gives the street feature index, exterior edge, estimated entry in three dimensions, street centerline point in plan and horizontal distance in meters. Field evidence records the source, source key or rule, state and confidence. Retain the selection's source manifest with the evidence. Feature indices are local to that selection. The site ID drives persistent edits and variation.

## Specialist and model routes

- The ordinary generator is `facade_v1`. Explicit temple and shrine types may select `hall_v1`. Warehouses, farm sheds, factories and workshops may select `span_v1`. A specialist requires a rectangular single-story site, supported roof, adequate height, door space and a street approach. A site that cannot support its suggested specialist uses a facade with a review issue. An ambiguous religious site never establishes a subtype from nearby POIs.
- The automatic hall keeps the eave and platform inside the footprint. A declared loading door occupies the center span. The preview checks generator-specific dimensions, bay counts, parameter types, allowed finishes and the kit's complexity limit.
- Reviewed changes may select a fixed model, an eligible pool or a single landmark from the revision 1 catalog. These modes own their finishes. Exact fit requires checking the actual kit geometry. An inside fit requires a surveyed site envelope, outside the current map subset. The final builder checks model fit, module fit, reservations and actual meshes.

## Verification

Run `python3 -B -m unittest discover -s tools/world-store -p test_building_records.py` from the repository root. These synthetic tests cover orientation, entrances, shared walls, courtyard recovery, overlap suppression, protected shapes, dimensions, terrain, explicit floors, specialist eligibility and closed catalog fields. Run `node tools/world-store/test_environment.js`, `node tools/world-store/test_studio_mesh.js` and `node tools/world-store/test_scene.js` for open courts, mesh decoding, selection, texture lifetimes and boundary visibility.

The integration check used the local building kit at `3110fce`, Python 3.13 and world key `japan_horizon`. The kit generated geometry for 501 Akihabara, 773 Edobashi and 268 Hachioji sites with default appearance guidance. The largest difference between a predicted principal entrance and its generated socket was below 0.71 mm. This checks agreement between the two tools. It does not measure the physical accuracy of an inferred door or validate manually substituted models.
