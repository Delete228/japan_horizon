"""Resolve private authoring projects without modifying an export or selecting an active build.

SPDX-License-Identifier: GPL-3.0-only
"""

import math
from copy import deepcopy
from itertools import combinations
from pathlib import Path

import batch
import builder
from kit import canonical, digest
from project_inputs import (
    BUILD,
    SCENE,
    Source,
    check_edits,
    document,
    parse_project,
    read_index,
    read_pair,
)
from records import closed, fields, ident, length, require, vector
from scene_geometry import mm
from scene_package import add_package, package_scene, publish
from traits import ensure_synced
from traits import read as read_traits


def _frames(export, index, target):
    """Only the map producer can certify rigid transforms between survey windows."""
    frames = {}
    for item in index["grids"].values():
        require(isinstance(item, dict), "grids", "invalid window")
        grid = item.get("grid", item)
        require(isinstance(grid, dict), "grids", "invalid grid")
        key = ident(grid.get("id"), "grid.id")
        require(key not in frames or frames[key] == grid, key, "conflicting grid definitions")
        frames[key] = grid
    require(target in frames, "project.grid", "missing target grid")
    datum = frames[target].get("elevation")
    require(
        isinstance(datum, str) and datum.strip() and datum.lower() not in ("unknown", "unresolved"),
        "grid.elevation",
        "unresolved vertical reference",
    )
    transforms = {target: {"offset_m": [0, 0, 0], "yaw_deg": 0}}
    if export.has("frames.json"):
        data = document(export.read("frames.json"), "frames")
        closed(data, "frames", "target datum transforms")
        require(
            data["target"] == target and data["datum"] == datum,
            "frames",
            "target or datum mismatch",
        )
        require(isinstance(data["transforms"], dict), "frames.transforms", "expected a mapping")
        for grid, row in data["transforms"].items():
            require(grid in frames and grid != target, grid, "unknown or redundant grid")
            closed(row, grid, "offset_m yaw_deg")
            vector(row["offset_m"], grid + ".offset_m", limit=1e9)
            length(row["yaw_deg"], grid + ".yaw_deg", 0, 359.999)
            transforms[grid] = row

    def lookup(key):
        require(isinstance(key, str) and key in transforms, "grid", "missing pinned transform")
        frame = frames[key]
        require(
            frame.get("axes") == ["east", "north", "up"] and frame.get("elevation") == datum,
            key,
            "unsupported axes or incompatible vertical reference",
        )
        return transforms[key]

    lookup(target)
    return lookup, datum


def _transform(position, transform):
    e, n = position[:2]
    x, y, z = transform["offset_m"]
    theta = math.radians(transform["yaw_deg"])
    c, s = math.cos(theta), math.sin(theta)
    xy = [mm(x + e * c + n * s), mm(y - e * s + n * c)]
    return xy if len(position) == 2 else xy + [mm(z + position[2])]


def _scene_frame(scene, target, transform):
    if scene["grid"] == target:
        return scene
    doc = deepcopy(scene)
    doc["grid"] = target
    point = lambda v: _transform(v, transform)
    for p in doc["ports"]:
        p["at_m"] = point(p["at_m"])
        p["heading_deg"] = mm((p["heading_deg"] + transform["yaw_deg"]) % 360) % 360
    for run in doc["runs"]:
        run["via"] = [point(v[:3]) + v[3:] for v in run["via"]]
    for patch in doc["patches"]:
        patch["vertices_m"] = [point(v) for v in patch["vertices_m"]]
    for r in doc["reserves"]:
        r["outer_m"] = [point(v) for v in r["outer_m"]]
        for k in ("bottom_m", "top_m"):
            r[k] = mm(r[k] + transform["offset_m"][2])
    for obj in doc["objects"]:
        params = obj["build"]["params"]
        if "at_m" in params:
            params["at_m"] = point(params["at_m"])
            params["yaw_deg"] = mm((params["yaw_deg"] + transform["yaw_deg"]) % 360) % 360
        for slot in params.get("slots", []):
            slot["at_m"] = point(slot["at_m"])
        for pier in params.get("piers", []):
            pier[4] = mm(pier[4] + transform["offset_m"][2])
    return doc


