# SPDX-License-Identifier: GPL-3.0-only
"""Invented east, north, up test fixtures for the local road bake."""

from copy import deepcopy
from math import hypot
import unittest

import drive_detail as detail


def land(x,y):
    return dict(ground_m=0.)


def edge(key, points, *, width=6., kind="ground", rail=False, direction="both", lanes=2, **tags):
    samples = [[*p,width,0.] for p in points]
    s = [0.]
    for a,b in zip(samples,samples[1:]):
        s.append(s[-1]+hypot(b[0]-a[0],b[1]-a[1]))
    return dict(id=key,network="rail" if rail else "road",structure=kind,samples=samples,s_m=s,
                a=key+"_a",b=key+"_b",attrs=tags,lanes=lanes,direction=direction,width_m=width)


def rect(owner,kind,x0,x1,y0,y1,z=0.,grade=0.,fall=0.):
    a,b,c,d = ((x,y,z+x*fall+y*grade) for x,y in ((x0,y0),(x1,y0),(x1,y1),(x0,y1)))
    return [(owner,kind,a,b,c),(owner,kind,a,c,d)]


def scene(edges,roads,*,surface=land,posts=()):
    data = dict(edges=edges,checks=dict(supports=posts),boxes=[[-50,-50,50,50]])
    owners = {i:e["id"] for i,e in enumerate(edges,1)}
    return detail.build(data,surface,roads,owners)


