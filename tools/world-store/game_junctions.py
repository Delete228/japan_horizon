# SPDX-License-Identifier: GPL-3.0-only
"""Fit game road approaches without changing the source graph or survey.

A trial owns complete strips and both of their junctions. It may shrink an
approach, relax an unbuildable bend or split a retraced driveway into parallel
access strips. Validate both the old movements and the proposed pavement.
"""

from collections import defaultdict
from itertools import pairwise
import math

import network
import network_choices
import network_clearance
import network_cross
import network_fit
import network_junction as junction
import network_patch


def _eligible(edge,bridge=False):
    return ((edge["structure"] == "ground" or bridge and edge["structure"] == "bridge") and edge["network"] == "road"
            and "authored" not in edge["basis"] and "locked" not in edge["basis"]
            and edge["direction"] in ("forward", "reverse", "both")
            and all(p[2] is not None for p in edge["samples"]))


def _taper(edge, side, width, reach, lanes):
    """Bound the total width derivative while never widening a measured envelope."""
    samples = [p[:] for p in edge["samples"]]
    steps = edge["s_m"]
    start = steps[-side]
    for s,p in zip(steps,samples):
        t = min(abs(s-start)/reach, 1.) if reach else 0.
        p[3] = min(p[3], width+(p[3]-width)*t*t*(3-2*t))
    for ps in (samples,samples[::-1]):
        for a,b in pairwise(ps):
            b[3] = min(b[3], a[3]+.36*math.dist(a[:2],b[:2]))
    result = dict(edge, samples=samples, lanes=lanes, issues=list(edge.get("issues",[])))
    if lanes != edge["lanes"]:
        result["lanes_source"] = "game"
        if edge["direction"]=="both":
            result.update(lanes_forward=lanes//2,lanes_backward=lanes-lanes//2)
    network_fit._check_edge(result)
    return result


def _bend(edge, radius):
    """Convolve uniformly spaced samples away from the locked terminal chords."""
    ss = edge["s_m"]
    points = edge["samples"]
    new = [p[:] for p in points]
    if len(points)<6:
        raise ValueError("Insufficient station count")
    for i in range(2,len(points)-2):
        r = min(ss[i]-ss[1],ss[-2]-ss[i],radius)
        window = [network_cross._at(edge,ss[i]+r*k/12) for k in range(-12,13)]
        target = [sum(p[axis] for p in window)/len(window) for axis in range(3)]
        if math.dist(target,points[i][:3])>2.5:
            raise ValueError("Excessive bend displacement")
        new[i][:3] = target
    dist = [0.]
    for a,b in pairwise(new):
        dist.append(dist[-1]+math.dist(a[:2],b[:2]))
    result = dict(edge,samples=new,s_m=dist,issues=list(edge.get("issues",[])))
    network_fit._check_edge(result)
    if set(result["issues"])-set(edge.get("issues",[])):
        raise ValueError("Bend makes the profile worse")
    return result


def _simple(edge, side, width, reach, cap, compact):
    lanes = edge["lanes"]
    minimum = 2 if edge["direction"]=="both" and lanes>1 else 1
    if (not any(k.startswith("turn:lanes") for k in edge["attrs"])
            and edge["attrs"].get("lanes:forward")==edge["attrs"].get("lanes:backward")):
        lanes = min(lanes,max(minimum,cap))
    return _taper(edge,side,lanes*width,None if compact else reach,lanes)


def _strips(run):
    ps = run["samples"]
    rows = [[junction._offset(p,u,p[3]*side) for side in (-.5,.5)]
            for p,u in zip(ps,junction._tangents(ps))]
    return [[a,b,d,c] for (a,b),(c,d) in pairwise(rows)]


def _boxes(parts):
    for ps in parts:
        yield [(min(xs),max(xs)) for xs in zip(*ps)], ps


def _bounds_overlap(a,b,z):
    return all(hi+pad>bot and top+pad>lo for (lo,hi),(bot,top),pad in zip(a,b,(0.,0.,z)))


def _hit(left,right,edge=None,old=(),peer=None):
    """Constrain overlap to the pre-existing footprint at untouched neighbors."""
    from scene_geometry import area, clip
    below = network_cross.HEADROOM_M+(network_cross._depth(edge) if edge else 0.)
    above = network_cross._opening(edge) if edge else network_cross.HEADROOM_M
    for a,p in left:
        for b,q in right:
            if (not _bounds_overlap(a,b,max(above,below))
                    or a[2][1]+below<=b[2][0] or b[2][1]+above<=a[2][0]):
                continue
            contact = clip(p,q)
            size = abs(area(contact))
            if size <= 1e-6:
                continue
            # Folded areas outside the affected junction must never grow.
            def contained(prior):
                return size <= 1e-6+sum(abs(area(clip(contact,original)))
                                        for box,original in prior if _bounds_overlap(a,box,1.))
            if old and contained(old) and (peer is None or contained(peer)):
                continue
            return True
    return False


def _triangles(patch):
    return [[patch["vertices_m"][i] for i in triangle] for triangle in patch["triangles"]]


class _Plan:
    def __init__(self, data, surface, kit):
        log = data.get("repair",{}).get("log",{})
        self.base = data
        self.kit = kit
        self.rows = data['checks']['crossings']
        self.guard = network_patch.Engine(data,surface,kit)
        self.nodes = {n["id"]:n for n in data["nodes"]}
        self.edges = {e["id"]:e for e in network_choices.apply_lanes(data,log.get("lanes",[]))["edges"]}
        self.incident = defaultdict(list)
        self.wanted = defaultdict(list)
        self.layers = defaultdict(set)
        self.locked = set(data["junctions"].get("offset_edges",[]))
        self.offset_edges = set(self.locked)
        self.crossed = set()
        self.bearings = {post["edge"] for post in data["checks"].get("supports",())}
        self.bearings.update(key for key,_ in self.guard._shared())
        self.edits = []
        self.changed = set()
        self.touched = set()
        for n,a,b in sorted(data["movements"]):
            self.wanted[n].append((a,b))
        for row in data["checks"]["crossings"]:
            self.crossed.update((row["a"],row["b"]))
            if row["status"]=="at_grade":
                self.locked.update((row["a"],row["b"]))
        for key,e in sorted(self.edges.items()):
            for i,k in enumerate(("a","b")):
                self.layers[e[k]].add(e["layer"])
                if e["network"]=="road":
                    self.incident[e[k]].append((key,i))
        self.levels = {k:("layer_"+str(min(v)).replace("-","m") if len(v)==1
                          else junction._id("transition", k)) for k,v in self.layers.items()}
        src = data["junctions"]
        self.trims = dict(src["trims"])
        self.patches = {p["node"]:p for p in src["patches"]}
        self.parts = defaultdict(list)
        ports = {p["id"]:p for p in src["scene"]["ports"]}
        records = {r["id"]:r for r in src["scene"]["runs"]}
        for run in src["runs"]:
            pair = ports[run["start"]],ports[run["end"]]
            self.parts[run["edge"]].append((run,records[run["id"]],pair,None))
        self.issues = {}
        self.boxes = defaultdict(set)
        self.polygons = {}
        for key,parts in self.parts.items():
            for run,*_ in parts:
                self._index(key,run["samples"],max(p[3] for p in run["samples"])/2)
        for nid,p in self.patches.items():
            self._index(nid,p["vertices_m"],0.)

    def _index(self, key, points, pad):
        bounds = list(zip(*points))
        for cell in network_cross._cells(tuple(map(min,bounds)),tuple(map(max,bounds)),pad):
            self.boxes[cell].add(key)
        self.polygons.pop(key,None)

    def _polygons(self,key):
        if key not in self.polygons:
            parts = (_triangles(self.patches[key]) if key in self.patches else
                     [poly for run,*_ in self.parts.get(key,()) for poly in _strips(run)])
            self.polygons[key] = list(_boxes(parts))
        return self.polygons[key]

    def _near(self, geometry, skip):
        nearby = set()
        for bounds,_ in geometry:
            for cell in network_cross._cells(*zip(*bounds)):
                nearby.update(self.boxes[cell])
        for key in sorted(nearby-skip):
            yield key,self._polygons(key)

    def _check(self, parts, patches):
        shapes = {n:list(_boxes(_triangles(p))) for n,p in patches.items()}
        for key,records in parts.items():
            shapes[key] = list(_boxes([poly for run,*_ in records for poly in _strips(run)]))
        compared = []
        for ident,shape in shapes.items():
            for key,other in self._near(shape,shapes.keys()):
                edge = self.edges.get(key)
                if _hit(shape,other,edge,self._polygons(ident)):
                    raise ValueError("Street overlaps a nearby surface "+ident[:7]+" with "+key[:7])
            for k,prior in compared:
                if _hit(shape,prior,old=self._polygons(ident),peer=self._polygons(k)):
                    raise ValueError("Overlapping approaches "+ident[:7]+" with "+k[:7])
            compared.append((ident,shape))
        guards = list(patches.values())
        for records in parts.values():
            for run,*_ in records:
                guards.extend(dict(vertices_m=poly,triangles=[[0,1,2],[0,2,3]]) for poly in _strips(run))
        if self.base["checks"].get("supports") or self.bearings:
            self.guard._guard_bearings(guards)

    def _patch(self, node, edges, parts, issues):
        ends, ports = [], {}
        for k,side in self.incident[node]:
            for run,_,pair,_ in parts.get(k,self.parts.get(k,())):
                ends.append((run,bool(side)==(run["direction"]=="forward")))
                ports.update((p["id"],p) for p in pair)
        if len({run["edge"] for run,_ in ends})<2 or self.nodes[node].get("z") is None:
            raise ValueError("Incomplete junction")
        local = {k:edges.get(k,self.edges[k]) for k,_ in self.incident[node]}
        return junction._patch(self.nodes[node],ends,ports,local,self.wanted[node],issues,self.kit)

    def _balance(self,updates,cuts):
        """Propagate a narrowed section across unbranched continuations."""
        pending = list(updates)
        while pending:
            key = pending.pop()
            e = updates[key]
            for i,n in enumerate((e["a"],e["b"])):
                if len(self.incident[n])!=2:
                    continue
                for other,side in self.incident[n]:
                    if key==other:
                        continue
                    peer = self.edges[other]
                    previous = self.edges[key]["samples"][-i][3]
                    if abs(peer["samples"][-side][3]-previous)>1e-6:
                        continue
                    paired = updates.get(other,peer)
                    width = e["samples"][-i][3]
                    if width >= paired["samples"][-side][3]-1e-6:
                        continue
                    if (other in self.locked or not _eligible(peer,bridge=other not in self.bearings) or
                            len(updates)>12 or width<2.5*paired["lanes"]):
                        raise ValueError("Protected width continuation")
                    updates[other] = _taper(paired,side,width,12.,paired["lanes"])
                    cuts[other] = self.trims[other]
                    pending.append(other)

    def trial(self, op, node, updates, cuts, require_turn=True):
        updates,cuts = dict(updates),dict(cuts)
        self._balance(updates,cuts)
        parts, changes, diags = {}, {}, {}
        if not updates or self.locked.intersection(updates):
            raise ValueError("No editable approaches")
        for key,e in updates.items():
            if not _eligible(e,bridge=key not in self.bearings):
                raise ValueError("Protected approach")
            diags[key] = []
            parts[key] = junction._compile(e,cuts[key],self.levels,self.kit,diags[key],retry=True)
        touched = {e[side] for e in updates.values() for side in ("a","b")}
        gained = []
        for k in sorted(touched):
            if len(self.incident[k])<2:
                continue
            before = self.patches.get(k)
            diags[k] = []
            candidate = self._patch(k,updates,parts,diags[k])
            if candidate==before:
                continue
            prior = set(map(tuple,before["movements"])) if before else set()
            now = set(map(tuple,candidate["movements"]))
            if prior-now:
                raise ValueError("Lost movement")
            gained.extend(sorted(now-prior))
            changes[k] = candidate
        if require_turn and not any(n==node for n,a,b in gained):
            raise ValueError("No restored movement")
        self._check(parts,changes)
        self.edits.append(dict(op=op,node=node,restored=list(map(list,gained)),
                               cuts_m={k:list(v) for k,v in cuts.items()},
                               lanes={k:e["lanes"] for k,e in updates.items()},
                               widths_m={k:[round(p[3],3) for p in e["samples"]] for k,e in updates.items()}))
        self.parts.update(parts)
        self.patches.update(changes)
        self.issues.update(diags)
        if op in ("court","split"):
            # Only the short compiled portions between the two physical mouths
            # are displaced. Original crossing and profile stations stay valid.
            self.locked.update(updates)
            self.offset_edges.update(updates)
        else:
            self.trims.update(cuts)
            self.edges.update(updates)
        self.changed.update(updates)
        self.touched.update(changes)
        for key,entries in parts.items():
            for run,*_ in entries:
                self._index(key,run["samples"],max(p[3] for p in run["samples"])/2)
        for k,p in changes.items():
            self._index(k,p["vertices_m"],0.)

    def finish(self):
        """Retain untouched objects, including validated rail, bridge and crossing edits."""
        if not self.edits:
            return self.base
        source = self.base["junctions"]
        by_id = {r["id"] for k in self.changed for r,*_ in self.parts[k]}
        stale = {self.patches[n]["id"] for n in self.touched}
        patches = [self.patches[k] for k in sorted(self.patches)]
        claimed = {pid for p in patches for pid in p["ports"]}
        affected = self.changed | {k for n in self.touched for k,_ in self.incident[n]}
        roads = {r["id"] for k in affected for r,*_ in self.parts[k]}
        scene = source["scene"]
        objects = [obj for obj in scene["objects"]
                   if not ((obj["build"]["id"]=="junction_v1" and obj["build"]["params"]["patch"] in stale)
                       or (obj["build"]["id"]=="road_v1" and obj["build"]["params"]["run"] in roads))]
        issues = [r for r in source["issues"] if r.get("node",r.get("edge")) not in self.issues and
                  not (r["code"]=="open_ramp" and r["edge"] in affected)]
        for k in sorted(self.issues):
            issues.extend(self.issues[k])
        for k in sorted(affected):
            e = self.edges[k]
            for run,*_ in self.parts[k]:
                ramp = e["attrs"].get("highway","").endswith("_link")
                if ramp and (run["start"] not in claimed or run["end"] not in claimed):
                    issues.append(dict(code="open_ramp",edge=k))
                    ramp = False
                objects.append(next(junction._objects(e,run,ramp)))
        for n in sorted(self.touched):
            p = self.patches[n]
            objects.append(junction._generator("j_"+p["id"],"junction",patch=p["id"],
                                              ports=p["ports"],turns=p["turns"]))
        records = [r for r in scene["runs"] if r["id"] not in by_id]
        port_ids = {p["id"] for k in self.changed for _,_,pair,_ in self.parts[k] for p in pair}
        ports = [p for p in scene["ports"] if p["id"] not in port_ids]
        runs = [r for r in source["runs"] if r["id"] not in by_id]
        for k in sorted(self.changed):
            for run,record,pair,_ in self.parts[k]:
                records.append(record)
                ports.extend(pair)
                runs.append(run)
        scene = dict(scene,objects=objects,ports=ports,runs=records,patches=[
            {k:p[k] for k in ("id","vertices_m","triangles")} for p in patches])
        result = dict(source,scene=scene,runs=runs,patches=patches,issues=issues,
                      movements=sorted(m for p in patches for m in p["movements"]),
                      trims={k:list(v) for k,v in self.trims.items()},offset_edges=sorted(self.offset_edges))
        edges = [dict(self.edges[e["id"]],attrs=e["attrs"]) if e["id"] in self.changed else e
                 for e in self.base["edges"]]
        cleared = {c for edit in self.edits for c in edit.get("cleared",[])}
        checks = dict(self.base["checks"],crossings=self.rows)
        if cleared:
            checks["issues"] = [row for row in checks["issues"] if row.get("crossing") not in cleared]
        data = dict(self.base,edges=edges,junctions=result,checks=checks)
        data["audit"] = network.audit(data)
        if set(map(tuple,source["movements"]))-set(map(tuple,result["movements"])):
            raise ValueError("Missing previously compiled movement")
        return data


def _approach_options(plan,n,lane,reach):
    incident = plan.incident[n]
    arms = [(plan.edges[k],i) for k,i in incident]
    current = {e["id"]:tuple(plan.trims[e["id"]]) for e,i in arms}
    initial = junction._cuts(arms)
    # Focus the search on the short arms. When that fails, try their neighbors.
    short = {k for k,i in incident if initial[k,i] > current[k][i]-.25}
    allowed = {e["id"] for e,_ in arms if _eligible(e) and e["id"] not in plan.locked}
    sizes = [(128,100.,False),(128,lane,False),(128,lane,True),(2,lane,True),(1,lane,True),(1,2.5,True)]
    for cap,width,compact in dict.fromkeys(sizes):
        for keys in dict.fromkeys((frozenset(short & allowed),frozenset(allowed))):
            changed = {e["id"]:_simple(e,i,width,reach,cap,compact) for e,i in arms if e["id"] in keys}
            wanted = junction._cuts([(changed.get(k,plan.edges[k]),i) for k,i in incident])
            for offset in (0.,.25,1.,2.,4.,8.):
                cuts = {}
                for k,i in incident:
                    if k not in changed:
                        continue
                    e = changed[k]
                    pair = list(current[k])
                    space = min(pair[i]+reach,e["s_m"][-1]-pair[1-i]-.25)
                    pair[i] = min(space,max(.5,wanted[k,i]+offset))
                    cuts[k] = pair
                if all(min(pair)>=0 for pair in cuts.values()):
                    yield changed,cuts


def _driveway(plan,n):
    """A short retraced service road can represent both sides of a small court."""
    for k,_ in plan.incident[n]:
        a = plan.edges[k]
        if (not _eligible(a) or a["attrs"].get("highway")!="service" or a["direction"]!="both"
                or a["lanes"]!=1 or not 4<=a["s_m"][-1]<=14 or not a.get("source")):
            continue
        for other,_ in plan.incident[n]:
            b = plan.edges[other]
            if (other <= k or a["source"]!=b.get("source") or a["a"]!=b["b"] or a["b"]!=b["a"]
                    or not _eligible(b) or a["layer"]!=b["layer"] or a["attrs"]!=b["attrs"]
                    or b["direction"]!="both" or b["lanes"]!=1):
                continue
            u,v = a["samples"][0],a["samples"][-1]
            length = math.dist(u[:2],v[:2])
            if (length<4. or abs(v[2]-u[2])>.05*length or
                    max(a["s_m"][-1],b["s_m"][-1])>length+.02):
                continue
            for width in (2.75,2.5):
                for dist in (1.85,2.,1.65):
                    if length<2*dist+.25:
                        continue
                    updates,cuts = {},{}
                    for edge in (a,b):
                        p,q = edge["samples"][0],edge["samples"][-1]
                        dx,dy = junction._direction(p,q)
                        lateral = width/2+.03
                        lane = []
                        for t in (dist,length-dist):
                            z = p[2]+(q[2]-p[2])*t/length
                            lane.append([p[0]+dx*t+dy*lateral,p[1]+dy*t-dx*lateral,z,width,0.])
                        start = math.hypot(dist,lateral)
                        end = start+length-2*dist
                        # The junction owns the triangles up to the two outer cuts.
                        updates[edge["id"]] = dict(edge,samples=[p,*lane,q],s_m=[0.,start,end,end+start],
                                                   basis=[edge["basis"][0],"inferred","inferred",edge["basis"][-1]])
                        cuts[edge["id"]] = (start,start)
                    yield "court",updates,cuts


def _split(plan,n):
    """Space very close one-way arms over the short run between two patches."""
    arms = [(plan.edges[k],i) for k,i in plan.incident[n]]
    for a,side in arms:
        for b,j in arms:
            if (b["id"]<=a["id"] or j!=side or a["layer"]!=b["layer"] or
                    a["direction"]!=b["direction"] or a["direction"] not in ("forward","reverse") or
                    not all(_eligible(e) and e["lanes"]==1 and 6<=e["s_m"][-1]<=14 for e in (a,b))):
                continue
            p = a["samples"][-side]
            u,v = [e["samples"][side-1] for e in (a,b)]
            if (abs(u[2]-v[2])>.20 or not .75<=math.dist(u[:2],v[:2])<=2.4 or
                    any(abs(q[2]-p[2])>.05*e["s_m"][-1] or
                        math.dist(q[:2],p[:2])<e["s_m"][-1]-.05 for e,q in ((a,u),(b,v)))):
                continue
            dx,dy = junction._direction(p,[(u[0]+v[0])/2,(u[1]+v[1])/2])
            center = math.dist(p[:2],[(u[0]+v[0])/2,(u[1]+v[1])/2])
            for width in (2.8,2.5):
                for first,second in ((.47,.45),(.55,.4),(.42,.47),(.45,.5)):
                    changed,cuts = {},{}
                    for edge,q in ((a,u),(b,v)):
                        sign = math.copysign(1.,(q[0]-p[0])*dy-(q[1]-p[1])*dx)
                        lateral = sign*(width/2+.05)
                        strip = [p]
                        for t in (first,1-second):
                            strip.append([p[0]+dx*center*t+dy*lateral,p[1]+dy*center*t-dx*lateral,
                                          p[2]+(q[2]-p[2])*t,width,0.])
                        strip.append(q)
                        if side:
                            strip.reverse()
                        ss = [0.]
                        for start,end in pairwise(strip):
                            ss.append(ss[-1]+math.dist(start[:2],end[:2]))
                        changed[edge["id"]] = dict(edge,samples=strip,s_m=ss,basis=["inferred"]*4)
                        cuts[edge["id"]] = [ss[1],ss[-1]-ss[2]]
                    yield "split",changed,cuts


def _trial_options(plan,n,lane,reach):
    yield from _driveway(plan,n)
    yield from _split(plan,n)
    for k,_ in plan.incident[n]:
        if k not in plan.crossed and not plan.parts.get(k) and _eligible(plan.edges[k]):
            for radius in (5.,6.,7.,4.):
                try:
                    edge = _bend(plan.edges[k],radius)
                except ValueError:
                    continue
                yield "bend", {k:edge}, {k:plan.trims[k]}
    for updates,cuts in _approach_options(plan,n,lane,reach):
        yield "junction",updates,cuts


def _service_pairs(plan):
    groups = defaultdict(list)
    for row in plan.base["checks"]["crossings"]:
        if row["kind"]=="road_road" and row.get("reason")=="unknown_order" and row["status"]=="unresolved":
            groups[tuple(sorted((row["a"],row["b"])))].append(row)
    for keys,group in sorted(groups.items()):
        if len(group)!=2:
            continue
        a,b = sorted((plan.edges[k] for k in keys),key=lambda e:e["attrs"].get("highway")!="service")
        common = {a["a"],a["b"]} & {b["a"],b["b"]}
        if (len(common)!=1 or a["attrs"].get("highway")!="service" or a["lanes"]!=1 or
                not all(_eligible(e) and e["id"] not in plan.locked and plan.parts.get(e["id"])
                        for e in (a,b)) or a["layer"]!=b["layer"]):
            continue
        yield common.pop(),a,b,group


def _service(plan,n,a,b,group,surface,reach,lateral):
    """Separate a small service road that crosses and returns over a parallel street."""
    key = a["id"]
    def span(e):
        return sorted(r["s_a_m" if r["a"]==e["id"] else "s_b_m"] for r in group)
    first,last = span(a)
    dx,dy = network_cross._tangent(b,sum(span(b))/2)
    if last-first>40. or any(abs(dx*u+dy*v)<.8 for u,v in
                              (network_cross._tangent(a,s) for s in (first,last))):
        return
    s = a["s_m"]
    first,last = first-7.,last+7.
    left,right = min(first-s[1],reach),min(s[-2]-last,reach)
    if min(left,right)<8.:
        return
    for shift in ([lateral] if lateral is not None else [3.,4.,4.8,5.2,5.8,6.5,7.5]):
        for amount in (shift,-shift):
            samples = []
            for i,(x,y,z,w,f) in zip(s,a["samples"]):
                t = min(1.,max(0.,1.-max((first-i)/left,(i-last)/right)))
                move = amount*t*t*(3.-2.*t)
                samples.append([x+dy*move,y-dx*move,z,w,f])
            stations = [0.]
            for p,q in pairwise(samples):
                stations.append(stations[-1]+math.dist(p[:2],q[:2]))
            candidate = dict(a,samples=samples,s_m=stations)
            try:
                network_fit._check_edge(candidate)
                if candidate["issues"]:
                    continue
                # Crossing records remain pinned to the same samples. Reject a
                # relocation if a third carrier reaches the adjusted interval.
                rows = []
                for row in plan.rows:
                    if key not in (row["a"],row["b"]):
                        rows.append(row)
                        continue
                    field = "s_a_m" if row["a"]==key else "s_b_m"
                    at = row[field]
                    if row not in group and first-left-10.<=at<=last+right+10.:
                        raise ValueError("Adjacent crossing")
                    idx = network_cross._segment(a,at)
                    t = (at-s[idx])/(s[idx+1]-s[idx])
                    mapped = stations[idx]+t*(stations[idx+1]-stations[idx])
                    updated = dict(row,**{field:mapped})
                    if row in group:
                        updated.update(status="repaired",reason="disjoint_strips")
                    rows.append(updated)
                cuts = plan.trims[key]
                parts = junction._compile(candidate,cuts,plan.levels,plan.kit,[],retry=True)
                polygons = [poly for r,*_ in parts for poly in _strips(r)]
                if any(network_clearance._touches([p[:2] for p in poly],[q[:2] for q in near])
                       for bounds,poly in _boxes(polygons) for box,near in plan._polygons(b["id"])
                       if all(hi+.05>bottom and top+.05>lo for (lo,hi),(bottom,top)
                           in zip(bounds[:2],box[:2]))):
                    continue
                for p,q in zip(a["samples"],samples):
                    if p[:2]!=q[:2]:
                        info = surface(*q[:2])
                        if info.get("water") or info.get("ground_m") is None or abs(info["ground_m"]-q[2])>3.:
                            raise ValueError("Unsupported ground")
                plan.trial("service",n,{key:candidate},{key:cuts},False)
            except ValueError:
                continue
            plan.rows = rows
            plan.locked.add(key)
            plan.edits[-1].update(cleared=[r["id"] for r in group],lateral_m=amount,
                                  reach_m=[left,right])
            return


def solve(data,surface,kit,*,targets=None,settings=None):
    """Return an isolated game-layer revision and an ordered audit of successful edits."""
    options = dict(lane_width_m=2.8,reach_m=20.,lateral_m=None)
    if settings is not None:
        if type(settings) is not dict or set(settings)-options.keys():
            raise ValueError("Unknown junction settings")
        options.update(settings)
    lane,reach = options["lane_width_m"],options["reach_m"]
    if any(type(v) not in (int,float) for v in (lane,reach)) or not 2.5<=lane<=3.5 or not 5<=reach<=60:
        raise ValueError("Invalid game lane width or approach reach")
    lateral = options["lateral_m"]
    if lateral is not None and (type(lateral) not in (int,float) or not 1.<=lateral<=8.):
        raise ValueError("Invalid lateral shift")
    if not data["junctions"]["scene"]:
        return data,[]
    plan = _Plan(data,surface,kit)
    nodes = sorted({n for n,a,b in data["audit"]["missing"]})
    for n in nodes:
        if targets is not None and n not in targets:
            continue
        before = plan.patches.get(n)
        if before and len(before["movements"])==len(plan.wanted[n]):
            continue
        if len({k for k,_ in plan.incident[n]})!=len(plan.incident[n]):
            continue
        if any(i["code"] in ("lane_tag_excluded","lane_tag_count") and i.get("node")==n
               for i in data["junctions"]["issues"]):
            continue
        try:
            for op,updates,cuts in _trial_options(plan,n,lane,reach):
                try:
                    plan.trial(op,n,updates,cuts)
                except ValueError:
                    continue
                break
        except ValueError:
            continue
    for key in sorted(plan.edges):
        e = plan.edges[key]
        if ("width_rate" not in e.get("issues",()) or not _eligible(e) or
                targets is not None and not {e["a"],e["b"]}.intersection(targets)):
            continue
        trial = _taper(e,0,e["samples"][0][3],reach,e["lanes"])
        if "width_rate" not in trial["issues"]:
            try:
                plan.trial("width",e["a"],{key:trial},{key:plan.trims[key]},False)
            except ValueError:
                continue
    if surface is not None:
        for n,a,b,group in _service_pairs(plan):
            if targets is None or n in targets:
                _service(plan,n,a,b,group,surface,reach,lateral)
    return plan.finish(),plan.edits
