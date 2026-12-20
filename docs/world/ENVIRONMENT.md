# Generate the surroundings · stage 4

[Roadmap](ROADMAP.md) · [Desktop viewer](../../tools/world-store/README.md) · [Land](ENVIRONMENT_LAND.md) · [Building sites](BUILDING_RECORDS.md) · [Appearance settings](BUILDING_TRAITS.md) · [Street details](STREETSCAPE.md)

## Inspect one area

1. Open the viewer, choose **World** and switch between **Source layers** and **Generated**. The transport alignment and camera stay in place. Choose **3D scene** for height or **2D map** for site layout. **Relief** controls the underlying DEM. Turn off the different detail groups independently.
2. Choose a building style or an issue. Use the arrows to move between sites. **Inspect building** shows the floor assignment, estimated street approach, tags, build route, references, setting groups and field evidence. **View facade** isolates that volume in 3D. **Show neighborhood** restores the context. **Fit** returns to the full selection. An unresolved building takes you to its source geometry.
3. **Studio JSON** downloads a strict site input. **Appearance → Save settings JSON** downloads the companion. **Field evidence → Save full evidence** includes the revision for a site direction. The map uses lightweight procedural shapes. The separate Building Studio resolves kit modules, textures and meshes.
4. **Save area JSON** keeps the environment with its terrain and source list. Treat this file and any site exports as private geodata. **Roads** and **Crossings** retain their dedicated transport views.

## Rebuild offline

A new selection runs the environment compiler after street and railway reconstruction. A saved selection reuses its attachment when its schema, rules and direction fingerprint match. An older snapshot upgrades in memory. Use **Layers** for its 20-character window key. Run the following commands from the map repository. Replace the placeholders with the private store, a window key and a new directory outside the repository.

```sh
python3 tools/world-store/environment.py --store STORE --window WINDOW_KEY
python3 tools/world-store/environment.py --store STORE --window WINDOW_KEY --save --export NEW_DIRECTORY
```

Use `--store DIRECTORY` or `JH_WORLD_STORE` to select a different store. A saved stage 3 window is required for the offline command. The first command prints counts and a digest. The second also writes a fresh export and updates the saved environment in a transaction. If the selection changed meanwhile, retry the save. Rebuilding uses local Python, cached source objects and versioned rules. It makes no AI calls or provider requests. A new online selection can still fetch source files and the online map can request locator tiles.

### Private export

```text
<new directory>/
  environment.json
  terrain.json
  buildings/v1/
    draft.json
    catalog.json
    sites/<id>.json
    evidence/<id>.json
    traits/<id>.json
```

The draft manifest pins the world key, local grid, source credits, direction fingerprint, rule revision and SHA-256 of exported data. The default world key is `japan_horizon`. Pass this same key to Building Studio for consistent variant choices. Keep exported snapshots separate when selections overlap. Do not commit snapshots, submit them to external services or install them in the game.

The environment document uses `jh.environment.v1`. The grid origin is the selection center. Horizontal meters use the viewer's longitude scale at center latitude and 110,950 m per latitude degree. Elevations stay in source meters, with origin elevation zero. The viewer subtracts its display base once. There is no vertical datum correction. Rows reference the source by stable `owner` and selection-local `feature` index. A building approach also has `road_id`. Each nonbuilding item contains an ID, kind, source, evidence state, shape, coordinates in east/north/up order, parameters and optional issues. `terrain.json` preserves the original terrain grid and its missing samples.

The [full generator specification](../art/WORLD_GENERATOR_SPEC.md) reserves `jh.scene.v1` for composed, validated runs, patches, ports and reservations. The desktop draft is the input to further checks. Its statistics count preview pieces. A clipped field, lane stripe or water body can have many pieces. Count distinct owners for source counts.

## Coordination and uncertainty

- Keep the road and rail graph unchanged. Flag building overlap, a ground street axis inside a footprint, and an entrance line crossing water, a building or a support. The local plan uses a 16 m spatial index. A shared party wall alone is allowed.
- Reserve 0.75 m on either side of an estimated door-to-street line for point details. Leave a break in a generated curb or barrier that crosses this approach. Flag an existing barrier for review. A clear line is a design hint. Parking entrances reserve space. Neither an entrance nor a lot creates a vehicle route.
- Exclude props close to trial piers and those intersecting the rail deck elevation band. Reserve a 4 m disc around junctions of degree three and above for visibility. This is an early screen. Actual driver sight lines, deck clearance, moving traffic and building collision volumes require further validation.
- Prefer source-based points over generated points, then stable IDs within a class. Remove competing proposals and wires that lost a support. Omitted details remain in summary counts. All original source records remain available.
- Use `registry.py --store DIRECTORY --window KEY ID` for a compact stored building summary. Add `--full` for the site, settings, issues and owned details. A preview rebuilt only in memory is available to this command after saving.

## Pilot check

The three pinned selections cover a dense railway district, a grade-separated interchange and a hillside. Counts describe the local snapshots and default rules.

| Area | Building inputs | Unresolved | Estimated entries | Buildings with floor-specific place evidence | Other preview pieces |
| --- | ---: | ---: | ---: | ---: | ---: |
| Akihabara | 501 | 10 | 467 | 95 | 1,537 |
| Edobashi | 773 | 14 | 749 | 8 | 1,539 |
| Hachioji | 268 | 2 | 238 | 0 | 5,328 |

Building Studio at `3110fce` generated near, mid and far geometry for each of the 1,542 individual exported sites with the default guidance. This checks the input contract for these snapshots. Remaining issues include open footprints, incompatible dimensions, missing ground, provisional frontages and overlap flags. Individual builds do not establish neighborhood fit or photographic resemblance.

[Stage 5](PRODUCTION.md) covers contiguous processing, shared boundaries, prioritized exceptions, review budgets and correction history. Packaging, final art and runtime collision remain separate work.
