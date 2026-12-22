# SPDX-License-Identifier: GPL-3.0-only
"""Private kit inputs from invented, pinned transport profiles."""

import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import authoring
import map_scenes
import production


def window(name, east=0):
    grid = dict(id="grid_"+name, origin_lon_lat=[east, 0], meters_per_degree=[100, 100],
                axes=["east", "north", "up"], world_key="demo", elevation="test")
    track = dict(world_id="track", attrs=dict(railway="rail", gauge="1067", layer="2"))
    road = dict(world_id="street", attrs={}, design=dict(
        **{"class": "street"}, surface="unknown", lanes=1, width_m=4, issues=[], structure="ground",
        profile=[[0, -.1, 3, 0, "modeled"], [0, 0, 3, 10, "modeled"], [0, .1, 3, 20, "modeled"]]))
    path = [[-.15, 0, 10, 0, "observed", None], [.15, 0, 11, 30, "restored", None]]
    run = dict(feature=0, path=path, width_m=3.4, depth_m=1.2, piers=[[-.08, 0, 2, 9.033, .65]])
    check = dict(crossing=0, order="ordered", upper="a", a=dict(status="observed"))
    return dict(window=name, bbox=[-.15, -.1, .15, .1], features=[track, road],
                environment=dict(grid=grid, inputs="test"),
                reconstruction=dict(runs=[run], checks=[check]),
                crossings=[dict(kind="elevated", a=0, b=1, evidence=dict(road_z_m=3))],
                graph=dict(edges=[dict(feature=1, id="edge", direction="forward", verified=True)]))


STUDIO = os.getenv("JH_STUDIO_ROOT")


