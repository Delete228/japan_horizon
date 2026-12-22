# SPDX-License-Identifier: GPL-3.0-only
"""Local grid, interruption, review and publishing checks on fictional sites."""
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import environment
import production as p
import registry
from review_queue import Queue
from test_environment import area


class GridTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.data = dict(area(), transport_version=1, warnings=[])
        self.data["reconstruction"]["version"] = 1
        site = self.data["features"][0]
        site["attrs"]["floors"] = 3
        site["conflicts"] = {"floors": 7}
        self.center = registry.save(self.root, self.data)
        self.base = p.folder(self.root, "demo")
        self.queue = Queue(self.root, "demo")

    def plan(self, side):
        return p.plan(self.root, "demo", self.center, side)

    def build(self, state):
        return p.finish(self.root, state, self.fail_if_fetch)

    @staticmethod
    def fail_if_fetch(message):
        if message.startswith("Checking source coverage"):
            raise AssertionError("Unexpected provider request")

    def test_grid_lock_and_keys(self):
        cells = self.plan(5)["tiles"]
        self.assertEqual(cells[0]["window"], self.center)
        self.assertEqual(len({t["window"] for t in cells}), 25)
        by_xy = {(t["x"], t["y"]):t["bbox"] for t in cells}
        for (x,y), bounds in by_xy.items():
            if x < 2:
                self.assertEqual(bounds[2], by_xy[x+1, y][0])
            if y < 2:
                self.assertEqual(bounds[3], by_xy[x, y+1][1])
        with self.assertRaises(ValueError):
            self.plan(3)
        with p.lock(self.root):
            with self.assertRaises(ValueError), p.lock(self.root):
                self.fail("Second writer acquired the lock")
        for name in ("../x", ".a", "", "xx/", None):
            with self.assertRaises(ValueError):
                p.folder(self.root, name)
        for side in (True, 0, 2, 6):
            with self.assertRaises(ValueError):
                p.grid(self.data["bbox"], side)

    def test_partial_failure_survives_restart_and_pinned_replay(self):
        state = self.plan(3)
        p.collect(self.root, state, limit=1, progress=self.fail_if_fetch)
        self.assertEqual(state["status"], "partial")
        with self.assertRaises(ValueError):
            self.build(state)
        with patch("serve.area", side_effect=ValueError("offline")):
            p.collect(self.root, self.plan(3), limit=1, progress=self.fail_if_fetch)
        self.assertEqual(self.plan(3)["tiles"][1]["status"], "failed")
        def synthetic(root, bbox, progress, online, persist):
            self.assertFalse(online or persist)
            return dict(area(), bbox=list(bbox), warnings=[])
        with patch("serve.area", side_effect=synthetic) as fetch:
            state = self.build(p.collect(self.root, self.plan(3), progress=self.fail_if_fetch))
            self.assertEqual(fetch.call_count, 8)
        self.assertEqual(state["stats"]["seams"], 12)
        out = self.root/"all_sites"
        summary = p.export_sites(self.root, state, out)
        # These synthetic neighbors deliberately repeat the same site.
        self.assertEqual(summary["tiles"], 9)
        self.assertEqual(summary["sites"], 1)
        files = out/"buildings"/"v1"
        manifest = json.loads((files/"grid.json").read_bytes())
        self.assertEqual(manifest["entries"]["b_0001"]["window"], self.center)
        for sub in ("sites", "traits", "evidence"):
            path, = (files/sub).glob("*.json")
            self.assertEqual(path.stem, "b_0001")
            self.assertEqual(environment.digest(json.loads(path.read_bytes())),
                             manifest["entries"]["b_0001"]["hashes"][sub])
        with self.assertRaises(ValueError):
            p.export_sites(self.root, state, out)
        self.assertEqual(len(registry.recent(self.root)), 1)
        self.assertEqual(p.overview(self.root)["runs"][0]["status"], "ready")
        with patch("serve.area", side_effect=AssertionError), patch("review_tasks.cached", side_effect=AssertionError):
            self.assertEqual(self.build(p.collect(self.root, self.plan(3)))["result"], state["result"])
        tile = state["tiles"][1]
        path = self.base/"objects"/(tile["source"]+".json.gz")
        path.write_bytes(gzip.compress(b"{}"))
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.build(self.plan(3))
        with self.assertRaisesRegex(ValueError, "checksum"):
            p.snapshot(self.root, dict(run="demo", window=tile["window"]))

    def test_reprocess_uses_pinned_sources_and_preserves_the_parent(self):
        original = self.build(p.collect(self.root, self.plan(1), progress=self.fail_if_fetch))
        manifest = (self.base/"manifest.json").read_bytes()
        new = p.reprocess(self.root, "retry", "demo")
        with self.assertRaisesRegex(ValueError, "fresh"):
            p.reprocess(self.root, "retry", "demo")
        with patch("production.acquire_tile", side_effect=AssertionError("Unexpected live source")):
            p.collect(self.root, new, progress=self.fail_if_fetch)
            self.build(new)
        self.assertEqual(new["parent_result"], original["result"])
        self.assertEqual(new["tiles"][0]["original"], original["tiles"][0]["source"])
        self.assertEqual(new["result"], original["result"])
        self.assertEqual((self.base/"manifest.json").read_bytes(), manifest)
        corrupt = p.reprocess(self.root, "broken", "demo")
        corrupt["tiles"][0]["original"] = "b"*64
        p.collect(self.root, corrupt, progress=self.fail_if_fetch)
        self.assertEqual(corrupt["status"], "partial")
        self.assertNotIn("result", corrupt)

    def test_photo_attempts_are_bounded_and_never_repeated_after_pinning(self):
        state = p.collect(self.root, self.plan(1), progress=self.fail_if_fetch)
        with patch("review_tasks.road_previews", return_value=["a", "a", "b", "c"]), \
             patch("context_layers.thumbnail", side_effect=[ValueError("Bad JPEG"), b"ok"]) as fetch:
            p.finish(self.root, state, self.fail_if_fetch, photo_limit=2)
            self.build(state)
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(state["photo_fetch"], dict(eligible=3, attempts=2, fetched=1))

    def test_shifted_doorway_does_not_veto_all_unrelated_sites(self):
        rows = [dict(owner=k, record={}, issues=[], review={}, approach={"edge": 0}) for k in ("a", "b")]
        old = dict(buildings=rows, objects=[])
        new = dict(buildings=[dict(rows[0], approach={"edge": 2}), rows[1]], objects=[{"id": "pole"}])
        with self.assertRaises(p.automatic.UnsafeChange) as error:
            p.validate_changes(old, new, {"a": {}, "b": {}})
        self.assertEqual(error.exception.owners, {"a"})

    def test_two_moved_doors_only_one_changes_the_pole(self):
        rows = [dict(owner=k, record={}, issues=[], review={"use": k}, approach={"edge": 0})
                for k in ("a", "b", "c")]
        old = dict(buildings=rows, objects=[])
        new = dict(buildings=[dict(r, approach={"edge": 1}) for r in rows], objects=[{"id": "pole"}])
        changes = {r["owner"]: r["review"] for r in rows}
        for culprit in ("a", "b"):
            def trial(patches):
                self.assertIn("c", patches)
                return new if culprit in patches else old
            with self.assertRaises(p.automatic.UnsafeChange) as error:
                p.validate_changes(old, new, changes, trial, {"c": changes["c"]})
            self.assertEqual(error.exception.owners, {culprit})

    def test_recheck_only_held_neighbor_proposals(self):
        state = self.build(p.collect(self.root, self.plan(1), progress=self.fail_if_fetch))
        task, = self.queue.automatic_candidates()
        self.queue.settle_automatic([], [(task["id"], task["revision"], task["answer"],
                                          p.review_queue.NEIGHBOR_HOLD)])
        self.assertEqual(self.queue.recheck_neighbors(), 1)
        self.assertEqual(self.queue.recheck_neighbors(), 0)
        self.assertEqual(self.queue.history(task["id"])[0]["event"], "neighbor_recheck")
        self.queue.reject(task["id"], task["revision"], "Explicit veto")
        self.assertEqual(self.queue.recheck_neighbors(), 0)
        self.assertEqual(p.finish(self.root, state, self.fail_if_fetch, True, recheck=True)["reviewed_sites"], 0)

    def test_proposal_approval_apply_revoke(self):
        state = self.build(p.collect(self.root, self.plan(1), progress=self.fail_if_fetch))
        original = state["result"]
        task, = self.queue.list("proposed")
        self.assertEqual(task["code"], "floors")
        self.assertEqual(task["answer"], "outline")
        self.assertIsNone(self.queue.claim("test"))
        draft = p.snapshot(self.root, dict(run="demo", window=self.center))
        edit, = draft["batch"]["proposals"][task["owner"]]
        self.assertEqual((edit["source"], edit["code"], edit["value"]), ("Local rule", "floors", 7))
        self.assertEqual(draft["environment"]["buildings"][0]["record"]["parts"][0]["floors"], 3)
        self.assertEqual(self.build(self.plan(1))["result"], original)
        self.queue.approve(task["id"], task["revision"], "Validated synthetic alternative", "outline")
        published = self.build(self.plan(1))
        self.assertNotEqual(published["result"], original)
        self.assertEqual(published["reviewed_tiles"], 1)
        self.assertEqual(published["changed_sites"], 1)
        view = p.snapshot(self.root, dict(run="demo", window=self.center))
        self.assertFalse(view["online"])
        self.assertEqual(view["batch"]["proposals"], {})
        self.assertEqual(view["batch"]["previous"], {task["owner"]: {"floors": 3}})
        self.assertEqual(p.previous_values(draft["environment"], {task["owner"]: {"floors": {"value": 3}}}), {})
        self.assertEqual(view["features"][0]["attrs"]["floors"], 3)
        row = view["environment"]["buildings"][0]
        self.assertEqual(row["record"]["parts"][0]["floors"], 7)
        self.assertEqual(row["review"]["floors"]["task"], task["id"])
        output = self.root/"approved"
        p.export_sites(self.root, published, output)
        files = output/"buildings"/"v1"
        self.assertEqual(json.loads((files/"sites"/"b_0001.json").read_bytes()), row["record"])
        self.assertEqual(json.loads((files/"traits"/"b_0001.json").read_bytes()), row["traits"])
        self.assertEqual(json.loads((files/"grid.json").read_bytes())["entries"]["b_0001"]["review"],
                         row["review"])
        self.assertEqual(self.build(self.plan(1))["result"], published["result"])
        self.queue.revoke(task["id"], task["revision"], "Restore synthetic original")
        self.assertEqual(self.build(self.plan(1))["result"], original)
        self.assertEqual(self.queue.stats()["budget"]["used"]["calls"], 0)

    def test_qwen_run_settles_rules_unless_propose_only_and_can_be_reversed(self):
        from types import SimpleNamespace
        state = self.build(p.collect(self.root, self.plan(1), progress=self.fail_if_fetch))
        args = SimpleNamespace(mode="resume", run="demo", qwen=5, online=False,
                               image=False, limit=None, propose_only=True)
        with patch("review_worker.dispatch") as send:
            self.assertEqual(p.commands(self.root, args)["result"], state["result"])
            args.propose_only = False
            final = p.commands(self.root, args)
            self.assertTrue(send.call_args.kwargs["qwen"])
        self.assertEqual(final["reviewed_sites"], 1)
        self.assertNotEqual(final["result"], state["result"])
        task, = self.queue.accepted()
        self.assertEqual(self.queue.history(task["id"])[0]["event"], "automatic_approved")
        self.assertEqual(p.finish(self.root, self.plan(1), self.fail_if_fetch, finalize=True)["result"],
                         final["result"])
        self.queue.revoke(task["id"], task["revision"], "Undo synthetic approval")
        self.assertEqual(p.finish(self.root, self.plan(1), self.fail_if_fetch, finalize=True)["result"],
                         state["result"])

    def test_proposal_preview_never_exposes_private_queue_fields(self):
        task = dict(id="test", revision="test", owner="owner", window="center", code="style",
                    question="Which style?", facts={"front_m":5}, choices=["shop_stack", "tile_office", "unknown"],
                    priority=10)
        self.queue.sync([task, dict(task, id="second", code="photo_signs")])
        for key in ("test", "second"):
            held = self.queue.claim("opencode", task_id=key)
            self.queue.submit(held["lease"], "shop_stack", note="Private test note")
        self.assertEqual(self.queue.building_proposals("neighbor"), {})
        item, = self.queue.building_proposals("center")["owner"]
        self.assertEqual(item, dict(id="test", revision="test", code="style", value="shop_stack",
                                    facts={"front_m":5}, source="OpenCode"))
        self.queue.reject("test", "test", "Simulated rejection")
        self.assertEqual(self.queue.building_proposals("center"), {})

    def test_new_geometry_failure_does_not_publish(self):
        self.data["features"][0]["conflicts"] = {"height_m": 5}
        self.data["features"][0]["attrs"]["height_m"] = 12
        registry.save(self.root, self.data)
        original = self.build(p.collect(self.root, self.plan(1), progress=self.fail_if_fetch))
        initial, = self.queue.list("proposed")
        self.queue.reject(initial["id"], initial["revision"], "Test retry", "survey")
        self.queue.retry(initial["id"], initial["revision"], "Request independent review")
        self.build(self.plan(1))
        task = self.queue.claim("test")
        self.queue.submit(task["lease"], "outline")
        self.queue.approve(task["id"], task["revision"], "Exercise validation")
        with self.assertRaisesRegex(ValueError, "site or access"):
            self.build(self.plan(1))
        self.assertEqual(self.plan(1), original)
        with patch("environment.configuration", return_value=dict(environment.DEFAULT, world_key="other")):
            with self.assertRaisesRegex(ValueError, "rules changed"):
                self.build(self.plan(1))
