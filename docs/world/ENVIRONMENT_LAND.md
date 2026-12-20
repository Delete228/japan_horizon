# Terrain, land use and planting

[Stage 4](ROADMAP.md) · [Terrain and tree evidence](LANDSCAPE.md) · [Parcels and fields](PLOTS.md) · [Generator contract](../art/WORLD_GENERATOR_SPEC.md#environment)

[environment_land.py](../../tools/world-store/environment_land.py) turns a pinned selection into a desktop preview. A rebuild reads the selection in memory without network access. All map data, including derived geometry, stays in the private store. Retain the original source attributions, versions, license records and review flags.

## Reading the preview

Each item refers to its input feature by index. The environment compiler also stores the stable source owner. Coordinates in `points_m` are local east, local north and **absolute source elevation** in meters. Polygons repeat the first point at the end. A source feature can produce several pieces. Count distinct owners to count source objects.

| Kind | Geometry | Meaning |
| --- | --- | --- |
| `water` | Polygon | Source face clipped to the selection. Use a declared river, canal, lake, sea or irrigation class when available. Japanese name endings 川, 運河 and 湖 supply river, canal and lake hints. Unclassified water stays visible. |
| `shore` | Line | Original face edges with a single occurrence, clipped to the selection. Shared triangle edges and cuts along the window boundary produce no banks. |
| `field` | Polygon | Surveyed paddy or upland class, explicitly mapped orchard or unknown agriculture. Keep the source crop tag when available. The current season and flooding stay unknown. |
| `crop_row` | Line | Generated parallel planting marks, spaced 2.5 m apart in a paddy, an upland field or a field explicitly tagged for rice. The preview makes no claim about actual planting dates, direction or yield. |
| `vegetation` | Polygon | Ground cover, including grass, woodland, gardens, parks and scrub. A typed canopy requires leaf form and cycle, an explicit mixed tag or bamboo evidence. Keep `unknown` where evidence is missing. |
| `lot` | Polygon | A proposed yard, industrial forecourt or parking area. A mapped surface parking point outside a building proposes one 2.5 × 5 m bay before masking. |
| `tree`, `shrub` | Point | Root position, `height_m` and `crown_m` diameter. Reported trees carry flags when size defaults were needed. Generated plants use separate keys for placement and size. |

**Evidence.** A reported tree keeps its source position. The Tokyo inventory takes precedence over a possible OSM duplicate in this preview. Source trees obscured by a building, water or a transport strip remain available in the original data. A derived shape follows input evidence with clipping or terrain sampling. Generated geometry represents an editable design proposal.

## Placement rules

1. Use the same GSI pixel centers and terrain triangles as the viewer. Estimate `slope_deg` from paired east–west and north–south samples centered on a patch, one grid spacing apart. Leave the slope empty when sampling fails. Terrain underneath a bridge remains independent of the deck.
2. Water levels are terrain proxies. Over a GSI gap, water and shore vertices share the lower decile of available face vertex elevations for that water body. A missing level falls back to the viewer base. The same base supplies missing ground under other surfaces. `params.ground = preview` identifies fallback geometry and `missing_terrain` is recorded once per affected feature. Generated trees and shrubs require a valid ground sample.
3. Reserve building footprints, surface transport centerlines expanded to their working widths and water. Reserve entire road polygons for generated planting and lots. Mapped grass can occupy verges outside the carriageway. Keep the watercourse beneath bridges. Elevated alignments conservatively reserve their plan area for vegetation.
4. Subtract the union of obstacles from each area. Horizontal strips split at boundary crossings and respect the even–odd rule for supplied rings. Broad strips subdivide for terrain sampling. Use specific fields before generic farmland, vegetation before parcel hints and specific mapped covers before generic park cover. Missing rings in source imports cannot be recovered here.
5. A parcel alone cannot identify its use, an owner or legal access. Generate the remaining yard or forecourt only when all its matched building hints agree. The [building mappings](BUILDING_RECORDS.md) supply the use classes. A parking entrance alone supplies no bay. The preview creates no vehicle connection.
6. Place generated plants on a geographic lattice with nominal spacing of 3 m in scrub, 7 m in woods and orchards, or 13 m in parks and gardens. Use the world key, source ID and geographic slot for reproducible variation. A large stand selects a more widely spaced subset of the same slots. A change in worker or input order leaves the plan intact. The shared environment checks can remove further plants near entrances, piers and props.

The limit of 12,000 land items per selection bounds the desktop preview. When reached, `land_preview_limit` marks the last retained item. An incomplete or estimated patch requires review before final assembly. This pass supplies no collision mesh, legal boundaries, hydrological simulation or approved game assets.

## Offline checks

The pinned pilot selections described in the [source notes](LANDSCAPE.md) and [field notes](PLOTS.md) illustrate coverage differences. Akihabara retains the eight grass outlines and a river. In Hachioji seven paddy and 27 upland fragments intersect the selection after clipping. The remaining upland fragment starts just east of the window. Source fragments, visual strips and individual farms have different counts.

Run the synthetic coverage, clipping, mask, slope and replay checks from the repository root.

```sh
python3 -B -m unittest discover -s tools/world-store -p 'test_environment_land.py' -v
```
