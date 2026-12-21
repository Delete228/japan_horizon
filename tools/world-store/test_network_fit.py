# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic alignment fits. No live survey data or model access."""

from copy import deepcopy
import math
import unittest

import network_fit as fit


def node(name, east, north, network="road"):
    return dict(id=name, x=east, y=north, network=network)


def edge(name, a, b, via=(), **values):
    path = [[a["x"], a["y"]], *via, [b["x"], b["y"]]]
    record = dict(id=name, a=a["id"], b=b["id"], network=a["network"], path=path,
                  observed=[None]*len(path), width_m=6., layer=0, structure="ground")
    record.update(values)
    return record


def void(x, y):
    return None


class AlignmentTests(unittest.TestCase):
    def test_horizontal_distance_preserves_survey_and_edit_stations(self):
        a, b = node("a", 0, 0), node("b", 0, 50)
        road = edge("road", a, b, [[0, 10]], observed=[3., 4., None],
                    sections=[[11.25, 9., -.02], [40., 6., .01]], anchors=[[40., 5.]])
        original = deepcopy(road)
        fit.fit([a, b], [road], lambda x, y: 5.)
        ds, points, basis = road["s_m"], road["samples"], road["basis"]
        self.assertEqual(ds[-1], 50.)
        self.assertTrue(all(l < r for l, r in zip(ds, ds[1:])))
        for s, h, source in ((0., 3., "observed"), (10., 4., "observed"), (40., 5., "authored")):
            i = ds.index(s)
            self.assertEqual(points[i][:3], [0., s, h])
            self.assertEqual(basis[i], source)
        self.assertEqual(points[ds.index(11.25)][3:], [9., -.02])
        self.assertEqual(points[ds.index(40.)][3:], [6., .01])
        self.assertTrue(any(6. < p[3] < 9. for p in points))
        for k, v in original.items():
            self.assertEqual(road[k], v)

    def test_cubic_bend_retains_vertices_and_measured_heights(self):
        a, b = node("a", 0, 0), node("b", 40, 40)
        road = edge("road", a, b, [[0, 40]], observed=[None, -1., None])
        fit.fit([a, b], [road], void)
        points = road["samples"]
        self.assertTrue(any(abs(p[0]) > 1 and 0 < p[1] < 40 for p in points))
        self.assertTrue(any(p[:3] == [0., 40., -1.] for p in points))
        self.assertTrue(all(abs(p[2]+1.) < 1e-9 for p in points))
        self.assertAlmostEqual(road["s_m"][-1],
                               sum(math.dist(p[:2], q[:2]) for p, q in zip(points, points[1:])))
        self.assertGreater(road["s_m"][-1], 80.)

    def test_signed_join_for_all_run_orientations_and_replay(self):
        for reverse_a in (True, False):
            for reverse_b in (True, False):
                a, b, c = node("a", -40, -5), node("b", 0, 0), node("c", 30, -3)
                first = edge("left", *(b, a) if reverse_a else (a, b), width_m=7.,
                             crossfall=-.02 if reverse_a else .02)
                second = edge("right", *(c, b) if reverse_b else (b, c), width_m=9.,
                              crossfall=-.02 if reverse_b else .02)
                nodes, edges = [a, b, c], [first, second]
                def ground(x, y):
                    return 4.+.01*x+.02*y
                fit.fit(nodes, edges, ground)
                frame = deepcopy((nodes, edges))
                fit.fit(nodes[::-1], edges[::-1], ground)
                self.assertEqual((nodes, edges), frame)
                before = first["samples"][::-1] if reverse_a else first["samples"]
                after = second["samples"][::-1] if reverse_b else second["samples"]
                self.assertEqual(before[-1][:4], after[0][:4])
                self.assertEqual(before[-1][3:], [8., -.02 if reverse_a else .02])
                self.assertEqual(after[0][3:], [8., -.02 if reverse_b else .02])
                def vector(p, q):
                    d = math.dist(p[:2], q[:2])
                    return [(q[i]-p[i])/d for i in range(3)]
                for u, v in zip(vector(*before[-2:]), vector(*after[:2])):
                    self.assertAlmostEqual(u, v)
                self.assertFalse(any("join_mismatch" in e["issues"] for e in edges))

    def test_grade_cap_softens_terrain_but_preserves_conflicting_anchors(self):
        for mode in ("road", "rail"):
            a, b = node("a", 0, 0, mode), node("b", 100, 0, mode)
            e = edge(mode, a, b, observed=[0., 1.])
            fit.fit([a, b], [e], lambda x, y: 90. if x > 50. else 0.)
            for p, q in zip(e["samples"], e["samples"][1:]):
                self.assertLessEqual(abs(q[2]-p[2]), fit.GRADE[mode]*math.dist(p[:2], q[:2])+1e-6)
            self.assertEqual((a["z"], b["z"]), (0., 1.))
            e["observed"] = [0., 50.]
            fit.fit([a, b], [e], void)
            self.assertIn("grade_limit", e["issues"])
            self.assertEqual((a["z"], b["z"]), (0., 50.))

    def test_unknown_component_separate_from_bridge_at_same_coordinates(self):
        a, b, c, d = node("a", 0, 0), node("b", 8, 0), node("c", 0, 0), node("d", 8, 0)
        lower = edge("street", a, b)
        upper = edge("bridge", c, d, observed=[9., 9.], structure="bridge", layer=1)
        fit.fit([a, b, c, d], [upper, lower], void)
        self.assertEqual(set(lower["basis"]), {"unknown"})
        self.assertTrue(all(p[2] is None for p in lower["samples"]))
        self.assertIn("missing_height", lower["issues"])
        self.assertTrue(all(p[2] == 9. for p in upper["samples"]))
        fit.fit([a, b, c, d], [upper, lower], lambda x, y: -1.)
        self.assertNotIn("missing_height", lower["issues"])
        self.assertEqual(set(lower["basis"]), {"terrain"})
        self.assertEqual(c["basis"], "observed")

    def test_deck_and_bore_offsets_are_explicitly_inferred(self):
        for kind, sign in (("tunnel", -1), ("bridge", 1)):
            a, b = node("a", 0, 0), node("b", 100, 0)
            e = edge("e", a, b, structure=kind, layer=sign)
            fit.fit([a, b], [e], lambda x, y: 2.)
            self.assertEqual(set(e["basis"]), {"inferred"})
            self.assertTrue(all(sign*(p[2]-2.) > 0. for p in e["samples"]))

    def test_validation_rechecks_changed_geometry_without_moving_anchors(self):
        a, b = node("a", 0, 0), node("b", 20, 0)
        e = edge("e", a, b, issues=["clearance"])
        fit.fit([a, b], [e], lambda x, y: 3.)
        e["samples"][1][2] += 2.
        e["samples"][0][2] += 1.
        samples = deepcopy(e["samples"])
        fit.validate([a, b], [e])
        self.assertEqual(e["samples"], samples)
        self.assertTrue({"grade_limit", "grade_change", "join_mismatch", "clearance"} <= set(e["issues"]))

    def test_conflicting_endpoint_evidence_preserves_raw_observations(self):
        a, b, c = node("a", 0, 0), node("b", 30, 0), node("c", 60, 0)
        first = edge("a", a, b, observed=[4., 4.])
        second = edge("b", b, c, observed=[5., 5.])
        fit.fit([a, b, c], [first, second], void)
        self.assertEqual(b["basis"], "inferred")
        self.assertEqual(first["samples"][-1][2], second["samples"][0][2])
        self.assertEqual((first["observed"][-1], second["observed"][0]), (4., 5.))
        for e in (first, second):
            self.assertIn("anchor_conflict", e["issues"])

    def test_survey_anchors_stay_fixed_while_unmeasured_kinks_relax_locally(self):
        a, b = node("a", 0, 0), node("b", 30, 0)
        e = edge("e", a, b, via=[[10, 1.], [20, -1.]], observed=[None, None, 4., None])
        fit.fit([a, b], [e], lambda x, y: 3.)
        self.assertIn([20., -1., 4.], [p[:3] for p in e["samples"]])
        shift = min(math.dist(p[:2], [10., 1.]) for p in e["samples"])
        self.assertGreater(shift, 0.)
        self.assertLessEqual(shift, .6+1e-9)
        self.assertEqual(e["path"][1], [10, 1.])

    def test_rate_projection_keeps_measurements_and_softens_a_crest(self):
        e = dict(network="road", samples=[[3*i, 0., z, 6., 0.] for i, z in enumerate((0., .3, 0.))],
                 basis=["observed", "terrain", "observed"], s_m=[0., 3., 6.], issues=[])
        fit._check_edge(e)
        self.assertIn("grade_change", e["issues"])
        fit._smooth_grade(e, {})
        fit._check_edge(e)
        self.assertEqual(e["issues"], [])
        self.assertEqual((e["samples"][0][2], e["samples"][2][2]), (0., 0.))
        self.assertLess(e["samples"][1][2], .3)

    def test_repeated_vertex_and_bad_input(self):
        a, b = node("a", 0, 0), node("b", 25, 0)
        e = edge("e", a, b, [[0, 0]], observed=[None, 0., 1.])
        fit.fit([a, b], [e], void)
        self.assertEqual(a["z"], 0.)
        for values in (dict(anchors=[[26., 1.]]), dict(anchors=[[0., 0.], [0., 1.]]),
                       dict(width_m=0.), dict(sections=[[9., 3., math.nan]]),
                       dict(observed=[0.]), dict(observed=[0., math.inf])):
            with self.assertRaises(ValueError):
                fit.fit([a, b], [edge("e", a, b, **values)], void)


if __name__ == "__main__":
    unittest.main()
