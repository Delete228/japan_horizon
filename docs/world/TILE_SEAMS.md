# Joining survey tiles

`tools/world-store/tile_seams.py` composes a local overlay for a rectangular tile job. It preserves the original restored windows and their evidence. The overlay describes shared center vertices, terrain samples and single ownership of whole objects. It does not authorize turns, close mesh edges, or certify clearance.

## Inputs and order

Pass `build(tiles)` one record per available window. Each record has integer grid coordinates `x` east and `y` north, a unique `window` key, a `bbox` in west, south, east, north order and `data` from the registry with the environment included. Use `compact(data)` while loading one window at a time to keep only claims, transport endpoint evidence and terrain. Both forms produce the same overlay.

Grid order determines processing order. East and north neighbors must share the complete side to ten decimal degrees. Repeated keys or cells, gaps or overlaps between immediate neighbors fail the job. Absent neighbors stay open until a later run includes both cells. Rebuild the overlay when the selection changes.

## Shared road sections

Before assembly, collect `support(data)` once per selection, call `combine(supports)` and pass its index to [transport repair](ROADS.md#automatic-transport-review). Group pieces only at the same verified source cut on the same way, with opposite ends, matching coordinates and along-way positions within 5 cm. The latter tolerance accommodates millimeter rounding and small variations in local longitude scale. Compare tags except lighting and sidewalk details. Keep explicit width tags and disputed sections out of the group.

An uninterrupted group accepts the median of its local section medians if their range is within 15% of the group median. Ground streets can supply an estimate to a piece with only a class or lane width default. A bridge requires accepted sections on both sides. Where class-based lane estimates disagree, require a plausible count from the median width that also appears among the local candidates. Keep the original local evidence for replay. Recheck residual differences at the seam after applying the estimates.

## Reading `jh.seams.v1`

- Emit a complete building record only in `owners.buildings[record.id]`. Emit a point prop only in `owners.props[object.id]`. Other windows can reference these IDs. Keep all clipped line and polygon pieces. Ownership prefers the window containing the anchor, including west and south edges and excluding east and north edges. Snap within one millimeter to handle local rounding. The lowest available window key breaks ties or supplies an external anchor. Missing records have no claim.
- For each entry in `seams`, `a` is the west or south window and `b` is its east or north neighbor. The constant coordinate is `axis` at `at` in degrees. Each join names an `a` and `b` edge ID for streets or zero-based run index for rail. In a derived centerline, substitute `point` for the corresponding ends `a_end` and `b_end` with 0 for the start and −1 for the last point. Coordinates are longitude, latitude and absolute source elevation in meters. Preserve both original heights and basis labels when inspecting a repair.
- `terrain.points` samples the shared edge every four meters or less using the same bilinear interpolation as road design. Use the common millimeter-rounded elevation. Missing data or disagreement yields null. Two absent grids produce an empty strip.
- `issues` contains a window key, source owner, code and short facts for each discrepancy. Terrain entries have an empty owner and aggregate a whole side. For transport, `facts.at` gives the coordinate along the side. Duplicate claims report differing source, key building or prop attributes, or anchor positions more than five centimeters apart. The per-side issue count excludes global ownership discrepancies.

## Join rules

Match only the same source world ID, transport kind and boundary coordinate to ten decimal degrees. Require one endpoint on each side, consistent endpoint references, opposite ends entering their own tiles, compatible layer, structure and lane count, and verified street edges without node conflicts. Different ways or nearby parallel tracks stay separate. Street heights come from the individual design profile at that coordinate and chainage. Rail uses the reconstructed profile.

Equal heights give `aligned`. Missing elevations, differing street terrain and model references with unequal heights, and differences over 0.5 m remain open. Keep modeled streets, observed rail samples and referenced rail nodes fixed. For other supported estimates, clamp the mean to the intersection of both permitted height ranges. The available change is the unused grade allowance on the adjacent sample interval at 4.5% for rail and 12% for streets. Reserve half when both interval ends might move. An empty intersection yields a conflict. A successful repair is labeled `height_resolved` and remains an estimate. Width differences over five centimeters retain a separate warning even with a common center point.

An estimated rail cut can also use the remaining grade allowance on successive free estimates up to 30 m inward. Stop at the midpoint, a shared reference, a sampled crossing or a restored or observed position. Apply any residual change only to the affected estimate rows. The optional `a_taper` and `b_taper` lists store triples of path index, original meters and adjusted meters. Negative indices count from the end of the path. Use `apply(data, report, window)` on a fresh snapshot for the rail preview. This applies the center and approach together. A stale approach or a measured or shared node cannot receive the correction.

`stats.street_joins + stats.rail_joins` equals `stats.aligned + stats.height_resolved`. Unmatched, ambiguous, topology, structure, missing height and conflicting height groups count separately. Terrain counters count samples. Duplicate counters count suppressed copies. Review unresolved groups using both source windows before any bake.

Run `python3 -B -m unittest test_tile_seams` in `tools/world-store` for the synthetic checks.
