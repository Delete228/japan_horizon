# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic rail topology and clipped profile checks without network access."""

from contextlib import closing
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import rail_links
import world_store


BOX = (139, 35, 139.004, 35.004)


def track(key, vertices, **tags):
    return dict(type="way", id=key, nodes=[p[0] for p in vertices],
                geometry=[dict(lon=139+x/1000, lat=35+y/1000) for _, x, y in vertices],
                tags=dict({"railway": "rail", "name": "Test line", "layer": "1",
                           "bridge": "yes", "gauge": "1067"}, **tags))


def approach(key, vertices):
    return track(key, vertices, bridge="no", embankment="yes")


class RailTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()

    def load(self, *ways):
        path = self.root/"rails.json"
        path.write_text(world_store.encode(dict(elements=ways)))
        entry = dict(key="test", path=path.name, format="overpass", crs="OGC:CRS84",
                     publisher="Fixture", credit="Fixture", license="Fixture", version="1",
                     url="https://example.org")
        with closing(world_store.connect(self.root, create=True)) as db, db:
            world_store.import_one(db, self.root, self.root, entry)
            return world_store.query(db, BOX, geometry=True)["features"]

    def runs(self, items):
        runs, warnings = rail_links.build(self.root, items, BOX)
        self.assertEqual(warnings, [])
        return runs

    def test_verified_endpoints_layer_change_and_interior_yard_branch(self):
        items = self.load(track(1, [(1, 1, 2), (2, 2, 2), (3, 3, 2)], width="6"),
                          track(2, [(4, 4, 2), (3, 3, 2)], layer="4"),
                          track(3, [(2, 2, 2), (5, 2, 3)], service="yard"),
                          track(4, [(6, 2, 1), (2, 2, 2)], tunnel="yes"))
        items[0]["attrs"].pop("width")
        before = deepcopy(items)
        main, end, yard = self.runs(items)
        self.assertEqual(items, before)
        self.assertEqual([p[4] for p in main["path"] if p[4]], ["n_1", "n_2", "n_3"])
        self.assertEqual(end["path"][-1][4], "n_3")
        self.assertEqual(yard["path"][0][4], "n_2")
        self.assertEqual([r["path"] for r in self.runs(items[::-1])],
                         [r["path"] for r in (main, end, yard)])

    def test_xy_intersection_without_a_shared_reference(self):
        items = self.load(track(1, [(1, 1, 2), (2, 2, 2), (3, 3, 2)]),
                          track(2, [(4, 2, 1), (5, 2, 2), (6, 2, 3)]))
        a, b = self.runs(items)
        self.assertFalse({p[4] for p in a["path"] if p[4]}.intersection(p[4] for p in b["path"]))

    def test_reject_conflicting_coordinates_and_stacked_through_tracks(self):
        items = self.load(track(1, [(1, 1, 2), (2, 2, 2), (3, 3, 2)]),
                          track(2, [(1, 2, 1), (2, 2, 2), (6, 2, 3)], layer="2"))
        runs, warnings = rail_links.build(self.root, items, BOX)
        self.assertTrue(warnings)
        self.assertEqual({p[4] for r in runs for p in r["path"] if p[4]}, {"n_3", "n_6"})

    def test_reentry_break_splits_runs_but_missing_observations_do_not(self):
        items = self.load(track(1, [(1, 1, 1), (2, 5, 1), (3, 5, 2), (4, 1, 2)]))
        a, b = [r["path"] for r in self.runs(items)]
        self.assertEqual((a[-1][0], b[0][0]), (BOX[2], BOX[2]))
        self.assertIsNone(a[-1][4])
        self.assertIsNone(b[0][4])
        a[0][2], a[-1][2], b[0][2] = 13, 14, 15
        items[0]["profile"] = [p[:4] for p in a] + [[*b[0][:2], None, b[0][3]]] + [p[:4] for p in b]
        before = deepcopy(items)
        self.assertEqual([r["path"] for r in self.runs(items)], [a, b])
        self.assertEqual(items, before)

    def test_short_approach_requires_verified_matching_ends_and_positive_evidence(self):
        items = self.load(track(1, [(1, 0, 1), (2, 1, 1)]),
                          approach(2, [(2, 1, 1), (3, 1.4, 1)]),
                          track(3, [(3, 1.4, 1), (4, 2, 1)], layer="2"))
        self.assertEqual([r["feature"] for r in self.runs(items) if r["connector"]], [1])
        for tags in (dict(layer="0"), dict(name="Other"), dict(embankment="no"), dict(gauge="1435")):
            changed = deepcopy(items)
            changed[1]["attrs"].update(tags)
            self.assertEqual(len(self.runs(changed)), 2)
        self.assertEqual(len(self.runs(items[:2])), 1)

    def test_boundary_approach_length_is_clipped(self):
        items = self.load(approach(1, [(1, -2, 1), (2, .3, 1)]),
                          track(2, [(2, .3, 1), (3, 3, 1)]),
                          approach(3, [(3, 3, 1), (4, 5, 1)]))
        connector, = [r for r in self.runs(items) if r["connector"]]
        self.assertEqual(connector["feature"], 0)
        self.assertIsNone(connector["path"][0][4])

    def test_missing_or_corrupt_source_keeps_individual_paths_isolated(self):
        items = self.load(track(1, [(1, 1, 2), (2, 2, 2)]),
                          track(2, [(2, 2, 2), (3, 3, 2)]),
                          approach(3, [(4, 5, 2), (3, 3, 2)]))
        next((self.root/"objects").iterdir()).write_text("damaged")
        for root in (None, self.root):
            runs, warnings = rail_links.build(root, items, BOX)
            self.assertTrue(warnings)
            self.assertEqual(len(runs), 2)
            self.assertTrue(all(p[4] is None for r in runs for p in r["path"]))
        self.assertEqual(rail_links.build(None, [], BOX), ([], []))


if __name__ == "__main__":
    unittest.main()
