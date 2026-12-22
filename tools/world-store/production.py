# SPDX-License-Identifier: GPL-3.0-only
"""Checkpoint a local grid and route only disputed facts to bounded review."""
import argparse
from contextlib import contextmanager
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import BadZipFile
from zlib import error as CompressionError

import automatic
import building_traits
import environment
import registry
import review_queue
import review_tasks
import tile_seams
import transport_repair
from world_store import encode

SCHEMA = "jh.production.v1"
HERE = Path(__file__).resolve().parent
NAME = re.compile("[a-z][a-z0-9_]{0,47}")
WINDOW = re.compile("[0-9a-f]{20}")
ERRORS = (ValueError, OSError, EOFError, sqlite3.Error, BadZipFile, CompressionError)


def folder(root, run):
    if not isinstance(run, str) or not NAME.fullmatch(run):
        raise ValueError("Expected a short lowercase batch ID")
    return root / "automation" / "runs" / run


@contextmanager
def lock(root, name="generation"):
    """Serialize registry writers. Process exit releases the OS lock even after interruption."""
    store = root / "automation"
    store.mkdir(parents=True, exist_ok=True)
    with (store/(name+".lock")).open("a+b") as stream:
        try:
            if os.name == "nt":
                import msvcrt
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError(f"Another {name} process is using the store") from exc
        yield


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def pin(base, data):
    raw = encode(data).encode()
    key = sha256(raw).hexdigest()
    path = base / "objects" / (key+".json.gz")
    if not path.exists():
        atomic(path, gzip.compress(raw, compresslevel=2, mtime=0))
    else:
        read(base, key)  # Verify an existing object before referring to it again.
    return key


def read(base, key):
    if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{64}", key):
        raise ValueError("Invalid checkpoint key")
    raw = gzip.decompress((base/"objects"/(key+".json.gz")).read_bytes())
    if sha256(raw).hexdigest() != key:
        raise ValueError("Checkpoint checksum mismatch")
    return json.loads(raw)


def save(base, state):
    atomic(base/"manifest.json", encode(state).encode())


def load(root, run):
    state = json.loads((folder(root, run)/"manifest.json").read_bytes())
    if state.get("schema") != SCHEMA or state.get("run") != run:
        raise ValueError("Invalid production manifest")
    return state


