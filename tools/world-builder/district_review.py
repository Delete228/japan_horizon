"""In-memory district review. Requests cannot select paths on the server.

SPDX-License-Identifier: GPL-3.0-only
"""

import io
import math
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from district import assemble, files_for
from kit import canonical
from mesh import Mesh
from project_inputs import GUIDE, SCENE, demo, edit_files, parse_project
from records import LODS, closed, enum, require

SAMPLES = Path(__file__).parent / "fixtures/scenes"


def samples():
    return {
        "s_underpass": GUIDE / SCENE / "sites/s_underpass.json",
        **{p.stem: p for p in sorted(SAMPLES.glob("*.json"))},
    }


def sample(name, kit):
    if name == "station_corner":
        project, export = demo(kit)
    else:
        raw = samples()[enum(name, samples(), "sample")].read_bytes()
        project, export = {}, {"scene.json": raw}
    return {
        k: {path: v.decode("utf-8") for path, v in data.items()}
        for k, data in (("project", project), ("export", export))
    }


def archive(files):
    out = io.BytesIO()
    with ZipFile(out, "w") as z:
        for k, raw in sorted(files.items()):
            z.writestr(ZipInfo(k), raw, compress_type=ZIP_DEFLATED)
    return out.getvalue()


def _bytes(files):
    require(isinstance(files, dict), "files", "expected a file map")
    for k, v in files.items():
        require(
            isinstance(v, str)
            and "\\" not in k
            and not any(x in ("", ".", "..") for x in k.split("/")),
            "files",
            "invalid project path or content",
        )
    return {k: v.encode("utf-8") for k, v in files.items()}


def _scene(raw, kit):
    from scene_builder import generate_scene

    group = generate_scene(raw, {"kit": kit, "world_key": "japan_horizon"})
    return {"grid": group["grid"], "changes": {}}, {}, {group["id"]: group}


def render(assembly, lod):
    manifest, buildings, groups = assembly
    objects = [r for group in groups.values() for r in group["objects"].values()]
    all_items = [*buildings.values(), *objects]
    mesh = Mesh()
    for obj in all_items:
        if not obj["geometry"]:
            continue
        e, n, z = obj.get("origin_m") or obj.get("anchor_m")
        theta = math.radians(obj.get("yaw_deg", 0))
        mesh.add(obj["geometry"][lod], (e, z, -n), (math.cos(theta), 0, math.sin(theta)))
    require(len(mesh) > 0, "geometry", "nothing to display")
    return {
        "mesh": mesh.batches(),
        "bounds": mesh.bounds(),
        "triangles": len(mesh),
        "grid": manifest["grid"],
        "changes": manifest["changes"],
        "edited": manifest.get("edited_buildings", []),
        "objects": [r["id"] for r in all_items],
        "ports": [p for g in groups.values() for p in g["ports"]],
        "piers": [p for r in objects for p in r.get("piers", [])],
        "entrances": [s["grid_m"] for r in buildings.values() for s in r["sockets"]],
        "movements": sum(len(g["movements"]) for g in groups.values()),
        "diagnostics": [d for obj in all_items for d in obj["diagnostics"]],
    }


def review(data, kit):
    closed(data, "request", "project export operation", "base lod camera")
    op = enum(data["operation"], "preview project build", "operation")
    lod = enum(data.get("lod", "near"), LODS, "lod")
    base = data.get("base", False)
    require(type(base) is bool, "base", "expected a boolean")
    require(
        op != "project" or not base,
        "base",
        "validate the authored revision before saving a project",
    )
    project, export = map(_bytes, (data["project"], data["export"]))
    if not project and set(export) == {"scene.json"}:
        from scene_package import package_scene

        result = _scene(export["scene.json"], kit)
        if op == "build":
            return archive(package_scene(next(iter(result[2].values()))))
        require(op == "preview", "operation", "use the project editor for edits")
    else:
        result = assemble([project], export, kit, base=base)
        if op == "build":
            return archive(files_for(result))
        if op == "project":
            p = parse_project(project["project.json"], kit.revision)
            files = {k: project[k] for k in ["project.json", *edit_files(p)]}
            if "camera" in data:
                files["camera.json"] = canonical(data["camera"]) + b"\n"
            return archive(files)
    return render(result, lod)


def comparison(before, after, kit, focus=None):
    """Self-contained review without source records, edit files or external connections."""
    import base64
    import gzip

    from kit import HERE

    static = HERE / "test"

    def text(name):
        return (static / name).read_text(encoding="utf-8")

    def encoded(data):
        return base64.b64encode(data).decode("ascii")

    def bundle(data):
        return encoded(gzip.compress(canonical(data), compresslevel=3, mtime=0))

    images = {}
    studies = {}
    for key, solo in (("area", False), ("building", True)):
        if solo and not focus:
            continue
        pairs = {}
        for name, assembly in (("base", before), ("edit", after)):
            if solo:
                require(focus in assembly[1], "focus", "expected a project building")
                assembly = assembly[0], {focus: assembly[1][focus]}, {}
            for lod in LODS:
                data = render(assembly, lod)
                if solo:
                    entrances = assembly[1][focus]["sockets"]
                    if entrances:
                        east, north, _ = entrances[0]["direction_enu"]
                        data["approach"] = math.atan2(east, -north)
                for row in data["mesh"]:
                    mat = row["material"]
                    path = kit.materials[mat]
                    if path and mat not in images:
                        images[mat] = "data:image/png;base64," + encoded(path.read_bytes())
                pairs[name + "-" + lod] = bundle(data)
        studies[key] = pairs
    html = text("district.html")
    script = (
        text("viewer.js")
        + "\n"
        + text("project.js")
        + "\n"
        + "\n".join(
            line for line in text("district.js").splitlines() if not line.startswith("import ")
        )
    )
    payload = canonical({"studies": studies, "materials": images}).decode("ascii")
    html = html.replace(
        'href="mark.svg"',
        'href="data:image/svg+xml;base64,' + encoded((static / "mark.svg").read_bytes()) + '"',
    )
    html = html.replace(
        'src="mark.svg"',
        'src="data:image/svg+xml;base64,' + encoded((static / "mark.svg").read_bytes()) + '"',
    ).replace('href="/"', 'href="#"')
    html = html.replace(
        '<link rel="stylesheet" href="district.css">', "<style>" + text("district.css") + "</style>"
    )
    html = html.replace(
        '<script type="module" src="district.js"></script>',
        '<script id="review-data" type="application/json">'
        + payload
        + "</script>\n"
        + '<script type="module">'
        + script
        + "</script>",
    )
    return html.encode("utf-8")
