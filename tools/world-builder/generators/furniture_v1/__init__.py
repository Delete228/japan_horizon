"""Original kit street props and the fixed starter vending machine. GPL-3.0-only."""

from records import ident, length, require, vector
from scene_surroundings_mesh import instance

PARAMS = "at_m yaw_deg kind"
KINDS = "lamp signal sign pole cabinet bollard vending"


def family(kind):
    return "sign_board" if kind == "sign" else kind


def validate(ctx, p, path):
    vector(p["at_m"], path + ".at_m", limit=1e9)
    length(p["yaw_deg"], path + ".yaw_deg", 0, 359.999)
    if "variant" in p:
        key = ident(p["variant"], path + ".variant")
        stem, _, suffix = key.rpartition("_")
        mod = ctx.kit.modules.get(key, {})
        require(
            p["kind"] != "vending"
            and stem == family(p["kind"])
            and suffix.isdigit()
            and mod.get("kind") == "glb"
            and mod.get("mount") == "base",
            path + ".variant",
            "expected a matching base-mounted prop",
        )


def draw(ctx, p, result):
    model = (
        "vending_machine" if p["kind"] == "vending" else p.get("variant", family(p["kind"]) + "_01")
    )
    result["choices"][f"placement/{result['id']}/model"] = model
    instance(ctx, result, model, p["at_m"], p["yaw_deg"])
