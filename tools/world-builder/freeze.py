"""Author the frozen temple collection explicitly. Ordinary builds only read it."""

import argparse
import json
import math
from pathlib import Path

from builder import default_kit, example, generate
from kit import VERSION
from mesh import write_glb


def hall_record(number):
    key = f"temple_{number:02}"
    r = example("temple_hall")
    r.update(id=key, generation_key=str(number))
    width = 10 + (number % 9) * 0.75
    depth = 7 + (number % 8) * 0.7
    r["parts"][0].update(
        outer_m=[
            [-width / 2, 1],
            [width / 2, 1],
            [width / 2, round(depth + 1, 3)],
            [-width / 2, round(depth + 1, 3)],
        ],
        roof=("hip", "gable", "irimoya")[number % 3],
        height_m=7 + (number % 5) * 0.25,
    )
    r["build"].update(
        id="hall_v1",
        params=dict(
            bays_x=3 if width < 12 or number % 4 == 0 else 5,
            bays_d=2 + number % 3,
            eave_m=round(0.8 + 0.1 * (number % 7), 3),
            platform_m=round(0.18 * (1 + number % 4), 3),
            post_m=round(0.24 + 0.03 * (number % 5), 3),
            column="column_01" if number % 2 else "column_02",
        ),
    )
    return r


def freeze(destination, replace=False):
    kit = default_kit()
    for index in range(1, 51):
        r = hall_record(index)
        key = r["id"]
        source = destination / "source/models" / key
        out = destination / "models" / key
        if not replace and (out.exists() or source.exists()):
            raise ValueError("Use --replace to explicitly rebuild the frozen collection.")
        result = generate(r, kit)
        source.mkdir(parents=True, exist_ok=True)
        out.mkdir(parents=True, exist_ok=True)
        (source / "input.json").write_text(json.dumps(r, indent=2) + "\n", encoding="utf-8")
        (source / "source.toml").write_text(
            f'generator = "hall_v1"\nbuilder_version = "{VERSION}"\nkit_revision = {kit.revision}\n'
            'world_key = "world_demo"\nauthor = "Japan Horizon contributors"\nlicense = "GPL-3.0-only"\n',
            encoding="utf-8",
        )
        for lod, m in result["geometry"].items():
            write_glb(out / (lod + ".glb"), m)
        boxes = [m.bounds() for m in result["geometry"].values()]
        bounds = [
            [round(q(op(b[j][i] for b in boxes) * 1000) / 1000, 3) for i in range(3)]
            for j, (op, q) in enumerate(((min, math.floor), (max, math.ceil)))
        ]
        entries = [[round(x, 3) for x in s["position"]] for s in result["sockets"]]
        fields = ("id", "outer_m", "holes_m", "base_m", "height_m", "floors", "roof", "rise_m")
        p = result["parts"][0]
        text = (
            f'id = "{key}"\nstyles = ["temple_hall"]\nbounds_m = {bounds}\nentrances_m = {entries}\n'
            "\n[[parts]]\n" + "".join(f"{k} = {json.dumps(p[k])}\n" for k in fields)
        )
        (out / "model.toml").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--replace", action="store_true")
    options = parser.parse_args()
    freeze(options.destination, options.replace)
