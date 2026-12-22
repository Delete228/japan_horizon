# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic connected railway edits and bounded rejection paths."""

from copy import deepcopy
import unittest

import network_cross
import network_junction
import network_patch
import network_repair
import network_ramp
from test_network_cross import edge


def flat(x,y):
    return {"ground_m":0.}


def fixture(*, tunnel=False, ceiling=False):
    z = -5. if tunnel else 5.45
    structure = "tunnel" if tunnel else "bridge"
    tracks = []
    for name,shift in (("left",-50.),("right",50.)):
        rail = edge(name,z,structure=structure,rail=True,layer=-1 if tunnel else 1,
                    basis="inferred",steps=40)
        for p in rail["samples"]:
            p[0] += shift
        tracks.append(rail)
    tracks[0]["b"] = tracks[1]["a"] = "join"
    tracks[0]["basis"][0] = tracks[1]["basis"][-1] = "observed"
    road = edge("road",0.,vertical=True,y=-1.)
    edges = [*tracks,road]
    if ceiling:
        edges.append(edge("roof",11.31,structure="bridge",layer=2,vertical=True,y=-3.))
    nodes = {}
    for e in edges:
        e.update(lanes=1,direction="both",eligible=True)
        for k,i in (("a",0),("b",-1)):
            x,y,h = e["samples"][i][:3]
            nodes[e[k]] = dict(id=e[k],x=x,y=y,z=h,basis=e["basis"][i],network=e["network"])
    # Screen the invented tracks without changing the initial profiles.
    pair = network_cross._cross(tracks[0],99.,road,50.)
    rows = [pair.report()]
    if ceiling:
        rows.append(network_cross._cross(tracks[0],97.,edges[-1],50.).report())
    data = dict(edges=edges,nodes=list(nodes.values()),checks=dict(
        crossings=rows,issues=[],supports=[],rail_groups=[]))
    data["junctions"] = network_junction.solve(data["nodes"],edges,[])
    case = dict(kind="conflict",items=[rows[0]["id"]],edges=["left","road"])
    return network_patch.Engine(data,flat,None),case


class ConnectedRail(unittest.TestCase):
    def test_two_tracks_and_their_four_terminal_samples_move_as_one(self):
        for tunnel in (True,False):
            engine,case = fixture(tunnel=tunnel)
            original = deepcopy(engine.data)
            proposal = network_ramp.ramp(engine,case)
            self.assertTrue(proposal["actionable"])
            patch = dict(proposal["example"],reach_m=35.)
            result,detail = network_ramp.ramp(engine,case,patch)
            self.assertEqual(engine.data,original)
            self.assertEqual(network_ramp.ramp(engine,case,patch),(result,detail))
            self.assertEqual((detail["tracks"],detail["joins"],detail["cleared"]),(2,1,1))
            node = next(n for n in result["nodes"] if n["id"]=="join")
            left,right = result["edges"][:2]
            for p in left["samples"][-2:]+right["samples"][:2]:
                self.assertEqual(p[2],node["z"])
            self.assertEqual(left["samples"][:2],original["edges"][0]["samples"][:2])
            self.assertEqual(right["samples"][-2:],original["edges"][1]["samples"][-2:])
            gap = result["checks"]["crossings"][0]
            self.assertGreaterEqual(gap["clearance_m"],gap["required_m"]+.02)
            self.assertEqual(gap["status"],"repaired")
            self.assertNotEqual(result["junctions"]["scene"],original["junctions"]["scene"])

    def test_branch_anchor_and_incompatible_track_block_translation(self):
        for reason in ("branch","anchor","structure"):
            engine,case = fixture()
            if reason=="branch":
                engine.edges["road"]["a"] = "join"
            elif reason=="anchor":
                engine.edges["right"]["basis"][1] = "observed"
            else:
                engine.edges["right"]["structure"] = "ground"
            self.assertFalse(network_ramp.ramp(engine,case)["actionable"])

    def test_replay_rejects_even_a_uniform_shift_at_a_branch(self):
        engine,case = fixture(tunnel=True)
        data,detail = engine.trial(case,engine.describe(case)["example"])
        self.assertEqual(detail["joins"],1)
        original = deepcopy(engine.data)
        shifted = deepcopy(data)
        for snapshot in (original,shifted):
            branch = deepcopy(snapshot["edges"][0])
            branch["id"] = "third"
            snapshot["edges"].append(branch)
        with self.assertRaisesRegex(ValueError,"locked join"):
            network_repair._joined_chords(original,shifted)

    def test_neighboring_upper_bridge_is_protected(self):
        engine,case = fixture(ceiling=True)
        before = deepcopy(engine.data)
        patch = network_ramp.ramp(engine,case)["example"]
        with self.assertRaisesRegex(ValueError,"obstructs"):
            network_ramp.ramp(engine,case,patch)
        self.assertEqual(engine.data,before)

    def test_fail_closed_on_fixed_posts_or_invalid_parameters(self):
        engine,case = fixture()
        patch = network_ramp.ramp(engine,case)["example"]
        for extra in (dict(shift_m=True),dict(shift_m=5.),dict(shift_m=float("nan")),
                      dict(reach_m=float("inf")),dict(other="invalid"),dict(op="cuts")):
            with self.assertRaises(ValueError):
                network_ramp.ramp(engine,case,dict(patch,**extra))
        engine.data["checks"]["supports"].append(dict(edge="left",s_m=90.,x=-10.,y=0.,
                                                     top_m=4.25,foot_m=0.,basis="survey"))
        with self.assertRaisesRegex(ValueError,"Protected support"):
            network_ramp.ramp(engine,case,patch)

    def test_engine_and_replay_guard_protect_connection_chords(self):
        engine,case = fixture(tunnel=True)
        spec = engine.describe(case)
        self.assertEqual(spec["example"]["op"],"ramp")
        data,detail = engine.trial(case,spec["example"])
        self.assertEqual(detail["joins"],1)
        self.assertTrue(network_repair._joined_chords(engine.data,data))
        data["edges"][1]["samples"][1][2] += .1
        with self.assertRaisesRegex(ValueError,"terminal chord"):
            network_repair._joined_chords(engine.data,data)
