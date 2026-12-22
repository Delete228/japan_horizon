# SPDX-License-Identifier: GPL-3.0-only
"""Invented game intersections tested through the independent Studio reader."""

import unittest
import sys
from pathlib import Path
from copy import deepcopy

import authoring
import game_junctions
import network
import network_fit
import network_repair

from test_network_junction import Fixture
from test_network_rejoin import constrained


ROOT = Path(authoring.__file__).resolve().parents[2]


def _input(fixture,kit):
    for e in fixture.edges:
        e.update(path=[p[:2] for p in e["samples"]], issues=[])
        network_fit._check_edge(e)
    d = dict(nodes=list(fixture.nodes.values()),edges=fixture.edges,movements=fixture.turns,
             junctions=fixture.solve(kit=kit),checks=dict(crossings=[],supports=[]),
             turns=dict(blocked=[]))
    d["audit"] = network.audit(d)
    return d


def _court():
    f = Fixture()
    for name,a,b,x,y in (("a","left","tee",0,5),("b","tee","left",5,0)):
        f.edge(name,a,b,[(x,0,0),(2.5,.015 if name=="a" else 0,0),(y,0,0)],width=2.75,direction="both",attrs={"highway":"service"})
        f.edges[-1].update(source="retraced")
    f.edge("entry","north","tee",[(5,15,0),(5,0,0)],width=3.)
    f.edge("exit","tee","south",[(5,0,0),(5,-15,0)],width=3.)
    f.edge("west","left","out",[(0,0,0),(-20,0,0)],width=2.75,direction="both")
    for key in ("a","b"):
        f.turns.extend([["tee","entry",key],["tee",key,"exit"],["left",key,"west"]])
    return f


def _split():
    f = Fixture()
    for name,y in (("entry",-.75),("merge",.75)):
        f.edge(name,name+"in","tee",[(-9,y,0),(0,0,0)],width=3.)
        f.turns.append(["tee",name,"exit"])
    f.edge("exit","tee","south",[(0,0,0),(0,-15,0)],width=3.)
    return f


def _width():
    f = Fixture()
    f.edge("near","west","center",[(0,0,0),(5,0,0),(6,0,0)],width=3.)
    f.edges[-1]["samples"][-1][3] = 6.
    f.edge("far","center","east",[(6,0,0),(12,0,0),(18,0,0)],width=6.,lanes=1)
    f.turns.append(["center","near","far"])
    return f


def _bend():
    f = Fixture()
    f.edge("main","w","a",[(x,0.,0.) for x in range(-20,1)]
           + [(0.,y,0.) for y in range(1,21)],width=6.,lanes=2,direction="both")
    f.edges[0]["basis"] = ["observed"]*len(f.edges[0]["samples"])
    f.edge("exit","a","n",[(0.,20.,0.),(0.,40.,0.)],width=6.,lanes=2,direction="both")
    f.turns.append(["a","main","exit"])
    return f


def _parallel(kit):
    f = Fixture()
    f.edge("main","fork","east",[(0,0,0),(70,0,0)],width=4.)
    f.edge("spur","fork","lot",[(0,0,0),(4,-4,0),(10,-8,0),(15,-8,0),
           (20,-7,0),(25,-5,0),(30,-2,0),(35,0,0),(40,.4,0),(45,0,0),
           (50,-2,0),(55,-5,0),(60,-7,0),(65,-8,0),(70,-8,0),(100,-8,0)],
           width=2.8,attrs={"highway":"service"})
    data = _input(f,kit)
    edge = f.edges[-1]
    data["checks"]["crossings"] = [
        dict(id="pair"+str(i),a="main",b="spur",kind="road_road",
             reason="unknown_order",status="unresolved",s_a_m=x,
             s_b_m=edge["s_m"][i],clearance_m=None)
        for i,x in ((7,35),(9,45))]
    data["checks"]["issues"] = [dict(crossing=r["id"]) for r in data["checks"]["crossings"]]
    return data


@unittest.skipUnless(sys.version_info >= (3,11) and (ROOT/"tools/world-builder/builder.py").exists(),
                     "Requires Building Studio and Python 3.11+")
class GameJunctionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(setattr,sys,"path",sys.path.copy())
        cls.kit = authoring.open_studio(ROOT)[3]

    def checked(self,data,surface=None,**kwargs):
        baseline = deepcopy(data)
        result,edits = game_junctions.solve(data,surface,self.kit,**kwargs)
        self.assertEqual(data,baseline)
        self.assertEqual((result,edits),game_junctions.solve(data,surface,self.kit,**kwargs))
        network_repair._check_junctions(baseline,result,self.kit)
        network_repair._check_clearance(baseline["checks"],result["checks"])
        tested = deepcopy(result["edges"])
        network_fit.validate(result["nodes"],tested)
        for original,new in zip(baseline["edges"],tested):
            self.assertFalse(set(new["issues"])-set(original["issues"]))
        restored = sorted(t for e in edits for t in e["restored"])
        missing = baseline["audit"]["missing"]
        self.assertEqual(sorted(missing),sorted(result["audit"]["missing"]+restored))
        return result,edits

    def test_local_fits_restore_edges_and_preserve_the_scene(self):
        for factory,op in ((_court,"court"),(_split,"split"),(_bend,"bend"),(constrained,"junction")):
            with self.subTest(factory=factory):
                data = _input(factory(),self.kit)
                self.assertTrue(data["audit"]["missing"])
                result,edits = self.checked(data)
                self.assertEqual([e["op"] for e in edits],[op])
                self.assertEqual(result["audit"]["missing"],[])
                self.assertEqual(result["audit"]["forbidden"],0)

    def test_shared_court_uses_distinct_physical_strips(self):
        result,edits = self.checked(_input(_court(),self.kit))
        rendered = result["junctions"]
        self.assertEqual(rendered["offset_edges"],["a","b"])
        def strips(name):
            return list(game_junctions._boxes(poly for run in rendered["runs"] if run["edge"]==name
                         for poly in game_junctions._strips(run)))
        self.assertFalse(game_junctions._hit(strips("a"),strips("b")))

    def test_tight_fit_keeps_the_forbidden_exit_closed(self):
        f = constrained()
        prohibited = f.turns.pop(1)
        data = _input(f,self.kit)
        data["turns"]["blocked"].append(prohibited)
        data["audit"] = network.audit(data)
        result,edits = self.checked(data)
        self.assertTrue(edits)
        self.assertFalse(result["audit"]["missing"])
        self.assertEqual(result["audit"]["blocked"],1)
        self.assertNotIn(prohibited,result["junctions"]["movements"])

    def test_split_must_clear_the_rail_deck(self):
        for z,expected in ((3.,False),(9.,True)):
            with self.subTest(deck_height=z):
                f = _court()
                f.edge("rail","r1","r2",[(2.5,-20,z),(2.5,20,z)],rail=True,structure="bridge")
                data = _input(f,self.kit)
                result,edits = self.checked(data)
                self.assertEqual(bool(edits),expected)
                self.assertEqual(result["edges"][-1],data["edges"][-1])

    def test_lane_markings_and_at_grade_crossings_stay_protected(self):
        f = constrained()
        f.edges[0]["attrs"]["turn:lanes"] = "left"
        result,_ = self.checked(_input(f,self.kit))
        self.assertEqual(result["audit"]["missing"],[["c","entry","east"]])
        data = _input(constrained(),self.kit)
        data["checks"]["crossings"] = [dict(id="cx",a="east",b="rail",status="at_grade",kind="road_rail")]
        result,_ = self.checked(data)
        def east(d):
            return [r for r in d["junctions"]["runs"] if r["edge"]=="east"]
        self.assertEqual(east(data),east(result))

    def test_width_taper_continues_across_a_join(self):
        data = _input(_width(),self.kit)
        self.assertIn("width_rate",data["edges"][0]["issues"])
        result,edits = self.checked(data)
        self.assertEqual(edits[0]["op"],"width")
        a,b = result["edges"]
        self.assertEqual(a["samples"][-1][3],b["samples"][0][3])
        self.assertNotIn("width_rate",a["issues"])
        self.assertEqual([a["lanes"],b["lanes"]],[1,1])

    def test_scope_and_author_locks(self):
        data = _input(_court(),self.kit)
        self.assertEqual(self.checked(data,targets={"other"})[1],[])
        f = constrained()
        for e in f.edges:
            e["basis"] = ["authored"]*len(e["samples"])
        self.assertEqual(self.checked(_input(f,self.kit))[1],[])

    def test_two_crossings_clear_as_one_without_shortcuts(self):
        data = _parallel(self.kit)
        data["checks"]["crossings"].append(dict(id="after",kind="road_rail",a="spur",b="track",
            s_a_m=data["edges"][-1]["s_m"][-1],reason="ok",status="clear",clearance_m=9.,required_m=4.5))
        result,edits = self.checked(data,lambda x,y:dict(ground_m=0.))
        self.assertEqual(edits[0]["cleared"],["pair7","pair9"])
        self.assertEqual(result["audit"]["compiled"],0)
        self.assertFalse(result["checks"]["issues"])
        a,b,after = result["checks"]["crossings"]
        self.assertEqual((a["reason"],b["reason"]),("disjoint_strips","disjoint_strips"))
        self.assertEqual(after["s_a_m"],result["edges"][-1]["s_m"][-1])

    def test_requested_service_shift_stays_local(self):
        data = _parallel(self.kit)
        def surface(x,y):
            return dict(ground_m=0.)
        settings = {"lateral_m":5.2}
        self.assertFalse(self.checked(data,surface,targets={"other"},settings=settings)[1])
        _,edits = self.checked(data,surface,targets={"fork"},settings=settings)
        self.assertEqual([abs(e["lateral_m"]) for e in edits],[5.2])

    def test_no_unknown_depth_or_unverified_service_clearance(self):
        data = _parallel(self.kit)
        for ground in (dict(ground_m=None),dict(ground_m=0.,water=True)):
            self.assertFalse(self.checked(data,lambda x,y:ground)[1])
        self.assertFalse(self.checked(data,lambda x,y:dict(ground_m=0.),settings={"lateral_m":1})[1])
        data["checks"]["crossings"].append(dict(id="track",kind="road_rail",a="spur",b="track",
            s_a_m=42.,reason="ok",status="clear",clearance_m=9.,required_m=4.5))
        self.assertFalse(self.checked(data,lambda x,y:dict(ground_m=0.))[1])

    def test_bad_numeric_settings_are_rejected(self):
        for settings in ({"lane_width_m":True},{"lateral_m":8.5},{"reach_m":float("nan")},{"cut":1}):
            with self.assertRaises(ValueError):
                game_junctions.solve({},None,self.kit,settings=settings)
