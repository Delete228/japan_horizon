"""Geometric regressions for the desktop builder. No renderer or network required."""

import unittest

from builder import example, generate
from generators.facade_v1 import bays


def triangles(mesh, material=None):
    for (name, _), values in mesh.groups.items():
        if material is None or name == material:
            for i in range(0, len(values), 15):
                yield [values[n : n + 3] for n in (i, i + 5, i + 10)]


def roof_area(mesh, height):
    result = 0
    for a, b, c in triangles(mesh, "ROOF"):
        if all(abs(p[1] - height) < 1e-6 for p in (a, b, c)):
            # Positive signed area on a horizontal surface with outward normals.
            result += ((b[2] - a[2]) * (c[0] - a[0]) - (c[2] - a[2]) * (b[0] - a[0])) / 2
    return result


class StreetTest(unittest.TestCase):
    def test_glass_office_retains_curtain_tint_at_distance(self):
        site = example("glass_office")
        site["appearance"] = {"wall_color": "#EED799"}
        for lod, mesh in generate(site)["geometry"].items():
            with self.subTest(lod=lod):
                self.assertIn(("GLASS", "#548299"), mesh.groups)
                self.assertIn(("GLASS", "#EED799"), mesh.groups)

    def test_balcony_glazing_replaces_the_window_without_creating_a_street_door(self):
        site = example("shop_stack")
        result = generate(site)
        site["appearance"] = {"window": "window_02"}
        override = generate(site)
        self.assertEqual(result["sockets"], override["sockets"])
        self.assertEqual(sum(s["kind"] == "entrance" for s in result["sockets"]), 1)
        for level in ("near", "mid"):
            mesh = result["geometry"][level]
            explicit = override["geometry"][level]
            doors = list(triangles(mesh, "window_03"))
            self.assertTrue(doors)
            self.assertFalse(list(triangles(explicit, "window_03")))
            self.assertEqual(
                len(doors) + len(list(triangles(mesh, "window_02"))),
                len(list(triangles(explicit, "window_02"))),
            )
            first = min(p[1] for tri in doors for p in tri)
            self.assertAlmostEqual(first, result["parts"][0]["floor_heights_m"][0])

    def test_tenant_strip_has_one_matching_sign_and_plaque_per_upstairs_tenant(self):
        site = example("shop_stack")
        site["use"] = "mixed"
        part = site["parts"][0]
        part["occupancy"] = [
            {"from": 1, "to": 1, "use": "retail", "tenant": "music"},
            {"from": 2, "to": 3, "use": "food", "tenant": "soba", "accent": "#BE4A4B"},
            {"from": 4, "to": 4, "use": "retail"},
            {"from": 5, "to": 5, "use": "entertainment", "tenant": "arcade", "accent": "#2B67B7"},
            {"from": 6, "to": 6, "use": "food", "tenant": "soba"},
        ]
        result = generate(site)
        mesh = result["geometry"]["near"]
        for color in ("#BE4A4B", "#2B67B7"):
            vertices = mesh.groups["sign_02", color]
            self.assertEqual(len(vertices), 30)
            self.assertEqual(len(mesh.groups["plaque_01", color]), 30)
            self.assertGreater(min(vertices[0::5]), part["outer_m"][1][0] - 0.7)
        site["appearance"] = {"sign": "none"}
        plain = generate(site)["geometry"]["near"]
        self.assertFalse(list(triangles(plain, "sign_02")))
        self.assertEqual(list(triangles(mesh, "window_02")), list(triangles(plain, "window_02")))
        del site["appearance"]
        part["occupancy"][0]["tenant"] = "konbini"
        store = generate(site)["geometry"]["near"]
        self.assertFalse(list(triangles(store, "sign_02")))

    def test_long_store_adds_displays_without_an_entrance_per_bay(self):
        for name, shop, sign in (
            ("shop_stack", "shop_01", "sign_01"),
            ("corner_store", "shop_01", "sign_01"),
            ("timber_shop", "shop_02", "sign_02"),
        ):
            site = example(name)
            last_count = 0
            for width in (12, 32, 80):
                with self.subTest(style=name, width=width):
                    site["parts"][0]["outer_m"] = [[0, 0], [width, 0], [width, 10], [0, 10]]
                    result = generate(site)
                    self.assertEqual(
                        sorted(s["kind"] for s in result["sockets"]), ["entrance", "service"]
                    )
                    for level in ("near", "mid"):
                        mesh = result["geometry"][level]
                        self.assertEqual(len(list(triangles(mesh, "door_01"))), 2)
                        self.assertEqual(len(list(triangles(mesh, "door_02"))), 2)
                        self.assertEqual(len(list(triangles(mesh, sign))), 2)
                        self.assertGreater(len(list(triangles(mesh, shop))), last_count)
                    last_count = len(list(triangles(mesh, shop)))

    def test_bay_rounding_and_moved_entrance(self):
        self.assertEqual(
            bays(8, {"bay_m": 2.4, "margin_m": 0.3}),
            [(1.5335, 2.467), (4.0005, 2.467), (6.467, 2.466)],
        )
        shop = example("b_shop")
        shop["build"]["params"]["entrance_bay"] = 2
        result = generate(shop)
        front = next(s for s in result["sockets"] if s["kind"] == "entrance")
        self.assertAlmostEqual(front["position"][0], 2.467)
        self.assertEqual(front["direction_enu"], [0, -1, 0])
        shop["build"]["params"]["entrance_bay"] = 3
        with self.assertRaisesRegex(ValueError, "entrance_bay"):
            generate(shop)

    def test_cleared_site_and_protected_walkway(self):
        shop = example("b_shop")
        shop["site"] = {"outer_m": shop["parts"][0]["outer_m"]}
        with self.assertRaisesRegex(ValueError, "appearance.awning"):
            generate(shop)
        del shop["site"]
        reserve = {
            "outer_m": [[94, 198], [106, 198], [106, 200], [94, 200]],
            "bottom_m": 4.25,
            "top_m": 10,
        }
        with self.assertRaisesRegex(ValueError, "appearance.awning"):
            generate(shop, reserves=[reserve])
        shop["appearance"]["awning"] = "auto"
        result = generate(shop, reserves=[reserve])
        self.assertTrue(any("awning" in d["reason"] for d in result["diagnostics"]))
        self.assertLessEqual(result["geometry"]["near"].bounds()[1][2], 0)

    def test_personalization_and_components(self):
        stack = example("shop_stack")
        stack["appearance"] = {
            "sign": "none",
            "balcony": "none",
            "awning": "none",
            "shop": "none",
            "details": ["ac_01", "tank_01", "vent_01"],
        }
        result = generate(stack)
        materials = {m for m, _ in result["geometry"]["near"].groups}
        self.assertIn("vent_01", materials)
        self.assertFalse(any(m.startswith(("shop_", "sign_", "plaque_")) for m in materials))
        self.assertIn("modules/tank_01/near.glb", result["dependencies"])
        self.assertIn("modules/ac_01/mid.glb", result["dependencies"])
        self.assertNotIn("modules/awning_01/near.glb", result["dependencies"])
        walkup = example("walkup")
        walkup["parts"][0]["floor_heights_m"][0] = 2.9
        with self.assertRaisesRegex(ValueError, "3 m first floor"):
            generate(walkup)