def _port_contract(scene, port):
    by_id = {p["id"]: p for p in scene["ports"]}
    require(port in by_id, scene["id"] + "." + port, "missing external port")
    links = []
    for obj in scene["objects"]:
        build = obj["build"]
        params = build["params"]
        for run in scene["runs"]:
            if params.get("run") == run["id"] and build["id"] in ("road_v1", "rail_v1", "walk_v1"):
                for end in ("start", "end"):
                    if run[end] == port:
                        links.append(
                            (
                                end,
                                run["id"],
                                build["id"],
                                params.get("lanes"),
                                params.get("gauge_m"),
                                params.get("kind"),
                                params.get("bed_m"),
                            )
                        )
        for turn in params.get("turns", []):
            if port in turn:
                links.append(tuple(turn))
    require(links, port, "external port has no approach")
    return by_id[port], sorted(links, key=canonical)


def _change(before, after):
    def objects(doc):
        return {o["id"]: o for o in doc["objects"]}

    a, b = objects(before), objects(after)
    shared = {}
    for name in ("patches", "ports", "runs", "reserves"):
        left, right = ({x["id"]: x for x in doc[name]} for doc in (before, after))
        shared[name] = sorted(k for k in left.keys() | right.keys() if left.get(k) != right.get(k))

    def touched(k):
        params = b[k]["build"]["params"]
        return (
            a[k] != b[k]
            or params.get("patch") in shared["patches"]
            or any(
                params.get(field) in shared["runs"] for field in ("run", "carrier", "road", "other")
            )
        )

    return {
        "added": sorted(b.keys() - a.keys()),
        "removed": sorted(a.keys() - b.keys()),
        "geometry": shared,
        "changed": sorted(k for k in a.keys() & b.keys() if touched(k)),
        "linked": sorted(set(after["buildings"]) - set(before["buildings"])),
        "unlinked": sorted(set(before["buildings"]) - set(after["buildings"])),
    }


def _members(projects, export, kit):
    """Check all digests and intended ownership before applying any edit."""
    from scene_records import validate

    loaded = {}
    for source in projects:
        p = parse_project(source.read("project.json"), kit.revision)
        require(p["id"] not in loaded, p["id"], "duplicate project")
        loaded[p["id"]] = (p, source, check_edits(source, p))
    require(loaded, "project", "missing project")
    first = loaded[min(loaded)][0]
    target = first["grid"]
    index = read_index(export, first)
    frames, datum = _frames(export, index, target)
    buildings, scenes, owners, ids, inputs = {}, {}, {}, {}, {}
    for pid, (p, source, edits) in sorted(loaded.items()):
        require(
            (p["grid"], p["world_key"]) == (target, first["world_key"]),
            pid,
            "project frame mismatch",
        )
        if p is not first and p["buildings"] and not first["buildings"]:
            read_index(export, p)
        inputs.update({f"projects/{pid}/{k}": v for k, v in source.hashes.items()})
        for group, folder, members in (("buildings", BUILD, buildings), ("scenes", SCENE, scenes)):
            for k, row in sorted(p[group].items()):
                require(ids.setdefault(k, group) == group, k, "conflicting membership")
                writes = "edit_sha256" in row or "replacement_traits_sha256" in row
                if writes:
                    prior = owners.setdefault(k, pid)
                    require(prior == pid, k, f"claimed by {prior} and {pid}")
                if folder == BUILD:
                    site, raw, traits = read_pair(export, index, k, row)
                else:
                    raw = export.read(f"{folder}/sites/{k}.json", row["site_sha256"])
                    site = document(raw, k, precise=True)
                    require(site.get("id") == k, k, "wrong scene ID")
                edit_raw = edits.get(f"{folder}/edits/{k}.json")
                edit = (
                    document(edit_raw, k + ".edit", precise=folder == SCENE)
                    if edit_raw is not None
                    else None
                )
                authored = builder.resolve_edit(site, edit, raw) if edit is not None else site
                require(
                    site.get("grid") == authored.get("grid"), k + ".grid", "source grid changed"
                )
                transform = frames(site.get("grid"))
                if folder == BUILD:
                    replacement = edits.get(f"{folder}/traits/{k}.json", traits)
                    try:
                        fields(site, kit)
                        read_traits(traits, k, kit)
                        if edit is not None:
                            fields(authored, kit)
                        if edit is not None or replacement is not traits:
                            ensure_synced(
                                builder.generate(
                                    site,
                                    kit,
                                    world_key=p["world_key"],
                                    traits=traits,
                                    original_bytes=raw,
                                )
                            )
                    except ValueError as exc:
                        raise ValueError(f"{k}.{exc}") from exc
                    item = (site, raw, traits, edit, replacement, transform)
                else:
                    base = validate(site, kit)
                    revised = validate(authored, kit)
                    for doc in (base, revised):
                        require(
                            set(doc["buildings"]) <= p["buildings"].keys(),
                            k,
                            "unlisted building reference",
                        )
                    for port in row["external_ports"]:
                        require(
                            _port_contract(base, port) == _port_contract(revised, port),
                            k + "." + port,
                            "external connection changed",
                        )
                    if k in members:
                        require(
                            members[k][-1] == row["external_ports"],
                            k,
                            "external port list conflict",
                        )
                    item = (base, revised, transform, row["external_ports"])
                if k not in members or writes:
                    members[k] = item
    for k, (base, revised, _, _) in scenes.items():
        for doc in (base, revised):
            for child in doc["objects"]:
                name = child["id"]
                prior = ids.setdefault(name, k)
                require(
                    prior == k,
                    name,
                    f"conflicting child in {owners.get(prior, prior)} and {owners.get(k, k)}",
                )
    inputs.update({"export/" + name: h for name, h in export.hashes.items()})
    return first, buildings, scenes, inputs, datum, index["result"]


