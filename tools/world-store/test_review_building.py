# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic evidence to reviewed site and back. No provider, model or survey is needed."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import building_records
import environment
from review_queue import Queue
import review_tasks
from test_environment import area


def selection(conflict, **attrs):
    data = dict(area(), window="window_1")
    feature = data["features"][0]
    feature["attrs"].update(usage="401", **attrs)
    feature.update(conflicts=dict(conflict, other="keep"), places=["ground", "shop", "upper"])
    for key, level in (("ground", "0"), ("shop", "1"), ("upper", "6")):
        data["features"].append(dict(kind="place", paths=[[[139.00003, 35.00001]]], world_id=key,
                                     attrs=dict(level=level, shop="books"), within=feature["world_id"]))
    data["environment"] = environment.build(data, environment.DEFAULT)
    tasks = {t["code"]: t for t in review_tasks.candidates(data, {}) if not t["manual"]}
    return data, tasks


class ReviewBuildingTests(unittest.TestCase):
    def test_review_use_and_floors_rebuilds_occupancy_and_traits(self):
        data, tasks = selection(dict(floors=7), building="retail", floors=3)
        original = deepcopy(data)
        before, = data["environment"]["buildings"]
        self.assertIn("POI above roof", before["issues"])
        self.assertEqual(before["record"]["style"], "tile_office")
        with TemporaryDirectory() as temp:
            queue = Queue(Path(temp), "grid")
            queue.sync(tasks.values())
            for field, answer in (("use", "retail"), ("floors", "outline")):
                task = tasks[field]
                job = queue.claim("test", task_id=task["id"], revision=task["revision"])
                queue.submit(job["lease"], answer)
                self.assertNotIn(field, review_tasks.patches(queue.accepted(), tasks.values()).get("b_0001", {}))
                queue.approve(task["id"], task["revision"], "Synthetic review", answer)
            patches = review_tasks.patches(queue.accepted(), tasks.values())
            draft = environment.build(data, environment.DEFAULT, patches)
            self.assertEqual(draft["review_sha256"], environment.digest(patches))
            self.assertEqual(draft["inputs"], data["environment"]["inputs"])
            row, = draft["buildings"]
            self.assertEqual(row["review"], patches[row["owner"]])
            self.assertEqual(row["issues"], ["Source disagreement on other"])
            self.assertNotEqual(row["base_sha256"], before["base_sha256"])
            self.assertNotIn("review", row["record"])
            self.assertEqual(row["record"]["style"], "shop_stack")
            self.assertEqual(row["record"]["use"], "retail")
            self.assertEqual(row["record"]["parts"][0]["floors"], 7)
            self.assertEqual(row["traits"]["context"]["top_use"], "retail")
            self.assertEqual(row["evidence"]["parts.main.floors"][-1]["record"], tasks["floors"]["id"])
            self.assertEqual(row["evidence"]["use"][-1]["state"], "authored")
            building_records.validate(row["record"])
            for task in tasks.values():
                queue.revoke(task["id"], task["revision"], "Restore source")
            remaining = review_tasks.patches(queue.accepted(), tasks.values())
            restored = environment.build(data, environment.DEFAULT, remaining)
            self.assertEqual(restored, data["environment"])
            self.assertEqual(original, data)

    def test_height_and_facade_change_keeps_office_use(self):
        data, tasks = selection(dict(height_m=24.3), height_m=45)
        answers = [dict(tasks["height_m"], answer="outline", status="accepted"),
                   dict(tasks["style"], answer="shop_stack", status="accepted")]
        reviews = review_tasks.patches(answers, tasks.values())
        draft = environment.build(data, environment.DEFAULT, reviews)
        row, = draft["buildings"]
        self.assertEqual(row["record"]["parts"][0]["height_m"], 24.3)
        self.assertEqual(row["record"]["style"], "shop_stack")
        self.assertEqual(row["record"]["use"], "office")
        self.assertEqual(row["evidence"]["style"][-1]["record"], tasks["style"]["id"])
        self.assertNotIn("Source disagreement on height_m", row["issues"])
        self.assertEqual(row["approach"]["entrance_m"], building_records.entrance(row["record"]))
        self.assertEqual(draft, environment.build(data, environment.DEFAULT, reviews))
        building_records.validate(row["record"])
        changed = [dict(t, revision="0"*64) for t in tasks.values()]
        self.assertEqual(review_tasks.patches(answers, changed), {})
        self.assertEqual(environment.build(data, environment.DEFAULT, {"other": reviews[row["owner"]]}),
                         data["environment"])

    def test_an_approved_choice_still_has_to_fit_the_geometry(self):
        data, tasks = selection(dict(height_m=10))
        rejected = dict(tasks["height_m"], answer="outline", status="accepted")
        patches = review_tasks.patches([rejected], tasks.values())
        draft = environment.build(data, environment.DEFAULT, patches)
        row, = draft["buildings"]
        self.assertIsNone(row["record"])
        self.assertEqual(row["review"], patches["b_0001"])
        self.assertIn("Insufficient measured height for the story count", row["issues"])
        self.assertEqual(draft["stats"]["unresolved"], 1)

    def test_invalid_and_protected_changes_fail_closed(self):
        data, tasks = selection(dict(floors=7), floors=3)
        task = tasks["floors"]
        reviews = review_tasks.patches([dict(task, answer="survey", status="accepted")], tasks.values())
        owner = task["owner"]
        baseline = environment.build(data, environment.DEFAULT, reviews)["buildings"][0]
        self.assertEqual(baseline["record"]["parts"][0]["floors"], 3)
        self.assertNotIn("Source disagreement on floors", baseline["issues"])
        change = reviews[owner]["floors"]
        for field, value in (("use", "unknown"), ("style", "unlisted"), ("height_m", -1), ("height_m", 9.9999),
                             ("floors", 201), ("floors", True), ("floors", 2.5), ("id", "other")):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                environment.build(data, environment.DEFAULT, {owner: {field: dict(change, value=value)}})
        for bad in (dict(change, revision="old"), dict(change, task="wrong"), dict(change, extra=1), None):
            with self.assertRaises(ValueError):
                environment.build(data, environment.DEFAULT, {owner: {"floors": bad}})
        edit = dict(base_sha256=baseline["base_sha256"], reason="Directed facade", style="glass_office")
        with self.assertRaisesRegex(ValueError, "explicit site direction"):
            environment.build(data, dict(environment.DEFAULT, sites={owner: edit}), reviews)
        data["features"][0]["identity_review"] = "other"
        with self.assertRaisesRegex(ValueError, "confirmed building identity"):
            environment.build(data, environment.DEFAULT, reviews)


if __name__ == "__main__":
    unittest.main()
