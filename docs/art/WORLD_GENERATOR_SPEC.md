# World generator specification · v1

[Art direction](../../ART_DIRECTION.md) · [Artist guide](../../ART_GUIDE.md) · [Shared library decision](DECISIONS.md#ad-002) · [Building anatomy](../../CONCEPT.md#anatomy-of-a-building) · [World compiler](../../ARCHITECTURE.md#builder)

**Authoring contract for the desktop world builder.** The builder takes stable, surveyed objects and approved edits. It selects a building recipe or a reusable model, assembles transport structures and fills in the neighborhood. It checks the whole site before baking. The game loads the result offline.

This document defines the first kit and its input format. The [offline building tool and studio](../../tools/world-builder/README.md) implement the building kit, transport and landscape scenes, and [offline district review](authoring/README.md#review-a-district). The map producer supplies solved geometry, source evidence and transforms. The [fictional practice map](../../ART_GUIDE.md#practice-map-buildings) uses twelve models generated from synthetic building fixtures. The [starter importer](../../crates/art/src/lib.rs) includes seventeen kit textures as named slots. Surveyed map integration remains separate.

## Start here

[Building record](#record) · [24 styles](#styles) · [Construction modes](#dispatch) · [Modules](#modules) · [85 appearance settings](#traits) · [Geometry](#geometry) · [Seed](#choices) · [Fixtures](#examples) · [Scene](#scene) · [Transport](#register) · [Landscape](#environment) · [Outputs](#output) · [Checks](#checks)

**Next implementation.** The [district handoff](authoring/README.md) assigns the [building](authoring/BUILDINGS.md) and [transport](authoring/STRUCTURES.md) changes. It defines the proposed [authoring project](authoring/PROJECTS.md) around the existing edit and scene records. The [map handoff](authoring/MAP_HANDOFF.md) identifies generated inputs and private storage. The proposed extensions do not change the current v1 readers.

**First implementation order.** Start with one registry and a local test scene. Build the three building generators against the same input records as the art team. Next, run a street under a rail bridge and a footbridge. Then assemble a multilevel interchange and complete the surrounding terrain and streetscape. An object keeps its ID when its method of construction changes.

| If you are working on… | First deliverable |
|---|---|
| Textures and models | Use [the kit paths](#files) and [module sheet](#modules). Start with the narrow shop, house and temple sets. Build reusable pieces at their stated size. |
| Source matching | Produce [one record per building](#record). Keep the identity, measured shell, occupancy, style and construction method separate. |
| Generators | Implement the [dispatch rules](#dispatch), [geometry](#geometry) and [stable choices](#choices). Check the [worked examples](#examples) before adding variants. |
| Building Studio and facade art | Pair the [synthetic site and appearance settings](#traits). Keep the plain building input compatible. |
| Roads and structures | Use the [shared transport geometry](#scene) and the [generator register](#register). A bridge, its deck traffic and the junction below have different owners. |
| Landscape | Use the same object IDs, terrain patches and reservation volumes as transport. See the [environment generators](#environment). |
| A particular site | Use a reviewed edit against its building ID. A fixed temple can appear in many districts. A landmark replaces one building, including all of its parts. |
| Integration | Run the [acceptance cases](#checks) against the same pinned kit and input revisions. |

**Building kit.** There are 24 style presets, four building generators, four construction modes, 67 PNG sources and 36 reusable modules at kit revision 3. The same registry includes 17 scene generators. A separate test uses 50 temple models. Start with the small kit in [section 5](#modules). Styles are art presets for this game. They do not classify ownership, religion, structural safety or actual tenants.

**World kit.** There are 20 generator contracts in total. The 17 [other generators](#register) share the same registry, material IDs, variation keys, validation and output format. Their module inventory is separate from the building counts. The format describes a compiler interface. It does not promise complete real-world coverage.

<a id="files"></a>
## 1. Where files live

Keep the original `art/buildings/electric/`, `old_town/`, `rural/`, [palettes](../../art/styles) and [shared materials](../../art/materials) intact. Reserve the following **new** paths. All paths below are repository-relative unless marked private.

```text
art/world/kit/v1/
  catalog.toml
  styles/<style>.toml
  materials/<material>/albedo.png
  modules/<module>/module.toml
  modules/<module>/{near,mid}.glb
  modules/<module>/shape.toml
  models/<model>/model.toml
  models/<model>/{near,mid,far}.glb
  pools/<pool>.toml
  landmarks/<model>/model.toml
  landmarks/<model>/{near,mid,far}.glb
  generators/<generator>.toml
  source/<asset_kind>/<id>/...
tools/world-builder/generators/<generator>/
tools/world-builder/fixtures/{buildings,scenes}/<case>.json
```

- **Art owns** editable originals, texture scale, modules, palettes, whole models, sockets, model bounds, LODs and style presets. Keep layered or procedural authoring files under `source/` when the PNG, GLB or TOML alone cannot reproduce the work. Use `asset_kind` = `materials`, `modules`, `models` or `landmarks`. Record the author, source path, license, changes and redistribution terms in [credits](../../art/CREDITS.md). Use original brands and reviewed Japanese lettering.
- **World tools own** source matching, input validation, transforms, stable selection, placement, geometry algorithms, collision proxies, compilation and synthetic fixtures. **Both teams review** generator parameter changes, anchors and module interfaces. A generator descriptor is data. Its implementation is trusted, versioned desktop code under `tools/world-builder/`. Site records cannot specify script paths, executable plugins, network calls or arbitrary expressions.
- **Private world store**, outside Git, uses `<store>/buildings/v1/` with `sites/<id>.json`, `evidence/<id>.json`, `edits/<id>.json`, `build.json` and `resolved/<id>.json`. Keep licensed source data, local site associations and compiled district packs out of this repository. Commit only synthetic inputs and cleared artwork. Never derive an asset path from an external place name.
- Use UTF-8 JSON for site data and UTF-8 TOML for reusable catalog data. Use lowercase ASCII IDs matching `[a-z][a-z0-9_]{0,62}` within each namespace. A key used only for variation matches `[a-z0-9_]{1,64}`. No path components in IDs. Lowercase extensions, case-sensitive matches and forward slashes. Reject duplicates, unknown fields, non-finite numbers, explicit nulls and unresolved references. Omit optional fields to apply their stated defaults. No implicit unit conversions.

### Catalog and version boundary

`catalog.toml` is an explicit allowlist. Required fields are `schema = "jh.kit.v1"`, `revision` (positive integer) and distinct arrays of IDs named `styles`, `materials`, `modules`, `models`, `pools`, `landmarks` and `generators`. Each entry resolves to the corresponding path above. Unlisted drafts do not participate. Never reuse an ID for a different meaning. A breaking contract needs a new schema or generator ID.

The private `build.json` fixes `schema = "jh.build.v1"`, `world_key` (variation key), `kit_revision`, `builder_version`, `target`, `grid_revision` and `inputs`. Versions and target are nonempty ASCII strings except integer `kit_revision`. `inputs` maps logical input names to lowercase SHA-256 hex digests of exact bytes, including source snapshots, grid transforms, algorithms, catalog, referenced assets, presets, site records and accepted edits. Freeze tool versions and rounding policy. Keep clocks and logs outside reproducible files. Changes invalidate only dependent work.

The desktop [map preview](../world/ENVIRONMENT.md) exports a subset of these site inputs. Its [appearance settings and approved reference profiles](../world/BUILDING_TRAITS.md) travel beside the site. Keep the preview manifest `draft.json` separate from the release manifest `build.json`. Only fields listed in section 5 can enter the kit's `appearance` object.

The `jh-art check`, `view`, `bake` and hot reload paths only use kit textures explicitly listed in the starter importer. The current [GLB loader](../../crates/art/src/author/glb.rs) has prop and car bounds. Use a dedicated building importer for full-size models. Do not shrink a temple to fit the car preview.

<a id="record"></a>
## 2. One building record

A JSON file describes one stable building, even if it crosses several cells. Required fields have no default. Distances are decimal meters with up to three fractional digits. Normalize them once to integer millimeters. Angles use decimal degrees with up to three fractional digits. Round newly derived lengths to the nearest millimeter, ties away from zero. Use 64-bit precision for transforms and validate geometry again after rounding.

| Field | Type and rule |
|---|---|
| `schema` | Required literal `"jh.building.v1"`. |
| `id` | Required stable building ID from the world registry. Keep it across source refreshes. Source IDs, coordinates and chunk numbers are unsuitable identities. |
| `grid` | Required grid ID. The pinned grid record supplies the global origin, tangent basis, horizontal reference and vertical datum. |
| `anchor_m` | Required `[east,north,up]` in the grid. Up is the architectural base relative to the grid origin. Terrain matching happens before assembly. |
| `yaw_deg` | Required angle in `[0,360)`, clockwise from north to the building's local depth axis. |
| `style` | Required preset ID from section 3. The same style may serve different uses. |
| `district` | One of `electric`, `old_town`, `rural`. Default from the style. This selects colors and sign character. |
| `use` | Required use code below, including `unknown`. |
| `era` | `unknown` (default), `pre_1945`, `1945_1979`, `1980_1999`, `2000_2019` or `2020_plus`. |
| `structure` | `unknown` (default), `timber`, `steel`, `reinforced_concrete`, `steel_concrete`, `masonry` or `other`. |
| `tags` | Zero or more distinct flags from `corner`, `arcade`, `party_wall`, `vacant`, `historic`, `station_front`, `roadside`, `landmark`. Default `[]`. Hints never override geometry or select a building religion. |
| `generation_key` | Variation key, default `"0"`. Change this to request a different drawing of choices for this building only. A different key can pick the same asset. |
| `parts` | Required nonempty array of sections as defined below. Part IDs are unique within the building. |
| `site` | Optional permitted horizontal envelope `{outer_m, holes_m?}` in building coordinates. Without it the part outlines and explicitly allowed projections set the limit. |
| `appearance` | Optional overrides in section 5. Absent means use the style and district. |
| `build` | Required tagged object in section 4. It selects exactly one construction route for all parts. |

**Use codes** — `unknown`, `mixed`, `home`, `apartments`, `office`, `retail`, `food`, `service`, `lodging`, `entertainment`, `education`, `health`, `civic`, `religious`, `transport`, `parking`, `industrial`, `storage`, `agriculture`, `vacant`. These describe activity. A former shop can be a home and retain its old facade.

### Part fields

| Field | Type and rule |
|---|---|
| `id` | Required stable local ID. Use `main` for a single volume. |
| `outer_m`, `holes_m` | One required exterior ring and an array of courtyard rings, default `[]`. See [section 6](#geometry). |
| `base_m` | Vertical offset from `anchor_m[2]` to the part floor, default `0`. Negative offsets are possible on slopes. |
| `height_m` | Positive total structural height from this part's base through its ridge or parapet. Exclude antennas and separate plant. Optional on input. Resolve from the selected model or the floor rules in section 6. Required in the result. |
| `floors` | Positive integer count above this part's base. Omit when unknown. `below_ground` is an optional nonnegative integer, default `0`, recorded separately and never extruded above ground. |
| `floor_heights_m` | Optional array of positive floor-to-floor heights listed bottom to top, including the last occupied floor to the roof spring line. Sets `floors` when missing. Otherwise lengths must match. |
| `roof` | One of `flat`, `gable`, `hip`, `mono`, `irimoya` or `sawtooth`. Default from the style for generated parts and from the asset for models. |
| `rise_m` | Nonnegative structural height above the last floor band. Includes the parapet on a flat roof. Default rules in section 6. |
| `faces` | Array of `{id,edge,role,clear_m?}`, default `[]`. A named face references one exterior edge by zero-based index. Unique edge and face ID per part. Role is `front`, `side`, `alley`, `party` or `rear`. At most one front. Unlisted edges are blank. `clear_m` is the permitted outward projection, default `0`. |
| `occupancy` | Optional array of `{from,to,use,tenant?,accent?}` with inclusive, nonoverlapping, one-based integer local floor ranges (`1 ≤ from ≤ to ≤ floors`). Resolve the count before checking occupancy. Floor 1 is the ground floor of a ground part. `to = floors` addresses the top. `tenant` is a fictional stable ID. `accent` is an explicit `#RRGGBB`. Default `[]`. |

A single-story building has one occupancy interval at most. Gaps inherit the overall use except `mixed` and `unknown`, which remain unresolved. Never assign a shop to a floor from proximity alone. Group repeated tenant plaques and signs by tenant ID. Reject conflicting explicit accents for the same tenant. Tenant records contain no personal or contact details.

### From survey fields to design decisions

| Evidence | Normalization |
|---|---|
| [PLATEAU building](https://www.mlit.go.jp/plateaudocument/toc4/toc4_02/toc4_02_03/toc4_02_03_01/_bldgbuilding/) ground surfaces, building parts, height and stories | Preserve source units and datum. Prefer a ground outline. Mark a roof edge used as a proxy. Reconcile the height reference with the chosen base before assigning `height_m`. Keep the outline and its parts from generating duplicate shells. |
| [PLATEAU detail attributes](https://www.mlit.go.jp/plateaudocument/toc4/toc4_02/toc4_02_03/toc4_02_03_02/_urobuildingdetailattribute/), municipal code lists and [OSM building parts](https://wiki.openstreetmap.org/wiki/Simple_3D_Buildings) | Decode use and structure using the pinned release. Keep conflicting values for review. Site-wide use, individual tenants, roof levels and occupied stories have distinct meanings. |
| LiDAR, permitted photos and the street graph | Test the roof silhouette, exposed entrances and visible faces. A scan return can be a tree or equipment. Use a verified entrance or the local road approach to assign a front. Leave inaccessible sides blank. |

Store `evidence/<id>.json` as a map from field paths such as `parts.main.height_m` to arrays of `{state,source,record,confidence}`. Use part and face IDs in paths. `state` is `reported`, `derived`, `generated`, `authored` or `unknown`. `source` identifies the pinned snapshot or rule, `record` its source key, and `confidence` is `high`, `medium`, `low` or `unknown`. Keep provenance, including the survey date, license and coordinate references, with the snapshot. Where the evidence is missing, record the uncertainty even if the scene needs an estimated value.

<a id="styles"></a>
## 3. The 24 style presets

Choose the silhouette first. A block can mix presets, and a city can reuse a style with another district palette. The table sets fallbacks for missing design inputs. These numbers are art choices for a first build, never survey facts. Floor count is a fallback. Bay width and floor height are nominal meters.

In the table, E = `electric`, O = `old_town`, R = `rural`. F = `facade_v1`, H = `hall_v1`, S = `span_v1`. Window numbers refer to the module sheet. For a style file, use the column values as `id`, `district`, `generator`, `floors`, `floor_m`, `bay_m`, `roof`, `wall` and `window`. Expand abbreviations and use the full module ID. The silhouette column is the artist brief.

| ID | District | Gen | Floors | Floor m | Bay m | Roof | Wall | Window | Silhouette and street cue |
|---|---|---|---:|---:|---:|---|---|---|---|
| `tile_house` | O | F | 2 | 2.9 | 1.8 | hip | plaster | 01 | Low eaves, tiled ridge, sheltered door |
| `siding_house` | R | F | 2 | 2.9 | 1.8 | gable | siding | 01 | Simple gable, light cladding, small upstairs balcony |
| `compact_house` | O | F | 3 | 2.8 | 1.5 | mono | siding | 01 | Narrow frontage, recessed entry, asymmetric roof |
| `farmhouse` | R | F | 1 | 3.2 | 1.8 | hip | slat | 04 | Broad roof above a low timber frontage |
| `row_house` | O | F | 2 | 2.8 | 1.8 | gable | plaster | 04 | Repeated narrow entrances, closed party walls |
| `timber_shop` | O | F | 2 | 3.0 | 1.8 | gable | slat | 04 | Lattice, projecting awning, shop below living space |
| `walkup` | O | F | 3 | 2.9 | 2.4 | flat | plaster | 01 | Small apartment block, external stair |
| `gallery_block` | R | F | 5 | 2.9 | 3.0 | flat | CONCRETE | 01 | Long access galleries, stair towers |
| `balcony_slab` | O | F | 8 | 3.0 | 3.0 | flat | tile | 01 | Continuous horizontal balcony bands |
| `residential_tower` | E | F | 20 | 3.1 | 3.0 | flat | tile | 02 | Deep corners, stacked balconies, visible crown |
| `shop_stack` | E | F | 6 | 3.3 | 2.4 | flat | tile | 02 | Narrow vertical sign, multiple tenants above a shop |
| `tile_office` | E | F | 7 | 3.5 | 2.4 | flat | tile | 02 | Regular punched windows, visible parapet |
| `glass_office` | E | F | 12 | 3.8 | 1.8 | flat | GLASS | 03 | Curtain wall rhythm and a tall lobby |
| `hotel_grid` | E | F | 9 | 3.1 | 2.1 | flat | brick | 02 | Repetitive small windows, entrance canopy |
| `corner_store` | R | F | 1 | 4.0 | 2.4 | flat | plaster | 03 | Wide transparent-looking front and fascia |
| `retail_box` | R | F | 2 | 4.5 | 3.0 | flat | clad | 03 | Broad sign band and blank side walls |
| `workshop` | R | S | 1 | 4.2 | 3.0 | gable | sheet | 02 | Shutter and a small office door |
| `warehouse` | R | S | 1 | 7.0 | 6.0 | gable | clad | 02 | Wide spans, repeated loading doors |
| `factory` | R | S | 1 | 6.0 | 5.0 | sawtooth | sheet | 02 | Repeated roof teeth and high window strip |
| `farm_shed` | R | S | 1 | 3.6 | 3.0 | mono | sheet | 01 | Shallow roof and large equipment opening |
| `school_bar` | O | F | 3 | 3.7 | 3.0 | flat | CONCRETE | 02 | Long classroom bands and end stair volumes |
| `civic_block` | O | F | 3 | 4.0 | 3.0 | flat | brick | 02 | Recessed entry and strong stone base |
| `temple_hall` | O | H | 1 | 4.5 | 3.0 | irimoya | slat | 04 | Symmetric posts, deep eaves and a hip-and-gable roof |
| `shrine_hall` | O | H | 1 | 3.6 | 2.4 | gable | slat | 04 | Raised timber body, steep gable and centered steps |

```toml
# art/world/kit/v1/styles/shop_stack.toml
id = "shop_stack"
district = "electric"
generator = "facade_v1"
floors = 6
floor_m = 3.3
bay_m = 2.4
roof = "flat"
wall = "tile"
window = "window_02"
```

Each style describes a single building within a site. Gates, towers, outbuildings and gardens have distinct object IDs. Resolve a religious subtype from explicit evidence or an accepted edit. An ambiguous site goes to review. Keep shrine and temple model pools separate.

<a id="dispatch"></a>
## 4. Choose how to build a building

`build` is a discriminated union. Use exactly one row. For an ordinary building, a producer can emit `{"mode":"generator","id":"default"}`. Resolve `default` to the style's generator ID and record the actual ID. A building can also select an explicit registered specialist independent of that default.

| `mode` | Other allowed fields | Behavior |
|---|---|---|
| `generator` | Required `id` and optional `params` object, default `{}` | Generate the parts with the selected versioned algorithm. Validate only its own parameter set. |
| `fixed` | Required `id` of a reusable model and optional `fit` | Always place exactly this immutable model. No randomization of its mesh, colors or modules. |
| `pool` | Required `id` of a collection, optional `fit` and `on_empty` | Filter by compatibility and physical fit first. Score surviving model IDs with the key in [section 7](#choices). |
| `landmark` | Required `id` of a landmark | Bind one hand-authored asset to this site. Exact fit only. Suppress every generic part, facade, prop and distant substitute for the same building. |

`fit` accepts `exact` (default) or `inside`. `on_empty` may contain one explicit `generator` build object. Without it, an empty eligible set is an error. A missing catalog entry, broken file, unsupported version or invalid explicit choice is always an error. Never replace a missing landmark with a random neighbor. An author can pin the chosen result by replacing the pool selection with `fixed` and the resolved model ID.

### Generator interface

A generator receives the validated building in local meters, resolved style, typed parameters, allowed modules, purpose-based choice function and a read-only context of terrain, neighboring envelopes, road and rail clearance volumes. It returns a list of placed meshes or module instances with transforms and material bindings, near/mid/far representations, separate collision volumes, bounds, entrance anchors, dependencies and diagnostics. It cannot move the road, change another building or select a different generator.

`generators/<id>.toml` contains `id`, `schema = "jh.generator.v1"`, `params_version = 1`, `shapes` (subset of `polygon` and `rectangle`), `roofs` and `slots` (module family IDs). For scene generators, `shapes` lists the consumed types from `port`, `run`, `patch`, `reserve`, `object` and `point`. Leave `roofs` empty. A generator without modules has an empty `slots` array. The following four building contracts fix the parameter names and limits. A new specialist ships its own versioned ID, descriptor, parameter table, fixtures and trusted implementation. Incompatible parameter changes require a new ID.

| Generator | Supported input | Allowed parameters with defaults |
|---|---|---|
| `facade_v1` | One or more polygon parts. Flat roofs support holes. Gable, hip and mono roofs require rectangular parts without holes. | `bay_m` in [1,6], default style bay. `margin_m` in [0,2], default 0.3. `entrance_bay` is `"center"` or a nonnegative zero-based integer, default `"center"`. |
| `arch_passage_v1` | Three aligned flat rectangles named `left`, `right` and `lintel` with a common depth, zero rise and no holes. The lintel spans both sides. | Required `spring_m` in [0.001, 10000]. The opening width in millimeters must be positive and even. The lintel base and side tops equal the spring height plus half the opening width. Use the [same 16 chords for all meshes and obstacles](authoring/BUILDINGS.md#obstacle-handoff). |
| `hall_v1` | One rectangular, single-story part with a front. Roof is gable, hip or irimoya. | `bays_x` odd integer 1–11, default 5. `bays_d` integer 1–9, default 3. `post_m` in [0.12,0.8], default 0.3. `eave_m` in [0,3], default 1.2. `platform_m` in [0,1.5], default 0.45. `column` = `column_01` or `column_02`, default `column_01`. |
| `span_v1` | One rectangular, single-story part with a front. Roof is gable, mono or sawtooth. | `spans` integer 1–24, default 3. `door_spans` distinct zero-based span indices, default `[0]`. `door_m` = `[width,height]`, each in [1,8], default `[2.4,2.6]`. |

```toml
# art/world/kit/v1/generators/hall_v1.toml
id = "hall_v1"
schema = "jh.generator.v1"
params_version = 1
shapes = ["rectangle"]
roofs = ["gable", "hip", "irimoya"]
slots = ["column", "beam", "eave", "door", "window"]
```

**Hall assembly.** Use the front edge as width W and perpendicular inward depth D. The foundation includes the platform and excludes the roof projection. Set the post center inset to half `post_m`. Divide the remaining widths `W − post_m` and `D − post_m` equally by `bays_x` and `bays_d`. Place perimeter posts once at each grid point, including each corner once. This gives `2 × (bays_x + bays_d)` posts. Center the entrance between the middle two front posts. Reserve at least 1.2 m of clear width there and positive gaps elsewhere. The platform occupies the bottom `platform_m` of the floor band. Columns rise from its top to a 0.24 m beam band just below the roof. Require at least 2 m clear below the beam. Extend the roof by `eave_m` on all four sides and validate the full projection. On a raised platform build a centered stair within the permitted entrance space. Use `ceil(platform_m / 0.18)` equal risers with 0.3 m of run per riser and 1.2 m overall width. This is a game mesh convention. Use an original timber or painted column set, never tenant signage by default.

**Span assembly.** Divide W into equal spans from the first front vertex. Run one roof section per span for sawtooth, otherwise use one roof over the whole part. Each selected door is centered in its span. Require at least 0.2 m of wall on either side and 0.3 m above the opening. Use one `shutter_01` panel for a 2.4 × 2.4 m opening. Otherwise build the door from `METAL` with horizontal slat lines every 0.1 m from the sill. Keep the truss and doors independent of the shopfront system.

**Unsupported shapes.** A rectangular part has four corners, no holes and perpendicular adjacent edges after normalization. Do not replace an L-shaped temple with its bounding box. Use a reviewed part split, a fitted fixed model or a deliberately selected polygon generator. Invalid dimensions or unplaceable required details block the object and return the field path.

### Whole models and collections

`models/<id>/model.toml` and `landmarks/<id>/model.toml` require `id`, `styles` (nonempty allowed style IDs), `bounds_m` (minimum and maximum XYZ triples in GLB space), `parts` and `entrances_m` (array of local XYZ triples). Each model part declares `id`, `outer_m`, `holes_m`, `base_m`, `height_m` and `roof` in the same convention as the site. Optional `floors` and `rise_m` describe known dimensions. Model files are `near.glb`, `mid.glb` and `far.glb`. Their shared origin and orientation must coincide. Collision uses the declared parts, with separately reviewed openings where required. A landmark has one active site binding. Multiple placements use a reusable model ID.

- Set the asset's local origin at the same point as the site's `anchor_m`. Apply only site translation and yaw. Unit scale, no mirroring, no stretching. Validate all LOD bounds including overhangs. An explicit appearance override applies only to generated buildings. Reject it for any whole-model route.
- **Exact** requires matching part IDs, base elevations, outer and courtyard boundaries after millimeter rounding. Compare rings modulo cyclic rotation with the specified winding. Every supplied height, rise, roof and story count must agree with its declared model value. A missing required model value disqualifies a candidate.
- **Inside** is an explicit allowance for an approximate shell. Require a site envelope and one part on each side. The model foundation must lie entirely inside the input part, outside its holes, at the same base. A supplied height is a ceiling. Supplied roof, rise and floor count still constrain selection. Reject this mode for an accepted exact foundation. Save the actual placed outline and height alongside the original search envelope. Validate entrances, full bounds and clearances again.
- Define a pool with `id` and a nonempty `members` array of distinct model IDs. The style must be allowed by the model. Test complete geometry against site boundaries, shared walls, required approaches and protected road volumes before scoring. No model can alter its own eligibility through a random choice.

```toml
# art/world/kit/v1/pools/temple_small.toml
id = "temple_small"
members = ["temple_01", "temple_02", "temple_03"]
```

A designer can also produce 50 models with `hall_v1` offline. Freeze each accepted output as an ordinary reusable model with its input record, generator version, seed and source credits under `source/models/<id>/`. A pool of these frozen models stays constant when the hall algorithm changes. Rebuilding the collection is an explicit kit revision.

<a id="modules"></a>
## 5. Asset sheet for the designer

Start with muted daylight colors, simple silhouettes and low-resolution surfaces. Model steps, eaves, balconies and awnings that change the outline. Paint frames, seals, product shapes, vents and small fittings. Test whether a driver can recognize the district with all sign text hidden.

### Material budget

Create **eight seamless materials** named `plaster`, `tile`, `siding`, `brick`, `slat`, `clad`, `ceramic` and `sheet`. Each `albedo.png` covers a 2 × 2 m repeat. `tile` is facade tile and `ceramic` is roof tile. Orient vertical slats and horizontal siding consistently. Add **14 panel PNGs** named by their exact module IDs below, one image per panel, covering the entire face once. These 22 base images remain available without a profile. Reference existing `CONCRETE`, `GLASS`, `WOOD`, `METAL` and `ROOF` slots directly. `SOLID` is the reserved flat-color token. Uppercase slot tokens are reserved and exempt from the ID rule.

Use single-frame RGB8 or fully opaque RGBA8 PNGs within the [artist guide limits](../../ART_GUIDE.md#materials-and-districts). Start with 256² repeats and 256 pixels on the longer side of a panel, preserving its aspect ratio to the nearest pixel. Use 256 × 64 for `sign_01`. Keep a light neutral base for tinting. Paint the appearance of glazing on an opaque surface. No baked brand names on reusable walls. Preserve the base color texture without directional shadows from neighboring objects.

Keep tiling materials in separate mipmapped layers. An optional future build step can pack unique decals using per-mip edge padding. Author separate images regardless. At 256² RGBA8 with full mips, 22 additional layers would use about 7.33 MiB. The [design brief](../../art/AGENTS.md#fitting-a-large-city-on-thor) suggests a 32 MiB shared set and 16–32 MiB for all visible district additions as trial targets. These are estimates. Measure the complete scene on the target hardware.

Kit revision 2 adds 45 independent paint sources for the optional street profiles. `ad_h01`–`ad_h16` and `ad_v01`–`ad_v16` are paired 256 × 64 and 64 × 256 sign faces. `ad_p01`–`ad_p08` are 192 × 256 posters. Map each face once. `lit_01`–`lit_04` keep the dimensions of their corresponding window panels. `glow` is a 1 × 1 white swatch tinted by geometry. These are material IDs for generated surfaces. The preview interprets brightness locally. The GLB retains material IDs and tint as before.

### Module inventory

Numbers are **width × height × depth in meters** at authored scale. Zero depth denotes a panel. A family is the ID before the last numeric suffix. Separate alternatives with different silhouettes. Each row specifies the exact IDs for v1.

| IDs | Representation | Size | Mount and purpose |
|---|---|---|---|
| `window_01`, `window_02` | Panel | 1.2 × 1.2 × 0 | Sliding residential or punched office window |
| `window_03`, `window_04` | Panel | 1.4 × 2.1 × 0 | Tall office glass or timber lattice |
| `door_01`, `door_02` | Panel | 1.0 × 2.1 × 0 | Public or service entrance |
| `shop_01`, `shop_02` | Panel | 2.0 × 2.4 × 0 | Glazed display or open-looking timber shopfront |
| `shutter_01`, `garage_01` | Panel | 2.4 × 2.4 × 0 | Rolling or sectional door |
| `sign_01` | Panel | 2.0 × 0.5 × 0 | Horizontal fascia |
| `sign_02` | Panel | 0.5 × 2.0 × 0 | Vertical tenant strip |
| `plaque_01`, `vent_01` | Panel | 0.4 × 0.4 × 0 | Tenant directory or ventilation grille |
| `awning_01`, `awning_02` | GLB | 2.0 × 0.35 × 0.8 | Fabric or rigid canopy |
| `balcony_01`, `balcony_02` | GLB | 2.4 × 1.1 × 0.9 | Solid front or open rails |
| `stair_01` | GLB | 3.6 × 3.0 × 1.2 | External flight for a 3 m floor |
| `ac_01` | GLB | 0.8 × 0.6 × 0.35 | Alley wall condenser |
| `tank_01` | GLB | 1.5 × 1.8 × 1.5 | Roof plant |
| `parapet_01` | Parametric | 2.0 × 0.4 × 0.2 | Continuous roof edge |
| `column_01`, `column_02` | Parametric | 0.3 × 3.0 × 0.3 | Square or octagonal post |
| `beam_01` | Parametric | 3.0 × 0.24 × 0.3 | Horizontal timber member |
| `eave_01` | Parametric | 3.0 × 0.2 × 1.2 | Projecting roof edge |
| `truss_01` | Parametric | 6.0 × 0.8 × 0.2 | Industrial span |

**First handoff.** Start with `plaster`, `tile`, `slat` and `ceramic`. Add `window_01`, `window_02`, `window_04`, `door_01`, `shop_01` and `sign_01`. Supply `awning_01` and `balcony_01` as near and mid GLBs. Supply `column_01`, `beam_01` and `eave_01` as recipes. This is ten PNGs, four GLBs and three shapes plus descriptors, originals and credits. Reuse `ROOF` for flat roofs. In the first shop fixture, omit the optional service door with a warning until `door_02` exists. It lets another contributor test a house, a narrow commercial facade and a hall before the entire kit exists.

### Module and shape descriptors

Each `module.toml` requires `id`, `kind` (`panel`, `glb`, `shape`), `size_m` (the three numbers above), `mount` (`wall`, `base`, `roof`) and `materials` (nonempty list of permitted material IDs or starter slots). Use `wall` for panels, awnings, balconies, stairs and AC units, `roof` for tanks, parapets, eaves and trusses, `base` for posts and beams. A panel uses its own material only. GLB and shape materials must be in the descriptor. Exactly one representation per module.

```toml
# art/world/kit/v1/modules/column_01/module.toml
id = "column_01"
kind = "shape"
size_m = [0.3, 3.0, 0.3]
mount = "base"
materials = ["WOOD"]
```

A `shape.toml` defines a bounded parametric model without executable code. Required `resize` lists distinct axes from `x`, `y`, `z` and may be empty. Each entry in the nonempty `pieces` array has `primitive` (`box` or `post8`, an upright octagonal prism), `min`, `max` and `material`. The triples are normalized fractions of the module box, `0 ≤ min < max ≤ 1` per axis. `post8` is inscribed in its XZ box with one face parallel to the front. Resize the allowed axes to their attachment dimensions and evaluate the fractions. Repeat surfaces at their physical pitch. No authored mesh is stretched by this rule.

```toml
# art/world/kit/v1/modules/column_01/shape.toml
resize = ["x", "y", "z"]

[[pieces]]
primitive = "box"
min = [0, 0, 0]
max = [1, 1, 1]
material = "WOOD"
```

Posts resize to the specified square section and clear column height. Beams resize in X to the distance between post axes. Eaves resize in X to the roof edge and Z to the projection. Omit zero-depth eaves. Parapets resize in X and Y to edge length and rise. Trusses resize in X to the span. The other axes retain their authored sizes. For a diagonal lattice or curved ornament, use a separately authored static mesh or a future registered generator.

**GLB convention.** Use meters, triangles, baked transforms, opaque materials, `POSITION` and `TEXCOORD_0` for textured geometry. Preserve material tokens exactly. No embedded images, external buffers, animation, skeletons, morph targets, sparse accessors or required extensions. Keep each file within 16 MiB. Provide an editable source. Use one anchor across LODs. Geometry modules have `near.glb` and `mid.glb`, with small parts dropped or baked into the parent's far silhouette. Panels and shapes are built from data. Whole models supply all three meshes.

### Appearance overrides and assembly

`appearance` is a closed object. All members are optional. Style defaults apply before explicit values.

| Field | Allowed values and default |
|---|---|
| `wall`, `roof_material` | Seamless material or starter slot. Wall defaults to the table. Roof defaults to `ceramic` for hip, gable and irimoya, `sheet` for mono and sawtooth, `ROOF` for flat. |
| `wall_color`, `accent` | Uppercase `#RRGGBB`. Otherwise select one of the district's six walls and five accents independently. Explicit tenant accent wins for its signs. |
| `window` | Exact window module ID, default from the table. |
| `shop`, `awning`, `balcony`, `sign` | Exact module in that family, `auto` (default) or `none`. |
| `streetscape` | Optional profile and percentage overrides below. Absent keeps the original treatment. |
| `details` | Distinct subset of `stair_01`, `ac_01`, `tank_01`, `vent_01`. Default empty. |

For `facade_v1`, assign tenants before choosing modules. Each named front or side has full bays. Use one principal entry on the front, a door or storefront on the first floor, windows on occupied upper floors and a service door on an alley when it fits. Party walls have no openings. Rear and alley walls can receive vents and AC units. Keep courtyard walls plain in v1. On a retail, food, service or entertainment frontage, `auto` allows a shop panel, awning and sign. For housing it allows balconies above floor 1. Otherwise these automatic families are off. Unresolved uses receive no tenant identity. A vertical sign runs along one reserved free strip. A repeated tenant uses one accent on its directory plaque and floor sign.

Place an entrance before other panels. Center panels horizontally in the bay. Doors, shops and shutters start at the floor line. Center windows vertically. Reserve the band above shop panels for the awning and fascia. Whenever candidates compete, keep entrances, then explicitly requested details, then automatic shop panels, windows, balconies, awnings and signs in that order. Reject conflicts between required elements. Omit an optional element that cannot fit and record the reason. `none` always suppresses its family. Specialist generators use wall, roof, color, window and applicable service details. Reject shop, awning, balcony and sign overrides on specialists. A required entrance cannot be omitted for lack of space.

For `facade_v1` use `door_01` for the principal opening and `door_02` for service entrances. The principal opening is required on a declared front. Without a front, omit the entry and record a warning. For `auto` choose one fitting alternative from the listed family per eligible bay using section 7. If no candidate fits, keep the infill and record an omission. Automatic candidates come only from modules listed in the pinned catalog. The first handoff can therefore run with one awning and one shop variant. An explicit module requires at least one valid placement per applicable part. Fixed and landmark models retain their own meshes and finishes.

<a id="street-profiles"></a>
### Legacy street profiles

Keep this earlier studio option for existing records. New map controls travel in the separate companion defined in section 5.1. A supplied companion supersedes this profile layer.

Kit revision 2 and `jh-buildings-2` accept an optional closed `appearance.streetscape` object on the three generated routes. Its required `profile` is one of `akihabara`, `kabukicho`, `omoide`, `nakano`, `asakusa`, `yanaka`, `denenchofu`, `danchi`, `makuhari`, `toyosu`, `ginza`, `marunouchi`, `chiba`, `monorail` or `harbor`. It describes a visual style independently of the district palette, land use, footprint and entrances.

Each other field is an optional integer from 0 to 100. Resolve omitted values from [PROFILES](../../tools/world-builder/records.py). `windows` varies glazing, shades and details. `lights` selects lit rooms, office groups, lanterns or loading lights. Facades also use `balconies` for plants, condensers and drying racks, `signs` for the density of attached advertisements and `neon` for the share of luminous trims. Percentages govern eligible placements. Zero suppresses that treatment. Explicit module selections still take priority.

With an automatic balcony, the building shares a guard design across bays. The checked volume includes the contents. A commercial frontage may add projecting panels, a campaign across consecutive commercial floors, framed rooftop signs and counter fittings. Check the space left by the base assembly, keeping each mounted object inside the site's and face's allowances. Draw the same planned mounts at reduced detail for mid and simplify or omit them for far. Standard whole models and landmarks retain their original art.

<a id="traits"></a>
### 5.1. Building appearance settings from the map

**Handoff for Building Studio.** The map generator owns a vocabulary of **85 controls in ten groups**. The building team owns the rendering of those controls. Use the [exact field catalog](../../tools/world-store/building_traits.json), [synthetic shop input](examples/shop_front.site.json) and [matching controls](examples/shop_front.traits.json) together. The example works without the world store, map viewer, source images or any private survey data.

The 24 presets describe forms. The eight existing `tags` remain flags for the building as a whole. The 15 [Tokyo and Chiba studies](RESEARCH.md#r-005) are a separate layer of appearance profiles for local art review. The map controls approval and matching of real site profiles. A commercial silhouette by itself provides no evidence of a particular business or brand.

#### Input boundary

Keep the [v1 record](#record) closed. Load `sites/<id>.json` using the existing validator. Accept `traits/<id>.json` as a separate optional input to the desktop generator and editor. Pair by identical stable ID. A missing companion must preserve the current kit output. A supplied but invalid companion must produce a clear field error before replacing an editor preview. Keep the companion through an import and export cycle, including valid fields the renderer has yet to implement.

| Companion member | Contract |
| --- | --- |
| `schema`, `id` | Literal `jh.traits.v1` and the corresponding site ID. The catalog carries the same schema ID and a `fields` dictionary. |
| `profile`, `references` | One approved profile ID and its list of immutable reference IDs. An unassigned profile uses JSON null and an empty list. IDs are opaque. Never fetch an image, open a script or infer an asset path from these fields. |
| `context` | `front_m` is the selected exterior edge length in meters, or null without a front. `ground_use` and `top_use` follow the site use codes. Check per-floor occupancy for evidence. A generic use fallback can describe both floors. |
| `values` | Complete dictionary of 85 entries. A literal dotted key such as `windows.width_ratio` is one property. No nested group objects. Types, inclusive limits and enum members are in the catalog. |
| `origins` | `default` is `generated`. The `profile` and `authored` arrays list keys set by an approved reference and by a site edit respectively. Site edits win. These origins describe design choices. Survey facts stay in the site evidence. |

The map resolves presets, district palettes, approved reference rules and reviewed site changes before export. Interpret the received values directly. A profile ID requires no second lookup or new random draw. Keep the world key, building ID and generation key separate under [section 7](#choices). Add the companion and catalog byte digests to build dependencies when consumed. Replacing one site's companion should invalidate only that site's affected output.

#### Fields and placement

Combine each group name with its field name using a dot. Distances use meters. Suffix `_ratio`, density, occupancy, weathering, soot, stains and brightness are normalized fractions. Kelvin is an integer light temperature. Counts must be integers. RGB fields are uppercase `#RRGGBB`. A disabled family such as `balcony.type = none` takes precedence over its remaining parameters. Do not turn off the site's required entrance or a required structural module.

| Group | Fields | Application |
| --- | --- | --- |
| `facade` (12) | `wall`, `wall_color`, `accent`, `articulation`, `joint_pitch_m`, `base_finish`, `weathering`, `soot`, `stains`, `corner`, `vertical_fins`, `band_depth_m` | Set the base material, wall tones, edge rhythm and amount of wear. Preserve the structural perimeter. |
| `windows` (11) | `module`, `layout`, `width_ratio`, `height_ratio`, `sill_m`, `frame`, `tint`, `mullions`, `privacy`, `lit_ratio`, `recess_m` | Fill eligible bays with the chosen rhythm. Keep a free door bay. Use ratios of clear bay width and story height. |
| `entry` (7) | `type`, `width_m`, `depth_m`, `canopy`, `canopy_depth_m`, `steps`, `visibility` | Dress the principal entry at its socket. Respect the approach, threshold and projection allowance. |
| `storefront` (10) | `type`, `glazing_ratio`, `awning`, `awning_depth_m`, `awning_pattern`, `shutters`, `display_density`, `base_panel_m`, `lanterns`, `curtain` | Apply the ground tenant's treatment on an exposed retail frontage. A closed frontage needs no shop panel. |
| `signs` (10) | `format`, `density`, `illumination`, `orientation`, `roof_board`, `fascia_height_m`, `blade_width_m`, `panel_count`, `lettering`, `poster_ratio` | Reserve fascia or vertical strips after openings. Use fictional abstract graphics until lettering is reviewed. |
| `balcony` (7) | `type`, `depth_m`, `rail`, `rail_height_m`, `divider`, `occupancy`, `laundry` | Use the permitted upper residential faces. Depth must fit the free space. Zero clearance permits flat visual cues only. |
| `roof` (10) | `material`, `color`, `eave_m`, `ridge`, `parapet_m`, `gutter`, `fence`, `plant_room`, `equipment_density`, `solar_ratio` | Dress the supplied roof shape. Structural height and rise come from the part. Check separate rooftop equipment for fit. |
| `services` (9) | `ac_per_floor`, `ac_position`, `drainpipe_spacing_m`, `fire_escape`, `cable_density`, `tank`, `vent_count`, `antenna`, `service_door` | Place only on eligible faces or roof patches. Test access, height and repetition against other modules. |
| `lighting` (4) | `kelvin`, `entry`, `wash`, `night_brightness` | Treat intensity as a normalized art control. Keep night lighting independent of gameplay. |
| `frontage` (5) | `planters`, `screen`, `bike_rack`, `forecourt`, `paving` | Propose site details within the surveyed envelope. Defer external placement to the world pass when space is unknown. |

#### Compatibility with the current kit

The map exporter already writes the following appearance slots for the generator route. Preserve them for the existing editor and command line.

| Companion field | Existing `appearance` field | Integration rule |
| --- | --- | --- |
| `facade.wall` | `wall` | Keep the material token, including the case of starter materials. |
| `facade.wall_color`, `facade.accent` | `wall_color`, `accent` | Use the resolved RGB values. An explicit tenant accent still wins on that tenant's signs. |
| `roof.material` | `roof_material` | Select a finish on the provided geometry. |
| `windows.module` | `window` | Keep the preset window implicit. An explicit window is mandatory in kit revision 1. A default window on an obstructed facade can be omitted. |

When editing, keep explicit site values authoritative. Report a mismatch with a companion and synchronize or re-export the pair before publishing. All additional visual controls remain advisory. Footprint, dimensions, roof shape, occupancy, free space, party walls, entrances, reservations and required modules take precedence. Omit optional details that cannot fit and retain the reason. A sign or awning with zero projection allowance must stay flush or be omitted. Keep fixed models and landmarks intact. Preserve pool selection and use generator guidance only for an eligible fallback. Only apply relevant controls to `hall_v1` and `span_v1`.

For `services.fire_escape`, the current kit treats `none` as no optional stair and keeps the single 3 m flight for `straight`. An explicit `stair_01` takes precedence. The [procedural stairs](../../tools/world-builder/README.md#compare-fire-escapes) reserve one continuous volume per eligible building part on a rear or alley face. The `spiral` needs 2.2 m of wall and 2.4 m of clearance. The `switchback` needs 4.4 m and 2.1 m respectively. Place the entire stair from ground level to the highest occupied floor or report an omission. Landing doors are visual details and add no entrance sockets.

The current meshes allow rises of 2.25–4.5 m between landings and require at least 2.1 m of wall on the top floor. The mid view simplifies treads and rails. Parts above 24 stories also use this simpler stair up close and report a diagnostic. The far view omits the stair. These limits apply to the kit and leave both input formats unchanged.

#### Building acceptance checks

1. Add an optional companion reader and validation alongside `records.py`. Pass the validated input through `builder.py`, the Studio importer, preview and export. Keep the plain site path usable. The map already derives these settings without a model call.
2. Start with `facade_v1` and visible differences at street level. Compare opening rhythm, storefront glazing, fascia, vertical sign stack, window tint and balcony treatment on the same footprint. Use texture detail for small features. Keep distant silhouettes legible.
3. Add roof, utility and specialist treatments with explicit clearance checks. Keep planned exterior objects as requests for the world pass until a placement is confirmed. Show the artist which controls were applied, omitted or remain unsupported.
4. Connect the approved Tokyo studies by their stable IDs. Use the catalog fields for visible characteristics. Send new field proposals with units, permitted values, default behavior and a synthetic test to the map team. Keep image ownership, license and subject verification in the reference library.
5. Test the example pair with world key `japan_horizon`. It has a 10 m front, ground-floor retail and five office floors above. Changing only the tint must preserve the foundation, door socket, floors and generator key. Test missing input, a mismatched ID, a malformed color, an out-of-range ratio, a blank party wall, a narrow facade, a specialist and a fixed model. Compare near, mid and far views and a repeat build in shuffled input order.

[Building Studio and the offline compiler](../../tools/world-builder/README.md#try-a-street-profile) now accept this pair. The original three generators retain the revision 2 path for plain records. Paired results identify the builder as `jh-buildings-3` and add `trait_status` for the near pass, `trait_conflicts` with the site's authoritative replacements and `frontage_requests` for the world pass. Status is `applied` when the treatment applies at an eligible location, `omitted` with a reason when it cannot fit or is disabled, `deferred` for external placement and `unsupported` when the generator has no treatment. Preserve all values regardless of status. A paired package adds a separate `traits.json`. The companion preserves the closed site format. The arch uses `jh-buildings-4` with or without traits to identify its sloped obstacles.

<a id="geometry"></a>
## 6. Dimensions, anchors and assembly

**Footprint.** Use local `[right_m, depth_m]` pairs in the plane of the base. The depth axis points away from a front aligned with edge 0 in the examples. Each ring has at least three distinct vertices. Omit the repeated closing vertex. Connect the last point to the first. The exterior runs counterclockwise when drawn with right to the right and depth upward. Holes run clockwise. Reject self-intersections, zero-length edges, zero area, touching or overlapping holes and holes outside the exterior. A concave exterior is valid. Preserve the supplied start vertex and face IDs. No duplicate filled polygon across a courtyard.

**Grid transform.** Let `r,d` be a plan point, `h` its height above the part base and `a` the yaw converted to radians. Add these offsets to the anchor in east, north, up order.

```text
east  =  r cos(a) + d sin(a)
north = -r sin(a) + d cos(a)
up    =  base_m + h
```

A whole model's local GLB coordinates are `[r, base_m + h, -d]`. Apply the part base once. For the game subtract the active grid origin and map east, north, up differences to `[east, up, -north]`. At yaw 0 a local front along increasing right faces south. At yaw 90 positive depth points east. Keep geodetic latitude, longitude and absolute survey height out of local vertex arrays.

**Module sockets.** Place the origin at the midpoint of the bottom rear edge. Local +X follows the edge from vertex i to i+1, +Y points up, +Z projects outward. In grid plan coordinates an edge tangent `[e,n]` of unit length has outward normal `[n,-e]`. The module box is `[-W/2,W/2] × [0,H] × [0,D]` in GLB axes. For a post or roof item specified by its center, shift the socket back by half its depth. Reserve its actual volume. Use the positive end of local Z as the viewing side. A bottom-origin wall panel uses a cutout in the wall or a single composited face. Never superimpose two coplanar faces.

**Volumes and fit.** Parts may meet at a shared wall or stack at a shared horizontal face. Positive-volume overlap is invalid. Cull internal faces. A setback is another part with its own base and footprint. Check roof and plant bounds too. Only project outside the foundation where a face grants `clear_m`. At a convex corner, intersect both offset edge half-planes. For a concave corner clip against the union of the original footprint and the allowed edge strips. Never fill courtyard holes. For a hall grant at least the eave depth on every edge. Party walls allow zero. Intersect these allowances with the site envelope and the builder's reserved approach, public path, road and rail volumes. A site envelope alone grants no projection. Flag a terrain gap or an embedded entrance for review. Keep the road profile fixed.

### Resolve generated dimensions in this order

1. Resolve the roof. Default `rise_m` is 0.4 for flat, 1.0 for mono, 1.8 for gable or hip, 2.4 for irimoya and 1.2 for sawtooth. Require positive rise except on flat roofs. A rectangular gable or irimoya ridge runs parallel to the front. Use edge 0 if no front is named. Mono rises toward the rear. Sawtooth repeats from left to right. The non-flat roof apex is at `base_m + height_m`.
2. If floor heights are supplied, use their count and sum. Add the roof rise for total height. Reject contradictions with explicit count or total after rounding. A repeated upper floor never silently consumes the roof.
3. Otherwise keep the supplied floor count. With only total height, compute `max(1, round((height_m − rise_m) / floor_m))` for a facade, rounding half up. With neither, use the preset count. A specialist with one story always uses 1 and rejects other counts. If total height is absent use `floors × floor_m + rise_m`. Distribute the available millimeters equally, assigning any remainder one millimeter at a time from the bottom. Require at least 2 m per occupied floor or request review. Preserve the measured source value in diagnostics.
4. For a facade edge of length L, set `usable = L − 2 × margin_m`. Use `max(1, floor(usable / bay_m))` bays when usable is positive, otherwise zero. Divide as for floors from the first vertex. The center entrance index is `floor((count − 1) / 2)`. Reject an out-of-range entrance. Skip any panel wider or taller than its remaining bay. Keep solid infill at irregular corners and preserve wall texture scale. Never extend a bay across an edge.
5. Pick only fitting variants. A named model, module or explicit dimension has priority over style defaults. Reject a required choice that cannot fit. Record actual dimensions, chosen assets, omissions and their reasons. No choice made after baking may change the footprint, collision or entrances.

<a id="choices"></a>
## 7. Stable generation and edits

`world_key` belongs to the build, `id` to the object, `generation_key` to the requested variation, and `build.id` to the algorithm or asset. They have different lifetimes. Resolve defaults in this order, later entries winning for design values only.

1. Versioned kit preset and district defaults.
2. City rules, then block rules, then the explicit site record.
3. Reviewed replacement against the same stable ID and base revision.
4. Validate measured constraints, fit and all references. Use keyed choices only where alternatives remain.

### Selection rule

Deduplicate candidates by immutable ID. Multiple distinct definitions under one ID are invalid. For every eligible candidate compute SHA-256 over the ASCII bytes of the following line, with substituted values, literal separators and no trailing newline.

```text
<schema>|<world_key>|<object_id>|<generation_key>|<purpose>|<candidate_id>
```

Use `jh.building.v1` for buildings and `jh.scene.v1` for other objects. A purpose consists of slash-separated ID or decimal index components. Never include `|` in a field. Compare the 32 digest bytes as unsigned bytes from first to last. The largest wins. An exact tie chooses the lowest bytewise ASCII candidate ID. Use equal weights. Fixed choices bypass this rule. Changing the order of files or workers cannot change a result.

| Choice | Purpose and candidate identity |
|---|---|
| Whole model pool | `prefab` and the model ID |
| Wall color | `wall_color` and `wall_0` through `wall_5` in the chosen palette |
| Tenant accent | `tenant/<tenant>/accent` and `accent_0` through `accent_4`. Without a tenant use `accent`. |
| Module | `part/<part>/face/<face>/floor/<floor>/bay/<bay>/<family>` and the module ID. Floors start at 1, bays at 0. |
| Tree or prop variant | `placement/<slot>/model` and the model ID. Use the planting slot ID or the furniture object ID. |

The pool ID, release digest, cell index, thread index, processing order and build time do not enter the score. Inputs and rule revisions belong in the build manifest and cache key. A new eligible variant can win its own choice without reshuffling unrelated choices. An author who wants a permanent result pins the model.

For profile percentages and continuous detail variation, hash the same ASCII input with `sample` as the candidate and a purpose for the building, tenant, floor, bay or fitting. [variation.py](../../tools/world-builder/generators/variation.py) uses separate bytes as stable channels. A percentage test passes when `byte * 100 // 256 < percent`. Reuse the same purpose across levels of detail. Independent controls keep their separate samples.

**Portable test.** With schema `jh.building.v1`, world `world_demo`, building `b_0001`, key `0`, purpose `prefab` and all 50 IDs `temple_01` through `temple_50` eligible, the winner is **`temple_30`**. If only that candidate fails fit, the winner is `temple_04`. The winning digest for the complete set is

```text
f5f67f6ac038cd70ff039270a7bab713f49a5f53f990322b25fca05e883f2a20
```

### Persist the decision

For a building or a connected area, see the [project layout and precedence rules](authoring/PROJECTS.md). Apply reviewed file edits in their native frame before converting multiple grids to a common assembly frame.

An edit file contains `id`, `base_sha256` of the unedited record bytes, `reason` (nonempty text) and `replacement` (one complete record with the same ID). Store an accepted agent correction the same way as an artist correction. A deleted, split, renamed or changed base requires review. Never attach the old edit to a nearby object. Explicitly rebase a correction before publishing.

`resolved/<id>.json` records `id`, `input_sha256`, `mode`, `selected_id`, `generation_key`, `choices` (purpose to selected ID), `parts` (resolved dimensions), `dependencies` (logical name to digest) and `diagnostics`. Use the same output interface as [other generators](#output). A material edit affects the visual dependency only. A changed support, obstruction, drivable width or passage updates gameplay dependencies and triggers route validation.

<a id="examples"></a>
## 8. Building fixtures

The following are synthetic records, suitable for repository tests. `demo_grid` is a local test frame with zero origin. `world_demo` is the build key. Referenced art IDs are work orders for the future library.

### Narrow commercial corner

```json
{
  "schema": "jh.building.v1", "id": "b_shop", "grid": "demo_grid",
  "anchor_m": [100, 200, 4.25], "yaw_deg": 0,
  "style": "shop_stack", "district": "electric", "use": "mixed",
  "era": "1980_1999", "structure": "reinforced_concrete", "tags": ["corner"],
  "generation_key": "rev_a",
  "parts": [{
    "id": "main", "outer_m": [[-4,0],[4,0],[4,15],[-4,15]],
    "height_m": 24.5, "floors": 7, "rise_m": 0.4,
    "floor_heights_m": [4.3,3.3,3.3,3.3,3.3,3.3,3.3],
    "faces": [
      {"id":"street","edge":0,"role":"front","clear_m":1},
      {"id":"lane","edge":1,"role":"alley","clear_m":0.5},
      {"id":"neighbor","edge":3,"role":"party"}
    ],
    "occupancy": [
      {"from":1,"to":1,"use":"retail","tenant":"sound_lab","accent":"#DB503A"},
      {"from":2,"to":6,"use":"office"},
      {"from":7,"to":7,"use":"food","tenant":"sky_cafe"}
    ]
  }],
  "appearance":{"wall":"tile","shop":"shop_01","awning":"awning_01","balcony":"none"},
  "build":{"mode":"generator","id":"facade_v1","params":{"bay_m":2.4}}
}
```

The street edge faces south. The 7.4 m usable frontage gives three bays with entrance index 1. The roof reaches grid up 28.75 m. The alley cannot accept a 0.8 m projection.

### A hall built to its foundation

```json
{
  "schema":"jh.building.v1","id":"b_hall","grid":"demo_grid",
  "anchor_m":[-20,10,5],"yaw_deg":90,"style":"temple_hall","use":"religious",
  "parts":[{
    "id":"main","outer_m":[[-7.5,0],[7.5,0],[7.5,10],[-7.5,10]],
    "floors":1,"height_m":7.2,"roof":"irimoya","rise_m":2.4,
    "faces":[
      {"id":"entry","edge":0,"role":"front","clear_m":2},
      {"id":"right","edge":1,"role":"side","clear_m":1.5},
      {"id":"back","edge":2,"role":"rear","clear_m":1.5},
      {"id":"left","edge":3,"role":"side","clear_m":1.5}
    ]
  }],
  "build":{"mode":"generator","id":"hall_v1","params":{
    "bays_x":5,"bays_d":3,"post_m":0.3,"eave_m":1.2,"platform_m":0.45,"column":"column_01"
  }}
}
```

Expect 16 perimeter posts, 2.94 m between the front post axes and 4.11 m clear column height. The entrance faces west. An identical roof overhang on every side gives a 17.4 × 12.4 m projected roof.

### Reusable temple chosen by seed

```json
{
  "schema":"jh.building.v1","id":"b_0001","grid":"demo_grid",
  "anchor_m":[30,80,3],"yaw_deg":0,"style":"temple_hall","use":"religious",
  "generation_key":"0",
  "site":{"outer_m":[[-12,-4],[12,-4],[12,19],[-12,19]]},
  "parts":[{
    "id":"main","outer_m":[[-10,0],[10,0],[10,16],[-10,16]],"height_m":12,
    "faces":[
      {"id":"entry","edge":0,"role":"front","clear_m":3},
      {"id":"right","edge":1,"role":"side","clear_m":2},
      {"id":"back","edge":2,"role":"rear","clear_m":2},
      {"id":"left","edge":3,"role":"side","clear_m":2}
    ]
  }],
  "build":{"mode":"pool","id":"temple_fifty","fit":"inside"}
}
```

For the portable test, populate `temple_fifty` with 50 fitting, prevalidated models. To freeze this placement change only `build` to `{"mode":"fixed","id":"temple_30","fit":"inside"}`. The earlier three-member `temple_small` is a separate starter collection. If no model fits, a generator fallback needs a compatible foundation, front and projection allowances too.

### A workshop with four spans

```json
{
  "schema":"jh.building.v1","id":"b_loading","grid":"demo_grid",
  "anchor_m":[-60,-30,1.25],"yaw_deg":180,"style":"warehouse","use":"storage",
  "parts":[{
    "id":"main","outer_m":[[-6,0],[6,0],[6,18],[-6,18]],
    "faces":[{"id":"loading","edge":0,"role":"front"}]
  }],
  "build":{"mode":"generator","id":"span_v1","params":{
    "spans":4,"door_spans":[0,3],"door_m":[2.4,2.6]
  }}
}
```

The two loading doors face north, with centers at local right −4.5 and +4.5 m. The fallback eave height is 7 m and the structural height is 8.8 m. A loading door counts as an entrance for `span_v1`.

### A unique observation tower

```json
{
  "schema":"jh.building.v1","id":"b_tower","grid":"demo_grid",
  "anchor_m":[220,60,4],"yaw_deg":0,"style":"civic_block","use":"entertainment",
  "tags":["landmark"],
  "parts":[{"id":"main","outer_m":[[-15,0],[15,0],[15,30],[-15,30]],"height_m":180}],
  "build":{"mode":"landmark","id":"harbor_observatory"}
}
```

The matching landmark descriptor has the same foundation and structural height. Keep its recognizable skyline in `far.glb`. A custom tower can use a civic style as an inventory label without inheriting its floor count, facade or roof.

<a id="scene"></a>
## 9. A shared scene for roads, structures and land

A structure can span several streets and cells. Give the generator team a **connected work area**, including every ramp, both approaches, the roads below and enough adjoining terrain to close the seams. Keep a single authoritative version of each alignment. A road, bridge, rail line, pedestrian path, tunnel and surface marking can reference it without each solving a new elevation.

Use `<store>/scenes/v1/sites/<id>.json` for private scene records. Use the same evidence, edits and resolved folders as for buildings under `scenes/v1/`. A replacement edits one scene document against its base digest and retains the stable IDs of unchanged children. Test fixtures go in `tools/world-builder/fixtures/scenes/`.

### Input records

Every scene requires `schema = "jh.scene.v1"`, `id`, `grid` and a nonempty `objects` array. Optional `ports`, `runs`, `patches`, `reserves` and `buildings` default to empty arrays. The last contains building IDs from section 2 in the same grid. Geometry references resolve in this scene. Object and building IDs are stable across the world. Apply the number and rounding rules in section 2. Both headings and yaw lie in `[0,360)`. Keep slopes as dimensionless ratios with up to six fractional digits. Use unique IDs within each geometry collection. Reject duplicate owners, non-finite values, missing references, cycles and unknown generator parameters.

| Collection | Required entry fields | Interpretation |
|---|---|---|
| `ports` | `id`, `network`, `level`, `at_m`, `heading_deg`, `grade`, `width_m`, `crossfall` | Exact join section. `network` = `road`, `rail` or `walk`. `level` is a stable string ID of a physical stratum. `at_m` is grid [east, north, up]. Heading is clockwise from north in the direction of the run. Grade is rise per horizontal meter. Crossfall is rise per meter to the right. Both slopes are signed ratios. |
| `runs` | `id`, `start`, `end`, `via` | Start and end are distinct port IDs on the same network. A slope can change level. `via` contains ordered interior samples, possibly empty. Each sample is `[east_m,north_m,up_m,width_m,crossfall]`. Run direction is from start to end. |
| `patches` | `id`, `vertices_m`, `triangles` | A surface mesh. Vertices are grid [east, north, up] triples. A triangle is three distinct zero-based indices, counterclockwise in plan. Exclude holes. Reject zero plan area, overlaps within a patch and cracks at shared edges. |
| `reserves` | `id`, `owner`, `outer_m`, `bottom_m`, `top_m` | Protected volume. Plan points are grid [east, north] with the ring rules in section 6. Bottom and top are grid up values with top strictly higher. Use consecutive short volumes for a changing profile. `owner` is a scene object ID. Reject foreign solids entering the interior. Boundary contact and surface-only decals are allowed. |
| `objects` | `id`, `build` | Optional `generation_key` defaults to `"0"`. Use `build = {"mode":"generator","id":"…","params":{…}}` with a registered ID. References in parameters use stable IDs. A scene uses the same selection rule as a building. |

**The normalized run is already solved.** The world builder fixes surveyed anchors, ramp gradients, tangents, curve sampling, width changes and cross slopes before dispatch. For a prototype, consume the supplied piecewise linear samples directly. Distances `s_m` accumulate plan length from zero. Reject coincident successive plan positions, nonpositive width, a folded offset strip or a discontinuous join. Interpolate grid up, width and crossfall linearly between samples. At a port derive the boundary from its exact heading, width and crossfall. The first and last segment heading and grade must match their ports at the stated precision. At an interior vertex use the normalized sum of the adjacent unit plan tangents. Reject a reversal. A smoother resampling changes the shared input once for every consumer.

At plan tangent `[e,n]`, offset `t` meters to the right by `[t × n, −t × e]`. Add `t × crossfall` to grid up. The two edges are at `±width_m / 2`. Road grid up is the finished road center surface. Walk grid up is the finished path. Rail grid up is the rail-head reference. An unresolved rail-head estimate belongs in evidence until a reviewed reconstruction is available. Separate adjacent decks have separate runs.

**One physical surface.** At each station make cuts at the left edge, every lane boundary, center and right edge. Merge coincident cuts. In each adjacent pair of transverse cuts call the two points L and R. From station i to j use triangles `(Li,Ri,Rj)` and `(Li,Rj,Lj)` in plan. Reject flipped or zero-area faces. For an interior point sample the containing triangle by barycentric interpolation. Drive contact, decals and visuals use those same triangles, even when width or crossfall varies. Use the analytic steps for stair treads separately.

**Connectivity.** Orient a road run with traffic. Use distinct runs for opposing carriageways, with nonoverlapping strips. For an undivided two-way street use two adjoining directed strips with matching boundary samples. Number lanes from the left starting at 0. Two consecutive runs connect directly only when the end and start share the exact same port and lane layout. At a junction connect lanes only by explicit movements. A shared plan position, similar elevation, common level label or touching triangles create no transfer by themselves. Walking, rail and vehicle graphs stay separate.

**Ownership.** A road or walk generator owns the finished top surface and its collision. A rail generator owns the track and its alignment. A bridge references one carrier run and owns its structural body, underside and supports. A tunnel owns the bore. A junction owns its interior patch up to the run end sections. An interchange owns the assembly and tests. It emits no duplicate lane or deck. Each carrier has exactly one matching road, walk or rail generator. Reject use of a run by a different network type. Split a run at the start and end of each structure. Use stable named ports to rejoin it. One support shared by two spans has one declared owner.

<a id="register"></a>
## 10. Generator register beyond buildings

Each row is a versioned generator contract. All listed parameters are required unless a default is shown. Require positive physical sizes and counts, with zero-based indices. Grid up and lateral offsets are signed. `s_m` is in the inclusive range from zero to the run length. Keep each entire attachment within its allowed interval. Slash-separated code lists in this section mean a choice of one string. Use `left` or `right` for `side` relative to increasing station. `run` and `patch` name geometry IDs. `carrier` names a run. `members` names object IDs. A list of IDs is distinct. Parameter arrays are nonempty unless stated otherwise. Only `furniture_v1` accepts an optional `variant` module ID matching its kind. The default is its starter asset in section 11. The vending prop is fixed. No visual choice can alter a permitted movement, road height or clearance.

### Transport and civil works

| Generator | Parameters | Output and invariants |
|---|---|---|
| `road_v1` | `run`, `class` = `street / highway / ramp / service / track`, `lanes` positive integer, `surface` = `asphalt / concrete / paving / gravel / dirt / paved / unpaved / unknown` | One directed road strip, equal lane subdivisions and wheel surface. Divide width by lane count. Preserve generic and missing material evidence. Pin the gameplay surface mapping in the build. |
| `junction_v1` | `patch`, `ports`, `turns` = array of `[incoming_port,in_lane,outgoing_port,out_lane]` | One same-level junction patch, named legal lane movements and matched seams. Use only the listed road ports. Incoming ports end a run and outgoing ports start one. Each referenced lane must exist. Snap each approach edge to the exact patch boundary vertices. An empty movement list permits no through movements. |
| `interchange_v1` | `members`, `routes` = array of ordered road run ID arrays, `reserves` = protected volume IDs | Group ramps, split and merge nodes, elevated spans and roads below. Validate each directed route against lane transitions. A crossing with no ramp remains disconnected. No geometry is emitted by this coordinator. |
| `rail_v1` | `run`, `gauge_m`, `bed_m`, `kind` = `rail / tram / monorail` | One track per run. For paired rails, use the gauge between inside faces. `bed_m` measures down from rail-head datum to the top of the supporting structure. For monorail, `gauge_m` is the guide beam width. Produce static railway geometry. |
| `walk_v1` | `run`, `kind` = `sidewalk / ramp / stairs / walkway`, `steps` required only for stairs | Pedestrian surface. Positive integer steps divide run length and total rise equally on a straight flight. Landings have separate runs. Preserve sidewalk gaps at vehicle entries. |
| `crossing_v1` | `road` = road run ID, `other` = walk or rail run ID, `kind` = `zebra / level_rail`, `width_m` | An at-grade crosswalk (walk) or rail crossing (rail) at one interior intersection. Require matched surface heights, one shared physical road top and compatible crossing type. Trim the crossing strip at the road edge. Rails crossing the lane are flush. |
| `bridge_v1` | `carrier`, `form` = `girder / slab / arch / truss`, `thickness_m`, `piers` = array of `[s_m,t_m,width_m,length_m,foot_up_m]` | Road bridge, rail viaduct or pedestrian overpass according to carrier. Top follows the carrier reference, lowered by `bed_m` for rail. Underside is below that top by the vertical thickness. Piers use local transverse width and longitudinal length. Empty means a clear span. Check all bearing and pier volumes. |
| `tunnel_v1` | `carrier`, `clear_height_m`, `side_margin_m`, `lining_m` | Two portals, continuous inner shell and outer excavation reservation. Keep the carrier surface, provide the clear envelope across its full width and cut the terrain only at approved openings. |
| `retaining_v1` | `run`, `side` = `left / right`, `height_m`, `thickness_m` | Wall at the selected run edge extending down by height and outward by thickness. Keep drainage and portal envelopes open. |
| `barrier_v1` | `run`, `side`, `kind` = `guardrail / parapet / fence / noise_screen`, `height_m`, `post_pitch_m` | Edge barrier with posts at multiples of pitch from the start, excluding the end. Add a collision proxy for solid obstacles. Split the interval at openings. |
| `marking_v1` | `run`, `kind` = `edge / lane / stop / arrow`, `s_m`, `t_m`, `length_m`, `width_m` | Decal conforming to the road surface. Start at `s_m` and center laterally at `t_m`. Length runs along the road. The decal cannot authorize a turn. |
| `furniture_v1` | `at_m`, `yaw_deg`, `kind` = `lamp / signal / sign / pole / cabinet / bollard / vending` | One anchored prop, its visibility bounds and declared obstacle. Repeat with distinct stable IDs. Signals reference the traffic system separately. A visual signal cannot grant right of way. |
| `plaza_v1` | `patch`, `kind` = `parking / forecourt / platform / courtyard`, `surface` from `road_v1` | Paved or loose area with a physical surface. For parking access use a separate service run joined by a junction. Touching a road grants no access. Platform edges must respect the rail envelope. |

Use one `bridge_v1` for an entire continuous viaduct with its list of supports. A footbridge is a `walk_v1` walkway carried by `bridge_v1` plus adjoining ramp or stair runs. An underground pedestrian passage is a walk run with `tunnel_v1`. An expressway flyover is a highway or ramp carried by `bridge_v1`. A complex interchange is a composition of these objects. Missing ramps or station entrances stay unresolved.

For an arch, truss or other nonuniform bottom, `thickness_m` gives the **maximum structural depth below the deck**. Use the conservative lower envelope for initial rejection. Validate the actual underside mesh across the entire passage before approval. A collision-free plan view or a posted height limit alone cannot prove a usable opening.

<a id="environment"></a>
### Terrain and surroundings

| Generator | Parameters | Output and invariants |
|---|---|---|
| `terrain_v1` | `patch`, `material` = `soil / grass / rock / urban` | Ground mesh with masked gaps, boundary vertices and terrain collision. Remove duplicate tops under ground-level road patches. Retain ground beneath a bridge. |
| `water_v1` | `patch`, `kind` = `river / canal / lake / sea / irrigation` | Water surface and bank outline at the supplied elevations. Preserve the watercourse under bridges. No wheel surface on the water. |
| `field_v1` | `patch`, `kind` = `paddy / upland / orchard / unknown`, `state` = `dry / flooded / planted / unknown` | Cropping area, boundary and seasonal surface. Flood only a confirmed or explicitly authored paddy. A parcel is never sufficient crop evidence. |
| `vegetation_v1` | `patch`, `kind` = `evergreen_broadleaf / deciduous_broadleaf / evergreen_conifer / deciduous_conifer / bamboo / mixed / grass / unknown`, `slots` | Land cover and planted instances. Each slot has `id`, `at_m`, `height_m` and `crown_m` (diameter). Allow `[]` for ground cover only. Use surveyed trees or a pinned placement plan. Reject trunks inside road openings, structural volumes or water. |

Field and vegetation overlays reuse terrain collision. Every slot base must lie on its patch at the sampled elevation. Terrain and plaza generators may share edges but cannot own the same collision face.

Feed public-coordinate lot boundaries to the builder as context for ownership of space. Never infer owners, access rights or physical fences. Use explicit fence segments or a reviewed edit. Compose a station from building records, platform patches, rail runs, roofs and access paths. A station point is a label and provides no height.

### Composition fixture · a street below a rail viaduct

This invented case represents a grade separation. Samples use a common grid and zero crossfall. Both runs are straight and carry through the selection. An external connection belongs at each free port. The two networks have no movement between them.

```json
{
  "schema":"jh.scene.v1","id":"s_underpass","grid":"demo_grid",
  "ports":[
    {"id":"south","network":"road","level":"ground","at_m":[0,-20,4],"heading_deg":0,"grade":0,"width_m":7,"crossfall":0},
    {"id":"north","network":"road","level":"ground","at_m":[0,20,4],"heading_deg":0,"grade":0,"width_m":7,"crossfall":0},
    {"id":"west","network":"rail","level":"upper","at_m":[-20,0,13],"heading_deg":90,"grade":0,"width_m":4,"crossfall":0},
    {"id":"east","network":"rail","level":"upper","at_m":[20,0,13],"heading_deg":90,"grade":0,"width_m":4,"crossfall":0}
  ],
  "runs":[
    {"id":"r_main","start":"south","end":"north","via":[]},
    {"id":"r_track","start":"west","end":"east","via":[]}
  ],
  "reserves":[
    {"id":"free","owner":"street","outer_m":[[-4,-20],[4,-20],[4,20],[-4,20]],"bottom_m":4,"top_m":9}
  ],
  "objects":[
    {"id":"street","build":{"mode":"generator","id":"road_v1","params":{
      "run":"r_main","class":"street","lanes":2,"surface":"asphalt"}}},
    {"id":"track","build":{"mode":"generator","id":"rail_v1","params":{
      "run":"r_track","kind":"rail","gauge_m":1.067,"bed_m":0.6}}},
    {"id":"viaduct","build":{"mode":"generator","id":"bridge_v1","params":{
      "carrier":"r_track","form":"girder","thickness_m":1.4,
      "piers":[[10,0,3,1.2,3],[30,0,3,1.2,3]]}}}
  ]
}
```

Expect a road at 4 m, rail reference at 13 m, structural top at 12.4 m and underside at 11 m. The modeled vertical gap at the crossing is 7 m. Piers stand at east −10 m and +10 m. Changing the first station to 20 m places that pier inside `free` and must fail. This fixture supplies invented geometry. Those numbers carry no claim about Akihabara or a real vehicle limit.

<a id="output"></a>
## 11. Implementation handoff

### First transport and environment assets

Use the same `art/world/kit/v1/` catalog. Start with `ASPHALT`, `GRAVEL`, `CONCRETE`, `METAL`, `WOOD`, `GRASS`, `BARK`, `FOLIAGE`, `SIDEWALK` and `SOLID`. These are existing starter tokens. A tinted solid is sufficient for the first water, paint, glass-like signal lenses and field colors. Preserve the physical material code even when two visual surfaces look alike.

| Owner | Build first | How it varies |
|---|---|---|
| Geometry code | Road ribbons, curbs, ramps, stop bars, zebra stripes, platforms and rail strips | Follow the exact supplied profiles. Use procedural faces with physical UV repeats. |
| Structure code | Girder or slab, piers and abutments, parapet, tunnel portals, stairs, wall and guardrail | Generate to span length, deck width, footing elevations and protected openings. Assemble an arch or truss only against its own bounds. |
| Artist | Six opaque GLB modules `lamp_01`, `signal_01`, `sign_board_01`, `pole_01`, `cabinet_01` and `bollard_01` | Nominal W × H × D in meters, respectively 1.5 × 6 × 0.35, 1.1 × 0.45 × 0.3, 1.2 × 0.8 × 0.08, 0.25 × 7 × 0.25, 0.8 × 1.4 × 0.5 and 0.15 × 0.85 × 0.15. Use the existing [vending prop](../../art/props/vending_machine) for `vending`. |
| Environment artist | Three GLB modules `broadleaf_01`, `conifer_01`, `bamboo_01` with normalized size 1 × 1 × 1 m | Use the matching leaf family. Scale the entire plant to crown diameter on X and Z and height on Y. Keep grass and unknown cover free of invented trunks. Mixed slots choose among broadleaf and conifer. |

These nine new modules use the same descriptor and near/mid file layout as other GLBs. Use `mount = "base"`. The placement point is the **bottom center** of the module box, so shift the rear-edge socket back by half the final depth. The sign or signal point is the mounting point, which can be above ground. Pole and signal are independent objects. Vending uses its original rear-edge pivot. Positive Z faces the viewer at the facade. At yaw 0 this is south.

For a reproducible prototype, start with these defaults. A procedural structure has no external mesh dependency. Give it an original hand-modeled insert later by assigning an explicit compatible detail socket in a new generator version. The fitted support, collision, joins and protected space remain authoritative.

### Shared generator result

The generator agent should expose one offline operation equivalent to `generate(record, context) → result`. Language and mesh storage are implementation choices. Keep this interface testable without wgpu, a game device or a network. The context contains the pinned build, validated registry, normalized geometry collections, neighboring occupancy and clearance volumes, approved edits and purpose-based selector. Run validation before geometry emission.

Each result has the following logical fields. Lists may be empty. All references are stable IDs or content hashes. A scene coordinator returns a result for the group and one per child.

| Field | Required contents |
|---|---|
| `id`, `grid`, `producer` | Object ID, grid ID and `{id,revision}` naming the resolved generator or model and the pinned kit revision. |
| `bounds_m`, `owner` | Minimum and maximum grid [east, north, up] covering all representations. One anchor cell owns the object. Retain references in every intersecting cell. |
| `geometry` | Meshes with positions, triangle indices, UVs and material IDs, or instances with stable asset ID, anchor, orientation and declared scale. Group by `near`, `mid` and `far`. |
| `sockets` | Named entrances, attachment points and boundary ports with position, orientation and type. Preserve the same port positions at every detail level. |
| `surfaces`, `obstacles`, `movements` | Physical triangles and material codes, collision solids and openings, and graph transitions with level and lane identity. Keep the same gameplay result across render LODs. |
| `dependencies`, `choices`, `diagnostics` | Input digests, chosen IDs by purpose and ordered messages with severity (`warning` or `error`), object ID, field path and reason. An error blocks publication. |

**Parallel work.** The art contributor owns the texture, module and model folders. The generator contributor owns algorithm code, generator descriptors, schema checks and synthetic fixtures. One integrator owns `catalog.toml`, shared style bindings and build manifests. Start with local synthetic records. Expose a preview and a machine-readable error list before attempting a district build. When either team adds a new slot, send its ID, dimensions, mount, required materials and fallback behavior to the other team.

**Assembly order.** Resolve source identities, datums, versioned rules and edits. Solve the whole transport graph and profiles. Reserve crossings, approaches and support locations. Build surfaces and structures. Cut terrain, water and lots against the accepted volumes. Place buildings, props and vegetation. Check overlaps and grade separation. Only then partition and bake. Build a scene at least as large as its relevant neighbors even when a small rectangle initiates the work.

**Ownership.** Use the building anchor, prop point, run start or lexicographically smallest patch vertex as applicable. A crossing uses the street intersection point. Coordinators use the smallest member anchor. For a generator attached to a carrier use its start. With cell side S assign `[floor(east/S), floor(north/S)]` on half-open cells. The initial experiment uses 250 m. A negative coordinate just below zero belongs to cell −1. Share seam vertices and reuse asset hashes. Never reseed by cell or emit a second collider when a neighbor streams in.

**Distance.** Near uses silhouettes and street details, mid collapses small fittings into shared surfaces, far retains the roof, skyline, landmarks, bridge openings and route cues. Choose thresholds by projected size with hysteresis. Evaluate matching views at 30, 100 and 230 m, including a moving camera, and compare two driving speeds. Measure triangle counts, draw calls, texture memory, pack size, build time, peak memory and p50/p95/p99 frame time on the same route. Record the machine, settings and untested platforms.

<a id="checks"></a>
## 12. First tasks and acceptance checks

| Delivery | A passing result |
|---|---|
| 1. Schema reader, registry and selector | Load the examples with declared synthetic dependencies. Reject duplicate IDs, unknown fields, invalid rings, unsupported shapes, dangling assets and negative sizes. The 50-model test selects 30, then 04 when 30 is excluded. |
| 2. First kit and building generators | Build `b_shop` and `b_hall`. Add a 12 × 18 m rectangular warehouse with four 3 m spans and doors in spans 0 and 3. Test all 24 presets on compatible synthetic footprints. Keep a courtyard empty. Preserve a setback and a solid party wall. |
| 3. Constant and unique buildings | Place one fixed temple at two anchors with different keys. Both share one asset and retain their own IDs. Replace a generic tower with one landmark. A neighboring rebuild preserves the edit and renders exactly one tower. A removed source ID triggers review. |
| 4. Transport structures | Build `s_underpass`, then substitute a footbridge and stairs. Reject a pier in a lane, an unconnected landing, a raised rail crossing, a missing ramp endpoint and a tunnel whose bore violates reserved space. |
| 5. Interchange | Use two levels, one split, a ramp, one merge and one road beneath. For every permitted branch, traverse the graph and drive headlessly through the join. Verify that the street below cannot reach a ramp, fire its checkpoint or recover onto it. Test reverse travel only where allowed. |
| 6. Streetscape | Assemble a station frontage, a paddy beside a house, a canal and a forest edge. Preserve access to the door, irrigation channel and public walkway. A tree variation must leave shop signs untouched. |
| 7. Repeat build | Shuffle input order and change worker count. Compare normalized checksums. Edit one corner building and compare the incremental result with a clean build. Repeat near a cell seam, including a negative coordinate. |
| 8. Art review | Compare a busy Akihabara block, a quiet Asakusa street and a Chiba roadside scene with lettering hidden. Check the same approach before and after simplification. Record unresolved height, lighting and visibility issues. |

The current repository checks in the [README](../../README.md#checking-changes) and [artist guide](../../ART_GUIDE.md) still cover the existing game and starter pack. The [building tests](../../tools/world-builder/README.md#verification) cover the building records, local generator output, frozen models and preview. The [structure tests](authoring/STRUCTURES.md#result-and-checks) cover synthetic transport and landscape assemblies. In-game vehicle contact, checkpoint behavior and recovery still require runtime integration. The starter pack and the building kit have separate checks.
