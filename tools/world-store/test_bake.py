# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic desktop districts. Never read or replace the player's installed map."""

from collections import Counter
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zlib

import authoring
import bake
import bake_studio as detail
import install_map
import production as p
import registry
import studio_store as studio
from test_environment import area


def triangle(x=1., name="SOLID"):
    """A minimal Studio export with a distinguishable UV, color and position per LOD."""
    info = dict(asset=dict(version="2.0", generator="Japan Horizon building kit v1"),
                scene=0, scenes=[dict(nodes=[0])], nodes=[dict(mesh=0)], buffers=[dict(byteLength=60)],
                meshes=[dict(primitives=[dict(material=0, attributes=dict(POSITION=0, TEXCOORD_0=1))])],
                bufferViews=[dict(buffer=0, byteOffset=0, byteLength=60, byteStride=20)],
                accessors=[dict(bufferView=0, componentType=5126, count=3, type="VEC3",
                                min=[0,0,0], max=[x,1,2]),
                           dict(bufferView=0, componentType=5126, count=3, type="VEC2", byteOffset=12)],
                materials=[dict(name=name, pbrMetallicRoughness=dict(baseColorFactor=[.5,.25,1.,1.]))])
    header = json.dumps(info).encode()
    header += b" "*(-len(header)%4)
    vertices = struct.pack("<15f", 0,0,0,0,0, x,0,2,1,.125, 0,1,0,0,1)
    return (struct.pack("<4sIII4s", b"glTF", 2, 28+len(header)+len(vertices), len(header), b"JSON")
            +header+struct.pack("<I4s", len(vertices), b"BIN\0")+vertices)


def sections(data):
    magic, size, length, crc, models = struct.unpack_from("<8sIIII", data)
    core, index = data[24:24+size], data[24+size:24+size+length]
    if magic != b"JHMAP002" or zlib.crc32(index) != crc:
        raise AssertionError("Invalid Studio header")
    return core, index, models, data[24+size+length:]


class DeviceTests(unittest.TestCase):
    def test_streaming_large_district_uses_bounded_reads(self):
        core = b"JHMAP001"+struct.pack("<I", zlib.crc32(b"payload"))+b"payload"
        group, _, _ = detail.groups(triangle(), {"SOLID"})
        compressed = zlib.compress(group*512, 0)
        lod = struct.pack("<III", len(compressed), len(group)*512, 3*512)
        entry = struct.pack("<5fIII", 0,0,0,0,3,0,0,0)+lod*3
        index = entry*100
        header = struct.pack("<8sIIII", b"JHMAP002", len(core), len(index), zlib.crc32(index), 100)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"large.jhmap"
            digest = hashlib.sha256()
            with path.open("wb") as stream:
                for part in [header, core, index]+[compressed]*300:
                    digest.update(part)
                    stream.write(part)
            self.assertGreater(path.stat().st_size, 16 << 20)
            with path.open("rb") as source:
                read = source.read
                def bounded(size):
                    self.assertTrue(0 <= size <= len(compressed))
                    return read(size)
                with patch.object(source, "read", bounded), patch.object(Path, "open", return_value=source):
                    self.assertEqual(install_map.checksum(path), digest.hexdigest())

    @patch("install_map.subprocess.run")
    def test_device_transfer_checks_digest_before_rename(self, adb):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"map.jhmap"
            path.write_bytes(b"JHMAP001"+bytes(12))
            with self.assertRaisesRegex(ValueError, "checksum"):
                install_map.install(path, "device")
            adb.assert_not_called()
            payload = b"test payload"
            data = b"JHMAP001"+struct.pack("<I", zlib.crc32(payload))+payload
            path.write_bytes(data)
            adb.return_value.stdout = "package:base.apk"
            with self.assertRaisesRegex(ValueError, "Transfer mismatch"):
                install_map.install(path, "device")
            calls = [call.args[0] for call in adb.call_args_list]
            self.assertTrue(all(cmd[:3] == ["adb", "-s", "device"] for cmd in calls))
            self.assertFalse(any("mv" in cmd for cmd in calls))
            self.assertEqual(calls[-1][3:6], ["shell", "rm", "-f"])
            self.assertTrue(calls[-1][-1].endswith(".pending"))
            digest = hashlib.sha256(data).hexdigest()
            adb.return_value.stdout = "package:base.apk"
            def response(cmd, **kwargs):
                if "sha256sum" in cmd:
                    adb.return_value.stdout = digest+"  "+cmd[-1]
                return adb.return_value
            adb.side_effect = response
            self.assertEqual(install_map.install(path, "device"), digest)
            move = adb.call_args.args[0]
            self.assertEqual(move[3:6], ["shell", "mv", "-f"])
            self.assertEqual(move[-1], install_map.DESTINATION)
            self.assertEqual(move[-2], adb.call_args_list[-2].args[0][-1])


