"""Commercial fixtures share the ledges and clearances of the generated building."""

import unittest

from builder import example, generate


def shop(profile="akihabara"):
    r = example("shop_stack")
    r["use"] = "retail"
    r["parts"][0]["occupancy"] = []
    r["appearance"] = {"streetscape": {"profile": profile, "signs": 100, "lights": 0, "neon": 100}}
    return r


def ads(result, lod="near"):
    return {
        name: vertices
        for (name, _), vertices in result["geometry"][lod].groups.items()
        if name.startswith("ad_")
    }


class FrontageTest(unittest.TestCase):
    def test_three_mounts_and_independent_neon_control(self):
        record = shop()
        result = generate(record)
        panels = ads(result)
        self.assertTrue(any(name.startswith("ad_p") for name in panels))
        blades = [v for name, v in panels.items() if name.startswith("ad_v")]
        self.assertTrue(blades)
        for v in blades:
            self.assertEqual(len(v) % 60, 0)  # Two quads face opposite directions.
            self.assertGreater(max(v[2::5]), 1.0)
            self.assertLessEqual(max(v[2::5]), 1.40)
        height = result["parts"][0]["height_m"]
        roof = [v for name, v in panels.items() if name.startswith("ad_h") and max(v[1::5]) > height]
        self.assertTrue(roof)
        self.assertEqual(panels, ads(result, "mid"))
        self.assertFalse(ads(result, "far"))
        self.assertIn("albedo/glow", result["dependencies"])
        record["appearance"]["streetscape"]["neon"] = 0
        daylight = generate(record)
        self.assertEqual(ads(daylight), panels)
        self.assertEqual(result["projections"], daylight["projections"])
        self.assertNotIn("albedo/glow", daylight["dependencies"])

    def test_site_boundary_and_overhead_clearance(self):
        record = shop()
        part = record["parts"][0]
        part["faces"] = part["faces"][:1]
        reserve = {
            "outer_m": [[-7, -3], [7, -3], [7, -0.4], [-7, -0.4]],
            "bottom_m": 0,
            "top_m": 50,
        }
        limited = generate(record, reserves=[reserve])
        self.assertTrue(ads(limited))
        self.assertFalse(any(k.startswith("ad_v") for k in ads(limited)))
        for mesh in limited["geometry"].values():
            self.assertLessEqual(mesh.bounds()[1][2], 0.4)
        record["site"] = {"outer_m": part["outer_m"]}
        self.assertFalse(ads(generate(record)))

    def test_do_not_invent_tenants(self):
        for use in ("apartments", "office", "unknown", "mixed"):
            record = shop("kabukicho")
            record["use"] = use
            with self.subTest(use=use):
                self.assertFalse(ads(generate(record)))
        record = shop()
        record["appearance"]["sign"] = "none"
        self.assertFalse(ads(generate(record)))
        del record["appearance"]["sign"]
        record["appearance"]["streetscape"]["signs"] = 0
        self.assertFalse(ads(generate(record)))

    def test_repeated_tenant_has_one_strip_along_the_front(self):
        record = shop("nakano")
        part = record["parts"][0]
        part["occupancy"] = [
            {"tenant": "market", "use": "retail", "from": 1, "to": 6, "accent": "#7F44BC"}
        ]
        result = generate(record)
        self.assertEqual(sum(len(v) for v in ads(result).values()), 30)
        self.assertIn(("SOLID", "#7F44BC"), result["geometry"]["near"].groups)

    def test_ginza_block_glass_uses_interior_lights(self):
        record = shop("ginza")
        settings = record["appearance"]["streetscape"]
        settings["neon"] = 0
        unlit = generate(record)
        settings["lights"] = 100
        lit = generate(record)
        self.assertEqual(ads(unlit), ads(lit))
        self.assertEqual(unlit["projections"], lit["projections"])
        self.assertNotIn("albedo/glow", unlit["dependencies"])
        self.assertIn("albedo/glow", lit["dependencies"])
        self.assertTrue(any(name in ("ad_p07", "ad_p08") for name in ads(lit)))

    def test_konbini_wraps_the_corner_without_repeating_the_door(self):
        record = example("corner_store")
        record["appearance"] = {"streetscape": {"profile": "chiba", "signs": 100}}
        result = generate(record)
        self.assertEqual(sum(s["kind"] == "entrance" for s in result["sockets"]), 1)
        self.assertEqual(set(ads(result)), {"ad_h06"})
        stripe = result["geometry"]["near"].groups["SOLID", "#FF9F36"]
        self.assertGreater(max(stripe[2::5]), 0.20)
        self.assertGreater(max(stripe[0::5]), record["parts"][0]["outer_m"][1][0] + 0.20)

    def test_narrow_bar_has_two_small_hatches_around_one_door(self):
        record = example("timber_shop")
        record["parts"][0]["outer_m"] = [[-2, 0], [2, 0], [2, 6], [-2, 6]]
        record["appearance"] = {"streetscape": {"profile": "omoide", "lights": 100, "signs": 100}}
        result = generate(record)
        self.assertEqual(sum(s["kind"] == "entrance" for s in result["sockets"]), 1)
        hatches = result["geometry"]["near"].groups["glow", "#DA8D43"]
        self.assertEqual(len(hatches), 60)
        self.assertGreater(min(abs(x) for x in hatches[0::5]), 1)

    def test_market_stall_leaves_the_moved_doorway_open(self):
        record = example("timber_shop")
        record["build"]["params"]["entrance_bay"] = 0
        record["appearance"]["streetscape"] = {"profile": "omoide", "lights": 100, "signs": 100}
        result = generate(record)
        doors = [s for s in result["sockets"] if s["kind"] == "entrance"]
        self.assertEqual(len(doors), 1)
        self.assertTrue(any(k.startswith("ad_v") for k in ads(result)))
        self.assertIn(("glow", "#DA8D43"), result["geometry"]["near"].groups)
        x, y, _ = doors[0]["position"]
        for projection in result["projections"]:
            xs, depths = zip(*projection["outer_m"])
            if projection["base_m"] < y + 2.10 and min(depths) < 0:
                self.assertTrue(max(xs) <= x - 0.5 or min(xs) >= x + 0.5)


if __name__ == "__main__":
    unittest.main()
