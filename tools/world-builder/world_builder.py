#!/usr/bin/env python3
"""Compile Japan Horizon buildings locally. No game or network is required."""

import argparse
import json
import sys
import time
from pathlib import Path

from batch import package
from builder import ESCAPES, example, generate
from gallery import catalog, escape_traits, preview
from kit import Kit
from records import LODS, strict_json


def run(args):
    kit = Kit()
    if args.action == "scene":
        from kit import digest
        from scene_builder import generate_scene
        from scene_package import package_scene, publish

        raw = args.record.read_bytes()
        group = generate_scene(raw, {"kit": kit, "world_key": args.world_key})
        group["source_sha256"] = digest(raw)
        files = package_scene(group)
        publish(args.output, files)
        return json.loads(files["resolved.json"])
    if args.action == "district":
        from district import build_district

        return build_district(
            args.project,
            args.export,
            args.output,
            kit,
            base=args.base,
            workers=args.workers,
            html=args.html,
            focus=args.focus,
        )
    if args.action == "compare":
        from district import compare_sources

        return compare_sources(args.project, args.previous, args.export)
    if args.action == "demo":
        from project_inputs import demo
        from scene_package import publish

        project, export = demo(kit)
        files = {
            root + "/" + k: v
            for root, items in (("project", project), ("export", export))
            for k, v in items.items()
        }
        publish(args.output, files)
        return {"kit_revision": kit.revision, "directories": ["project", "export"]}
    if args.action == "list":
        return catalog(kit)["groups"]
    if args.action == "check":
        start = time.monotonic()
        kit.validate_all()
        counts = {}
        info = catalog(kit)
        for key, record in info["examples"].items():
            if "street" in record:
                counts[key] = {lod: len(preview(record, kit, lod)["geometry"][lod]) for lod in LODS}
            else:
                r = preview(record, kit, "near", info["traitExamples"].get(key))
                counts[key] = {lod: len(mesh) for lod, mesh in r["geometry"].items()}
        return dict(
            revision=kit.revision,
            inventory={k: len(v) for k, v in kit.catalog.items() if isinstance(v, list)},
            triangles=counts,
            validation_seconds=round(time.monotonic() - start, 3),
        )
    if args.action == "example":
        return example(args.id, kit)
    if args.example:
        original = None
        r = example(args.example, kit)
    else:
        original = args.record.read_bytes()
        r = strict_json(original)
    edit = strict_json(args.edit.read_bytes()) if args.edit else None
    source = args.traits
    if not source and args.record and args.record.parent.name == "sites":
        sibling = args.record.parent.parent / "traits" / args.record.name
        if sibling.exists():
            source = sibling
    traits = source.read_bytes() if source else None
    if traits is None and args.example in ESCAPES:
        traits = escape_traits(r, ESCAPES[args.example], kit)
    result = generate(
        r,
        kit,
        world_key=args.world_key,
        edit=edit,
        original_bytes=original,
        traits=traits,
    )
    files = package(result)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        for filename in files:
            if (args.output / filename).exists():
                raise ValueError(f"output: {filename} exists, choose a new directory")
        for name, data in files.items():
            with (args.output / name).open("xb") as target:
                target.write(data)
    return json.loads(files["resolved.json"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("list", help="list example IDs")
    actions.add_parser("check", help="validate the kit and generate every example")
    actions.add_parser("example", help="print an editable input record").add_argument("id")
    sub = actions.add_parser("generate", help="generate all three levels of detail")
    src = sub.add_mutually_exclusive_group(required=True)
    src.add_argument("--record", type=Path, help="path to a jh.building.v1 JSON file")
    src.add_argument("--example", help="fixture, style, landmark or frozen model ID")
    sub.add_argument("--edit", type=Path, help="reviewed replacement matching the input digest")
    sub.add_argument(
        "--traits",
        type=Path,
        help="separate jh.traits.v1 companion (auto-paired under sites/ and traits/)",
    )
    sub.add_argument("--world-key", default="world_demo")
    sub.add_argument("--output", type=Path, help="write the model files and resolved.json here")
    scene = actions.add_parser("scene", help="compile a standalone jh.scene.v1 record")
    scene.add_argument("--record", type=Path, required=True)
    scene.add_argument("--world-key", default="world_demo")
    scene.add_argument("--output", type=Path, required=True)
    demo = actions.add_parser("demo", help="stage the synthetic shop and underpass")
    demo.add_argument("--output", type=Path, required=True)
    district = actions.add_parser("district", help="validate and stage an offline project review")
    district.add_argument("--project", type=Path, action="append", required=True)
    district.add_argument("--export", type=Path, required=True)
    district.add_argument("--output", type=Path, required=True)
    district.add_argument(
        "--html", action="store_true", help="include an offline before and after viewer"
    )
    district.add_argument("--focus", help="add an isolated building to the offline viewer")
    district.add_argument("--workers", type=int, default=1)
    district.add_argument("--base", action="store_true", help="rebuild the original selection")
    diff = actions.add_parser("compare", help="show old, new and authored records without rebasing")
    for key in ("project", "previous", "export"):
        diff.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    try:
        result = run(args)
    except (ValueError, OSError) as exc:
        field, _, reason = str(exc).partition(": ")
        print(
            json.dumps(
                {
                    "diagnostics": [
                        dict(
                            severity="error",
                            object_id=field.split(".")[0],
                            path=field,
                            reason=reason or field,
                        )
                    ]
                }
            ),
            file=sys.stderr,
        )
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
