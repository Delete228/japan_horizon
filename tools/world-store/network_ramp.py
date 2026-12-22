# SPDX-License-Identifier: GPL-3.0-only
"""Try a bounded vertical correction along a connected, unbranched railway.

Each shared node and its two adjoining chords receive one common displacement.
The correction cannot cross a survey anchor, structure end or branch. Combined displacements stay within 4 m.
"""

from collections import defaultdict
from dataclasses import replace
import heapq
import math

import network_clearance as clearance
import network_cross as cross
import network_fit as fit
import network_junction as junction
import network_support as support


_MAX_REACH = 160.
_MARGIN = .03


def _ports(engine):
    if not hasattr(engine,"ramp_ports"):
        table = defaultdict(list)
        for e in engine.edges.values():
            table[e["a"]].append((e["id"],0))
            table[e["b"]].append((e["id"],len(e["samples"])-1))
        engine.ramp_ports = table
    return engine.ramp_ports


def _distances(engine,edge,indices):
    """Use zero distance across each terminal chord to preserve its grade."""
    incident = _ports(engine)
    heap = [(0.,edge["id"],i) for i in sorted(indices)]
    seen = {}
    boundary = _MAX_REACH
    while heap:
        d,key,i = heapq.heappop(heap)
        if d>=boundary:
            break
        if (key,i) in seen:
            continue
        e = engine.edges[key]
        n = len(e["samples"])
        if (e["network"]!="rail" or e["structure"]!=edge["structure"] or
                e["basis"][i]!="inferred" or e["samples"][i][2] is None or
                n<3):
            boundary = d
            break
        seen[key,i] = d
        if i in (0,n-1):
            peers = incident[e["a" if i==0 else "b"]]
            if len(peers)!=2 or peers[0][0]==peers[1][0]:
                boundary = d
                break
            for other,j in peers:
                heapq.heappush(heap,(d,other,j))
        for j in (i-1,i+1):
            if 0<=j<n:
                ds = 0. if min(i,j)==0 or max(i,j)==n-1 else abs(e["s_m"][j]-e["s_m"][i])
                heapq.heappush(heap,(d+ds,key,j))
    return seen,boundary


def _targets(engine,case):
    """Seed every sampled corner that fails a clearance, including marginal pairs."""
    for ident in case["items"]:
        r = engine.rows[ident]
        if r["status"]!="conflict" or r["reason"]!="insufficient_clearance":
            continue
        need = r["required_m"]+_MARGIN
        if r["b"]:
            a,b = (engine.edges[r[k]] for k in ("upper","lower"))
            if a["network"]!="rail" and b["network"]!="rail":
                continue
            pairs = clearance._contacts(a,b,{})
            if not pairs:
                continue
            failed = [(i,j,gap) for i,j in pairs
                      if (gap:=clearance._gap(a,b,[(i,j)])) is not None and gap<need]
            if not failed:
                continue
            delta = need-min(gap for _,_,gap in failed)
            for side,(edge,kind) in enumerate(((a,"bridge"),(b,"tunnel"))):
                if edge["structure"]==kind and edge["network"]=="rail":
                    yield r,edge,delta,{c[side]+offset for c in failed for offset in (0,1)}
        else:
            e = engine.edges[r["a"]]
            if e["network"]!="rail" or r["kind"]!="terrain" or e["structure"] not in ("bridge","tunnel"):
                continue
            limits = engine._probes(r["a"]).get(ident,())
            if limits and all(p.evaluate()[0] is not None for p in limits):
                indices = {cross._segment(e,p.sa)+i for p in limits if p.evaluate()[0]<need for i in (0,1)}
                if indices:
                    yield r,e,need-min(p.evaluate()[0] for p in limits),indices


def _shape(engine,distances,sign,shift,reach):
    new,levels = {},{}
    for (key,i),d in distances.items():
        if d>=reach:
            continue
        orig = engine.edges[key]
        if key not in new:
            shifts = orig.get("ramp_shift_m",[0.]*len(orig["samples"]))
            new[key] = dict(orig,samples=[p[:] for p in orig["samples"]],ramp_shift_m=shifts[:])
        t = d/reach
        v = new[key]["samples"][i]
        dz = sign*shift*(1.-t*t*(3.-2.*t))
        new[key]["ramp_shift_m"][i] += dz
        if abs(new[key]["ramp_shift_m"][i])>clearance.MAX_SHIFT_M:
            raise ValueError("Cumulative rail displacement exceeds 4 m")
        v[2] += dz
        if i in (0,len(orig["samples"])-1):
            node = orig["a" if i==0 else "b"]
            if node in levels and levels[node]!=v[2]:
                raise ValueError("Inconsistent shared rail endpoint")
            levels[node] = v[2]
    if not levels or len(new)>12:
        raise ValueError("Expected a bounded connected railway edit")
    for key,e in new.items():
        if any(p[2] is None for p in e["samples"]):
            raise ValueError("Missing rail profile")
        fit._check_edge(e)
        if (set(e["issues"])-set(engine.edges[key]["issues"]) or
                set(e["issues"]) & {"grade_limit","grade_change"}):
            raise ValueError("Ramp exceeds grade or curvature bounds")
        e["issues"] = engine.edges[key]["issues"][:]
    return new,levels


