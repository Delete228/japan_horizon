"""Offline checks for tunnel clearances, terrain ownership and station details.

SPDX-License-Identifier: GPL-3.0-only
"""

import json
import unittest
from pathlib import Path

from builder import example, generate
from scene_builder import check_clearance, generate_scene
from scene_geometry import area, height, intersects
from scene_package import package_scene


def fixture(name):
    root = Path(__file__).parent / "fixtures" / "scenes"
    return json.loads((root / ("s_" + name + ".json")).read_bytes())


def params(scene, key):
    return next(x["build"]["params"] for x in scene["objects"] if x["id"] == key)


class TunnelTests(unittest.TestCase):
    def patch_scene(self, z, plaza=False):
        patch = {
            "id": "cover",
            "vertices_m": [[-5, -5, z], [5, -5, z], [5, 5, z], [-5, 5, z]],
            "triangles": [[0, 1, 2], [0, 2, 3]],
        }
        build = {
            "mode": "generator",
            "id": "terrain_v1",
            "params": {"patch": "cover", "material": "soil"},
        }
        if plaza:
            build["id"] = "plaza_v1"
            build["params"] = {"patch": "cover", "kind": "forecourt", "surface": "concrete"}
        return {
            "schema": "jh.scene.v1",
            "id": "s_cover",
            "grid": "demo_grid",
            "patches": [patch],
            "objects": [{"id": "ground", "build": build}],
        }

    def test_terrain_and_plaza_must_leave_the_reserved_passage_open(self):
        for plaza in (False, True):
            scene = fixture("tunnel")
            ground = self.patch_scene(0, plaza)
            scene["patches"] = ground["patches"]
            scene["objects"].extend(ground["objects"])
            with self.subTest(plaza=plaza), self.assertRaisesRegex(
                ValueError, r"ground\.surfaces.*free"
            ):
                generate_scene(scene)

    def test_foreign_ground_respects_excavation_without_an_explicit_reserve(self):
        scene = fixture("tunnel")
        scene["reserves"] = []
        bore = generate_scene(scene)
        # The roof touches the cover at -2 + 4.8 + 0.35 m.
        check_clearance([bore, generate_scene(self.patch_scene(3.15))], {})
        for z in (3.149, 0):
            with self.subTest(z=z), self.assertRaisesRegex(
                ValueError, r"ground\.surfaces.*bore"
            ):
                check_clearance([generate_scene(self.patch_scene(z)), bore], {})

    def test_open_endpoints_and_continuous_lining(self):
        scene = fixture("tunnel")
        objects = generate_scene(scene)["objects"]
        bore = objects["bore"]
        self.assertEqual(bore["portals"], ["south", "north"])
        self.assertEqual(bore["carrier_id"], "street")
        self.assertEqual([s["id"] for s in bore["sockets"]], bore["portals"])
        self.assertEqual(len(bore["surfaces"]), 0)
        self.assertEqual(bore["movements"], [])
        reserve = scene["reserves"][0]
        self.assertFalse(any(intersects(v, reserve) for v in bore["obstacles"]))
        self.assertTrue(any(intersects(v, reserve) for v in bore["excavation"]))
        self.assertEqual(
            min(v["bottom_m"] for v in bore["obstacles"] if v["kind"] == "ceiling"), 2.8
        )
        self.assertEqual(max(v["top_m"] for v in objects["shoulder"]["obstacles"]), -2)
        for mesh in bore["geometry"].values():
            for buf in mesh.groups.values():
                for x, y in zip(buf[::5], buf[1::5]):
                    self.assertFalse(-4 < x < 4 and 0 < y < 4.8)

    def test_lateral_vertical_and_drainage_conflicts(self):
        for field, value in (("side_margin_m", 0.499), ("clear_height_m", 4.799)):
            scene = fixture("tunnel")
            params(scene, "bore")[field] = value
            with (
                self.subTest(field=field),
                self.assertRaisesRegex(ValueError, r"bore\.obstacles.*free"),
            ):
                generate_scene(scene)
        scene = fixture("tunnel")
        scene["reserves"].append(
            {
                "id": "drain",
                "owner": "street",
                "outer_m": [[3, -22], [4, -22], [4, -18], [3, -18]],
                "bottom_m": -3,
                "top_m": -1,
            }
        )
        with self.assertRaisesRegex(ValueError, "shoulder.obstacles.*drain"):
            generate_scene(scene)