class GeometryTests(unittest.TestCase):
    def setUp(self):
        grid = dict(origin_lon_lat=[0, 0], meters_per_degree=[100000, 100000])
        self.ground = bake.Ground(grid, [[-.00025, -.00025, .00025, .00025]])
        self.ground.h[:] = [4]*len(self.ground.h)

    def test_triangle_diagonal_and_terrain_coverage(self):
        g = self.ground
        self.assertEqual(g.xz(.0001, .0001), (10, -10))
        g.h[g.cols+1] = 8
        self.assertEqual(g.height(g.x+1, g.z+1), 4)
        self.assertEqual(g.height(g.x+1.5, g.z+1.5), 6)
        g.h[0] = None
        self.assertEqual(g.finish(), 1)
        self.assertTrue(all(4 <= h <= 8 for h in g.h))
        g.h[1:] = [None]*(len(g.h)-1)
        with self.assertRaises(ValueError):
            g.finish()

    def test_street_below_rail_keeps_its_own_height_and_width(self):
        surface = [[-.0001, 0, 4], [.0001, 0, 4]]
        deck = [[-.0001, 0, 12], [.0001, 0, 12]]
        street, = bake.profile(self.ground, surface, 8, 0)
        rail, = bake.profile(self.ground, deck, 5, 2)
        self.assertEqual(street, (-10., 4.08, 0., 10., 4.08, 0., 4., 0))
        self.assertEqual(rail, (-10., 12., 0., 10., 12., 0., 2.5, 2))

    def test_unobserved_motorway_uses_deck_and_preserves_the_street_below(self):
        grades = bake.grades
        ground = self.ground
        paths = [[[x, 0, None] for x in (-0.0001, 0, 0.0001)],
                 [[0, z, None] for z in (-0.0001, 0, 0.0001)]]
        counts = Counter()
        deck = [[[-0.0002,-0.0002,12], [0.0002,-0.0002,12], [0,0.0002,12]]]
        faces = grades.deck_index(dict(bbox=[-.001,-.001,.001,.001],
                                      features=[dict(kind="bridge", surfaces={"deck": deck})]))
        grades.bridge_samples(dict(attrs={"highway":"motorway"}, design={"profile":paths[0]}), faces, counts)
        grades.approaches(ground, [(paths[0],7,1), (paths[1],6,0)], [paths[0]], counts)
        self.assertEqual(paths[0][1][2], 12)
        self.assertEqual(paths[1][1][2], 4)
        self.assertGreaterEqual(counts["deck_samples"], 1)

    def test_rail_taper_requires_identity_and_preserves_a_restored_anchor(self):
        a = [[0,0,10,0,"restored"], [.001,0,10,100,"estimated"]]
        b = [[0,0,14,0,"estimated"], [-.001,0,14,100,"estimated"]]
        counts = Counter()
        bake.grades.rail_joins([("west","r",a), ("east","s",b)], counts)
        self.assertEqual(b[0][2], 14)
        bake.grades.rail_joins([("west","r",a), ("east","r",b)], counts)
        self.assertEqual((a[0][2],b[0][2],b[1][2]), (10,10,14))
        self.assertEqual(counts["rail_tapers"], 1)

    def test_clearance_cut_keeps_side_walls_and_upper_floor(self):
        road = (-10,4,0,10,4,0,2,0)
        box = (0,10,0,5,6,5,0,0xffffff,0)
        cuts = []
        pieces = list(bake.openings([road], [box], Counter(), cuts))
        self.assertEqual(len(cuts), 1)
        self.assertEqual(tuple(round(v, 4) for v in cuts[0]), (0,5.7,0,5,1.7,2,0))
        self.assertEqual(len(pieces), 3)
        for x,y,z,hw,hh,hd,*_ in pieces:
            self.assertTrue(abs(z)-hd >= 2 or y-hh >= 7.39)
        self.assertEqual(list(bake.openings([(*road[:-1],2)], [box], Counter())), [box])
        with self.assertRaises(ValueError):
            bake.encode(self.ground, [(-10,4,0,-10,4,0,2,0)], [], {})

    def test_start_checks_both_directions_and_overhead_clearance(self):
        road = (-20, 4.08, 0, 20, 4.08, 0, 3, 0)
        pier = (10, 6, 0, 1, 2, 1, .2, 0, 1)
        upper = (0, 12, 0, 5, 3, 4, 0, 0, 0)
        spawn, clear = bake.safe_start(self.ground, [road], [pier, upper])
        self.assertGreaterEqual(clear, 16)
        self.assertAlmostEqual(spawn[3], -math.pi/2)
        with self.assertRaises(ValueError):
            bake.safe_start(self.ground, [road], [(0, 6, *upper[2:])])
        for kind in (1, 2, 4):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                bake.safe_start(self.ground, [(*road[:-1], kind)], [])

    def test_courtyard_and_raised_passage_remain_open(self):
        volume = dict(outer_m=[[-5, -4], [5, -4], [5, 4], [-5, 4]],
                      holes_m=[[[-2, -2], [2, -2], [2, 2], [-2, 2]]],
                      height_m=3, base_m=5)
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            resolved = p.pin(folder, dict(id="site", grid="grid", obstacles=[volume]))
            traits = p.pin(folder, dict(id="site", values={"facade.wall_color": "#123456"}))
            model = dict(grid="grid", origin=[0, 0, 40], yaw=90, resolved=resolved, traits=traits)
            blocks = list(bake.building(self.ground, folder, "site", model))
        self.assertAlmostEqual(sum(4*b[3]*b[5] for b in blocks), 80-16)
        for x, y, z, hw, hh, hd, yaw, color, kind in blocks:
            self.assertAlmostEqual(yaw, math.pi/2)
            self.assertGreaterEqual(max(abs(x)-hd, abs(z)-hw), 2-1e-6)
            self.assertEqual((y-hh, y+hh, color, kind), (9, 12, 0x123456, 0))


class DistrictTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.target = self.root/"game"/"tokyo.jhmap"
        data = dict(area(), transport_version=1, warnings=[])
        data["reconstruction"]["version"] = 1
        data["terrain"] = dict(rows=3, cols=3, z_m=[4]*9, bbox=data["bbox"], spacing_m=15)
        road = data["features"][1]
        road["design"].update(width_m=6, surface="asphalt",
                              profile=[point+[4, 0, "terrain"] for point in road["paths"][0]])
        window = registry.save(self.root, data)
        state = p.plan(self.root, "demo", window, 1)
        with patch("serve.area", side_effect=AssertionError("Unexpected provider request")):
            p.collect(self.root, state, progress=lambda _: None)
            p.finish(self.root, state, progress=lambda _: None, finalize=True)
        self.state = state
        self.folder = studio.store(self.root, state)
        self.directory = self.root/"automation"/"studio"
        grid = "grid_"+window
        obstacle = dict(outer_m=[[0, 0], [12, 0], [12, 9], [0, 9]], base_m=0, height_m=22)
        resolved = p.pin(self.directory, dict(id="b_0001", grid=grid, obstacles=[obstacle]))
        traits = self.traits("#123456")
        levels = [studio.put(self.root, triangle(x), "glb") for x in (3.,2.,1.)]
        self.model = dict(grid=grid, origin=[139, 35, 4], yaw=0, resolved=resolved, traits=traits,
                          near=levels[0], mid=levels[1], far=levels[2])
        self.build = dict(schema="jh.studio_preview.v1", result=state["result"], textures={},
                          models={"b_0001": self.model}, scenes={})
        self.base = p.pin(self.folder, self.build)

    def traits(self, color):
        return p.pin(self.directory, dict(id="b_0001", values={"facade.wall_color": color}))

    def install(self):
        return bake.bake(self.root, "demo", self.target)

    def test_binary_contract_active_edit_and_repeatable_rollback(self):
        studio.switch(self.root, self.state, self.base)
        meta = self.install()
        package = self.target.read_bytes()
        data, index, models, payload = sections(package)
        self.assertEqual((models, len(index)), (1, 68))
        x, y, z, yaw, radius, first, count, cuts = struct.unpack_from("<5fIII", index)
        self.assertAlmostEqual(y, 4.)
        self.assertEqual((yaw, first, count, cuts), (0, 0, 1, 0))
        self.assertAlmostEqual(radius, math.hypot(3.,2.)+.1, places=5)
        for i, x in enumerate((3., 2., 1.)):
            packed, size, vertices = struct.unpack_from("<III", index, 32+i*12)
            raw = zlib.decompress(payload[:packed])
            payload = payload[packed:]
            self.assertEqual((len(raw), size, vertices), (140, 140, 3))
            self.assertEqual(struct.unpack_from("<64s3fI", raw), (b"SOLID".ljust(64, b"\0"), .5,.25,1.,3))
            self.assertEqual(raw[80:], triangle(x)[-60:])
        self.assertEqual(payload, b"")
        self.assertEqual(install_map.checksum(self.target), hashlib.sha256(package).hexdigest())
        magic, crc, size = struct.unpack_from("<8sII", data)
        self.assertEqual((magic, crc), (b"JHMAP001", zlib.crc32(data[12:])))
        self.assertEqual(json.loads(data[16:16+size]), meta)
        self.assertEqual(meta["sources"]["survey"], [{"publisher": "test"}])
        _, _, _, cols, rows, spans, blocks = struct.unpack_from("<3f4I", data, 16+size)
        self.assertEqual(len(data), 16+size+52+cols*rows*4+spans*32+blocks*36)
        self.assertEqual((blocks, meta["counts"]["buildings"]), (1, 1))
        self.assertEqual(struct.unpack("<II", data[-8:]), (0x123456, 0))
        model = dict(self.model, traits=self.traits("#2255EE"))
        edited = p.pin(self.folder, dict(self.build, base=self.base, models={"b_0001": model}))
        studio.switch(self.root, self.state, edited)
        self.assertEqual(self.install()["studio"], edited)
        self.assertEqual(struct.unpack("<II", sections(self.target.read_bytes())[0][-8:]), (0x2255EE, 0))
        studio.switch(self.root, self.state, self.base)
        self.install()
        self.assertEqual(self.target.read_bytes(), package)

    def test_cut_index_tracks_surviving_boxes_and_respects_authored_sites(self):
        model = dict(self.model, origin=[139.00016, 34.99990, 4])
        base = p.pin(self.folder, dict(self.build, models={"b_0001": model}))
        studio.switch(self.root, self.state, base)
        meta = self.install()
        _, index, _, _ = sections(self.target.read_bytes())
        self.assertEqual(struct.unpack_from("<III", index, 20), (0, meta["blocks"], 1))
        x, y, z, hw, hh, hd, yaw = struct.unpack_from("<7f", index, 32)
        self.assertAlmostEqual(y+hh, 4.08+3.4, places=5)
        self.assertAlmostEqual(y-hh, 4.-.45, places=5)
        self.assertAlmostEqual(hd, 2.)
        self.assertEqual(yaw, 0.)
        self.assertEqual(meta["counts"]["clearance_cuts"], 1)
        self.assertEqual(install_map.checksum(self.target), hashlib.sha256(self.target.read_bytes()).hexdigest())
        project = dict(model, project="authored")
        edit = p.pin(self.folder, dict(self.build, models={"b_0001": project}, base=base))
        studio.switch(self.root, self.state, edit)
        meta = self.install()
        _, index, _, _ = sections(self.target.read_bytes())
        self.assertEqual(struct.unpack_from("<III", index, 20), (0, 1, 0))
        self.assertEqual(meta["counts"].get("clearance_cuts", 0), 0)

    @patch("install_map.subprocess.run")
    def test_bad_core_index_payload_or_size_stops_before_transfer(self, adb):
        studio.switch(self.root, self.state, self.base)
        self.install()
        data = self.target.read_bytes()
        core, index, _, _ = sections(data)
        for pos in (24+12, 24+len(core), 24+len(core)+len(index)+5, len(data)-1):
            with self.subTest(pos=pos), self.assertRaises(ValueError):
                damaged = bytearray(data)
                damaged[pos] ^= 1
                self.target.write_bytes(damaged)
                install_map.install(self.target, "device")
        for damaged in (data[:-1], data+b"extra"):
            self.target.write_bytes(damaged)
            with self.assertRaises(ValueError):
                install_map.install(self.target, "device")
        with patch("install_map.os.fstat") as stat:
            stat.return_value.st_size = (4 << 30)+1
            with self.assertRaisesRegex(ValueError, "4 GiB"):
                install_map.install(self.target, "device")
        adb.assert_not_called()

    def test_missing_material_and_bad_mesh_leave_installed_file_untouched(self):
        studio.switch(self.root, self.state, self.base)
        self.install()
        before = self.target.read_bytes()
        for mesh in (triangle(name="brick"), triangle()[:-1], b"invalid"):
            bad_lod = studio.put(self.root, mesh, "glb")
            bad_model = dict(self.model, far=bad_lod)
            revision = p.pin(self.folder, dict(self.build, models={"b_0001": bad_model}))
            studio.switch(self.root, self.state, revision)
            with self.assertRaises(ValueError):
                self.install()
            self.assertEqual(self.target.read_bytes(), before)
            self.assertEqual(list(self.target.parent.iterdir()), [self.target])
        with self.assertRaisesRegex(ValueError, "texture"):
            detail.materials({"brick": "0"*64})
        path = detail.ART/"world"/"kit"/"v1"/"materials"/"brick"/"albedo.png"
        allowed = detail.materials({"brick": hashlib.sha256(path.read_bytes()).hexdigest()})
        self.assertEqual(detail.groups(triangle(name="brick"), allowed)[0][:5], b"brick")

    def test_stale_owners_missing_studio_and_invalid_runs_cannot_replace_a_map(self):
        with self.assertRaises(ValueError):
            bake.bake(self.root, "../demo", self.target)
        with self.assertRaisesRegex(ValueError, "Studio"):
            self.install()
        self.assertFalse(self.target.exists())
        studio.switch(self.root, self.state, self.base)
        self.install()
        before = self.target.read_bytes()
        for models in ({}, {"b_0001": dict(self.model, grid="grid_other")}):
            revision = p.pin(self.folder, dict(self.build, models=models))
            studio.switch(self.root, self.state, revision)
            with self.assertRaises(ValueError):
                self.install()
            self.assertEqual(self.target.read_bytes(), before)

    def test_corruption_and_concurrent_revision_change_keep_previous_bytes(self):
        pointer = studio.switch(self.root, self.state, self.base)
        self.install()
        before = self.target.read_bytes()
        with patch.object(Path, "replace", side_effect=OSError), self.assertRaises(OSError):
            self.install()
        self.assertEqual(self.target.read_bytes(), before)
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])
        with patch("studio_store.pointer", side_effect=[pointer, dict(pointer, active="0"*64)]), \
                self.assertRaisesRegex(ValueError, "changed"):
            self.install()
        self.assertEqual(self.target.read_bytes(), before)
        path = self.directory/"objects"/(self.model["resolved"]+".json.gz")
        path.write_bytes(gzip.compress(b"{}"))
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.install()
        self.assertEqual(self.target.read_bytes(), before)

    @unittest.skipIf(sys.version_info < (3, 11), "Building Studio needs Python 3.11+")
    def test_fictional_site_through_the_bundled_studio_kit(self):
        self.addCleanup(setattr, sys, "path", sys.path.copy())
        checkout = os.getenv("JH_STUDIO_ROOT") or Path(__file__).resolve().parents[2]
        kit = authoring.open_studio(Path(checkout))
        preview = authoring.compile_models(self.root, self.state, kit, [])
        meta = self.install()
        self.assertEqual(meta["studio"], preview["revision"])
        self.assertEqual(meta["counts"]["buildings"], 1)
