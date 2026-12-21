# SPDX-License-Identifier: GPL-3.0-only
"""Offline road-bake regressions on invented geometry. No installed map or device needed."""

from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
import zlib

import drive_bake
import drive_routes
import drive_surface as mesh
import drive_terrain
import install_map
from test_network_junction import overpass, split_merge, tee


def fixture(shape):
    f = shape()
    return dict(nodes=list(f.nodes.values()), edges=f.edges, junctions=f.solve(),
                boxes=[[-90, -90, 90, 90]], kit="fixture", frame={}, checks=dict(supports=[]),
                gameplay=dict(summary=dict(remaining={})))


def compile_scene(data):
    record = dict(name="fixture_play", result="result", input="input",
                  source_revision="src", terrain="dem")
    return drive_bake.compile_map(data, record, lambda x, y: dict(ground_m=0.))


def rectangle(owner, x0, y0, x1, y1, z, kind=0):
    a, b, c, d = (x0,y0,z), (x1,y0,z), (x1,y1,z), (x0,y1,z)
    return [(owner,kind,a,b,c), (owner,kind,a,c,d)]


def cross(delta):
    return rectangle(1,-2,-8,2,8,0.) + rectangle(2,-8,-2,8,2,delta)


class DrivingSurface(unittest.TestCase):
    def test_crossing_is_cut_once_and_side_approaches_share_welded_edges(self):
        for delta in (0., .2):
            roads = cross(delta)
            joined, stats = mesh.single_cover(roads)
            self.assertGreater(stats["planar_overlaps"], 0)
            self.assertEqual(list(mesh.overlaps(joined)), [])
            # Two 4 by 16 m streets minus one shared 4 by 4 m square.
            self.assertAlmostEqual(sum(mesh.junction._area(*t[2:])/2 for t in joined), 112.)
            seams = defaultdict(set)
            for owner, _, a, b, c in joined:
                for p, q in ((a,b), (b,c), (c,a)):
                    if p[0] == q[0] and abs(p[0]) == 2 and max(abs(p[1]), abs(q[1])) <= 2:
                        seams[tuple(sorted((p,q)))].add(owner)
            self.assertTrue(all(owners == {1,2} for owners in seams.values()))
            self.assertAlmostEqual(sum(abs(a[1]-b[1]) for a,b in seams), 8.)
            self.assertEqual(roads, cross(delta))

    def test_two_cuts_with_microscopic_roundoff_share_one_fitted_height(self):
        # Opposite sides of a cut impose different grade constraints.
        # Fitting each independently would tear the junction apart.
        v = (12.34561, 2., 4.0)
        w = (12.34560, 2., 4.000000002)
        shared = (14., 2., 4.)
        roads = [(1,0,v,shared,(12.,4.,6.)),
                 (2,0,shared,w,(12.,0.,4.)),
                 (3,1,(w[0],2.,10.),(14.,2.,10.),(12.,4.,10.))]
        fitted, _ = mesh.fit(roads, dict(nodes=[], edges=[]), {})
        self.assertEqual(fitted[0][2], fitted[1][3])
        self.assertEqual(fitted[0][3], fitted[1][2])
        self.assertEqual(fitted[2][2][2], 10.)
        self.assertEqual(mesh.shared_samples(roads, {2})[0][2], w)

    def test_single_locked_street_sets_the_shared_cut_height(self):
        for locked, target in ((1,0.), (2,.2)):
            joined, _ = mesh.single_cover(cross(.2), locked={locked})
            corners = [(x,y,h) for _,_,*tri in joined for x,y,h in tri
                       if abs(x) == abs(y) == 2.]
            self.assertEqual(len(set(corners)), 4)
            self.assertTrue(all(h == target for x,y,h in corners))

    def test_incompatible_locked_sides_prevent_publication(self):
        joined, _ = mesh.single_cover(cross(0.), locked={1,2})
        self.assertEqual(list(mesh.overlaps(joined)), [])
        with self.assertRaisesRegex(ValueError, "locked"):
            mesh.single_cover(cross(.2), locked={1,2})

    def test_ramp_weld_requires_consistent_roles_and_a_small_height_error(self):
        roles = {1: [(0, {"joint"}, "main")], 2: [(0, {"joint"}, "ramp")]}
        joined, stats = mesh.single_cover(cross(1.5), roles)
        self.assertGreater(stats["planar_overlaps"], 0)
        self.assertEqual(list(mesh.overlaps(joined)), [])
        isolated = {1: roles[1], 2: [(1, {"joint"}, "main")]}
        for delta, context in ((1.5, isolated), (1.5, {}), (7., roles)):
            decks, stats = mesh.single_cover(cross(delta), context)
            self.assertEqual(stats["planar_overlaps"], 0)
            self.assertGreater(len(list(mesh.overlaps(decks))), 0)
            index = mesh.Index(decks)
            for owner, height in ((1,0.), (2,delta)):
                self.assertEqual(index.project((0.,0.,-2.),owner), (0.,0.,height))
            self.assertEqual(index.project((0.,0.,-2.),3), (0.,0.,-2.))

    def test_spike_repair_shares_vertices_and_preserves_a_locked_survey(self):
        roads = [(1,0,(0.,0.,0.),(4.,0.,0.),(4.,4.,8.)),
                 (1,0,(0.,0.,0.),(4.,4.,8.),(0.,4.,0.))]
        upper = rectangle(2,-2,-2,6,6,8.,kind=1)
        lowered = mesh.lower_spikes(roads+upper, set())
        self.assertEqual(lowered[2:], upper)
        self.assertEqual(lowered[0][-1], lowered[1][-2])
        self.assertLess(lowered[0][-1][2], .6)
        data = dict(nodes=[], edges=[dict(id="street", basis=["authored"])])
        owners = {1: "street"}
        self.assertEqual(mesh.lower_spikes(roads, mesh.fixed(data, owners)), roads)
        self.assertEqual(mesh.fit(roads, data, owners)[0], roads)
        data["edges"][0]["basis"] = ["inferred"]
        fitted, stats = mesh.fit(roads, data, owners)
        self.assertGreater(stats["relaxed_vertices"], 0)
        self.assertEqual(stats["steep_faces"], 0)
        self.assertEqual(fitted[0][-1], fitted[1][-2])
        self.assertTrue(all(math.hypot(*mesh.plane(*r[2:])) <= .18 for r in fitted))

    def test_accidental_shared_high_corner_does_not_drag_down_an_independent_deck(self):
        # A single bad elevation makes the lower corner coincide in all three
        # coordinates with a separate road. The source graph has no joint here.
        lower = [(1,0,(0.,0.,0.),(4.,0.,0.),(4.,4.,8.)),
                 (1,0,(0.,0.,0.),(4.,4.,8.),(0.,4.,0.))]
        roles = {1: [(0, {"a","b"}, None)], 2: [(0, {"u","v"}, None)]}
        for kind, context in ((1, ()), (0, (roles,))):
            upper = rectangle(2,4.,4.,9.,9.,8.,kind)
            for locked in (set(), {2}):
                lowered = mesh.lower_spikes(lower+upper, locked, *context)
                self.assertEqual(lowered[2:], upper)
                self.assertEqual(lowered[0][-1], lowered[1][-2])
                self.assertLess(lowered[0][-1][2], .6)

    def test_lanes_disabled_for_driving_do_not_contribute_contacts(self):
        data = fixture(overpass)
        data["edges"][0]["eligible"] = False
        faces, owners, spans, _ = mesh.build(data)
        self.assertEqual({owners[o] for o, *_ in faces}, {"flyover"})
        self.assertEqual({owners[o] for o, *_ in spans}, {"flyover"})


