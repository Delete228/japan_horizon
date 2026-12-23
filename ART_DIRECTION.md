# Japan Horizon art direction

[Game concept](CONCEPT.md) · [Workshop and file formats](ART_GUIDE.md) · [Research](docs/art/RESEARCH.md) · [Decision log](docs/art/DECISIONS.md)

Imagine a mid-2000s driving game set in Japan, running on a modern display. Pull up outside a shop and you can see the soft photographic detail in the window. Accelerate and the car's outline stays crisp, the lane markings recede without shimmering, and you can already see the next turn between the buildings.

## Agreed direction

**Models and materials evoke the era.** Simplify shapes, keep real-world proportions and use low-resolution photographic textures. Model details that change the silhouette. Use textures for fine surface detail. PSP games and early Need for Speed titles provide a starting point. See [AD-001](docs/art/DECISIONS.md#ad-001) for the rationale.

**Keep the image clear on modern displays.** Aim for smooth motion, clean edges and a readable view into the distance. Avoid full-screen pixellation, vertex jitter, CRT effects, heavy blur and dense fog added for a retro look. Smoothness describes how driving should feel. The [game concept](CONCEPT.md) and [architecture](ARCHITECTURE.md#budgets) define frame rate, resolution, memory budgets and measurement conditions.

**Make places recognisable from the road.** Preserve scale, the sequence of turns and sightlines to landmarks. A shared library supplies windows, roofs, shopfronts and materials. For future real-world districts, the world compiler will select combinations that suit each lot and street. Artists can model distinctive landmarks individually. See [AD-002](docs/art/DECISIONS.md#ad-002).

**Protect the shape of places the player knows.** For a requested close reconstruction, compare the footprints, open spaces, levels and approaches with the real place before dressing the street. Preserve the core at local scale and shorten journeys in the surrounding transition. Follow the [place review](docs/art/authoring/PLACE_REVIEW.md) and [AD-003](docs/art/DECISIONS.md#ad-003).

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
