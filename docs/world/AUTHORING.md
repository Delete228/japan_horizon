# Building projects on a generated map

[Roadmap](ROADMAP.md) · [Production](PRODUCTION.md) · [Special sites](SPECIAL_SITES.md) · [Map compiler](../../tools/world-store/authoring.py)

Stage 5.7 prepares bounded private projects after routine review. Stage 5.8 previews the current Building Studio kit in the desktop viewer. Both consume the same final owners and exact site and trait bytes as `production.py export`. Raw maps, project context, photos, checkpoints, meshes and texture copies stay outside the repository. The project format follows `docs/art/authoring/PROJECTS.md` on the generator brief branch. The supported subset covers individual buildings and groups of buildings on a street. Transport and structure edits remain blocked until the scene builder and port checks are available.

## Build and inspect a grid

Use Python 3.11 or later for Studio. Set `JH_WORLD_STORE` to the private store and `JH_STUDIO_ROOT` to a trusted checkout containing `tools/world-builder`, its matching `art` tree and the same trait catalog. A local operator selects the code. The server can only return stored geometry and textures. It cannot run a generator or open a path supplied by a client.

```sh
python3 tools/world-store/authoring.py --run RUN preview --jobs 4 --focus SITE_ID
python3 tools/world-store/authoring.py --run RUN status
python3 tools/world-store/serve.py --open
```

Replace uppercase placeholders. Both `--focus` and `--jobs` are optional. The default is one CPU process. Worker counts from 1 to 8 change only local mesh generation. The inference queue always runs serially. The kit loader validates assets. A cache entry requires identical site, companion, grid, kit files, builder code and catalog. Each complete preview links to a published map digest. A new map digest needs its own preview. Cached meshes remain reusable. Studio progress reports the last completed checkpoint and how many buildings were reused.

1. Choose **Grid**, the run, and a ready cell. The overview counts complete buildings once. A local cell can include whole context buildings owned by neighbors.
2. Under **Generated**, click **Studio block**. The featured site opens first when present. To choose a different center click a building and use **Inspect → Load Studio block**. **Isolate Studio model** removes the neighbors temporarily. **Proxies** restores quick shapes. Use **Near**, **Mid** and **Far** to compare actual kit meshes from the same camera. **Automatic** and **Authored** appear when the tile has active edits. The inspector retains the generated inputs and identifies the overriding project.
3. For a local bookmark use **Inspect → Share this local view or start a project**. The query parameters are `run`, `window` and `site`. These links require the same local store and viewer.
4. The browser loads up to 12 near, 24 middle or 48 far buildings, stopping before an additional building exceeds 180,000 triangles. The selected model always comes first. Other buildings keep their proxies. WebGL displays the kit albedo maps. The software fallback loads the selected building with vertex colors only. Missing or damaged assets leave the previous block or the proxies visible. The map retains its own lighting and camera.

Studio uses local X right, Y up and negative Z depth. Yaw is clockwise. The map converts the owner's anchor through its east/north scale to longitude and latitude and then to the viewed frame. It subtracts the local display elevation once. Every copy of an ID uses the owner's mesh. Generated buildings can extend across the view boundary. Full GIS surfaces, rail overlays and road connectivity keep their separate clipping and evidence rules.

## Prepare the brief

The maintainer chooses the scope. Finish routine review first. Use an explicit site ID, repeat `--site`, or supply west, south, east and north in geographic degrees. A box selects candidates whose complete footprint bounds intersect it. An explicit list supplied with a box additionally checks required membership. Nothing in this selection grants an edit.

```sh
python3 tools/world-store/authoring.py --run RUN init --id station_shop --site SITE_ID --project PROJECT
python3 tools/world-store/authoring.py --run RUN init --id station_street --bbox WEST SOUTH EAST NORTH --project STREET
```

Use a fresh directory for each project. Give its path, the map checkout and the intended view to the designer. Review the generated member list before writing changes.

| Project path | Purpose |
| --- | --- |
| `AGENTS.md`, `brief.md` | Instructions, art scope, permitted IDs, reference credits and review notes |
| `context/snapshot.json` | Parent result, source objects and grid transforms. Use the run and window with the viewer for streets, approaches and adjacent structures. |
| `context/buildings/v1/{sites,traits}/ID.json` | Exact original Studio inputs. Open the pair together and keep the copies unchanged. |
| `project.json` | Closed `jh.district_edit.v1` manifest with project ID, grid, world key, kit revision, boundary, member hashes and empty scenes |
| `buildings/v1/edits/ID.json` | Optional object with exactly `id`, `base_sha256`, nonempty `reason` and the full site under `replacement` |
| `buildings/v1/traits/ID.json` | Optional complete `jh.traits.v1` replacement with matching ID. List authored values in their origins and synchronize mirrored finishes. |

The selection boundary uses east/north meters in the project grid. Exterior rings run counterclockwise, holes clockwise, with no repeated closure point. Membership controls edits. A reviewed project can retain read-only context outside its boundary. Each original digest covers exact canonical export bytes. The earlier direction hash covers a different pair before automatic review. Use the manifest's `site_sha256` for the edit's `base_sha256`. Never calculate it from a formatted browser download. A color-only change can require both the mirrored appearance field and the companion. A change to a non-mirrored trait can use the companion alone.

## Stage, accept and undo

```sh
python3 tools/world-store/authoring.py --run RUN pin --project PROJECT
python3 tools/world-store/authoring.py --run RUN stage --project PROJECT --project STREET
python3 tools/world-store/authoring.py --run RUN bundle --revision REVISION --output NEW_DIR
python3 tools/world-store/authoring.py --run RUN activate --revision REVISION
python3 tools/world-store/authoring.py --run RUN rollback
```

- **Pin** updates the optional edit and companion hashes. It preserves the original hashes. Run it separately for every modified project. Unexpected files, links in edit paths, mismatched IDs and duplicate JSON keys fail validation.
- **Stage** takes the full desired set of projects. Omit the second argument for a single project. Conflicting writers, duplicate landmarks and stale members stop the whole set. The compiler rereads the trusted original from the run, generates all three distances, validates appearance and compares the grid, anchor, yaw, parts, physical bounds, obstacles, projections, sockets and connectivity. These must stay unchanged. The result names an immutable revision. Staging leaves the active view alone.
- **Bundle** is optional. Inspect a revision under a fresh `NEW_DIR/build.json`, `buildings/ID/{resolved.json,traits.json,near.glb,mid.glb,far.glb}` and `textures/SHA256.png`. An overlay contains only its replacements and pins the underlying base. A generated revision contains the complete set.
- **Activate** is the designated reviewer's explicit acceptance. It verifies stored assets before switching the active pointer. Reopen the tile to see the change. **Rollback** switches back to the previous revision. A failed compile or an invalid revision leaves the last choice intact. To move to a changed source, compare the old context, new context and intended changes, then prepare and review a new project.
- Code belongs in the map and Studio branches. The store keeps versioned JSON in `automation/runs/RUN/studio/RESULT/` with `active.json`, `progress.json` and immutable objects. Shared Studio artifacts live in `automation/studio/`. Keep the private working directory and any map-derived changes outside the public game repository. No geometry is baked into the game here.

A station exit can already group its shopfronts across tiles. A new arch, raised pedestrian deck, rail pier or interchange movement would require changed physical space. The current bridge rejects that revision. Preserve the generated streets and rails for comparison until the district generator can verify affected neighbors, passages and external connections.