def _buildings(entries, kit, project, reserves, base, workers):
    """Resolve dependent buildings against neighbors, always retaining the native input hash."""
    from concurrent.futures import ThreadPoolExecutor

    bindings = {}
    target = project["grid"]
    world = project["world_key"]

    def one(k, volumes):
        site, raw, original, edit, traits, transform = entries[k]
        if base:
            edit, traits = None, original
        source = site
        if site["grid"] != target:
            # Edit bytes have already been checked in their native grid.
            source = deepcopy(edit["replacement"] if edit else site)
            source["grid"] = target
            source["anchor_m"] = _transform(source["anchor_m"], transform)
            source["yaw_deg"] = mm((source["yaw_deg"] + transform["yaw_deg"]) % 360) % 360
        try:
            local = source is site
            result = builder.generate(
                source,
                kit,
                world_key=world,
                reserves=volumes,
                original_bytes=raw if local else None,
                edit=edit if local else None,
                traits=traits,
            )
            ensure_synced(result)
        except ValueError as exc:
            raise ValueError(f"{k}.{exc}") from exc
        result["input_sha256"] = digest(raw)
        if not local:
            result["dependencies"]["transform"] = digest(canonical(transform))
            if edit:
                result["dependencies"]["edit"] = digest(canonical(edit))
        return result

    with ThreadPoolExecutor(max_workers=workers) as pool:
        keys = sorted(entries)
        first = dict(zip(keys, pool.map(lambda k: one(k, reserves), keys)))
        volumes = {k: list(batch.volume_list(b)) for k, b in first.items()}
        nearby = {k: [] for k in keys}
        for k, b in first.items():
            if b["mode"] == "landmark":
                prior = bindings.setdefault(b["selected_id"], k)
                require(prior == k, k, "duplicate landmark binding with " + prior)
        for a, b in combinations(keys, 2):
            u, v = (first[k]["bounds_m"] for k in (a, b))
            if all(max(u[0][i], v[0][i]) < min(u[1][i], v[1][i]) for i in range(3)):
                nearby[a].extend(volumes[b])
                nearby[b].extend(volumes[a])

        def checked(k):
            return one(k, reserves + nearby[k]) if nearby[k] else first[k]

        return dict(zip(keys, pool.map(checked, keys)))


