# SPDX-License-Identifier: GPL-3.0-only
"""Offline Studio previews and reversible building and transport projects."""

import argparse
from hashlib import sha256
import json
from concurrent.futures import ProcessPoolExecutor
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import building_traits
import environment
import production as p
import studio_scenes
import studio_store as store
from world_store import encode


def require(test, message):
    if not test:
        raise ValueError(message)


def open_studio(root):
    # Only the local operator may choose executable code. The HTTP server never imports it.
    source = root.resolve()/"tools"/"world-builder"
    require((source/"builder.py").is_file(), "Specify a trusted checkout containing tools/world-builder")
    sys.path.insert(0, str(source))
    import builder
    import batch
    import records
    import traits
    require(Path(builder.__file__).resolve().parent == source, "Conflicting Building Studio import")
    require(json.loads(traits.CATALOG.read_bytes()) == building_traits.CATALOG, "Trait catalogs differ")
    code = {str(f.relative_to(source)): sha256(f.read_bytes()).hexdigest()
            for f in sorted(source.rglob("*.py")) if "test" not in f.relative_to(source).parts}
    kit = builder.default_kit()
    # Lazy mesh reads extend kit.hashes. Pin the same complete inputs in every worker,
    # regardless of the order of earlier builder calls in this process.
    for key, module in kit.modules.items():
        if module["kind"] == "glb":
            for lod in ("near", "mid"):
                kit.mesh("modules", key, lod)
    for category in ("models", "landmarks"):
        for key in kit.catalog[category]:
            for lod in records.LODS:
                kit.mesh(category, key, lod)
    return builder, batch, records, kit, environment.digest([code, kit.hashes, building_traits.CATALOG])


def buildings(root, state):
    """Yield exact export pairs for whole owners, using the final reviewed environment."""
    base = p.folder(root, state["run"])
    result = p.read(base, state["result"])
    owners = p.read(base, result["seams"])["owners"]["buildings"]
    seen = set()
    for tile in state["tiles"]:
        key = tile["window"]
        require(result["sources"].get(key) == tile["source"], "Grid changed")
        env = (p.read(base, result["environments"][key]) if key in result["environments"]
               else p.tile_data(base, tile)["environment"])
        require(env["inputs"] == result["inputs"] and env["grid"]["id"] == "grid_"+key, "Wrong grid")
        for row in env["buildings"]:
            uid = row["owner"]
            if not row["record"] or owners.get(uid) != key:
                continue
            site = row["record"]
            require(site["id"] == row["traits"]["id"] == uid and uid not in seen
                    and site["grid"] == env["grid"]["id"] and building_traits.identifier(uid),
                    "Ambiguous building identity")
            seen.add(uid)
            yield uid, site, row["traits"], env["grid"]
    require(seen == owners.keys(), "Incomplete site index")


def convert(point, source, target):
    require(source["axes"] == target["axes"] == ["east", "north", "up"]
            and source["elevation"] == target["elevation"] and source["world_key"] == target["world_key"],
            "Incompatible coordinate systems")
    return [round(((source["origin_lon_lat"][i]-target["origin_lon_lat"][i]) +
                   point[i]/source["meters_per_degree"][i])*target["meters_per_degree"][i], 3)
            for i in (0, 1)]


