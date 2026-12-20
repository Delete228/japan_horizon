# SPDX-License-Identifier: GPL-3.0-only
"""Map-backed district checks using only the kit's invented shop, opening and crossing."""
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import authoring
import district_gate as gate
from environment import digest
from world_store import encode


STUDIO = os.getenv("JH_STUDIO_ROOT")
SHOP = "b_shop_demo"
SCENE = "s_underpass"


def raw(doc):
    return encode(doc).encode()


@unittest.skipUnless(STUDIO and sys.version_info >= (3, 11), "Set JH_STUDIO_ROOT with Python 3.11+")
class DistrictGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(setattr, sys, "path", sys.path.copy())
        cls.builder, _, _, cls.kit, _ = authoring.open_studio(Path(STUDIO))

    def setUp(self):
        from project_inputs import demo
        project, export = demo(self.kit)
        self.spec = json.loads(project["project.json"])
        self.grid = dict(id="demo_grid", world_key=self.spec["world_key"],
                         axes=["east", "north", "up"], elevation="synthetic",
                         meters_per_degree=[90000, 110000], origin_lon_lat=[140, 35])
        self.sites = {SHOP: (json.loads(export[f"buildings/v1/sites/{SHOP}.json"]),
                             json.loads(export[f"buildings/v1/traits/{SHOP}.json"]), self.grid)}
        site = json.loads(export[f"scenes/v1/sites/{SCENE}.json"])
        self.scenes = {SCENE: dict(site=site, grid=self.grid,
                                   external_ports=sorted(p["id"] for p in site["ports"]))}
        self.shop = json.loads(project[f"buildings/v1/edits/{SHOP}.json"])["replacement"]
        self.crossing = json.loads(project[f"scenes/v1/edits/{SCENE}.json"])["replacement"]

    def project(self, name="shop", edit_shop=True, edit_scene=True):
        files = {}
        doc = dict(self.spec, buildings={}, scenes={}, id=name)

        def edit(folder, uid, original, replacement):
            entry = dict(site_sha256=digest(original))
            if replacement:
                change = dict(id=uid, base_sha256=entry["site_sha256"],
                              reason="Synthetic trial", replacement=replacement)
                files[f"{folder}/v1/edits/{uid}.json"] = raw(change)
                entry["edit_sha256"] = digest(change)
            doc[folder][uid] = entry
            return entry

        site, traits, _ = self.sites[SHOP]
        edit("buildings", SHOP, site, self.shop if edit_shop else None)["traits_sha256"] = digest(traits)
        if SCENE in self.scenes:
            row = self.scenes[SCENE]
            edit("scenes", SCENE, row["site"], self.crossing if edit_scene else None).update(
                external_ports=row["external_ports"])
        return dict(files, **{"project.json": raw(doc)})

    def resolve(self, *projects, **options):
        return gate.resolve(projects or [self.project()], self.sites, self.scenes, self.kit,
                            result="1"*64, **options)

    def test_shop_and_support_reach_the_builder_in_the_source_grid(self):
        original = deepcopy((self.sites, self.scenes))
        projects, changes, replacements = self.resolve()
        self.assertEqual(original, (self.sites, self.scenes))
        self.assertEqual(list(projects), ["shop"])
        self.assertEqual(changes[SHOP]["project"], "shop")
        self.assertNotIn("passage_checked", changes[SHOP])
        self.assertEqual(replacements[SCENE]["project"], "shop")
        group = replacements[SCENE]["group"]
        self.assertEqual(group["grid"], self.grid["id"])
        self.assertEqual(group["objects"]["viaduct"]["piers"][0]["at_m"], [-12, 0, 3])
        self.assertEqual(group["input_sha256"], digest(self.scenes[SCENE]["site"]))

    def test_changed_approach_retired_carrier_and_revoked_reserve_fail(self):
        original = deepcopy(self.crossing)
        for change, reason in (
            (lambda site: site["objects"][2]["build"]["params"]["piers"][0].__setitem__(0, 20), "free"),
            (lambda site: site["ports"][0]["at_m"].__setitem__(1, -21), "external"),
            (lambda site: site["objects"].pop(), "route"),
            (lambda site: site["reserves"].clear(), "reserves"),
            (lambda site: site["runs"][1]["via"].append([0, 0, 13, 4, 0]), "runs"),
        ):
            self.crossing = deepcopy(original)
            change(self.crossing)
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                self.resolve()

    def test_scene_bytes_membership_and_duplicate_claims(self):
        project = self.project(edit_shop=False)
        with self.assertRaisesRegex(ValueError, "claimed by"):
            self.resolve(project, self.project(name="second", edit_shop=False))
        for key, value in (("external_ports", []), ("site_sha256", "0"*64)):
            doc = json.loads(project["project.json"])
            doc["scenes"][SCENE][key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "external ports|Stale"):
                self.resolve({**project, "project.json": raw(doc)})
        project[f"scenes/v1/edits/{SCENE}.json"] += b" "
        with self.assertRaisesRegex(ValueError, "stale"):
            self.resolve(project)

    def test_visual_edit_keeps_stale_detection_without_regenerating_street(self):
        project = self.project(edit_scene=False)
        with patch("district.assemble", side_effect=AssertionError("Unexpected scene build")):
            self.assertEqual(self.resolve(project)[2], {})
        self.scenes[SCENE]["site"]["ports"][0]["at_m"][1] = -21
        with self.assertRaisesRegex(ValueError, "Stale project scene"):
            self.resolve(project)

    def test_unlisted_neighbor_intersects_new_pier(self):
        from traits import companion
        site = self.builder.example("b_passage")
        site["parts"] = [dict(site["parts"][0], outer_m=[[0, 0], [1, 0], [1, 1], [0, 1]])]
        site.update(id="kiosk", anchor_m=[-12.5, -0.5, 3])
        self.sites["kiosk"] = (site, companion(site), self.grid)
        with self.assertRaisesRegex(ValueError, "kiosk"):
            self.resolve()

    def test_unlisted_adjacent_scene_still_protects_a_reserve(self):
        road = deepcopy(self.scenes[SCENE]["site"])
        road.update(id="neighbor", grid="west", objects=road["objects"][:1],
                    ports=road["ports"][:2], runs=road["runs"][:1])
        road["objects"][0]["id"] = road["reserves"][0]["owner"] = "other_street"
        # The neighboring street lies at east -12 m in the edited frame.
        grid = dict(self.grid, id="west", origin_lon_lat=[140-12/90000, 35])
        self.scenes["neighbor"] = dict(site=road, grid=grid)
        with self.assertRaisesRegex(ValueError, "reserve"):
            self.resolve()

    def test_same_shell_accepts_arch_and_protects_slope_near_edge(self):
        from traits import companion
        self.scenes = {}
        site = dict(self.builder.example("b_passage"), id=SHOP)
        self.shop = dict(self.builder.example("b_arch_passage"), id=SHOP)
        self.sites[SHOP] = (site, companion(site), self.grid)
        self.assertTrue(self.resolve()[1][SHOP]["passage_checked"])
        kiosk = dict(site, id="kiosk", parts=[dict(site["parts"][0],
                     outer_m=[[8.5, 1], [9.5, 1], [9.5, 11], [8.5, 11]], height_m=4.951)])
        self.sites["kiosk"] = (kiosk, companion(kiosk), self.grid)
        with self.assertRaisesRegex(ValueError, "intersects building kiosk"):
            self.resolve()
        self.shop["anchor_m"][2] = 1
        with self.assertRaisesRegex(ValueError, "physical field"):
            self.resolve()

    def test_transforms_require_equal_scale_and_datum(self):
        second = dict(self.grid, id="east", origin_lon_lat=[140.001, 35])
        grids = {"demo_grid": self.grid, "east": second}
        offset = gate.frames(grids, "demo_grid")["transforms"]["east"]
        self.assertEqual(offset, {"offset_m": [90, 0, 0], "yaw_deg": 0})
        second["meters_per_degree"] = [90001, 110000]
        with self.assertRaisesRegex(ValueError, "Non-rigid"):
            gate.frames(grids, "demo_grid")
        second["elevation"] = "unknown"
        with self.assertRaisesRegex(ValueError, "Incompatible"):
            gate.frames(grids, "demo_grid")


if __name__ == "__main__":
    unittest.main()
