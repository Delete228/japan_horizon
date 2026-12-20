"""Replay and failure checks on the synthetic shop and railway project.

SPDX-License-Identifier: GPL-3.0-only
"""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from builder import default_kit, example
from district import assemble, build_district, compare_sources, files_for
from kit import canonical, digest
from project_inputs import BUILD, GUIDE, SCENE, demo, parse_project
from traits import companion

SHOP = "b_shop_demo"
CROSSING = "s_underpass"
SPEC = "project.json"
INDEX = BUILD + "/grid.json"
SITE = f"{BUILD}/sites/{SHOP}.json"
TRAITS = f"{BUILD}/traits/{SHOP}.json"
EDIT = f"{BUILD}/edits/{SHOP}.json"
BRIDGE = f"{SCENE}/sites/{CROSSING}.json"
MOVE = f"{SCENE}/edits/{CROSSING}.json"


def change_scene(project, change):
    """Repin the author file so geometry tests go past the byte check."""
    edit = json.loads(project[MOVE])
    change(edit["replacement"])
    project[MOVE] = canonical(edit)
    spec = json.loads(project[SPEC])
    spec["scenes"][CROSSING]["edit_sha256"] = digest(project[MOVE])
    project[SPEC] = canonical(spec)


def stage(root, files):
    for name, data in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def read_tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


