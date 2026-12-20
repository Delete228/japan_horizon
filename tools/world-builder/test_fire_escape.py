"""End-to-end checks for the two procedural fire escape shapes.

SPDX-License-Identifier: GPL-3.0-only
"""

import unittest

from builder import example, generate
from mesh import glb_bytes
from traits import companion

ESCAPES = ("spiral", "switchback")
KEY = "services.fire_escape"


def lot(role="rear", clearance=3, heights=(3.3, 3, 3.6)):
    site = example("walkup")
    site.pop("appearance")  # Remove the fixture's mandatory straight stair.
    part = site["parts"][0]
    part["floor_heights_m"] = list(heights)
    part["faces"] = [
        part["faces"][0],
        {"id": "back", "edge": 2, "role": role, "clear_m": clearance},
    ]
    return site


def build(site, shape, reserves=()):
    doc = companion(site)
    doc["values"][KEY] = shape
    return generate(site, traits=doc, reserves=reserves)


def towers(result):
    # The rear wall is at depth 10 m. Pipes and vents project less than half a meter.
    return [p for p in result["projections"] if max(d for _, d in p["outer_m"]) > 10.5]


class FireEscapeTests(unittest.TestCase):
    def test_complete_stair_fits_one_reservation_and_simplifies_with_distance(self):
        site = lot()
        bare = build(site, "none")
        shapes = set()
        for shape in ESCAPES:
            with self.subTest(shape=shape):
                result = build(site, shape)
                self.assertEqual(result["trait_status"][KEY]["status"], "applied")
                for key in ("parts", "sockets", "selected_id", "generation_key"):
                    self.assertEqual(result[key], bare[key])
                (tower,) = towers(result)
                self.assertEqual(tower["base_m"], 0)
                self.assertGreater(tower["height_m"], 6.3)
                xs, depths = zip(*tower["outer_m"])
                self.assertLessEqual(max(depths), 13)
                meshes = result["geometry"]
                vertex_counts = {}
                for lod in ("near", "mid"):
                    points = [
                        (x, y, -z)
                        for data in meshes[lod].groups.values()
                        for x, y, z in zip(data[::5], data[1::5], data[2::5])
                        if z < -10.5
                    ]
                    vertex_counts[lod] = len(points)
                    self.assertTrue(points)
                    xs_drawn, ys_drawn, ds_drawn = zip(*points)
                    self.assertGreaterEqual(min(xs_drawn), min(xs) - 1e-6)
                    self.assertLessEqual(max(xs_drawn), max(xs) + 1e-6)
                    self.assertGreaterEqual(min(ys_drawn), -1e-6)
                    self.assertGreater(max(ys_drawn), 6.3)
                    self.assertLessEqual(max(ys_drawn), tower["height_m"] + 1e-6)
                    self.assertLessEqual(max(ds_drawn), max(depths) + 1e-6)
                self.assertGreater(vertex_counts["near"], vertex_counts["mid"])
                self.assertEqual(meshes["far"].groups, bare["geometry"]["far"].groups)
                data = glb_bytes(meshes["near"])
                self.assertEqual(data, glb_bytes(build(site, shape)["geometry"]["near"]))
                shapes.add(data)
        self.assertEqual(len(shapes), 2)

    def test_alley_stair_leaves_the_service_door_clear(self):
        site = lot(role="alley")
        plain = build(site, "none")
        self.assertIn("service", {s["kind"] for s in plain["sockets"]})
        for shape in ESCAPES:
            with self.subTest(shape=shape):
                result = build(site, shape)
                self.assertEqual(result["sockets"], plain["sockets"])
                self.assertEqual(result["trait_status"][KEY]["status"], "applied")
                (tower,) = towers(result)
                xs = [x for x, _ in tower["outer_m"]]
                self.assertTrue(max(xs) <= -0.5 or min(xs) >= 0.5)

    def test_ineligible_sites_omit_the_whole_stair_and_keep_the_request(self):
        confined = lot()
        confined["site"] = {"outer_m": confined["parts"][0]["outer_m"]}
        # At 90 degrees the rear wall faces east. Block only the upper flight in grid space.
        rotated = lot()
        rotated.update(anchor_m=[10, 45, 3], yaw_deg=90)
        reserve = {
            "outer_m": [[20.02, 38], [24, 38], [24, 52], [20.02, 52]],
            "bottom_m": 8.5,
            "top_m": 11,
        }
        for shape in ESCAPES:
            self.assertTrue(towers(build(rotated, shape)))
            for site, reserves in (
                (lot(clearance=0), []),
                (lot("party", 0), []),
                (lot(heights=(3,)), []),
                (confined, []),
                (rotated, [reserve]),
            ):
                with self.subTest(shape=shape, site=site):
                    result = build(site, shape, reserves)
                    status = result["trait_status"][KEY]
                    self.assertEqual(status["status"], "omitted")
                    self.assertTrue(status["reason"])
                    self.assertEqual(result["traits"]["values"][KEY], shape)
                    self.assertFalse(towers(result))

    def test_clearance_limit_and_tall_stair_simplification(self):
        for shape, depth in (("spiral", 2.4), ("switchback", 2.1)):
            with self.subTest(shape=shape):
                tight = build(lot(clearance=depth - 0.001), shape)
                self.assertEqual(tight["trait_status"][KEY]["status"], "omitted")
                self.assertFalse(towers(tight))
                site = lot(clearance=depth, heights=[3] * 25)
                result = build(site, shape)
                self.assertEqual(result["trait_status"][KEY]["status"], "applied")
                self.assertTrue(any(d["path"] == "traits." + KEY for d in result["diagnostics"]))
                (tower,) = towers(result)
                self.assertGreater(tower["height_m"], 72)
                self.assertLess(len(result["geometry"]["near"]), 180000)

    def test_explicit_straight_module_prevents_a_second_stair(self):
        site = example("walkup")
        site["parts"][0]["faces"][2]["clear_m"] = 3
        plain = build(site, "none")
        for shape in ESCAPES:
            with self.subTest(shape=shape):
                result = build(site, shape)
                self.assertIn("modules/stair_01/near.glb", result["dependencies"])
                self.assertEqual(result["trait_status"][KEY]["status"], "omitted")
                self.assertEqual(result["projections"], plain["projections"])