class RoadBake(unittest.TestCase):
    def test_core_replays_byte_for_byte_and_embeds_the_physical_faces(self):
        data = fixture(tee)
        before = deepcopy(data)
        core, info, index = compile_scene(data)
        self.assertEqual(data, before)
        self.assertEqual(compile_scene(data)[:2], (core,info))
        self.assertEqual(info["sha256"], sha256(core).hexdigest())
        self.assertEqual(info["buildings"], 0)
        magic, crc, length = struct.unpack_from("<8sII", core)
        self.assertEqual(magic, b"JHMAP003")
        self.assertEqual(crc, zlib.crc32(core[12:]))
        meta = json.loads(core[16:16+length])
        self.assertEqual(meta["schema"], "jh.local_map.v3")
        self.assertEqual(meta["result"], info["source"])
        # Grid, six start values, heights, minimap spans and support boxes.
        grid = 16+length
        cols, rows, spans, boxes = struct.unpack_from("<4I", core, grid+12)
        self.assertEqual((spans, boxes), (info["spans"], 0))
        offset = grid+52+4*cols*rows+32*spans+36*boxes
        count, = struct.unpack_from("<I", core, offset)
        self.assertEqual(len(core), offset+4+44*count)
        self.assertEqual(count, info["tops"]+info["details"])
        for i,(owner,kind,a,b,c) in enumerate(index.faces):
            values = struct.unpack_from("<9fII", core, offset+4+44*i)
            expected = tuple(v for x,y,h in (a,b,c) for v in (x,h,-y))
            self.assertEqual(values, (*expected,owner,kind))
        self.assertGreater(count, info["tops"])
        for i in range(info["tops"], count):
            kind, = struct.unpack_from("<I", core, offset+4+44*i+40)
            self.assertTrue(4 <= kind <= 19)

    def test_install_checks_road_only_checksum_and_rejects_a_studio_wrapper(self):
        core, info, _ = compile_scene(fixture(overpass))
        wrapper = struct.pack("<8s4I", b"JHMAP002", len(core), 0, 0, 0)
        with TemporaryDirectory() as directory:
            path = Path(directory)/"district.jhmap"
            path.write_bytes(core)
            self.assertEqual(install_map.checksum(path), info["sha256"])
            for invalid in (core[:-1], core+b"x", core[:-1]+bytes([core[-1]^1]), wrapper+core):
                path.write_bytes(invalid)
                with self.assertRaises(ValueError):
                    install_map.checksum(path)

    def test_no_building_boxes_or_unknown_faces_in_road_map(self):
        ground = drive_terrain.Ground(fixture(tee),lambda x,y: dict(ground_m=0.),[],1)
        start = (0.,0.,0.,0.,0.,2.)
        faces = rectangle(1,-3,-3,3,3,0.)
        for kind in (0,2):
            with self.assertRaises(ValueError):
                drive_bake.pack({},ground,start,[],[(9,9,2,2,2,2,0,0,kind)],[faces])
        for invalid in ([],rectangle(0,-3,-3,3,3,0.),rectangle(1,-3,-3,3,3,0.,20)):
            with self.assertRaises(ValueError):
                drive_bake.pack({},ground,start,[],[],[invalid])

    def test_start_obstruction_checks_the_correct_level(self):
        data = fixture(overpass)
        roads, owners, spans, _ = mesh.build(data)
        spans = [s for s in spans if owners[s[0]] == "flyover"]
        below = (0.,0.,2.,1.,1.,1.,0.,0,1)
        spawn, owner = drive_bake.select_start(data, roads, owners, spans, [below])
        self.assertEqual(owners[owner], "flyover")
        self.assertEqual(spawn[1], 8.)
        obstruction = (0.,0.,9.,1.,1.,1.,0.,0,1)
        with self.assertRaises(ValueError):
            drive_bake.select_start(data, roads, owners, spans, [obstruction])

    def test_one_probe_per_legal_movement_and_no_turn_at_a_flyover(self):
        for shape in (tee, split_merge, overpass):
            data = fixture(shape)
            _, info, index = compile_scene(data)
            owners = info["owners"]
            corridor, *paths = drive_routes.routes(
                data, owners, info["start"], info["start_xyz_yaw"], index)
            self.assertEqual(corridor["mode"], "corridor")
            self.assertEqual(corridor["owners"][0], info["start"])
            self.assertEqual(corridor["points"][0], list(info["start_xyz_yaw"][:3]))
            expected = Counter(tuple(m) for m in data["junctions"]["movements"])
            actual = Counter()
            for path in paths:
                self.assertEqual(path["mode"], "branch")
                source, node, target = (owners[i] for i in path["owners"])
                actual[node,source,target] += 1
                self.assertGreater(len(path["points"]), 3)
                self.assertTrue(all(math.isfinite(v) for p in path["points"] for v in p))
            self.assertEqual(actual, expected)
            if shape is overpass:
                self.assertEqual(paths, [])

    def test_corridor_stops_short_of_the_installed_border(self):
        data = fixture(overpass)
        _, info, index = compile_scene(data)
        data["boxes"] = [[-20,-20,20,20]]
        start = next(i for i,key in info["owners"].items() if key == "flyover")
        corridor, = drive_routes.routes(data, info["owners"], start, (0.,8.,0.,math.pi/2), index)
        self.assertEqual(corridor["points"][-1], [15.,8.,0.])

    def test_long_ramp_arc_follows_the_straight_strip_between_mouths(self):
        points = list(drive_routes.arc([(0.,-4.,0.),(0.,0.,0.)],
                                       [(130.,0.,6.),(130.,-4.,6.)]))
        self.assertGreater(len(points), 65)
        self.assertTrue(all(abs(y) < 1. for x,y,h in points))
        self.assertTrue(all(b[0] > a[0] for a,b in zip(points, points[1:])))
        for x,y,h in points:
            if 10. < x < 120.:
                self.assertAlmostEqual(y, 0.)
                self.assertAlmostEqual(h, 6*x/130.)

    def test_boundary_probe_keeps_the_turn_without_claiming_a_full_drive(self):
        data = fixture(tee)
        _, info, index = compile_scene(data)
        data["boxes"] = [[-40,-40,40,10]]
        _, *paths = drive_routes.routes(
            data, info["owners"], info["start"], info["start_xyz_yaw"], index)
        self.assertEqual(len(paths), len(data["junctions"]["movements"]))
        self.assertIn("boundary", {p["mode"] for p in paths})
        self.assertIn("branch", {p["mode"] for p in paths})


if __name__ == "__main__":
    unittest.main()
