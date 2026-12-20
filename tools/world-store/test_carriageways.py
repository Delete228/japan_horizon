# SPDX-License-Identifier: GPL-3.0-only
"""Exercise street design against synthetic sources without downloads."""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import carriageways as roads


BOX = (139, 35, 139.001, 35.001)
GRID = dict(bbox=BOX, cols=2, rows=2, z_m=[3, 5, 7, 11])


def street(**attrs):
    return dict(kind="street", attrs=dict(dict(highway="residential"), **attrs), profile=[])


def line(zs, **attrs):
    return dict(street(**attrs), profile=[[139.0005, 35.0003+i*3/110950, z, i*3]
                                          for i, z in enumerate(zs)])


def fixture(folder, code="1000"):
    """Synthetic carriageway 7.2 m wide, crossing every profile position in line()."""
    model = f"""<core:CityModel xmlns:core="http://www.opengis.net/citygml/2.0"
        xmlns:tran="http://www.opengis.net/citygml/transportation/2.0" xmlns:gml="http://www.opengis.net/gml">
      <gml:Envelope srsName="EPSG:6697"/>
      <core:cityObjectMember>
        <tran:Road gml:id="test">
          <tran:trafficArea><tran:TrafficArea>
            <tran:function>{code}</tran:function>
            <tran:lod2MultiSurface>
              <gml:MultiSurface><gml:surfaceMember><gml:Polygon>
                <gml:exterior><gml:LinearRing>
                  <gml:posList>35 139.0004605 0 35 139.0005395 0 35.001 139.0005395 0
                   35.001 139.0004605 0 35 139.0004605 0</gml:posList>
                </gml:LinearRing></gml:exterior>
              </gml:Polygon></gml:surfaceMember></gml:MultiSurface>
            </tran:lod2MultiSurface>
          </tran:TrafficArea></tran:trafficArea>
        </tran:Road>
      </core:cityObjectMember>
    </core:CityModel>""".encode()
    digest = sha256(model).hexdigest()
    (folder/"objects").mkdir(exist_ok=True)
    (folder/"objects"/digest).write_bytes(model)
    return {"gml": dict(sha256=digest)}


