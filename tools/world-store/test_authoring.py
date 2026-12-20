# SPDX-License-Identifier: GPL-3.0-only
"""Offline authoring and Studio preview checks on a fictional one-window run."""
from contextlib import redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import authoring
import environment
import production as p
import registry
import studio_store as store
from test_environment import area
from world_store import encode


class Grid(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        data = dict(area(), transport_version=1, warnings=[])
        data["reconstruction"]["version"] = 1
        self.window = registry.save(self.root, data)
        with patch("serve.area", side_effect=AssertionError("Unexpected provider request")):
            plan = p.plan(self.root, "demo", self.window, 1)
            self.state = p.finish(self.root, p.collect(self.root, plan, progress=self.quiet), self.quiet)
        self.base = p.folder(self.root, "demo")
        self.folder = store.store(self.root, self.state)
        (self.uid, self.site, self.traits, self.grid), = authoring.buildings(self.root, self.state)

    @staticmethod
    def quiet(message):
        pass

    def snapshot(self):
        return p.snapshot(self.root, dict(run="demo", window=self.window))

    def command(self, *argv):
        output = StringIO()
        with patch.object(sys, "argv", ["authoring", "--store", str(self.root), "--run", "demo", *argv]), \
                redirect_stdout(output):
            authoring.main()
        return json.loads(output.getvalue())


class PreviewTests(Grid):
    def test_immutable_asset_digest_and_request_fields(self):
        data = b"synthetic"
        key = store.put(self.root, data, "glb")
        request = dict(digest=key, kind="glb")
        self.assertEqual(store.serve(self.root, request), data)
        for bad in ("../other", "a"*63, "a"*65, "A"*64, "x"*64, key+"\n", None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                store.asset(self.root, bad, "glb")
        for bad in (dict(request, path="other"), dict(request, kind="json"), {}):
            with self.assertRaises(ValueError):
                store.serve(self.root, bad)
        store.asset(self.root, key, "glb").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "checksum"):
            store.serve(self.root, request)
        with self.assertRaisesRegex(ValueError, "Corrupt"):
            store.put(self.root, data, "glb")

    def test_owner_must_match_final_traits_and_source(self):
        result = p.read(self.base, self.state["result"])
        env = self.snapshot()["environment"]
        env["buildings"][0]["traits"]["id"] = "other"
        result["environments"][self.window] = p.pin(self.base, env)
        state = dict(self.state, result=p.pin(self.base, result))
        with self.assertRaisesRegex(ValueError, "identity"):
            list(authoring.buildings(self.root, state))
        result["sources"][self.window] = "0"*64
        state = dict(self.state, result=p.pin(self.base, result))
        with self.assertRaisesRegex(ValueError, "Grid changed"):
            list(authoring.buildings(self.root, state))

    def test_revisions_are_bound_to_the_result_and_their_base(self):
        build = dict(schema="jh.studio_preview.v1", result=self.state["result"],
                     models={}, textures={}, projects={}, kit_revision=1, studio_sha256="1"*64)
        base = p.pin(self.folder, build)
        current = store.switch(self.root, self.state, base)
        self.assertEqual(current, self.command("status"))
        for wrong in (dict(build, result="0"*64), dict(build, base="0"*64)):
            with self.assertRaises(ValueError):
                store.switch(self.root, self.state, p.pin(self.folder, wrong))
        self.assertEqual(self.command("status"), current)

    def test_physical_fields_cannot_be_edited_as_decoration(self):
        for key in ("anchor_m", "yaw_deg", "parts", "obstacles", "projections", "sockets",
                    "movements", "surfaces", "bounds_m", "grid"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                authoring.check_fit({key: "old"}, {key: "new"})


STUDIO = os.getenv("JH_STUDIO_ROOT")


@unittest.skipUnless(STUDIO and sys.version_info >= (3, 11), "Set JH_STUDIO_ROOT with Python 3.11+")
class StudioTests(Grid):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(setattr, sys, "path", sys.path.copy())
        cls.studio = authoring.open_studio(Path(STUDIO))

    def project(self, name="shop", bbox=None):
        path = self.root/name
        args = SimpleNamespace(id=name, project=path, site=None if bbox else [self.uid], bbox=bbox)
        result = authoring.init(self.root, self.state, self.studio, args)
        self.assertEqual(result["members"], 1)
        replacement, companion = deepcopy(self.site), deepcopy(self.traits)
        replacement["generation_key"] = "shop_study"
        replacement["appearance"]["wall_color"] = "#2255EE"
        companion["values"]["facade.wall_color"] = "#2255EE"
        companion["origins"]["authored"] = ["facade.wall_color"]
        edit = dict(id=self.uid, base_sha256=environment.digest(self.site),
                    reason="Try a cooler wall color", replacement=replacement)
        self.file(path, "edits").write_bytes(encode(edit).encode())
        self.file(path, "traits").write_bytes(encode(companion).encode())
        return path

    def file(self, path, folder):
        return path/"buildings"/"v1"/folder/(self.uid+".json")

    def pin(self, path, refresh=True):
        return authoring.project_files(path, self.studio[2], self.studio[3], refresh=refresh)

    def compile(self, *projects):
        return authoring.compile_models(self.root, self.state, self.studio, projects)

    def test_real_glbs_from_map_staging_activation_and_rollback(self):
        preview = self.compile()
        self.assertEqual((preview["models"], preview["active"]), (1, True))
        parallel = authoring.compile_models(self.root, self.state, self.studio, [], jobs=2)
        self.assertEqual(parallel["revision"], preview["revision"])
        self.assertEqual(parallel["reused"], 1)
        self.assertEqual(p.status(self.root, self.state)["studio"],
                         dict(total=1, completed=1, reused=1, published=True))
        generated = self.snapshot()["batch"]["studio"]
        model = generated["generated"][self.uid]
        for lod in ("near", "mid", "far"):
            data = store.serve(self.root, dict(kind="glb", digest=model[lod]))
            self.assertEqual(data[:4], b"glTF")
            self.assertEqual(int.from_bytes(data[8:12], "little"), len(data))
        image = next(iter(generated["textures"].values()))
        self.assertTrue(store.serve(self.root, dict(kind="png", digest=image)).startswith(b"\x89PNG"))
        project = self.project(bbox=area()["bbox"])
        self.assertEqual((project/"context"/"buildings"/"v1"/"sites"/(self.uid+".json")).read_bytes(),
                         encode(self.site).encode())
        self.pin(project)
        edit = self.compile(project)
        output = self.root/"staged"
        summary = self.command("bundle", "--revision", edit["revision"], "--output", str(output))
        self.assertEqual(summary["models"], 1)
        bundled = json.loads((output/"build.json").read_bytes())
        self.assertEqual(environment.digest(bundled), edit["revision"])
        self.assertEqual(sha256((output/"buildings"/self.uid/"near.glb").read_bytes()).hexdigest(),
                         bundled["models"][self.uid]["near"])
        self.assertFalse(edit["active"])
        self.assertEqual(self.compile(project)["revision"], edit["revision"])
        self.assertEqual(self.snapshot()["batch"]["studio"], generated)
        self.command("activate", "--revision", edit["revision"])
        before = self.snapshot()
        active = before["batch"]["studio"]
        self.assertEqual(active["generated"], generated["generated"])
        overlay = active["authored"][self.uid]
        self.assertEqual(overlay["project"], "shop")
        self.assertNotEqual(overlay["near"], model["near"])
        self.assertEqual(p.read(self.root/"automation"/"studio", overlay["resolved"])["generation_key"], "shop_study")
        traits = p.read(self.root/"automation"/"studio", overlay["traits"])
        self.assertEqual(traits["values"]["facade.wall_color"], "#2255EE")
        self.assertEqual(before["environment"]["buildings"][0]["record"], self.site)
        self.assertEqual(self.command("rollback")["active"], preview["revision"])
        self.assertEqual(self.snapshot()["batch"]["studio"], generated)
        store.asset(self.root, overlay["near"], "glb").write_bytes(b"damaged")
        with self.assertRaisesRegex(ValueError, "checksum"):
            store.switch(self.root, self.state, edit["revision"])
        self.assertEqual(self.snapshot()["batch"]["studio"], generated)

    def test_generation_command_runs_studio_offline(self):
        argv = ["--store", str(self.root), "--run", "fresh", "reprocess", "--from-run", "demo",
                "--studio", STUDIO, "--focus", self.uid]
        out = StringIO()
        with redirect_stdout(out), patch("review_worker.dispatch", side_effect=AssertionError):
            p.main(argv)
        built = json.loads(out.getvalue())
        self.assertTrue(built["studio"]["published"])
        self.assertEqual(built["studio"]["completed"], 1)
        self.assertEqual(p.snapshot(self.root, {"run": "fresh", "window": self.window})
                         ["batch"]["studio"]["focus"], self.uid)

    def test_pin_requires_listed_files_matching_ids_and_exact_bytes(self):
        project = self.project()
        with self.assertRaisesRegex(ValueError, "Unpinned"):
            self.pin(project, refresh=False)
        obj, _ = self.pin(project)
        file = self.file(project, "edits")
        raw = file.read_bytes()
        self.assertEqual(obj["buildings"][self.uid]["edit_sha256"], sha256(raw).hexdigest())
        file.write_bytes(raw+b"\n")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.pin(project, refresh=False)
        source = json.loads(raw)
        other = dict(self.site, id="other")
        for invalid in (dict(source, id="other"), dict(source, replacement=other),
                        dict(source, replacement=[]), dict(source, base_sha256="f"*64)):
            file.write_bytes(encode(invalid).encode())
            with self.assertRaises(ValueError):
                self.pin(project)
        file.write_bytes(raw)
        file.with_name("unlisted.json").write_bytes(raw)
        with self.assertRaisesRegex(ValueError, "Unlisted"):
            self.pin(project)
        self.assertEqual(json.loads((project/"project.json").read_bytes()), obj)

    def test_conflicting_projects_stale_bases_and_physical_replacement(self):
        self.compile()
        current = self.command("status")
        a, b = self.project("shop"), self.project("street")
        self.pin(a)
        self.pin(b)
        with self.assertRaisesRegex(ValueError, "claimed by"):
            self.compile(a, b)
        manifest = b/"project.json"
        data = json.loads(manifest.read_bytes())
        data["buildings"][self.uid]["traits_sha256"] = "f"*64
        manifest.write_bytes(encode(data).encode())
        with self.assertRaisesRegex(ValueError, "Stale project"):
            self.compile(b)
        file = self.file(a, "edits")
        edit = json.loads(file.read_bytes())
        edit["replacement"]["parts"][0]["outer_m"][2][1] += 1
        file.write_bytes(encode(edit).encode())
        self.pin(a)
        with self.assertRaisesRegex(ValueError, "physical field"):
            self.compile(a)
        self.assertEqual(self.command("status"), current)


if __name__ == "__main__":
    unittest.main()