class StationTests(unittest.TestCase):
    def test_platform_furniture_and_pitch_over_a_break(self):
        scene = fixture("station")
        objects = generate_scene(scene)["objects"]
        self.assertEqual(objects["platform"]["surfaces"][0]["material"], "concrete")
        self.assertFalse(objects["signal"]["movements"])
        self.assertIn("props/vending_machine/model.glb", objects["vending"]["dependencies"])
        self.assertEqual(objects["vending"]["bounds_m"][1][1], 3)
        self.assertEqual(objects["cabinet"]["bounds_m"][0][1], 1.75)
        self.assertEqual(objects["cabinet"]["bounds_m"][1][1], 2.25)
        fence = objects["fence"]
        self.assertEqual(fence["posts_m"], [s for s in range(0, 44, 2) if not 20 <= s < 24])
        self.assertFalse(any(intersects(v, scene["reserves"][2]) for v in fence["obstacles"]))
        self.assertGreater(len(fence["geometry"]["near"]), len(fence["geometry"]["far"]))

    def test_rotated_prop_uses_bottom_center_and_full_declared_width(self):
        scene = fixture("station")
        params(scene, "lamp").update(yaw_deg=90, variant="lamp_01")
        lamp = generate_scene(scene)["objects"]["lamp"]
        self.assertEqual(lamp["choices"]["placement/lamp/model"], "lamp_01")
        low, high = lamp["bounds_m"]
        for value, want in zip(low + high, [-8.175, -6.55, 0, -7.825, -5.05, 6]):
            self.assertAlmostEqual(value, want, 6)

    def test_station_errors_name_owner_and_field(self):
        for key, change, field in (
            ("lamp", {"variant": "cabinet_01"}, "variant"),
            ("vending", {"variant": "vending_01"}, "variant"),
            ("lamp", {"yaw_deg": 360}, "yaw_deg"),
            ("fence", {"post_pitch_m": 0}, "post_pitch_m"),
            ("divide_0", {"s_m": 42}, "length_m"),
            ("divide_0", {"t_m": 3}, "width_m"),
            ("divide_0", {"run": "r_track"}, "run"),
        ):
            scene = fixture("station")
            params(scene, key).update(change)
            with (
                self.subTest(key=key, field=field),
                self.assertRaisesRegex(ValueError, key + ".build.params." + field),
            ):
                generate_scene(scene)
        scene = fixture("station")
        for v in scene["patches"][0]["vertices_m"][2:]:
            v[1] = 5.01
        with self.assertRaisesRegex(ValueError, "platform.build.params.patch.*track_air"):
            generate_scene(scene)

    def test_marking_tracks_individual_triangles_on_a_taper(self):
        scene = fixture("station")
        scene["objects"] = [obj for obj in scene["objects"] if obj["id"] in ("street", "divide_0")]
        scene["runs"] = scene["runs"][:1]
        scene["reserves"] = []
        scene["runs"][0]["via"] = [[0, -10, 0, 4, 0.075]]
        params(scene, "divide_0").update(kind="arrow", s_m=12, t_m=0.9, length_m=21, width_m=1.1)
        objects = generate_scene(scene)["objects"]
        paint = objects["divide_0"]
        self.assertEqual(paint["surfaces"], [])
        tris = objects["street"]["surfaces"][0]["triangles"]
        e, n, u = paint["origin_m"]
        for buf in paint["geometry"]["near"].groups.values():
            for i in range(0, len(buf), 15):
                # A triangle's center reveals a decal interpolated across the wrong diagonal.
                x, z, y = (sum(buf[i + j : i + 15 : 5]) / 3 for j in range(3))
                actual = next(h for tri in tris if (h := height(tri, e + x, n - y)) is not None)
                self.assertAlmostEqual(u + z - 0.002, actual)


