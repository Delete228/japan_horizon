"""Recreate original building art in a separate directory for comparison.

Use a new destination by default to keep artist revisions intact.
SPDX-License-Identifier: GPL-3.0-only
"""

import argparse
import sys
from json import dumps
from math import ceil, floor
from pathlib import Path
from tempfile import TemporaryDirectory

from mesh import write_glb

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from art.world.kit.v1.source.landmarks.tokyo import LANDMARKS, landmark, model_parts
from art.world.kit.v1.source.materials.street import arch, street_paint
from art.world.kit.v1.source.materials.surfaces import PANELS, REPEATS, panel, repeat
from art.world.kit.v1.source.modules.fittings import FITTINGS, SHAPES, fitting, pieces
from art.world.kit.v1.source.modules.streets import STREET_MODULES, street_module


def portal():
    """A review-only insert on the night district gate."""
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "arch.png"
        arch().write(path)
        return path.read_bytes()


def fields(path, **entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(f"{k} = {dumps(v)}\n" for k, v in entries.items()), encoding="utf-8", newline="\n"
    )


def write_kit(path):
    def module(name, size, kind, materials, mount="wall"):
        fields(
            path / "modules" / name / "module.toml",
            id=name,
            size_m=size,
            kind=kind,
            materials=materials,
            mount=mount,
        )

    for name, artwork in street_paint():
        artwork.write(path / "materials" / name / "albedo.png")
    for name in REPEATS:
        repeat(name).write(path / "materials" / name / "albedo.png")
    for name, (width, height) in PANELS.items():
        panel(name).write(path / "materials" / name / "albedo.png")
        module(name, [width, height, 0], "panel", [name])
    for name, size in FITTINGS.items():
        materials = set()
        for level in ("near", "mid"):
            model = fitting(name, level)
            materials.update(token for token, color in model.groups)
            write_glb(path / "modules" / name / f"{level}.glb", model)
        module(name, size, "glb", sorted(materials), "roof" if name == "tank_01" else "wall")
    for name, size in STREET_MODULES.items():
        materials = set()
        for level in ("near", "mid"):
            model = street_module(name, level)
            materials.update(token for token, color in model.groups)
            write_glb(path / "modules" / name / f"{level}.glb", model)
        module(name, size, "glb", sorted(materials), "base")
    for name, (size, resize, material) in SHAPES.items():
        mount = "base" if name.startswith(("column_", "beam_")) else "roof"
        module(name, size, "shape", [material], mount)
        shape = path / "modules" / name / "shape.toml"
        fields(shape, resize=list(resize))
        with shape.open("a", encoding="utf-8", newline="\n") as f:
            for primitive, low, high in pieces(name):
                f.write(f'\n[[pieces]]\nprimitive = "{primitive}"\n')
                f.write(f'min = {low}\nmax = {high}\nmaterial = "{material}"\n')

    for name, (_, _, _, _, entries) in LANDMARKS.items():
        folder = path / "landmarks" / name
        bounds = []
        for level in ("near", "mid", "far"):
            model = landmark(name, level)
            bounds.append(model.bounds())
            write_glb(folder / f"{level}.glb", model)
        limits = [
            [rnd(round(op(b[i][j] for b in bounds) * 1000, 7)) / 1000 for j in range(3)]
            for i, op, rnd in [(0, min, floor), (1, max, ceil)]
        ]
        style = "temple_hall" if name == "kaminarimon" else "civic_block"
        descriptor = folder / "model.toml"
        fields(descriptor, id=name, styles=[style], entrances_m=entries, bounds_m=limits)
        with descriptor.open("a", encoding="utf-8", newline="\n") as f:
            for part in model_parts(name):
                f.write("\n[[parts]]\n")
                for key, value in part.items():
                    f.write(f"{key} = {dumps(value)}\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "destination", type=Path, help="directory for materials, modules and landmarks"
    )
    parser.add_argument(
        "--replace", action="store_true", help="overwrite files with matching names"
    )
    args = parser.parse_args()
    with TemporaryDirectory() as scratch:
        root = Path(scratch)
        write_kit(root)
        files = sorted(p.relative_to(root) for p in root.rglob("*") if p.is_file())
        if not args.replace:
            for path in files:
                if (args.destination / path).exists():
                    parser.error(f"{path} exists. Choose an empty directory or pass --replace.")
        for path in files:
            output = args.destination / path
            output.parent.mkdir(exist_ok=True, parents=True)
            with output.open("wb" if args.replace else "xb") as f:
                f.write((root / path).read_bytes())
        print(f"Wrote {len(files)} files to {args.destination}")


if __name__ == "__main__":
    main()