def grid(center, side):
    """Integer neighbors share exactly the same edge, even for a drawn center."""
    from serve import selection
    w, s, e, n = selection(list(center))
    if type(side) is not int or side not in (1, 3, 5):
        raise ValueError("Select a centered grid of 1, 3 or 5 tiles per side")

    def shift(a, b, i):
        return a if i == 0 else b if i == 1 else round(a+(b-a)*i, 12)

    offsets = range(-(side//2), side//2+1)
    tiles = []
    for x in offsets:
        for y in offsets:
            bbox = [shift(w,e,x), shift(s,n,y), shift(w,e,x+1), shift(s,n,y+1)]
            selection(bbox)
            tiles.append(dict(x=x, y=y, window=environment.digest(bbox)[:20], bbox=bbox, status="pending"))
    return sorted(tiles, key=lambda t: (abs(t["x"])+abs(t["y"]), -t["y"], t["x"]))


def plan(root, run, center, side):
    base = folder(root, run)
    if (base/"manifest.json").exists():
        state = load(root, run)
        if state["center"] != center or state["side"] != side:
            raise ValueError("Use a different batch ID for a different grid")
        return state
    origin = registry.restore(root, center, False)
    if not origin["features"] or environment.digest(origin["bbox"])[:20] != center:
        raise ValueError("Select a saved, nonempty center window")
    state = dict(schema=SCHEMA, run=run, center=center, side=side, status="planned",
                 tiles=grid(origin["bbox"], side))
    save(base, state)
    return state


def reprocess(root, run, parent):
    """Pin the original pre-review sources, independent of mutable selections and later approvals."""
    base = folder(root, run)
    if base.exists():
        raise ValueError("Reprocessing needs a fresh batch ID. Use resume for an existing batch.")
    old = load(root, parent)
    if old["status"] != "ready" or not old.get("result"):
        raise ValueError("Reprocessing requires a finished grid")
    result = read(folder(root, parent), old["result"])
    tiles = grid(old["tiles"][0]["bbox"], old["side"])
    if (old["center"] != tiles[0]["window"]
            or result["sources"] != {t["window"]: t["source"] for t in old["tiles"]}
            or set(result["sources"]) != {t["window"] for t in tiles}):
        raise ValueError("Parent grid disagrees with its published sources")
    for tile in tiles:
        tile["original"] = result["sources"][tile["window"]]
    state = dict(schema=SCHEMA, run=run, center=old["center"], side=old["side"],
                 parent=parent, parent_result=old["result"], status="planned", tiles=tiles)
    save(base, state)
    return state


def prepare(root, state, progress, photo_limit):
    """Resolve shared road evidence once, before freezing the inputs to review."""
    if "result" in state or state.get("prepared"):
        return
    base = folder(root, state["run"])
    spec = environment.configuration(root)
    progress("Matching road sections across the grid")
    index = tile_seams.combine([tile_seams.support(tile_data(base, t)) for t in state["tiles"]])
    previews = {}
    updates = []
    for tile in state["tiles"]:
        data = tile_data(base, tile)
        if data["environment"]["inputs"] != environment.fingerprint(spec):
            raise ValueError("Direction or rules changed during collection. Start a new run.")
        if transport_repair.repair(data, index):
            data["environment"] = environment.build(data, spec)
            tile = dict(tile, source=pin(base, data))
            summary(tile, data)
        updates.append(tile)
        if photo_limit:
            for rank, preview in enumerate(review_tasks.road_previews(data)):
                previews[preview] = min(rank, previews.get(preview, rank))
    if photo_limit:
        import context_layers
        cached = review_tasks.cached(root)
        pending = sorted(previews.keys()-cached.keys(), key=lambda k: (previews[k], k))
        fetched = 0
        progress(f"Fetching up to {min(len(pending), photo_limit)} eligible road previews")
        for key in pending[:photo_limit]:
            try:
                if context_layers.thumbnail(root, key, True):
                    fetched += 1
            except ERRORS as exc:
                progress("Skipped photo · "+str(exc)[:140])
        state["photo_fetch"] = dict(eligible=len(previews), attempts=min(len(pending), photo_limit),
                                    fetched=fetched)
    state.update(tiles=updates, prepared=True, photos=pin(base, review_tasks.cached(root)))
    save(base, state)


def acquire_tile(root, tile, online, progress):
    import serve
    key = tile["window"]
    data = None
    if registry.has_window(root, key):
        data = registry.restore(root, key, False)
        if (not data["features"] or "reconstruction" not in data or "graph" not in data
                or data.get("transport_version") != 1):
            data = None
        elif data["reconstruction"].get("version") != serve.rail_profile.VERSION:
            serve.rail_profile.build(root, data)
            environment.ensure(root, data, progress, force=True)
    if data is None:
        data = serve.area(root, tuple(tile["bbox"]), progress, online, persist=False)
        if not data["features"]:
            raise ValueError("No source objects. Supply coverage before retrying.")
        # Batch sources are independently pinned. Never overwrite a viewer selection.
        data.update(window=key, saved=True, online=False)
    environment.ensure(root, data, progress)
    return data


def summary(tile, data):
    env = data["environment"]
    tile["repairs"] = dict(data.get("transport_repairs", {}))
    for row in env["buildings"]:
        for key in row.get("repairs", []):
            tile["repairs"][key] = tile["repairs"].get(key, 0)+1
    tile.update(features=len(data["features"]), buildings=env["stats"]["buildings"],
                unresolved=env["stats"]["unresolved"], objects=len(env["objects"]),
                streets=sum(f["kind"] == "street" for f in data["features"]),
                railways=sum(f["kind"] == "railway" for f in data["features"]),
                notices=len(data.get("warnings", [])))


def collect(root, state, online=False, progress=print, limit=None, *, checkpoint=None):
    base = folder(root, state["run"])
    if all(t["status"] == "ready" for t in state["tiles"]):
        return state
    state["status"] = "generating"
    save(base, state)
    count = 0
    for tile in sorted(state["tiles"], key=lambda t:t.get("attempts", 0)):
        if tile["status"] == "ready":
            continue
        if limit is not None and count >= limit:
            break
        count += 1
        tile["attempts"] = tile.get("attempts", 0)+1
        tile["status"] = "running"
        tile.pop("error", None)
        save(base, state)
        progress("Generating tile ({x:+d}, {y:+d})".format(**tile))
        try:
            if "parent" in state:
                data = tile_data(folder(root, state["parent"]), dict(tile, source=tile["original"]))
                environment.ensure(root, data, progress, force=True)
            else:
                data = acquire_tile(root, tile, online, progress)
            if list(data["bbox"]) != tile["bbox"]:
                raise ValueError("Unexpected tile bounds")
            data["bbox"] = list(data["bbox"])
            summary(tile, data)
            tile["source"] = pin(base, data)
            tile["status"] = "ready"
        except ERRORS as exc:
            tile.update(status="failed", error=str(exc)[:240])
            progress("Tile failed · "+tile["error"])
        save(base, state)
        if checkpoint:
            checkpoint()
    state["status"] = "collected" if all(t["status"] == "ready" for t in state["tiles"]) else "partial"
    save(base, state)
    return state

def tile_data(base, tile):
    data = read(base, tile["source"])
    if data.get("window") != tile["window"] or data.get("bbox") != tile["bbox"]:
        raise ValueError("Wrong source snapshot for tile")
    return data


def previous_values(environment, changes):
    """Identify actual edits separately from decisions confirming the draft."""
    previous = {}
    for row in environment["buildings"]:
        owner, record = row["owner"], row["record"]
        if owner not in changes or not record:
            continue
        for field, edit in changes[owner].items():
            before = record[field] if field in ("style", "use") else record["parts"][0][field]
            if edit["value"] != before:
                previous.setdefault(owner, {})[field] = before
    return previous


def validate_changes(before, after, changes, rebuild=None, pinned=None):
    previous = {b["owner"]: b for b in before["buildings"]}
    current = {b["owner"]: b for b in after["buildings"]}
    if previous.keys() != current.keys():
        raise automatic.UnsafeChange("A review changed the set of sites", changes)
    failed = set()
    for owner, row in current.items():
        old = previous[owner]
        if (bool(row["record"]) != bool(old["record"])
                or set(row["issues"]).difference(old["issues"])
                or (old.get("approach") and not row.get("approach"))):
            failed.add(owner)
        if owner in changes and row.get("review") != changes[owner]:
            failed.add(owner)
    if failed:
        raise automatic.UnsafeChange("Review introduced a site or access problem at " + min(failed),
                                     failed & changes.keys() or changes)
    def object_ids(env):
        return {o["id"] for o in env["objects"]}

    source = object_ids(before)
    if source != object_ids(after):
        # Several doors can move on one tile while just one displaces a pole.
        # Bisect the proposed moves. Never drop existing decisions during a probe.
        fixed = pinned or {}
        moved = sorted(uid for uid in changes if changes[uid] != fixed.get(uid)
                       and previous[uid].get("approach") != current[uid].get("approach"))
        if rebuild and len(moved) > 1:
            baseline = {k: v for k, v in changes.items() if k not in moved}
            baseline.update({k: fixed[k] for k in moved if k in fixed})
            while len(moved) > 1:
                mid = len(moved)//2
                trial = dict(baseline)
                trial.update({k: changes[k] for k in moved[:mid]})
                if object_ids(rebuild(trial)) != source:
                    moved = moved[:mid]
                else:
                    baseline = trial
                    moved = moved[mid:]
        raise automatic.UnsafeChange(review_queue.NEIGHBOR_HOLD, moved or changes)


def finish(root, state, progress=print, finalize=False, photo_limit=0, recheck=False):
    """Publish a consistent set of validated outputs via one manifest replacement."""
    run = state["run"]
    base = folder(root, run)
    if any(t["status"] != "ready" for t in state["tiles"]):
        raise ValueError("Resume unfinished tiles before applying decisions")
    spec = environment.configuration(root)
    inputs = environment.fingerprint(spec)
    prepare(root, state, progress, photo_limit)
    # Viewing a thumbnail later must not silently retire an approval.
    photos = read(base, state["photos"])
    progress("Checking identities and shared boundaries")
    compact, candidates, memberships, blocked = [], [], {}, set()
    for tile in state["tiles"]:
        data = tile_data(base, tile)
        if data["environment"]["inputs"] != inputs:
            raise ValueError("Direction or rules changed. Start a new run for the new inputs.")
        compact.append(dict(tile, data=tile_seams.compact(data)))
        memberships[tile["window"]] = {r["owner"] for r in data["environment"]["buildings"]}
        candidates.extend(review_tasks.candidates(data, photos))
        if finalize:
            blocked.update(automatic.protected(data))
    original = tile_seams.build(compact)
    inventory = review_tasks.inventory(candidates, original)
    queue = review_queue.Queue(root, run)
    queue.sync(inventory, suggest=True)
    if recheck and finalize:
        progress(f"Rechecking {queue.recheck_neighbors()} held neighbor proposals")
    pinned = review_tasks.patches(queue.accepted(), inventory)

    def assemble(changes):
        outputs, updated, changed = {}, [], set()
        progress(f"Validating choices on {len(changes)} sites")
        for item in compact:
            key = item["window"]
            local = {k: changes[k] for k in memberships[key] & changes.keys()}
            if local:
                data = tile_data(base, item)
                env = environment.build(data, spec, reviews=local)
                validate_changes(data["environment"], env, local,
                                 (lambda trial: environment.build(data, spec, reviews=trial)) if finalize else None,
                                 pinned)
                changed.update(owner for owner in previous_values(data["environment"], local)
                               if original["owners"]["buildings"].get(owner) == key)
                data["environment"] = env
                item = dict(item, data=tile_seams.compact(data))
                outputs[key] = pin(base, env)
            updated.append(item)
        seams = tile_seams.build(updated) if changes else original
        old_issues = {encode(i) for i in original["issues"]}
        conflicts = [i for i in seams["issues"] if encode(i) not in old_issues]
        if conflicts:
            owners = {issue["owner"] for issue in conflicts} & changes.keys()
            raise automatic.UnsafeChange("Review introduced a boundary conflict", owners or changes)
        result = dict(schema="jh.production_result.v1", inputs=inputs, changes=changes,
                      sources={t["window"]: t["source"] for t in state["tiles"]},
                      environments=outputs, seams=pin(base, seams))
        return dict(status="ready", result=pin(base, result), stats=seams["stats"],
                    reviewed_sites=len(changes), changed_sites=len(changed), reviewed_tiles=len(outputs))

    if finalize:
        blocked.update(i["owner"] for i in original["issues"] if i["code"] == "seam_buildings")
        published = automatic.decide(root, queue, inventory, blocked, assemble)
    else:
        published = assemble(review_tasks.patches(queue.accepted(), inventory))
    state.update(published)
    save(base, state)
    return state


def status(root, state):
    queue = review_queue.Queue(root, state["run"])
    counts = queue.by_window()
    tiles = [dict(t, review=counts.get(t["window"], {})) for t in state["tiles"]]
    import studio_store
    return dict(state, tiles=tiles, queue=queue.stats(), studio=studio_store.status(root, state))


def overview(root):
    runs = []
    for path in sorted((root/"automation"/"runs").glob("*/manifest.json")):
        if not NAME.fullmatch(path.parent.name):
            continue
        try:
            runs.append(status(root, load(root, path.parent.name)))
        except ERRORS:
            runs.append(dict(run=path.parent.name, status="unreadable", tiles=[]))
    return {"runs": runs}


def snapshot(root, request):
    if (not isinstance(request, dict) or set(request) != {"run", "window"}
            or not isinstance(request["window"], str) or not WINDOW.fullmatch(request["window"])):
        raise ValueError("Expected a batch and window ID")
    run, key = request["run"], request["window"]
    base = folder(root, run)
    state = load(root, run)
    tile = next((t for t in state["tiles"] if t["window"] == key and t["status"] == "ready"), None)
    if not tile:
        raise ValueError("Tile is unavailable")
    data = tile_data(base, tile)
    detail = dict(run=run, x=tile["x"], y=tile["y"], repairs=[])
    if state.get("result"):
        result = read(base, state["result"])
        if result["sources"].get(key) != tile["source"]:
            raise ValueError("Stale assembly")
        if key in result["environments"]:
            detail["previous"] = previous_values(data["environment"], result["changes"])
            data["environment"] = read(base, result["environments"][key])
        detail["repairs"] = tile_seams.apply(data, read(base, result["seams"]), key)
        import studio_store
        try:
            detail["studio"] = studio_store.describe(root, state, data)
        except ERRORS + (KeyError, TypeError):
            data.setdefault("warnings", []).append("Studio preview unavailable. Check the saved build.")
    # Suggestions are live inspector context. Keep them out of the immutable
    # source, assembly hash, generated environment and building exports.
    if (root/"automation"/"queue.sqlite3").is_file():
        queue = review_queue.Queue(root, run)
        detail["proposals"] = queue.building_proposals(key)
        detail["road_observations"] = queue.road_observations(key)
    return dict(data, batch=detail, online=False)


def export_sites(root, state, target, *, selection=None, frames=None):
    """Export one site/traits pair per assembled owner from the last published result."""
    import studio_store, studio_scenes
    target = target.expanduser().resolve()
    if target.is_relative_to(HERE.parents[1]) or target.exists():
        raise ValueError("Choose a new output folder outside the repository")
    if state["status"] != "ready" or not state.get("result"):
        raise ValueError("Finish the grid before exporting its buildings")
    base = folder(root, state["run"])
    result = read(base, state["result"])
    owners = read(base, result["seams"])["owners"]["buildings"]
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as tmp:
        output = Path(tmp)/"buildings"/"v1"
        for sub in ("sites", "traits", "evidence"):
            (output/sub).mkdir(parents=True)
        grids, entries = {}, {}
        world_key = None
        for tile in state["tiles"]:
            key = tile["window"]
            if result["sources"].get(key) != tile["source"]:
                raise ValueError("Grid changed during export")
            data = tile_data(base, tile)
            env = (read(base, result["environments"][key]) if key in result["environments"]
                   else data["environment"])
            grid = env["grid"]
            if (env["inputs"] != result["inputs"] or
                    (world_key is not None and grid["world_key"] != world_key)):
                raise ValueError("Inconsistent environment inputs")
            world_key = grid["world_key"]
            grids[key] = dict(grid=grid, bbox=tile["bbox"], sources=data["sources"], source=tile["source"])
            for row in env["buildings"]:
                site = row.get("record")
                if not site or owners.get(site["id"]) != key:
                    continue
                if selection is not None and site["id"] not in selection["buildings"]:
                    continue
                if site["grid"] != grid["id"] or row["owner"] != site["id"]:
                    raise ValueError("Site and owning grid disagree")
                files = environment.write_site(output, row)
                entries[site["id"]] = dict(window=key, hashes=files, review=row.get("review", {}))
        if entries.keys() != (owners.keys() if selection is None else selection["buildings"].keys()):
            raise ValueError("Incomplete owner export")
        index = dict(schema="jh.grid_sites.v1", result=state["result"], world_key=world_key,
                     catalog_sha256=environment.digest(building_traits.CATALOG), grids=grids, entries=entries)
        (output/"catalog.json").write_bytes(encode(building_traits.CATALOG).encode())
        (output/"grid.json").write_bytes(encode(index).encode())
        if frames:
            (Path(tmp)/"frames.json").write_bytes(encode(frames).encode())
        current = studio_store.pointer(root, state)
        count = 0
        if current:
            preview = studio_store.read(root, state, current["base"])
            count = studio_scenes.export(root, preview, Path(tmp),
                                         None if selection is None else selection["scenes"])
        if selection is not None and count != len(selection["scenes"]):
            raise ValueError("Incomplete scene export")
        Path(tmp).rename(target)
    summary = dict(sites=len(entries), tiles=len(grids), result=state["result"], world_key=world_key)
    if count:
        summary["scenes"] = count
    return summary


def commands(root, args):
    mode, run = args.mode, args.run
    def report(text):
        print(text, file=sys.stderr, flush=True)

    if mode in ("generate", "reprocess", "resume", "apply", "finalize"):
        with lock(root):
            if mode == "generate":
                from serve import PILOT
                center = args.center or environment.digest(PILOT)[:20]
                state = plan(root, run, center, args.side)
            elif mode == "reprocess":
                state = reprocess(root, run, args.from_run)
            else:
                state = load(root, run)
            if mode in ("generate", "resume", "reprocess"):
                if args.limit is not None and args.limit < 1:
                    raise ValueError("Expected a positive tile limit")
                if getattr(args, "photos", 0):
                    if state.get("prepared") or "photos" in state:
                        raise ValueError("Photo inputs are pinned. Use a new run for additional photos.")
                    state["photo_limit"] = args.photos
                collect(root, state, args.online, report, args.limit)
                if any(t["status"] != "ready" for t in state["tiles"]):
                    return status(root, state)
            settle = mode == "finalize" or (mode in ("generate", "resume", "reprocess")
                                             and ("parent" in state or getattr(args, "studio", None))
                                             and not args.propose_only and not args.qwen)
            finish(root, state, report, finalize=settle, recheck=getattr(args, "recheck_neighbors", False),
                   photo_limit=state.get("photo_limit", 0) if getattr(args, "online", False) else 0)
        if getattr(args, "qwen", None):
            import review_worker
            queue = review_queue.Queue(root, run)
            try:
                review_worker.dispatch(root, queue, "opencode", args.qwen, None, args.image, report, qwen=True)
            finally:
                if not args.propose_only:
                    with lock(root):
                        state = finish(root, load(root, run), report, finalize=True)
        if getattr(args, "studio", None):
            import authoring
            with lock(root):
                state = load(root, run)
                authoring.compile_models(root, state, authoring.open_studio(args.studio), [],
                                         jobs=args.jobs, focus=args.focus)
        return status(root, state)
    state = load(root, run)
    if mode == "export":
        return export_sites(root, state, args.output)
    if mode == "status":
        return status(root, state)
    queue = review_queue.Queue(root, run)
    if mode == "tasks":
        if args.id:
            return queue.get(args.id)
        return queue.list(args.status, args.limit, args.offset, args.manual)
    if mode == "budget":
        return queue.configure(args.calls, args.tokens, args.images)
    if mode == "history":
        return queue.history(args.id, args.limit)
    with lock(root):
        if mode == "propose":
            return queue.propose(args.id, args.revision, args.answer, args.reason)
        if mode in ("approve", "reject"):
            return getattr(queue, mode)(args.id, args.revision, args.reason, args.answer)
        return getattr(queue, mode)(args.id, args.revision, args.reason)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--store", type=Path, default=os.getenv("JH_WORLD_STORE"))
    parser.add_argument("--run", required=True, help="Stable lowercase batch ID")
    modes = parser.add_subparsers(dest="mode", required=True)
    for name in ("generate", "resume", "reprocess"):
        cmd = modes.add_parser(name, allow_abbrev=False)
        if name == "generate":
            cmd.add_argument("--center", help="Saved window ID (default Akihabara)")
            cmd.add_argument("--side", type=int, choices=(1, 3, 5), default=3)
        if name == "reprocess":
            cmd.add_argument("--from-run", required=True, help="Reuse the original sources of this published grid")
        cmd.add_argument("--studio", type=Path, help="Build local previews from a trusted Studio checkout")
        cmd.add_argument("--jobs", type=int, choices=range(1, 9), default=1, help="Local CPU mesh workers")
        cmd.add_argument("--focus", help="Featured building ID for the Studio block")
        cmd.add_argument("--photos", type=int, default=0, help="Fetch up to N licensed road previews with --online")
        cmd.add_argument("--limit", type=int, help="Stop after this many new tile attempts")
        cmd.add_argument("--online", action="store_true", help="Allow missing public map downloads")
        cmd.add_argument("--qwen", type=int, metavar="N",
                         help="Send up to N questions to the configured OpenCode Qwen model in sequence")
        cmd.add_argument("--image", action="store_true", help="Allow verified cached thumbnails with --qwen")
        cmd.add_argument("--propose-only", action="store_true", help="Leave Qwen answers for manual review")
    final = modes.add_parser("finalize", help="Automatically validate and settle routine Qwen and rule proposals")
    final.add_argument("--recheck-neighbors", action="store_true",
                       help="Retry proposals held by a previous street object check without new model calls")
    modes.add_parser("apply", help="Rebuild with current approvals from pinned sources")
    modes.add_parser("status")
    output = modes.add_parser("export", help="Export unique Building Studio site and trait pairs")
    output.add_argument("--output", type=Path, required=True, help="Fresh private directory")
    budget = modes.add_parser("budget")
    for key in review_queue.LIMITS:
        budget.add_argument("--"+key, type=int)
    for name in ("tasks", "history"):
        cmd = modes.add_parser(name)
        cmd.add_argument("--limit", type=int, default=20)
        cmd.add_argument("--id")
        if name == "tasks":
            cmd.add_argument("--status", choices=review_queue.STATES)
            cmd.add_argument("--offset", type=int, default=0)
            group = cmd.add_mutually_exclusive_group()
            group.add_argument("--manual", action="store_true", default=None)
            group.add_argument("--automatic", dest="manual", action="store_false", default=None)
    for name in ("propose", "approve", "reject", "retry", "revoke"):
        cmd = modes.add_parser(name, allow_abbrev=False)
        for key in ("id", "revision", "reason"):
            cmd.add_argument("--"+key, required=True)
        if name in ("propose", "approve", "reject"):
            cmd.add_argument("--answer", required=True)
    args = parser.parse_args(argv)
    if getattr(args, "qwen", None) is not None and not 1 <= args.qwen <= 1000:
        parser.error("--qwen expects 1 to 1000 questions")
    if getattr(args, "image", False) and not args.qwen:
        parser.error("--image requires --qwen N")
    if getattr(args, "studio", None):
        if sys.version_info < (3, 11) or not (args.studio/"tools"/"world-builder"/"builder.py").is_file():
            parser.error("--studio needs Python 3.11+ and a trusted checkout with tools/world-builder")
    elif getattr(args, "jobs", 1) != 1 or getattr(args, "focus", None):
        parser.error("--jobs and --focus require --studio")
    if getattr(args, "photos", 0) and (not args.online or not 1 <= args.photos <= 100):
        parser.error("--photos requires --online and a count between 1 and 100")
    if not args.store:
        parser.error("Specify --store or set JH_WORLD_STORE")
    root = args.store.expanduser().resolve()
    if root.is_relative_to(HERE.parents[1]):
        parser.error("Use a private store outside the repository")
    try:
        result = commands(root, args)
        print(encode(result))
        if (args.mode in ("generate", "resume", "reprocess")
                and any(t["status"] == "failed" for t in result["tiles"])):
            parser.exit(1, "Some tiles failed. Inspect status and resume.\n")
    except ERRORS as exc:
        parser.exit(1, f"Production stopped — {exc}\n")


if __name__ == "__main__":
    main()
