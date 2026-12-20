"""Geometry checks for map-controlled openings on facade_v1.

SPDX-License-Identifier: GPL-3.0-only
"""

import json
import unittest

from builder import default_kit, generate
from traits import EXAMPLES


def pair():
    return (
        json.loads((EXAMPLES / "shop_front.site.json").read_bytes()),
        json.loads((EXAMPLES / "shop_front.traits.json").read_bytes()),
    )


def residential():
    record, traits = pair()
    record.update(style="balcony_slab", use="apartments")
    part = record["parts"][0]
    part["occupancy"] = []
    part["faces"][0]["clear_m"] = 1.2
    traits["context"].update(ground_use="apartments", top_use="apartments")
    traits["values"].update(
        {
            "balcony.type": "continuous",
            "balcony.depth_m": 1,
            "balcony.rail": "steel",
            "balcony.divider": "screen",
            "balcony.occupancy": 1,
            "balcony.laundry": True,
            "services.ac_position": "balcony",
            "services.ac_per_floor": 1,
            "signs.format": "none",
            "signs.roof_board": False,
            "facade.band_depth_m": 0,
            "roof.gutter": "none",
        }
    )
    return record, traits


def build(record, traits):
    return generate(record, traits=traits, world_key="japan_horizon")


def windows(mesh):
    return {key: buf for key, buf in mesh.groups.items() if key[0].startswith(("lit_", "window_"))}


