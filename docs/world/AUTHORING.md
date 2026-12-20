# Building and transport projects on a generated map

[Roadmap](ROADMAP.md) · [Production](PRODUCTION.md) · [Special sites](SPECIAL_SITES.md) · [Map compiler](../../tools/world-store/authoring.py)

Stage 5.7 prepares bounded private projects after routine review. Stage 5.8 previews the current Building Studio kit in the desktop viewer. Both consume the same final owners and exact site and trait bytes as `production.py export`. Raw maps, project context, photos, checkpoints, meshes and texture copies stay outside the repository. Use the [district project format](../art/authoring/PROJECTS.md) with kit revision 3. A selection can contain a building, several street frontages, a transport scene, or a combination. The desktop map supports checked structural edits around fixed routes. Its previews retain provisional measurements and unresolved conflicts.

## Build and inspect a grid

Use Python 3.11 or later for Studio. Set `JH_WORLD_STORE` to the private store and `JH_STUDIO_ROOT` to a trusted checkout containing `tools/world-builder`, its matching `art` tree and the same trait catalog. A local operator selects the code. The server can only return stored geometry and textures. It cannot run a generator or open a path supplied by a client.

```sh
python3 tools/world-store/authoring.py --run RUN preview --jobs 4 --focus SITE_ID
python3 tools/world-store/authoring.py --run RUN status
python3 tools/world-store/authoring.py --run RUN scenes
python3 tools/world-store/serve.py --open
```

Replace uppercase placeholders. Both `--focus` and `--jobs` are optional. The default is one CPU process. Worker counts from 1 to 8 change only local mesh generation. The inference queue always runs serially. The kit loader validates assets. A cache entry requires identical site, companion, grid, kit files, builder code and catalog. Each complete preview links to a published map digest. A new map digest needs its own preview. Cached meshes remain reusable. Studio progress reports the last completed checkpoint, the number of buildings reused and the final scene and warning counts. After a kit update, run `preview` against the existing ready result. It reads the original reviewed pairs and the seam-corrected profiles without fetching new evidence or calling a model. An active author revision must be rolled back to its base first. Create new projects for the new kit and review changes before repinning.

1. Choose **Grid**, the run, and a ready cell. The overview counts complete buildings once. A local cell can include whole context buildings owned by neighbors.
2. Under **Generated**, click **Studio block**. The featured site opens first when present. To choose a different center click a building and use **Inspect → Load Studio block**. **Isolate Studio model** removes the neighbors temporarily. **Proxies** restores quick shapes. Use **Near**, **Mid** and **Far** to compare actual kit meshes from the same camera. **Automatic** and **Authored** appear when the tile has active edits. The inspector retains the generated inputs and identifies the overriding project.
3. For a local bookmark use **Inspect → Share this local view or start a project**. The query parameters are `run`, `window` and `site`. These links require the same local store and viewer.
4. The browser loads up to 12 near, 24 middle or 48 far buildings, stopping before an additional building exceeds 180,000 triangles. The selected model always comes first. Other buildings keep their proxies. WebGL displays the kit albedo maps. The software fallback loads the selected building with vertex colors only. Missing or damaged assets leave the previous block or the proxies visible. The map retains its own lighting and camera.

Studio uses local X right, Y up and negative Z depth. Yaw is clockwise. The map converts the owner's anchor through its east/north scale to longitude and latitude and then to the viewed frame. It subtracts the local display elevation once. Every copy of an ID uses the owner's mesh. Generated buildings can extend across the view boundary. Full GIS surfaces, rail overlays and road connectivity keep their separate clipping and evidence rules.

## Coverage and clearance

Choose **World → Explore structures → View in 3D**. Use **Isolate structure** for the full span or **Inspect underpass** for a close view of a specific crossing. **Show neighborhood** restores the surrounding district. A local bookmark uses `run`, `window`, `scene` and optionally a one-based `passage` for this revision. The displayed rail and road reference elevations come from the saved crossing check. Their difference includes the depth of the structure. See [rail height evidence](VIADUCTS.md).