@unittest.skipUnless(STUDIO and sys.version_info >= (3, 11), "Set JH_STUDIO_ROOT with Python 3.11+")
class SceneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(setattr, sys, "path", sys.path.copy())
        cls.kit = authoring.open_studio(Path(STUDIO))[3]

    def scenes(self, *tiles, seams=()):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = production.folder(root, "test")
            sources = {t["window"]: production.pin(base, t) for t in tiles}
            report = production.pin(base, dict(seams=seams))
            result = dict(sources=sources, inputs="test", environments={}, seams=report)
            state = dict(run="test", result=production.pin(base, result),
                         tiles=[dict(window=t["window"], source=sources[t["window"]], bbox=t["bbox"],
                                     x=t.get("x"), y=t.get("y"))
                                for t in tiles])
            return map_scenes.prepare(root, state, self.kit)

    def test_underpass_uses_native_axes_and_checked_kit_outputs(self):
        from scene_builder import generate_scene
        from scene_package import package_scene
        rows, report = self.scenes(window("station"))
        self.assertEqual((report["piers"], report["underpasses"]), (1, 1))
        row, = rows.values()
        self.assertEqual(row["coverage"]["station"], {"rail": [0], "road": [1]})
        self.assertEqual(len(row["external_ports"]), 4)
        self.assertEqual(set(row["child_sources"].values()), {"track", "street"})
        site = row["site"]
        self.assertEqual(site["ports"][0]["at_m"], [-15, 0, 10])
        self.assertEqual(site["ports"][0]["grade"], .033333)
        self.assertEqual(site["ports"][0]["heading_deg"], 90)
        self.assertEqual(site["reserves"][0]["top_m"], 7.5)
        group = generate_scene(site, dict(kit=self.kit, world_key="demo"))
        deck, = [c for c in group["objects"].values() if "piers" in c]
        self.assertEqual(deck["piers"][0]["top_m"], 9.033)
        files = package_scene(group)
        self.assertEqual(sum(v.startswith(b"glTF") for v in files.values()), 9)

    def test_smooth_shared_node_without_joining_a_fork_or_unrelated_level(self):
        from copy import deepcopy
        tile = window("center")
        first = tile["reconstruction"]["runs"][0]
        first["path"][-1][-1] = "join"
        second = deepcopy(first)
        second.update(feature=2, piers=[], path=[[.15, 0, 11, 0, "restored", "join"],
                                               [.3, .01, 11, 15, "observed", None]])
        tile["reconstruction"]["runs"].append(second)
        tile["features"].append(dict(tile["features"][0], world_id="next"))
        rows, report = self.scenes(tile)
        self.assertEqual(report["way_joins"], 1)
        row, = rows.values()
        self.assertEqual(row["coverage"]["center"]["rail"], [0, 1])
        self.assertEqual(row["sources"], ["next", "street", "track"])
        self.assertEqual(row["site"]["runs"][0]["via"], [[15, 0, 11, 3.4, 0]])
        self.assertEqual(report["underpasses"], 1)
        tile["features"][2]["attrs"] = dict(tile["features"][0]["attrs"], layer="3")
        self.assertEqual(self.scenes(tile)[1]["way_joins"], 0)
        tile["features"][2]["attrs"]["layer"] = "2"
        tile["features"].append(dict(tile["features"][0], world_id="branch"))
        tile["reconstruction"]["runs"].append(dict(second, feature=3))
        self.assertEqual(self.scenes(tile)[1]["way_joins"], 0)

    def test_transport_uses_the_central_scale_before_building_strips(self):
        center, north = window("center"), window("north")
        center["reconstruction"] = {"runs": []}
        center.update(x=0, y=0)
        north.update(x=0, y=1)
        north["environment"]["grid"]["meters_per_degree"][0] = 99
        rows, _ = self.scenes(north, center)
        row, = rows.values()
        self.assertEqual(row["window"], "north")
        self.assertEqual(row["site"]["grid"], "grid_center")
        self.assertEqual(row["site"]["ports"][0]["at_m"][0], -15)

    def test_unverified_and_intruding_passages_stay_out(self):
        data = window("station")
        data["reconstruction"]["runs"][0]["piers"] = [[0, 0, 2, 9.3, .65]]
        rows, report = self.scenes(data)
        self.assertTrue(any("intrudes into reserve" in reason for reason in report["skipped"]))
        self.assertEqual(report["underpasses"], 0)
        self.assertEqual(next(iter(rows.values()))["sources"], ["track"])
        data["crossings"][0]["evidence"]["road_z_m"] = None
        self.assertEqual(self.scenes(data)[1]["underpasses"], 0)
        for point in data["reconstruction"]["runs"][0]["path"]:
            point[4] = "estimated"
        self.assertEqual(self.scenes(data)[0], {})

    def test_bridge_keeps_known_samples_and_never_spans_an_interior_gap(self):
        data = window("south")
        data["reconstruction"] = dict(runs=[])
        data["graph"]["edges"][0]["direction"] = "reverse"
        road = data["features"][1]["design"]
        road["structure"] = "bridge"
        road["profile"][0][2] = None
        rows, report = self.scenes(data)
        self.assertEqual(report["omitted_end_samples"], 1)
        site = next(iter(rows.values()))["site"]
        self.assertEqual(site["ports"][0]["heading_deg"], 180)
        self.assertEqual(site["objects"][0]["build"]["params"]["surface"], "unknown")
        road["profile"][0][2] = 3
        road["profile"][1][2] = None
        self.assertFalse(self.scenes(data)[0])

    def test_final_seam_is_shared_once_with_stable_owner_and_unchanged_input(self):
        left, right = window("west"), window("east", .15)
        left.update(x=0, y=0)
        right.update(x=1, y=0)
        for data in (left, right):
            data["reconstruction"]["checks"] = []
        second = right["reconstruction"]["runs"][0]
        second["piers"] = []
        second["path"] = [[.15, 0, 11.02, 0, "restored", None], [.3, 0, 11.4, 15, "observed", None]]
        join = dict(kind="rail", owner="track", a=0, b=0, a_end=-1, b_end=0,
                    point=[.15, 0, 11.01], a_m=11, b_m=11.02, status="height_resolved")
        seams = [dict(a="west", b="east", joins=[join])]
        rows, report = self.scenes(right, left, seams=seams)
        self.assertEqual((rows, report), self.scenes(left, right, seams=seams))
        self.assertEqual(report["joins"], 1)
        row, = rows.values()
        self.assertEqual(row["windows"], ["east", "west"])
        self.assertEqual(row["window"], "west")
        self.assertEqual(row["site"]["runs"][0]["via"], [[15, 0, 11.01, 3.4, 0]])
        self.assertEqual(second["path"][0][2], 11.02)
        separate, report = self.scenes(left, right)
        self.assertEqual((len(separate), report["joins"]), (2, 0))
