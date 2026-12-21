# SPDX-License-Identifier: GPL-3.0-only
"""Repair transaction, grouped evidence, local rules and offline replay."""

from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import authoring
import network
import network_cases as cases
import network_choices as choices
import network_examples
import network_repair as repair
import network_view
import production
import source_area
from world_store import encode


class Model:
    model = "test/chooser"

    def __init__(self, *answers):
        self.requests = []
        self.answers = iter(answers)

    def post(self, messages, photo):
        self.requests.append(messages)
        return dict(choices=[dict(message=dict(content=next(self.answers)))], usage={"total_tokens":70})


class Review(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = dict(frame=source_area.make_frame([139.,35.,0.]), edges=[
            dict(id=key,s_m=[0,10],samples=[[i*1000,0,0],[i*1000+10,0,0]])
            for i,key in enumerate(["private_one","private_two","private_three"])])
        self.facts = dict(network="rail",width="wide",gap="short",parallel="yes",
                          _site="private_one",_station_m=5.,
                        plans=dict(shift=dict(peak_m=21,new_posts=1),span=dict(peak_m=40,new_posts=0)))

    def test_failed_reply_retry_then_cache_and_local_identity(self):
        provider = Model("unlisted","shift")
        worker = choices.Review(self.root,self.data,2,provider=provider)
        options = ["span","shift"]
        for site in ("private_one","private_two"):
            self.assertEqual(worker.support(dict(self.facts,_site=site),options),"shift")
        self.assertEqual((worker.info["calls"],worker.info["cached"],worker.info["retries"]),(2,1,1))
        self.assertNotIn("private",str(provider.requests))
        self.assertNotIn("_station_m",str(provider.requests))
        self.assertEqual(worker.promote([0,1]),0)
        with self.assertRaises(ValueError):
            worker.support(dict(self.facts,plans={"span":{"peak_m":"private_one"}}),options)
        with self.assertRaises(ValueError):
            worker.support(dict(self.facts,address="untrusted"),options)
        with self.assertRaises(ValueError):
            worker.support(self.facts,["span","place anywhere"])

    def test_independent_cases_promote_and_exact_unknown_has_priority(self):
        options = ["shift","span"]
        model = Model("span","span")
        a = choices.Review(self.root,self.data,2,provider=model)
        a.support(self.facts,options)
        self.assertEqual(a.promote([0]),0)
        a.support(dict(self.facts,_site="private_two",parallel="no"),options)
        self.assertEqual(a.promote([1]),1)
        b = choices.Review(self.root,self.data,0,provider=model)
        self.assertEqual(b.support(self.facts,options),"span")
        self.assertEqual(b.info["cached"],1)
        # A genuinely new profile has no exact answer and no budget.
        third = deepcopy(self.facts)
        third["_site"] = "private_three"
        third["plans"]["span"]["peak_m"] = 38
        self.assertEqual(b.support(third,options),"span")
        self.assertEqual(b.info["rules"],1)
        self.assertEqual(b.info["calls"],0)
        self.assertEqual(b.info["cached"],1)
        dest = b.folder/"answers"/(a.log[0]["task"]+".json")
        cached = json.loads(dest.read_bytes())
        production.atomic(dest,encode(dict(cached,choice="unknown")).encode())
        self.assertEqual(b.support(self.facts,options),"unknown")
        pattern = a.log[0]["pattern"]
        b.rules[pattern]["votes"][0]["choice"]="shift"
        self.assertIsNone(choices._valid_rule(b.rules[pattern],options))

    def test_replay_depends_on_the_case_but_never_the_provider(self):
        a = choices.Review(self.root,self.data,1,provider=Model("shift"))
        a.support(self.facts,["shift","span"])
        b = choices.Review(self.root,self.data,0,replay=a.log)
        with self.assertRaises(ValueError):
            b.support(dict(self.facts,width="narrow"),["shift","span"])
        self.assertEqual(b.support(self.facts,["shift","span"]),"shift")
        self.assertEqual(b.info["calls"],0)
        with self.assertRaises(ValueError):
            b.support(self.facts,["shift","span"])

    def test_merge_never_invents_a_turn_or_changes_the_owner(self):
        self.assertFalse(choices._lane_plans(["left","ignored","right"],2))
        self.assertFalse(choices._lane_plans(["through","through"],2))
        self.assertEqual(choices._lane_plans(["left;through","","","right"],3),
                         {"b":["left;through","","right"]})
        shared = {"turn:lanes":"left;through|through|right"}
        data = {"edges":[dict(id=a,attrs=shared) for a in ("one","two")]}
        edit = dict(edge="one",field="turn:lanes",before=shared["turn:lanes"],after="left;through|right")
        trial = choices.apply_lanes(data,[edit])
        self.assertEqual(trial["edges"][1]["attrs"],shared)
        self.assertEqual(trial["edges"][0]["attrs"]["turn:lanes"],edit["after"])
        self.assertEqual(data["edges"][0]["attrs"]["turn:lanes"],edit["before"])

    def test_group_preserves_occurrences_and_crossing_identity(self):
        rows = [dict(status="conflict",id=str(i),kind="road_road",a="a",b="b",
                     x=i,y=0,reason="insufficient_clearance") for i in range(3)]
        data = dict(nodes=[],junctions={"issues":[]},audit={"missing":[]},
                    checks=dict(crossings=rows,issues=[]))
        [group] = cases.group(data)
        self.assertEqual(group["items"],["0","1","2"])
        b = deepcopy(data["checks"])
        b["crossings"].pop()
        with self.assertRaisesRegex(ValueError,"crossing"):
            repair._check_clearance(data["checks"],b)
        with self.assertRaisesRegex(ValueError,"gap"):
            repair._check_support(dict(issues=[],supports=[]),dict(supports=[],issues=[
                dict(edge="a",s_m=1,code="support_review",span_count=2)]))

    def test_manual_rollback_never_touches_original(self):
        root = self.root
        base = network.base(root)
        old = dict(name="fixed",schema=network.SCHEMA,repair={"base":"site"},
                   result=production.pin(base,{"n":1}))
        new = dict(old,result=production.pin(base,{"n":2}),previous=production.pin(base,old))
        production.atomic(network.pointer(root,"fixed"),encode(new).encode())
        with patch.object(repair,"verify_run") as verify:
            self.assertEqual(repair.rollback(root,"fixed")["result"],old["result"])
            self.assertEqual(repair.rollback(root,"fixed")["result"],new["result"])
            self.assertEqual(verify.call_count,2)
            verify.side_effect = ValueError("stale")
            with self.assertRaisesRegex(ValueError,"stale"):
                repair.rollback(root,"fixed")
            self.assertEqual(network.read(root,"fixed")["result"],new["result"])
        self.assertFalse(network.pointer(root,"site").exists())


@unittest.skipUnless(sys.version_info >= (3,11) and
                     (network_examples.ROOT/"tools/world-builder/builder.py").exists(), "Studio required")
class Transaction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(setattr,sys,"path",sys.path.copy())
        cls.kit = authoring.open_studio(network_examples.ROOT)[3]

    def fixture(self):
        inputs = network_examples.examples()["tee"]["inputs"]
        data = network_examples._compile("tee",inputs,self.kit)
        data.update(name="tee",input="sample")
        return data

    def test_reject_damaged_trial_and_retry_from_original(self):
        import network_rejoin
        data = self.fixture()
        saved = deepcopy(data)
        def trial(d,kit):
            self.assertEqual(d["junctions"],saved["junctions"])
            updated = deepcopy(d["junctions"])
            if updated["scene"] and "first" not in flags:
                flags.add("first")
                updated["scene"] = None
            return updated,{}
        flags = set()
        with patch.object(network_rejoin,"repair",side_effect=trial), \
                patch.object(choices,"lane_edits",return_value=[dict(edge="ignored")]):
            fixed,log = repair._recover(data,lambda x,y:dict(ground_m=0.),self.kit,Mock(),{})
        self.assertEqual(log["rejected"][0]["stage"],"ranked")
        self.assertEqual(len(log["rejected"]),1)
        self.assertFalse(log["lanes"])
        self.assertEqual(saved,data)
        self.assertEqual(saved["audit"],fixed["audit"])

    def test_new_warning_or_locked_station_rolls_back(self):
        data = self.fixture()
        trial = repair._working(data)
        trial["edges"][0]["samples"][0][2]+=1.
        with self.assertRaises(ValueError):
            repair._check_profiles(data,trial)
        trial = deepcopy(data)
        trial["junctions"]["patches"][0]["turns"]=[]
        with self.assertRaisesRegex(ValueError,"lane"):
            repair._check_junctions(data,trial,self.kit)

    def test_review_cases_do_not_overstate_remaining_counts(self):
        data = self.fixture()
        data["audit"]["missing"] = data["movements"][:2]
        case = cases.group(data)[0]
        detail = cases.inspect(data,case["id"])
        self.assertTrue(detail["edges"])
        self.assertEqual(len(detail["case"]["items"]),2)
        with self.assertRaises(ValueError):
            cases.inspect(data,"unknown")
        self.assertFalse(network_view._changes(data))

    def test_partial_repairs_focus_on_the_cleared_item(self):
        edge = dict(id="e",s_m=[0.,10.],samples=[[0.,0.,1.,2.,0.],[10.,0.,1.,2.,0.]])
        item = dict(point=[0.,0.],edges=["e"])
        changes = [dict(item,kind="support",fixed=[["e",5.,5.,1]]),
                   dict(item,kind="conflict",fixed=["c"])]
        log = dict(lanes=[],clearance=dict(resolved=[
            dict(crossing="c",method="swept_clearance",before=dict(x=8.,y=1.))]))
        data = dict(edges=[edge],repair=dict(log=log,changes=changes))
        self.assertEqual([row["point"] for row in network_view._changes(data)],[[5.,0.],[8.,1.]])
