# SPDX-License-Identifier: GPL-3.0-only
"""Read-only viewer bridge. Building Studio itself runs only in the offline compiler."""
from hashlib import sha256
import json
import re

import production as p
from world_store import encode


def checksum(value):
    if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{64}", value):
        raise ValueError("Bad Studio digest")
    return value


def asset(root, digest, kind):
    if kind not in ("glb", "png"):
        raise ValueError("Unknown Studio asset type")
    return root/"automation"/"studio"/checksum(digest)[:2]/(digest+"."+kind)


def serve(root, request):
    if not isinstance(request, dict) or request.keys() != {"digest", "kind"}:
        raise ValueError("Specify exactly one Studio asset")
    path = asset(root, request["digest"], request["kind"])
    if path.is_symlink() or path.resolve() != path or path.stat().st_size > 32*1024*1024:
        raise ValueError("Invalid Studio asset")
    data = path.read_bytes()
    if sha256(data).hexdigest() != request["digest"]:
        raise ValueError("Studio checksum mismatch")
    return data


def put(root, data, kind):
    digest = sha256(data).hexdigest()
    path = asset(root, digest, kind)
    if not path.exists():
        p.atomic(path, data)
    elif path.read_bytes() != data:
        raise ValueError("Corrupt Studio cache")
    return digest


def store(root, state):
    return p.folder(root, state["run"])/"studio"/checksum(state["result"])


def progress(root, state, completed, total, reused, published=False, report=None):
    value = dict(completed=completed, total=total, reused=reused, published=published)
    if report and report.get("scenes"):
        value.update(scenes=report["scenes"], flagged=report["flagged_scenes"])
    p.atomic(store(root, state)/"progress.json", encode(value).encode())


def status(root, state):
    if not state.get("result"):
        return
    path = store(root, state)/"progress.json"
    if path.exists():
        return json.loads(path.read_bytes())


def pointer(root, state):
    path = store(root, state)/"active.json"
    return json.loads(path.read_bytes()) if path.exists() else {}


def read(root, state, key):
    manifest = p.read(store(root, state), checksum(key))
    if manifest["result"] != state["result"] or manifest["schema"] != "jh.studio_preview.v1":
        raise ValueError("Wrong Studio base")
    return manifest


def validate(root, build):
    import studio_scenes
    studio_scenes.inputs(root, build)
    for scene in build.get("scenes", {}).values():
        for _ in studio_scenes.files(root, scene):
            pass
    for digest in build["textures"].values():
        serve(root, dict(digest=digest, kind="png"))
    for obj in build["models"].values():
        for name in ("traits", "resolved"):
            p.read(root/"automation"/"studio", obj[name])
        for lod in ("near", "mid", "far"):
            serve(root, dict(digest=obj[lod], kind="glb"))


def switch(root, state, revision):
    current = pointer(root, state)
    build = read(root, state, revision)
    base = build.get("base", revision)
    if "base" in build and current.get("base") != base:
        raise ValueError("Rebuild edits against the active Studio kit")
    # A cache hit can still point at damaged bytes. Validate even on a no-op rebuild.
    validate(root, build)
    if current.get("active") == revision:
        return current
    result = dict(base=base, active=revision, previous=current.get("active"))
    p.atomic(store(root, state)/"active.json", encode(result).encode())
    return result


def describe(root, state, data):
    current = pointer(root, state)
    if not current:
        return
    base = read(root, state, current["base"])
    edit = read(root, state, current["active"]) if current["active"] != current["base"] else None
    present = {r["owner"] for r in data["environment"]["buildings"] if r.get("record")}
    def subset(build):
        return {k: build["models"][k] for k in sorted(present & build["models"].keys())}
    window = data["environment"]["grid"]["id"].removeprefix("grid_")
    def scenes(build):
        visible = {}
        for uid, scene in build.get("scenes", {}).items():
            if window in scene["windows"]:
                visible[uid] = dict(scene, objects={k: v for k, v in scene["objects"].items() if "near" in v})
        return visible
    return dict(generated=subset(base), authored=subset(edit) if edit else {},
                scenes=scenes(base), authoredScenes=scenes(edit) if edit else {},
                projects=edit["projects"] if edit else {}, revision=current["active"],
                textures=dict(base["textures"], **(edit["textures"] if edit else {})),
                kit_revision=base["kit_revision"], focus=base.get("focus"))