def init(root, state, studio, args):
    import district_gate

    builder, _, records, kit, fingerprint = studio
    records.ident(args.id, "project.id")
    output = args.project.resolve()
    require(not output.exists() and not output.is_relative_to(p.HERE.parents[1]),
            "Choose a fresh project outside the repository")
    ids = set(args.site or [])
    requested = set(getattr(args, "scene", None) or [])
    require(ids or args.bbox or requested, "Select a site, scene or geographic rectangle")
    if args.bbox:
        w, s, e, n = args.bbox
        require(122 <= w < e <= 154 and 20 <= s < n <= 46, "Expected west south east north in Japan")

    def intersects(low, high):
        return high[0] >= w and low[0] <= e and high[1] >= s and low[1] <= n

    target = None
    entries, bounds, scenes, grids = {}, [], {}, {}
    if requested or (args.bbox and not getattr(args, "buildings_only", False)):
        current = store.pointer(root, state)
        base = store.read(root, state, current["base"]) if current else {}
        candidates = {uid for uid, item in base.get("scenes", {}).items()
                      if (intersects(*item["bounds"]) if args.bbox else uid in requested)}
        require(requested <= candidates, "Missing scene. Check the preview revision and selection")
        if candidates:
            require(base["studio_sha256"] == fingerprint, "Rebuild the district with this Studio checkout")
            for uid, row in sorted(studio_scenes.inputs(root, base, candidates).items()):
                grid = row["grid"]
                target = target or grid
                grids[grid["id"]] = grid
                scenes[uid] = dict(site_sha256=environment.digest(row["site"]),
                                   external_ports=row["external_ports"])
                ids.update(row["site"].get("buildings", []))
                for pt in base["scenes"][uid]["bounds"]:
                    bounds.append([round((pt[i]-target["origin_lon_lat"][i])*target["meters_per_degree"][i], 3)
                                   for i in (0, 1)])
    if ids or args.bbox:
        for uid, site, companion, grid in buildings(root, state):
            if not args.bbox and uid not in ids:
                continue
            points = [builder.grid_transform(site)((x, 0, -d))[:2]
                      for part in site["parts"] for x, d in part["outer_m"]]
            if args.bbox:
                xy = [[grid["origin_lon_lat"][i]+pt[i]/grid["meters_per_degree"][i]
                       for pt in points] for i in (0, 1)]
                if not intersects(list(map(min, xy)), list(map(max, xy))):
                    continue
            target = target or grid
            entries[uid] = dict(site_sha256=environment.digest(site), traits_sha256=environment.digest(companion))
            bounds.extend(convert(pt, grid, target) for pt in points)
            grids[grid["id"]] = grid
    require(target and ids <= entries.keys(), "No match or requested owner missing from the selection")
    if args.bbox:
        x, y = target["origin_lon_lat"]
        dx, dy = target["meters_per_degree"]
        lo, hi = [round((v-x)*dx, 3) for v in (w, e)]
        bottom, top = [round((v-y)*dy, 3) for v in (s, n)]
    else:
        xs, ys = zip(*bounds)
        lo, hi, bottom, top = min(xs), max(xs), min(ys), max(ys)
    boundary = dict(outer_m=[[lo, bottom], [hi, bottom], [hi, top], [lo, top]], holes_m=[])
    records.outline(boundary, "boundary", limit=1e9)
    project = dict(schema="jh.district_edit.v1", id=args.id, grid=target["id"],
                   world_key=target["world_key"], kit_revision=kit.revision,
                   boundary=boundary, buildings=entries, scenes=scenes)
    compatible = {k: g for k, g in grids.items() if g["meters_per_degree"] == target["meters_per_degree"]}
    frames = district_gate.frames(compatible, target["id"])
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        dest = Path(tmp)
        for sub in ("buildings/v1/edits", "buildings/v1/traits", "scenes/v1/edits"):
            (dest/sub).mkdir(parents=True)
        # The artist may use context as an offline export. Stage reads trusted originals again.
        p.export_sites(root, state, dest/"context", selection=project, frames=frames)
        snapshot = dict(result=state["result"], run=state["run"], grids=grids,
                        sources={t["window"]: t["source"] for t in state["tiles"]},
                        nonrigid_grids=sorted(grids.keys()-compatible.keys()))
        (dest/"context"/"snapshot.json").write_bytes(encode(snapshot).encode())
        (dest/"project.json").write_bytes(encode(project).encode())
        (dest/"brief.md").write_text(f"# {args.id}\n\nSource result `{state['result']}`\n\n"
            "Record scope, reference credits, unchanged connections and review here.\n", encoding="utf-8")
        (dest/"AGENTS.md").write_text(
            "# Local district project\n\n"
            "Read the brief, docs/world/AUTHORING.md and docs/art/authoring/PROJECTS.md. "
            "Keep context, original hashes and external ports intact. Limit changes to agreed IDs. "
            "Use buildings/v1/edits for full site replacements, buildings/v1/traits for companions "
            "and scenes/v1/edits for full scene edits. Keep carriers and reserves fixed. "
            "Review nonrigid_grids in context/snapshot.json before combining physical changes. "
            "Run pin and stage, inspect all three distances, and report the revision. "
            "Only the designated reviewer activates a staged set. Keep imported data outside Git.\n",
            encoding="utf-8")
        dest.rename(output)
    return dict(id=args.id, members=len(entries), scenes=len(scenes), grid=target["id"],
                nonrigid_grids=snapshot["nonrigid_grids"], result=state["result"])


