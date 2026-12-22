# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic CityGML fixtures for the offline preview reader."""

import tempfile
import unittest
from pathlib import Path

import plateau


RING = """<g:LinearRing><g:posList>35 139 1 35 140 3 36 140 2 35 139 1</g:posList></g:LinearRing>"""
POLYGON = f"<g:Polygon><g:exterior>{RING}</g:exterior><g:interior>{RING}</g:interior></g:Polygon>"
MODEL = """<CityModel xmlns="http://www.opengis.net/citygml/2.0"
    xmlns:g="http://www.opengis.net/gml"
    xmlns:b="http://www.opengis.net/citygml/building/2.0"
    xmlns:t="http://www.opengis.net/citygml/transportation/2.0"
    xmlns:r="http://www.opengis.net/citygml/bridge/2.0"
    xmlns:w="http://www.opengis.net/citygml/waterbody/2.0"
    xmlns:f="http://www.opengis.net/citygml/cityfurniture/2.0">
    <g:boundedBy><g:Envelope srsName="http://www.opengis.net/def/crs/EPSG/0/6697"
        srsDimension="3"/></g:boundedBy>{}</CityModel>"""


def member(tag, source_id, body):
    return (
        f'<cityObjectMember><{tag} g:id="{source_id}">{body}'
        f'</{tag}></cityObjectMember>'
    )


class PlateauTests(unittest.TestCase):
    def parse(self, xml):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.gml"
            path.write_text(xml, encoding="utf-8")
            return list(plateau.read(path))

    def test_ground_wins_over_roof_and_unknowns_are_absent(self):
        building = f"""
            <b:measuredHeight uom="m">8.5</b:measuredHeight>
            <b:storeysAboveGround>2</b:storeysAboveGround><b:usage>401</b:usage>
            <b:lod0RoofEdge>{POLYGON}</b:lod0RoofEdge>
            <b:boundedBy><b:GroundSurface>
              <b:lod2MultiSurface>{POLYGON}</b:lod2MultiSurface>
            </b:GroundSurface></b:boundedBy>"""
        proxy = f"""
            <b:measuredHeight uom="m">-9999</b:measuredHeight>
            <b:storeysAboveGround>9999</b:storeysAboveGround><b:usage>461</b:usage>
            <b:lod0RoofEdge>{POLYGON}</b:lod0RoofEdge>"""
        a, b = self.parse(MODEL.format(
            member("b:Building", "a", building) + member("b:Building", "b", proxy)
        ))
        self.assertEqual(a[:3], ("building", "a", [[[139, 35], [140, 35], [140, 36], [139, 35]]]))
        self.assertEqual(a[3], dict(lod=2, geometry="GroundSurface", height_m=8.5, floors=2,
                                    usage="401", z_min_m=1, z_max_m=3))
        self.assertEqual(b[3], dict(lod=0, geometry="lod0RoofEdge"))

    def test_no_road_elevation_from_outline_and_no_duplicate_lods(self):
        road = f"<t:lod1MultiSurface>{POLYGON}</t:lod1MultiSurface><t:lod3MultiSurface/>"
        bridge = f"""<r:boundedBy><r:OuterFloorSurface>
          <r:lod2MultiSurface>{POLYGON}</r:lod2MultiSurface>
          </r:OuterFloorSurface></r:boundedBy>"""
        paint = f"""<f:function>1110</f:function><f:lod1Geometry>{POLYGON}</f:lod1Geometry>
          <f:lod3Geometry>{POLYGON}</f:lod3Geometry>"""
        a, b, c = self.parse(MODEL.format(
            member("t:Road", "r", road) + member("r:Bridge", "b", bridge)
            + member("f:CityFurniture", "p", paint)
        ))
        self.assertEqual([a[0], b[0], c[0]], ["road", "bridge", "furniture"])
        self.assertEqual(a[3], dict(lod=1, max_lod=3, geometry="lod1MultiSurface"))
        self.assertEqual(b[3], dict(lod=2, geometry="OuterFloorSurface", z_min_m=1, z_max_m=3))
        self.assertEqual((len(c[2]), c[3]["function"]), (1, "1110"))

    def test_bridge_roof_is_only_a_preview_outline(self):
        roof = f"""<r:boundedBy><r:RoofSurface>
          <r:lod2MultiSurface>{POLYGON}</r:lod2MultiSurface>
          </r:RoofSurface></r:boundedBy>"""
        item, = self.parse(MODEL.format(member("r:Bridge", "roofed", roof)))
        self.assertEqual(item[3], dict(lod=2, geometry="RoofSurface"))

    def test_water_uses_surface_triangles_only(self):
        water = f"""<w:lod0MultiCurve/><w:lod1MultiSurface><g:CompositeSurface>
          {POLYGON}{POLYGON.replace("140", "141")}</g:CompositeSurface></w:lod1MultiSurface>"""
        (kind, source_id, paths, attrs), = self.parse(MODEL.format(member("w:WaterBody", "w", water)))
        self.assertEqual((kind, source_id, len(paths)), ("water", "w", 2))
        self.assertEqual(attrs, dict(lod=1, geometry="lod1MultiSurface"))

    def test_invalid_files_raise(self):
        xml = MODEL.format(member("t:Road", "id", f"<t:lod1MultiSurface>{POLYGON}</t:lod1MultiSurface>"))
        for bad in (
            xml.replace("6697", "4326"), xml.replace('srsDimension="3"', 'srsDimension="2"'),
            xml.replace("<g:posList>", '<g:posList srsName="EPSG:4326">'),
            xml.replace('g:id="id"', ""), xml.replace("35 140 3", "35 140"),
            xml.replace("35 140 3", "35 140 NaN"), xml.replace("t:Road", "t:Unknown"),
            xml.replace(POLYGON, ""), MODEL.format(""), xml[:-10],
        ):
            with self.subTest(xml=bad), self.assertRaises(ValueError):
                self.parse(bad)


if __name__ == "__main__":
    unittest.main()
