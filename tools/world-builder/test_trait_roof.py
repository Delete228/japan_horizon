"""Checked utility mounts, pitched finishes and structural specialist limits.

SPDX-License-Identifier: GPL-3.0-only
"""

import json
import unittest

from builder import example, generate
from records import planar
from traits import EXAMPLES, companion


class RoofTests(unittest.TestCase):
    def test_map_example_equipment_respects_site_and_overhead_reservations(self):
        site = json.loads((EXAMPLES / "shop_front.site.json").read_bytes())
        traits = json.loads((EXAMPLES / "shop_front.traits.json").read_bytes())
        part = site["parts"][0]
        site["site"] = {"outer_m": part["outer_m"]}
        decorated = generate(site, traits=traits)
        self.assertEqual(decorated["parts"], generate(site)["parts"])
        for key in (
            "roof.fence",
            "roof.plant_room",
            "services.ac_position",
            "services.vent_count",
        ):
            self.assertEqual(decorated["trait_status"][key]["status"], "applied", key)
        self.assertGreater(len(decorated["projections"]), 0)
        for i, box in enumerate(decorated["projections"]):
            self.assertTrue(planar(box, part, inside=True))
            for prior in decorated["projections"][:i]:
                self.assertFalse(planar(box, prior))
        reserve = {
            "outer_m": [[12, 6], [22, 6], [22, 19], [12, 19]],
            "bottom_m": 23.2,
            "top_m": 30,
        }
        limited = generate(site, traits=traits, reserves=[reserve])
        self.assertEqual(limited["trait_status"]["roof.plant_room"]["status"], "omitted")
        self.assertEqual(limited["sockets"], decorated["sockets"])
        for lod, mesh in limited["geometry"].items():
            self.assertLessEqual(mesh.bounds()[1][1], 20.2 + 1e-6, lod)
            self.assertIn(("ROOF", traits["values"]["roof.color"]), mesh.groups)

    def test_plant_does_not_cover_courtyard_or_intersect_setback(self):
        for name in ("b_courtyard", "b_setback"):
            with self.subTest(name=name):
                site = example(name)
                traits = companion(site, "harbor")
                result = generate(site, traits=traits)
                main = result["parts"][0]
                mounts = [
                    p for p in result["projections"] if abs(p["base_m"] - main["height_m"]) < 1e-6
                ]
                self.assertTrue(mounts)
                for box in mounts:
                    self.assertTrue(planar(box, main, inside=True))
                    for upper in result["parts"][1:]:
                        self.assertFalse(planar(box, upper))

    def test_rear_ac_count_and_party_wall(self):
        site = example("shop_stack")
        traits = companion(site)
        v = traits["values"]
        v.update(
            {
                "services.ac_position": "rear",
                "services.ac_per_floor": 2,
                "services.cable_density": 0,
                "roof.equipment_density": 0,
            }
        )
        result = generate(site, traits=traits)
        floors = result["parts"][0]["floors"]
        ac = [
            p
            for p in result["projections"]
            if abs(p["height_m"] - 0.6) < 1e-6 and max(d for _, d in p["outer_m"]) > 10
        ]
        self.assertEqual(len(ac), floors * 2)
        site["parts"][0]["faces"][2].update(role="party", clear_m=0)
        blocked = generate(site, traits=traits)
        self.assertEqual(blocked["trait_status"]["services.ac_position"]["status"], "omitted")
        self.assertNotIn("modules/ac_01/mid.glb", blocked["dependencies"])
        self.assertGreaterEqual(blocked["geometry"]["near"].bounds()[0][2], -10)

    def test_a_tall_rear_wall_cannot_exhaust_the_mesh_budget_with_ac_units(self):
        site = example("residential_tower")
        part = site["parts"][0]
        part.update(floors=200, faces=[part["faces"][2]])
        site["build"]["params"] = {"bay_m": 5}
        traits = companion(site)
        traits["values"].update({"services.ac_per_floor": 20, "services.ac_position": "rear"})
        result = generate(site, traits=traits)
        self.assertIn("modules/ac_01/mid.glb", result["dependencies"])
        self.assertIn("traits.services.ac_per_floor", {d["path"] for d in result["diagnostics"]})

    def test_explicit_stairs_and_tank_win(self):
        site = example("walkup")
        site["appearance"]["details"].append("tank_01")
        traits = companion(site)
        traits["values"].update({"services.tank": "cylinder", "services.fire_escape": "straight"})
        result = generate(site, traits=traits)
        for module in ("stair_01", "tank_01"):
            self.assertIn(f"modules/{module}/near.glb", result["dependencies"])
        for key in ("services.tank", "services.fire_escape"):
            self.assertEqual(result["trait_status"][key]["status"], "omitted")
            self.assertIn("site", result["trait_status"][key]["reason"])

    def test_hall_keeps_surveyed_eaves_peak_and_entry(self):
        site = example("b_hall")
        baseline = generate(site)
        traits = companion(site, "asakusa")
        traits["values"].update(
            {"roof.eave_m": 4, "roof.ridge": "ornate", "lighting.entry": "pendant"}
        )
        result = generate(site, traits=traits)
        self.assertEqual(result["bounds_m"], baseline["bounds_m"])
        self.assertEqual(result["sockets"], baseline["sockets"])
        self.assertEqual(result["trait_status"]["roof.eave_m"]["status"], "omitted")
        self.assertEqual(result["trait_status"]["lighting.entry"]["status"], "applied")
        self.assertIn(("ceramic", "#EABB63"), result["geometry"]["near"].groups)

    def test_solar_banks_stay_inside_each_supplied_roof_shape(self):
        for name in ("farm_shed", "factory", "warehouse", "tile_house"):
            with self.subTest(name=name):
                site = example(name)
                traits = companion(site, "harbor")
                result = generate(site, traits=traits)
                traits["values"]["roof.solar_ratio"] = 0
                bare = generate(site, traits=traits)
                self.assertEqual(result["sockets"], bare["sockets"])
                self.assertEqual(result["bounds_m"], bare["bounds_m"])
                self.assertEqual(result["parts"], bare["parts"])
                self.assertEqual(result["trait_status"]["roof.solar_ratio"]["status"], "applied")
                for lod in ("near", "mid"):
                    self.assertIn(("GLASS", "#294361"), result["geometry"][lod].groups)
                    self.assertNotIn(("GLASS", "#294361"), bare["geometry"][lod].groups)
