"""Acceptance cases for the offline Python API, catalog, input and output contracts."""

import json
import shutil
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from batch import Batch, package
from builder import Context, choose, example, fits, generate
from kit import DEFAULT, Kit, canonical, digest
from mesh import read_glb
from records import fields, strict_json


class Contracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit = Kit()
        cls.kit.validate_all()

    def test_inventory_and_roundtrip(self):
        self.assertEqual(
            [
                len(self.kit.catalog[k])
                for k in ("styles", "materials", "modules", "models", "landmarks", "generators")
            ],
            [24, 67, 36, 50, 5, 21],
        )
        self.assertEqual(
            set(self.kit.building_generators),
            {"facade_v1", "hall_v1", "span_v1", "arch_passage_v1"},
        )
        self.assertEqual(len(self.kit.scene_generators), 17)
        for key in self.kit.styles:
            with self.subTest(style=key):
                rec = example(key)
                before = deepcopy(rec)
                result = generate(rec, self.kit)
                self.assertEqual(rec, before)
                self.assertEqual(result["producer"]["id"], self.kit.styles[key]["generator"])
                self.assertEqual(set(result["geometry"]), {"near", "mid", "far"})
                self.assertGreater(len(result["geometry"]["near"]), len(result["geometry"]["far"]))
        with TemporaryDirectory() as d:
            generated = generate(example("shop_stack"))
            output = package(generated)
            for level in generated["geometry"]:
                p = Path(d) / f"{level}.glb"
                p.write_bytes(output[p.name])
                self.assertEqual(
                    len(read_glb(p, self.kit.materials)), len(generated["geometry"][level])
                )
                self.assertEqual(
                    digest(p.read_bytes()),
                    json.loads(output["resolved.json"])["geometry"][level]["sha256"],
                )

    def test_scene_generators_are_not_building_generators_or_fallbacks(self):
        for mode in ("generator", "pool"):
            site = example("b_courtyard")
            build = {"mode": "generator", "id": "bridge_v1"}
            site["build"] = (
                build
                if mode == "generator"
                else {"mode": "pool", "id": "temple_small", "on_empty": build}
            )
            with self.assertRaisesRegex(ValueError, "build.id"):
                generate(site, self.kit)

    def test_skytree_requires_an_exact_unique_binding(self):
        site = example("tokyo_skytree")
        result = generate(site)
        self.assertEqual(result["bounds_m"][1][2], 634)
        self.assertEqual(result["sockets"][0]["grid_m"], [0, 0, 0])
        with self.assertRaisesRegex(ValueError, "already bound"):
            Batch().run([site, dict(site, id="duplicate", anchor_m=[500, 0, 0])])
        with self.assertRaisesRegex(ValueError, "compatible model"):
            generate(dict(site, style="tile_house"))
        reserve = {"outer_m": [[-1, 1], [1, 1], [1, 3], [-1, 3]], "bottom_m": 500, "top_m": 505}
        with self.assertRaisesRegex(ValueError, "compatible model"):
            generate(site, reserves=[reserve])
        for changes in (
            {"id": "wrong"},
            {"height_m": 488.999},
            {"holes_m": [[[0, 1], [0, 2], [1, 2], [1, 1]]]},
        ):
            site = example("tokyo_skytree")
            site["parts"][0].update(changes)
            with (
                self.subTest(changes=changes),
                self.assertRaisesRegex(ValueError, "compatible model"),
            ):
                generate(site)

    def test_reject_invalid_schema_geometry_or_dimensions(self):
        for bad in ('{"x":1,"x":2}', '{"x":NaN}', '{"x":0.0001}'):
            with self.assertRaises(ValueError):
                strict_json(bad)
        rec = example("b_shop")
        for data in [
            dict(id="../shop"),
            dict(yaw_deg=360),
            dict(use=None),
            dict(foo="extra"),
            dict(appearance=12),
            dict(build=dict(mode="generator", id="default", params={"script": "foo"})),
            dict(tags=["corner", "corner"]),
            dict(appearance=dict(window="window_78")),
            dict(appearance=dict(wall_color="#cebdaa")),
            dict(appearance=dict(wall="door_01")),
        ]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                generate({**rec, **data})
        p = rec["parts"][0]
        for fields_ in [
            dict(height_m=25),
            dict(height_m=-1),
            dict(floors=8),
            dict(outer_m=[[0, 0], [2, 2], [0, 3], [2, 0]]),
            dict(outer_m=[[0, 0], [2, 0], [0, 0]]),
            dict(holes_m=[[[0, 0], [0, 1], [1, 1], [1, 0]]]),
            dict(faces=[p["faces"][0]] * 2),
            dict(occupancy=[p["occupancy"][0]] * 2),
            dict(
                occupancy=[
                    {"from": 1, "to": 1, "use": "retail", "tenant": "a", "accent": "#000000"},
                    {"from": 2, "to": 2, "use": "office", "tenant": "a", "accent": "#123456"},
                ]
            ),
        ]:
            with self.subTest(fields=fields_), self.assertRaises(ValueError):
                generate({**rec, "parts": [{**p, **fields_}]})
        for name in ["temple_hall", "warehouse", "siding_house"]:
            r = example(name)
            r["parts"][0]["outer_m"][2][0] = 1
            with self.assertRaisesRegex(ValueError, "rectangle"):
                generate(r)

    def test_dimensions_floor_split_and_party_wall(self):
        r = example("tile_office")
        r["parts"][0].update(floors=3, height_m=10.401)
        p = generate(r)["parts"][0]
        self.assertEqual(p["floor_heights_m"], [3.334, 3.334, 3.333])
        r["parts"][0]["faces"][1]["role"] = "party"
        with self.assertRaisesRegex(ValueError, "party"):
            generate(r)

    def test_portable_model_selection_and_freezing(self):
        r = example("b_0001")
        ids = self.kit.pools["temple_fifty"]["members"]
        ctx = Context(self.kit, fields(r, self.kit), "world_demo", ())
        self.assertTrue(all(fits(ctx, self.kit.model("models", k)) for k in ids))
        self.assertEqual(generate(r)["selected_id"], "temple_30")
        self.assertEqual(choose("world_demo", "b_0001", "0", "prefab", reversed(ids)), "temple_30")
        self.assertEqual(
            choose("world_demo", "b_0001", "0", "prefab", set(ids) - {"temple_30"}), "temple_04"
        )
        fixed = example("b_fixed")
        a = generate(fixed)
        fixed.update(id="b_frozen", generation_key="alt", anchor_m=[-0.001, 250, 17])
        b = generate(fixed)
        self.assertEqual(b["owner"], [-1, 1])
        self.assertIs(a["geometry"]["near"], b["geometry"]["near"])
        self.assertEqual(a["choices"], {})
        impossible = deepcopy(fixed)
        impossible["parts"][0]["floor_heights_m"] = [9.5]
        with self.assertRaisesRegex(ValueError, "compatible"):
            generate(impossible)
        with self.assertRaisesRegex(ValueError, "appearance"):
            generate(dict(fixed, appearance={}))

    def test_inside_failure_fallback_and_hard_errors(self):
        r = example("b_0001")
        r["style"] = "shrine_hall"
        with self.assertRaisesRegex(ValueError, "compatible model"):
            generate(r)
        r["build"]["on_empty"] = dict(mode="generator", id="hall_v1")
        self.assertEqual(generate(r)["selected_id"], "hall_v1")
        r["build"]["id"] = "unknown"
        with self.assertRaisesRegex(ValueError, "build.id"):
            generate(r)
        r = example("b_tower")
        ring = r["parts"][0]["outer_m"]
        r["parts"][0]["outer_m"] = ring[1:] + ring[:1]
        self.assertEqual(generate(r)["selected_id"], "harbor_observatory")
        r["parts"][0]["height_m"] = 179.999
        with self.assertRaisesRegex(ValueError, "fits"):
            generate(r)

    def test_edit_review_and_repeat_builds(self):
        tower = example("b_tower")
        base = deepcopy(tower)
        base["build"] = dict(mode="generator", id="default")
        edit = dict(
            id=base["id"],
            reason="Use a custom tower",
            base_sha256=digest(canonical(base)),
            replacement=tower,
        )
        house = example("tile_house")
        house.update(anchor_m=[249.9, -0.001, 0])
        b = Batch(self.kit)
        a = b.run([base, house], [edit])
        self.assertEqual(a["b_tower"]["selected_id"], "harbor_observatory")
        self.assertEqual(a["tile_house"]["owner"], [0, -1])
        self.assertGreater(a["tile_house"]["bounds_m"][1][0], 250)
        house["generation_key"] = "changed"
        partial = b.run([house, base], [edit], workers=3)
        clean = Batch(self.kit).run([base, house], [edit])
        self.assertIs(partial["b_tower"], a["b_tower"])
        self.assertNotEqual(partial["tile_house"]["input_sha256"], a["tile_house"]["input_sha256"])
        for k in clean:
            self.assertEqual(package(clean[k]), package(partial[k]))
        for invalid in [[house], [dict(base, yaw_deg=10)], [tower, dict(tower, id="twin")]]:
            with self.assertRaises(ValueError):
                b.run(invalid, [edit] if house in invalid or len(invalid) == 1 else [])

    def test_reservations_and_placements(self):
        r = example("b_hall")
        reserve = dict(outer_m=[[-21, 8], [-20, 8], [-20, 11], [-21, 11]], bottom_m=8, top_m=20)
        with self.assertRaisesRegex(ValueError, "roof"):
            generate(r, reserves=[reserve])
        reserve.update(bottom_m=13)
        generate(r, reserves=[reserve])
        with self.assertRaisesRegex(ValueError, "protected"):
            Batch().run([example("tile_house"), example("tile_office")])

    def test_projected_roofs_and_gate_openings(self):
        a = example("b_hall")
        a.update(yaw_deg=0, anchor_m=[0, 0, 0])
        b = dict(a, id="neighbor", anchor_m=[16.5, 0, 0])
        with self.assertRaisesRegex(ValueError, "roof"):
            Batch().run([a, b])
        gate = example("kaminarimon")
        v = dict(outer_m=[[-1, 1], [1, 1], [1, 6], [-1, 6]], bottom_m=0, top_m=2.4)
        generate(gate, reserves=[v])
        with self.assertRaisesRegex(ValueError, "compatible"):
            generate(gate, reserves=[dict(v, top_m=3)])

    def test_texture_replacement_is_cosmetic_and_unknown_slot_fails(self):
        rec = example("tile_house")
        original = generate(rec)
        with TemporaryDirectory() as d:
            root = Path(d) / "kit"
            shutil.copytree(DEFAULT, root)
            dst = root / "materials/window_01/albedo.png"
            shutil.copyfile(root / "materials/window_02/albedo.png", dst)
            new = generate(rec, Kit(root))
            self.assertNotEqual(
                original["dependencies"]["albedo/window_01"],
                new["dependencies"]["albedo/window_01"],
            )
            for k in ("choices", "obstacles", "sockets", "bounds_m"):
                self.assertEqual(original[k], new[k])
            style = root / "styles/tile_house.toml"
            style.write_text(style.read_text().replace("window_01", "window_81"))
            with self.assertRaisesRegex(ValueError, "tile_house"):
                Kit(root)


if __name__ == "__main__":
    unittest.main()
