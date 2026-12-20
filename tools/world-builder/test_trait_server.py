"""Loopback API coverage for the optional Studio companion.

SPDX-License-Identifier: GPL-3.0-only
"""

import json
import unittest
from copy import deepcopy
from threading import Thread
from unittest.mock import patch

import test_server
from builder import generate
from mesh import glb_bytes
from traits import EXAMPLES


class TraitServerTests(unittest.TestCase):
    request = test_server.StudioTests.request

    @classmethod
    def setUpClass(cls):
        server = test_server.server
        cls.studio = server.Studio(0)
        cls.addClassCleanup(cls.studio.server_close)
        cls.address = cls.studio.server_address
        cls.origin = f"http://{cls.address[0]}:{cls.address[1]}"
        cls.enterClassContext(patch.object(server.Handler, "log_message", lambda *args: None))
        thread = Thread(target=cls.studio.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join, 5)
        cls.addClassCleanup(cls.studio.shutdown)
        cls.site_text = (EXAMPLES / "shop_front.site.json").read_text(encoding="utf-8")
        cls.traits_text = (EXAMPLES / "shop_front.traits.json").read_text(encoding="utf-8")

    def setUp(self):
        self.site = json.loads(self.site_text)
        self.traits = json.loads(self.traits_text)

    def test_catalog_adds_profiles_and_separate_examples(self):
        self.request("/traits.js")
        _, catalog = self.request("/api/catalog")
        self.assertEqual(set(catalog["traitFields"]), set(self.traits["values"]))
        self.assertEqual(len(catalog["traitProfiles"]), 15)
        self.assertEqual(
            set(catalog["traitExamples"]),
            {*catalog["groups"]["Styles"], "shop_front", "spiral_escape", "switchback_escape"},
        )
        self.assertEqual(catalog["examples"]["shop_front"], self.site)
        self.assertEqual(catalog["traitExamples"]["shop_front"], self.traits)
        for key, doc in catalog["traitExamples"].items():
            site = catalog["examples"][key]
            self.assertNotIn("traits", site)
            self.assertEqual(doc["id"], site["id"])

    def test_escape_fixtures_preview_the_same_site_with_different_stairs(self):
        _, catalog = self.request("/api/catalog")
        sites = catalog["examples"]
        self.assertEqual(sites["spiral_escape"]["parts"], sites["switchback_escape"]["parts"])
        field = "services.fire_escape"
        for kind in ("spiral", "switchback"):
            with self.subTest(kind=kind):
                key = f"{kind}_escape"
                self.assertIn(key, catalog["groups"]["Fixtures"])
                doc = catalog["traitExamples"][key]
                self.assertIn(field, doc["origins"]["authored"])
                self.assertEqual(doc["values"][field], kind)
                _, scene = self.request("/api/generate", body={"record": sites[key], "traits": doc})
                self.assertEqual(scene["trait_conflicts"], {})
                self.assertEqual(scene["trait_status"][field]["status"], "applied")

    def test_import_pair_in_either_order_or_onto_open_site(self):
        expected = {"record": self.site, "traits": self.traits}
        for files in ([self.site_text, self.traits_text], [self.traits_text, self.site_text]):
            _, imported = self.request(
                "/api/import", body={"files": files, "record": {"street": "chiba"}}
            )
            self.assertEqual(imported, expected)
        _, attached = self.request(
            "/api/import", body={"files": [self.traits_text], "record": self.site}
        )
        self.assertEqual(attached, expected)
        _, plain = self.request("/api/import", body={"files": [self.site_text]})
        self.assertEqual(plain, {"record": self.site})
        _, street = self.request("/api/import", body={"files": ['{"street":"asakusa"}']})
        self.assertEqual(street, {"record": {"street": "asakusa"}})

    def test_import_rejects_ambiguous_or_invalid_sources_before_returning_a_pair(self):
        duplicate = self.traits_text.replace(
            '"windows.tint":', '"windows.tint":"blue","windows.tint":'
        )
        bad_site = self.site_text.replace('"yaw_deg": 0', '"yaw_deg": 0.0000')
        bad_value = deepcopy(self.traits)
        bad_value["values"]["windows.width_ratio"] = 1.1
        cases = [
            ([self.site_text, self.site_text], "select only one site"),
            ([self.traits_text, self.traits_text], "select only one companion"),
            ([duplicate], "duplicate field"),
            ([bad_site], "three decimal places"),
            ([json.dumps({**self.traits, "id": "another"})], "traits.id"),
            ([json.dumps(bad_value)], "traits.values.windows.width_ratio"),
            ([self.traits_text, '{"street":"chiba"}'], "traits"),
            ([self.traits], "expected JSON text"),
            ([" " * (128 * 1024 + 1)], "file exceeds"),
            ([], "request.files"),
        ]
        for files, reason in cases:
            with self.subTest(reason=reason):
                _, error = self.request("/api/import", 422, {"files": files, "record": self.site})
                self.assertIn(reason, error["error"])
                self.assertTrue(error["diagnostics"][0]["path"])
                self.assertNotIn("record", error)

    def test_combined_import_must_fit_the_next_preview(self):
        files = [json.dumps(doc, separators=(",", ":")) for doc in (self.site, self.traits)]
        with patch.object(test_server.server, "MAX_REQUEST", max(map(len, files))):
            _, error = self.request("/api/import", 422, {"files": files})
        self.assertIn("combined preview", error["error"])

    def test_explicit_profile_creation_is_separate_from_import(self):
        _, plain = self.request("/api/traits", body={"record": self.site, "profile": None})
        self.assertIsNone(plain["profile"])
        self.assertEqual(plain["references"], [])
        _, study = self.request("/api/traits", body={"record": self.site, "profile": "akihabara"})
        self.assertEqual(study["profile"], "akihabara")
        self.assertTrue(study["references"])
        self.assertEqual(study["context"], self.traits["context"])
        for invalid in ({}, {"profile": "unknown_profile"}, {"profile": None, "other": 0}):
            self.request("/api/traits", 422, {"record": self.site, **invalid})
        self.request("/api/generate", 422, {"record": self.site, "traits": None})
        self.request("/api/import", 403, {"files": [self.site_text]}, Origin="http://other.invalid")

    def test_preview_and_glb_consume_the_resolved_values_without_reloading_a_profile(self):
        self.traits["profile"] = "external_study"
        self.traits["references"] = ["reference_1"]
        self.traits["values"]["windows.lit_ratio"] = 0.36182
        pair = {"record": self.site, "traits": self.traits}
        _, imported = self.request(
            "/api/import", body={"files": [self.site_text, json.dumps(self.traits)]}
        )
        self.assertEqual(imported, pair)
        expected = generate(
            self.site, self.studio.kit, traits=self.traits, world_key="japan_horizon"
        )
        for lod in ("near", "mid", "far"):
            with self.subTest(lod=lod):
                body = {**pair, "lod": lod}
                _, scene = self.request("/api/generate", body=body)
                self.assertEqual(scene["traits"], self.traits)
                self.assertEqual(set(scene["trait_status"]), set(self.traits["values"]))
                self.assertEqual(scene["trait_conflicts"], {})
                self.assertEqual(scene["mesh"], expected["geometry"][lod].batches())
                _, glb = self.request("/api/glb", body=body)
                self.assertEqual(glb, glb_bytes(expected["geometry"][lod]))

    def test_conflict_keeps_the_input_but_blocks_glb_until_synchronized(self):
        self.traits["values"]["facade.wall"] = "WOOD"
        self.traits["context"]["front_m"] = 9
        pair = {"record": self.site, "traits": self.traits}
        _, scene = self.request("/api/generate", body=pair)
        self.assertEqual(scene["traits"], self.traits)
        self.assertEqual(
            scene["trait_conflicts"], {"values.facade.wall": "tile", "context.front_m": 10}
        )
        _, error = self.request("/api/glb", 422, pair)
        self.assertIn("synchronize", error["error"])
        pair["traits"] = json.loads(self.traits_text)
        self.request("/api/glb", body=pair)


if __name__ == "__main__":
    unittest.main()
