# SPDX-License-Identifier: GPL-3.0-only
"""Regression checks for bounded review, using synthetic evidence and simulated Qwen."""
from contextlib import closing
from copy import deepcopy
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import automatic
import building_records
import context_layers
import review_policy
from review_queue import Queue
import review_tasks
import review_worker
from test_review_tasks import questions, tile


def frontage(width, upper=None, current="tile_office"):
    data = tile()
    row = data["environment"]["buildings"][0]
    row["record"]["style"] = current
    row["traits"]["context"]["front_m"] = width
    if upper:
        row["record"]["parts"][0]["occupancy"].append({"from": 2, "to": 2, "use": upper})
    return questions(data)["style"]


class EfficientReviewTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.q = Queue(self.root, "first")
        settings = patch.dict(os.environ, JH_REVIEW_OPENCODE_MODEL="mock/qwen-demo", JH_REVIEW_BRIEF="0")
        settings.start()
        self.addCleanup(settings.stop)

    def answer(self, q, value, image=False):
        endpoint = SimpleNamespace(model="mock/qwen-demo", brief=False,
                                   post=lambda *_: dict(choices=[dict(message=dict(content=value))]))
        item = review_worker.claim(q, self.root, "qwen", image=image)
        return review_worker.request_one(q, endpoint, item)

    def test_repeated_unsupported_use_stays_deferred_without_repeating_inference(self):
        task = review_tasks.question("window", "building", "use",
                                     dict(upper=["food", "retail"], ground="retail", levels=4, known_levels=3),
                                     55, "Choose the use", ["office", "retail", "mixed"])
        self.q.sync([task], suggest=True)
        self.answer(self.q, "retail")
        automatic.decide(self.root, self.q, [task], set(), lambda edits: self.assertFalse(edits))
        self.assertEqual(self.q.get(task["id"])["reason"], review_policy.USE_CONFLICT)
        second = Queue(self.root, "second")
        second.sync([task], suggest=True)
        self.assertEqual(second.stats()["efficiency"]["cached_holds"], 1)
        self.assertEqual(second.get(task["id"])["status"], "deferred")
        self.assertFalse(second.accepted())
        self.assertFalse(second.automatic_candidates())
        second.retry(task["id"], task["revision"], "Reconsider use")
        second.sync([task], suggest=True)
        self.assertEqual(second.get(task["id"])["status"], "pending")

    def test_only_unambiguous_styles_are_proposed_and_checked(self):
        for width, upper, style, expected in ((7.99, None, "tile_office", "shop_stack"),
                                               (8, None, "tile_office", "tile_office"),
                                               (11, "office", "glass_office", "glass_office")):
            task = frontage(width, upper, style)
            queue = Queue(self.root, str(width))
            info = queue.sync([task], suggest=True)
            self.assertEqual(info["efficiency"]["rule_hits"], 1)
            self.assertIsNone(queue.claim("qwen"))
            result = automatic.decide(self.root, queue, [task], set(), dict)
            self.assertEqual(result["site"]["style"]["value"], expected)
            self.assertEqual(queue.stats()["budget"]["used"]["calls"], 0)
        ambiguous = frontage(8, "food")
        self.assertIsNone(review_policy.facade(ambiguous))
        self.assertIsNone(review_policy.facade(frontage(0)))
        self.assertIsNone(review_policy.facade(dict(ambiguous, choices=["unknown", "shop_stack"])))
        with patch.dict(building_records.STYLES):
            del building_records.STYLES["shop_stack"]
            self.assertNotIn("style", questions(tile()))
        self.q.sync([frontage(7)], suggest=True)
        automatic.decide(self.root, self.q, [frontage(7)], {"site"}, dict)
        self.assertEqual(self.q.get(frontage(7)["id"])["status"], "deferred")

    def test_veto_disables_only_the_affected_class_across_owners(self):
        first = frontage(7)
        second = dict(frontage(6), owner="different", id="second")
        other = dict(frontage(9), owner="broad", id="other")
        self.q.sync([first], suggest=True)
        q = Queue(self.root, "other")
        q.sync([second, other], suggest=True)
        self.assertEqual(len(q.automatic_candidates()), 2)
        self.q.reject(first["id"], first["revision"], "Incorrect frontage rule")
        self.assertEqual([t["id"] for t in q.automatic_candidates()], ["other"])
        q.sync([second, other], suggest=True)
        self.assertEqual(q.get("second")["status"], "pending")
        self.assertEqual(q.get("other")["status"], "proposed")

    def test_profile_bound_reuse_and_revocation_across_runs(self):
        t = frontage(9, "food")
        self.q.sync([t], suggest=True)
        self.assertEqual(self.answer(self.q, "shop_stack")["status"], "proposed")
        self.assertNotIn("mock/qwen", str(self.q.history()))
        for phase in ("proposed", "accepted"):
            if phase == "accepted":
                reference = automatic.decide(self.root, self.q, [t], set(), dict)
            q = Queue(self.root, phase)
            q.sync([dict(t, window="another")], suggest=True)
            self.assertEqual(q.stats()["efficiency"]["cache_hits"], int(phase == "accepted"))
        self.assertEqual(q.automatic_candidates()[0]["origin"], "cache")
        self.assertEqual(automatic.decide(self.root, q, [t], set(), dict), reference)
        q.sync([t], suggest=True)
        self.assertEqual(q.stats()["efficiency"]["cache_hits"], 1)
        self.assertEqual(q.stats()["budget"]["used"]["calls"], 0)
        self.assertEqual(self.q.stats()["efficiency"]["unique_calls"], 1)
        for i, change in enumerate((dict(owner="elsewhere"), dict(revision="new"),
                                    dict(question="Another question?"), dict(facts={"other": 1}))):
            item = dict(t, **change)
            info = Queue(self.root, "edit"+str(i)).sync([item], suggest=True)
            self.assertEqual(info["efficiency"]["cache_hits"], 0)
        for i, change in enumerate((dict(JH_REVIEW_BRIEF="1"), dict(JH_REVIEW_OPENCODE_MODEL="mock/qwen-next"),
                                    dict(JH_REVIEW_MODEL_REVISION="new-weights"))):
            with patch.dict(os.environ, **change):
                self.assertEqual(Queue(self.root, "model"+str(i)).sync([t], suggest=True)["counts"]["pending"], 1)
        waiting = Queue(self.root, "waiting")
        waiting.sync([t], suggest=True)
        self.q.revoke(t["id"], t["revision"], "Evidence withdrawn")
        self.assertEqual(self.q.stats()["efficiency"]["reversals"], 1)
        self.assertFalse(waiting.automatic_candidates())
        with self.assertRaises(ValueError):
            waiting.settle_automatic([(t["id"], t["revision"], "shop_stack", "Stale")], [])
        self.assertEqual(waiting.sync([t], suggest=True)["counts"]["deferred"], 1)
        self.assertEqual(Queue(self.root, "later").sync([t], suggest=True)["counts"]["deferred"], 1)

    def test_qwen_abstention_reuses_the_original_once_and_allows_explicit_retry(self):
        t = frontage(9, "food")
        self.q.sync([t], suggest=True)
        self.answer(self.q, "unknown")
        original = self.q.history(t["id"])[0]["seq"]
        for name in ("copy", "another_copy"):
            q = Queue(self.root, name)
            q.sync([dict(t, window="elsewhere")], suggest=True)
            info = q.sync([t], suggest=True)
            self.assertEqual(info["efficiency"]["cached_unknown"], 1)
            self.assertEqual(info["efficiency"]["cache_hits"], 0)
            self.assertEqual(info["efficiency"]["abstentions"], 0)
            self.assertEqual(info["budget"]["used"], dict(calls=0, tokens=0, images=0))
            self.assertEqual(q.history(t["id"])[0]["submission_seq"], original)
            self.assertEqual(q.get(t["id"])["answer"], "unknown")
            self.assertEqual(info["counts"]["deferred"], 1)
            self.assertIsNone(q.claim("qwen"))
            self.assertFalse(q.automatic_candidates())
            self.assertFalse(q.accepted())
        q.retry(t["id"], t["revision"], "Check with the reviewer")
        self.assertEqual(q.sync([t], suggest=True)["counts"]["pending"], 1)
        self.q.retry(t["id"], t["revision"], "Withdraw the original abstention")
        self.assertEqual(Queue(self.root, "fresh").sync([t], suggest=True)["counts"]["pending"], 1)

    def test_abstention_requires_exact_evidence_profile_and_image_count(self):
        t = frontage(10, "food")
        self.q.sync([t], suggest=True)
        self.answer(self.q, "unknown")
        with patch.dict(os.environ, JH_REVIEW_MODEL_REVISION="new"):
            self.assertEqual(Queue(self.root, "new").sync([t], suggest=True)["counts"]["pending"], 1)
        changed = dict(t, owner="other")
        self.assertEqual(Queue(self.root, "other").sync([changed], suggest=True)["counts"]["pending"], 1)
        image = dict(t, photo={"sha256":"0"*64}, revision="with-photo")
        self.q.sync([image])
        self.answer(self.q, "unknown", image=False)
        self.assertEqual(Queue(self.root, "visual").sync([image], suggest=True)["counts"]["pending"], 1)
        for worker in ("mcp", "opencode", "qwen"):
            unverified = dict(t, revision=worker)
            self.q.sync([unverified])
            self.q.submit(self.q.claim(worker)["lease"], "unknown")
            info = Queue(self.root, worker).sync([unverified], suggest=True)
            self.assertEqual(info["counts"]["pending"], 1)

    def test_abstention_cannot_override_a_rule_approval_or_veto(self):
        routine = frontage(7)
        self.q.sync([routine])
        self.answer(self.q, "unknown")
        self.assertEqual(Queue(self.root, "rule").sync([routine], suggest=True)["efficiency"]["rule_hits"], 1)
        t = frontage(12, "food")
        self.q.sync([t])
        self.answer(self.q, "unknown")
        verified = Queue(self.root, "verified")
        verified.sync([t])
        self.answer(verified, "shop_stack")
        automatic.decide(self.root, verified, [t], set(), dict)
        q = Queue(self.root, "copy")
        q.sync([t], suggest=True)
        self.assertEqual(q.automatic_candidates()[0]["answer"], "shop_stack")
        human = Queue(self.root, "human")
        human.sync([t])
        human.submit(human.claim("local")["lease"], "tile_office")
        human.approve(t["id"], t["revision"], "Verified individually")
        q = Queue(self.root, "priority")
        q.sync([t], suggest=True)
        self.assertEqual(q.automatic_candidates()[0]["answer"], "tile_office")
        human.revoke(t["id"], t["revision"], "Conflicting sources")
        blocked = Queue(self.root, "vetoed")
        info = blocked.sync([t], suggest=True)
        self.assertEqual(info["efficiency"]["cached_unknown"], 0)
        self.assertEqual(blocked.history(t["id"])[0]["event"], "decision_conflict")

    def test_site_revision_includes_district_and_exact_tenant_levels(self):
        data = tile()
        record = data["environment"]["buildings"][0]["record"]
        level = {"from": 2, "to": 2, "use": "food"}
        occupancy = record["parts"][0]["occupancy"]
        occupancy.append(level)
        original = questions(data)["style"]
        occupancy.reverse()
        self.assertEqual(questions(data)["style"]["revision"], original["revision"])
        level.update({"from": 3, "to": 3})
        moved = questions(data)["style"]
        self.assertEqual(moved["facts"], original["facts"])
        self.assertNotEqual(moved["revision"], original["revision"])
        record["district"] = "old_town"
        self.assertNotEqual(questions(data)["style"]["revision"], moved["revision"])

    def test_human_override_beats_qwen_and_conflicting_human_decisions_block_reuse(self):
        t = frontage(9, "food")
        waiting = Queue(self.root, "waiting")
        waiting.sync([t], suggest=True)
        self.q.sync([t], suggest=True)
        self.answer(self.q, "shop_stack")
        automatic.decide(self.root, self.q, [t], set(), dict)
        self.assertEqual(waiting.sync([t], suggest=True)["efficiency"]["cache_hits"], 1)
        for run, answer in (("human", "tile_office"), ("second", "shop_stack")):
            q = Queue(self.root, run)
            q.sync([t])
            q.submit(q.claim("local")["lease"], answer)
            q.approve(t["id"], t["revision"], "Independent review")
            self.assertFalse(waiting.automatic_candidates())
            info = Queue(self.root, run+"_next")
            info.sync([t], suggest=True)
            if run == "human":
                self.assertEqual(info.automatic_candidates()[0]["answer"], "tile_office")
                self.assertEqual(info.stats()["budget"]["used"]["calls"], 0)
            else:
                self.assertEqual(info.get(t["id"])["status"], "deferred")
                self.assertIsNone(info.claim("qwen"))

    def test_human_veto_cannot_be_undone_by_a_rule_or_automatic_resync(self):
        t = frontage(5)
        self.q.sync([t], suggest=True)
        self.q.reject(t["id"], t["revision"], "Wrong facade")
        other = Queue(self.root, "later")
        self.assertEqual(other.sync([t], suggest=True)["counts"]["deferred"], 1)
        self.q.retry(t["id"], t["revision"], "Direct reassessment")
        self.assertEqual(self.q.sync([t], suggest=True)["counts"]["pending"], 1)

    def test_legacy_or_unverified_submissions_are_not_cache_sources(self):
        t = frontage(9, "retail")
        self.q.sync([t])
        self.q.submit(self.q.claim("qwen")["lease"], "shop_stack")
        automatic.decide(self.root, self.q, [t], set(), dict)
        self.assertEqual(self.q.get(t["id"])["status"], "accepted")
        q = Queue(self.root, "new")
        self.assertEqual(q.sync([t], suggest=True)["counts"]["pending"], 1)
        q.submit(q.claim("opencode")["lease"], "shop_stack")
        self.assertEqual(Queue(self.root, "pending").sync([t], suggest=True)["counts"]["pending"], 1)
        q.approve(t["id"], t["revision"], "Explicit approval")
        verified = Queue(self.root, "verified")
        self.assertEqual(verified.sync([t], suggest=True)["efficiency"]["cache_hits"], 1)
        self.assertFalse(automatic.decide(self.root, verified, [t], {"site"}, dict))

    def test_sparse_inputs_are_diagnostics_and_do_not_hide_urgent_issues(self):
        data = tile(floors=5)
        site = data["features"][0]
        site["attrs"]["building"] = "retail"
        row = data["environment"]["buildings"][0]
        row["issues"] = ["Conflicting building uses", "approach_unknown", "road_axis_in_footprint"]
        row["record"]["parts"][0]["occupancy"].append({"from": 2, "to": 2, "use": "retail"})
        info = self.q.sync(questions(data).values(), suggest=True)
        self.assertEqual(info["manual"], 4)
        self.assertEqual(info["efficiency"]["diagnostics"], 3)
        self.assertEqual(info["efficiency"]["by_code"], dict(use=1, access=1, placement=1, floors=1))
        self.assertIsNone(self.q.claim("qwen"))
        self.assertEqual(self.q.list()[0]["code"], "placement")
        row["repairs"] = ["estimated_floors"]
        self.assertNotIn("floors", questions(data))

    @patch("context_layers.fetch", side_effect=AssertionError("No network"))
    def test_road_photo_is_an_observation_only(self, _fetch):
        image = b"\xff\xd8\xffsynthetic\xff\xd9"
        url = context_layers.PHOTO_HOSTS[0]+"road.jpg"
        key, digest = sha256(url.encode()).hexdigest(), sha256(image).hexdigest()
        attrs = dict(credit="Private credit", license="CC BY 4.0", preview=key,
                     source_url="https://commons.wikimedia.org/wiki/File:Test.jpg",
                     license_url="https://creativecommons.org/licenses/by/4.0/")
        with closing(context_layers.connect(self.root)) as db, db:
            db.execute("INSERT INTO photos VALUES(?,?,?,?)", (key, url, image, digest))
        data = tile()
        road = data["features"][1]
        design = dict(structure="ground", surface="unknown", width_source="osm", width_m=7,
                      issues=["Unknown surface", "Check section width against lane count"])
        road.update(nearby=[(10, "private_photo")], design=design)
        data["features"].extend([dict(road, world_id="other", nearby=[(20, "private_photo")]),
                                 dict(kind="photo", world_id="private_photo", attrs=attrs)])
        data["environment"]["buildings"][0]["record"]["district"] = "electric"
        data["environment"]["buildings"] *= 5
        base = deepcopy(data)
        self.assertEqual(review_tasks.road_previews(data), [key])
        self.assertNotIn("road_lanes", questions(data))
        with patch.dict(attrs, license="Restricted"):
            self.assertEqual(review_tasks.road_previews(data), [])
        hashes = review_tasks.cached(self.root)
        all_tasks = list(review_tasks.candidates(data, hashes))
        tasks = [t for t in all_tasks if t["code"] in review_policy.ROAD_CODES]
        self.assertEqual([t["code"] for t in tasks], ["road_lanes", "road_surface"])
        for t in tasks:
            self.assertEqual(t["owner"], "road")
            messages = review_worker.prompt(t, True)
            self.assertIn("urban_commercial", messages[1])
            self.assertNotIn("private_photo", str(messages))
            self.assertNotIn("Private credit", str(messages))
            self.assertNotIn("https://", str(messages))
        seams = dict(owners={"buildings": {}}, issues=[])
        duplicates = [dict(t, id="other"+t["id"], owner="other", window="z") for t in tasks]
        self.assertEqual(len(review_tasks.inventory(duplicates+tasks, seams)), 2)
        text = frontage(9, "retail")
        limited = Queue(self.root, "limited")
        limited.configure(images=0)
        limited.sync([*tasks, text], suggest=True)
        held, _, photo = review_worker.claim(limited, self.root, "qwen", image=True)
        self.assertEqual(held["id"], text["id"])
        self.assertIsNone(photo)
        self.assertEqual(limited.stats()["budget"]["reserved"]["images"], 0)
        self.q.sync(tasks, suggest=True)
        self.assertIsNone(review_worker.claim(self.q, self.root, "qwen"))
        with self.assertRaises(ValueError):
            review_worker.claim(self.q, self.root, "qwen", tasks[0]["id"])
        self.assertEqual(self.answer(self.q, "2", True)["id"], tasks[0]["id"])
        self.answer(self.q, "unknown", True)
        self.assertEqual(self.q.stats()["efficiency"]["abstentions"], 1)
        self.assertEqual(self.q.stats()["budget"]["used"]["images"], 2)
        self.assertEqual(automatic.decide(self.root, self.q, tasks, set(), dict), {})
        observation, = self.q.road_observations("west")["road"]
        self.assertEqual((observation["status"], observation["value"]), ("accepted", 2))
        self.assertEqual(self.q.road_observations("east"), {})
        self.assertEqual(data, base)
        q = Queue(self.root, "copy")
        stats = q.sync(tasks, suggest=True)["efficiency"]
        self.assertEqual((stats["cache_hits"], stats["cached_unknown"]), (1, 1))
        self.assertEqual(q.get(tasks[1]["id"])["status"], "deferred")
        changed = dict(tasks[1], photo=dict(tasks[1]["photo"], sha256="a"*64))
        self.assertEqual(Queue(self.root, "new_photo").sync([changed], suggest=True)["counts"]["pending"], 1)
        with patch("review_tasks.photo_bytes", return_value=None):
            automatic.decide(self.root, q, tasks, set(), dict)
        self.assertEqual(q.get(tasks[0]["id"])["status"], "deferred")
        self.assertEqual(q.road_observations("west"), {})


if __name__ == "__main__":
    unittest.main()
