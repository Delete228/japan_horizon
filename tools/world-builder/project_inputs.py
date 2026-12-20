"""Read fixed paths from a private project or from a Studio upload.

SPDX-License-Identifier: GPL-3.0-only
"""

import re
from pathlib import Path

from kit import ROOT, canonical, digest
from records import (
    closed,
    enum,
    ident,
    integer,
    key_value,
    outline,
    require,
    sequence,
    strict_json,
)
from traits import CATALOG

BUILD = "buildings/v1"
SCENE = "scenes/v1"
GUIDE = ROOT / "docs/art/authoring/examples"
EDIT_DIRS = (BUILD + "/edits", BUILD + "/traits", SCENE + "/edits")


def hash_value(value, path):
    require(
        isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value), path, "expected SHA-256"
    )
    return value


def document(raw, path, *, precise=False):
    try:
        value = strict_json(raw.decode("utf-8"), metric_precision=not precise)
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"{path}: {exc}") from exc
    require(isinstance(value, dict), path, "expected an object")
    return value


class Source:
    """A CLI root or a set of bytes supplied by the browser. No arbitrary path lookup."""

    def __init__(self, source):
        self.files = source if isinstance(source, dict) else None
        self.root = None if self.files is not None else Path(source).resolve(strict=True)
        self.hashes = {}

    def path(self, name):
        path = self.root
        for part in name.split("/"):
            require(part not in ("", ".", "..") and "\\" not in part, name, "unsafe path")
            path = path / part
            require(not path.is_symlink(), name, "symbolic link in input")
        return path

    def names(self, folder):
        if self.files is not None:
            return {k for k in self.files if k.startswith(folder + "/")}
        p = self.path(folder)
        require(not p.exists() or p.is_dir(), folder, "expected a directory")
        return {folder + "/" + f.name for f in p.iterdir()} if p.exists() else set()

    def has(self, name):
        return name in self.files if self.files is not None else self.path(name).is_file()

    def read(self, name, expected=None):
        require(self.has(name), name, "missing input or changed ID, review required")
        data = self.files[name] if self.files is not None else self.path(name).read_bytes()
        self.hashes[name] = actual = digest(data)
        if expected is not None:
            hash_value(expected, name)
            require(
                actual == expected,
                name,
                f"stale input, expected {expected}, got {actual}. Compare all three versions before rebasing",
            )
        return data


def parse_project(raw, revision):
    p = document(raw, "project")
    closed(p, "project", "schema id grid world_key kit_revision boundary buildings scenes")
    enum(p["schema"], ["jh.district_edit.v1"], "project.schema")
    ident(p["id"], "project.id")
    ident(p["grid"], "project.grid")
    key_value(p["world_key"], "project.world_key")
    integer(p["kit_revision"], "project.kit_revision", 1)
    require(p["kit_revision"] == revision, "project.kit_revision", "kit revision mismatch")
    closed(p["boundary"], "boundary", "outer_m holes_m")
    outline(p["boundary"], "boundary", limit=1e9)
    for group in ("buildings", "scenes"):
        require(isinstance(p[group], dict), group, "expected an ID map")
        for k, row in p[group].items():
            path = group + "." + ident(k, group)
            if group == "buildings":
                closed(
                    row, path, "site_sha256 traits_sha256", "edit_sha256 replacement_traits_sha256"
                )
            else:
                closed(row, path, "site_sha256 external_ports", "edit_sha256")
                ports = sequence(row["external_ports"], path + ".external_ports", 0, 10000)
                for port in ports:
                    ident(port, path + ".external_ports")
                require(
                    ports == sorted(set(ports)), path, "external ports must be unique and sorted"
                )
            for key in row.keys() - {"external_ports"}:
                hash_value(row[key], path + "." + key)
    require(not p["buildings"].keys() & p["scenes"].keys(), "project", "conflicting IDs")
    require(edit_files(p), "project", "select at least one edit or replacement companion")
    return p


def edit_files(p):
    paths = {}
    for group, folder in (("buildings", BUILD), ("scenes", SCENE)):
        for k, row in sorted(p[group].items()):
            if "edit_sha256" in row:
                paths[f"{folder}/edits/{k}.json"] = row["edit_sha256"]
            if "replacement_traits_sha256" in row:
                paths[f"{folder}/traits/{k}.json"] = row["replacement_traits_sha256"]
    return paths


