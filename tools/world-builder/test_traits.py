"""Contract checks for optional jh.traits.v1 companions and offline builds.

SPDX-License-Identifier: GPL-3.0-only
"""

import json
import re
import unittest
from copy import deepcopy
from hashlib import sha256

from batch import Batch, package
from builder import example, generate
from kit import canonical
from traits import CATALOG, EXAMPLES, companion, read_catalog, validate


class TraitContractTests(unittest.TestCase):
    def setUp(self):
        self.site = json.loads((EXAMPLES / "shop_front.site.json").read_bytes())
        self.raw = (EXAMPLES / "shop_front.traits.json").read_bytes()
        self.doc = json.loads(self.raw)
        self.key = self.site["id"]

    def test_catalog_inclusive_limits_and_exact_types(self):
        fields, fingerprint = read_catalog()
        self.assertEqual(fingerprint, sha256(CATALOG.read_bytes()).hexdigest())
        self.assertEqual(len(fields), 85)
        self.assertEqual(set(fields), self.doc["values"].keys())
        for bound in ("min", "max"):
            candidate = deepcopy(self.doc)
            for key, spec in fields.items():
                if bound in spec:
                    candidate["values"][key] = spec[bound]
            validate(candidate, self.key, fields)
        for key, spec in fields.items():
            invalid = {
                "rgb": "#abc123",
                "integer": 1.0,
                "number": True,
                "enum": "unlisted",
                "boolean": 1,
            }[spec["type"]]
            for value in [invalid, spec["max"] + 1] if "max" in spec else [invalid]:
                bad = deepcopy(self.doc)
                bad["values"][key] = value
                with (
                    self.subTest(key=key, value=value),
                    self.assertRaisesRegex(ValueError, re.escape("traits.values." + key)),
                ):
                    validate(bad, self.key, fields)

    def test_invalid_pairs_have_field_errors_and_the_site_stays_closed(self):
        missing = self.doc["values"].copy()
        del missing["windows.width_ratio"]
        for path, change in (
            ("schema", {"schema": "jh.traits.v2"}),
            ("id", {"id": "different"}),
            ("references", {"references": ["unassigned"]}),
            ("context.front_m", {"context": dict(self.doc["context"], front_m=True)}),
            ("context.top_use", {"context": dict(self.doc["context"], top_use="invalid")}),
            (
                "origins.authored",
                {"origins": dict(self.doc["origins"], authored=["roof.invalid"])},
            ),
            ("values.windows.width_ratio", {"values": missing}),
            ("values.windows", {"values": dict(self.doc["values"], windows={"tint": "blue"})}),
            ("extra", {"extra": 1}),
        ):
            with (
                self.subTest(path=path),
                self.assertRaisesRegex(ValueError, re.escape("traits." + path)),
            ):
                generate(self.site, traits={**self.doc, **change})
        with self.assertRaisesRegex(ValueError, "traits"):
            generate(dict(self.site, traits=self.doc))

    def test_legacy_packages_and_companion_dependencies_are_separate(self):
        old = generate(self.site)
        self.assertEqual(package(old), package(generate(self.site, traits=None)))
        self.assertEqual(set(package(old)), {"near.glb", "mid.glb", "far.glb", "resolved.json"})
        self.assertNotIn("traits", old)
        self.assertNotIn("building_traits.json", old["dependencies"])
        paired = generate(self.site, traits=self.raw)
        self.assertEqual(old["input_sha256"], paired["input_sha256"])
        self.assertEqual(old["generation_key"], paired["generation_key"])
        for key, raw in (
            ("building_traits.json", CATALOG.read_bytes()),
            (f"traits/{self.key}.json", self.raw),
        ):
            self.assertNotIn(key, old["dependencies"])
            self.assertEqual(paired["dependencies"][key], sha256(raw).hexdigest())
        self.assertEqual(set(paired["trait_status"]), self.doc["values"].keys())

    def test_opaque_references_and_origins_survive_without_reapplying_a_profile(self):
        self.doc["values"]["windows.lit_ratio"] = 0.36182
        plain = generate(self.site, traits=self.doc)
        self.doc.update(profile="external_study", references=["plate_b", "plate_a", "plate_b"] * 43)
        self.doc["origins"].update(profile=["windows.lit_ratio"], authored=["windows.lit_ratio"])
        before = deepcopy(self.doc)
        result = generate(self.site, traits=canonical(self.doc))
        files = package(result)
        self.assertEqual(json.loads(files["traits.json"]), before)
        self.assertNotIn("traits", json.loads(files["resolved.json"]))
        self.assertEqual(plain["choices"], result["choices"])
        for lod, mesh in plain["geometry"].items():
            self.assertEqual(result["geometry"][lod].groups, mesh.groups)

    def test_site_pins_win_in_preview_and_export_requires_synchronization(self):
        self.site["appearance"]["window"] = "window_03"
        stale = deepcopy(self.doc)
        stale["values"].update(
            {
                "facade.wall": "plaster",
                "facade.wall_color": "#225533",
                "facade.accent": "#FFFFFF",
                "roof.material": "ceramic",
            }
        )
        preview = generate(self.site, traits=stale)
        self.assertEqual(preview["traits"], stale)
        self.assertEqual(
            preview["trait_conflicts"],
            {
                "values.facade.wall": "tile",
                "values.facade.wall_color": "#AFBAC3",
                "values.facade.accent": "#CF487F",
                "values.roof.material": "ROOF",
                "values.windows.module": "window_03",
            },
        )
        with self.assertRaisesRegex(ValueError, "traits.values"):
            package(preview)
        self.doc["values"]["windows.module"] = "window_03"
        synced = generate(self.site, traits=self.doc)
        self.assertEqual(json.loads(package(synced)["traits.json"]), self.doc)
        for lod, mesh in preview["geometry"].items():
            self.assertEqual(synced["geometry"][lod].groups, mesh.groups)
        self.doc["context"]["ground_use"] = "home"
        mismatch = generate(self.site, traits=self.doc)
        self.assertEqual(mismatch["trait_conflicts"], {"context.ground_use": "retail"})
        with self.assertRaisesRegex(ValueError, "traits.context.ground_use"):
            package(mismatch)

    def test_shuffled_batch_invalidates_only_the_changed_companion(self):
        other = dict(self.site, id="second", anchor_m=[100, 100, 3])
        sites = [self.site, other]
        pairs = {self.key: self.raw, "second": dict(self.doc, id="second")}
        batch = Batch(world_key="japan_horizon")
        first = batch.run(sites, traits=pairs)
        self.assertEqual(
            first["second"]["dependencies"]["traits/second.json"],
            sha256(canonical(pairs["second"])).hexdigest(),
        )
        # Whitespace alone changes the byte dependency.
        pairs[self.key] += b"\n"
        changed = batch.run(reversed(sites), traits=pairs, workers=2)
        self.assertIs(changed["second"], first["second"])
        self.assertIsNot(changed[self.key], first[self.key])
        self.assertEqual(
            changed[self.key]["dependencies"][f"traits/{self.key}.json"],
            sha256(pairs[self.key]).hexdigest(),
        )
        pairs["second"]["values"]["windows.tint"] = "green"
        partial = batch.run(sites, traits=pairs, workers=2)
        self.assertIs(partial[self.key], changed[self.key])
        self.assertIsNot(partial["second"], changed["second"])
        fresh = Batch(world_key="japan_horizon").run(
            reversed(sites), traits=dict(reversed(pairs.items()))
        )
        for key in fresh:
            self.assertEqual(package(partial[key]), package(fresh[key]))
        with self.assertRaisesRegex(ValueError, "traits.id"):
            batch.run(sites, traits={self.key: pairs["second"]})
        with self.assertRaisesRegex(ValueError, "traits"):
            batch.run(sites, traits={"missing": self.doc})
        unpaired = batch.run(sites, traits={self.key: pairs[self.key]})
        self.assertIs(unpaired[self.key], partial[self.key])
        self.assertNotIn("traits", unpaired["second"])

    def test_whole_models_and_selected_pool_members_keep_their_geometry(self):
        for name in ("b_fixed", "b_tower", "b_0001"):
            with self.subTest(name=name):
                site = example(name)
                traits = companion(site, "asakusa")
                old = generate(site)
                annotated = generate(site, traits=traits)
                for key in (
                    "selected_id",
                    "choices",
                    "sockets",
                    "bounds_m",
                    "parts",
                    "projections",
                ):
                    self.assertEqual(annotated[key], old[key])
                for lod, mesh in old["geometry"].items():
                    self.assertEqual(annotated["geometry"][lod].groups, mesh.groups)
                self.assertEqual(
                    {v["status"] for v in annotated["trait_status"].values()}, {"omitted"}
                )
                self.assertEqual(json.loads(package(annotated)["traits.json"]), traits)

    def test_only_an_eligible_pool_fallback_uses_generator_controls(self):
        site = example("b_0001")
        site["style"] = "shrine_hall"
        traits = companion(site, "asakusa")
        with self.assertRaisesRegex(ValueError, "compatible model"):
            generate(site, traits=traits)
        site["build"]["on_empty"] = {"mode": "generator", "id": "hall_v1"}
        result = generate(site, traits=traits)
        self.assertEqual(result["selected_id"], "hall_v1")
        self.assertEqual(result["trait_status"]["windows.tint"]["status"], "applied")
        self.assertEqual(result["trait_conflicts"], {})


if __name__ == "__main__":
    unittest.main()
