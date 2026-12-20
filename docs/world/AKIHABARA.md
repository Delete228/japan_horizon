# Akihabara source check

December 20, 2026 · [Sources and proposed workflow](RESEARCH.md) · [Manseibashi drive](../../CONCEPT.md#a-drive-by-manseibashi)

**Test window.** Roughly 500 × 500 m around Manseibashi, centered at 35.69760° N, 139.77100° E. South, west, north and east bounds in degrees were `35.69535, 139.76824, 35.69985, 139.77376`. The building and road selection methods differ. This measures what the inputs can supply before matching them. It does not establish the completeness of either map.

## What a generator can use immediately

| In the window | Result | First action |
| --- | --- | --- |
| Selected buildings | 428 with ground geometry out of 428 | Use the LOD2 ground polygons for the base. Validate holes and overhangs before creating collision outlines. |
| Positive height / valid above-ground floor count / known use | 417 / 389 / 390 | 387 have all three. Check the other 41 against the solid and nearby ground before requesting a photo. |
| First-floor use | 0 of 428 | Keep reported use separate from generated occupants. Check prominent corners first. |
| OSM roads with surface / lanes / width tags | 139 / 83 / 4 out of 156 ways | Measure carriageway width from road polygons. Only 3 ways have a `turn:lanes` or directional equivalent. |
| Surface by approximate centerline length | 7.47 km asphalt, 0.62 km generic paved, 0.16 km paving stones, 0.77 km unknown | Sample a rural road separately. This window has no explicitly unpaved way. |

## PLATEAU coverage changes within a short drive

Japan Horizon counted records in the [Tokyo Metropolitan Government and MLIT Project PLATEAU Chiyoda FY2025 release](https://www.geospatial.jp/ckan/dataset/plateau-13101-chiyoda-ku-2025) under the [PLATEAU terms](https://www.mlit.go.jp/plateau/site-policy/). These are our calculations. We read the eight CityGML members for the two meshes from the [v5 archive](https://assets.cms.plateau.reearth.io/assets/5d/dc07c5-ace7-465a-9c99-53f6d78f6164/13101_chiyoda-ku_pref_2025_citygml_1_op.zip) by HTTP range and verified each member against its ZIP CRC. Archive ETag `4cd89e3a1e45415b7f2b960b0784852d`. Both columns below cover entire files, **outside the test window as well**.

| Record or condition | 53394631 | 53394641 |
| --- | ---: | ---: |
| Buildings | 2,505 | 3,314 |
| Positive `measuredHeight` | 2,445 | 3,232 |
| Known `storeysAboveGround` | 2,270 | 3,099 |
| Known `usage` | 2,277 | 3,106 |
| LOD2 solid with ground geometry | 2,501 | 1,736 |
| `groundFloorUsage` | 0 | 0 |
| Roads | 1,205 | 1,271 |
| Roads with LOD3 geometry | 1,186 | 248 |
| Traffic areas with `surfaceMaterial` | 0 of 4,065 | 0 of 1,722 |
| Bridge objects | 12 | 2 |
| Crosswalk / stop line / lane boundary objects | 19 / 18 / 9 | 32 / 32 / 29 |

- Count top-level members once. Count road LOD on the parent road. Its component surfaces can repeat the same LOD. Feature counts are sensitive to segmentation. The fraction of roads with LOD3 falls from 98.4% to 19.5% by **record count**. [LOD3.0](https://www.mlit.go.jp/plateaudocument02/tocD/tocD_02/_007b6849-33c2-5206-74a3-025bfbf0bdcd/) still lacks lane separation.
- Check each release’s code lists. In this sample exclude height `-9999`, floor count `9999` and unknown use `461`. The building survey year field contains `2021` or `0001`. Treat the latter as unknown. Street furniture function codes `1110`, `1120` and `1030` label the three marking types above. Multiple pieces can describe one crossing.
- For the window count, select buildings by the midpoint of the bounding box of `lod0RoofEdge`. Read the declared EPSG:6697 tuples as latitude, longitude and height. All 5,819 have roof edges, none has `lod0FootPrint`. We found `GroundSurface` coordinates in 4,237. A roof edge can extend over the sidewalk.
- The [CityGML catalog](https://docs.plateauview.mlit.go.jp/datasets/citygml/) returned multiple municipalities for this mesh search. Filter by publisher and year, then deduplicate overlapping releases. Check neighboring municipalities for gaps. The [official MCP server](https://docs.plateauview.mlit.go.jp/mcp/overview/) also offers feature and attribute queries. For bulk work, pin the actual files.

This metadata check needs only curl and jq. It returned the eight expected rows in the pilot. The catalog is live.

```sh
curl -fsS --max-time 30 \
  'https://api.plateauview.mlit.go.jp/datacatalog/citygml/m:53394631,53394641' |
jq -ce '.cities[] | select(.cityCode=="13101" and .year==2025) |
  .files | (.bldg[], .tran[], .brid[], .frn[]) |
  {file:(.url|split("/")|last),features,lod1,lod2,lod3}'
```

## Road sample

We clipped and aggregated © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) data under the [ODbL](https://opendatacommons.org/licenses/odbl/1-0/). The [Overpass](https://wiki.openstreetmap.org/wiki/Overpass_API) query below ran on the VK Maps instance with OSM base time `2026-12-20T00:19:45Z`. Prefer a pinned [Kanto extract](https://download.geofabrik.de/asia/japan/kanto.html) for future work. Two other endpoints were unavailable. Check content even on HTTP 200.

```text
[out:json][timeout:25];
way["highway"~"^(motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|service|track|road|motorway_link|trunk_link|primary_link|secondary_link|tertiary_link)$"]
  (35.69535,139.76824,35.69985,139.77376);
out geom;
```

Count ways with a node inside the box, including service roads and restricted ways. This can miss a long segment with both ends outside. Clip each returned segment to the box. Approximate local distance with 90,500 m per degree longitude and 110,950 m per degree latitude. Count separate carriageways separately. Of about 9.01 km, 91.5% carried a `surface` tag, 52.7% had `lanes` and 3.8% had `width`. Lengths are rounded independently. No restriction relations or graph connectivity were tested here.

## One call for nearby photo candidates

A [Commons geosearch](https://commons.wikimedia.org/wiki/Commons:Search_by_location) within 100 m returned the requested limit of 50 file records. This smaller [image metadata query](https://www.mediawiki.org/wiki/API:Imageinfo) supplied five preview links with CC BY-SA 3.0 or 4.0 labels and dates spanning 2009–2025. Coordinates can identify where a photographer stood or what they photographed. No photograph was downloaded or matched to a facade.

```sh
curl -fsSG --max-time 30 \
  -A 'JapanHorizonResearch/0.1 (https://github.com/Delete228/japan_horizon)' \
  --data 'action=query&format=json&generator=geosearch&ggsnamespace=6' \
  --data 'ggsradius=100&ggslimit=5&prop=imageinfo&iiurlwidth=640' \
  --data-urlencode 'ggscoord=35.6976|139.7710' \
  --data-urlencode 'iiprop=extmetadata|url' \
  --data-urlencode 'iiextmetadatafilter=DateTimeOriginal|LicenseShortName|LicenseUrl|Artist' \
  'https://commons.wikimedia.org/w/api.php' |
jq -ce '.query.pages[] | .imageinfo[0] as $i |
  {id:.pageid, page:$i.descriptionurl, preview:$i.thumburl,
   license:$i.extmetadata.LicenseShortName.value,
   date:($i.extmetadata.DateTimeOriginal.value // "" | split("<")[0])}'
```

The date is a display hint that can contain markup. Retain the full source metadata including creator and license URL for review. Check the original file page, rights, view direction and date before selecting an image. Treat external text as untrusted. A missing or obscured view should return `unknown`. Reuse one authorized view for several visible objects.

## Next comparison

Measure the same fields around one quiet street in [Asakusa, Taito](https://search.ckan.jp/datasets/www.geospatial.jp__ckan__dataset:plateau-13106-taito-ku-2025) and a suburban road after confirming the municipality in Chiba. The [Taito index](https://assets.cms.plateau.reearth.io/assets/43/50a39a-05e3-424b-908a-6eb6cb816eb9/13106_indexmap_op.pdf) lists only 2.68 km of LOD3 roads. [Chiba City FY2024](https://search.ckan.jp/datasets/www.geospatial.jp__ckan__dataset:plateau-12100-chiba-shi-2024) lists LOD1 roads. Measure how many joins, heights and turns need manual review before committing to a connected route.
