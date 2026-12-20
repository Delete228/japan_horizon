"""Deterministic scene packages and atomic offline review directories.

SPDX-License-Identifier: GPL-3.0-only
"""

import os
import shutil
from pathlib import Path
from tempfile import mkdtemp

from batch import package
from kit import canonical, digest
from records import ident, require


def add_package(files, prefix, contents):
    for name, data in contents.items():
        files[f"{prefix}/{name}"] = data
    return {"file": f"{prefix}/resolved.json", "sha256": digest(contents["resolved.json"])}


def package_scene(group):
    files = {}
    info = {k: v for k, v in group.items() if k not in ("objects", "geometry")}
    info["objects"] = {}
    for key, result in sorted(group["objects"].items()):
        ident(key, "object.id")
        info["objects"][key] = add_package(files, f"objects/{key}", package(result))
    files["resolved.json"] = canonical(info) + b"\n"
    return files


def publish(output, files):
    """Never target the active build. A sibling staging directory keeps renames local."""
    output = Path(output)
    require(not os.path.lexists(output), "output", "choose a new review directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(mkdtemp(dir=output.parent, prefix=".review-"))
    try:
        for name, data in sorted(files.items()):
            path = staging / name
            require(
                path.is_relative_to(staging) and ".." not in path.parts, "output", "invalid path"
            )
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as f:
                f.write(data)
        require(not os.path.lexists(output), "output", "destination appeared during the build")
        staging.rename(output)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