class DrivingDetail(unittest.TestCase):
    def test_markings_follow_exact_final_plane_and_do_not_cover_junctions(self):
        e = edge("main",[(0.,-9.,1.),(0.,9.,1.)],width=12.,lanes=4,highway="trunk")
        roads = rect(1,0,-6,6,-9,9,1.,grade=.03,fall=.02)+rect(2,0,-6,6,9,13,1.27)
        before = deepcopy((e,roads))
        first = scene([e],roads)
        self.assertEqual(before,(e,roads))
        self.assertEqual(first,scene([e],roads))
        details,_,stats = first
        self.assertGreater(stats.get("kind_11",0),0)
        self.assertGreater(stats.get("kind_12",0),0)
        for owner,kind,*triangle in details:
            if kind in (detail.WHITE,detail.AMBER):
                self.assertEqual(owner,1)
                for x,y,z in triangle:
                    self.assertAlmostEqual(z,1.+x*.02+y*.03+detail.PAINT_M)
                    self.assertLessEqual(y,9.)
        e["attrs"]["lane_markings"] = "no"
        self.assertFalse(any(r[1] in (detail.WHITE,detail.AMBER) for r in scene([e],roads)[0]))

    def test_curb_opens_for_driveway_and_never_crosses_a_shared_seam(self):
        e = edge("main",[(0.,0.,0.),(0.,9.,0.)],sidewalk="right")
        roads = sum((rect(1,0,-3,3,i,i+3) for i in (0,3,6)),[])
        # The side street covers part of the middle curb. Its vertices
        # intentionally differ from the main road's two edge vertices.
        roads += rect(2,0,3,9,3.1,5.9)
        details,_,stats = scene([e],roads)
        self.assertEqual(stats["sidewalk_sections"],2)
        for _,kind,*triangle in details:
            if kind in (detail.CURB,detail.WALK):
                self.assertTrue(all(p[0]>=3. for p in triangle))
                self.assertTrue(all(p[1]<=3. for p in triangle) or all(p[1]>=6. for p in triangle))

    def test_separated_one_way_median_requires_an_empty_gap(self):
        a = edge("a",[(0.,-5.,0.),(0.,5.,0.)],direction="forward",highway="primary")
        b = edge("b",[(7.,5.,0.),(7.,-5.,0.)],direction="forward",highway="primary")
        roads = rect(1,0,-3,3,-5,5)+rect(2,0,4,10,-5,5)
        self.assertEqual(scene([a,b],roads)[2]["median_sections"],1)
        self.assertNotIn("median_sections",scene([a,b],roads+rect(3,0,3,4,-2,2))[2])
        b["direction"] = "both"
        self.assertNotIn("median_sections",scene([a,b],roads)[2])

    def test_median_resumes_after_the_side_street(self):
        e1 = edge("n",[(0.,-9.,0.),(0.,9.,0.)],direction="forward",highway="trunk")
        e2 = edge("s",[(7.,9.,0.),(7.,-9.,0.)],direction="forward",highway="trunk")
        runs = sum((rect(1,0,-3.,3.,y,y+6.)+rect(2,0,4.,10.,y,y+6.) for y in (-9.,-3.,3.)),[])
        details,_,stats = scene([e1,e2],runs+rect(3,0,3.,4.,-2.,2.))
        self.assertEqual(stats["median_sections"],2)
        for owner,kind,*triangle in details:
            if kind==detail.MEDIAN:
                self.assertTrue(all(p[1]>=3. for p in triangle) or all(p[1]<=-3. for p in triangle))

    def test_support_and_cap_rejected_even_when_center_misses_the_road(self):
        road = rect(1,0,-2,2,-5,5)
        post = dict(x=2.48,y=0.,width_m=1.,foot_m=0.,top_m=6.)
        posts = [post,dict(post,x=3.),dict(post,x=6.,top_m=2.,cap_m=[(6.,0.),(-6.,0.)]),
                 dict(post,x=130.),dict(post,x=8.,top_m=5.,cap_m=[(8.,0.),(-6.,0.)])]
        _,blocks,stats = scene([],road,posts=posts)
        self.assertEqual(stats["rejected_supports"],2)
        self.assertEqual(stats["supports"],2)
        self.assertEqual(stats["caps"],1)
        self.assertEqual(len(blocks),3)
        self.assertTrue(all(block[-1]==1 for block in blocks))
        self.assertEqual(scene([],road,surface=lambda x,y:dict(water="river"),posts=posts)[1],[])

    def test_rail_underside_has_space_for_the_lower_street(self):
        rail = edge("e",[(-10.,0.,4.),(0.,0.,4.),(10.,0.,4.)],kind="bridge",rail=True,
                    width=3.2,gauge="1435")
        road = rect(2,0,-3,3,-6,6)
        details,blocks,stats = scene([rail],road)
        self.assertEqual(stats["thin_rail_sections"],2)
        self.assertEqual(blocks,[])
        self.assertGreaterEqual(min(p[2] for *_,a,b,c in details for p in (a,b,c)),3.)
        ys = {abs(p[1]) for _,k,*tri in details if k==detail.STEEL for p in tri}
        self.assertAlmostEqual(min(ys)*2,1.435)
        rail["structure"] = "tunnel"
        self.assertEqual(scene([rail],road)[0],[])

    def test_yard_ends_take_supported_buffers_without_inventing_connections(self):
        e = edge("yard",[(0.,0.,8.),(10.,0.,8.)],kind="bridge",rail=True,service="yard")
        other = edge("line",[(10.,0.,8.),(20.,0.,8.)],kind="bridge",rail=True)
        other["a"] = e["b"]
        _,blocks,stats = scene([e,other],[])
        self.assertEqual(stats["buffer_stops"],1)
        self.assertEqual(stats["terminal_abutments"],1)
        self.assertEqual(len(blocks),1)
        self.assertAlmostEqual(blocks[0][0],1.1)
        _,blocks,stats = scene([e,other],rect(3,0,-2.,6.,-5.,5.))
        self.assertEqual(stats["unsupported_terminals"],1)
        self.assertEqual(blocks,[])
        below = edge("under",[(2.,-8.,4.),(2.,8.,4.)],kind="bridge",rail=True)
        self.assertEqual(scene([e,other,below],[])[1],[])
        beside = edge("side",[(0.,2.7,4.),(10.,2.7,4.)],kind="bridge",width=3.2,rail=True)
        _,narrow,_ = scene([e,other,beside],[])
        self.assertEqual(narrow[0][3],.65)
        self.assertEqual(scene([e,other],[],surface=lambda x,y:dict(water="river"))[1],[])

    def test_rail_clip_and_missing_heights_stay_explicit(self):
        rail = edge("track",[(-12.,0.,2.),(0.,0.,2.),(10.,0.,2.)],kind="bridge",rail=True)
        road = rect(2,0,-3,3,-6,6)
        self.assertEqual(scene([rail],road)[2]["omitted_track_obstructions"],2)
        rail["samples"][1][2] = None
        self.assertEqual(scene([rail],road)[2]["missing_track_sections"],2)
        rail = edge("track",[(150.,0.,9.),(160.,0.,9.)],kind="bridge",rail=True)
        self.assertFalse(scene([rail],road)[0])

    def test_bridge_preserves_water_and_crossing_below(self):
        e = edge("bridge",[(0.,-8.,6.),(0.,8.,6.)],kind="bridge",lanes=1)
        roads = rect(1,1,-3,3,-8,8,6.)+rect(2,0,-8,8,-3,3)
        details,_,stats = scene([e],roads,surface=lambda x,y:dict(water="river",level_m=-1.))
        self.assertEqual(stats["barrier_sections"],2)
        self.assertEqual(min(p[2] for _,_,*tri in details for p in tri),5.25)
        self.assertFalse(any(t[1] in (detail.BANK,detail.WALL) for t in details))

    def test_tunnel_has_open_entrances_and_wall_lining(self):
        e = edge("bore",[(0.,-8.,-5.),(0.,8.,-5.)],kind="tunnel",lanes=1)
        road = rect(1,2,-3,3,-8,8,-5.)+rect(2,0,-3,3,8,12,-5.)
        details,_,stats = scene([e],road)
        self.assertEqual(stats["portal_headers"],2)
        self.assertEqual(stats["tunnel_walls"],2)
        for _,kind,*tri in details:
            if kind==detail.PORTAL:
                self.assertGreaterEqual(min(p[2] for p in tri),-2.)
            if kind==detail.LINING and min(p[2] for p in tri)<-2.:
                self.assertTrue(all(abs(p[0])==3. for p in tri))

    def test_cut_and_fill_touch_dry_ground_only(self):
        e = edge("e",[(0.,-8.,1.),(0.,8.,1.)],lanes=1)
        road = rect(1,0,-3,3,-8,8,1.)
        _,_,stats = scene([e],road,surface=lambda x,y:dict(ground_m=2. if x>0 else 0.))
        self.assertEqual(stats["embankments"],1)
        self.assertEqual(stats["retaining_walls"],1)
        self.assertFalse(scene([e],road,surface=lambda x,y:dict(water="river",level_m=-1.))[0])


if __name__=="__main__":
    unittest.main()