class CarriagewayTests(unittest.TestCase):
    def test_distinct_materials_without_class_inference(self):
        raw = ["asphalt", "concrete:plates", "paving_stones", "paved", "earth", "fine_gravel",
               "unpaved", "asphalt;gravel"]
        items = [street(surface=value) for value in raw] + [street(highway="track", tracktype="grade1")]
        stats = roads.build(items, {}, BOX)
        self.assertEqual([f["design"]["surface"] for f in items],
                         ["asphalt", "concrete", "paving", "paved", "dirt", "gravel", "unpaved",
                          "unknown", "unknown"])
        self.assertEqual(stats["surfaces"]["unknown"], 2)
        self.assertEqual(items[-1]["design"]["class"], "track")

    def test_directions_and_supporting_lane_tags(self):
        pair = street(**{"lanes:forward": "1", "lanes:backward": "2"})
        backwards = street(lanes="2", oneway="-1", highway="motorway_link")
        conditional = street(oneway="yes", **{"oneway:conditional": "no @ (Su)"})
        conflict = street(lanes="2", **pair["attrs"])
        shared = street(**{"lanes:forward": "2", "lanes:backward": "1", "lanes:both_ways": "1"})
        roads.build([pair, backwards, conditional, conflict, shared], {}, BOX)
        self.assertEqual(pair["design"]["lanes"], 3)
        self.assertEqual(pair["design"]["lanes_source"], "osm-directional")
        self.assertEqual(backwards["design"]["class"], "ramp")
        self.assertEqual(backwards["design"]["lanes_backward"], 2)
        self.assertIsNone(conditional["design"]["lanes_forward"])
        self.assertEqual(conflict["design"]["lanes"], 2)
        self.assertIsNone(conflict["design"]["lanes_backward"])
        self.assertIn("Conflicting directional lanes", conflict["design"]["issues"])
        self.assertEqual(shared["design"]["lanes"], 4)

    def test_explicit_width_ranges_and_ambiguous_inputs(self):
        exact = street(width="6 m", lanes="2")
        estimated = street(est_width="1.5m〜3.0m")
        bad = street(width="15 ft", lanes="1;2", est_width="2.5-1")
        first = street(width="7", **{"width:carriageway": "5.25"})
        roads.build([exact, estimated, bad, first], {}, BOX)
        self.assertEqual(exact["design"]["width_m"], 6)
        self.assertEqual(exact["design"]["width_source"], "osm")
        self.assertEqual(estimated["design"]["width_m"], 2.25)
        self.assertEqual(estimated["design"]["width_source"], "osm-estimate")
        self.assertEqual(bad["design"]["width_source"], "class-estimate")
        self.assertEqual(first["design"]["width_m"], 5.25)

    def test_confirmed_carriageway_and_width_conflict(self):
        f = dict(line([4]*10), evidence={"matches": {"gml/test": 10}})
        tagged = deepcopy(f)
        tagged["attrs"]["width"] = "4"
        with TemporaryDirectory() as temp:
            root = Path(temp)
            sources = fixture(root)
            roads.build([f, tagged], {}, BOX, root=root, sources=sources)
            self.assertEqual(f["design"]["width_source"], "plateau")
            self.assertAlmostEqual(f["design"]["width_m"], 7.2, delta=.03)
            self.assertEqual(f["design"]["width_evidence"]["cuts"], 8)
            self.assertEqual(tagged["design"]["width_source"], "osm")
            self.assertEqual(tagged["design"]["width_m"], 4)
            self.assertIn("Road section differs from tagged width", tagged["design"]["issues"])
            for code in ("1020", "2000"):
                roads.build([f], {}, BOX, root=root, sources=fixture(root, code))
                self.assertIsNone(f["design"]["width_evidence"])
            (root/"objects"/sources["gml"]["sha256"]).write_bytes(b"changed")
            stats = roads.build([f], {}, BOX, root=root, sources=sources)
            self.assertEqual(len(stats["warnings"]), 1)
            self.assertEqual(f["design"]["width_source"], "class-estimate")

    def test_no_width_for_ambiguous_or_off_center_sections(self):
        ring = [(139, 35), (139.001, 35), (139.001, 35.001), (139, 35.001), (139, 35)]
        plans = {"road/a": [((139, 139.001, 35, 35.001), ring)]}
        f = dict(line([4]*10), evidence={"matches": {"road/a": 10}})
        self.assertTrue(roads._observations(f, plans, 10000))
        plans["road/a"] *= 2
        self.assertIsNone(roads._observations(f, plans, 10000))
        plans["road/a"].pop()
        for p in f["profile"]:
            p[0] = 139.00095
        self.assertIsNone(roads._observations(f, plans, 10000))

    def test_short_missing_interval_only_and_source_profile_unchanged(self):
        a = line([None, 4, None, 4.3, None])
        b = line([4]+[None]*4+[4])
        c = line([4, None, 9])
        d = dict(line([4, None, 4]), evidence={"gaps": {"multiple road faces": 1}})
        raw = deepcopy(a)
        roads.build([a, b, c, d], GRID, BOX)
        self.assertEqual(a["profile"], raw["profile"])
        self.assertEqual(a["design"]["profile"][2][2:], [4.15, 6, "interpolated"])
        for item, index in [(a, 0), (a, 4), (b, 2), (c, 1), (d, 1)]:
            self.assertIsNone(item["design"]["profile"][index][2])

    def test_terrain_diagonal_and_gaps(self):
        self.assertEqual(roads.ground(GRID, 139.0005, 35.0005), 7)
        self.assertEqual(roads.ground(GRID, 139.00075, 35.00075), 6)
        self.assertIsNone(roads.ground(GRID, 138.99, 35))
        empty = dict(GRID, z_m=[None, 5, 7, 11])
        self.assertIsNone(roads.ground(empty, 139.0001, 35.0009))
        self.assertEqual(roads.ground(empty, 139.00075, 35.00025), 8.5)
        self.assertEqual(roads.ground(empty, 139.001, 35.001), 5)
        a = line([None]*3)
        a["profile"].insert(1, a["profile"][1].copy())
        stats = roads.build([a], GRID, BOX)
        self.assertEqual(stats["samples"], {"terrain": 3, "unknown": 1})
        self.assertIsNone(a["design"]["profile"][1][2])

    def test_never_drape_unsupported_strata(self):
        ways = [line([None]*3, **tags) for tags in (
            {"tunnel": "yes"}, {"bridge": "yes"}, {"layer": "-1"}, {"covered": "yes"},
            {"location": "underground"}, {"bridge": "yes", "tunnel": "yes"})]
        outside = {"kind": "railway"}
        roads.build(ways+[outside], GRID, BOX)
        self.assertTrue(all(p[2] is None for way in ways for p in way["design"]["profile"]))
        self.assertNotIn("design", outside)
        bridge = line([3, None, 3], bridge="yes")
        roads.build([bridge], GRID, BOX)
        self.assertEqual(bridge["design"]["profile"][0][2], 3)
        self.assertIsNone(bridge["design"]["profile"][1][2])


if __name__ == "__main__":
    unittest.main()
