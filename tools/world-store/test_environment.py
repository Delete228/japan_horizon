# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic Stage 4 contracts, editor safeguards and offline replay."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import building_records
import building_traits as traits
import environment as env
import environment_checks as checks
import registry
from world_store import encode


def area():
    ring = [[139, 35], [139.00015, 35], [139.00015, 35.0001], [139, 35.0001], [139, 35]]
    site = dict(id="survey/1", kind="building", source="survey", world_id="b_0001", paths=[ring],
                attrs=dict(z_min_m=4, floors=6, height_m=22, usage="402"))
    road = dict(id="survey/2", kind="street", source="survey", world_id="s_0001",
                paths=[[[139, 34.99993], [139.0002, 34.99993]]], attrs=dict(highway="residential"),
                design=dict(structure="ground", width_m=4))
    return dict(bbox=[138.9998, 34.9998, 139.0002, 35.0002], features=[site, road], terrain={},
                reconstruction=dict(runs=[]), graph=dict(nodes=[], edges=[]), sources={"survey": {"publisher":"test"}})


def profile(key="reviewed", **kw):
    p = dict(id=key, approved=True, priority=2, references=["study_01"],
             match=dict(ground_use=["retail"], bbox=[138, 34, 140, 36]),
             values={"facade.accent": "#ACC001", "signs.panel_count": 3})
    return dict(p, **kw)


class DirectionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.settings = self.root / "environment" / "v1" / "direction.json"
        self.settings.parent.mkdir(parents=True)

    def settings_for(self, **changes):
        self.settings.write_text(encode(dict(env.DEFAULT, **changes)))
        return env.configuration(self.root)

    def test_deterministic_separate_input_and_all_styles(self):
        d = area()
        original = deepcopy(d)
        a = env.build(d, env.DEFAULT)
        self.assertEqual(d, original)
        self.assertEqual(encode(a), encode(env.build(d, env.DEFAULT)))
        b = a["buildings"][0]
        record = b["record"]
        self.assertEqual(record["schema"], "jh.building.v1")
        self.assertNotIn("traits", record)
        self.assertNotIn("window", record["appearance"])
        self.assertEqual(b["traits"]["context"]["ground_use"], "retail")
        self.assertIsNone(b["traits"]["profile"])
        self.assertEqual(set(traits.PRESETS), set(building_records.STYLES))
        self.assertEqual(len(traits.FIELDS), 85)
        for style in traits.PRESETS:
            r = dict(record, style=style)
            t = traits.generate(r, a["grid"], [])
            traits.validate(t["values"], complete=True)
        candidates = ["temple_%02d" % i for i in range(1, 51)]
        self.assertEqual(traits.choice("world_demo", record, "prefab", candidates), "temple_30")

    def test_approved_reference_scopes_and_tie_break(self):
        ps = [profile("draft", approved=False, priority=10), profile("second"),
              profile("outside", match={"bbox":[130,31,134,33]}, priority=9), profile("first")]
        spec = self.settings_for(profiles=ps)
        a = env.build(area(), spec)
        self.assertEqual(a, env.build(area(), self.settings_for(profiles=ps[::-1])))
        b = a["buildings"][0]
        self.assertEqual(b["traits"]["profile"], "first")
        self.assertEqual(b["record"]["appearance"]["accent"], "#ACC001")
        self.assertEqual(b["traits"]["values"]["signs.panel_count"], 3)
        self.assertEqual(b["evidence"]["appearance.accent"][0]["state"], "authored")
        d = area()
        d["features"][0]["attrs"]["usage"] = "401"
        self.assertEqual(env.build(d, spec)["stats"]["profiles"], 0)

    def test_type_bounds_ids_and_duplicate_keys(self):
        for field, value in (("storefront.glazing_ratio", 2), ("windows.module", "unused"),
                             ("unknown", 0), ("roof.plant_room", 1), ("facade.wall_color", "#abc"),
                             ("entry.steps", True), ("entry.depth_m", float("nan"))):
            with self.assertRaises(ValueError):
                traits.validate({field:value})
        for rows in ([profile(), profile()], [profile(approved="false")], [profile(references=[])],
                     [profile(match={})], [profile("../a")], [profile(match={"style":["bad"]})]):
            with self.assertRaises(ValueError):
                self.settings_for(profiles=rows)
        self.settings.write_text('{"schema":1,"schema":2}')
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            env.configuration(self.root)

    def test_site_key_and_stale_binding(self):
        row = env.build(area(), env.DEFAULT)["buildings"][0]
        edit = dict(base_sha256=row["base_sha256"], reason="Reviewed fictional facade",
                    generation_key="b", values={"facade.accent":"#AACCEE"})
        changed = env.build(area(), self.settings_for(sites={"b_0001":edit}))["buildings"][0]
        self.assertEqual(changed["record"]["appearance"]["accent"], "#AACCEE")
        self.assertEqual(changed["record"]["generation_key"], "b")
        self.assertEqual(changed["record"]["parts"], row["record"]["parts"])
        edit["base_sha256"] = "0"*64
        stale = env.build(area(), self.settings_for(sites={"b_0001":edit}))["buildings"][0]
        self.assertIn("stale_direction", stale["issues"])
        self.assertEqual(stale["record"], row["record"])

    def test_fixed_models_do_not_inherit_generator_details(self):
        row = env.build(area(), env.DEFAULT)["buildings"][0]
        for mode, model in (("fixed", "temple_08"), ("pool", "temple_fifty"), ("landmark", "tokyo_tower")):
            edit = dict(base_sha256=row["base_sha256"], reason="Check geometry", build=dict(mode=mode,id=model))
            changed = env.build(area(), self.settings_for(sites={"b_0001":edit}))["buildings"][0]
            self.assertNotIn("appearance", changed["record"])
            self.assertIsNone(changed["approach"])
            self.assertIn("check_asset_fit", changed["issues"])
        edit["build"]["id"] = "../exec"
        with self.assertRaises(ValueError):
            env.build(area(), self.settings_for(sites={"b_0001":edit}))

    def test_reuse_snapshot_and_reject_concurrent_changes(self):
        key = registry.save(self.root, area())
        d = registry.restore(self.root, key, False)
        env.ensure(self.root, d, lambda _: None)
        with patch("environment.build", side_effect=AssertionError("unexpected rebuild")):
            env.ensure(self.root, d, lambda _: None)
        registry.save_environment(self.root, d, None)
        self.assertEqual(d, registry.restore(self.root, key, False))
        self.assertEqual(registry.inspect(self.root, "b_0001")["building"]["style"], "shop_stack")
        self.assertIn("traits", registry.inspect(self.root, "b_0001", full=True)["building"])
        self.settings_for(profiles=[profile()])
        self.assertEqual(env.ensure(self.root, d, lambda _: None)["stats"]["profiles"], 1)
        with self.assertRaisesRegex(ValueError, "changed"):
            registry.save_environment(self.root, d, None)
        d = registry.restore(self.root, key, False)
        newer = area()
        newer["features"][0]["attrs"]["floors"] = 7
        newer["environment"] = d["environment"]
        registry.save(self.root, newer)
        with self.assertRaisesRegex(ValueError, "Sources changed"):
            registry.save_environment(self.root, d, d["environment"])

    def test_fresh_export_integrity_and_unsafe_identity(self):
        d = area()
        env.ensure(self.root, d, lambda _: None)
        out = self.root / "private"
        env.export(d, out)
        b = out / "buildings" / "v1"
        manifest = json.loads((b/"draft.json").read_bytes())
        for sub, checksum in manifest["entries"]["b_0001"].items():
            data = (b / sub / "b_0001.json").read_bytes()
            self.assertEqual(sha256(data).hexdigest(), checksum)
        self.assertEqual(json.loads((b/"catalog.json").read_bytes()), traits.CATALOG)
        self.assertEqual(json.loads((out/"environment.json").read_bytes()), d["environment"])
        with self.assertRaises(ValueError):
            env.export(d, out)
        d["environment"]["buildings"][0]["record"]["id"] = "../../escape"
        with self.assertRaises(ValueError):
            env.export(d, self.root / "other")
        self.assertFalse((self.root / "other").exists())


