# Building settings for the map and art teams

[Machine-readable catalog](../../tools/world-store/building_traits.json) · [Building inputs](BUILDING_RECORDS.md) · [Kit contract](../art/WORLD_GENERATOR_SPEC.md) · [Preview and export](ENVIRONMENT.md)

## What the building generator receives

The map team owns the field names, units, matching rules and evidence. The art team owns reference studies, modules, rendering and interpretation of visual controls. Review new generator inputs together before promoting them into the [closed v1 record](../art/WORLD_GENERATOR_SPEC.md#record).

For one building, join these three files by the stable registry ID.

| Private file under `buildings/v1/` | Consumer |
| --- | --- |
| `sites/<id>.json` | Building Studio accepts this `jh.building.v1` input directly. It has a local exterior, anchor, yaw, floor bands, exposed faces, occupancy, use, style, tags, generation key and one build route. |
| `traits/<id>.json` | The map viewer and future specialized generators can read the companion `jh.traits.v1`. It contains `id`, `profile`, `references`, `context`, `values` and `origins`. Missing reference assignments use a null profile and empty reference list. |
| `evidence/<id>.json` | Review the field sources, uncertainties and authorized changes before accepting the site. The area snapshot contains additional issues, the estimated entrance and a revision for editing. |

The 24 [silhouette presets](../art/WORLD_GENERATOR_SPEC.md#styles) choose a starting form. A reference profile can refine the same form across several neighborhoods or uses. The requested set of 15 Tokyo studies can be added as profiles once reviewed. No study has been approved or preassigned here. A count of distinct presets in a window says nothing about the number of matched studies.

### Companion contract

`context.front_m` is the length in meters of the proposed entrance edge, or null without a front. `ground_use` and `top_use` use explicit floor occupancy where available and otherwise follow the overall use. A mixed building without evidence for a floor keeps that use unknown. Check the occupancy array before treating any floor as identified.

`values` is a flat dictionary indexed by the exact dotted strings in [building_traits.json](../../tools/world-store/building_traits.json). Each emitted companion has all 85 settings. Patches use a subset. Numbers use inclusive bounds, lengths end in `_m`, ratios are fractions, counts are integers, Kelvin is absolute temperature, booleans are JSON booleans and RGB values are uppercase `#RRGGBB`. Unknown fields and invalid values fail validation. A field can be inactive, such as rail height with balcony type `none`. Respect the parent type and site constraints before placing detail.

| Group | Fields | What it describes |
| --- | ---: | --- |
| `facade` | 12 | Wall material and color, trim, joints, plinth, wear, corner treatment, fins and bands |
| `windows` | 11 | Module, opening rhythm and size, frame, glass, mullions, privacy, lighting and inset |
| `entry` | 7 | Principal doorway, recess, canopy, steps and visibility |
| `storefront` | 10 | Glazing, awning, shutters, display, base, lanterns and curtain |
| `signs` | 10 | Sign placement, intensity, lighting, orientation, panel size, lettering and posters |
| `balcony` | 7 | Balcony layout, depth, protection, dividers and occupancy |
| `roof` | 10 | Material and color, eaves, ridge, parapet, gutter, rails, plant and solar coverage |
| `services` | 9 | Cooling, drains, escape stair, wiring, tank, ventilation, antenna and service entry |
| `lighting` | 4 | Light temperature, entrance fixtures, wall wash and nighttime intensity |
| `frontage` | 5 | Planters, screens, bike storage, forecourt and paving |

`origins.default` is `generated`. Keys in `origins.profile` come from the matching approved profile. Keys in `origins.authored` are site edits and take precedence. All of these describe art choices. They do not establish survey facts, observed tenants or permission to reproduce logos. Abstract sign markings carry no business names. Store any approved lettering and licensed references separately in the art workflow.

### Current bridge

For a generator, `facade.wall`, `facade.wall_color`, `facade.accent` and `roof.material` populate the corresponding kit appearance fields. A non-default `windows.module` becomes an explicit `window` requirement. Leave a preset window implicit so a narrow wall can omit an optional bay. Check a required window in Studio. Whole models and pools keep their own finishes. Their companion remains a suggestion for a future replacement.

The desktop preview uses the exterior, front and side edges, entrance, height, story and roof bands, colors, window rhythm, tint, shop and sign bands, and balcony hints. It simplifies roofs and caps repeated windows for distant views. Other controls are available for the art team. Requested projections, balconies and signs still need clearances, valid modules and a final fit check. A profile cannot create a floor, alter a measured foundation or open a party wall.

## Add a reference profile

Keep `<store>/environment/v1/direction.json` private. The following fictional example is deliberately unapproved. The program runs with an empty profile list and the same world key if the file is absent.

```json
{
  "schema": "jh.direction.v1",
  "world_key": "japan_horizon",
  "profiles": [
    {
      "id": "example_shop_front",
      "approved": false,
      "priority": 10,
      "references": ["example_study_01"],
      "match": {
        "style": ["shop_stack", "timber_shop"],
        "ground_use": ["retail", "food"]
      },
      "values": {
        "facade.wall": "tile",
        "facade.accent": "#AD4C35",
        "windows.width_ratio": 0.62,
        "storefront.awning": "fabric",
        "signs.format": "both",
        "signs.blade_width_m": 0.72,
        "signs.panel_count": 4
      }
    }
  ],
  "sites": {}
}
```

1. Give each study an immutable local ID. Keep image rights and source notes with the study. The compiler reads identifiers only. A draft profile cannot participate. An approved profile must list at least one reference.
2. Supply a nonempty `match`. Allowed dimensions are `style`, `use`, `ground_use`, `district`, `tag` and optional geographic `bbox` in longitude and latitude order [west, south, east, north]. All conditions must match. Within a category any listed value suffices. The anchor must be inside the west and south inclusive, east and north exclusive boundary.
3. One profile wins by descending integer priority then ascending ASCII ID. A profile changes only the listed settings. Per-purpose variation follows the [kit selection rule](../art/WORLD_GENERATOR_SPEC.md#choices) with separate keys for colors, tint, frames, roof and awning.
4. Reload the saved window or run [the offline compiler](ENVIRONMENT.md). The settings digest invalidates stale previews. Review the same camera position with **Source layers** and **Generated**. Keep default geometry and traffic unchanged when changing a finish.

## Pin one special site

Use **Inspect → Field evidence → Save full evidence**. The row contains `owner` and `base_sha256`. Under `sites`, use the owner ID as the key. Supply the exact digest and a nonempty `reason`, plus any combination of `generation_key`, `style`, `district`, `build` and `values`. For example, the following illustrates the shape of a site entry. The zero digest deliberately cannot apply.

```json
{
  "b_example": {
    "base_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
    "reason": "Review the temple pool against the measured footprint",
    "generation_key": "study_2",
    "build": {"mode": "pool", "id": "temple_fifty", "fit": "exact"}
  }
}
```

The base digest covers the canonical UTF-8 JSON array of the unedited site and companion, with sorted object keys, no extra whitespace and no trailing newline. A changed base produces `stale_direction` and leaves the automatic result intact. A changed entrance invalidates the previous approach. A non-generator route requires `check_asset_fit`. Two assignments of the same landmark in one selection fail. Never stretch a landmark into a measured shell. Map directions precede the separate complete record replacements in the [builder edit contract](../art/WORLD_GENERATOR_SPEC.md#choices).

Use the checked-in IDs for all selectors and routes. A new field needs a catalog entry, a generated default, validation and tests. Keep incompatible changes under a new schema. The 85 settings are a starting vocabulary for joint review.
