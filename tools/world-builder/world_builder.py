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
    try:
        result = run(parser.parse_args())
    except (ValueError, OSError) as exc:
        field, _, reason = str(exc).partition(": ")
        print(
            json.dumps(
                {"diagnostics": [dict(severity="error", path=field, reason=reason or field)]}
            ),
            file=sys.stderr,
        )
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