class DistrictTests(unittest.TestCase):
    def setUp(self):
        self.kit = default_kit()
        self.project, self.export = demo(self.kit)

    def build(self, **options):
        return assemble([self.project], self.export, self.kit, **options)

    def test_same_approaches_new_choices_and_pier_at_east_minus_twelve(self):
        inputs = self.project.copy(), self.export.copy()
        _, old, original = self.build(base=True)
        manifest, new, authored = self.build()
        self.assertEqual((self.project, self.export), inputs)
        self.assertEqual(old[SHOP]["generation_key"], "0")
        self.assertEqual(new[SHOP]["generation_key"], "corner_02")
        for key in ("input_sha256", "anchor_m", "obstacles", "sockets", "traits"):
            self.assertEqual(new[SHOP][key], old[SHOP][key])
        self.assertEqual(new[SHOP]["input_sha256"], digest(self.export[SITE]))
        self.assertIn("edit", new[SHOP]["dependencies"])
        self.assertEqual(authored[CROSSING]["buildings"], [SHOP])
        change = manifest["changes"][CROSSING]
        self.assertEqual(change["linked"], [SHOP])
        self.assertEqual(change["changed"], ["viaduct"])
        self.assertEqual(authored[CROSSING]["ports"], original[CROSSING]["ports"])
        for group, x in ((original, -10), (authored, -12)):
            viaduct = group[CROSSING]["objects"]["viaduct"]
            self.assertEqual(viaduct["piers"][0]["at_m"], [x, 0, 3])
            self.assertEqual({v[2] - 4 for v in viaduct["deck"]["underside_m"]}, {7})
        for name, data in self.project.items():
            self.assertEqual(manifest["inputs"]["projects/station_corner/" + name], digest(data))

    def test_order_independent_packages_include_every_lod_once(self):
        first = files_for(self.build())
        projects = [dict(reversed(self.project.items()))]
        repeated = assemble(projects, dict(reversed(self.export.items())), self.kit, workers=3)
        self.assertEqual(first, files_for(repeated))
        build = json.loads(first["build.json"])
        self.assertEqual(set(build["buildings"]), {SHOP})
        scene = build["scenes"][CROSSING]
        group = json.loads(first[scene["file"]])
        self.assertEqual(digest(first[scene["file"]]), scene["sha256"])
        self.assertEqual(set(group["objects"]), {"street", "track", "viaduct"})
        for ref in group["objects"].values():
            name = f"scenes/{CROSSING}/" + ref["file"]
            self.assertEqual(digest(first[name]), ref["sha256"])
            geometry = json.loads(first[name])["geometry"]
            self.assertEqual(set(geometry), {"near", "mid", "far"})
            for lod in geometry.values():
                mesh = str(Path(name).with_name(lod["file"]).as_posix())
                self.assertEqual(digest(first[mesh]), lod["sha256"])

    def test_track_type_and_bed_belong_to_the_outside_join(self):
        for key, value in (("kind", "monorail"), ("bed_m", 1.2)):
            with self.subTest(key):
                project = self.project.copy()
                change_scene(
                    project,
                    lambda scene: scene["objects"][1]["build"]["params"].update({key: value}),
                )
                with self.assertRaisesRegex(ValueError, "external connection"):
                    assemble([project], self.export, self.kit)

    def test_changed_run_reports_affected_children(self):
        change_scene(self.project, lambda s: s["runs"][1]["via"].append([0, 0, 13, 4, 0]))
        changes = self.build()[0]["changes"][CROSSING]
        self.assertEqual(changes["geometry"]["runs"], ["r_track"])
        self.assertEqual(changes["changed"], ["track", "viaduct"])

    def test_offline_comparison_keeps_sources_out_of_the_page(self):
        from district_review import comparison

        html = comparison(self.build(base=True), self.build(), self.kit, SHOP)
        self.assertIn(b"data:image/png;base64,", html)
        self.assertNotIn(b'src="district.js"', html)
        self.assertNotIn(json.loads(self.project[EDIT])["reason"].encode(), html)
        for state in ("base", "edit"):
            for lod in ("near", "mid", "far"):
                self.assertIn(f'"{state}-{lod}"'.encode(), html)

    def test_external_connections_and_protected_street(self):
        def pier(scene):
            scene["objects"][2]["build"]["params"]["piers"][0][0] = 20

        def shift(scene):
            scene["ports"][0]["at_m"][1] -= 1

        def lanes(scene):
            scene["objects"][0]["build"]["params"]["lanes"] = 3

        def missing(scene):
            scene["objects"][2]["build"]["params"]["carrier"] = "missing"

        for change, reason in (
            (pier, "free"),
            (shift, "external"),
            (lanes, "external"),
            (missing, "carrier"),
            (lambda s: s["buildings"].append("unknown"), "unlisted"),
        ):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, reason):
                p = self.project.copy()
                change_scene(p, change)
                assemble([p], self.export, self.kit)

    def test_pinned_revision_membership_and_exact_input_bytes(self):
        old = (GUIDE / SPEC).read_bytes()
        self.assertEqual(parse_project(old, 2)["kit_revision"], 2)
        with self.assertRaisesRegex(ValueError, "revision"):
            parse_project(old, self.kit.revision)
        for name in (
            SITE,
            TRAITS,
            BRIDGE,
            EDIT,
            MOVE,
            BUILD + "/catalog.json",
            f"{BUILD}/evidence/{SHOP}.json",
        ):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "stale"):
                p, e = self.project.copy(), self.export.copy()
                files = e if name in e else p
                files[name] += b" "
                assemble([p], e, self.kit)
        for key, value in (
            ("unknown", True),
            ("schema", "jh.building.v1"),
            ("id", "../outside"),
            ("buildings", {"../outside": {}}),
            ("boundary", {"outer_m": [], "holes_m": []}),
            ("world_key", "wrong"),
            ("grid", "wrong"),
            ("scenes", {}),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                spec = json.loads(self.project[SPEC])
                spec[key] = value
                assemble([{**self.project, SPEC: canonical(spec)}], self.export, self.kit)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            parse_project(b'{"id":"first","id":"second"}', self.kit.revision)
        self.project[f"{BUILD}/edits/extra.json"] = self.project[EDIT]
        with self.assertRaisesRegex(ValueError, "unlisted"):
            self.build()

    def test_stale_source_needs_explicit_rebase_or_identity_review(self):
        current = self.export.copy()
        current[SITE] = canonical({**json.loads(current[SITE]), "generation_key": "latest"})
        del current[BRIDGE]
        diff = compare_sources(self.project, self.export, current)
        self.assertEqual(set(diff), {SITE, BRIDGE})
        self.assertEqual(diff[SITE]["old_base"]["generation_key"], "0")
        self.assertEqual(diff[SITE]["new_base"]["generation_key"], "latest")
        self.assertEqual(diff[SITE]["authored"]["generation_key"], "corner_02")
        self.assertIsNone(diff[BRIDGE]["new_base"])
        # Even after the export and the project agree, the edit still pins the old base.
        self.export[SITE] = current[SITE]
        index, spec = json.loads(self.export[INDEX]), json.loads(self.project[SPEC])
        index["entries"][SHOP]["hashes"]["sites"] = spec["buildings"][SHOP]["site_sha256"] = digest(
            current[SITE]
        )
        self.export[INDEX], self.project[SPEC] = canonical(index), canonical(spec)
        with self.assertRaisesRegex(ValueError, "base"):
            self.build()

    def test_claims_are_unique_and_read_only_context_is_shared(self):
        other = self.project.copy()
        spec = json.loads(other[SPEC])
        spec["id"] = "station_rival"
        other[SPEC] = canonical(spec)
        with self.assertRaisesRegex(ValueError, "station_corner.*station_rival"):
            assemble([other, self.project], self.export, self.kit)
        # One owner for the building, one for the structure, both with read-only context.
        del spec["buildings"][SHOP]["edit_sha256"], other[EDIT]
        other[SPEC] = canonical(spec)
        own = json.loads(self.project[SPEC])
        del own["scenes"][CROSSING]["edit_sha256"], self.project[MOVE]
        self.project[SPEC] = canonical(own)
        a = assemble([self.project, other], self.export, self.kit)
        b = assemble([other, self.project], self.export, self.kit, workers=2)
        self.assertEqual(files_for(a), files_for(b))
        self.assertEqual(a[1][SHOP]["generation_key"], "corner_02")
        self.assertEqual(a[2][CROSSING]["objects"]["viaduct"]["piers"][0]["s_m"], 8)

    def test_cross_grid_transform_moves_ports_reserves_sockets_and_pier_feet(self):
        self.project[SPEC] = canonical({**json.loads(self.project[SPEC]), "grid": "assembly"})
        index = json.loads(self.export[INDEX])
        index["grids"]["next"] = {**index["grids"]["sample"], "id": "assembly"}
        self.export[INDEX] = canonical(index)
        with self.assertRaisesRegex(ValueError, "transform"):
            self.build()
        self.export["frames.json"] = canonical(
            {
                "target": "assembly",
                "datum": "synthetic datum",
                "transforms": {"demo_grid": {"offset_m": [-60, 45, -4], "yaw_deg": 90}},
            }
        )
        manifest, buildings, scenes = self.build()
        shop, group = buildings[SHOP], scenes[CROSSING]
        self.assertEqual(shop["anchor_m"], [-54, 33, -1])
        self.assertEqual(shop["sockets"][0]["grid_m"], [-54, 27.9995, -1])
        self.assertEqual(shop["yaw_deg"], 90)
        self.assertEqual(shop["input_sha256"], digest(self.export[SITE]))
        self.assertEqual(
            manifest["inputs"]["export/frames.json"], digest(self.export["frames.json"])
        )
        self.assertEqual(group["objects"]["viaduct"]["piers"][0]["at_m"], [-60, 57, -1])
        self.assertEqual(group["reserves"][0]["bottom_m"], 0)
        self.assertEqual(group["reserves"][0]["top_m"], 5)
        self.assertEqual(group["objects"]["street"]["origin_m"], [-80, 45, 0])
        index["grids"]["sample"]["elevation"] = "incompatible"
        self.export[INDEX] = canonical(index)
        with self.assertRaisesRegex(ValueError, "vertical"):
            self.build()

    def test_abort_does_not_replace_the_previous_review(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            project, export = root / "project", root / "export"
            stage(project, self.project)
            stage(export, self.export)
            previous, pending = root / "previous", root / "pending"
            build_district(project, export, previous, self.kit, base=True)
            original = read_tree(previous)
            with self.assertRaisesRegex(ValueError, "output"):
                build_district(project, export, previous, self.kit)
            with self.assertRaisesRegex(ValueError, "outside"):
                build_district(project, export, project / "pending", self.kit)
            with (
                patch.object(Path, "rename", side_effect=OSError("staging interrupted")),
                self.assertRaisesRegex(OSError, "interrupted"),
            ):
                build_district(project, export, pending, self.kit)
            self.assertFalse(pending.exists())
            self.assertFalse(list(root.glob(".review-*")))
            self.assertEqual(read_tree(previous), original)
            build_district(project, export, pending, self.kit)
            build_district(project, export, root / "rollback", self.kit, base=True)
            self.assertEqual(read_tree(root / "rollback"), original)
            self.assertEqual(read_tree(project), self.project)
            self.assertEqual(read_tree(export), self.export)
            self.assertEqual(read_tree(pending), files_for(self.build()))

    def add_neighbor(self, record):
        key = record["id"]
        index, spec = json.loads(self.export[INDEX]), json.loads(self.project[SPEC])
        hashes = {}
        for folder, doc in (
            ("sites", record),
            ("traits", companion(record, kit=self.kit)),
            ("evidence", {}),
        ):
            body = canonical(doc)
            self.export[f"{BUILD}/{folder}/{key}.json"] = body
            hashes[folder] = digest(body)
        index["entries"][key] = {"window": "sample", "hashes": hashes}
        spec["buildings"][key] = {"site_sha256": hashes["sites"], "traits_sha256": hashes["traits"]}
        self.export[INDEX], self.project[SPEC] = canonical(index), canonical(spec)

    def test_neighbor_remains_unique_and_unchanged(self):
        tower = example("tokyo_skytree", self.kit)
        tower["anchor_m"] = [200, 0, 0]
        self.add_neighbor(tower)
        old, revised = files_for(self.build(base=True)), files_for(self.build(workers=2))
        prefix = "buildings/" + tower["id"] + "/"
        self.assertEqual(
            {k: v for k, v in old.items() if k.startswith(prefix)},
            {k: v for k, v in revised.items() if k.startswith(prefix)},
        )
        self.assertEqual(len(json.loads(revised["build.json"])["buildings"]), 2)
        self.add_neighbor(dict(tower, id="another_site", anchor_m=[400, 0, 0]))
        with self.assertRaisesRegex(ValueError, "duplicate landmark"):
            self.build()

    def test_two_scene_owners_cannot_replace_the_same_child(self):
        rival = "station_rival"
        key = "second_crossing"
        scene = {**json.loads(self.export[BRIDGE]), "id": key}
        raw = self.export[f"{SCENE}/sites/{key}.json"] = canonical(scene)
        edit = json.loads(self.project[MOVE])
        edit["replacement"]["id"] = edit["id"] = key
        edit["base_sha256"] = digest(raw)
        other = {f"{SCENE}/edits/{key}.json": canonical(edit)}
        spec = json.loads(self.project[SPEC])
        spec["id"] = rival
        del spec["buildings"][SHOP]["edit_sha256"]
        row = spec["scenes"].pop(CROSSING)
        row["site_sha256"], row["edit_sha256"] = digest(raw), digest(canonical(edit))
        spec["scenes"][key] = row
        other[SPEC] = canonical(spec)
        with self.assertRaisesRegex(ValueError, "station_corner.*station_rival"):
            assemble([self.project, other], self.export, self.kit)

    def test_companion_only_project_and_invalid_original(self):
        spec = json.loads(self.project[SPEC])
        spec["scenes"] = {}
        row = spec["buildings"][SHOP]
        del row["edit_sha256"], self.project[EDIT], self.project[MOVE]
        t = json.loads(self.export[TRAITS])
        t["values"]["windows.tint"] = "mirror"
        t["origins"]["authored"] = ["windows.tint"]
        self.project[TRAITS] = canonical(t)
        row["replacement_traits_sha256"] = digest(self.project[TRAITS])
        self.project[SPEC] = canonical(spec)
        _, buildings, groups = self.build()
        self.assertFalse(groups)
        self.assertEqual(buildings[SHOP]["traits"], t)
        self.assertEqual(buildings[SHOP]["generation_key"], "0")
        # Valid replacement data must never make a damaged original look valid.
        index = json.loads(self.export[INDEX])
        t["values"]["windows.tint"] = "not_a_tint"
        self.export[TRAITS] = canonical(t)
        index["entries"][SHOP]["hashes"]["traits"] = row["traits_sha256"] = digest(
            self.export[TRAITS]
        )
        self.export[INDEX], self.project[SPEC] = canonical(index), canonical(spec)
        with self.assertRaisesRegex(ValueError, "windows.tint"):
            self.build()

    def test_wrong_grid_and_changed_catalog(self):
        index = json.loads(self.export[INDEX])
        index["entries"][SHOP]["window"] = "foreign"
        index["grids"]["foreign"] = {**index["grids"]["sample"], "id": "foreign_grid"}
        self.export[INDEX] = canonical(index)
        with self.assertRaisesRegex(ValueError, "grid"):
            self.build()
        index["entries"][SHOP]["window"] = "sample"
        index["catalog_sha256"] = digest(b"{}")
        self.export[INDEX] = canonical(index)
        self.export[BUILD + "/catalog.json"] = b"{}"
        with self.assertRaisesRegex(ValueError, "catalog"):
            self.build()

    def test_invalid_membership_and_disabled_edits(self):
        for ports in (["east", "east"], ["north", "east"], ["missing"]):
            spec = json.loads(self.project[SPEC])
            spec["scenes"][CROSSING]["external_ports"] = ports
            self.project[SPEC] = canonical(spec)
            with self.subTest(ports=ports), self.assertRaisesRegex(ValueError, "external"):
                self.build()
        spec["scenes"] = {}
        del spec["buildings"][SHOP]["edit_sha256"]
        with self.assertRaisesRegex(ValueError, "edit"):
            parse_project(canonical(spec), self.kit.revision)
