"""The private map handoff is exercised with invented data only.

SPDX-License-Identifier: GPL-3.0-only
"""

import unittest
from copy import deepcopy
from pathlib import Path

from records import strict_json
from scene_builder import generate_scene
from scene_geometry import intersects
from scene_package import package_scene
from scene_records import prepare, validate

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / "docs/art/authoring/examples/scenes/v1/sites/s_underpass.json"


def fixture(name):
    return strict_json(
        (HERE / f"fixtures/scenes/s_{name}.json").read_bytes(), metric_precision=False
    )


def obj(data, key):
    return next(o["build"]["params"] for o in data["objects"] if o["id"] == key)


class SceneTests(unittest.TestCase):
    def setUp(self):
        self.scene = strict_json(BASE.read_bytes())

    def test_road_alignment_and_exact_contact(self):
        a, b = self.scene["ports"][:2]
        for p in (a, b):
            p.update(crossfall=0.02, grade=0.01235)
        b["at_m"][-1] = 4.494
        _, ctx = prepare(self.scene)
        run = ctx.runs["r_main"]
        self.assertEqual(run.point(0, 2), (2, -20, 4.04))
        self.assertAlmostEqual(run.height(2, -20), 4.04)
        a["crossfall"] = 0.123456
        self.assertEqual(validate(self.scene)["ports"][-2]["id"], "south")
        a["crossfall"] = 0.1234567
        with self.assertRaisesRegex(ValueError, "south.crossfall"):
            validate(self.scene)

    def test_westbound_grade_and_seam(self):
        s = self.scene
        a, b = s["ports"][2:]
        a.update(at_m=[20, 0, 13], heading_deg=270, grade=-0.01, crossfall=0.02)
        b.update(at_m=[-20, 0, 12.6], heading_deg=270, grade=-0.01, crossfall=0.02)
        _, ctx = prepare(s)
        self.assertEqual(ctx.runs["r_track"].point(20, 1), (0, 1, 12.82))
        seam = dict(a, id="seam", at_m=[0, 0, 12.8])
        s["ports"].append(seam)
        s["runs"][1]["end"] = "seam"
        s["runs"].append({"id": "next", "start": "seam", "end": b["id"], "via": []})
        carrier = deepcopy(s["objects"][1])
        carrier["id"] = "next_track"
        carrier["build"]["params"]["run"] = "next"
        s["objects"].append(carrier)
        s["objects"].pop(2)
        result = generate_scene(s)
        surfaces = [result["objects"][k] for k in ("track", "next_track")]
        self.assertEqual(surfaces[0]["sockets"][-1], surfaces[1]["sockets"][0])
        self.assertIn([-1, 0], surfaces[1]["cells"])
        self.assertEqual(len(result["movements"]), 1)

    def test_invalid_shapes_and_references(self):
        for path, edit in (
            ("street.build.params", lambda s: obj(s, "street").update(unknown=1)),
            ("street.build.params.lanes", lambda s: obj(s, "street").update(lanes=True)),
            ("street.build.id", lambda s: s["objects"][0]["build"].update(id="facade_v1")),
            ("r_main.via", lambda s: s["runs"][0].update(via=[[0, -20, 4, 7, 0]])),
            ("south.grade", lambda s: s["ports"][0].update(grade=0.01)),
            ("north.heading_deg", lambda s: s["ports"][1].update(heading_deg=90)),
            ("r_track.start", lambda s: s["runs"][1].update(start="north")),
            ("r_track.end", lambda s: s["runs"][1].update(end="missing")),
            ("west.at_m", lambda s: s["ports"][2]["at_m"].__setitem__(0, 1.2345)),
            ("track.build.params.run", lambda s: obj(s, "track").update(run="r_main")),
            ("track.build.params.gauge_m", lambda s: obj(s, "track").update(gauge_m=5)),
            ("free.owner", lambda s: s["reserves"][0].update(owner="unknown")),
            ("free.top_m", lambda s: s["reserves"][0].update(top_m=4)),
            ("buildings", lambda s: s.update(buildings=["missing"])),
        ):
            data = deepcopy(self.scene)
            edit(data)
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, path):
                generate_scene(data)
        for text in (b'{"id":0,"id":1}', b'{"a":Infinity}', b'{"a":NaN}'):
            with self.assertRaises(ValueError):
                validate(text)

    def test_stable_output_and_lod_ownership(self):
        files = package_scene(generate_scene(BASE.read_bytes(), {"workers": 1}))
        for name in ("objects", "ports", "runs"):
            self.scene[name].reverse()
        self.assertEqual(files, package_scene(generate_scene(self.scene, {"workers": 4})))
        group = strict_json(files["resolved.json"], metric_precision=False)
        self.assertEqual(set(group["objects"]), {"street", "track", "viaduct"})
        for key, ref in group["objects"].items():
            child = strict_json(files[ref["file"]], metric_precision=False)
            self.assertEqual(set(child["geometry"]), {"near", "mid", "far"})
            self.assertEqual(child["owner"], [0, -1] if key == "street" else [-1, 0])

    def test_solid_clipping_distinguishes_touching_and_sloped_intrusion(self):
        ramp = {
            "outer_m": [[0, 0], [5, 0], [0, 5]],
            "bottom_m": 0,
            "top_m": 6,
            "lower_m": [0, 5, 0],
            "upper_m": [1, 6, 1],
        }
        box = {"outer_m": [[2, 0], [3, 0], [3, 1], [2, 1]], "bottom_m": 0, "top_m": 2}
        self.assertFalse(intersects(ramp, box))
        self.assertTrue(intersects(dict(box, top_m=2.01), ramp))
