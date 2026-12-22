# Railways from a driver's seat

December 20, 2026 · [World sources](RESEARCH.md) · [Akihabara sample](AKIHABARA.md) · [Local viewer](../../tools/world-store/README.md)

**Preserve the openings under the railway.** On the approach to Manseibashi the driver should see the brick arches, pass beneath the right span, cross the Kanda River on the road bridge and see the next junction. The [former station on the Chuo Line](https://www.jreast.co.jp/press/2012/20120701.pdf) has stairs, a platform and converted spaces under the arches. Keep the occupied bays distinct from the openings for traffic. This works with static structures. Moving trains can remain a separate visual experiment.

## Evidence in the pilot

We counted © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) features under the ODbL and processed the [Tokyo / MLIT PLATEAU Chiyoda FY2025 release](https://www.geospatial.jp/ckan/dataset/plateau-13101-chiyoda-ku-2025) under [PLATEAU terms](https://www.mlit.go.jp/plateau/site-policy/). The counts below measure sample records.

| Sample | Observation | Consequence |
| --- | --- | --- |
| Two mesh areas around Akihabara | 273 OSM ways including 233 rail and 40 subway, plus 14 station nodes. 84 ways have `bridge=yes`, 82 have `bridge=viaduct`, 46 have `tunnel=yes`. None has `ele`. | Group parallel and consecutive ways into candidate structures. Keep turnouts, separate decks and level changes. One bridge can carry several tracks. |
| Two PLATEAU bridge files | Of 14 bridge objects, 12 have function `99` (unknown) and two have `07` (pedestrian overpass). None has `02` (rail). The release lists no railway CityGML layer. | Missing classification leaves the question open. Check whether surveyed bridge geometry covers each candidate. |
| [Separate PLATEAU archive](https://assets.cms.plateau.reearth.io/assets/73/7dcd3e-a845-4331-b013-1542449f7e5e/13101_chiyoda-ku_2025_related.zip), full municipality | 154 route features and 63 station points. Four records carry the Akihabara station name. The station height field is zero on 44 records. | Use routes to confirm identity. A station point gives no reliable track, platform or entrance elevation. |
| [Manseibashi window](AKIHABARA.md), roughly 500 × 500 m | 132 strict intersections of OSM road and track segments in plan. At 87 the rail way has a bridge tag and at 45 it has a tunnel tag. The two extracts share no node IDs. | These are review candidates. Several intersections can belong to one structure. Do not add road junctions at the intersections. |
| Kanda River | Chiyoda's `533946` water file had three overlapping object envelopes but no triangle envelopes inside the window. The neighboring `533945` file supplied 75 matching triangle envelopes for 神田川. | Fetch beyond the mesh boundary and index constituent geometry. Never cut a crossing at an input file boundary. |

The rail query used the VK Maps Overpass instance, base time `2026-12-20T00:34:04Z`. Street geometry came from the [earlier road query](AKIHABARA.md#road-sample). For the intersection count, test each pair of consecutive line segments in longitude and latitude, excluding parallel segments, endpoints and intersections outside the window. Keep each pair of track and street segments separate. There were 131 distinct way pairs. Recheck with one consistent source date before baking.

```text
[out:json][timeout:25][bbox:35.69166,139.7625,35.70834,139.775];
(
  way["railway"~"^(rail|subway|light_rail|tram|monorail|narrow_gauge|funicular)$"];
  node["railway"~"^(station|halt|level_crossing|crossing|tram_stop)$"];
);
out geom;
```

## Source choices

| Need | Evidence and limits |
| --- | --- |
| Passenger corridors, railway operators and station names | [MLIT N02, December 2025](https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-N02-2025.html) represents stations as portions of passenger lines. Use its route and operator fields for matching. Freight yards, sidings and precise track counts need other sources. Check the edition and [credit MLIT and edits](https://nlftp.mlit.go.jp/ksj/other/agreement.html). The 2025 edition lists CC BY 4.0. |
| Individual tracks, embankments, tunnels and bridges | [OSM rail tags](https://wiki.openstreetmap.org/wiki/OpenRailwayMap/Tagging), [bridge outlines](https://wiki.openstreetmap.org/wiki/Tag:man_made=bridge) and [supports](https://wiki.openstreetmap.org/wiki/Key:bridge:support). Compare with [GSI centerlines](https://service.gsi.go.jp/kiban/app/help/). `layer` gives relative order locally. Do not turn a layer number into meters. |
| Elevation, spans and piers | [PLATEAU railway LOD0–2](https://www.mlit.go.jp/plateaudocument02/tocE/tocE_02/_1d8f87c6-770d-c26b-b201-9747a043f665/) lacks height. [LOD3.0](https://www.mlit.go.jp/plateaudocument02/tocE/tocE_02/_1d8f87c6-770d-c26b-b201-9747a043f665/_56b0bb89-7317-73e8-e318-14173846878e/) can describe rail-head elevation. [Bridge LOD2](https://www.mlit.go.jp/plateaudocument02/tocL/tocL_02/tocL_02_01/) can omit supports. Check exposed spans with [Tokyo lidar](https://www.geospatial.jp/ckan/dataset/tokyopc-23ku-2024). [GSI 3D](https://www.gsi.go.jp/kibanjoho/mapinfo3D.html) is a possible additional source subject to [height limitations](https://www.gsi.go.jp/common/000276924.pdf#page=8) and usage approval. |
| At-grade crossings and stations | Check shared nodes tagged [level crossing](https://wiki.openstreetmap.org/wiki/Tag:railway=level_crossing). Distinguish pedestrian crossings. [Kanto crossing records](https://www.ktr.mlit.go.jp/road/shihon/index00000027.html) cover selected sites. Use the [JR East station guide](https://www.jreast.co.jp/e/stations/e41.html) to understand the layout. Do not redistribute operator diagrams. |

## How to reconstruct a crossing

1. Keep the passenger route, physical track, supporting structure and drivable road as separate objects. Associate each track with a span and each opening with the road, shops, river or path beneath it. Check service tracks separately. Avoid duplicate station buildings and shops generated inside filled arches.
2. Use measured evidence in a common vertical datum. Record the rail head, deck, lowest overhead obstruction and road surface separately in meters. At each position across the drivable width, subtract road height from the local underside height. Check the minimum along the entire passage. Posted limits are separate evidence. A zero or missing value cannot establish clearance.
3. Choose a brick arch, steel girder, concrete viaduct, retaining wall, embankment, cut, surface track or tunnel portal. Place supports against confirmed footprints or estimate outside the road envelope. Keep the underside, shadows, barriers and collision openings aligned. Aerial data often misses the underside. Request a permitted street view for uncertain spans.
4. At a confirmed level crossing keep the road continuous. No vehicle turn leads onto the track. Where the order is unresolved, send one whole crossing to review. Validate pier clearance, walls, underpass recovery, camera clearance and gates on different levels before opening a route.
5. Test Manseibashi's road bridge and nearby red-brick viaduct separately, then the stacked lines at Akihabara Station. Include a genuine surface crossing elsewhere. The desktop viewer compares plan geometry, 3D surface models and airborne profiles. Train control and gameplay collisions remain outside its scope.

## Inspect the crossing in 3D

In the [world viewer](../../tools/world-store/README.md#explore-a-live-selection), choose **Rail over street** and **Focus** on Sōbu × Chuo-dori Avenue. Hide buildings, leave **Diagram guides** off and open the section. Compare [longitudinal evidence](PROFILES.md) via **Rail profile** and **Road profile**. The quick links also open Chūō and Yasukuni-dōri. **Gaps** cycles through the 27 crossings without sustained support in the pilot. The [airborne sample](POINT_CLOUD.md) shows a band around 17 m above the survey datum. At 35.698539° N, 139.771199° E the interpolated PLATEAU road surface is 3.587 m. The survey does not identify the lowest obstruction. Check the two vertical references before comparing measurements.

The original selection has 252 road objects with usable LOD3 triangles out of 267. Each of the 132 street–rail intersections touches a modeled road face. The viewer also finds 49 strict track–track intersections, including tunnels. Select **Rail × rail** for the station and compare the two OSM layers. An upper guide represents relative order.

**Bridge over road** lists eight sample pairs. For each pair, the viewer takes the first road triangle centroid inside the selection with a modeled underside more than 0.1 m above it. At 35.699510° N, 139.772528° E, pedestrian bridge deck, underside and road elevations are 9.160 m, 8.160 m and 3.476 m respectively. The local difference of 4.684 m is one point on the model. This search can miss narrow overlaps and can include false candidates such as supports. These samples do not establish the number of distinct bridges or usable lanes.
