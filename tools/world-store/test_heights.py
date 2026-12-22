# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic PLATEAU surfaces, including local road polygon references."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import heights
from test_plateau import MODEL, member
import world_store as store


WINDOW = (139, 35, 140, 36)


def triangle(z, key=""):
    ident = f' g:id="{key}"' if key else ""
    return f"""<g:Polygon{ident}><g:exterior><g:LinearRing><g:posList>
      35 139 {z} 35 140 {z} 36 140 {z} 35 139 {z}
      </g:posList></g:LinearRing></g:exterior></g:Polygon>"""


OUTLINE = f"<t:lod1MultiSurface>{triangle(0)}</t:lod1MultiSurface>"


class HeightTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.db = store.connect(self.root, create=True)
        self.addCleanup(self.db.close)

    def load(self, *members):
        raw = self.root / "sample.gml"
        raw.write_text(MODEL.format("".join(members)), encoding="utf-8")
        entry = dict(key="source", path=raw.name, format="citygml", crs="EPSG:6697",
                     publisher="Test", license="Synthetic", version="1",
                     credit="Test", url="https://example.org")
        manifest = self.root / "manifest.json"
        manifest.write_text(store.encode({"sources": [entry]}), encoding="utf-8")
        store.ingest(self.db, self.root, manifest)
        return store.query(self.db, WINDOW, geometry=True)["features"]

    def test_local_lod3_links_axis_order_and_cache_reuse(self):
        road = OUTLINE + f"""
          <t:trafficArea><t:TrafficArea><t:lod3MultiSurface>
            {triangle(3, "near").replace("35 140 3", "35 140 0")}
            {triangle(9, "away").replace("139", "141").replace("140", "142")}
            {triangle(6, "unused")}
          </t:lod3MultiSurface></t:TrafficArea></t:trafficArea>
          <t:lod3MultiSurface xmlns:x="http://www.w3.org/1999/xlink">
            <g:surfaceMember x:href="#near"/><g:surfaceMember x:href="#near"/>
            <g:surfaceMember x:href="#away"/>
            <g:surfaceMember x:href="https://example.org/data#unused"/>
          </t:lod3MultiSurface>"""
        features = self.load(member("t:Road", "r", road))
        heights.enrich(self.root, features, WINDOW)
        self.assertEqual(features[0]["surfaces"], {
            "deck": [[[139, 35, 3], [140, 35, 0], [140, 36, 3], [139, 35, 3]]]
        })
        with patch("plateau._members", side_effect=AssertionError("Unexpected reparse")):
            heights.enrich(self.root, features, (141, 35, 142, 36))
            self.assertEqual(features[0]["surfaces"]["deck"][0][0], [141, 35, 9])
            heights.enrich(self.root, features, (130, 30, 131, 31))
            self.assertNotIn("surfaces", features[0])

    def test_bridge_separates_deck_and_underside_from_wall_and_ground(self):
        body = "".join(
            f"<r:boundedBy><r:{tag}><r:lod2MultiSurface>{triangle(z)}"
            f"</r:lod2MultiSurface></r:{tag}></r:boundedBy>"
            for tag, z in (("OuterFloorSurface", 6), ("OuterCeilingSurface", 4.5),
                           ("WallSurface", 5), ("GroundSurface", 1))
        )
        features = self.load(member("r:Bridge", "b", body))
        heights.enrich(self.root, features, WINDOW)
        faces = features[0]["surfaces"]
        self.assertEqual({k: [r[0][2] for r in v] for k, v in faces.items()},
                         {"deck": [6], "underside": [4.5]})

    def test_omit_placeholders_holes_and_unusable_faces(self):
        bad = (triangle(0), triangle(9999), triangle("NaN"), triangle(5).replace("36", "35"),
               triangle(5).replace("</g:Polygon>", "<g:interior/></g:Polygon>"))
        body = f"<t:lod2MultiSurface>{triangle(4)}</t:lod2MultiSurface>"
        features = self.load(
            member("t:Road", "a", OUTLINE + body),
            member("t:Road", "b", OUTLINE + f"<t:lod3MultiSurface>{''.join(bad)}</t:lod3MultiSurface>"),
            member("t:Road", "c", OUTLINE + f"<t:lod3MultiSurface>{triangle(-1)}</t:lod3MultiSurface>")
        )
        heights.enrich(self.root, features, WINDOW)
        self.assertNotIn("surfaces", features[0])
        self.assertNotIn("surfaces", features[1])
        self.assertEqual(features[2]["surfaces"]["deck"][0][0][2], -1)

    def test_damaged_source_cannot_seed_a_new_cache(self):
        features = self.load(member("t:Road", "a", OUTLINE))
        (self.root / next(store.inventory(self.db))["path"]).write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError, "Damaged"):
            heights.enrich(self.root, features, WINDOW)
        self.assertFalse((self.root / "derived").exists())


if __name__ == "__main__":
    unittest.main()
