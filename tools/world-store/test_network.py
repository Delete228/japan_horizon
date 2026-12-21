# SPDX-License-Identifier: GPL-3.0-only
"""Publication, replay and bounded surface review on invented survey data."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import network
import network_examples
import network_review as review
import network_view
import production


def road(i, kind="service", material="unknown", owner=None, **tags):
    return dict(id=str(i), network="road", attrs=dict(highway=kind, **tags),
                owner=owner or str(i), core_m=12., material=material,
                material_basis="unknown" if material == "unknown" else "observed")


class Provider:
    model = "fake/test"

    def __init__(self, value):
        self.value = value
        self.calls = []

    def post(self, messages, image):
        self.calls.append((messages, image))
        return dict(choices=[dict(message=dict(content=self.value))], usage=dict(total_tokens=14))


class Review(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_distinct_ways_only_and_unknown_surface_without_evidence(self):
        edges = [road(i, material="asphalt", owner="same") for i in range(3)]
        sample = road(5)
        self.assertEqual(len(review.questions(edges+[sample], "mixed")), 1)
        edges.extend([road(6, material="concrete"), road(7, material="asphalt")])
        self.assertEqual(review.questions(edges+[sample], "mixed"), [])
        self.assertEqual(sample["material_basis"], "local_consensus")
        kinds = [road(8, "primary_link"), road(9, "track", tracktype="grade4")]
        self.assertFalse(review.questions(kinds, "mixed"))
        self.assertEqual([e["material"] for e in kinds], ["paved", "unpaved"])

    def test_grouped_cache_does_not_send_place_fields_or_apply_unknown(self):
        edges = [road(1, name="sensitive"), road(2, name="private")]
        tasks = review.questions(edges, "dense")
        provider = Provider(" PAVED ")
        result, info = review.answer(self.root, tasks, 1, provider=provider)
        self.assertEqual((info["calls"], info["tokens"]), (1, 14))
        [((_, payload), image)] = provider.calls
        self.assertEqual(json.loads(payload), dict(road="service", setting="dense",
                                                   local_paved=0, local_unpaved=0))
        self.assertIsNone(image)
        again, report = review.answer(self.root, tasks)
        self.assertEqual((again, report["calls"], report["cached"]), (result, 0, 1))
        review.apply(edges, tasks, again)
        self.assertEqual([e["material_basis"] for e in edges], ["model_prior"]*2)
        edges = [road(3, "residential")]
        tasks = review.questions(edges, "mixed")
        result, _ = review.answer(self.root, tasks, 1, provider=Provider("unknown"))
        review.apply(edges, tasks, result)
        self.assertEqual(edges[0]["material"], "unknown")

    def test_bad_reply_stops_requests_and_can_be_retried(self):
        tasks = review.questions([road(1), road(2, "track")], "mixed")
        answers, report = review.answer(self.root, tasks, 2, provider=Provider("maybe asphalt"))
        self.assertEqual((answers, report["calls"], report["failures"]), ([], 1, 1))
        answers, report = review.answer(self.root, tasks, 1, provider=Provider("paved"))
        self.assertEqual((len(answers), report["cached"]), (1, 0))
        tasks[0]["facts"]["setting"] = "changed"
        with self.assertRaises(ValueError):
            review.answer(self.root, tasks)


class Flat:
    def __call__(self, x, y):
        return {"ground_m": 0.}

    def cache_clear(self):
        pass


class Publish(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        inputs = network_examples.examples()["tee"]["inputs"]
        inputs.update(terrain="synthetic", sources="test")
        for obj in inputs["objects"].values():
            del obj["attrs"]["surface"]
        self.inputs = inputs
        patches = [patch.object(network, "freeze", return_value=inputs),
                   patch.object(network.Terrain, "__init__", lambda obj, *args: setattr(obj, "surface", Flat()))]
        self.freeze = patches[0]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        self.opts = dict(atlas=True, studio=(None, None, None, None, "fake"))

    def test_saved_decisions_and_inputs_survive_new_survey_and_offline_replay(self):
        with patch.object(review.opencode_review, "OpenCode", return_value=Provider("paved")):
            entry = network.run(self.root, "site", "example", limit=2, **self.opts)
        self.assertEqual((entry["review"]["calls"], entry["stats"]["materials"]), (1, {"model_prior":3}))
        self.inputs["objects"].clear()
        with patch.object(review, "answer", side_effect=AssertionError("online access")):
            replay = network.run(self.root, "site", None, replay=True, **self.opts)
        self.assertEqual(replay["result"], entry["result"])
        with self.assertRaises(ValueError):
            network.run(self.root, "site", "example", **self.opts)
        self.assertEqual(network.read(self.root, "site"), entry)

    def test_view_accepts_only_a_published_full_result(self):
        graph = network.run(self.root, "logical", "example", graph_only=True)
        entry = network.run(self.root, "site", "example", **self.opts)
        self.assertEqual(network_view.listing(self.root), dict(runs=[entry]))
        req = dict(name="site", result=entry["result"])
        data = network_view.view(self.root, req)
        self.assertEqual((len(data["edges"]), len(data["patches"]), data["missing"]), (3, 1, []))
        for other in (dict(req, name="../site"), dict(req, result=graph["result"]),
                      dict(name="logical", result=graph["result"]), dict(req, path="file"), []):
            with self.assertRaises(ValueError):
                network_view.view(self.root, other)

    def test_stale_edits_cannot_replace_a_published_result(self):
        entry = network.run(self.root, "site", "example", **self.opts)
        edit = dict(schema="jh.network_edit.v1", input="0"*64)
        with self.assertRaises(ValueError):
            network.run(self.root, "site", "example", edit=edit, **self.opts)
        self.assertEqual(network.read(self.root, "site"), entry)
        result = production.read(network.base(self.root), entry["result"])
        edit.update(input=entry["input"], closed=[deepcopy(result["movements"][0])])
        new = network.run(self.root, "site", "example", edit=edit, **self.opts)
        self.assertEqual(new["stats"]["compiled"], entry["stats"]["compiled"]-1)
        self.assertEqual(production.read(network.base(self.root), entry["result"]), result)

    def test_turn_evidence_must_match_the_snapshot(self):
        self.freeze.stop()
        shot = dict(features=[], inventory=dict(bbox=[139.,35.,139.001,35.001]),
                    sources={network.movements.SOURCE: dict(sha256="pinned")})
        manifest = dict(windows={"w": dict(snapshot="id")})
        with patch.object(network.world_sources, "_read", return_value=(
                dict(history=["src"]), manifest, dict(objects={}))), \
                patch.object(production, "read", return_value=shot), \
                patch.object(network.movements, "load", return_value=([], {
                    network.movements.SOURCE: dict(sha256="other")})):
            with self.assertRaisesRegex(ValueError, "turn restrictions"):
                network.freeze(self.root, "site", [], include_terrain=False)
            shot["sources"].clear()
            data = network.freeze(self.root, "site", [], include_terrain=False)
            self.assertTrue(data["shots"][0]["supplement"])
            self.assertEqual(data["shots"][0]["turns"]["sha256"], "other")


if __name__ == "__main__":
    unittest.main()
