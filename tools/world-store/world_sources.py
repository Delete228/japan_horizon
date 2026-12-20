#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Inventory saved surveys and publish editable, offline world sources in a private store."""

import argparse
import json
import os
from pathlib import Path

import production
import source_area
import source_inputs
import source_lineage
import source_revision
from world_store import encode


SCHEMA = "jh.world_sources.v1"
PILOTS = {"6477408379af0a9b980a": "Akihabara", "6c8485d5ad77edb2406e": "Edobashi",
          "8a8ce0b39131f4eeb311": "Hachioji"}


def _table(areas):
    lines = []
    for area in areas:
        key = area["window"]
        lines.append(f"## {PILOTS.get(key, 'Selection')} · {key}")
        lines.extend(["", "| Layer | Evidence | Status | Source revision | Gaps | Next check |",
                      "| --- | --- | --- | --- | --- | --- |"])
        for row in area["layers"]:
            amount = str(row["count"])
            if row["total"] is not None:
                amount += "/" + str(row["total"])
            versions = ", ".join(k+"@"+v[:10] for k, v in row["revisions"].items())
            unit = row["unit"].removesuffix("s") if amount == "1" else row["unit"]
            cells = [row["layer"], amount + " " + unit, row["status"],
                     versions or "—", row["gaps"] or "—", row["fallback"]]
            lines.append("| " + " | ".join(c.replace("|", r"\|") for c in cells) + " |")
        lines.append("")
    return "\n".join(lines)


def _base(root):
    return root / "world_sources" / "v1"


def _pointer(root, project):
    if not production.NAME.fullmatch(project):
        raise ValueError("Expected a short lowercase project ID")
    return _base(root) / "projects" / (project + ".json")


def _read(root, project, key=None):
    base = _base(root)
    pointer = json.loads(_pointer(root, project).read_bytes())
    if pointer["project"] != project or pointer["schema"] != SCHEMA:
        raise ValueError("Wrong project pointer")
    if key is not None and key not in pointer["history"]:
        raise ValueError("Unknown revision for this project")
    manifest = production.read(base, key or pointer["history"][-1])
    if manifest["schema"] != SCHEMA:
        raise ValueError("Incompatible world sources")
    result = production.read(base, manifest["result"])
    return pointer, manifest, result


def _covers(boxes, geometry, margin):
    """Conservative full-bounds test. A positive result says nothing about layer completeness."""
    points = geometry["coordinates"]
    if geometry["type"] == "Polygon":
        points = points[0]
    x, y = zip(*(p[:2] for p in points))
    # Conservative bounds for Japan (20–46 degrees north).
    w, e = min(x)-margin/76000, max(x)+margin/76000
    s, n = min(y)-margin/110000, max(y)+margin/110000
    xs = sorted({w, e} | {v for box in boxes for v in (box[0], box[2]) if w < v < e})
    for a, b in zip(xs, xs[1:]) if w != e else [(w, e)]:
        spans = sorted((lo, hi) for left, lo, right, hi in boxes if left <= a and right >= b)
        top = s
        for lo, hi in spans:
            if lo <= top <= hi:
                top = hi
                if top >= n:
                    break
        else:
            return False
    return True


def _assemble(snapshots, request, events, edits=None, previous=None):
    owners, hints = source_inputs.reconcile(snapshots)
    geometry = request["geometry"]
    margin = request["margin_m"]
    boxes = [s["inventory"]["bbox"] for s in snapshots.values()]
    if geometry is None:
        area = dict(core=sorted(owners), context=[], expanded=[], unresolved=[])
    else:
        features = (dict(f, profile=hints.get(wid, [])) for wid, f in owners.items())
        area = source_area.select(features, geometry, margin)
        area["survey_bounds_covered"] = _covers(boxes, geometry, margin)
        if not area["core"]:
            raise ValueError("No source objects intersect this area")
    included = set(area["core"]) | set(area["context"])
    lineage = source_lineage.mappings(events)
    if included.intersection(lineage):
        raise ValueError("Selection contains retired IDs. Refresh affected sources before rebuilding.")
    records = []
    for wid in sorted(included):
        record = owners[wid]
        if record.get("within") in included:
            record["depends_on"] = [record["within"]]
        records.append(record)
    result = source_revision.build(records, edits=edits, previous=previous, lineage=lineage)
    stats = result.pop("stats")
    core = set(area["core"])
    region = source_area._Area(geometry) if geometry and result["edits"] else None
    for edit in result["edits"]:
        if edit["world_id"] not in core:
            raise ValueError("Cannot edit a context object. Expand the selected area.")
        if "boundary" in edit:
            members = result["boundaries"][edit["boundary"]["id"]]["members"]
            if any(w not in core for w, _ in members):
                raise ValueError("Shared edit crosses into context. Expand the selected area.")
            wid, index = members[0]
            for x, y, *_ in (owners[wid]["paths"][0][index], edit["boundary"]["at"]):
                if not any(w <= x <= e and s <= y <= n for w, s, e, n in boxes):
                    raise ValueError("Shared edit outside surveyed bounds")
                if region and region.distance([(x, y)]) > margin + 1e-7:
                    raise ValueError("Shared edit outside selected area and margin")
            # A long way can touch the area at one end and share a remote junction at the other.
            kind, node = edit["boundary"]["id"].split(":")
            if any(w not in included and f["kind"] == kind and int(node) in f.get("node_ids", [])
                   for w, f in owners.items()):
                raise ValueError("Shared edit has participants outside the work area")
    return area, result, stats


