"""Regression checks for deterministic facade, hall and loading-bay details."""

import unittest

from builder import example, generate


def site(name, profile, **controls):
    r = example(name)
    r.setdefault("appearance", {})["streetscape"] = {"profile": profile, **controls}
    return r


def windows(result, lod="near"):
    return {
        k: v for k, v in result["geometry"][lod].groups.items() if k[0].startswith(("window_", "lit_"))
    }


def materials(result, lod="near"):
    return {m for m, _ in result["geometry"][lod].groups}


class FacadeTest(unittest.TestCase):
    def test_same_apartments_at_mid_and_near_independent_of_balcony_contents(self):
        record = site("balcony_slab", "danchi", windows=100, lights=50, balconies=0)
        record["appearance"]["balcony"] = "auto"
        empty = generate(record)
        self.assertGreater(len(windows(empty)), 8)
        self.assertEqual(windows(empty).keys(), windows(empty, "mid").keys())
        self.assertEqual(windows(empty, "far"), {})
        record["appearance"]["streetscape"]["balconies"] = 100
        full = generate(record)
        self.assertEqual(empty["sockets"], full["sockets"])
        self.assertEqual(empty["projections"], full["projections"])
        self.assertEqual(windows(empty), windows(full))
        self.assertGreater(len(full["geometry"]["near"]), len(empty["geometry"]["near"]))
        self.assertEqual(full["geometry"]["near"].groups, generate(record)["geometry"]["near"].groups)
        record["generation_key"] = "18"
        self.assertNotEqual(windows(full), windows(generate(record)))

    def test_automatic_balconies_retain_their_character_across_floors(self):
        record = site("gallery_block", "danchi")
        fixed = generate(record)
        self.assertIn("modules/balcony_02/near.glb", fixed["dependencies"])
        record["appearance"]["balcony"] = "auto"
        slab = generate(record)
        self.assertIn(slab["choices"]["guard"], {"rail", "slatted", "tile"})
        record["appearance"]["streetscape"]["profile"] = "toyosu"
        tower = generate(record)
        self.assertIn(tower["choices"]["guard"], {"glass", "frosted"})
        self.assertEqual(slab["sockets"], tower["sockets"])
        self.assertLessEqual(tower["geometry"]["near"].bounds()[1][2], 0.90)
        record["appearance"]["balcony"] = "none"
        self.assertNotIn("guard", generate(record)["choices"])

    def test_window_lighting_extremes_respect_pinned_modules(self):
        record = site("hotel_grid", "makuhari", windows=100, lights=0)
        record["appearance"]["window"] = "window_01"
        off = generate(record)
        self.assertEqual({m for m, _ in windows(off)}, {"window_01"})
        record["appearance"]["streetscape"]["lights"] = 100
        on = generate(record)
        self.assertEqual({m for m, _ in windows(on)}, {"lit_01"})
        self.assertIn("modules/window_01/module.toml", on["dependencies"])
        self.assertEqual(off["projections"], on["projections"])
        self.assertEqual(off["sockets"], on["sockets"])

    def test_office_glazing_and_entry_survive_a_relight(self):
        record = site("glass_office", "marunouchi", lights=0)
        off = generate(record)
        self.assertNotIn("glow", materials(off))
        self.assertIn("mullions", off["choices"])
        record["appearance"]["streetscape"]["lights"] = 100
        on = generate(record)
        self.assertIn("glow", materials(on, "mid"))
        self.assertEqual(off["sockets"], on["sockets"])
        self.assertEqual(off["geometry"]["far"].groups, on["geometry"]["far"].groups)
        record["appearance"]["window"] = "window_03"
        pinned = generate(record)
        self.assertNotIn("mullions", pinned["choices"])
        self.assertIn("lit_03", materials(pinned))

    def test_no_surface_projections_on_a_boundary(self):
        for name in ("tile_house", "compact_house", "residential_tower", "warehouse"):
            with self.subTest(style=name):
                record = site(name, "yanaka", balconies=100)
                record["site"] = {"outer_m": record["parts"][0]["outer_m"]}
                result = generate(record)
                self.assertEqual(result["projections"], [])
                for mesh in result["geometry"].values():
                    self.assertLessEqual(mesh.bounds()[1][2], 0)


class SpecialistTest(unittest.TestCase):
    def test_paired_lamps_can_be_omitted_under_a_protected_eave(self):
        record = site("temple_hall", "asakusa", lights=100)
        result = generate(record)
        self.assertIn("glow", materials(result))
        self.assertIn("lit_04", materials(result))
        protected = {"outer_m": [[-7, -2], [7, -2], [7, -0.1], [-7, -0.1]], "bottom_m": 2, "top_m": 4.1}
        limited = generate(record, reserves=[protected])
        self.assertNotIn("glow", materials(limited))
        self.assertIn("lit_04", materials(limited))
        self.assertEqual(result["sockets"], limited["sockets"])
        self.assertEqual(result["bounds_m"], limited["bounds_m"])

    def test_loading_door_fittings_keep_the_original_door_and_readable_silhouette(self):
        original = generate(example("warehouse"))
        detailed = generate(site("warehouse", "harbor", lights=100))
        self.assertIn("glow", materials(detailed))
        self.assertGreater(len(detailed["projections"]), len(original["projections"]))
        self.assertEqual(original["sockets"], detailed["sockets"])
        self.assertEqual(original["geometry"]["far"].groups, detailed["geometry"]["far"].groups)
        self.assertAlmostEqual(detailed["geometry"]["near"].bounds()[1][2], 0.25)


if __name__ == "__main__":
    unittest.main()