def _proposal(engine,case):
    for target,edge,delta,indices in _targets(engine,case):
        minimum = math.ceil(delta*1000)/1000
        if not 0<minimum<=clearance.MAX_SHIFT_M:
            continue
        distances,bound = _distances(engine,edge,indices)
        sign = 1 if edge["structure"]=="bridge" else -1
        tested = []
        for reach in sorted({min(r,math.floor(bound*100)/100) for r in
                             (10.,15.,18.,24.,30.,40.,50.,65.,80.,100.,130.,160.)}):
            if reach<5:
                continue
            try:
                _shape(engine,distances,sign,minimum,reach)
            except ValueError:
                continue
            tested.append(reach)
        if tested:
            return target,distances,sign,minimum,tested


def _crossings(engine,changed,target):
    """Recheck every affected carrier pair. Surface openings can only grow."""
    rows = []
    passed = set()
    for old in engine.rows.values():
        if not (old["a"] in changed or old["b"] in changed):
            rows.append(old)
            continue
        r = dict(old)
        rows.append(r)
        a = changed.get(r["a"],engine.edges[r["a"]])
        r["z_a_m"] = cross._at(a,r["s_a_m"])[2]
        if not r["b"]:
            # Other terrain clearances are conservative lower bounds. The only
            # permitted motions lift a bridge or deepen an existing tunnel.
            if r["id"]==target["id"]:
                probes = engine._probes(r["a"])[r["id"]]
                gap = min(replace(p,a=a).evaluate()[0] for p in probes)
                if gap<r["required_m"]+clearance.HEIGHT_PAD_M:
                    raise ValueError("Insufficient cover over rail profile")
                r.update(status="repaired",reason="connected_ramp",clearance_m=gap)
                passed.add(r["id"])
            continue
        b = changed.get(r["b"],engine.edges[r["b"]])
        r["z_b_m"] = cross._at(b,r["s_b_m"])[2]
        if r["reason"]=="disjoint_strips":
            continue
        if not r["upper"] or r["status"] in ("at_grade","unresolved"):
            raise ValueError("Protected or unresolved crossing")
        upper,lower = (a,b) if r["upper"]==r["a"] else (b,a)
        can_shrink = ((upper["id"] in changed and upper["structure"]=="tunnel") or
                      (lower["id"] in changed and lower["structure"]=="bridge"))
        if not can_shrink and r["status"]!="conflict":
            continue
        pairs = clearance._contacts(upper,lower,{})
        if not pairs:
            if can_shrink:
                raise ValueError("Cannot verify nearby clearance")
            continue
        gap = clearance._gap(upper,lower,pairs)
        if gap is None or gap<r["required_m"]+clearance.HEIGHT_PAD_M:
            if can_shrink:
                raise ValueError("Ramp obstructs another carrier")
            continue
        if r["status"]=="conflict":
            passed.add(r["id"])
            r.update(status="repaired",reason="connected_ramp")
        r.update(clearance_m=gap)
        r.pop("swept_lower_bound_m",None)
    if target["id"] not in passed:
        raise ValueError("Target opening is still blocked")
    return rows,passed


def _bearings(engine,changed):
    """Moved bridge posts can lengthen only if the extra space is unoccupied."""
    mobile = support._Sites(dict(edges=list(changed.values()),checks=dict(supports=[])),engine.surface)
    for key,s in engine._shared():
        if (key in changed or s["source"] in changed or not mobile.available(
                *s["cap"],support.CAP_HALF_M,s["cap_top_m"]-support.CAP_DEPTH_M,s["cap_top_m"],{})):
            raise ValueError("Ramp interferes with a shared cap")
    result = []
    for post in engine.data["checks"]["supports"]:
        key,s = post["edge"],post["s_m"]
        p = post["x"],post["y"]
        top = post["top_m"]
        if key in changed:
            if post.get("method") or "cap_m" in post or post["basis"]!="candidate":
                raise ValueError("Protected support on ramp")
            new_top = cross._at(changed[key],s)[2]-cross._depth(changed[key])
            if engine.sites is None:
                engine.sites = support._Sites(engine.data,engine.surface)
                for _,station in engine._shared():
                    engine.sites.reserve(*station["cap"],support.CAP_HALF_M)
            if not engine.sites.available(p,p,support.RADIUS_M,top,new_top,{key:s},p):
                raise ValueError("Ramp cannot extend support")
            top = new_top
            post = dict(post,top_m=top)
        if not mobile.available(p,p,support.RADIUS_M,post["foot_m"],top,{key:s}):
            raise ValueError("New profile obstructs an existing support")
        if "cap_m" in post and not mobile.available(
                *post["cap_m"],support.CAP_HALF_M,top,top+support.CAP_DEPTH_M,{}):
            raise ValueError("New profile obstructs a cap")
        result.append(post)
    return result