def assemble(projects, export, kit, *, base=False, workers=1):
    """Accept project roots (or byte maps). Never write or activate a build here."""
    from scene_builder import check_clearance, generate_scene

    require(type(workers) is int and 1 <= workers <= 32, "workers", "expected 1 to 32")
    p, entries, scenes, inputs, datum, revision = _members(
        [Source(item) for item in projects], Source(export), kit
    )
    docs, diff = {}, {}
    for k, (old, new, transform, _) in sorted(scenes.items()):
        docs[k] = _scene_frame(old if base else new, p["grid"], transform)
        diff[k] = _change(old, old if base else new)
    # Use the solved reservations first so optional projections can yield to a right of way.
    reserves = [r for scene in docs.values() for r in scene["reserves"]]
    buildings = _buildings(entries, kit, p, reserves, base, workers)
    groups = {}
    for k, doc in docs.items():
        groups[k] = generate_scene(
            doc,
            {"kit": kit, "world_key": p["world_key"], "workers": workers, "buildings": buildings},
        )
        groups[k]["input_sha256"] = inputs[f"export/{SCENE}/sites/{k}.json"]
    check_clearance(list(groups.values()), buildings)
    for k, v in kit.hashes.items():
        if k in ("code", "catalog.toml"):
            inputs["kit/" + k] = v
    for child in [
        *buildings.values(),
        *(obj for g in groups.values() for obj in g["objects"].values()),
    ]:
        for k, h in child["dependencies"].items():
            inputs[f"objects/{child['id']}/{k}"] = h
    edited = (
        []
        if base
        else sorted(
            k
            for k, (_, _, original, edit, traits, _) in entries.items()
            if edit is not None or original != traits
        )
    )
    manifest = {
        "schema": "jh.build.v1",
        "edited_buildings": edited,
        "world_key": p["world_key"],
        "kit_revision": kit.revision,
        "builder_version": "jh-district-1",
        "target": "offline-review",
        "grid_revision": revision,
        "grid": p["grid"],
        "vertical_reference": datum,
        "inputs": inputs,
        "changes": diff,
        "selection": "base" if base else "authored",
    }
    return manifest, buildings, groups


def files_for(assembly):
    manifest, buildings, groups = assembly
    result, files = dict(manifest), {}
    result["buildings"] = {
        k: add_package(files, "buildings/" + k, batch.package(b)) for k, b in buildings.items()
    }
    result["scenes"] = {
        k: add_package(files, "scenes/" + k, package_scene(group)) for k, group in groups.items()
    }
    files["build.json"] = canonical(result) + b"\n"
    return files


def build_district(projects, export, output, kit, **options):
    if isinstance(projects, (str, Path)):
        projects = [projects]
    for folder in [*projects, export]:
        require(
            not Path(output).resolve().is_relative_to(Path(folder).resolve()),
            "output",
            "keep review builds outside inputs",
        )
    html = options.pop("html", False)
    focus = options.pop("focus", None)
    require(not focus or html, "focus", "requires --html")
    current = assemble(projects, export, kit, **options)
    files = files_for(current)
    if html:
        from district_review import comparison

        require(not options.get("base"), "html", "select the authored revision for comparison")
        previous = assemble(projects, export, kit, base=True, workers=options.get("workers", 1))

        def source_hashes(result):
            return {
                k: v
                for k, v in result[0]["inputs"].items()
                if k.startswith(("export/", "projects/"))
            }

        require(
            source_hashes(current) == source_hashes(previous),
            "export",
            "index changed during review",
        )
        files["comparison.html"] = comparison(previous, current, kit, focus)
    publish(output, files)
    return document(files["build.json"], "build", precise=True)


def compare_sources(project, previous, current):
    """Read-only three-way input comparison. Never update pinned hashes automatically."""
    source, old, new = Source(project), Source(previous), Source(current)
    raw = source.read("project.json")
    p = parse_project(raw, document(raw, "project").get("kit_revision"))
    edits = check_edits(source, p)
    changes = {}
    for group, folder in (("buildings", BUILD), ("scenes", SCENE)):
        for k, row in p[group].items():
            for key, branch in (("site_sha256", "sites"), ("traits_sha256", "traits")):
                if key not in row:
                    continue
                path = f"{folder}/{branch}/{k}.json"
                prior = document(old.read(path, row[key]), path, precise=True)
                latest = document(new.read(path), path, precise=True) if new.has(path) else None
                if row[key] == new.hashes.get(path):
                    continue
                authored = prior
                if branch == "sites" and "edit_sha256" in row:
                    edit = document(edits[f"{folder}/edits/{k}.json"], k, precise=True)
                    authored = builder.resolve_edit(prior, edit, old.read(path))
                elif branch == "traits" and "replacement_traits_sha256" in row:
                    authored = document(edits[path], k, precise=True)
                changes[path] = {
                    "old_base": prior,
                    "new_base": latest,
                    "authored": authored,
                    "old_sha256": row[key],
                    "new_sha256": new.hashes.get(path),
                }
    return changes
