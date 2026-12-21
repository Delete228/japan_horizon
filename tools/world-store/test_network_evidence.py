# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic checks for the case-scoped geometry and photograph readers."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zlib

import context_layers
import network_evidence as evidence
import production
import source_area


def _edge(name, z, north=0., network="road"):
    return dict(id=name, network=network, structure="bridge", width_source="plateau",
                attrs={"name":"private_name"}, source="private_source", lanes=2,
                s_m=[0.,30.,60.], basis=["observed","inferred","authored"],
                samples=[[1000.+x,3000.+north,z,6.,.02] for x in (-30.,0.,30.)])


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        checks = dict(crossings=[
            dict(id="private_cross", x=1000., y=3000., a="private_rail", b="private_road",
                 upper="private_road", lower="private_rail", reason="insufficient_clearance",
                 clearance_m=2., required_m=5.)])
        self.data = dict(edges=[_edge("private_road",8.), _edge("private_rail",4.,network="rail"),
                                _edge("private_near",3.,10.), _edge("private_far",20.,900.)],
                         checks=checks)
        self.case = dict(kind="conflict", point=[1000.,3000.], edges=["private_road","private_rail"],
                         items=["private_cross"], causes={"insufficient_clearance":1,"private_cause":1})
        self.reader = evidence.Evidence(None,self.data)

    def call(self, name, **args):
        return self.reader.call(self.case,name,args)

    def test_aliases_local_profile_and_no_raw_annotations(self):
        self.data["edges"][0]["basis"][1] = "private_text"
        self.data["edges"][0]["issues"] = ["private_warning","grade_change"]
        saved = deepcopy(self.data)
        for tool in evidence.TOOLS:
            record = self.call(tool["name"])
            if not isinstance(record,bytes):
                self.assertNotIn("private", json.dumps(record,allow_nan=False))
        self.assertEqual(saved,self.data)
        self.assertEqual(self.call("get_area")["observation"]["upper"],"e0")
        self.assertEqual(self.call("get_object")["warnings"],["grade_change"])
        self.assertEqual(self.call("get_neighbors")["count"],1)
        self.assertEqual(self.call("get_object",edge="n0")["distance_m"],10.)
        samples = self.call("get_elevation_profile")["samples"]
        self.assertEqual(samples[1],[30.,0.,0.,8.,6.,.02,"unknown"])
        self.assertEqual(self.call("get_source_evidence")["basis"]["e0"]["height_counts"]["observed"],1)

    def test_section_crossfall_and_unknown_height(self):
        section = self.call("get_cross_section")
        self.assertEqual(section["right_east_north"],[0.,-1.])
        road = next(s for s in section["surfaces"] if s["edge"]=="e0")
        self.assertEqual((road["left_z_m"],road["right_z_m"]),(7.94,8.06))
        self.assertEqual(self.call("get_object",edge="e1")["network"],"rail")
        for sample in self.data["edges"][1]["samples"]:
            sample[2] = None
        rail = next(s for s in self.call("get_cross_section")["surfaces"] if s["edge"]=="e1")
        self.assertIsNone(rail["left_z_m"])

    def test_support_item_recenters_and_missing_turn_uses_aliases(self):
        self.case.update(kind="support",items=[["private_road",30.,30.,1],["private_road",50.,50.,1]])
        self.assertEqual(self.call("get_object",item=1)["station_m"],50.)
        self.assertNotEqual(self.call("get_map_image"),self.call("get_map_image",item=1))
        self.case.update(kind="turn",items=[["private_node","private_rail","private_road"]])
        self.assertEqual(self.call("get_area")["observation"],dict(incoming="e1",outgoing="e0"))

    def test_clearance_only_trial_changes_map_preview(self):
        original = self.call("get_map_image")
        data = deepcopy(self.data)
        data["checks"]["crossings"][0].update(clearance_m=5.,reason="estimated_terrain")
        after = evidence.Evidence(None,data).call(self.case,"get_map_image",{})
        self.assertNotEqual(original,after)

    def test_tool_boundaries(self):
        for name, args in [("get_object",dict(edge="private_road")),("get_object",dict(edge="n1")),
                           ("get_object",dict(item=1)),("get_area",dict(item=True)),
                           ("get_cross_section",dict(image="true")),("get_map_image",dict(radius_m=0)),
                           ("get_3d_view",dict(azimuth_deg=float("nan"))),
                           ("get_street_photos",dict(path="private.jpg")),
                           ("get_elevation_profile",dict(station_m=200)),("other",{})]:
            with self.subTest(name=name,args=args), self.assertRaises(ValueError):
                self.call(name,**args)

    def test_schematic_views_are_distinct_deterministic_pngs(self):
        views = [self.call("get_map_image"), self.call("get_3d_view"),
                 self.call("get_3d_view",azimuth_deg=90), self.call("get_cross_section",image=True),
                 self.call("get_3d_view",street=True)]
        self.assertEqual(views[1],self.call("get_3d_view"))
        self.assertEqual(len(set(views)),5)
        for png in views:
            self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
            w,h = struct.unpack_from(">II",png,16)
            self.assertEqual(len(zlib.decompress(png[41:-16])),(w*3+1)*h)

    def test_licensed_local_photo_only_and_never_invent_aerial_coverage(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        url = context_layers.PHOTO_HOSTS[0]+"fixture"
        key = sha256(url.encode()).hexdigest()
        meta = dict(license="CC0",credit="private_author",preview=key,
                    license_url="https://creativecommons.org/publicdomain/zero/1.0/",
                    source_url="https://commons.wikimedia.org/wiki/File:Example")
        photo = dict(kind="photo",attrs=meta,paths=[[[139.,35.]]])
        self.case.update(kind="turn",point=[0.,0.],items=[["private_node","private_rail","private_road"]])
        self.data.update(frame=source_area.make_frame([139.,35.,0.]))
        db = context_layers.connect(root)
        self.addCleanup(db.close)

        def pin(jpeg):
            with db:
                db.execute("INSERT OR REPLACE INTO photos VALUES (?,?,?,?)",
                           (key,url,jpeg,sha256(jpeg).hexdigest()))
            shot = production.pin(root/"world_sources"/"v1",dict(features=[photo]))
            self.data["input"] = production.pin(root/"network"/"v1",dict(shots=[dict(snapshot=shot)]))
            self.reader = evidence.Evidence(root,self.data)

        with patch.object(context_layers,"fetch",side_effect=AssertionError("offline")):
            clean = b"\xff\xd8\xff\xdbtest\xff\xd9"
            pin(clean)
            self.assertEqual(self.call("get_street_photos"),clean)
            self.assertEqual(self.call("get_aerial_image")["status"],"unavailable")
            self.assertEqual(self.call("get_street_photos",index=1)["status"],"unavailable")
            pin(b"\xff\xd8\xff\xe1private_exif\xff\xd9")
            self.assertEqual(self.call("get_street_photos")["status"],"unavailable")
            meta["license"] = "unknown"
            pin(clean)
            self.assertEqual(self.call("get_street_photos")["status"],"unavailable")
