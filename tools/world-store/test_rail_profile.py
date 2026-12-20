# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic checks of the rail display solution, independent of source files."""

from copy import deepcopy
import math
import unittest

import rail_profile as rail


BOX = (138.99, 34.99, 139.01, 35.01)
MX = 111320*math.cos(math.radians(35))


def coords(east, north=0):
    return [139+east/MX, 35+north/110950]


def run(i, heights, start=0, spacing=10, north=0, nodes=None):
    rows = [[*coords(start+j*spacing, north), z, j*spacing, (nodes or {}).get(j)]
            for j, z in enumerate(heights)]
    return dict(feature=i, path=rows, connector=False)


def track(i, layer=1):
    return dict(id=str(i), kind="railway", attrs=dict(layer=str(layer), railway="rail",
                operator="Sample", name="Line", gauge="1067", bridge="yes"))


def solve(runs, features=None, crossings=None, terrain=None):
    return rail.solve(deepcopy(runs), features or [track(i) for i in range(len(runs))],
                      terrain or {}, BOX, crossings or [])


def zs(segment):
    return [row[2] for row in segment["path"]]


class SolverTests(unittest.TestCase):
    def assert_gradients(self, data):
        for part in data["runs"]:
            for a, b in zip(part["path"], part["path"][1:]):
                length = math.hypot((a[0]-b[0])*MX, (a[1]-b[1])*110950)
                self.assertLessEqual(abs(a[2]-b[2]), rail.GRADE*length+1.1e-6)

    def test_interpolate_over_way_join_and_preserve_raw_anchors(self):
        left = run(0, [8, 8.2, None, None], nodes={3: "link"})
        right = run(1, [8.8, 8.6, None, None], start=60, spacing=-10, nodes={3: "link"})
        for p in right["path"]:
            p[3] = abs(p[3])
        data = solve([left, right])
        a, b = data["runs"]
        self.assertEqual(zs(a)[-1], zs(b)[-1])
        self.assertAlmostEqual(zs(a)[-1], 8.4)
        self.assertEqual(zs(a)[:2], [8, 8.2])
        self.assertEqual(data["stats"]["samples"], dict(observed=4, restored=4, estimated=0))
        self.assertEqual(zs(left), [8, 8.2, None, None])
        self.assert_gradients(data)
        self.assertEqual(solve([right, left])["runs"][::-1], [a, b])

    def test_free_end_tapers_and_long_gap_gets_review_class(self):
        data = solve([run(0, [9, 9.2]+[None]*7)])
        part, = data["runs"]
        self.assertGreater(zs(part)[2], 9.2)
        self.assertEqual(zs(part)[-1], zs(part)[-3])
        self.assertEqual(part["path"][-1][4], "estimated")
        self.assertEqual(part["path"][2][4], "restored")
        self.assert_gradients(data)
        long = solve([run(0, [10]+[None]*30+[11])])["runs"][0]
        self.assertEqual(long["path"][15][4], "estimated")

    def test_turnout_is_continuous_and_unrelated_path_keeps_own_level(self):
        runs = [run(0, [10, None, None], nodes={2: "j"}),
                run(1, [None, None, 10.6], start=20, nodes={0: "j"}),
                run(2, [None, None, 9.8], start=20, nodes={0: "j"}),
                run(3, [20, 20, 20], start=20)]
        data = solve(runs)
        a, b, c, d = data["runs"]
        self.assertEqual(zs(a)[-1], zs(b)[0])
        self.assertEqual(zs(b)[0], zs(c)[0])
        self.assertEqual(zs(d)[0], 20)
        self.assert_gradients(data)

    def test_wrong_grade_never_claimed_as_observed(self):
        runs = [run(0, [10, 30, None, 10])]
        data = solve(runs)
        self.assert_gradients(data)
        self.assertGreater(data["stats"]["adjusted"], 0)
        self.assertEqual(data["runs"][0]["path"][1][4], "estimated")
        self.assertEqual(zs(runs[0])[1], 30)

    def test_parallel_evidence_requires_matching_line_and_layer(self):
        a = run(0, [12, 12, 12])
        b = run(1, [None]*3, north=4)
        c = run(2, [None]*3, north=8)
        features = [track(0), track(1), track(2, 2)]
        data = solve([a, b, c], features)
        self.assertEqual(zs(data["runs"][1]), [12]*3)
        self.assertEqual(zs(data["runs"][2]), [rail.UNSUPPORTED_RISE_M]*3)
        self.assertEqual(data["stats"]["samples"]["estimated"], 6)

    def test_order_at_unanchored_crossing_and_conflicting_observations(self):
        x, y = coords(5)
        crossing = dict(kind="tracks", a=0, b=1, lon=x, lat=y)
        features = [track(0), track(1, 2)]
        a, b = run(0, [12]*3), run(1, [None]*3)
        for j, p in enumerate(b["path"]):
            p[:2] = coords(5, 10*j-5)
        data = solve([a, b], features, [crossing])
        check, = data["checks"]
        self.assertEqual(check["order"], "ordered")
        self.assertGreaterEqual(check["b"]["z_m"]-check["a"]["z_m"], rail.SEPARATION_M)
        self.assertEqual(check["b"]["status"], "estimated")
        self.assert_gradients(data)
        for p in b["path"]:
            p[2] = 11
        conflict = solve([a, b], features, [crossing])
        self.assertEqual(conflict["checks"][0]["order"], "review")
        self.assertEqual(zs(conflict["runs"][1]), [11]*3)
        self.assertEqual(solve([a, b], crossings=[crossing])["checks"][0]["order"], "unknown")

    def test_road_elevation_is_only_an_order_constraint(self):
        x, y = coords(10)
        p = dict(kind="elevated", a=0, b=1, lon=x, lat=y, evidence={"road_z_m": 50})
        data = solve([run(0, [None]*8)], crossings=[p])
        check, = data["checks"]
        self.assertEqual(check["order"], "ordered")
        self.assertEqual(check["a"]["status"], "estimated")
        self.assertNotIn("clearance", check)
        self.assertEqual(p["evidence"], {"road_z_m": 50})
        self.assert_gradients(data)

    def test_empty_and_unobserved_cycle(self):
        self.assertEqual(solve([])["runs"], [])
        part = run(0, [None]*4, nodes={0: "joint", 3: "joint"})
        part["path"][2][:2] = coords(10, 10)
        part["path"][3][:2] = part["path"][0][:2]
        data = solve([part], terrain={"bbox": BOX, "z_m": [4]*4, "cols": 2, "rows": 2})
        self.assertEqual(zs(data["runs"][0]), [11]*4)
        self.assert_gradients(data)


if __name__ == "__main__":
    unittest.main()