def project_files(path, records, kit, refresh=False):
    """Pin replacements using the same closed schema and fixed paths as the district CLI."""
    from project_inputs import Source, parse_project

    source = Source(path)
    obj = records.strict_json(source.read("project.json"))
    records.closed(obj, "project", "schema id grid world_key kit_revision boundary buildings scenes")
    edits = {}
    for group, sub, field in (("buildings", "edits", "edit_sha256"),
                              ("buildings", "traits", "replacement_traits_sha256"),
                              ("scenes", "edits", "edit_sha256")):
        folder = f"{group}/v1/{sub}"
        files = source.names(folder)
        require(isinstance(obj[group], dict), "Bad project members")
        for uid, entry in obj[group].items():
            records.ident(uid, "member")
            require(isinstance(entry, dict), "Bad project entry")
            name = folder+"/"+uid+".json"
            digest = None
            if name in files:
                files.remove(name)
                data = records.strict_json(source.read(name), metric_precision=group == "buildings" and sub == "edits")
                digest = source.hashes[name]
                require(isinstance(data, dict) and data.get("id") == uid, "Wrong file identity")
                if sub == "edits":
                    records.closed(data, "edit", "id base_sha256 replacement reason")
                    require(data["base_sha256"] == entry.get("site_sha256")
                            and isinstance(data["replacement"], dict) and data["replacement"].get("id") == uid,
                            "Stale site edit")
                edits.setdefault(uid, {})[sub] = digest
            if refresh:
                entry.pop(field, None)
                if digest:
                    entry[field] = digest
            require(entry.get(field) == digest, "Unpinned, changed or missing project file for "+uid)
        require(not files, "Unlisted project file in "+folder)
    raw = encode(obj).encode()
    parse_project(raw, kit.revision)
    if refresh:
        p.atomic(source.path("project.json"), raw)
    return obj, edits


def check_fit(before, after):
    # Only the district clearance check can permit an edited physical opening.
    for field in ("grid", "anchor_m", "yaw_deg", "parts", "obstacles", "projections", "sockets",
                  "movements", "surfaces", "bounds_m"):
        require(before.get(field) == after.get(field), "Edit changes physical field "+field)


def render_one(studio, task):
    builder, batch, records, kit, _ = studio
    root, uid, (site, companion, grid), change = task
    digest = environment.digest([studio[-1], site, companion, grid, "preview-v1"])
    directory = root/"automation"/"studio"
    cached = directory/"index"/digest[:2]/(digest+".json")
    if not change and cached.exists():
        previous = p.read(directory, cached.read_text(encoding="ascii"))
        require(previous["source"] == digest and previous["id"] == uid, "Wrong cached model")
        model = previous["model"]
        if all(store.asset(root, model[lod], "glb").exists() for lod in records.LODS):
            for key in ("resolved", "traits"):
                p.read(directory, model[key])
            return uid, model, previous["materials"], True
    raw = encode(site).encode()
    traits = encode(companion).encode()
    try:
        def generate(edit, appearance):
            return builder.generate(site, kit, world_key=grid["world_key"], traits=appearance,
                                    original_bytes=raw, edit=edit)
        result = generate(change.get("edits"), change.get("traits", traits))
        if change and not change.get("passage_checked"):
            check_fit(generate(None, traits), result)
        files = batch.package(result)
    except ValueError as exc:
        raise ValueError(uid+" · "+str(exc)) from exc
    model = {lod: store.put(root, files[lod+".glb"], "glb") for lod in records.LODS}
    # Native GLB axes are +X east, +Y up and -Z north before clockwise yaw.
    x, y, z = result["anchor_m"]
    lon, lat = grid["origin_lon_lat"]
    mx, my = grid["meters_per_degree"]
    model.update(origin=[lon+x/mx, lat+y/my, z], yaw=result["yaw_deg"], grid=grid["id"],
                 resolved=p.pin(directory, json.loads(files["resolved.json"])),
                 traits=p.pin(directory, json.loads(files["traits.json"])))
    if change:
        model["project"] = change["project"]
    materials = {key for mesh in result["geometry"].values() for key, _ in mesh.groups if key != "SOLID"}
    if not change:
        key = p.pin(directory, dict(source=digest, id=uid, model=model, materials=sorted(materials)))
        p.atomic(cached, key.encode("ascii"))
    return uid, model, materials, False


