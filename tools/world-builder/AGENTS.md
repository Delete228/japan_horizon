# Building Studio agent instructions

Follow the [repository guidelines](../../AGENTS.md), [art direction](../../ART_DIRECTION.md), [artist guide](../../ART_GUIDE.md) and [design brief](../../art/AGENTS.md). Start with the [district handoff](../../docs/art/authoring/README.md) and [generator contract](../../docs/art/WORLD_GENERATOR_SPEC.md). Keep code, diagnostics, commits and handoffs in English.

## Before editing

- Work in a separate topic worktree. If the brief has yet to reach main, bring its documentation commit into your own branch from current main. Leave the brief, map, physics and other artists’ worktrees intact. Check who owns each shared file before making changes.
- Locate the [actual map export](../../docs/art/authoring/MAP_HANDOFF.md#generated-files) or use the synthetic fixtures. Cite the base revision, intended IDs, grid, requested viewpoint and permitted changes. A screenshot, business name or geographic rectangle alone cannot identify a replacement.
- Keep source snapshots, real building inputs, photos and district associations private. Do not edit a published export, claim map review tasks, change approved transport geometry or assign additional landmarks to improve a view. Report conflicts to the map owner.

## Assignment prompts

For close reconstructions, include the relevant [place review prompts](../../docs/art/authoring/PLACE_REVIEW.md#assignment-prompts). Compare the OSM outlines and approximate street axes with the site using World Store. Check complex outlines for avoidable faces while preserving entrances, courtyards and clearance. Use the section supplied by Roads after its independent lane and width checks. Apply these decisions to the authorised working copy only.

**Generator engineer.** Implement the next unfinished milestone in the [building](../../docs/art/authoring/BUILDINGS.md) or [structure](../../docs/art/authoring/STRUCTURES.md) brief. Check existing code and fixtures first. Use a synthetic success case and a failure case. Preserve old inputs, deterministic selection and physical openings at every detail level. Update the catalog, validator, Studio, command line, references and tests together when changing a shared contract.

**Building artist.** Recreate the named building at its verified ID. Start from the final site and trait files, inspect evidence and compare two fixed views. Save an isolated [building edit](../../docs/art/authoring/PROJECTS.md#single-building). Keep the entrance, footprint and height unless the request explicitly covers them. Deliver the reason, unresolved details, validated meshes and a reproducible comparison. Keep references and unapproved lettering out of shared assets.

**Street artist.** Recreate the nominated [area](../../docs/art/authoring/PROJECTS.md#whole-area). Include intersecting windows, read-only neighbors and every exterior join. Confirm which objects may change. Preserve transit levels and shared access. Keep one owner per object. Deliver an edit set, unchanged-neighbor checks and a rollback target. If the scene reader is missing, use the documented fixtures and prepare the brief without claiming a published district.

## Before handoff

Run the [working example](../../docs/art/authoring/README.md#run-the-working-example-now), then the following checks from the repository root with Python 3.11+ and Node. Also run the repository checks in [README](../../README.md#checking-changes). For a visual change include the same camera and approach at near, mid and far distances. Report files, versions, actual test results, skipped targets, source permissions and remaining conflicts. Keep outputs outside tracked paths.

```sh
python3 -m unittest discover -s tools/world-builder -v
node --test tools/world-builder/test*.js
```
