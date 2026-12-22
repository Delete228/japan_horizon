# SPDX-License-Identifier: GPL-3.0-only
"""Invented shorelines with measured banks and pavement spanning the water."""

from collections import Counter
import math
import struct
import unittest

from drive_terrain import Ground


def district(wet, roads=(), altitude=8.):
    def surface(x,y):
        level = 1. if wet(x,y) else None
        return dict(ground_m=altitude,water=level is not None,level_m=level)
    return Ground(dict(boxes=[[-4.,-4.,4.,4.]]),surface,roads,9)


class DrivingTerrain(unittest.TestCase):
    def check_coverage(self, ground):
        # Match the client's mask rule after the final f32 conversion.
        x,z,step,w,h = ground.grid
        area = Counter()
        wet = set()
        for owner,kind,*points in ground.water:
            self.assertEqual(owner,9)
            if kind==15:
                continue
            self.assertIn(kind,(6,10))
            coords = []
            for p in points:
                u,v = struct.unpack("<2f",struct.pack("<2f",*p[:2]))
                self.assertEqual((u,v),p[:2])
                coords.append(((u-x)/step,(-v-z)/step))
            u,v = (sum(row)/3 for row in zip(*coords))
            i,j = math.floor(u),math.floor(v)
            self.assertTrue(0<=i<w-1 and 0<=j<h-1)
            top = u-i+v-j<=1.
            for a,b in coords:
                self.assertTrue(i<=a<=i+1 and j<=b<=j+1)
                if top:
                    self.assertLessEqual(a-i+b-j,1.)
                else:
                    self.assertGreaterEqual(a-i+b-j,1.)
            a,b,c = coords
            twice = abs((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))
            self.assertGreater(twice,0.)
            area[i,j,top] += twice
            if kind==6:
                wet.add((i,j,top))
        self.assertEqual(set(area),wet)
        self.assertTrue(all(total==1. for total in area.values()))

    def test_all_shoreline_combinations_partition_same_grid_diagonal(self):
        for bits in range(16):
            with self.subTest(wet_corners=bits):
                ground = district(lambda x,y: bool(bits & 1<<((x>0)+2*(y<0))))
                self.check_coverage(ground)

    def test_bank_faces_share_wall_rim_and_preserve_the_contact_field(self):
        ground = district(lambda x,y:x<.7)
        self.check_coverage(ground)
        vertices = {kind:{p for _,k,*points in ground.water if kind==k for p in points}
                    for kind in (6,10,15)}
        self.assertTrue(vertices[15])
        self.assertEqual(vertices[15] - vertices[6] - vertices[10],set())
        for x,y,z in vertices[15]:
            self.assertAlmostEqual(x,.7,delta=2/128)
            self.assertIn(z,(1.,8.))
        # The hidden wet/dry slope still supplies exactly the same contacts.
        self.assertAlmostEqual(ground.surface(.5,0.)["ground_m"],.25*8.+.75*.1)
        self.assertEqual(ground.surface(2.,0.)["ground_m"],8.)

    def test_one_wet_sample_never_generates_an_empty_water_face(self):
        ground = district(lambda x,y:x==0. and y==0.)
        self.check_coverage(ground)
        self.assertEqual(ground.stats["water_faces"],6)
        self.assertEqual(ground.stats["dry_bank_faces"],12)

    def test_caps_stay_below_a_bridge_and_clear_a_low_road(self):
        def deck(kind,height):
            return [(1,kind,(-4.,-4.,height),(4.,-4.,height),(-4.,4.,height))]
        bridge = district(lambda x,y:x<.7,deck(1,4.))
        self.check_coverage(bridge)
        self.assertLessEqual(max(p[2] for *_,a,b,c in bridge.water for p in (a,b,c)),3.2)
        street = district(lambda x,y:x<.7,deck(0,1.))
        self.assertFalse(street.water)
        self.assertGreater(street.stats["dry_fringe_cells"],0)
        local = district(lambda x,y:x<.7,[(1,0,(-2.,-2.,1.),(-1.,-2.,1.),(-2.,-1.,1.))])
        self.assertTrue(local.water)
        self.check_coverage(local)


if __name__=="__main__":
    unittest.main()