def start_worker(checkout, fingerprint):
    global worker_studio
    worker_studio = open_studio(checkout)
    require(worker_studio[-1] == fingerprint, "Studio checkout changed during generation")


def render_task(task):
    return render_one(worker_studio, task)


def render_all(studio, tasks, jobs):
    if jobs == 1:
        for task in tasks:
            yield render_one(studio, task)
    else:
        # Only independent CPU geometry jobs run concurrently. Inference stays serial.
        root = Path(studio[0].__file__).resolve().parents[2]
        with ProcessPoolExecutor(jobs, initializer=start_worker, initargs=(root, studio[-1])) as pool:
            yield from pool.map(render_task, tasks, chunksize=8)


def compile_models(root, state, studio, paths, focus=None, jobs=1):
    builder, batch, records, kit, fingerprint = studio
    sites = {uid: (site, t, grid) for uid, site, t, grid in buildings(root, state)}
    require(focus is None or focus in sites, "Unknown preview focus")
    import district_gate, map_scenes
    current = store.pointer(root, state)
    if paths:
        require(current, "Build the generated preview before staging edits")
        base = store.read(root, state, current["base"])
        require(base["studio_sha256"] == fingerprint, "Studio changed. Rebuild generated models first.")
        rows = studio_scenes.inputs(root, base)
        projects, changes, scene_changes = district_gate.resolve(
            paths, sites, rows, kit, result=state["result"],
            bounds={k: item["bounds"] for k, item in base.get("scenes", {}).items()})
    else:
        require(not current or current["active"] == current["base"],
                "Restore the generated preview before replacing its base")
        projects, changes, scene_changes = {}, {}, None
    build = dict(schema="jh.studio_preview.v1", result=state["result"], studio_sha256=fingerprint,
                 kit_revision=kit.revision, projects=projects, textures={}, models={}, scenes={}, focus=focus)
    if paths:
        build["base"] = current["base"]
    selected = sorted(changes if paths else sites)
    landmarks = set()
    for uid, (site, _, _) in sites.items():
        route = changes.get(uid, {}).get("edits", {}).get("replacement", site)["build"]
        if route["mode"] == "landmark":
            require(route["id"] not in landmarks, "Duplicate landmark "+route["id"])
            landmarks.add(route["id"])
    reused = 0
    if not paths:
        store.progress(root, state, 0, len(selected), reused)
    tasks = ((root, uid, sites[uid], changes.get(uid, {})) for uid in selected)
    for count, (uid, model, materials, hit) in enumerate(render_all(studio, tasks, jobs), 1):
        reused += hit
        build["models"][uid] = model
        studio_scenes.textures(root, kit, build, materials)
        if count % 100 == 0 or count == len(selected):
            if not paths:
                store.progress(root, state, count, len(selected), reused)
            print(f"Building Studio · {count}/{len(selected)}", file=sys.stderr, flush=True)
    if not paths:
        rows, build["scene_report"] = map_scenes.prepare(root, state, kit)
        require(sites or rows, "No supported buildings or transport structures")
    studio_scenes.compile_scenes(root, state, kit, build, sites, rows, scene_changes)
    if paths:
        store.validate(root, build)
    revision = p.pin(store.store(root, state), build)
    if not paths:
        store.switch(root, state, revision)
        store.progress(root, state, len(selected), len(selected), reused, published=True,
                       report=build["scene_report"])
    return dict(models=len(selected), projects=projects, revision=revision, active=not paths,
                reused=reused, scenes=len(build["scenes"]),
                children=sum(len(s["objects"]) for s in build["scenes"].values()))


