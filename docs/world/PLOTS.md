# Parcel outlines and agricultural land

[Desktop viewer](../../tools/world-store/README.md) · [Source research](RESEARCH.md)

**Keep three questions separate.** A registration map suggests how a site is subdivided. A land-use survey classifies its use. A photograph or a separate seasonal source may show what is growing there. A parcel outline cannot establish ownership, fences, public access or a building entrance.

## Check the pilot

Choose **Locate**, then **Akihabara** or **Hachioji** to load the exact windows below. Counts below use the listed west, south, east and north coordinates. A shape qualifies when its bounding box touches the window.

| Selection | Bounds in degrees | Public-coordinate parcels | PLATEAU agricultural fragments |
| --- | --- | ---: | ---: |
| Akihabara | 139.76824, 35.69535, 139.77376, 35.69985 | 38 | 0 |
| Hachioji, center 35.6361° N, 139.4036° E | 139.40084, 35.63385, 139.40636, 35.63835 | 219 | 7 paddy, 28 upland |

These are results from the December 20, 2026 cache. Missing coverage is common. A road can cut across a parcel, and adjacent polygons from different surveys can disagree. The viewer uses exterior rings only and can fill internal holes.

## Automatic sources

- The selection center goes to the [Geospatial Information Authority of Japan](https://maps.gsi.go.jp/help/termsofuse.html) reverse geocoder for a municipality code. The cache retains only the center and code. Selecting a new center in a neighboring municipality adds its data. Offline queries include all previously indexed shapes intersecting the window.
- The [Ministry of Justice registration map](https://www.moj.go.jp/MINJI/minji05_00494.html) is processed by AIGID. The [Chiyoda](https://www.geospatial.jp/ckan/dataset/aigid-moj-13101) and [Hachioji](https://www.geospatial.jp/ckan/dataset/aigid-moj-13201) CKAN resources used here list CC BY and the 2026 release. The importer chooses the newest matching public-coordinate GeoJSON and requires the public-coordinate flag on each feature. The catalog year may differ from the layer name or survey year. Treat the geographic coordinates as longitude and latitude for preview. Keep the [provider credit and processing notice](https://front.geospatial.jp/faq/). Only the geometry, municipality code and a hash of the sheet and feature identifiers enter the parcel index. No owner, address or contact fields are exposed.
- The municipal [PLATEAU land-use survey](https://www.mlit.go.jp/plateau/learning/tpc21-1/) is processed from [vector tiles](https://docs.plateauview.mlit.go.jp/api/rest/operations/datacatalogmvtspectilejsonjson/) using the [PLATEAU terms](https://www.mlit.go.jp/plateau/site-policy/). Both pilot municipalities used FY2025 releases. The [land-use codes](https://www.mlit.go.jp/plateaudocument/toc4/toc4_08/toc4_08_04/toc4_08_04_01/Common_landUseType_xml/) are 201 for paddy land, 202 for upland agriculture including orchards and livestock sites, and 260 for undifferentiated agricultural land. A paddy classification leaves flooding, season and current crop unknown. A [tile fragment](https://github.com/mapbox/vector-tile-spec/tree/master/2.1) carries the tile key and GML ID. The viewer clips buffers to tile edges. A field spanning multiple tiles may produce multiple selectable parts.

The local `plots/index.sqlite3` holds normalized outlines in an R*Tree and source records with URL, credit, version, date and SHA-256 of the decoded response. The original HTTP bodies are transient. This side index is separate from `world_store.py manifest`. Snapshot the index with the rest of the private store while the server is stopped. Use a separate store for a newer release.

One online selection requests one central municipality and at most 16 land-use tiles. Each municipal GeoJSON is limited to 48 MiB and each tile to 4 MiB, with an overall 80 MiB decoded transfer budget and a 90-second soft deadline. A provider failure leaves the other indexed sources usable. A view is limited to 5,000 plot records. Narrow the rectangle if the viewer reports truncation.

## Local MAFF field snapshots

The [MAFF agricultural portal](https://www.maff.go.jp/j/tokei/porigon/) links separate dataset and portal conditions. Its current terms PDFs returned HTTP 403 during the pilot. The tool leaves automatic MAFF downloads disabled. The automatic field examples above come from PLATEAU.

For an already cleared [MAFF extract](https://www.maff.go.jp/j/tokei/census/shuraku_data/attach/pdf/index-15.pdf), supply geographic GeoJSON in longitude and latitude order with `polygon_uuid` and `land_type` (100 for paddy and 200 for upland). Record the actual version and license. Keep the source file, terms, attribution and any required notices outside Git. Use a dedicated store to compare overlapping snapshots.

```sh
python3 tools/world-store/plots.py --store "$JH_WORLD_STORE" \
  --maff "$MAFF_GEOJSON" --version "$MAFF_VERSION" --license "$MAFF_LICENSE"
```

Reload the selection to read the indexed fields. Synthetic fixtures exercise local MAFF handling. No MAFF data was downloaded for this pilot.
