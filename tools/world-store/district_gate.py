# SPDX-License-Identifier: GPL-3.0-only
"""Stage pinned district edits against trusted map records and nearby owners."""

from hashlib import sha256
from math import isfinite

from environment import digest
from world_store import encode


def require(ok, message):
    if not ok:
        raise ValueError(message)


def frames(grids, target_id):
    """Studio accepts rigid grid transforms. A different local scale needs a new survey frame."""
    from scene_geometry import mm

    require(target_id in grids, "Unknown project grid")
    target = grids[target_id]
    datum = target.get("elevation")
    require(isinstance(datum, str) and datum.strip().lower() not in ("", "unknown", "unresolved"),
            "Unresolved vertical reference")
    transforms = {}
    for key, grid in sorted(grids.items()):
        require(key == grid["id"] and grid["axes"] == ["east", "north", "up"]
                and grid["elevation"] == datum and grid["world_key"] == target["world_key"],
                "Incompatible project frame "+key)
        if key == target_id:
            continue
        scale = target["meters_per_degree"]
        require(grid["meters_per_degree"] == scale and len(scale) == 2
                and all(isfinite(value) and value > 0 for value in scale),
                "Non-rigid grid transform for "+key+". Select projects in compatible survey frames.")
        offset = [mm((grid["origin_lon_lat"][i]-target["origin_lon_lat"][i])*scale[i]) for i in (0, 1)]
        transforms[key] = dict(offset_m=offset+[0], yaw_deg=0)
    return dict(target=target_id, datum=datum, transforms=transforms)


def _raw(value):
    return encode(value).encode()


def _assembly(files, spec, sites, scenes, kit, grids, result):
    """Use only the pinned map's canonical originals. Project context copies are untrusted."""
    import district
    from project_inputs import BUILD, SCENE, CATALOG

    target = spec["grid"]
    selected = {target: grids[target]}
    export = {BUILD+"/catalog.json": CATALOG.read_bytes()}
    entries = {}
    for key in spec["buildings"]:
        site, companion, grid = sites[key]
        selected[grid["id"]] = grid
        # Evidence is not consumed by Studio. This ephemeral index never replaces the map export.
        docs = {"sites": site, "traits": companion, "evidence": {}}
        for name, doc in docs.items():
            export[f"{BUILD}/{name}/{key}.json"] = _raw(doc)
        entries[key] = dict(window=grid["id"], hashes={k: digest(v) for k, v in docs.items()})
    for key in spec["scenes"]:
        row = scenes[key]
        selected[row["grid"]["id"]] = row["grid"]
        export[f"{SCENE}/sites/{key}.json"] = _raw(row["site"])
    index = dict(schema="jh.grid_sites.v1", entries=entries, result=result,
                 world_key=spec["world_key"], grids=selected,
                 catalog_sha256=sha256(export[BUILD+"/catalog.json"]).hexdigest())
    export[BUILD+"/grid.json"] = _raw(index)
    export["frames.json"] = _raw(frames(selected, target))
    return district.assemble([files], export, kit)[2]


def _protect_scene(before, after):
    """The Studio edit cannot revoke a map reserve or alter an approved path."""
    from scene_records import TRANSPORT

    def carriers(doc):
        locked = {}
        for child in doc["objects"]:
            build = child["build"]
            if build["id"] == "bridge_v1":
                locked[child["id"]] = ("bridge", build["params"]["carrier"])
            elif build["id"] in TRANSPORT or build["id"] == "tunnel_v1":
                locked[child["id"]] = build
        return locked

    for name in ("reserves", "ports", "runs", "patches"):
        fields = [{r["id"]: r for r in doc.get(name, [])} for doc in (before, after)]
        require(fields[0] == fields[1], before["id"]+" changes protected "+name)
    require(carriers(before) == carriers(after), before["id"]+" changes an approved route")


def _passage(before, after):
    """Limit structural building edits to an opening inside the original rectangular shell."""
    from scene_geometry import mm, intersects

    key = before["id"]
    error = key+" changes a physical field outside the passage"
    for field in ("grid", "anchor_m", "yaw_deg", "movements", "surfaces", "sockets"):
        require(before[field] == after[field], error+" ("+field+")")

    def shell(model, solid_ok):
        require(model["mode"] == "generator" and model["selected_id"] in ("arch_passage_v1", "facade_v1"),
                error)
        boxes = {}
        for part in model["parts"]:
            ring = part["outer_m"]
            xs, ys = zip(*ring)
            require(len(ring) == 4 and len(set(xs)) == len(set(ys)) == 2
                    and not part["holes_m"] and part["roof"] == "flat", error)
            boxes[part["id"]] = (min(xs), max(xs), min(ys), max(ys), part["base_m"],
                                 mm(part["base_m"]+part["height_m"]))
        if solid_ok and len(boxes) == 1:
            box = next(iter(boxes.values()))
            require(box[4] == 0, error)
            return box[:4]+(box[5],)
        require(set(boxes) == {"left", "right", "lintel"}, error)
        left, right, upper = (boxes[k] for k in ("left", "right", "lintel"))
        require(left[0] == upper[0] and right[1] == upper[1] and left[1] < right[0]
                and left[2:4] == right[2:4] == upper[2:4] and left[4] == right[4] == 0
                and left[5] == right[5] == upper[4] and all(p["rise_m"] == 0 for p in model["parts"]),
                error)
        if not solid_ok:
            x, y = left[1], right[0]
            front, back = upper[2:4]
            opening = dict(outer_m=[[x, front], [y, front], [y, back], [x, back]],
                           bottom_m=0, top_m=upper[4])
            for part in model["projections"]:
                volume = dict(part, bottom_m=part["base_m"], top_m=part["base_m"]+part["height_m"])
                require(not intersects(volume, opening), key+" has a blocked passage")
                require(part in before["projections"] or all(
                    upper[0] <= a <= upper[1] and front <= b <= back for a, b in part["outer_m"]),
                    error+" (projection)")
        return upper[:4]+(upper[5],)

    require(shell(before, True) == shell(after, False), error)


