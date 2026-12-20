# SPDX-License-Identifier: GPL-3.0-only
"""End-to-end desktop scene publication against one invented street and a track."""
from contextlib import redirect_stderr
from copy import deepcopy
from io import StringIO
from hashlib import sha256
import json
from pathlib import Path
import sys
from unittest.mock import patch
import unittest

import authoring
import production as p
import studio_store as store
from test_authoring import Grid, STUDIO
from world_store import encode


@unittest.skipUnless(STUDIO and sys.version_info >= (3, 11), "Set JH_STUDIO_ROOT with Python 3.11+")
class SceneLifecycle(Grid):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(setattr, sys, "path", sys.path.copy())
        cls.studio = authoring.open_studio(Path(STUDIO))

    def setUp(self):
        super().setUp()
        from project_inputs import GUIDE
        site = json.loads((GUIDE/"scenes/v1/sites/s_underpass.json").read_bytes())
        site["grid"] = self.grid["id"]
        # The pilot house sits at the origin. Move the entire fixture east of it.
        for port in site["ports"]:
            port["at_m"][0] += 80
        for point in site["reserves"][0]["outer_m"]:
            point[0] += 80
        self.key = site["id"]
        self.row = dict(window=self.window, grid=self.grid, site=site,
                        sources=["railway", "street"], external_ports=["east", "north", "south", "west"],
                        coverage={self.window: {"rail": [0], "road": [1]}}, child_sources={"track": "railway"})
        self.project = self.root/"project"

    def preview(self):
        with patch("map_scenes.prepare", return_value=({self.key: self.row}, {"scenes": 1})):
            return authoring.compile_models(self.root, self.state, self.studio, [])

    def run_studio(self, command, *args):
        return self.command("--studio", STUDIO, command, "--project", str(self.project), *args)

    def rejected(self, reason, action, *args):
        error = StringIO()
        with redirect_stderr(error), self.assertRaises(SystemExit):
            action(*args)
        self.assertIn(reason, error.getvalue())

    def edit(self, station):
        site = deepcopy(self.row["site"])
        site["objects"][2]["build"]["params"]["piers"][0][0] = station
        raw = (self.project/"context/scenes/v1/sites/s_underpass.json").read_bytes()
        edit = dict(id=self.key, base_sha256=sha256(raw).hexdigest(),
                    replacement=site, reason="Review the western pier")
        (self.project/"scenes/v1/edits/s_underpass.json").write_text(encode(edit))
        self.run_studio("pin")

    def test_full_export_and_bounded_project_use_identical_scene_files(self):
        built = self.preview()
        self.assertEqual((built["scenes"], built["children"]), (1, 3))
        self.assertEqual(self.command("scenes")["report"], {"scenes": 1, "flagged_scenes": 0})
        target = self.root/"export"
        self.assertEqual(p.export_sites(self.root, self.state, target)["scenes"], 1)
        project = self.run_studio("init", "--id", "study", "--scene", self.key)
        self.assertEqual((project["members"], project["scenes"]), (0, 1))
        name = "scenes/v1/sites/s_underpass.json"
        self.assertEqual((self.project/"context"/name).read_bytes(), (target/name).read_bytes())
        self.assertEqual(json.loads((self.project/"context/buildings/v1/grid.json").read_bytes())["entries"], {})
        self.edit(8)
        from district import assemble
        _, _, groups = assemble([self.project], self.project/"context", self.studio[3])
        self.assertEqual(groups[self.key]["objects"]["viaduct"]["params"]["piers"][0][0], 8)

    def test_activation_covers_all_distances_and_rejects_unsafe_pier(self):
        first = self.preview()
        studio = lambda: self.snapshot()["batch"]["studio"]
        original = studio()["scenes"][self.key]
        self.assertEqual(original["coverage"], self.row["coverage"])
        self.assertEqual(original["objects"]["track"]["origin"][2], 13)
        self.run_studio("init", "--id", "study", "--scene", self.key)
        self.edit(20)
        self.rejected("reserve", self.run_studio, "stage")
        self.assertEqual(self.command("status")["active"], first["revision"])
        self.edit(8)
        staged = self.run_studio("stage")
        self.assertFalse(studio()["authoredScenes"])
        out = self.root/"bundle"
        self.command("bundle", "--revision", staged["revision"], "--output", str(out))
        self.command("activate", "--revision", staged["revision"])
        changed = studio()["authoredScenes"][self.key]
        self.assertEqual(changed["project"], "study")
        self.assertEqual(studio()["scenes"][self.key], original)
        folder = out/"scenes"/self.key
        links = json.loads((folder/"resolved.json").read_bytes())["objects"]
        for uid, model in changed["objects"].items():
            record = (folder/links[uid]["file"]).read_bytes()
            self.assertEqual(sha256(record).hexdigest(), links[uid]["sha256"])
            for level in ("near", "mid", "far"):
                glb = (folder/"objects"/uid/(level+".glb")).read_bytes()
                self.assertEqual(sha256(glb).hexdigest(), model[level])
        self.assertNotEqual(original["objects"]["viaduct"]["near"], changed["objects"]["viaduct"]["near"])
        self.command("rollback")
        self.assertFalse(studio()["authoredScenes"])
        store.asset(self.root, changed["objects"]["viaduct"]["near"], "glb").write_bytes(b"bad")
        self.rejected("checksum", self.command, "activate", "--revision", staged["revision"])
        self.assertEqual(self.command("status")["active"], first["revision"])

    def test_standalone_structure_in_an_empty_window_and_recheck_cached_bytes(self):
        with patch("authoring.buildings", return_value=[]):
            result = self.preview()
            self.assertEqual(result["models"], 0)
            self.assertEqual(self.command("scenes")["report"]["flagged_scenes"], 0)
            self.assertEqual(store.status(self.root, self.state)["scenes"], 1)
            entry = self.snapshot()["batch"]["studio"]["scenes"][self.key]
            store.asset(self.root, entry["objects"]["track"]["mid"], "glb").write_bytes(b"damaged")
            with self.assertRaisesRegex(ValueError, "checksum"):
                store.switch(self.root, self.state, result["revision"])

    def test_previous_overlap_remains_visible_but_stops_new_construction(self):
        # The unlisted house is no longer clear of the reserve. A standalone scene
        # still passes the kit, while the district gate must flag the conflict.
        for port in self.row["site"]["ports"]:
            port["at_m"][0] -= 80
        for point in self.row["site"]["reserves"][0]["outer_m"]:
            point[0] -= 80
        first = self.preview()
        scan = self.command("scenes")
        self.assertEqual(scan["report"]["flagged_scenes"], 1)
        checks = scan["scenes"][self.key]["checks"]
        self.assertIn(self.uid, checks[0])
        self.assertEqual(self.snapshot()["batch"]["studio"]["scenes"][self.key]["checks"], checks)
        self.run_studio("init", "--id", "study", "--scene", self.key)
        self.edit(8)
        self.rejected(self.uid, self.run_studio, "stage")
        self.assertEqual(self.command("status")["active"], first["revision"])

    def test_unlisted_scene_blocks_pin_and_partial_preview_never_publishes(self):
        built = self.preview()
        self.run_studio("init", "--id", "study", "--scene", self.key)
        extra = self.project/"scenes/v1/edits/unlisted.json"
        extra.write_text("{}")
        self.rejected("Unlisted", self.run_studio, "pin")
        self.row["site"]["ports"][0]["width_m"] = -2
        with self.assertRaises(ValueError):
            self.preview()
        self.assertEqual(self.command("status")["active"], built["revision"])


if __name__ == "__main__":
    unittest.main()
