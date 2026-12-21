# SPDX-License-Identifier: GPL-3.0-only
"""Support repair regressions on invented metric alignments."""

from copy import deepcopy
import json
import unittest

import network_support as support
from test_network_cross import edge, solve


def dry(x, y):
    return dict(ground_m=0.)


def deck(key="b", z=11., length=80., **kw):
    return edge(key, z, structure="bridge", layer=1, length=length, **kw)


def trial(*edges, surface=dry):
    return dict(edges=list(edges), checks=solve(*edges, surface=surface))


class SupportRepair(unittest.TestCase):
    def test_direct_shift_protects_the_entire_lower_road(self):
        data = trial(deck(), edge("s", 1., width=14., vertical=True))
        before = deepcopy(data)
        report = support.repair(data, dry)
        self.assertEqual(report["methods"], {"shift": 1})
        self.assertEqual(report["remaining"], 0)
        self.assertEqual(data["edges"], before["edges"])
        self.assertEqual(data["checks"]["crossings"], before["checks"]["crossings"])
        self.assertEqual(data["checks"]["supports"][:-1], before["checks"]["supports"])
        post = data["checks"]["supports"][-1]
        self.assertGreater(abs(post["x"]), 7. + support.RADIUS_M + support.MARGIN_M)
        self.assertEqual(post["top_m"], 10.25)
        again = deepcopy(before)
        self.assertEqual(report, support.repair(again, dry))
        self.assertEqual(again, data)
        self.assertEqual(json.loads(json.dumps(report, allow_nan=False)), report)

    def test_review_selects_only_available_options(self):
        data = trial(deck(), edge("s", 1., width=14., vertical=True))
        before = deepcopy(data)
        calls = []

        def choose(facts, options):
            calls.append((facts, options))
            return "span"

        result = support.repair(data, dry, choose)
        (facts, options), = calls
        self.assertEqual(options, ["shift", "span"])
        self.assertEqual(facts["_site"], "b")
        self.assertEqual(facts["_station_m"], 40.)
        self.assertEqual(facts["plans"]["span"], dict(peak_m=40, new_posts=0))
        self.assertEqual(facts["plans"]["shift"]["new_posts"], 1)
        self.assertEqual(result["methods"], {"span": 1})
        self.assertEqual(result["plans"][0]["longest_m"], 40.)
        self.assertEqual(result["plans"][0]["basis"], "review")
        self.assertEqual(data["checks"]["supports"], before["checks"]["supports"])
        for reply in ("unknown", "bridge", None):
            copy = deepcopy(before)
            result = support.repair(copy, dry, lambda *args: reply)
            self.assertEqual(result["methods"], {"shift": 1})
            self.assertEqual(result["plans"][0]["basis"], "geometry")

    def test_reviewer_error_does_not_publish_half_a_gap(self):
        data = trial(deck(), edge("s", 1., width=14., vertical=True))
        snapshot = deepcopy(data)

        def fail(*args):
            raise ValueError("interrupted")

        with self.assertRaises(ValueError):
            support.repair(data, dry, fail)
        self.assertEqual(data, snapshot)

    def test_offset_uses_dry_land_beneath_the_deck(self):
        def stream(x, y):
            return dict(water="river", level_m=1.) if abs(y) < 1. else dry(x, y)
        data = trial(deck(length=40., width=6.), surface=stream)
        result = support.repair(data, stream)
        self.assertEqual(result["methods"], {"offset": 1})
        post, = data["checks"]["supports"]
        self.assertGreater(abs(post["y"])-support.RADIUS_M, 1.)
        self.assertLess(abs(post["y"])+support.RADIUS_M, 3.)

    def test_virtual_endpoints_do_not_support_a_deck_over_a_void(self):
        for bad in (dict(water=True, level_m=0.), dict(ground_m=None)):
            data = trial(deck(length=30.), surface=lambda x, y: bad)
            before = deepcopy(data)
            result = support.repair(data, lambda x, y: bad)
            self.assertEqual(result["remaining"], 1)
            self.assertEqual(data, before)

    def test_no_partial_long_gap_or_unbounded_spans(self):
        def river(x, y):
            return dict(water=True, level_m=0.) if abs(x) < 35. else dry(x, y)
        data = trial(deck(length=180.), surface=river)
        before = deepcopy(data)
        result = support.repair(data, river)
        self.assertEqual(result["remaining"], 1)
        self.assertEqual(data, before)

    def test_portal_needs_two_posts_and_clearance_under_the_whole_cap(self):
        for height, count in ((11., 0), (6.5, 1)):
            data = trial(deck(z=height, length=39., width=5.), edge("s", 1., width=5.))
            result = support.repair(data, dry)
            self.assertEqual(result["remaining"], count)
            if count:
                self.assertEqual(data["checks"]["supports"], [])
            else:
                self.assertEqual(result["methods"], {"portal": 1})
                a, b = data["checks"]["supports"]
                self.assertLess(a["y"]*b["y"], 0.)
                for post in (a, b):
                    self.assertGreater(abs(post["y"]), 2.5 + support.MARGIN_M + support.RADIUS_M)
                    self.assertEqual(post["top_m"], 10.25-support.CAP_DEPTH_M)

    def test_shared_rail_cap_preserves_both_tracks_and_original_pier(self):
        def stream(x, y):
            return dict(water=True, level_m=1.) if y > 1. else dry(x, y)
        a = deck("a", length=39., rail=True, width=3.2)
        b = deck(length=39., rail=True, width=3.2, y=4.)
        data = trial(a, b, surface=stream)
        before = deepcopy(data)
        result = support.repair(data, stream)
        self.assertEqual(result["methods"], {"shared": 1})
        self.assertEqual(result["plans"][0]["stations"][0]["source"], "a")
        self.assertEqual(data["checks"]["supports"], before["checks"]["supports"])
        self.assertEqual(data["edges"], before["edges"])
        # A neighboring line without evidence of a shared carrier cannot use the pier.
        b["attrs"]["name"] = "Different line"
        data = trial(a, b, surface=stream)
        self.assertEqual(support.repair(data, stream)["remaining"], 1)

    def test_blocked_junction_patch_and_missing_deck_height_stay_open(self):
        data = trial(deck(length=40.), surface=lambda x, y: dict(ground_m=None))
        patch = dict(vertices_m=[[-20., -20., 0.], [20., -20., 0.], [20., 20., 0.],
                                 [-20., 20., 0.]], triangles=[[0, 1, 2], [0, 2, 3]])
        data["junctions"] = dict(patches=[patch])
        self.assertEqual(support.repair(data, dry)["remaining"], 1)
        data["junctions"]["patches"].clear()
        data["edges"][0]["samples"][5][2] = None
        self.assertEqual(support.repair(data, dry)["remaining"], 1)

    def test_malformed_gap_is_rejected(self):
        data = trial(deck(), edge("s", 1., width=14., vertical=True))
        issue, = [i for i in data["checks"]["issues"] if i["code"] == "support_review"]
        issue["span_count"] = -2
        with self.assertRaisesRegex(ValueError, "Invalid support gap"):
            support.repair(data, dry)


if __name__ == "__main__":
    unittest.main()
