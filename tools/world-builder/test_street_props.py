"""Geometry, seed isolation and placement contracts for the street studies."""

import math
import unittest

from mesh import cross
from street_props import prop

KINDS = (
    "tree",
    "ginkgo",
    "pot",
    "hedge",
    "sedan",
    "kei",
    "taxi",
    "truck",
    "streetlight",
    "pole",
    "signal",
    "vending",
    "bike",
    "person",
    "bench",
)


class StreetPropsTests(unittest.TestCase):
    def test_meshes_are_grounded_finite_and_non_degenerate(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                mesh = prop(kind)
                low, high = mesh.bounds()
                self.assertAlmostEqual(low[1], 0)
                self.assertGreater(high[1], 0)
                for (material, _), values in mesh.groups.items():
                    self.assertIn(material, ("SOLID", "METAL", "glow"))
                    self.assertTrue(all(map(math.isfinite, values)))
                    for i in range(0, len(values), 15):
                        ab = [values[j + 5] - values[j] for j in range(i, i + 3)]
                        ac = [values[j + 10] - values[j] for j in range(i, i + 3)]
                        self.assertGreater(math.hypot(*cross(ab, ac)), 1e-8)

    def test_variation_is_local_and_repeatable(self):
        for kind in ("tree", "ginkgo", "pot", "hedge", "person", "vending", "sedan"):
            with self.subTest(kind=kind):
                initial = prop(kind, 0).groups
                self.assertTrue(any(initial != prop(kind, seed).groups for seed in range(1, 5)))
                self.assertEqual(initial, prop(kind, 0).groups)

    def test_cars_face_positive_z_and_fit_parking_bays(self):
        for kind in ("kei", "sedan", "taxi", "truck"):
            with self.subTest(kind=kind):
                mesh = prop(kind)
                low, high = mesh.bounds()
                self.assertLess(high[0] - low[0], 2.2)
                self.assertLess(high[2] - low[2], 5.6 if kind == "truck" else 5.0)
                self.assertGreater(min(mesh.groups["glow", "#FFECB6"][2::5]), 1.6)
                self.assertLess(max(mesh.groups["glow", "#D83429"][2::5]), -1.6)

    def test_signal_has_one_active_lamp(self):
        for seed, light in ((0, "#13F4AF"), (1, "#F62A21"), (2, "#13F4AF")):
            lamps = [color for material, color in prop("signal", seed).groups if material == "glow"]
            self.assertEqual(lamps, [light])

    def test_unknown_prop_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "Unknown street prop"):
            prop("unknown")


if __name__ == "__main__":
    unittest.main()
