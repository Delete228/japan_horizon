# SPDX-License-Identifier: GPL-3.0-only
"""Numerical world edits are suggestions constrained by the local evidence."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

import authoring
import network
import network_cases
from network_patch import Engine
from test_network_cross import edge, solve
from test_network_junction import Fixture
from test_network_rejoin import constrained
from test_network_support import deck, dry


def local(*edges, surface=dry):
    data = dict(edges=list(edges), nodes=[], checks=solve(*edges,surface=surface),
                junctions=dict(issues=[]), audit=dict(missing=[]))
    return Engine(data,surface,None), network_cases.group(data)


class LocalTrial(unittest.TestCase):
    def test_bed_reserves_cover_without_inventing_survey(self):
        tunnel = edge("secret", -12., rail=True, structure="tunnel", layer=-1)
        engine, (case,) = local(tunnel, surface=lambda x,y:dict(water=True,level_m=0.))
        before = deepcopy(engine.data)
        info = engine.describe(case)
        self.assertTrue(info["actionable"])
        self.assertNotIn("secret", json.dumps(info))
        for depth in [True, float("nan"),float("inf"),-5,"3",6]:
            with self.assertRaises(ValueError):
                engine.trial(case,dict(op="bed",depth_m=depth))
        with self.assertRaises(ValueError):
            engine.trial(case,dict(op="bed",depth_m=3,extra=1))
        updated,detail = engine.trial(case,dict(op="bed",depth_m=3.2))
        self.assertTrue(detail["estimated"])
        self.assertEqual(engine.data,before)
        row, = updated["checks"]["crossings"]
        self.assertEqual(row["reason"],"estimated_bed")
        self.assertAlmostEqual(row["clearance_m"],8.8)
        self.assertFalse(network_cases.group(updated))

    def test_bed_requires_cover_at_worst_probe(self):
        tunnel = edge("e", -12.,rail=True,structure="tunnel",layer=-1)
        engine, (case,) = local(tunnel,surface=lambda x,y:dict(water=True,level_m=-4 if x==0 else 0))
        self.assertFalse(engine.describe(case)["actionable"])
        with self.assertRaises(ValueError):
            engine.trial(case,dict(op="bed",depth_m=3))

    def test_terrain_requires_surrounding_dry_samples(self):
        def sample(x,y):
            return dict(ground_m=None if abs(x)<1 else 1.)
        engine,cases = local(deck(),surface=sample)
        case = next(c for c in cases if c["kind"]=="unresolved")
        updated,detail = engine.trial(case,dict(op="terrain",radius_m=8,power=2))
        self.assertEqual(detail["cleared"],1)
        row = next(r for r in updated["checks"]["crossings"] if r["id"]==case["items"][0])
        self.assertEqual(row["reason"],"estimated_terrain")
        self.assertAlmostEqual(row["estimates"][0]["height_m"],1.)
        self.assertAlmostEqual(row["z_b_m"],1.25)
        engine,cases = local(deck(),surface=lambda x,y:dict(ground_m=None))
        case = next(c for c in cases if c["kind"]=="unresolved")
        with self.assertRaisesRegex(ValueError,"Insufficient"):
            engine.trial(case,dict(op="terrain",radius_m=8,power=2))

    def test_shared_cap_occupies_free_ground(self):
        engine,cases = local(deck(),edge("s",1.,width=14.,vertical=True))
        case = next(c for c in cases if c["kind"]=="support")
        station = dict(s=5.,method="shared",cap=[[-10.,-2.],[-10.,2.]],cap_top_m=9.)
        engine.data["repair"] = dict(log=dict(support=dict(plans=[dict(edge="other",stations=[station])])))
        with self.assertRaisesRegex(ValueError,"envelope"):
            engine.trial(case,dict(op="supports",gap=0,posts=[[30.,0.]]))

    def test_new_junction_cannot_intrude_into_spanning_beams(self):
        patch = dict(vertices_m=[[-1.,-1.,0.],[1.,-1.,0.],[0.,1.,0.]],triangles=[[0,1,2]])
        engine,_ = local()
        cap = [[-10.,0.],[10.,0.]]
        station = dict(s=5.,method="shared",cap=cap,cap_top_m=4.8)
        engine.data["repair"] = dict(log=dict(support=dict(plans=[dict(edge="other",stations=[station])])))
        with self.assertRaisesRegex(ValueError,"shared cap"):
            engine._guard_bearings([patch])
        station["cap_top_m"] = 9.
        engine.data["checks"]["supports"] = [dict(x=-10.,y=0.,foot_m=0.,top_m=4.,cap_m=cap)]
        with self.assertRaisesRegex(ValueError,"portal cap"):
            engine._guard_bearings([patch])
        engine.data["checks"]["supports"][0]["top_m"] = 8.
        engine._guard_bearings([patch])

    def test_support_screen_checks_obstacles_and_complete_gap(self):
        engine,cases = local(deck(),edge("s",1.,width=14.,vertical=True))
        case = next(c for c in cases if c["kind"]=="support")
        facts = engine.describe(case)
        before = deepcopy(engine.data)
        for rows in [[[40,0]],[[40,-3,3]],[[10,0]],[[30,3]],[[False,0]],[[30,0],[30,0]]]:
            with self.assertRaises(ValueError):
                engine.trial(case,dict(op="supports",gap=0,posts=rows))
        updated,detail = engine.trial(case,dict(op="supports",gap=0,posts=[[30.125,.25]]))
        self.assertEqual(before,engine.data)
        self.assertEqual(detail["cleared"],1)
        self.assertEqual(updated["checks"]["supports"][-1]["s_m"],30.125)
        self.assertTrue(facts["actionable"])
        self.assertNotIn(case["id"],json.dumps(facts))


ROOT = Path(authoring.__file__).resolve().parents[2]


@unittest.skipUnless(sys.version_info >= (3,11) and (ROOT/"tools/world-builder/builder.py").exists(),
                     "Requires Building Studio")
class CompiledTrial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(setattr, sys, "path", sys.path.copy())
        cls.kit = authoring.open_studio(ROOT)[3]

    def engine(self, fixture):
        data = dict(nodes=list(fixture.nodes.values()), edges=fixture.edges, movements=fixture.turns,
                    turns=dict(blocked=[]), junctions=fixture.solve(kit=self.kit),
                    checks=solve(*fixture.edges,surface=dry))
        data["audit"] = network.audit(data)
        return Engine(data,dry,self.kit),network_cases.group(data)

    def test_slab_edit_updates_bridge_record_and_preserves_height(self):
        f = Fixture()
        f.edge("upper","w","e",[[-10.,0.,5.1],[10.,0.,5.1]],structure="bridge")
        f.edge("lower","n","s",[[0.,-10.,0.],[0.,10.,0.]])
        engine,cases = self.engine(f)
        case = next(c for c in cases if c["kind"]=="conflict")
        before = deepcopy(engine.data)
        self.assertTrue(engine.describe(case)["actionable"])
        for value in [.3,.7,.4001]:
            with self.assertRaises(ValueError):
                engine.trial(case,dict(op="slab",thickness_m=value))
        updated,detail = engine.trial(case,dict(op="slab",thickness_m=.5))
        self.assertEqual(before,engine.data)
        self.assertEqual(detail["cleared"],1)
        self.assertEqual(updated["edges"][0]["samples"],before["edges"][0]["samples"])
        obj, = [o for o in updated["junctions"]["scene"]["objects"] if o["build"]["id"]=="bridge_v1"]
        self.assertEqual(obj["build"]["params"]["thickness_m"],.5)
        from scene_records import validate
        validate(updated["junctions"]["scene"],self.kit)

    def test_junction_recompilation_keeps_an_accepted_slab(self):
        f = constrained()
        f.edge("upper","uw","ue",[[90.,0.,5.1],[110.,0.,5.1]],structure="bridge")
        f.edge("lower","ln","ls",[[100.,-10.,0.],[100.,10.,0.]])
        engine,cases = self.engine(f)
        slab = next(c for c in cases if c["kind"]=="conflict")
        turn = next(c for c in cases if c["kind"]=="turn")
        amended,_ = engine.trial(slab, dict(op="slab",thickness_m=.5))
        next_engine = Engine(amended,dry,self.kit)
        new,_ = next_engine.trial(turn,next_engine.describe(turn)["example"])
        obj, = [o for o in new["junctions"]["scene"]["objects"] if o["build"]["id"]=="bridge_v1"]
        self.assertEqual(obj["build"]["params"]["thickness_m"],.5)

    def test_cut_solve_preserves_neighboring_turns(self):
        engine,cases = self.engine(constrained())
        case = next(c for c in cases if c["kind"]=="turn")
        info = engine.describe(case)
        before = deepcopy(engine.data)
        with self.assertRaises(ValueError):
            engine.trial(case,dict(op="cuts",cuts_m=[1,2,99]))
        updated,detail = engine.trial(case,info["example"])
        self.assertEqual(before,engine.data)
        self.assertEqual(detail["cleared"],2)
        self.assertFalse(updated["audit"]["missing"])
        self.assertEqual(updated["junctions"]["movements"],sorted(before["movements"]))