class TraitFacadeTests(unittest.TestCase):
    def test_map_pair_keeps_street_clear_and_tint_changes_only_window_color(self):
        record, traits = pair()
        before = build(record, traits)
        traits["values"]["windows.tint"] = "green"
        after = build(record, traits)
        for key in ("parts", "bounds_m", "sockets", "choices", "generation_key", "projections"):
            self.assertEqual(before[key], after[key], key)
        self.assertEqual(len(before["sockets"]), 1)
        for lod in ("near", "mid", "far"):
            mesh, other = before["geometry"][lod], after["geometry"][lod]
            self.assertLessEqual(mesh.bounds()[1][2], 0)
            # Each material retains identical positions and UVs.
            self.assertEqual(sorted(mesh.groups.values()), sorted(other.groups.values()))
            if lod == "far":
                self.assertEqual(mesh.groups, other.groups)
            else:
                self.assertNotEqual(windows(mesh), windows(other))
                self.assertEqual({m for m, _ in windows(mesh)}, {"lit_02", "window_02"})

    def test_window_ratios_and_sill_use_the_bay_and_story_in_meters(self):
        record, traits = pair()
        v = traits["values"]
        v.update({"windows.width_ratio": 0.7, "windows.height_ratio": 0.5, "windows.sill_m": 0.65})
        mesh = build(record, traits)["geometry"]["mid"]
        panels = sorted(
            (
                min(buf[i : i + 30 : 5]),
                min(buf[i + 1 : i + 30 : 5]),
                max(buf[i : i + 30 : 5]),
                max(buf[i + 1 : i + 30 : 5]),
            )
            for buf in windows(mesh).values()
            for i in range(0, len(buf), 30)
        )
        self.assertEqual(len(panels), 3 * 5)
        left, bottom, right, top = panels[0]
        self.assertAlmostEqual(right - left, 3.134 * 0.7)
        self.assertAlmostEqual(bottom, 3.3 + 0.65)
        self.assertAlmostEqual(top - bottom, 3.3 * 0.5)
        record["appearance"]["window"] = "window_03"
        pinned = build(record, traits)
        self.assertEqual(pinned["trait_conflicts"]["values.windows.module"], "window_03")
        for (mat, _), buf in windows(pinned["geometry"]["mid"]).items():
            self.assertIn(mat, ("window_03", "lit_03"))
            self.assertAlmostEqual(max(buf[:30:5]) - min(buf[:30:5]), 1.4)

    def test_housing_uses_balcony_space_once_per_floor_and_honors_disabling(self):
        record, traits = residential()
        full = build(record, traits)
        self.assertEqual(full["trait_status"]["balcony.laundry"]["status"], "applied")
        self.assertIn("modules/ac_01/mid.glb", full["dependencies"])
        self.assertAlmostEqual(full["geometry"]["near"].bounds()[1][2], 1)
        traits["values"]["balcony.type"] = "none"
        off = build(record, traits)
        self.assertNotIn("modules/ac_01/mid.glb", off["dependencies"])
        self.assertEqual(full["sockets"], off["sockets"])
        self.assertLessEqual(off["geometry"]["near"].bounds()[1][2], 0)
        record["parts"][0]["faces"][0]["clear_m"] = 0
        traits["values"]["balcony.type"] = "continuous"
        blocked = build(record, traits)
        self.assertEqual(blocked["trait_status"]["balcony.type"]["status"], "omitted")
        self.assertEqual(off["geometry"]["near"].groups, blocked["geometry"]["near"].groups)

    def test_condensers_are_counted_per_floor_across_faces(self):
        record, traits = residential()
        record["parts"][0]["faces"].append(
            {"id": "side", "edge": 1, "role": "side", "clear_m": 1.2}
        )
        traits["values"]["balcony.occupancy"] = 0
        with_units = build(record, traits)
        traits["values"]["services.ac_per_floor"] = 0
        without = build(record, traits)
        extra = len(with_units["geometry"]["near"]) - len(without["geometry"]["near"])
        self.assertEqual(extra, 5 * len(default_kit().mesh("modules", "ac_01", "mid")))
        self.assertEqual(with_units["projections"], without["projections"])

    def test_raised_entrance_and_inset_balconies_preserve_the_threshold(self):
        record, traits = residential()
        part = record["parts"][0]
        part["base_m"] = 0.3
        traits["values"].update({"entry.steps": 2, "balcony.type": "inset"})
        result = build(record, traits)
        self.assertEqual(result["trait_status"]["entry.steps"]["status"], "applied")
        self.assertEqual(result["trait_status"]["balcony.type"]["status"], "applied")
        self.assertEqual(result["sockets"][0]["position"][1], 0.3)
        self.assertAlmostEqual(result["geometry"]["near"].bounds()[1][2], 0.6)
        part["faces"][0]["clear_m"] = 0
        flush = build(record, traits)
        self.assertEqual(result["sockets"], flush["sockets"])
        self.assertEqual(flush["trait_status"]["entry.steps"]["status"], "omitted")
        self.assertLessEqual(flush["geometry"]["near"].bounds()[1][2], 0)

    def test_large_lattice_simplifies_high_floors_before_exhausting_the_budget(self):
        record, traits = residential()
        record["parts"][0].update(floors=200, height_m=600.4)
        traits["values"].update(
            {
                "windows.layout": "lattice",
                "windows.mullions": 8,
                "windows.privacy": "shutters",
                "facade.joint_pitch_m": 0.05,
            }
        )
        result = build(record, traits)
        self.assertLess(len(result["geometry"]["near"]), 180000)
        self.assertTrue(any("triangle budget" in d["reason"] for d in result["diagnostics"]))
        self.assertEqual(result["parts"][0]["floors"], 200)

    def test_narrow_bay_keeps_one_required_door_and_blank_party_wall(self):
        record, traits = residential()
        part = record["parts"][0]
        part["outer_m"] = [[0, 0], [1.6, 0], [1.6, 9], [0, 9]]
        part["faces"].append({"id": "party", "edge": 1, "role": "party"})
        traits["context"]["front_m"] = 1.6
        traits["values"].update({"entry.width_m": 8, "entry.steps": 2, "entry.depth_m": 0})
        result = build(record, traits)
        self.assertEqual(result["trait_status"]["entry.steps"]["status"], "omitted")
        self.assertEqual(result["trait_status"]["entry.width_m"]["status"], "omitted")
        self.assertEqual(len(result["sockets"]), 1)
        near = result["geometry"]["near"]
        self.assertEqual(sum(len(v) for (m, _), v in near.groups.items() if m == "door_01"), 30)
        for vertices in windows(near).values():
            self.assertLess(max(vertices[::5]), 1.6)

    def test_required_balconies_win_and_alley_door_remains_optional(self):
        record, traits = residential()
        record["appearance"]["balcony"] = "balcony_01"
        record["parts"][0]["faces"].append({"id": "lane", "edge": 2, "role": "alley"})
        traits["values"].update({"balcony.type": "none", "services.service_door": True})
        result = build(record, traits)
        self.assertIn("modules/balcony_01/near.glb", result["dependencies"])
        self.assertEqual({s["kind"] for s in result["sockets"]}, {"entrance", "service"})
        traits["values"]["services.service_door"] = False
        result = build(record, traits)
        self.assertEqual([s["kind"] for s in result["sockets"]], ["entrance"])


if __name__ == "__main__":
    unittest.main()