def _neighbors(sites, scenes, changes, scene_changes, kit, bounds, *, screen=None, cached=None):
    """Recheck the actual unreserved viewer models, including unlisted neighboring owners."""
    import batch
    import builder
    import district
    from scene_records import validate
    from scene_builder import check_clearance, generate_scene
    from scene_geometry import intersects
    from traits import ensure_synced

    native = {}
    openings = set()

    def generate(key, edit):
        if cached is not None:
            return cached(key)
        site, companion, grid = sites[key]
        data = builder.generate(site, kit, world_key=grid["world_key"], original_bytes=_raw(site),
                                traits=edit.get("traits", _raw(companion)), edit=edit.get("edits"))
        ensure_synced(data)
        return data

    for key, change in changes.items():
        parts = change.get("edits", {}).get("replacement", {}).get("parts", [])
        if isinstance(parts, list) and len(parts) == 3:
            model = generate(key, change)
            if {p["id"] for p in model["parts"]} == {"left", "right", "lintel"}:
                _passage(generate(key, {}), model)
                native[key] = model
                openings.add(key)
    if not (openings or scene_changes):
        return

    def xy(point, source, target):
        if source == target:
            return point[:2]
        require(source["axes"] == target["axes"] and source["elevation"] == target["elevation"]
                and source["world_key"] == target["world_key"], "Incompatible neighbor grid")
        return [round(((source["origin_lon_lat"][i]-target["origin_lon_lat"][i])
                       +point[i]/source["meters_per_degree"][i])*target["meters_per_degree"][i], 3)
                for i in (0, 1)]

    def near(a, b, pad=0):
        return all(a[0][i] <= b[1][i]+pad and b[0][i] <= a[1][i]+pad for i in (0, 1))

    # Allow room for kit overhangs, signs and fire escapes beyond the input footprint.
    extents = {}
    for key, (site, _, _) in sites.items():
        transform = builder.grid_transform(site)
        points = [transform((x, 0, -d)) for p in site["parts"] for x, d in p["outer_m"]]
        extents[key] = [[op(axis) for axis in zip(*points)] for op in (min, max)]

    def adjacent(keys, grid, bounds=None):
        for key in keys:
            source = sites[key][2]
            if bounds is not None and not near([xy(p, source, grid) for p in extents[key]], bounds, 10):
                continue
            if key not in native:
                native[key] = generate(key, changes.get(key, {}))
            model = native[key]
            anchor = model["anchor_m"]
            yield key, dict(model, grid=grid["id"], anchor_m=xy(anchor, source, grid)+anchor[2:])

    for key in sorted(openings):
        current = native[key]
        volumes = list(batch.volume_list(current))
        for other, model in adjacent(sites, sites[key][2], current["bounds_m"]):
            if other != key:
                require(not any(intersects(v, w) for w in batch.volume_list(model) for v in volumes),
                        f"{key} intersects building {other}")

    def geographic(box, grid):
        return [[grid["origin_lon_lat"][i]+point[i]/grid["meters_per_degree"][i]
                 for i in (0, 1)] for point in box]

    def verify(keys, groups, nearby):
        try:
            check_clearance(groups, nearby)
        except ValueError as exc:
            if screen is None:
                raise
            for k in keys:
                screen[k].append(str(exc))

    areas = [geographic(change["group"]["bounds_m"], scenes[k]["grid"])
             for k, change in scene_changes.items()]
    areas.extend(geographic(native[k]["bounds_m"], sites[k][2]) for k in openings)
    for key, row in sorted(scenes.items()):
        if (key not in scene_changes and key in bounds
                and not any(near(bounds[key], area, 1e-7) for area in areas)):
            continue
        grid = row["grid"]
        context = dict(kit=kit, world_key=grid["world_key"])
        if key in scene_changes:
            group = scene_changes[key]["group"]
        else:
            linked = dict(adjacent(row["site"].get("buildings", []), grid))
            group = generate_scene(row["site"], dict(context, buildings=linked))
        keys = sites if key in scene_changes else sorted(openings)
        nearby = dict(adjacent(keys, grid, group["bounds_m"]))
        if nearby:
            verify([key], [group], nearby)
        for other, change in scene_changes.items():
            if key == other or key in scene_changes and key < other:
                continue
            other_grid = scenes[other]["grid"]
            box = [xy(p, other_grid, grid) for p in change["group"]["bounds_m"]]
            if not near(box, group["bounds_m"]):
                continue
            neighbor = change["group"]
            if grid != other_grid:
                if screen is not None and grid["meters_per_degree"] != other_grid["meters_per_degree"]:
                    for k in (key, other):
                        screen[k].append("Adjacent structure needs reprojection into the same survey frame")
                    continue
                transforms = frames({g["id"]: g for g in (grid, other_grid)}, grid["id"])["transforms"]
                doc = validate(change["site"], kit)
                scene = district._scene_frame(doc, grid["id"], transforms[other_grid["id"]])
                linked = dict(adjacent(scene["buildings"], grid))
                neighbor = generate_scene(scene, dict(context, buildings=linked))
            verify([key, other], [group, neighbor], {})

    for key in openings:
        changes[key]["passage_checked"] = True