class SceneChecks(unittest.TestCase):
    def test_access_support_overhead_spacing_and_wire_links(self):
        d = area()
        grid = env.grid_for(d["bbox"], "demo")
        rows = building_records.build(d, grid)
        x, y, z = rows[0]["approach"]["entrance_m"]
        def point(key, kind, east, north):
            return dict(id=key, shape="point", kind=kind, state="generated", points_m=[[east,north,z]],
                        params=dict(height_m=8, width_m=.5))
        d["reconstruction"]["runs"].append(dict(
            piers=[[138.9999,35,0,10,.65]], width_m=4, depth_m=1,
            path=[[139,35.0001,10],[139.0001,35.0001,10]]))
        points = [point("one","pole",x,y), point("two","pole",12,12), point("three","lamp",12,12),
                  point("four","tree",-9,0), point("five","tree",1,11),
                  dict(id="cable",shape="line",kind="wire",params={"poles":["one","two"]})]
        kept, rejected = checks.resolve(d,grid,rows,points)
        self.assertEqual([o["id"] for o in kept], ["three"])
        self.assertEqual(rejected, dict(entrance_access=1, prop_spacing=1, rail_support=1,
                                        rail_clearance=1, missing_pole=1))

    def test_road_and_site_overlap_flags(self):
        d = area()
        grid = env.grid_for(d["bbox"], "demo")
        rows = building_records.build(d, grid)
        rows.append(deepcopy(rows[0]))
        d["features"][1]["paths"] = [[[139,35.00005], [139.0002,35.00005]]]
        checks.resolve(d,grid,rows,[])
        for row in rows:
            self.assertIn("building_overlap", row["issues"])
            self.assertIn("road_axis_in_footprint", row["issues"])


if __name__ == "__main__":
    unittest.main()