def write_bundle(root, state, revision, output):
    """Materialize the immutable Studio package. Keep generated and authored revisions separate."""
    require(not output.exists() and not output.is_relative_to(p.HERE.parents[1]),
            "Choose a fresh output directory outside the repository")
    build = store.read(root, state, revision)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        dest = Path(tmp)
        directory = root/"automation"/"studio"
        for uid, model in build["models"].items():
            require(building_traits.identifier(uid), "Unsafe model ID")
            path = dest/"buildings"/uid
            path.mkdir(parents=True)
            for name in ("resolved", "traits"):
                value = p.read(directory, model[name])
                (path/(name+".json")).write_bytes(encode(value).encode())
            for lod in ("near", "mid", "far"):
                (path/(lod+".glb")).write_bytes(store.serve(root, dict(kind="glb", digest=model[lod])))
        for uid, scene in build.get("scenes", {}).items():
            require(building_traits.identifier(uid), "Unsafe scene ID")
            for name, data in studio_scenes.files(root, scene):
                path = dest/"scenes"/uid/name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
        for digest in set(build["textures"].values()):
            path = dest/"textures"/(store.checksum(digest)+".png")
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(store.serve(root, dict(kind="png", digest=digest)))
        (dest/"build.json").write_bytes(encode(build).encode())
        dest.rename(output)
    return dict(revision=revision, models=len(build["models"]), scenes=len(build.get("scenes", {})))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=os.getenv("JH_WORLD_STORE"))
    parser.add_argument("--run", required=True)
    parser.add_argument("--studio", type=Path, default=os.getenv("JH_STUDIO_ROOT"), help="Trusted repository root with Building Studio")
    modes = parser.add_subparsers(dest="command", required=True)
    preview = modes.add_parser("preview")
    preview.add_argument("--focus", help="Featured site for this grid")
    preview.add_argument("--jobs", type=int, choices=range(1, 9), default=1, help="Local CPU workers")
    start = modes.add_parser("init")
    start.add_argument("--project", type=Path, required=True)
    start.add_argument("--id", required=True)
    start.add_argument("--site", action="append")
    start.add_argument("--bbox", nargs=4, type=float)
    scope = start.add_mutually_exclusive_group()
    scope.add_argument("--scene", action="append", help="Require a complete Studio scene by ID")
    scope.add_argument("--buildings-only", action="store_true", help="Omit structures from a rectangle")
    modes.add_parser("pin").add_argument("--project", type=Path, required=True)
    modes.add_parser("stage").add_argument("--project", action="append", type=Path, required=True)
    bundle = modes.add_parser("bundle", help="Write a staged preview to a new private directory")
    bundle.add_argument("--revision", required=True)
    bundle.add_argument("--output", required=True, type=Path)
    modes.add_parser("activate").add_argument("--revision", required=True)
    modes.add_parser("rollback")
    modes.add_parser("status")
    modes.add_parser("scenes", help="List generated scene IDs, windows and coverage")
    args = parser.parse_args()
    if not args.store:
        parser.error("Specify --store or set JH_WORLD_STORE")
    root = args.store.expanduser().resolve()
    if root.is_relative_to(p.HERE.parents[1]):
        parser.error("Choose a store outside this repository")
    try:
        with p.lock(root):
            state = p.load(root, args.run)
            require(state.get("result") and state["status"] == "ready", "Finish the grid first")
            command = args.command
            if command == "status":
                out = store.pointer(root, state)
            elif command == "scenes":
                current = store.pointer(root, state)
                require(current, "Build a Studio preview first")
                build = store.read(root, state, current["base"])
                out = dict(revision=current["base"], kit_revision=build["kit_revision"],
                           report=build.get("scene_report", {}),
                           scenes={k: {name: v[name] for name in ("windows", "bounds", "sources", "checks") if name in v}
                                   for k, v in build.get("scenes", {}).items()})
            elif command == "bundle":
                out = write_bundle(root, state, args.revision, args.output.resolve())
            elif command in ("activate", "rollback"):
                pointer = store.pointer(root, state)
                revision = args.revision if command == "activate" else pointer.get("previous")
                require(revision, "No previous revision")
                out = store.switch(root, state, revision)
            else:
                require(args.studio and sys.version_info >= (3, 11), "Specify --studio with Python 3.11 or later")
                studio = open_studio(args.studio)
                if command == "init":
                    out = init(root, state, studio, args)
                elif command == "pin":
                    project, edits = project_files(args.project, studio[2], studio[3], refresh=True)
                    out = dict(id=project["id"], edited=sorted(edits))
                else:
                    out = compile_models(root, state, studio, args.project if command == "stage" else [],
                                         getattr(args, "focus", None), getattr(args, "jobs", 1))
            print(encode(out))
    except p.ERRORS + (KeyError, TypeError, ImportError, AttributeError) as exc:
        parser.exit(1, f"Studio preview stopped — {exc}\n")


if __name__ == "__main__":
    main()
