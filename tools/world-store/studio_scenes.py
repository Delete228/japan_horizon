# SPDX-License-Identifier: GPL-3.0-only
"""Package native-frame Studio scenes and reopen the exact base of a private project."""

from hashlib import sha256
import json

import building_traits
import environment
import production as p
import studio_store as store
from world_store import encode


def require(test, message):
    if not test:
        raise ValueError(message)


def geographic(grid, point):
    lon, lat = grid["origin_lon_lat"]
    east, north = grid["meters_per_degree"]
    x, y, z = point
    return [lon+x/east, lat+y/north, z]


def textures(root, kit, build, materials):
    for material in sorted(materials):
        if material != "SOLID" and material not in build["textures"]:
            build["textures"][material] = store.put(root, kit.materials[material].read_bytes(), "png")


def compile_scenes(root, state, kit, build, sites, rows, changes=None):
    """One stored group per scene. Even a meshless coordinator retains its physical record."""
    from scene_builder import generate_scene
    from scene_package import package_scene

    directory = root/"automation"/"studio"
    known = {t["window"] for t in state["tiles"]}
    groups = {}
    ids = set(rows) | set(sites)
    for uid, row in sorted(rows.items()):
        grid, site = row["grid"], row["site"]
        require(uid == site["id"] and grid["id"] == site["grid"] and grid["id"] in {"grid_"+w for w in known}
                and row["window"] in known, "Wrong owner for "+uid)
        windows = sorted(set(row.get("windows", [])) | {row["window"]})
        require(set(windows) <= known, "Unknown scene window")
        if changes is None:
            group = generate_scene(site, dict(kit=kit, world_key=grid["world_key"]))
        elif uid in changes:
            group = changes[uid]["group"]
        else:
            continue
        require(group["id"] == uid and group["grid"] == grid["id"]
                and group["world_key"] == grid["world_key"], "Scene changed frame or identity")
        files = package_scene(group)
        def pin(name):
            return p.pin(directory, json.loads(files[name]))
        item = dict(window=row["window"], windows=windows, sources=row["sources"],
                    meters_per_degree=grid["meters_per_degree"],
                    coverage=row.get("coverage", {}), child_sources=row.get("child_sources", {}),
                    bounds=[geographic(grid, pt) for pt in group["bounds_m"]],
                    source=p.pin(directory, row), site_sha256=environment.digest(site),
                    resolved=pin("resolved.json"), objects={})
        if changes is not None:
            item["checks"] = []  # Physical edits have already passed the blocking district gate.
            item["project"] = changes[uid]["project"]
        for key, child in sorted(group["objects"].items()):
            require(key not in ids and key == child["id"], "Duplicate scene child "+key)
            ids.add(key)
            prefix = "objects/"+key+"/"
            model = dict(origin=geographic(grid, child["origin_m"]), yaw=0,
                         generator=child["producer"]["id"], resolved=pin(prefix+"resolved.json"))
            if child["geometry"]:
                for lod in ("near", "mid", "far"):
                    model[lod] = store.put(root, files[prefix+lod+".glb"], "glb")
                textures(root, kit, build, {m for mesh in child["geometry"].values() for m, _ in mesh.groups})
            item["objects"][key] = model
        build["scenes"][uid] = item
        if changes is None:
            groups[uid] = dict(site=site, group=dict(group, objects={
                k: dict(v, geometry={}) for k, v in group["objects"].items()}))
    if groups:
        import district_gate
        def cached(key):
            return p.read(directory, build["models"][key]["resolved"])
        checks = district_gate.screen_generated(sites, rows, groups, kit, cached)
        for uid, messages in checks.items():
            build["scenes"][uid]["checks"] = messages
        build["scene_report"]["flagged_scenes"] = sum(bool(v) for v in checks.values())


def inputs(root, base, selected=None):
    """Never use author-provided context as the source of record."""
    rows = {}
    for uid, scene in base.get("scenes", {}).items():
        if selected is not None and uid not in selected:
            continue
        row = p.read(root/"automation"/"studio", scene["source"])
        require(building_traits.identifier(uid) and uid == row["site"]["id"]
                and environment.digest(row["site"]) == scene["site_sha256"], "Wrong scene base")
        rows[uid] = row
    return rows


def export(root, base, target, selected=None):
    """Write closed scene documents with separate evidence and coverage metadata."""
    rows = inputs(root, base, selected)
    if not rows:
        return 0
    folder = target/"scenes"/"v1"
    (folder/"sites").mkdir(parents=True)
    entries = {}
    for uid, row in rows.items():
        (folder/"sites"/(uid+".json")).write_bytes(encode(row["site"]).encode())
        entries[uid] = dict({k: v for k, v in row.items() if k not in ("site", "grid")},
                            site_sha256=base["scenes"][uid]["site_sha256"],
                            checks=base["scenes"][uid].get("checks", []))
    index = dict(schema="jh.grid_scenes.v1", result=base["result"], kit_revision=base["kit_revision"],
                 studio_sha256=base["studio_sha256"], entries=entries)
    if selected is None:
        index["report"] = base["scene_report"]
    (folder/"grid.json").write_bytes(encode(index).encode())
    return len(entries)


def files(root, scene):
    """Restore the kit's exact canonical bytes, including the newline in resolved files."""
    directory = root/"automation"/"studio"
    def resolved(key):
        return json.dumps(p.read(directory, key), sort_keys=True, separators=(",", ":"),
                          allow_nan=False).encode()+b"\n"
    group = resolved(scene["resolved"])
    refs = json.loads(group)["objects"]
    require(refs.keys() == scene["objects"].keys(), "Incomplete Studio scene")
    yield "resolved.json", group
    for uid, child in scene["objects"].items():
        require(building_traits.identifier(uid), "Unsafe scene object ID")
        prefix = "objects/"+uid+"/"
        data = resolved(child["resolved"])
        require(refs[uid] == dict(file=prefix+"resolved.json", sha256=sha256(data).hexdigest()),
                "Studio child checksum mismatch")
        yield prefix+"resolved.json", data
        geometry = json.loads(data)["geometry"]
        if geometry:
            for lod in ("near", "mid", "far"):
                require(child[lod] == geometry[lod]["sha256"], "Studio geometry checksum mismatch")
                yield prefix+lod+".glb", store.serve(root, dict(digest=child[lod], kind="glb"))
