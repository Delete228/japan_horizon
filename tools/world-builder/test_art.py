"""Building artwork contracts. SPDX-License-Identifier: GPL-3.0-only"""

import unittest
from math import hypot
from pathlib import Path
from tempfile import TemporaryDirectory

from builder import example, generate
from kit import Kit, validate_png
from make_art import FITTINGS, LANDMARKS, PANELS, REPEATS, SHAPES, write_kit
from mesh import cross


class BuildingArtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit = Kit()

    def test_repeats_and_panel_aspect_ratios(self):
        self.assertEqual(len(REPEATS), 8)
        self.assertEqual(len(PANELS), 14)
        for name in REPEATS:
            validate_png(self.kit.materials[name], (256, 256))
        for name, (w, h) in PANELS.items():
            with self.subTest(name=name):
                size = (round(256 * w / max(w, h)), round(256 * h / max(w, h)))
                validate_png(self.kit.materials[name], size)
                self.assertEqual(self.kit.modules[name]["size_m"], [w, h, 0])
                self.assertEqual(self.kit.modules[name]["materials"], [name])

    def test_street_art_is_reproducible_and_matches_the_catalog(self):
        from make_art import street_paint

        with TemporaryDirectory() as tmp:
            seen = set()
            for name, canvas in street_paint():
                with self.subTest(name=name):
                    self.assertNotIn(name, seen)
                    seen.add(name)
                    path = Path(tmp) / (name + ".png")
                    canvas.write(path)
                    dimensions = {"v": (64, 256), "h": (256, 64), "p": (192, 256)}
                    expected = dimensions[name[3]] if name.startswith("ad_") else None
                    validate_png(path, expected)
                    validate_png(self.kit.materials[name], expected)
            self.assertEqual(set(self.kit.catalog["materials"]), set(REPEATS) | set(PANELS) | seen)

    def test_fitting_bounds_and_allowed_shape_axes(self):
        self.assertEqual(len(FITTINGS), 7)
        self.assertEqual(len(SHAPES), 6)
        for name, (w, h, d) in FITTINGS.items():
            with self.subTest(name=name):
                near, mid = (self.kit.mesh("modules", name, lod) for lod in ("near", "mid"))
                self.assertLess(len(mid), len(near))
                for mesh in (near, mid):
                    self.check_triangles(mesh)
                    for bound, target in zip(mesh.bounds(), [[-w / 2, 0, 0], [w / 2, h, d]]):
                        for a, b in zip(bound, target):
                            self.assertAlmostEqual(a, b, delta=0.001)
        for name, (size, axes, _) in SHAPES.items():
            self.assertEqual(self.kit.modules[name]["size_m"], list(size))
            self.assertEqual(self.kit.shapes[name]["resize"], list(axes))

    def test_scene_modules_use_the_declared_base_and_size(self):
        from make_art import STREET_MODULES

        self.assertEqual(len(STREET_MODULES), 9)
        for name, (w, h, d) in STREET_MODULES.items():
            with self.subTest(module=name):
                spec = self.kit.modules[name]
                self.assertEqual(spec["mount"], "base")
                self.assertEqual(spec["size_m"], [w, h, d])
                for lod in ("near", "mid"):
                    mesh = self.kit.mesh("modules", name, lod)
                    self.check_triangles(mesh)
                    low, high = mesh.bounds()
                    self.assertAlmostEqual(low[1], 0, delta=0.001)
                    self.assertAlmostEqual(high[1], h, delta=0.001)

    def check_triangles(self, mesh):
        for group in mesh.groups.values():
            for i in range(0, len(group), 15):
                ab = [group[i + 5 + j] - group[i + j] for j in range(3)]
                ac = [group[i + 10 + j] - group[i + j] for j in range(3)]
                self.assertGreater(hypot(*cross(ab, ac)), 1e-9)

    def test_skyline_and_entrance_anchors(self):
        heights = dict(
            tokyo_skytree=634,
            tokyo_tower=333,
            kaminarimon=11.7,
            tokyo_station_marunouchi=35,
            harbor_observatory=180,
        )
        self.assertEqual(set(LANDMARKS), set(heights))
        for name, height in heights.items():
            with self.subTest(name=name):
                result = generate(example(name, self.kit), self.kit)
                self.assertEqual(result["selected_id"], name)
                self.assertEqual(result["mode"], "landmark")
                self.assertTrue(result["sockets"])
                previous = float("inf")
                for level in ("near", "mid", "far"):
                    mesh = result["geometry"][level]
                    self.assertLess(len(mesh), previous)
                    previous = len(mesh)
                    self.check_triangles(mesh)
                    low, high = mesh.bounds()
                    self.assertAlmostEqual(low[1], 0, delta=0.001)
                    self.assertAlmostEqual(high[1], height, delta=0.001)

    def test_gate_keeps_the_center_passage_open(self):
        result = generate(example("kaminarimon", self.kit), self.kit)
        self.assertEqual(len(result["obstacles"]), 2)
        for obstacle in result["obstacles"]:
            edges = [p[0] for p in obstacle["outer_m"]]
            self.assertTrue(max(edges) <= -2 or min(edges) >= 2)
        for mesh in result["geometry"].values():
            for group in mesh.groups.values():
                for i in range(0, len(group), 15):
                    if min(group[i + 1 : i + 15 : 5]) < 2.5:
                        xs = group[i : i + 15 : 5]
                        self.assertTrue(max(xs) <= -2 or min(xs) >= 2)

    def test_originals_rebuild_in_a_clean_directory(self):
        # Compare fresh exports so artists may replace individual files in the active kit.
        with TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a", Path(tmp) / "b"
            write_kit(a)
            write_kit(b)
            files = [p.relative_to(a) for p in a.rglob("*") if p.is_file()]
            self.assertEqual(len(files), 67 + 36 + 6 + 32 + 5 * 4)
            for file in files:
                self.assertTrue((a / file).read_bytes() == (b / file).read_bytes(), file)


if __name__ == "__main__":
    unittest.main()
