"""The arch must be open in every mesh, in the reserve test and in exported obstacles.

SPDX-License-Identifier: GPL-3.0-only
"""

import math
import unittest

from batch import Batch, package, volume_list
from builder import example, generate, intersects
from mesh import cross
from test_geometry import triangles
from traits import companion


def passage(left, right, top):
    return {
        "outer_m": [[left, -1], [right, -1], [right, 13], [left, 13]],
        "bottom_m": 0,
        "top_m": top,
    }


class PassageTest(unittest.TestCase):
    def test_collision_and_every_mesh_follow_the_same_sixteen_chords(self):
        result = generate(example("b_arch_passage"))
        self.assertEqual(result["builder_version"], "jh-buildings-4")
        wedges = result["obstacles"][3:]
        self.assertEqual(len(wedges), 16)
        expected = [
            (
                round(9 - 3 * math.cos(i * math.pi / 16), 3),
                round(2 + 3 * math.sin(i * math.pi / 16), 3),
            )
            for i in range(17)
        ]
        for i, part in enumerate(wedges):
            a, b = expected[i : i + 2]
            self.assertEqual(part["floor_m"], [a[1], b[1]])
            self.assertEqual([v[0] for v in part["outer_m"]], [a[0], b[0], b[0], a[0]])
            self.assertAlmostEqual(part["height_m"] + part["base_m"], 5)

        for mesh in result["geometry"].values():
            soffit = []
            for tri in triangles(mesh):
                a, b, c = tri
                normal = cross([y - x for x, y in zip(a, b)], [y - x for x, y in zip(a, c)])
                self.assertGreater(math.hypot(*normal), 1e-9)
                self.assertFalse(all(y == 5 for _, y, _ in tri))
                for x in (6, 12):
                    if all(p[0] == x for p in tri):
                        self.assertLessEqual(max(p[1] for p in tri), 2)
                if normal[1] < 0:
                    soffit.append(tri)
            self.assertEqual(len(soffit), 32)
            self.assertEqual(
                {tuple(p) for tri in soffit for p in tri},
                {(x, y, z) for x, y in expected for z in (0, -12)},
            )

    def test_clearance_uses_the_sloping_underside_in_both_directions(self):
        site = example("b_arch_passage")
        obstacles = list(volume_list(generate(site)))
        for x, y, top, clear in (
            (6, 12, 2, True),
            (6, 12, 2.001, False),
            (8.5, 9.5, 4.8, True),
            (8.5, 9.5, 5.001, False),
            (8.5, 9.5, 4.950, True),
            (8.5, 9.5, 4.951, False),
            (6.029, 6.1, 2.292, True),
            (6.029, 6.1, 2.293, False),
        ):
            with self.subTest(left=x, top=top):
                room = passage(x, y, top)
                self.assertEqual(any(intersects(room, v) for v in obstacles), not clear)
                self.assertEqual(any(intersects(v, room) for v in obstacles), not clear)
                if clear:
                    generate(site, reserves=[room])
                else:
                    with self.assertRaisesRegex(ValueError, "protected volume"):
                        generate(site, reserves=[room])

    def test_batch_checks_both_neighbors_in_a_rotated_grid(self):
        site = example("b_arch_passage")
        site.update(anchor_m=[-60, 45, -4], yaw_deg=90)
        kiosk = dict(site, id="kiosk", build={"mode": "generator", "id": "facade_v1"})
        kiosk["parts"] = [
            {
                "id": "main",
                "outer_m": [[8.5, 1], [9.5, 1], [9.5, 11], [8.5, 11]],
                "height_m": 4.95,
                "floors": 1,
                "rise_m": 0,
            }
        ]
        batch = Batch()
        first = batch.run([site, kiosk])
        second = Batch().run([kiosk, site], workers=2)
        for key in first:
            self.assertEqual(package(first[key]), package(second[key]))
        kiosk["parts"][0]["height_m"] = 4.951
        with self.assertRaisesRegex(ValueError, "protected volume"):
            batch.run([kiosk, site])
        kiosk["parts"][0]["height_m"] = 4.95
        self.assertEqual(package(batch.run([site, kiosk])["kiosk"]), package(first["kiosk"]))

    def test_controls_leave_the_physical_passage_clear(self):
        site = example("b_arch_passage")
        site["parts"][0]["faces"] = [
            {"id": "street", "edge": 0, "role": "front", "clear_m": 1.4},
            {"id": "inner", "edge": 1, "role": "rear", "clear_m": 3},
        ]
        site["parts"][0]["height_m"] = 5.5
        site["parts"][1]["height_m"] = 5.5
        site["parts"][2]["base_m"] = 5.5
        site["build"]["params"]["spring_m"] = 2.5
        traits = companion(site, "akihabara")
        edited = generate(site, traits=traits, reserves=[passage(6, 12, 2.5)])
        self.assertEqual(edited["traits"], traits)
        self.assertEqual(edited["sockets"][0]["id"], generate(site)["sockets"][0]["id"])
        self.assertEqual(len(edited["obstacles"]), 19)
        self.assertEqual(edited["obstacles"][3]["base_m"], 2.5)
        site["appearance"] = {"streetscape": {"profile": "akihabara"}}
        generate(site)
        site["parts"][0]["faces"][0]["edge"] = 1
        site["parts"][0]["faces"].pop()
        site["build"]["params"]["spring_m"] = 2
        site["parts"][0]["height_m"] = site["parts"][1]["height_m"] = 5
        site["parts"][2]["base_m"] = 5
        with self.assertRaisesRegex(ValueError, "door"):
            generate(site)

    def test_closed_parameters_and_layout(self):
        for params in ({}, {"spring_m": 0}, {"spring_m": 2.1}, {"spring_m": 2, "bay_m": 2}):
            site = example("b_arch_passage")
            site["build"]["params"] = params
            with self.subTest(params=params), self.assertRaisesRegex(ValueError, "build.params"):
                generate(site)
        for index, changes in (
            (0, {"id": "side"}),
            (1, {"base_m": -1}),
            (0, {"height_m": 4}),
            (2, {"rise_m": 0.1}),
            (1, {"roof": "gable"}),
            (2, {"holes_m": [[[2, 1], [2, 3], [4, 3], [4, 1]]]}),
            (1, {"outer_m": [[11.999, 0], [18, 0], [18, 12], [11.999, 12]]}),
            (2, {"outer_m": [[0, 0], [18, 0], [18, 10], [0, 10]]}),
            (0, {"outer_m": [[0, 0], [6, 1], [5, 7], [-1, 6]]}),
        ):
            site = example("b_arch_passage")
            site["parts"][index].update(changes)
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "parts"):
                generate(site)
