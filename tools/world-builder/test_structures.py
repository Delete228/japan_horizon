"""Synthetic transport assemblies, protected openings and directed movement.

SPDX-License-Identifier: GPL-3.0-only
"""

import unittest

from records import strict_json
from scene_builder import check_clearance, generate_scene
from scene_geometry import area
from scene_package import package_scene
from test_scene import BASE, fixture, obj


class Structures(unittest.TestCase):
    def test_viaduct_and_clear_span(self):
        s = strict_json(BASE.read_bytes())
        bridge = generate_scene(s)["objects"]["viaduct"]
        self.assertEqual([p["at_m"][0] for p in bridge["piers"]], [-10, 10])
        self.assertEqual({v[2] for v in bridge["deck"]["top_m"]}, {12.4})
        self.assertEqual({v[2] for v in bridge["deck"]["underside_m"]}, {11})
        p = obj(s, "viaduct")
        p["piers"][0][0] = 20
        with self.assertRaisesRegex(ValueError, "viaduct.*pier.*free"):
            generate_scene(s)
        p["piers"] = []
        self.assertFalse(generate_scene(s)["objects"]["viaduct"]["piers"])
        s["reserves"][0]["top_m"] = 11
        generate_scene(s)
        s["reserves"][0]["top_m"] = 11.001
        with self.assertRaisesRegex(ValueError, "viaduct.*deck.*free"):
            generate_scene(s)
        p["form"] = "arch"
        generate_scene(s)
        s["reserves"][0]["top_m"] = 12.2
        with self.assertRaisesRegex(ValueError, "viaduct.*deck.*free"):
            generate_scene(s)

    def test_pedestrian_bridge_and_missing_landing(self):
        s = fixture("footbridge")
        result = generate_scene(s)
        self.assertEqual(len(result["movements"]), 6)
        self.assertTrue(all(m["network"] == "walk" for m in result["movements"]))
        self.assertEqual(len(result["objects"]["east"]["surfaces"][0]["triangles"]), 64)
        s["objects"] = [
            o
            for o in s["objects"]
            if o["id"] != "landing_e" and not o["id"].startswith("fence_landing_e_")
        ]
        s["runs"] = [r for r in s["runs"] if r["id"] != "r_landing_e"]
        with self.assertRaisesRegex(ValueError, "east.build.params.run"):
            generate_scene(s)

    def test_flush_crossing_and_trim(self):
        s = fixture("crossing")
        r = generate_scene(s)
        self.assertFalse(r["movements"])
        t = r["objects"]["walk"]["surfaces"][0]["triangles"]
        self.assertAlmostEqual(sum(map(area, t)), (30 - 7) * 3)
        for port in s["ports"]:
            if port["network"] == "rail":
                port["at_m"][2] = 0.02
        with self.assertRaisesRegex(ValueError, "level_rail.build.params.other"):
            generate_scene(s)

    def test_explicit_lane_branches(self):
        s = fixture("interchange")
        r = generate_scene(s)
        turns = {
            (m["from_run"], m["from_lane"]): (m["to_run"], m["to_lane"]) for m in r["movements"]
        }
        for lane, branch in enumerate(("r_main", "r_ramp")):
            middle = turns["r_inbound", lane]
            self.assertEqual(middle, (branch, 0))
            self.assertEqual(turns[middle], ("r_outbound", lane))
        self.assertNotIn(("r_street", 0), turns)
        self.assertFalse(r["objects"]["interchange"]["geometry"])
        self.assertNotIn("objects/interchange/near.glb", package_scene(r))
        obj(s, "merge")["turns"].pop()
        with self.assertRaisesRegex(ValueError, "interchange.build.params.routes"):
            generate_scene(s)
        obj(s, "split")["turns"][0][1] = 2
        with self.assertRaisesRegex(ValueError, "split.build.params.turns"):
            generate_scene(s)

    def test_missing_ramp_and_bad_patch(self):
        s = fixture("interchange")
        next(r for r in s["runs"] if r["id"] == "r_ramp")["end"] = "gone"
        with self.assertRaisesRegex(ValueError, "r_ramp.end"):
            generate_scene(s)
        s = fixture("interchange")
        s["patches"][0]["triangles"].append([0, 1, 2])
        with self.assertRaisesRegex(ValueError, "p_split.triangles"):
            generate_scene(s)

    def test_unjoined_roads_must_still_have_disjoint_surfaces(self):
        s = strict_json(BASE.read_bytes())
        s["objects"].pop()
        upper = s["objects"][1]["build"]
        upper["id"] = "road_v1"
        upper["params"] = {"run": "r_track", "class": "highway", "lanes": 1, "surface": "unknown"}
        for port in s["ports"][2:]:
            port["network"] = "road"
        r = generate_scene(s)
        self.assertFalse(r["movements"])
        self.assertEqual(r["objects"]["track"]["surfaces"][0]["material"], "unknown")
        for port in s["ports"][2:]:
            port["at_m"][2] = 4
        with self.assertRaisesRegex(ValueError, "track.surfaces.*overlapping road"):
            generate_scene(s)

    def test_rail_without_approved_crossing_and_nonmatching_profile(self):
        s = fixture("crossing")
        s["objects"].pop()
        with self.assertRaisesRegex(ValueError, "track.surfaces.*rail crossing"):
            generate_scene(s)
        s = fixture("crossing")
        for port in s["ports"]:
            if port["network"] == "rail":
                port["crossfall"] = 0.02
        with self.assertRaisesRegex(ValueError, "level_rail.build.params.other"):
            generate_scene(s)

    def test_truss_lateral_opening_and_reserved_edge(self):
        s = strict_json(BASE.read_bytes())
        obj(s, "viaduct")["form"] = "truss"
        reserve = s["reserves"][0]
        reserve.update(outer_m=[[-2, -1], [2, -1], [2, 1], [-2, 1]], top_m=11.5)
        self.assertTrue(generate_scene(s)["objects"]["viaduct"]["deck"])
        reserve["outer_m"] = [[-2, -2], [2, -2], [2, 2], [-2, 2]]
        with self.assertRaisesRegex(ValueError, "viaduct.*truss.*free"):
            generate_scene(s)

    def test_disconnected_split_cannot_authorize_turns_across_a_gap(self):
        s = fixture("interchange")
        patch = s["patches"][0]
        patch["vertices_m"] += [[-25, -3, 8], [-25, 3, 8], [-21, -3, 8], [-21, 3, 8]]
        patch["triangles"] = [[0, 6, 5], [5, 6, 7], [5, 7, 4], [8, 1, 2], [8, 2, 9], [2, 3, 9]]
        with self.assertRaisesRegex(ValueError, "split.build.params.patch.*disconnected"):
            generate_scene(s)

    def test_untrimmed_walk_cannot_own_a_road_surface(self):
        s = fixture("crossing")
        s["objects"].pop(3)
        with self.assertRaisesRegex(ValueError, "walk.surfaces.*walk crossing"):
            generate_scene(s)
        for port in s["ports"]:
            if port["network"] == "walk":
                port["at_m"][2] = 5
        self.assertFalse(generate_scene(s)["movements"])

    def test_crossing_cannot_cover_a_different_scene_with_the_same_run_id(self):
        first = generate_scene(fixture("crossing"))
        second = fixture("crossing")
        second["id"] = "neighbor"
        second["ports"] = second["ports"][:2]
        second["runs"] = second["runs"][:1]
        second["objects"] = second["objects"][:1]
        second["objects"][0]["id"] = "neighbor_street"
        for port, y in zip(second["ports"], (3, 11)):
            port["at_m"] = [10, y, 0]
        with self.assertRaisesRegex(
            ValueError, "track.surfaces.*rail crossing with neighbor_street"
        ):
            check_clearance([first, generate_scene(second)], {})

    def test_coordinator_covers_reserve_and_all_mesh_corners(self):
        s = fixture("interchange")
        s["reserves"][0]["outer_m"] = [[-3, -280], [3, -280], [3, 270], [-3, 270]]
        group = generate_scene(s)
        coordinator = group["objects"]["interchange"]
        self.assertFalse(coordinator["geometry"])
        for item in (group, coordinator):
            self.assertEqual([p[1] for p in item["bounds_m"]], [-280, 270])
            self.assertIn([0, -2], item["cells"])
            self.assertIn([0, 1], item["cells"])
        ramp = group["objects"]["ramp"]
        self.assertEqual([p[1] for p in ramp["bounds_m"]], [-12.5, 0])

    def test_reservation_checks_unbacked_carrier_sheets_and_boundary_contact(self):
        for kind in ("road", "walk", "rail"):
            with self.subTest(kind=kind):
                s = strict_json(BASE.read_bytes())
                s["objects"].pop()
                b = s["objects"][1]["build"]
                if kind == "walk":
                    b.update(id="walk_v1", params={"run": "r_track", "kind": "walkway"})
                elif kind == "road":
                    b.update(
                        id="road_v1",
                        params={
                            "run": "r_track",
                            "class": "highway",
                            "lanes": 1,
                            "surface": "unknown",
                        },
                    )
                for port in s["ports"][2:]:
                    port["network"] = kind
                reserve = s["reserves"][0]
                # The rail bed is solid. Only the road and walk can touch the
                # reserve ceiling from above without projecting into it.
                reserve.update(bottom_m=13, top_m=14)
                generate_scene(s)
                if kind != "rail":
                    reserve.update(bottom_m=4, top_m=13)
                    generate_scene(s)
                reserve.update(bottom_m=4, top_m=13.01)
                with self.assertRaisesRegex(ValueError, "track.*free"):
                    generate_scene(s)
