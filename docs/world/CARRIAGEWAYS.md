# Street widths, materials and height profiles

[World Store](../../tools/world-store/README.md) · [Elevation evidence](PROFILES.md) · [Road graph](CONNECTIVITY.md) · [Generator inputs](../art/WORLD_GENERATOR_SPEC.md#scene)

The viewer keeps a street's original OSM tags and the screened PLATEAU profile. A separate `design` record proposes a strip for inspection. Its width covers the whole mapped way. A two-way street still needs directional strips and reviewed movements before a builder can consume it.

## Pilot results

In the [Akihabara selection](AKIHABARA.md), the December 2026 snapshot contains 156 street ways. Counts refer to source ways and sample positions, so an avenue with several sections can appear many times.

| Decision | Evidence in the pilot |
| --- | --- |
| Surface | 124 asphalt, 12 generically paved, three paving stone and 17 unknown |
| Lane count | 83 tagged totals, two sums of directional counts and 71 preview estimates |
| Width | Four explicit OSM values, 29 accepted PLATEAU estimates, 69 estimates from tagged lane counts and 54 class estimates |
| Elevations before junction processing | 3,273 modeled samples, one short interpolation, 55 terrain estimates and 79 unknown |

On Manseibashi the two directions have different estimated carriageway widths of 12.985 m and 9.991 m. The displayed precision describes the calculation. Recheck the cross sections and end transitions before using those numbers in a driving surface. The 61 ways with usable cross sections also include cases where the estimates disagree with the tagged widths. For example, way 46983934 has a 5.5 m OSM width and a 7.994 m model section. Way 89220059 has 4.2 m and 7.8 m respectively. A roadside parking strip, a separate carriageway or a change between surveys can explain a difference.

In the [Hachioji window](PLOTS.md), the 32 street ways include three tracks. None has a surface tag. Three estimated width ranges of 1.5–3.0 m provide a 2.25 m display midpoint. All 1,499 visible height samples come from terrain. Two extra rows mark exits and re-entry into the window.

## Reading the design

- **Material.** Map the [OSM surface tag](https://wiki.openstreetmap.org/wiki/Key:surface) to `asphalt`, `concrete`, `paving`, `gravel`, `dirt`, `paved`, `unpaved` or `unknown`. Retain the original value. A track classification or smoothness tag cannot identify a material. Mixed or unsupported values remain unresolved. No tire grip is assigned here.
- **Lanes.** Read [lanes](https://wiki.openstreetmap.org/wiki/Key:lanes) as a total of 1–16. Otherwise use complete forward and backward counts, including shared lanes where tagged, or the matching count of a single directed way. Unknown direction, contradictory totals and variable directions require review. Without a total, display one strip on one-way roads, service roads, tracks, ramps and tagged widths below 5 m. Display two elsewhere. Leave the directional split of an unmarked two-way road open.
- **Width.** Prefer an explicit carriageway width or [width](https://wiki.openstreetmap.org/wiki/Key:width) in meters. Compare this with the PLATEAU estimate where possible. Flag disagreement above the larger of 0.75 m and 20% of the tagged value. If explicit width is absent, try a consistent PLATEAU section, then [est_width](https://wiki.openstreetmap.org/wiki/Key:est_width) or the midpoint of an estimated range. The reader accepts 1–60 m, with an optional meter suffix. Other units go to review.
- **Fallback.** For each preview lane use 3.4 m on highways, 3.25 m on ramps, 3 m on streets or tracks and 2.75 m on service ways. A single lane fills 4 m on streets or 3.5 m on service ways. These are provisional drawing choices. They imply no physical access or lane-change permission.

## How the section check works

1. Resolve the source road IDs matched by [screened LOD3 samples](PROFILES.md). Read LOD2 [TrafficArea function 1000](https://www.mlit.go.jp/plateaudocument/toc4/toc4_03/toc4_03_04/toc4_03_04_01/TrafficArea_function_xml_tran/) from the same verified CityGML files. Use simple, closed exteriors only. Skip traffic intersections, sidewalks, holes and LOD2 elevations.
2. Probe the way at up to 25 interior positions with three consecutive modeled samples. Skip sharp bends. Intersect a perpendicular through the sample with the exterior segments. Keep exactly one interval containing the centerline. Require 1.5–45 m width and a center offset no greater than 18% of that width.
3. Require at least three cuts spanning at least 5 m along the way. Their width range must fit within the larger of 1 m and 25% of their median. Save the median, cut count and supporting road IDs in `width_evidence`. Use the median only from 2.3 m per lane up to the larger of 6.1 m and 4.5 m per lane. Keep rejected comparisons available in the record.
4. The loader keeps up to four parsed files in memory. Each scan is capped at 128 MiB and 250,000 retained vertices. Exteriors over 1,024 vertices are skipped. A missing or damaged source produces a notice and leaves the other width methods available.

## Vertical evidence

Each design profile row gives longitude, latitude, absolute elevation in source meters or null, horizontal distance from the original way start in meters and a status. Preserve accepted `modeled` street elevations. Leave bridge gaps unresolved. Exclude tunnels and unresolved levels. On ground roads, use `interpolated` only between modeled anchors at most 12 m apart with an absolute gradient at most 12%. Gaps from ambiguous levels or abrupt steps disable filling on that way. A repeated chainage marks a clipping break.

A ground road without any modeled elevations may use `terrain` estimates from the same [GSI triangles](LANDSCAPE.md) displayed in 3D. Skip steps above 0.30 m plus 20% of horizontal separation. Unresolved samples retain `unknown`. All thresholds are local review heuristics. No survey datum correction or gameplay collision is implied.

Run `python3 -m unittest discover -s tools/world-store -p 'test_carriageways.py'` for synthetic coverage. Local research uses © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) and processed [MLIT PLATEAU data](https://www.mlit.go.jp/plateau/site-policy/). Each selection retains its source inventory.