def check_edits(source, p):
    paths = edit_files(p)
    found = set().union(*(source.names(d) for d in EDIT_DIRS))
    for extra in sorted(found - paths.keys()):
        raise ValueError(f"{extra}: unlisted project input")
    return {name: source.read(name, sha) for name, sha in paths.items()}


def read_index(source, p):
    path = BUILD + "/grid.json"
    index = document(source.read(path), path, precise=True)
    enum(index.get("schema"), ["jh.grid_sites.v1"], "grid.schema")
    require(index.get("world_key") == p["world_key"], "grid.world_key", "world key mismatch")
    hash_value(index.get("result"), "grid.result")
    require(
        isinstance(index.get("entries"), dict) and isinstance(index.get("grids"), dict),
        "grid",
        "expected grids and entries",
    )
    if p["buildings"]:
        key = BUILD + "/catalog.json"
        raw = source.read(key, hash_value(index.get("catalog_sha256"), key))
        require(
            document(raw, key, precise=True) == document(CATALOG.read_bytes(), key, precise=True),
            key,
            "trait catalog differs from the builder",
        )
    return index


def read_pair(source, index, k, row):
    path = "entries." + k
    entry = index["entries"].get(k)
    require(
        isinstance(entry, dict) and isinstance(entry.get("hashes"), dict), path, "missing source ID"
    )
    window = entry.get("window")
    require(isinstance(window, str) and window in index["grids"], path, "unknown window")
    data = {}
    for folder, target in (
        ("sites", "site_sha256"),
        ("traits", "traits_sha256"),
        ("evidence", None),
    ):
        name = f"{BUILD}/{folder}/{k}.json"
        sha = hash_value(entry["hashes"].get(folder), name)
        if target:
            require(row[target] == sha, name, "stale project digest, review and rebase explicitly")
        data[folder] = source.read(name, sha)
    site = document(data["sites"], k)
    frame = index["grids"][window]
    require(isinstance(frame, dict), path, "invalid grid")
    frame = frame.get("grid", frame)
    require(
        isinstance(frame, dict) and frame.get("id") == site.get("grid"), k + ".grid", "wrong grid"
    )
    require(
        frame.get("world_key", index["world_key"]) == index["world_key"], path, "world key mismatch"
    )
    require(
        site.get("id") == k and document(data["traits"], k, precise=True).get("id") == k,
        k + ".id",
        "site or companion ID differs from filename",
    )
    document(data["evidence"], k, precise=True)
    return site, data["sites"], data["traits"]


def demo(kit):
    """Stage the published byte examples without changing the historical revision-2 manifest."""
    spec = document((GUIDE / "project.json").read_bytes(), "project")
    spec["kit_revision"] = kit.revision
    project = {k: (GUIDE / k).read_bytes() for k in edit_files(spec)}
    project["project.json"] = canonical(spec) + b"\n"
    export = {BUILD + "/catalog.json": CATALOG.read_bytes()}
    index = {
        "schema": "jh.grid_sites.v1",
        "world_key": spec["world_key"],
        "catalog_sha256": digest(CATALOG.read_bytes()),
        "entries": {},
        "grids": {
            "sample": {
                "id": spec["grid"],
                "elevation": "synthetic datum",
                "axes": ["east", "north", "up"],
            }
        },
    }
    for k in spec["buildings"]:
        hashes = {}
        for folder, original in (("sites", "site"), ("traits", "traits"), ("evidence", None)):
            data = (
                (GUIDE.parents[1] / f"examples/shop_front.{original}.json").read_bytes()
                if original
                else b"{}"
            )
            export[f"{BUILD}/{folder}/{k}.json"] = data
            hashes[folder] = digest(data)
        index["entries"][k] = {"window": "sample", "hashes": hashes}
    for k in spec["scenes"]:
        path = f"{SCENE}/sites/{k}.json"
        export[path] = (GUIDE / path).read_bytes()
    index["result"] = digest(canonical({k: digest(v) for k, v in export.items()}))
    export[BUILD + "/grid.json"] = canonical(index) + b"\n"
    return project, export
