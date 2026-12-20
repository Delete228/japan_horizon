# Terrain, vegetation and street trees

[World viewer](../../tools/world-store/README.md) · [Source plan](RESEARCH.md) · [Airborne sections](POINT_CLOUD.md)

The viewer reads a ground grid, tree points and land cover separately. A ground sample can lie under a bridge or be missing over a river. Road and rail elevations must come from their own evidence. Use the terrain to check the surrounding grade and locate gaps.

## Test windows

Measurements below use local source snapshots retrieved on December 20, 2026. Bounds are west, south, east, north in degrees. Polygon counts include closed ways whose envelopes touch the selection.

| Window | Bounds | GSI DEM5A sample elevations | Land cover and street trees |
| --- | --- | --- | --- |
| Akihabara | 139.76824, 35.69535, 139.77376, 35.69985 | 16,209 valid of 17,161, −0.42 to 11.99 m | 214 Tokyo trees with height and species, 144 with crown spread. OSM has 30 tree points, eight grass outlines, a park and a scrub area. Three OSM tree points have a single possible match in the Tokyo inventory. |
| Ueno | 139.7694, 35.7135, 139.7751, 35.7171 | 13,796 valid of 14,310, 4.20 to 23.13 m | 28 OSM woods including 17 tagged broadleaved, one forest, one grass outline, one garden and 32 trees. Fourteen tree points have leaf cycle tags. |
| Koshino, Hachioji | 139.40084, 35.63385, 139.40636, 35.63835 | 17,103 valid of 17,161, 80.21 to 136.47 m | One OSM wood and one park. See the [field and parcel sources](PLOTS.md) for agricultural evidence. |
| Rural comparison | 139.38910, 35.60709, 139.39462, 35.61159 | 16,565 valid of 17,161, 132.51 to 171.23 m | Eight OSM farmland outlines and 17 vegetation areas. Farmland alone cannot identify a paddy. |

At 35.69853908° N, 139.77119919° E on Chuo-dori Avenue the nearest GSI sample is 3.47 m. Interpolating on the terrain triangle gives 3.53 m. PLATEAU's road triangle gives 3.59 m at the same point. The difference is specific to the source surfaces, resolutions and vertical references. At 35.697132° N, 139.770965° E on Manseibashi the DEM has no sample. Do not fill that gap with the bridge height.

## Reading the data

- **Ground.** The [Geospatial Information Authority of Japan](https://maps.gsi.go.jp/development/ichiran.html) publishes smoothed elevations as tiles. The viewer decodes [signed RGB heights in centimeters](https://maps.gsi.go.jp/development/demtile.html), preserving negative heights, zero and missing values independently. It requests DEM5A, 5B and 5C in order at zoom 15. If the requested portion of a tile has no valid samples, the final fallback is DEM10B at zoom 14. A coarser sample can appear at several grid nodes. A partially valid tile retains gaps. Pixel centers bracket the rectangle. The output grid advances east within each row and south between rows. Around Akihabara the zoom 15 display grid spacing is about 3.88 m. It gives no guarantee of measurement accuracy.
- **3D mesh.** Each visible face uses three valid samples. The height lookup and the renderer use the same diagonal and linear interpolation. Only the displayed geometry subtracts the local scene origin. The [2025 elevation revision](https://www.gsi.go.jp/kibanjoho/hyoko2024rev-QA.html) and differing survey epochs need review before merging vertical data. Check [GSI terms](https://www.gsi.go.jp/kikakuchousei/kikakuchousei40182.html) and any applicable approval requirements before redistributing survey outputs.
- **Street trees.** The [Tokyo Metropolitan Government, Bureau of Urban Development](https://catalog.data.metro.tokyo.lg.jp/dataset/t000008d2000000024) lists the [street tree ZIP](https://data.storage.data.metro.tokyo.lg.jp/toshiseibi/02_gairoju.zip) under CC BY. Only the individual point table from metropolitan roads in the 23 wards is used. The viewer converts JGD2011 Japan Zone IX coordinates to longitude and latitude, clips them and reads species, height, crown spread and trunk circumference where recorded. The [publisher's notes](https://data.storage.data.metro.tokyo.lg.jp/toshiseibi/green_chuui.pdf) describe incomplete coverage and approximate locations. The Tama route layer cannot supply individual positions.
- **Land cover.** © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). A buffered Overpass query selects individual trees and closed outlines. Tags for woodland, forest, scrub, grass, gardens, parks, agriculture, species and leaf cycle are retained where present. Multipart relations, holes and polygons wholly enclosing the query without a vertex inside can be missed. A park boundary may contain buildings, hard surfaces and open water. A single Tokyo tree within 1.5 m of a mapped tree is flagged as a possible match. Proximity cannot establish identity.
- **Tree display.** Unspecified dimensions use a 5.5 m preview height, a crown diameter of 64% of tree height capped at 7 m, and a trunk radius of 1.7% of height. Tree placement falls back to the scene base where terrain is missing. These visual defaults stay outside the source records.

## Cache and regression checks

The private `landscape/` directory holds bounded source responses and JSON records with URLs, retrieval dates, credits and SHA-256 hashes. The Tokyo archive has a pinned release digest. Changing releases requires checking the point table, projection, field names and terms. The viewer reuses covering OSM snapshots, retries missing GSI tiles after 24 hours and skips all network access offline. Keep these snapshots and generated maps outside Git and game packages.

```sh
python3 -m unittest discover -s tools/world-store -p 'test_landscape.py' -v
node tools/world-store/test_terrain.js
```
