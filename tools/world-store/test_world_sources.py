# SPDX-License-Identifier: GPL-3.0-only
"""End-to-end synthetic world sources, including overlapping surveys and a private revision store."""

from contextlib import closing, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import production
import registry
import source_inputs
import source_lineage
import world_sources as world
import world_store as store


def fixture(root):
    """A two-part building, a tenant and three linked street segments. All coordinates are invented."""
    entry = dict(key="ways", path="ways.json", format="overpass", crs="OGC:CRS84",
                 publisher="Test", url="https://example.org", license="Synthetic", credit="Test", version="1")
    points = [[139 + i*.001, 35] for i in range(4)]
    elements = [dict(type="way", id=i, tags=dict(highway="service"), nodes=[i, i+1],
                     geometry=[dict(lon=lon, lat=lat) for lon, lat in points[i-1:i+1]]) for i in (1, 2, 3)]
    (root / "ways.json").write_text(store.encode(dict(elements=elements)))
    rings = []
    for i in (1, 2):
        x = points[i][0]
        rings.append([[x, 35.0001], [x+.0001, 35.0001], [x, 35.0002], [x, 35.0001]])
    with closing(store.connect(root, create=True)) as db, db:
        store.import_one(db, root, root, entry)
        ways = next(store.inventory(db))
        shell = dict(format="citygml", crs="EPSG:6697", version="pilot")
        db.execute("INSERT INTO sources VALUES(?,?,?,?,?)", ("shell", store.encode(shell), "abc", 0, 1))
        db.execute("INSERT INTO features(source,id,kind,paths,attrs) VALUES(?,?,?,?,?)",
                   ("shell", "one", "building", store.encode(rings), "{}"))
    sources = dict(ways=ways, shell=dict(shell, sha256="abc"), sites=dict(version="test"))
    roads = [dict(world_id=f"road_{i}", kind="street", source="ways", source_key=f"osm/way/{i}/street",
                  id=f"ways/way/{i}", paths=[points[i-1:i+1]], attrs=dict(highway="service"))
             for i in (1, 2, 3)]
    house = dict(world_id="house", source="shell", id="shell/one", kind="building", attrs=dict(floors=2),
                 source_key="plateau/one", paths=rings[:1])
    place = dict(world_id="tenant", source="sites", id="sites/one", kind="place", within="house",
                 source_key="sites/one", paths=[[[139.00102, 35.00012]]], attrs={})
    with closing(sqlite3.connect(root / "identities.sqlite3")) as db, db:
        db.execute("CREATE TABLE bindings(key TEXT PRIMARY KEY,world_id TEXT NOT NULL)")
        db.executemany("INSERT INTO bindings VALUES(?,?)",
                       [(r["source_key"], r["world_id"]) for r in [*roads, house, place]])
    left = dict(bbox=[139, 34.999, 139.0017, 35.001], sources=sources, features=roads[:2]+[house, place],
                environment=dict(buildings=[dict(owner="house", record=dict(style="shop", era="unknown"))]))
    right = dict(bbox=[139.0014, 34.999, 139.003, 35.001], sources=sources,
                 features=roads[1:]+[dict(house, paths=rings[1:])])
    return [registry.save(root, d) for d in (left, right)]