def screen_generated(sites, rows, groups, kit, cached):
    """Flag the first conflict per scene against buildings and per pair of adjacent structures.

    Keep provisional measurements visible in research mode. Staging a physical change
    uses the same checks without a warning collector, so every affected area must pass.
    """
    checks = {key: [] for key in groups}
    _neighbors(sites, rows, {}, groups, kit, {}, screen=checks, cached=cached)
    return checks


def resolve(paths, sites, scenes, kit, *, result=None, bounds=None):
    """Read every edit once. Return only validated replacements and their project owners."""
    if not paths:
        return {}, {}, {}
    import builder
    from project_inputs import BUILD, SCENE, Source, check_edits, document, parse_project

    grids = {grid["id"]: grid for _, _, grid in sites.values()}
    grids.update((r["grid"]["id"], r["grid"]) for r in scenes.values())
    projects, changes, scene_changes = {}, {}, {}
    children = {k: k for k in (*sites, *scenes)}
    for key, row in scenes.items():
        for child in row["site"]["objects"]:
            require(children.setdefault(child["id"], key) == key, "Duplicate child "+child["id"])
    for path in paths:
        source = Source(path)
        raw = source.read("project.json")
        spec = parse_project(raw, kit.revision)
        files = check_edits(source, spec)
        files["project.json"] = raw
        name = spec["id"]
        require(name not in projects, "Duplicate project "+name)
        projects[name] = digest(spec)
        require(spec["grid"] in grids and grids[spec["grid"]]["world_key"] == spec["world_key"],
                "Unknown project grid or world key")
        for key, row in spec["buildings"].items():
            require(key in sites, "Missing owner "+key)
            site, traits, grid = sites[key]
            require(grid["world_key"] == spec["world_key"] and digest(site) == row["site_sha256"]
                    and digest(traits) == row["traits_sha256"], "Stale project member "+key)
            if "edit_sha256" not in row and "replacement_traits_sha256" not in row:
                continue
            if key in changes:
                raise ValueError(f"{key} is claimed by {changes[key]['project']} and {name}")
            change = changes[key] = dict(project=name)
            if "edit_sha256" in row:
                edit = document(files[f"{BUILD}/edits/{key}.json"], key)
                builder.resolve_edit(site, edit, _raw(site))
                change["edits"] = edit
            if "replacement_traits_sha256" in row:
                change["traits"] = files[f"{BUILD}/traits/{key}.json"]
        if not spec["scenes"]:
            continue
        for key, row in spec["scenes"].items():
            require(key in scenes and row["site_sha256"] == digest(scenes[key]["site"]),
                    "Stale project scene "+key)
            require(row["external_ports"] == scenes[key]["external_ports"],
                    "Wrong external ports for "+key)
        if not any("edit_sha256" in row for row in spec["scenes"].values()):
            continue
        groups = _assembly(files, spec, sites, scenes, kit, grids, result or digest(spec))
        for key, row in spec["scenes"].items():
            if "edit_sha256" not in row:
                continue
            if key in scene_changes:
                raise ValueError(f"{key} is claimed by {scene_changes[key]['project']} and {name}")
            replacement = document(files[f"{SCENE}/edits/{key}.json"], key, precise=True)["replacement"]
            _protect_scene(scenes[key]["site"], replacement)
            for child in replacement["objects"]:
                require(children.setdefault(child["id"], key) == key, "Duplicate child "+child["id"])
            require(groups[key]["grid"] == scenes[key]["site"]["grid"],
                    "Stage structure edits in the owner's native grid")
            scene_changes[key] = dict(project=name, group=groups[key], site=replacement)
    _neighbors(sites, scenes, changes, scene_changes, kit, bounds or {})
    return projects, changes, scene_changes
