# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic repairs to pinned transport previews and their cross-window overlays."""

from copy import deepcopy
import unittest

import carriageways
import rail_profile
import tile_seams
import transport_repair
from test_carriageways import BOX, line
from test_tile_seams import tile, transport


def street(zs, **tags):
    f = dict(line(zs, **tags), world_id="road", evidence=dict(gaps={"no road face": zs.count(None)}))
    roads = carriageways.build([f], {}, BOX)
    return dict(window="window", bbox=BOX, features=[f], roads=roads), f


def cuts(f, width):
    design = f["design"]
    design["width_evidence"] = dict(width_m=width, sources=["test"], cuts=5)
    design["issues"].append(carriageways.SECTION_ISSUE)


def boundary(x, width=None):
    t = tile(x)
    transport(t)
    data = t["data"]
    data.update(window=t["window"], bbox=t["bbox"])
    f = data["features"][0]
    f.update(kind="street", attrs=dict(highway="residential", oneway="yes"),
             profile=[p[:4] for p in f["design"]["profile"]])
    data["roads"] = carriageways.build([f], {}, t["bbox"])
    if width:
        cuts(f, width)
    return t


class SectionTests(unittest.TestCase):
    def test_local_two_way_and_reverse_estimates_preserve_evidence(self):
        for direction, width, expected, split in (("no", 3.2, 1, (None, None)), ("-1", 7, 2, (0, 2))):
            data, f = street([3]*8, oneway=direction)
            cuts(f, width)
            raw = deepcopy(f)
            self.assertTrue(transport_repair.repair(data))
            design = f["design"]
            self.assertEqual((design["lanes_forward"], design["lanes_backward"]), split)
            self.assertEqual(design["lanes"], expected)
            self.assertEqual(data["roads"]["lanes"], {"plateau": 1})
            self.assertEqual(design["section_repair"]["width_m"], raw["design"]["width_m"])
            self.assertEqual(design["width_evidence"], raw["design"]["width_evidence"])
            self.assertEqual(f["attrs"], raw["attrs"])
            self.assertNotIn(carriageways.SECTION_ISSUE, design["issues"])
            self.assertFalse(transport_repair.repair(data))

    def test_retain_tagged_and_ambiguous_sections(self):
        for tags in (dict(lanes="1"), {"lanes:forward": "1"}, dict(width="4"), dict(lane_markings="no"),
                     {"parking:left": "lane"}, dict(bridge="yes"), dict(oneway="alternating")):
            data, f = street([3]*8, **dict({"oneway": "yes"}, **tags))
            cuts(f, 7.3)
            original = deepcopy(f)
            transport_repair.repair(data)
            self.assertEqual(f, original)
        data, f = street([3]*8, oneway="yes")
        for width, count in ((7, 2), (30, 5)):
            cuts(f, width)
            f["design"]["width_evidence"]["cuts"] = count
            self.assertIsNone(carriageways.section(f))

    def test_shared_section_is_deterministic_on_replay(self):
        tiles = [boundary(-1, 8.9), boundary(0), boundary(1, 9.5)]
        single = deepcopy(tiles)
        for t in tiles:
            transport_repair.repair(t["data"])
        index = tile_seams.combine([tile_seams.support(t["data"]) for t in tiles])
        self.assertEqual(len(index), 3)
        for t, other in zip(tiles, single):
            data = t["data"]
            self.assertTrue(transport_repair.repair(data, index))
            transport_repair.repair(other["data"], index)
            self.assertEqual(t, other)
            d = data["features"][0]["design"]
            self.assertEqual((d["width_m"], d["lanes"]), (9.2, 3))
            self.assertFalse(transport_repair.repair(data, index))
        self.assertEqual(index, tile_seams.combine([tile_seams.support(t["data"]) for t in reversed(tiles)]))
        self.assertEqual(tile_seams.build(tiles)["issues"], [])

    def test_disagreeing_chainage_tags_and_cuts_block_transfer(self):
        for kind in ("offset", "tags", "cuts", "missing_verification"):
            a, b = boundary(-1, 7), boundary(0)
            f = b["data"]["features"][0]
            edge = b["data"]["graph"]["edges"][0]
            if kind == "offset":
                edge["start_m"] += 1
            elif kind == "tags":
                f["attrs"]["lanes"] = "1"
            elif kind == "cuts":
                cuts(f, 11)
            else:
                edge["verified"] = False
            self.assertFalse(tile_seams.combine([tile_seams.support(t["data"]) for t in (a, b)]))