class WorldSources(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.windows = fixture(self.root)

    def build(self, *args, **kwargs):
        return world.build(self.root, "pilot", *args, **kwargs)

    def inspect(self, owner=None):
        return world.inspect(self.root, "pilot", owner=owner)

    def edit(self, wid, **values):
        return dict(world_id=wid, base=self.inspect(wid)["base"], approved=True, **values)

    def test_coverage_cli_read_only(self):
        before = sorted(p.name for p in self.root.iterdir())
        for extra in ([], ["--json", "--blocked", "ways"]):
            out = StringIO()
            with redirect_stdout(out), patch("acquire._Downloads.get", side_effect=AssertionError):
                world.main(["--store", str(self.root), "coverage", "--window", self.windows[0], *extra])
            if extra:
                row = json.loads(out.getvalue())[0]["layers"][2]
                self.assertEqual(row["status"], "blocked")
                self.assertEqual(len(row["revisions"]["ways"]), 64)
            else:
                self.assertIn("road_heights", out.getvalue())
        self.assertEqual(before, sorted(p.name for p in self.root.iterdir()))

    def test_overlapping_windows_complete_paths_order_and_offline_replay(self):
        first = self.build(self.windows)
        self.assertIsNone(first["unresolved_approaches"])
        self.assertEqual((first["objects"], first["restored_paths"], first["boundaries"]), (5, 2, 2))
        self.assertEqual(len(self.inspect("house")["record"]["paths"]), 2)
        self.assertEqual(self.inspect("tenant")["dependencies"]["depends_on"], ["house"])
        obs = self.inspect("house")["observations"]
        proposals = next(o["proposals"] for o in obs if o["proposals"])
        self.assertEqual(proposals["style"]["state"], "generated")
        self.assertEqual(proposals["era"]["state"], "unknown")
        self.assertEqual(obs[0]["reference"]["crs"], "EPSG:6697")
        repeat = self.build(list(reversed(self.windows)))
        self.assertEqual(repeat["revision"], first["revision"])
        self.assertEqual(repeat["reused"], 5)
        fresh = world.build(self.root, "clean", list(reversed(self.windows)))
        self.assertEqual(fresh["revision"], first["revision"])
        with patch("registry.restore", side_effect=AssertionError), patch("world_store.connect", side_effect=AssertionError):
            self.assertTrue(world.verify(self.root, "pilot")["verified"])

    def test_nearby_growth_preserves_approved_edits_and_boundary_changes(self):
        initial = self.build([self.windows[0]])
        lock = self.edit("house", attrs=dict(floors=3), locked=True)
        world.apply(self.root, "pilot", dict(base=initial["revision"], edits=[lock]))
        grown = self.build(self.windows)
        self.assertEqual(self.inspect("house")["record"]["attrs"]["floors"], 3)
        seam = self.inspect("road_1")["boundaries"]["street:2"]
        move = self.edit("road_1", boundary=dict(id="street:2", base=seam["base"], at=[139.001, 35.00001]))
        change = dict(base=grown["revision"], edits=[lock, move])
        changed = world.apply(self.root, "pilot", change)
        self.assertEqual(changed["rebuilt"], 2)
        self.assertEqual(self.inspect("road_2")["record"]["paths"][0][0], move["boundary"]["at"])
        self.assertEqual(world.verify(self.root, "pilot")["revision"], changed["revision"])
        with self.assertRaisesRegex(ValueError, "current project"):
            world.apply(self.root, "pilot", change)
        self.assertEqual(world.verify(self.root, "pilot", initial["revision"])["edits"], 0)
        immutable = self.inspect("house")["record"]
        self.assertTrue(immutable["fields"]["floors"]["approved"])
        self.assertEqual(self.build()["rebuilt"], 0)
        self.assertEqual(self.inspect("house")["record"], immutable)

    def test_context_read_only_and_publication_failure_is_atomic(self):
        route = dict(type="LineString", coordinates=[[139.00096, 34.9998], [139.00096, 35.0002]])
        base = self.build(geometry=route, margin_m=70)
        self.assertEqual(self.inspect()["manifest"]["area"]["core"], ["road_1"])
        self.assertTrue(base["survey_bounds_covered"])
        self.assertIsInstance(base["unresolved_approaches"], int)
        self.assertGreater(base["context"], 0)
        with self.assertRaisesRegex(ValueError, "context"):
            world.apply(self.root, "pilot", dict(base=base["revision"], edits=[self.edit("house", locked=True)]))
        self.assertEqual(self.inspect()["history"], [base["revision"]])
        seam = self.inspect("road_1")["boundaries"]["street:2"]
        move = self.edit("road_1", boundary=dict(id="street:2", base=seam["base"], at=[139.001, 35.00001]))
        with self.assertRaisesRegex(ValueError, "context"):
            world.apply(self.root, "pilot", dict(base=base["revision"], edits=[move]))
        self.assertEqual(self.inspect()["history"], [base["revision"]])
        self.assertFalse(self.build(geometry=route, margin_m=300)["survey_bounds_covered"])

    def test_shared_edit_stays_inside_selected_and_surveyed_area(self):
        route = dict(type="LineString", coordinates=[[139.001, 34.9998], [139.001, 35.0002]])
        base = self.build(geometry=route, margin_m=10)
        seam = self.inspect("road_1")["boundaries"]["street:2"]
        for at in ([139.001, 35.0008], [140, 36]):
            move = self.edit("road_1", boundary=dict(id="street:2", base=seam["base"], at=at))
            with self.assertRaisesRegex(ValueError, "outside"):
                world.apply(self.root, "pilot", dict(base=base["revision"], edits=[move]))
        self.assertEqual(self.inspect()["history"], [base["revision"]])

    def test_retired_ids_never_redirect_or_rewrite_history(self):
        initial = self.build()
        split = dict(before=["road_1"], after=["road_2", "road_3"], approved=True, reason="Synthetic split")
        event = source_lineage.register(self.root, split)
        self.assertEqual(event, source_lineage.register(self.root, dict(split, after=split["after"][::-1])))
        with self.assertRaisesRegex(ValueError, "retired"):
            self.build()
        with self.assertRaisesRegex(ValueError, "Identity registry"):
            world.apply(self.root, "pilot", dict(base=initial["revision"], edits=[]))
        for bad in (dict(split, approved=False), dict(split, before=["absent"]),
                    dict(split, after=["house"]), dict(split, before=split["after"], after=["road_1"])):
            with self.assertRaises(ValueError):
                source_lineage.register(self.root, bad)
        merge = dict(split, before=["road_2", "road_3"], after=["house"])
        source_lineage.register(self.root, merge)
        self.assertEqual(source_lineage.mappings(source_lineage.history(self.root)),
                         dict(road_1=["road_2", "road_3"], road_2=["house"], road_3=["house"]))
        self.assertEqual(world.verify(self.root, "pilot")["revision"], initial["revision"])

    def test_explicit_rebase_after_split_checks_current_revision(self):
        old = self.build([self.windows[0]])
        lock = self.edit("road_1", locked=True)
        edited = world.apply(self.root, "pilot", dict(base=old["revision"], edits=[lock]))
        source_lineage.register(self.root, dict(before=["road_1"], after=["road_2", "road_3"],
                                                approved=True, reason="Split after survey"))
        with self.assertRaisesRegex(ValueError, "Retired target"):
            self.build([self.windows[1]])
        with self.assertRaisesRegex(ValueError, "current project"):
            self.build([self.windows[1]], replacement=dict(base=old["revision"], edits=[]))
        self.build([self.windows[1]], replacement=dict(base=edited["revision"], edits=[]))
        self.assertEqual(world.verify(self.root, "pilot")["edits"], 0)
        self.assertEqual(world.verify(self.root, "pilot", edited["revision"])["edits"], 1)

    def test_disagreement_across_ways_and_windows_withholds_shared_point(self):
        data = registry.restore(self.root, self.windows[0], False)
        first = source_inputs.freeze(self.root, data)
        samples = {}
        for i, pair in enumerate(((3, 3), (3.4, 3), (3, 2.6))):
            snap = deepcopy(first)
            for f in snap["features"]:
                if f["kind"] == "street":
                    z = pair[0] if f["world_id"] == "road_1" else pair[1]
                    f["profile"] = [[139.001, 35, z]]
            samples[str(i)] = snap
        records, _ = source_inputs.reconcile(samples)
        self.assertEqual(records["road_1"]["withheld_nodes"], [2])
        self.assertEqual(records["road_2"]["node_ids"], [None, 3])

    def test_refuse_changed_catalog_or_corrupt_snapshot(self):
        self.build()
        data = registry.restore(self.root, self.windows[0], False)
        changed = deepcopy(data)
        changed["sources"]["shell"]["sha256"] = "bad"
        with self.assertRaisesRegex(ValueError, "catalog revision"):
            source_inputs.freeze(self.root, changed)
        manifest = self.inspect()["manifest"]
        key = manifest["windows"][self.windows[0]]["snapshot"]
        (world._base(self.root) / "objects" / (key + ".json.gz")).write_bytes(b"damaged")
        with self.assertRaises(OSError):
            world.verify(self.root, "pilot")

    def test_bad_pinned_run_and_crossing_isolation(self):
        base = production.folder(self.root, "test")
        d = registry.restore(self.root, self.windows[0], False)
        d["graph"] = dict(nodes=[dict(osm_id=2, grade_conflict=True)])
        tile = dict(window=d["window"], bbox=d["bbox"], source=production.pin(base, d), status="ready")
        state = dict(schema=production.SCHEMA, run="test", tiles=[tile])
        production.save(base, state)
        self.assertEqual(self.build(run="test")["boundaries"], 0)
        state["result"] = production.pin(base, dict(sources={}))
        production.save(base, state)
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.build(run="test")


if __name__ == "__main__":
    unittest.main()
