# Road and railway elevation evidence in Akihabara

[Viewer](../../tools/world-store/README.md) · [Railway study](RAILWAYS.md) · [Tokyo survey and license](POINT_CLOUD.md) · [Pilot area](AKIHABARA.md)

**Keep three elevations separate.** The road sample comes from a PLATEAU surface model. The points above the road are laser returns near a railway centerline. The underside of the railway structure remains unknown in the examples below. A laser return can come from ballast, a vehicle, the station roof or wires. The physical clearance for the car requires a lower surface spanning the entire drivable width.

## Compare three crossings

These are sample positions from the original 499 × 499 m selection. Map coordinates use latitude then longitude. Elevations retain the references of the respective source files. Rounding describes the viewer output precision.

| Railway × street | Latitude, longitude | PLATEAU road | Tokyo airborne band | OSM railway way |
| --- | --- | ---: | ---: | ---: |
| Sōbu × Chūō-dōri | 35.6985391, 139.7711992 | 3.587 m | 16.93 m | 1410539132 |
| Chūō × Chūō-dōri | 35.6966848, 139.7707342 | 4.575 m | 10.79 m | 171225087 |
| Chūō × Yasukuni-dōri | 35.6956727, 139.7714734 | 4.594 m | 10.25 m | 171225076 |

The two Manseibashi street ways, 33627285 and 33627353, provide a separate example over water. Their matched road faces span 4.694–4.812 m. The bridge model has a 5.036 m deck. The median airborne elevation minus the road face is +0.360 m on the first way and +0.326 m on the second. Review the offset before joining the approaches. A difference can reflect a structural detail, separate surveys or location error. It does not justify raising every road.

## Coverage in the initial snapshot

- Of 156 street ways, 148 have at least one usable sample. Of 3,408 sample positions, 3,273 matched one road surface. A further 131 lacked that surface and four had an unconfirmed bridge level.
- At the accepted street positions, 3,017 circles yielded dominant airborne bands. The signed median of airborne minus modeled elevation was +0.003 m. The median absolute difference was 0.050 m and the 90th percentile absolute difference was 0.165 m. There were 2,895 differences within ±0.5 m, 112 higher and ten lower. This compares nearby surfaces, including obstructions. Sample circles can overlap. These statistics provide a consistency check only.
- Of 87 elevated rail–street crossings, 65 had a dominant band and 60 passed the longitudinal checks. Two bands were too close to road level and three had insufficient continuous support. At Shinkansen way 211381294 the 3.52 m band above a 2.955 m road is one rejected observation. It remains visible in the raw section.
- The pilot has 683 supported positions along 38 railway ways. Summing consecutive supported positions gives about 1.63 km of railway observations and 8.67 km of street observations. Separate tracks and carriageways count separately. These distances measure coverage of source lines.

The figures use the original 13-source snapshot and four Tokyo laser sheets. Reselecting a smaller region can remove supporting neighbors. Newer OSM snapshots may change counts.

## Screening rules

1. Sample visible sections of an OSM way at intervals of at most 3 m. Keep source vertices. On elevated ways, also sample exact crossings with eligible streets. The viewer uses local east and north distance and keeps the distance from the way origin. A return to the selection after a section outside it starts a new run.
2. Exclude tunnels, covered ways and unresolved levels. For streets, interpolate the coincident LOD3 road triangles and require a unique elevation and source feature. A bridge-tagged street also needs a single deck elevation within 0.5 m of the road. A roadway match records supporting source IDs and counts. A sidewalk or median can still fall under the OSM line. Confirm the traffic class before driving.
3. On bridge-tagged railway ways, apply the [1.5 m circle test](POINT_CLOUD.md#central-bands-and-cache). Exclude building footprints and the 6 m neighborhood of intersections of elevated tracks. To suppress narrow clusters, require at least four band returns in each of three quadrants with absolute east and north offsets of at least 0.35 m. At an underlying modeled road, require a single road face and a band at least 2.5 m above it. This threshold filters ground-like returns. It does not estimate clearance.
4. Insert a gap at an abrupt elevation change. The display threshold is 0.30 m plus 20% of the horizontal step for streets, and 0.20 m plus 6% of the step for airborne profiles. Keep airborne runs of at least three observations spanning at least 4 m. Keep each observation only within 20 m along that run of a supported road comparison. This favors reviewing crossings over following the entire railway.
5. Preserve all rejected observations as gaps in the longitudinal display. The raw transverse section remains available for review. Never interpolate through a gap or use the visual offsets of schematic guides as input.

The thresholds above are heuristics for inspecting a specific pilot. The vertical references, epochs and independently classified track surfaces still need validation. No driving, navigation or clearance rule uses these results.

## Data returned to the viewer

For each street or rail feature, `profile` holds ordered samples as `[longitude, latitude, elevation_m_or_null, distance_m]`. A null elevation splits the trace. The `evidence` fields summarize the method, counts, rejection reasons, road matches, laser sheet IDs and optional street comparison. At elevated street crossings, `evidence.road_z_m` and `evidence.band_z_m` store the screened observations and `evidence.reason` explains the decision.

Use **Rail heights → Observed** to see the screened profile and its gaps. The [continuous preview](VIADUCTS.md#continuous-rail-profiles) retains the raw profile and crossing evidence separately. Reconstructed deck elevations never enter the screening algorithm.

The viewer processes © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [Tokyo / MLIT Project PLATEAU, Chiyoda FY2025](https://www.geospatial.jp/ckan/dataset/plateau-13101-chiyoda-ku-2025) and [Tokyo Metropolitan Government airborne survey data](POINT_CLOUD.md#credits). Reproduce the checks with the original cached files and the pilot bounds in `serve.py`. Run synthetic regressions from `tools/world-store` with `python3 -m unittest test_profiles test_rail_samples`.