class ProfileTests(unittest.TestCase):
    def test_supported_short_ground_gap_only(self):
        data, f = street([2]+[None]*5+[2.6])
        raw = deepcopy(f["profile"])
        transport_repair.repair(data)
        self.assertEqual(f["profile"], raw)
        self.assertEqual(data["transport_repairs"]["height_estimates"], 5)
        self.assertEqual(f["design"]["profile"][3][2:], [2.3, 9, "supported"])
        self.assertNotIn("Missing road elevation", f["design"]["issues"])
        self.assertFalse(transport_repair.repair(data))
        for zs, tags in (([2]+[None]*5+[4], {}), ([2]+[None]*10+[2], {}),
                         ([None, 2, 2, None], {}), ([2, None, 2], {"bridge": "yes"}),
                         ([2, None, 2], {"tunnel": "yes"})):
            data, f = street(zs, **tags)
            before = deepcopy(f)
            transport_repair.repair(data)
            self.assertEqual(f, before)

    def test_shared_junction_requires_verified_ground_and_no_conflict(self):
        for conflict in (True, False):
            data, f = street([None, None, 3])
            profile = f["profile"]
            nodes = [dict(id="n", osm_id=7, kind="junction", position_conflict=False,
                          grade_conflict=conflict, z_m=3.12)]
            edge = dict(a="n", b="end", start_m=0, end_m=6, feature=0, verified=True, path=profile)
            data["graph"] = dict(nodes=nodes, edges=[edge])
            transport_repair.repair(data)
            self.assertEqual(f["design"]["profile"][0][2], None if conflict else 3.12)
            self.assertIsNone(profile[0][2])

    def test_new_anchor_must_fit_both_sides_and_stop_at_reentry(self):
        data, f = street([3, None, 7])
        middle = f["profile"][1]
        xy = tuple(round(v, 10) for v in middle[:2])
        self.assertFalse(carriageways.recover(f, {("road", xy, middle[3]): 3.1}))
        self.assertIsNone(f["design"]["profile"][1][2])
        data, f = street([3]+[None]*5+[3])
        f["evidence"]["gaps"]["outside selection"] = 1
        transport_repair.repair(data)
        self.assertEqual(data["transport_repairs"]["height_estimates"], 0)

    def test_order_without_inventing_a_metric_height(self):
        data = dict(features=[dict(attrs=dict(tunnel="yes", layer="-1")),
                              dict(attrs=dict(bridge="viaduct", layer="2"))],
                    crossings=[dict(a=0, b=1, kind="tracks", evidence={})],
                    reconstruction=dict(checks=[dict(crossing=0, order="unknown")], runs=[], stats={}))
        for tags in (dict(layer="-2"), dict(layer="1", tunnel="yes"),
                     dict(tunnel="yes", layer="-1", bridge="yes"), dict(tunnel="yes", layer="bad")):
            case = deepcopy(data)
            case["features"][0]["attrs"] = tags
            transport_repair.repair(case)
            self.assertEqual(case["reconstruction"]["checks"][0]["order"], "unknown")
        conflict = deepcopy(data)
        conflict["reconstruction"]["checks"][0]["order"] = "review"
        transport_repair.repair(conflict)
        self.assertEqual(conflict["reconstruction"]["checks"][0]["order"], "review")
        transport_repair.repair(data)
        self.assertEqual(data["reconstruction"]["checks"][0],
                         dict(crossing=0, order="ordered", order_basis="structure-layers", upper="b"))
        self.assertEqual(data["crossings"][0]["evidence"], {})
        self.assertFalse(transport_repair.repair(data))

    def test_grade_limited_taper_preserves_observed_and_shared_nodes(self):
        a, b = tile(-1), tile(0)
        transport(a, "rail", "track", 8, "observed")
        transport(b, "rail", "track", 8.3, "estimated")
        path = b["data"]["reconstruction"]["runs"][0]["path"]
        path[1:1] = [[i*.000027, .0005, 8.3, 3*i, "estimated", None] for i in range(1, 7)]
        path[3][4] = "observed"
        original = deepcopy(path)
        result = tile_seams.build([b, a])
        self.assertEqual(len(tile_seams.apply(b["data"], result, b["window"])), 1)
        self.assertEqual(path[0][2], 8)
        self.assertEqual(path[3:], original[3:])
        self.assertFalse(tile_seams.apply(b["data"], result, b["window"]))
        for p, q in zip(path, path[1:]):
            self.assertLessEqual(abs(p[2]-q[2]), rail_profile.GRADE*tile_seams._distance(p, q)+1e-8)
        path[:] = original
        path[1][5] = "turnout"
        self.assertEqual(tile_seams.build([a, b])["stats"]["height_conflicts"], 1)
        with self.assertRaises(ValueError):
            tile_seams.apply(b["data"], result, b["window"])


if __name__ == "__main__":
    unittest.main()
