# Landmark buildings and large complexes

For a request such as “treat the Imperial Palace as one design project,” the goal is **one brief for the complex**. The designer would review its extent, important silhouettes and exceptions together. Individual structures would retain their identities. This example makes no assumptions about the site's actual boundaries, buildings or access.

## Available through stage 5

The [map compiler](BUILDING_RECORDS.md) currently handles one building at a time. Its preview supports a single exterior and volume. The `landmark` tag is a hint. A [site direction](BUILDING_TRAITS.md#pin-one-special-site) in the private `environment/v1/direction.json` selects a build route using the stable owner ID, `base_sha256` and a reason.

| Route | Intended use |
| --- | --- |
| `generator` | `facade_v1` for ordinary buildings, `hall_v1` for eligible temples or shrines, `span_v1` for supported shed and industrial forms |
| `fixed` | One reusable model chosen explicitly |
| `pool` | A deterministic choice among compatible models that fit |
| `landmark` | One unique, exact-fit model replacing one building |

The builder checks actual model fit. A changed base leaves a stale direction for review. [Production](PRODUCTION.md) can automatically settle routine Qwen and rule proposals for floors, height, use and style. Workers cannot assign a landmark, grant access or move a route.

The [automatic checks](REVIEW_QUEUE.md#eligible-choices) protect the whole building if any window has an unresolved record, uncertain identity, explicit or stale direction, a whole-model route, religious use, historic or landmark tags, heritage evidence or an attraction designation. A conflicting building claim at a tile boundary also blocks automatic edits. The draft keeps its existing choices and any affected automatic proposals are deferred with a reason. A [post-review project](AUTHORING.md) can group buildings across a street, whole transport studies and their approaches. Kit 3 accepts checked passage openings and structural changes around locked routes. The operator can activate the complete set together. Changing a route, promoting a provisional height to surveyed clearance and pre-review suppression of an entire complex remain separate work.

## Proposed workflow for a complex

1. **Nominate once.** A curator could draw a boundary or nominate a mapped relation. Collect candidate members across all intersecting windows. Present one overview with evidence, conflicts and uncertain membership. Require confirmation before grouping. A shared name or proximity alone is insufficient.
2. **Keep a stable identity.** Allocate a persistent group ID in the private registry. Retain source aliases separately so renaming, retiling or revising the boundary preserves the key. Record the boundary with holes, explicit inclusions and exclusions, and each member's stable ID and role. Keep shared roads, railways and unrelated neighbors independent.
3. **Use a conservative draft.** Preserve source footprints, credible heights, terrain, water and provenance. Show simple volumes where supported and leave unknowns visible. Bundle routine appearance questions into the brief. Keep conflicting boundaries, approach and clearance problems visible for separate review.
4. **Replace selected parts.** Let the brief assign a custom asset to a focal structure and reuse generators or pools for secondary buildings. Follow [tile ownership](TILE_SEAMS.md) for each complete part. Other windows reference its ID. Keep clipped surface pieces. Suppress only the explicitly replaced geometry, attached details and distant versions so each part appears once at every viewing distance.
5. **Publish together.** Bind the reviewed brief to a version and pin source, membership, transform and [kit](../art/WORLD_GENERATOR_SPEC.md) revisions. Recheck fit, terrain, approach, road and rail clearance, and seams across all affected windows. Preserve transport connectivity and elevations. A changed base or failed check would keep the previous assembly available until review. A successful replacement would switch all affected windows together and retain the prior revision for rollback.