def _summary(key, manifest, result, stats=None):
    area = manifest["area"]
    info = dict(revision=key, windows=len(manifest["windows"]),
                objects=len(result["objects"]), core=len(area["core"]), context=len(area["context"]),
                expanded=len(area["expanded"]), boundaries=len(result["boundaries"]),
                unresolved_approaches=len(area["unresolved"]) if "frame" in area else None,
                restored_paths=sum(w["restored_paths"] for w in manifest["windows"].values()),
                identity_reviews=sum(bool(f.get("identity_review")) for f in result["objects"].values()),
                edits=len(result["edits"]))
    if "survey_bounds_covered" in area:
        info["survey_bounds_covered"] = area["survey_bounds_covered"]
    if stats is not None:
        info.update(stats)
    return info


def _publish(root, project, snapshots, request, events, pointer, previous, edits=None):
    base = _base(root)
    area, result, stats = _assemble(snapshots, request, events, edits, previous)
    windows = {}
    for key, snapshot in sorted(snapshots.items()):
        w, s, e, n = snapshot["inventory"]["bbox"]
        windows[key] = dict(snapshot=production.pin(base, snapshot),
                            frame=source_area.make_frame([(w+e)/2, (s+n)/2, 0.]),
                            restored_paths=snapshot["restored_paths"],
                            coverage=snapshot["inventory"])
    manifest = dict(schema=SCHEMA, windows=windows, request=request, area=area,
                    lineage=events, result=production.pin(base, result))
    key = production.pin(base, manifest)
    if not pointer["history"] or pointer["history"][-1] != key:
        pointer["history"].append(key)
        production.atomic(_pointer(root, project), encode(pointer).encode())
    return _summary(key, manifest, result, stats)


def _replacement(pointer, change):
    if (not pointer["history"] or not isinstance(change, dict) or set(change) != {"base", "edits"}
            or change.get("base") != pointer["history"][-1] or not isinstance(change["edits"], list)):
        raise ValueError("Expected the current project base and a complete edits list")
    return change["edits"]


def build(root, project, windows=(), run=None, geometry=None, margin_m=200, *, replacement=None):
    path = _pointer(root, project)
    if geometry is None and margin_m != 200:
        raise ValueError("A margin requires a Polygon or LineString")
    with production.lock(root, "world_sources"):
        previous = None
        pointer = dict(schema=SCHEMA, project=project, history=[])
        if path.exists():
            pointer, _, previous = _read(root, project)
        edits = _replacement(pointer, replacement) if replacement is not None else None
        snapshots = {d["window"]: source_inputs.freeze(root, d)
                     for d in source_inputs.selections(root, windows, run)}
        if not snapshots:
            raise ValueError("No source snapshots")
        request = dict(geometry=geometry, margin_m=float(margin_m) if geometry is not None else None)
        return _publish(root, project, snapshots, request, source_lineage.history(root), pointer, previous, edits)


def _snapshots(root, manifest):
    return {key: production.read(_base(root), w["snapshot"]) for key, w in manifest["windows"].items()}


def apply(root, project, change):
    with production.lock(root, "world_sources"):
        pointer, manifest, previous = _read(root, project)
        edits = _replacement(pointer, change)
        if source_lineage.history(root) != manifest["lineage"]:
            raise ValueError("Identity registry changed. Refresh the project before editing.")
        return _publish(root, project, _snapshots(root, manifest), manifest["request"],
                        manifest["lineage"], pointer, previous, edits)