- [Map scenes](../../tools/world-store/map_scenes.py) project the saved geographic samples into the central grid before determining cuts. They retain complete structures across confirmed seams. At a shared, degree-two rail node the builder can make one transverse cut if both sections have the same elevation, continuation direction, line identity, level, gauge and dimensions. This preserves the bend without clipping the span twice. Forks, incompatible levels and differently named routes stay separate. Multi-source meshes retain all source IDs. The viewer avoids guessing a single picked ID for them.
- Each eligible rail alignment needs tagged gauge and an observed or restored sample. The current study interprets the reconstructed profile as a provisional rail head. It includes a nominal 0.30 m bed within the existing 1.20 m depth. Supports fit inside proposed pier footprints. An embankment approach has no bridge body. The trial road deck uses 0.75 m. Only verified single-direction roads with a contiguous profile and a usable lane layout become carriers. Unknown ends stay open. Unsupported alignments keep the earlier diagnostic shapes.
- For an observed or restored upper track above a supported street, the adapter reserves the full street width from the lower endpoint of each strip to 4.5 m above its higher endpoint. This is a trial design parameter. Every lower road has one owner. An unsafe crossing candidate fails independently. Other spans may still reference the same street in the map evidence.
- The [district checks](../../tools/world-store/district_gate.py) screen the generated preview against nearby buildings and neighboring structures. **Potential overlaps** reports the first conflict for a scene against its building neighbors and the first conflict per scene pair. Both members display a pair conflict. Use `scenes` for the full list and skipped categories. A warning keeps the study visible. Publication of a physical replacement requires passing the affected checks. Missing diagnostics do not establish surveyed clearance.
- The browser loads complete groups near the focus within its triangle budget. Only covered proxy strips are suppressed in generated mode. Switching to **Source layers** restores the reference. **Observed** hides reconstructed tracks. The map uses a local east scale for each latitude. The viewer rescales horizontal scene offsets from the central frame and subtracts the display elevation once. Buildings retain their owner orientation and local dimensions.

## Prepare the brief

The maintainer chooses the scope. Finish routine review first. Use an explicit site ID, repeat `--site`, or supply west, south, east and north in geographic degrees. A box selects candidates whose complete footprint bounds intersect it. An explicit list supplied with a box additionally checks required membership. Nothing in this selection grants an edit.

```sh
python3 tools/world-store/authoring.py --run RUN init --id station_shop --site SITE_ID --project PROJECT
python3 tools/world-store/authoring.py --run RUN init --id station_street --bbox WEST SOUTH EAST NORTH --project STREET
python3 tools/world-store/authoring.py --run RUN init --id span_study --scene SCENE_ID --project SPAN
```

A rectangle includes complete scenes whose geographic bounds intersect it. Add `--buildings-only` for a frontage study. Repeat `--scene` to require particular scenes. Use a fresh directory for each project. Give its path, the map checkout and the intended view to the designer. Review the generated member list before writing changes.

| Project path | Purpose |
| --- | --- |
| `AGENTS.md`, `brief.md` | Instructions, art scope, permitted IDs, reference credits and review notes |
| `context/snapshot.json` | Parent result, source objects and grid transforms. Use the run and window with the viewer for streets, approaches and adjacent structures. |
| `context/buildings/v1/{sites,traits}/ID.json` | Exact original Studio inputs. Open the pair together and keep the copies unchanged. |
| `project.json` | Closed `jh.district_edit.v1` manifest with project ID, grid, world key, kit revision, boundary, member hashes and scene membership with sorted external ports |
| `context/scenes/v1/{grid.json,sites/ID.json}` | Provisional evidence, checks and closed `jh.scene.v1` records. Project context also contains the building index, original evidence, catalog and `frames.json`. |
| `scenes/v1/edits/ID.json` | Same edit envelope as for a building, with a complete replacement scene. Use the base site hash, never a mesh hash. |
| `buildings/v1/edits/ID.json` | Optional object with exactly `id`, `base_sha256`, nonempty `reason` and the full site under `replacement` |
| `buildings/v1/traits/ID.json` | Optional complete `jh.traits.v1` replacement with matching ID. List authored values in their origins and synchronize mirrored finishes. |

