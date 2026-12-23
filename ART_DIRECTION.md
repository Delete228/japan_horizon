# Japan Horizon art direction

[Game concept](CONCEPT.md) · [Workshop and file formats](ART_GUIDE.md) · [Research](docs/art/RESEARCH.md) · [Decision log](docs/art/DECISIONS.md)

Imagine a mid-2000s driving game set in Japan, running on a modern display. Pull up outside a shop and you can see the soft photographic detail in the window. Accelerate and the car's outline stays crisp, the lane markings recede without shimmering, and you can already see the next turn between the buildings.

## Agreed direction

**Models and materials evoke the era.** Simplify shapes, keep real-world proportions and use low-resolution photographic textures. Model details that change the silhouette. Use textures for fine surface detail. PSP games and early Need for Speed titles provide a starting point. See [AD-001](docs/art/DECISIONS.md#ad-001) for the rationale.

**Keep the image clear on modern displays.** Aim for smooth motion, clean edges and a readable view into the distance. Avoid full-screen pixellation, vertex jitter, CRT effects, heavy blur and dense fog added for a retro look. Smoothness describes how driving should feel. The [game concept](CONCEPT.md) and [architecture](ARCHITECTURE.md#budgets) define frame rate, resolution, memory budgets and measurement conditions.

**Make places recognisable from the road.** Preserve scale, the sequence of turns and sightlines to landmarks. A shared library supplies windows, roofs, shopfronts and materials. Agents choose the building types, placement and character of each frontage. The compiler can propose combinations that fit those choices. Artists can model distinctive landmarks individually. See [AD-002](docs/art/DECISIONS.md#ad-002).

**Protect the shape of places the player knows.** For a requested close reconstruction, compare the footprints, open spaces, levels and approaches with the real place before dressing the street. Preserve the core at local scale and shorten journeys in the surrounding transition. Follow the [place review](docs/art/authoring/PLACE_REVIEW.md) and [AD-003](docs/art/DECISIONS.md#ad-003).

## Author a district

Use the same division of work for invented roads and recognisable places. Roughly 30% automation is a planning estimate. It sets no quota for lots, assets or time. Tools can propose a first layout, build repeatable parts, check clearances and flag repetitions. World Builder chooses the sequence of streets, lots and views. Architecture assigns uses and facade families to individual buildings. Roads shapes the joins and the [rise and fall of the drive](docs/proposals/kanto/roads/PROFILES.md#shape-the-drive-in-both-directions). Keep reviewed placements and exceptions stable on rebuild. See [AD-004](docs/art/DECISIONS.md#ad-004).

**Choose windows by building.** Start with the structural grid, frame material and proportions. Vary grouped bays or floors within that family. Preserve the pattern across rebuilds and changes of viewing distance.

- **Office tower.** Repeat a regular grid. Two or three closely related treatments can be enough, with an occasional blind, light or occupied room. Large calm stretches are intentional.
- **Shopping street.** Try a library of five to ten compatible variants. Give each tenant a coherent group of bays. Change mullions, display depth, blinds and signs where the use changes. A single facade can use a small subset.

Check one block with lettering hidden, first close up and then at driving speed. If adjacent shops look stamped from the same wall, change the grouping or frontage proportions. If isolated windows compete with the next turn, reduce the number and contrast of exceptions.

**Carry detail around the corner.** Use the most convincing street as a reference for nearby views. Maintain the depth of doors and windows, legible ground floors, corner returns and a considered curb edge on every street a driver can enter. A quieter street can trade bright advertising for recessed lobbies, shutters, utility fittings and planting. Let the mix change with local use. Avoid a visible boundary where the care given to the street drops. Check the [whole approach and departure](docs/art/authoring/PLACE_REVIEW.md#drive-across-the-boundary).

## Composing the scene

Use these ideas for early experiments. Compare them in the game before settling on a palette, level of detail, lighting or instrument design.

| Area | Try | What players should see at speed |
|---|---|---|
| Road | Subtle asphalt grain, patches and faded paint | The road edge, exits and the direction of the next bend |
| Buildings | Model awnings and balconies, texture window frames and shop displays | Entrances, the rhythm of facades and gaps between buildings |
| Light and colour | Soft daylight, shade under awnings, muted walls and occasional bright signs | Cars and road signs stand out in sun and shade |
| Distance | Light haze, distinct mountain ridges and simple groups of tree crowns | The skyline and landmarks beyond the block |
| Car | More detail around wheel arches, rims and lights, a soft highlight on the body | Wheel position, body outline and brake lights |
| Camera and HUD | Compare driver and chase views, check instruments on a handheld | Players can read speed at a glance and see the turn past the HUD |

## Distinguishing districts

Start on the fictional test map. Use [Electric](docs/electric.png) to study dense signage, [Old Town](docs/old-town.png) for awnings and small shopfronts, and Rural for open horizons and scattered houses. The screenshots show the starting point.

For the real-world districts in the [roadmap](PLAN.md), hide the text on signs and see if players can still recognise the area.

- **Akihabara.** Multi-storey shops, narrow service alleys and the shadow of an overpass. Drivers can pick out the turn among the advertisements.
- **Asakusa.** Homes beside small shops, awnings, narrow streets and glimpses of the waterfront. Modern buildings sit alongside older ones.
- **Suburban Chiba.** Low houses, open parking lots, tall signs and freestanding roadside shops. Drivers can see where to enter each lot.

## Reviewing changes

Compare matching views and drive the same route at two speeds. Check for seams and stretched textures up close, obvious repetition on neighbouring buildings and shimmer in the distance. Check the road edge and car silhouette on Windows and a handheld when available. Record the devices tested and any open questions.

Start with [R-001](docs/art/RESEARCH.md#r-001). When a shared rule changes, update this page and explain why in the decision log. Keep import requirements and commands in [ART_GUIDE.md](ART_GUIDE.md).