def verify(root, project, revision=None):
    pointer, manifest, previous = _read(root, project, revision)
    # Rebuild from the pinned input only, with no live registry, catalog, network or prior result.
    snapshots = _snapshots(root, manifest)
    area, result, _ = _assemble(snapshots, manifest["request"], manifest["lineage"], previous["edits"])
    if area != manifest["area"] or source_inputs.digest(result) != manifest["result"]:
        raise ValueError("Clean rebuild differs from the saved revision")
    return dict(_summary(revision or pointer["history"][-1], manifest, result), verified=True)


def inspect(root, project, revision=None, owner=None):
    pointer, manifest, result = _read(root, project, revision)
    key = revision or pointer["history"][-1]
    if owner is None:
        return dict(summary=_summary(key, manifest, result), manifest=manifest, history=pointer["history"],
                    edits=result["edits"])
    if owner not in result["objects"]:
        raise ValueError("Unknown owner")
    deps = result["dependencies"][owner]
    observations = []
    for window, w in manifest["windows"].items():
        snapshot = production.read(_base(root), w["snapshot"])
        for f in snapshot["features"]:
            if f["world_id"] == owner:
                observations.append(dict(window=window, id=f["id"], snapshot=w["snapshot"],
                                         reference=snapshot["references"][f["source"]],
                                         proposals=f.get("proposals", {}), evidence=f.get("evidence", {}),
                                         conflicts=f.get("conflicts", {})))
    return dict(revision=key, base=result["inputs"][owner], record=result["objects"][owner],
                observations=observations, dependencies=deps,
                boundaries={k: result["boundaries"][k] for k in deps["boundaries"]})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=os.environ.get("JH_WORLD_STORE"))
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("coverage", "build", "inspect", "verify", "apply", "lineage"):
        sub = commands.add_parser(name)
        if name in ("coverage", "build"):
            sub.add_argument("--window", action="append", default=[], help="Repeat to combine saved windows")
            sub.add_argument("--run", help="Use pinned production tiles instead of viewer windows")
        if name == "coverage":
            sub.add_argument("--json", action="store_true")
            sub.add_argument("--blocked", action="append", default=[], help="Exclude a source key in the report")
        elif name == "build":
            sub.add_argument("--area", type=Path, help="GeoJSON geometry (Polygon or LineString)")
            sub.add_argument("--margin-m", type=float, default=200)
            sub.add_argument("--replace-edits", type=Path, help="Reviewed overlay against refreshed sources")
        if name in ("inspect", "verify"):
            sub.add_argument("--revision")
        if name == "inspect":
            sub.add_argument("--owner")
        if name != "coverage" and name != "lineage":
            sub.add_argument("project")
        if name in ("apply", "lineage"):
            sub.add_argument("file", type=Path)
    args = parser.parse_args(argv)
    if not args.store:
        parser.error("Set JH_WORLD_STORE or pass --store DIRECTORY")
    root = args.store.expanduser().resolve()
    try:
        if not root.is_dir() or root.is_relative_to(production.HERE.parents[1]):
            raise ValueError("Use an existing private store outside the repository")
        if args.command == "coverage":
            reports = [source_inputs.inventory(d, args.blocked)
                       for d in source_inputs.selections(root, args.window, args.run)]
            print(encode(reports) if args.json else _table(reports))
            return
        if args.command == "build":
            geometry = json.loads(args.area.read_bytes()) if args.area else None
            if args.area and not isinstance(geometry, dict):
                raise ValueError("Expected a Polygon or LineString")
            changes = json.loads(args.replace_edits.read_bytes()) if args.replace_edits else None
            if args.replace_edits and not isinstance(changes, dict):
                raise ValueError("Expected a replacement edit document")
            output = build(root, args.project, args.window, args.run, geometry, args.margin_m, replacement=changes)
        elif args.command == "inspect":
            output = inspect(root, args.project, args.revision, args.owner)
        elif args.command == "verify":
            output = verify(root, args.project, args.revision)
        elif args.command == "apply":
            output = apply(root, args.project, json.loads(args.file.read_bytes()))
        else:
            with production.lock(root, "world_sources"):
                output = dict(event=source_lineage.register(root, json.loads(args.file.read_bytes())))
        print(encode(output))
    except production.ERRORS + (KeyError, TypeError, IndexError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