The selection boundary uses east/north meters in the project grid. Exterior rings run counterclockwise, holes clockwise, with no repeated closure point. Membership controls edits. A reviewed project can retain read-only context outside its boundary. Each original digest covers exact canonical export bytes. The earlier direction hash covers a different pair before automatic review. Use the manifest's `site_sha256` for the edit's `base_sha256`. Never calculate it from a formatted browser download. A color-only change can require both the mirrored appearance field and the companion. A change to a non-mirrored trait can use the companion alone.

The context folder can serve as a private `--export` for [offline district review](../art/authoring/PROJECTS.md#review-builds). The map stage always rereads the trusted pinned base. Each project records the export grid and exact hashes. The frame sidecar contains rigid horizontal offsets only for matching scales, axes and elevation references. Check `nonrigid_grids` in `context/snapshot.json`. Pure facade edits can span different local scales. Separate structural work by compatible grid or prepare a common survey frame upstream. A failed joint study may need a narrower member list and additional source work.

## Stage, accept and undo

```sh
python3 tools/world-store/authoring.py --run RUN pin --project PROJECT
python3 tools/world-store/authoring.py --run RUN stage --project PROJECT --project STREET
python3 tools/world-store/authoring.py --run RUN bundle --revision REVISION --output NEW_DIR
python3 tools/world-store/authoring.py --run RUN activate --revision REVISION
python3 tools/world-store/authoring.py --run RUN rollback
```

- **Pin** updates the optional edit and companion hashes. It preserves the original hashes. Run it separately for every modified project. Unexpected files, links in edit paths, mismatched IDs and duplicate JSON keys fail validation.
- **Stage** takes the full desired set of projects. Omit the second argument for a single project. Conflicting writers, duplicate landmarks and stale members stop the whole set. The compiler rereads the trusted original from the run, generates all three distances, validates appearance and compares the grid, anchor, yaw, parts, physical bounds, obstacles, projections, sockets and connectivity. Ordinary decoration preserves these fields. A straight or arched passage may split a flat rectangular shell into `left`, `right` and `lintel` with the same outer dimensions and top. Keep sockets, anchor, orientation and movement data. The validator checks the opening and adjacent solids, including the sloped obstacle undersides. Scene edits may adjust structural form or support positions inside a verified envelope. They preserve the outside port list, all port values, runs, patches, reserves, carrier identities and route definitions. A bridge cannot silently disappear. The result names an immutable revision. Staging leaves the active view alone.
- **Bundle** is optional. Inspect a revision under a fresh `NEW_DIR/build.json`, `buildings/ID/{resolved.json,traits.json,near.glb,mid.glb,far.glb}` and `textures/SHA256.png`. Scene groups use `scenes/ID/resolved.json` and `scenes/ID/objects/CHILD/` with the original resolved-byte hashes and three GLBs per mesh producer. An overlay contains only its replacements and pins the underlying base. A generated revision contains the complete set.
- **Activate** is the designated reviewer's explicit acceptance. It verifies stored assets before switching the active pointer. Reopen the tile to see the change. **Rollback** switches back to the previous revision. A failed compile or an invalid revision leaves the last choice intact. To move to a changed source, compare the old context, new context and intended changes, then prepare and review a new project.
- Code belongs in the map and Studio branches. The store keeps versioned JSON in `automation/runs/RUN/studio/RESULT/` with `active.json`, `progress.json` and immutable objects. Shared Studio artifacts live in `automation/studio/`. Keep the private working directory and any map-derived changes outside the public game repository. No geometry is baked into the game here.

Automatic map extraction currently targets `road_v1`, `rail_v1` and `bridge_v1`. Other registered kit generators still require appropriate prepared inputs. A new interchange movement, guessed tunnel portal, station interior or replacement for an entire route needs separate map work. Keep source conflicts in the review record and leave the active map untouched while authoring.