class LandscapeTests(unittest.TestCase):
    def test_house_by_a_paddy_and_canal(self):
        scene = fixture("landscape")
        house = generate(example("tile_house"), reserves=scene["reserves"])
        entrance = next(s for s in house["sockets"] if s["kind"] == "entrance")
        self.assertEqual(entrance["grid_m"], [-1.2, 0, 0])
        scene["buildings"] = [house["id"]]
        result = generate_scene(scene, {"buildings": {house["id"]: house}})
        objects = result["objects"]
        self.assertEqual(result["buildings"], ["tile_house"])
        self.assertEqual(len(objects["waterway"]["banks_m"]), 4)
        # The bank extends to the adjoining terrain, leaving no visible gap.
        self.assertEqual(objects["waterway"]["bounds_m"][1][2], 0)
        for key in ("waterway", "forest", "paddy"):
            self.assertEqual(objects[key]["surfaces"], [])
        # The 40 x 4 patch loses exactly the 16 x 2 sidewalk.
        ground = objects["ground_approach"]["surfaces"][0]["triangles"]
        self.assertAlmostEqual(sum(map(area, ground)), 128)
        forest = objects["forest"]
        self.assertEqual(len(forest["choices"]), 5)
        self.assertTrue(
            all(x in ("conifer_01", "broadleaf_01") for x in forest["choices"].values())
        )
        scene["objects"].reverse()
        shuffled = generate_scene(scene, {"workers": 2, "buildings": {house["id"]: house}})
        self.assertEqual(package_scene(result), package_scene(shuffled))

    def test_walkway_above_ground_keeps_the_lower_surface(self):
        scene = fixture("landscape")
        for port in scene["ports"]:
            port["at_m"][2] = 2
        ground = generate_scene(scene)["objects"]["ground_approach"]
        self.assertAlmostEqual(sum(map(area, ground["surfaces"][0]["triangles"])), 160)

    def test_plaza_cannot_claim_a_ground_triangle_twice(self):
        scene = fixture("landscape")
        scene["objects"].append(
            {
                "id": "yard",
                "build": {
                    "id": "plaza_v1",
                    "mode": "generator",
                    "params": {"patch": "bank", "kind": "courtyard", "surface": "unknown"},
                },
            }
        )
        with self.assertRaisesRegex(ValueError, "ground_bank.build.params.patch.*yard"):
            generate_scene(scene)

    def test_slots_are_pinned_to_the_patch(self):
        for pos in ([8, 0, 0.001], [21, 0, 0]):
            scene = fixture("landscape")
            params(scene, "forest")["slots"][0]["at_m"] = pos
            with self.assertRaisesRegex(ValueError, "forest.build.params.slots.*at_m"):
                generate_scene(scene)
        scene = fixture("landscape")
        params(scene, "forest")["kind"] = "unknown"
        trees = generate_scene(scene)["objects"]["forest"]
        self.assertEqual(trees["obstacles"], [])
        self.assertEqual(trees["choices"], {})

    def test_confirmed_land_use_only(self):
        scene = fixture("landscape")
        params(scene, "paddy")["kind"] = "unknown"
        with self.assertRaisesRegex(ValueError, "paddy.build.params.state"):
            generate_scene(scene)
        scene = fixture("landscape")
        params(scene, "waterway")["patch"] = "woods"
        with self.assertRaisesRegex(ValueError, "forest.build.params.slots.*waterway"):
            generate_scene(scene)
