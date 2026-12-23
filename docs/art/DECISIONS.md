# Art direction decisions

[Current direction](../../ART_DIRECTION.md) · [Research](RESEARCH.md) · [Artist guide](../../ART_GUIDE.md)

Give each entry the next AD number, a date, status, scope, rationale and expected effect on players. Link related research or a pull request when available. Use the statuses Proposed, Experimental, Accepted, Rejected and Superseded. When revisiting a decision, preserve the original rationale, link both entries and update the current guidance in the same PR.

## AD-001

**Mid-2000s aesthetic · 19 December 2026 · Accepted · Entire game**

The team chose the look of a PSP-era driving game on modern hardware. Simple shapes and low-resolution photographic textures evoke the period. A clear image helps drivers see the car's silhouette, the edge of the road and distant landmarks.

Avoid full-screen pixellation and artificial limits on visibility for stylistic effect. The high frame rate mentioned during discussion illustrated how smooth driving should feel. The technical targets in the [game concept](../../CONCEPT.md) and [architecture](../../ARCHITECTURE.md#budgets) remain unchanged. Anti-aliasing, lighting and texture filtering techniques still need testing.

## AD-002

**Shared library for Japanese buildings · 19 December 2026 · Accepted direction · Environment**

Real lots vary in depth, shape and orientation to the road. Artists create families of facades, materials, roofs, shopfronts and details so each street can retain its character without modelling every building by hand. The world compiler should account for available geometry, building use and local character. Artists should be able to replace generated buildings with custom landmarks.

Drivers should recognise a district from its silhouettes and street layout even with sign text hidden. Start by [checking for repetitive windows](RESEARCH.md#r-001) on the fictional map. Compiling real districts remains part of the [roadmap](../../PLAN.md). See the [world architecture](../../ARCHITECTURE.md#world) for the design.

## AD-003

**Close reconstruction on request · 23 December 2026 · Accepted · Selected places**

In Akihabara, a plausible floor area hid a quarter-turn error at Yodobashi. A missing forecourt changed the approach as much as the building itself. A driver should recognise where to turn and what opens up ahead. Adopt the [place review](authoring/PLACE_REVIEW.md) for future close reconstructions. Agents collect references, compare the core with mapped geometry and street views, and check the result from the road. Keep the freedom to compress the surrounding world. The maintainer judges recognition on the drive.

## AD-004

**Agent-led world authoring · 23 December 2026 · Accepted direction · Entire world**

The Akihabara test exposed identical shop windows across unrelated tenants. Independent random changes to every pane would create visual noise and weaken the character of an office tower. Use [building-specific variation](../../ART_DIRECTION.md#author-a-district) and preserve intentional repetition. Generators assist the first pass. Agents select and refine the buildings, streets and terrain together, then review what the driver sees in both directions. The maintainer judges the resulting drive.