def _scene(engine,changed):
    """Compile only the rail fragment and retain every existing Studio reference."""
    original = engine.data["junctions"]
    site = original["scene"]
    originals = {r["id"]:r for r in original["runs"] if r["edge"] in changed}
    levels = {p["id"]:p["level"] for p in site["ports"]}
    runs,ports,records = {},{},{}
    for key,e in changed.items():
        prior = [r for r in originals.values() if r["edge"]==key]
        if not prior:
            raise ValueError("Carrier missing from the original scene")
        at = {e["a"]:levels[prior[0]["start"]],e["b"]:levels[prior[-1]["end"]]}
        warnings = []
        for run,record,pair,_ in junction._compile(e,original["trims"][key],at,engine.kit,warnings):
            runs[run["id"]] = run
            records[record["id"]] = record
            ports.update({p["id"]:p for p in pair})
        if warnings:
            raise ValueError("New track would require simplification")
    if runs.keys()!=originals.keys():
        raise ValueError("Ramp changed carrier identities")
    objects = [obj for obj in site["objects"] if any(
        obj["build"]["params"].get(k) in runs for k in ("run","carrier"))]
    if engine.kit is not None:
        from scene_records import validate
        validate(dict(site,runs=list(records.values()),ports=list(ports.values()),
                      objects=objects,patches=[]),engine.kit)
    def merge(rows,edits):
        if set(edits)-{r["id"] for r in rows}:
            raise ValueError("Unmatched track reference")
        return [edits.get(r["id"],r) for r in rows]
    scene = dict(site,ports=merge(site["ports"],ports),runs=merge(site["runs"],records))
    return dict(original,scene=scene,runs=merge(original["runs"],runs))


def _groups(edges):
    rail = {e["id"]:e for e in sorted(edges,key=lambda e:e["id"]) if e["network"]=="rail"}
    index = defaultdict(list)
    for key,e in rail.items():
        for i,(p,q) in enumerate(zip(e["samples"],e["samples"][1:])):
            for cell in cross._cells(p,q,max(p[3],q[3])/2+cross._margin(e)):
                index[cell].append((key,i))
    return list(cross._rail_groups(rail,index))


def ramp(engine,case,patch=None):
    """Describe a continuous family of metric edits or validate one worker proposal."""
    candidate = _proposal(engine,case)
    if candidate is None:
        if patch is not None:
            raise ValueError("No free connected rail approach within grade and survey limits")
        return dict(actionable=False,example={},instruction="Requires new survey data or joint redesign")
    target,distances,sign,minimum,reaches = candidate
    maximum = min(clearance.MAX_SHIFT_M,round(minimum+.12,3))
    if patch is None:
        return dict(actionable=True,example=dict(op="ramp",shift_m=minimum,reach_m=reaches[0]),
                    instruction="Propose a positive shift magnitude and approach reach for a connected rail "
                    "profile in meters. Use near-minimum shift and a smooth long reach within the ranges. "
                    "Shared ends move together. Every clearance and support is checked.",
                    direction="raise" if sign>0 else "lower",shift_range_m=[minimum,maximum],
                    reach_range_m=[reaches[0],reaches[-1]])
    if (not isinstance(patch,dict) or set(patch)!={"op","shift_m","reach_m"} or patch["op"]!="ramp"
            or type(patch["shift_m"]) not in (int,float) or type(patch["reach_m"]) not in (int,float)
            or not minimum<=patch["shift_m"]<=maximum or not reaches[0]<=patch["reach_m"]<=reaches[-1]):
        raise ValueError("Expected a ramp with shift_m and reach_m within the given limits")
    changed,levels = _shape(engine,distances,sign,patch["shift_m"],patch["reach_m"])
    data = engine.data
    nodes = []
    for n in data["nodes"]:
        if n["id"] in levels:
            if n["basis"]!="inferred":
                raise ValueError("Locked rail node")
            n = dict(n,z=levels[n["id"]])
        nodes.append(n)
    edges = [changed.get(e["id"],e) for e in data["edges"]]
    rows,passed = _crossings(engine,changed,target)
    posts = _bearings(engine,changed)
    studio = _scene(engine,changed)
    checks = dict(data["checks"],crossings=rows,supports=posts,rail_groups=_groups(edges),
                  issues=[r for r in data["checks"]["issues"] if r.get("crossing") not in passed])
    return dict(data,edges=edges,nodes=nodes,checks=checks,junctions=studio),dict(
        op="ramp",estimated=True,cleared=len(passed),tracks=len(changed),joins=len(levels))