class ShellTest(unittest.TestCase):
    def test_timber_hall_entrance_has_paired_wooden_leaves(self):
        for name in ("temple_hall", "shrine_hall"):
            result = generate(example(name))
            self.assertEqual(len(result["sockets"]), 1)
            self.assertNotIn("albedo/door_01", result["dependencies"])
            for level in ("near", "mid"):
                mesh = result["geometry"][level]
                # At the center seam the two timber leaves share the platform height.
                platform = result["sockets"][0]["position"][1]
                at_sill = {
                    round(p[0], 3)
                    for tri in triangles(mesh, "WOOD")
                    for p in tri
                    if abs(p[1] - platform) < 1e-6 and -0.2 < p[2] < 0 and abs(p[0]) < 1
                }
                self.assertEqual(len(at_sill), 4)
                self.assertEqual(at_sill, {-x for x in at_sill})

    def test_courtyard_and_setback_remove_only_the_covered_roof(self):
        for name, area in (("b_courtyard", 24 * 20 - 12 * 10), ("b_setback", 24 * 20 - 14 * 11)):
            with self.subTest(name=name):
                for mesh in generate(example(name))["geometry"].values():
                    self.assertAlmostEqual(roof_area(mesh, 10.9), area)

    def test_two_courts_keep_roof_and_obstacles_open(self):
        site = example("b_courtyards")
        holes = site["parts"][0]["holes_m"]
        reserves = [{"outer_m": ring[::-1], "bottom_m": 0, "top_m": 12} for ring in holes]
        result = generate(site, reserves=reserves)
        self.assertEqual(result["obstacles"][0]["holes_m"], holes)
        for mesh in result["geometry"].values():
            self.assertAlmostEqual(roof_area(mesh, 10.9), 24 * 20 - 7 * (12 + 8))
        for x in (-17, -12, -8, -4):
            with self.subTest(edge=x), self.assertRaisesRegex(ValueError, "holes_m"):
                holes[1] = [[x, 6], [x, 14], [x + 3, 14], [x + 3, 6]]
                generate(site)

    def test_passage_has_a_downward_soffit_only_over_the_opening(self):
        for mesh in generate(example("b_passage"))["geometry"].values():
            soffit = [tri for tri in triangles(mesh) if all(y == 5 for _, y, _ in tri)]
            area = 0
            for a, b, c in soffit:
                self.assertTrue(all(6 <= p[0] <= 12 for p in (a, b, c)))
                signed = (b[2] - a[2]) * (c[0] - a[0]) - (c[2] - a[2]) * (b[0] - a[0])
                self.assertLess(signed, 0)
                area -= signed / 2
            self.assertAlmostEqual(area, 6 * 12)

    def test_passage_clearance_survives_a_grid_transform_and_street_door(self):
        site = example("b_passage")
        site["parts"][0]["faces"] = [{"id": "shop", "edge": 0, "role": "front", "clear_m": 1}]
        ring = [[6.2, -1], [11.8, -1], [11.8, 13], [6.2, 13]]
        for rotated in (False, True):
            if rotated:
                site.update(anchor_m=[-60, 45, -4], yaw_deg=90)
                ring = [[d - 60, round(45 - x, 3)] for x, d in ring]
            base = site["anchor_m"][2]
            reserve = {"outer_m": ring, "bottom_m": base, "top_m": round(base + 4.8, 3)}
            result = generate(site, reserves=[reserve])
            self.assertEqual(len(result["sockets"]), 1)
            self.assertLess(result["sockets"][0]["position"][0], 6)
            reserve["top_m"] = round(base + 5.2, 3)
            with self.assertRaisesRegex(ValueError, "lintel"):
                generate(site, reserves=[reserve])
        site["parts"][2]["base_m"] = 4.999
        with self.assertRaisesRegex(ValueError, "overlap"):
            generate(site)

    def test_concave_roof_retains_the_recess_and_sloped_edge(self):
        site = example("b_courtyard")
        part = site["parts"][0]
        part["outer_m"] = [[0, 0], [10, 0], [10, 5], [4, 5], [4, 8], [1, 8]]
        del part["holes_m"]
        for mesh in generate(site)["geometry"].values():
            self.assertAlmostEqual(roof_area(mesh, 10.9), 10 * 5 + 4 * 3 - 8 / 2)

    def test_shared_face_is_absent_from_both_parts(self):
        site = example("tile_office")
        site["parts"] = [
            {"id": "west", "outer_m": [[0, 0], [5, 0], [5, 6], [0, 6]]},
            {"id": "east", "outer_m": [[5, 0], [10, 0], [10, 6], [5, 6]]},
        ]
        for mesh in generate(site)["geometry"].values():
            self.assertFalse(any(all(v[0] == 5 for v in tri) for tri in triangles(mesh)))

    def test_hall_and_stair_clearances_are_independent(self):
        site = example("b_hall")
        result = generate(site)
        self.assertEqual(result["sockets"][0]["direction_enu"], [-1, 0, 0])
        lo, hi = result["geometry"]["near"].bounds()
        self.assertAlmostEqual(hi[0] - lo[0], 17.4)
        self.assertAlmostEqual(hi[2] - lo[2], 12.4)
        site["parts"][0]["faces"][0]["clear_m"] = 0.85
        with self.assertRaisesRegex(ValueError, "overhang"):
            generate(site)
        site["build"]["params"]["eave_m"] = 0.6
        with self.assertRaisesRegex(ValueError, "stairs"):
            generate(site)

    def test_loading_door_spacing_and_dimensions(self):
        site = example("b_loading")
        result = generate(site)
        self.assertEqual([s["position"][0] for s in result["sockets"]], [-4.5, 4.5])
        self.assertTrue(all(s["direction_enu"] == [0, 1, 0] for s in result["sockets"]))
        self.assertNotIn("albedo/shutter_01", result["dependencies"])
        site["build"]["params"]["door_m"] = [2.4, 2.4]
        self.assertIn("albedo/shutter_01", generate(site)["dependencies"])
        site["build"]["params"]["door_m"] = [2.601, 2.4]
        with self.assertRaisesRegex(ValueError, "door_m"):
            generate(site)


if __name__ == "__main__":
    unittest.main()
