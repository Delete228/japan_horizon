# SPDX-License-Identifier: GPL-3.0-only
"""Driving policy, repeatable accounting and scoped trial checks on invented networks."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import game_impact as impact
import game_mcp
import game_review
import game_site
import network_evidence
from test_network_cross import edge, solve
from test_reconstruction import Provider


def fixture(gap=2.85):
    rail = edge("track",gap+1.2,rail=True,structure="bridge",layer=1,vertical=True)
    road = edge("street",0.)
    for e in (rail,road):
        e.update(eligible=e==road,access="open",direction="both",lanes=1)
    checks = solve(rail,road)
    checks["issues"] = []
    return dict(name="trial",edges=[rail,road],nodes=[],checks=checks,junctions=dict(issues=[]),
                audit=dict(missing=[]),turns=dict(unresolved=[]))


class ReviewPolicy(unittest.TestCase):
    def test_game_opening_is_measured_after_slab(self):
        for height,expected in ((2.999,"blocker"),(3.1,"acceptable")):
            data = fixture(height)
            before = deepcopy(data)
            row, = impact.inventory(data).values()
            self.assertEqual(row["impact"],expected)
            self.assertAlmostEqual(row["measurements"]["delta_m"],height-3.)
            self.assertEqual(before,data)
            self.assertIn("road_ground",row["tags"])

    def test_reclassify_after_source_change(self):
        data = fixture(3.5)
        row, = impact.inventory(data).values()
        data["checks"]["crossings"][0]["clearance_m"] = .8
        changed, = impact.inventory(data).values()
        self.assertEqual(row["id"],changed["id"])
        self.assertEqual((row["action"],changed["action"]),("accept","repair"))

    def test_no_waiver_with_missing_evidence(self):
        data = fixture()
        c = data["checks"]["crossings"][0]
        c.update(clearance_m=None,reason="missing_height",status="unresolved")
        row, = impact.inventory(data).values()
        self.assertEqual(row["action"],"inspect")
        self.assertIsNone(row["measurements"]["delta_m"])

    def test_tunnel_lining_and_track_only_policy(self):
        road,rail = edge("road",0.,structure="tunnel"),edge("rail",-5.,rail=True,structure="tunnel")
        road["eligible"],rail["eligible"] = True,False
        c = dict(a="road",b=None,upper="terrain",lower="road",kind="terrain",
                 clearance_m=3.15,reason="insufficient_clearance")
        self.assertEqual(impact.classify(c,{"road":road},{})[0],"blocker")
        c.update(a="rail",lower="rail",kind="water",clearance_m=None,reason="unknown_bed")
        self.assertEqual(impact.classify(c,{"rail":rail},{})[0],"acceptable")
        c.update(a="road",lower="road")
        self.assertEqual(impact.classify(c,{"road":road},{})[0],"uncertain")

    def test_wet_road_and_dry_shared_abutment(self):
        road,bridge = edge("road",1),edge("deck",1,structure="bridge")
        road["eligible"]=bridge["eligible"]=True
        ports = {road["a"]:[bridge],road["b"]:[]}
        c = dict(a="road",b=None,upper="road",lower="water",kind="water",reason="unknown_water_crossing",
                 clearance_m=.02,s_a_m=0.)
        self.assertEqual(impact.classify(c,{"road":road},ports)[0],"blocker")
        c["clearance_m"]=2.
        self.assertEqual(impact.classify(c,{"road":road},ports)[0],"acceptable")
        c["s_a_m"]=8.
        self.assertEqual(impact.classify(c,{"road":road},ports)[0],"uncertain")

    def test_job_priority_and_removal_without_repair(self):
        data = fixture()
        rows = impact.inventory(data)
        row, = rows.values()
        visual = dict(row,impact="visual",action="defer")
        self.assertEqual(impact.summary([visual,row])["job_outcomes"],{"open":1})
        c = data["checks"]["crossings"][0]
        c.update(status="repaired",clearance_m=4.8)
        with self.assertRaisesRegex(ValueError,"Missing edit"):
            impact.ledger(rows,data,[])
        report = impact.ledger(rows,data,[dict(op="raise_rail",cleared=[c["id"]])])
        self.assertEqual(impact.summary(report+[visual])["job_outcomes"],{"solver":1})

    def test_missing_support_and_an_actual_obstacle(self):
        data = fixture()
        data["checks"]["issues"].append(dict(code="support_review",edge="track",s_m=30.,end_m=45.,
                                             span_count=2,x=0.,y=0.))
        row, = [r for r in impact.inventory(data).values() if r["kind"]=="support"]
        self.assertEqual(row["impact"],"visual")
        data["checks"]["supports"] = [dict(edge="track",s_m=50.,width_m=1.,x=0.,y=0.,foot_m=0.,
                                          top_m=3.,basis="survey")]
        surface = lambda x,y:dict(ground_m=0.)
        self.assertEqual(game_site.screen_posts(data,surface),[0])
        fixed,stats = game_site.supports(data,surface)
        self.assertEqual(stats["remaining"],[0])
        self.assertEqual(data["checks"]["supports"],fixed["checks"]["supports"])

    def test_generated_support_can_move(self):
        data=fixture(3.6)
        data["checks"]["supports"]=[dict(edge="track",s_m=50.,width_m=1.,x=0.,y=0.,foot_m=0.,
                                         top_m=3.6,basis="candidate")]
        surface = lambda x,y:dict(ground_m=0.)
        fixed,stats = game_site.supports(data,surface)
        self.assertEqual(stats["remaining"],[])
        self.assertEqual(stats["moved"],[0])
        self.assertNotEqual(fixed["checks"]["supports"],data["checks"]["supports"])

    def test_separate_warnings_and_rules(self):
        data = fixture()
        data["edges"][1]["issues"] = ["grade_limit","grade_change"]
        data["turns"]["unresolved"] = [11]
        extra = impact.secondary(data)
        self.assertEqual(len(impact.inventory(data)),1)
        self.assertEqual(len(extra["profiles"]),1)
        self.assertEqual(extra["relations"][0]["impact"],"uncertain")


class LocalSite(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        data = fixture()
        self.world = SimpleNamespace(root=self.root,data=data,original=data)
        self.rows = impact.inventory(data)
        self.trial = game_mcp.Trial(self.world,self.rows,[])
        self.session = game_mcp.Session(self.trial)
        self.site, = self.session.sites.values()

    def test_mcp_readonly_evidence_and_staging_guard(self):
        args = dict(site=self.site.job)
        self.assertIn("profile",self.session.handle("get_site",args)["ranges"])
        self.assertIsInstance(self.session.handle("get_map_image",args),bytes)
        self.assertTrue(self.session.call("get_map_image",dict(args,observation=1))["isError"])
        self.assertTrue(self.session.call("accept_trial",args)["isError"])
        self.assertEqual(self.session.handle("get_street_photos",args)["status"],"unavailable")
        self.assertEqual(self.trial.edits,[])

    def test_scope_never_grants_unrestricted_write(self):
        for settings in ({"junction":{"reach_m":6}},{"profile":{"max_shift_m":True}},
                         {"profile":{"reach_m":float("nan")}},{"profile":{"arbitrary":0}},{}):
            with self.assertRaises(ValueError):
                game_site.check_settings(self.site,settings)
        game_site.check_settings(self.site,{"profile":{"reach_m":240}})

    def test_inspect_paired_png(self):
        image = self.trial.snapshot(self.site)
        pair = game_mcp.comparison(image,image)
        self.assertEqual(int.from_bytes(pair[16:20],"big"),2*int.from_bytes(image[16:20],"big"))

    def test_retry_cached_review_and_no_raw_ids(self):
        provider = Provider(dict(check="approve"),dict(check="levels",radius_m=12,reason="Compare levels"))
        view = network_evidence.Evidence(None,self.world.data)
        q = game_review.Reviewer(self.root,2,client=provider)
        one = q.triage(self.site,view,[])
        self.assertEqual(one["check"],"levels")
        self.assertEqual(one,q.triage(self.site,view,[]))
        self.assertEqual(len(provider.sent),2)
        self.assertNotIn(self.site.job,str(provider.sent[0][0]))
        with self.assertRaises(game_review.Offline):
            q.ask("other",{})
