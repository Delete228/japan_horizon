# SPDX-License-Identifier: GPL-3.0-only
"""Fit game-only vertical offsets with shared approaches over a fixed survey.

Keep the source coordinates, surveyed heights, permits and port labels. Only
a fitted game section receives a displacement. Grade, swept openings, fixed
posts and side roads are checked before the replacement leaves this module.
"""
from collections import defaultdict
from dataclasses import replace
import heapq
import math

from game_impact import OPENING_M, TRACK_SPACE_M
import network_clearance as clearance
import network_cross as cross
import network_fit as fit
import network_junction as junction
import network_patch as patch
import network_ramp as ramp
import network_support as support


def _field(engine, edge, indices, reach, dip=False):
    """Shortest along-track distance to the footprint, across every branch.

    Contract terminal chords into one station so both sides of an existing
    join retain the same tangent and slope, even at a switch. Stop the
    taper before an author lock, a tunnel entrance or a free end.
    """
    incident = ramp._ports(engine)
    # At a decorative rail fork, overlapping bridge and ground strips
    # can have a common physical slab. Move the full overlap together.
    coupled, fixed = defaultdict(set), set()
    for node in engine.data["nodes"]:
        if node.get("locked") or node.get("basis")=="authored":
            fixed.update(incident[node["id"]])
    for key,s in engine._shared():
        for k,station in ((key,s["s"]),(s["source"],s["source_s_m"])):
            i = cross._segment(engine.edges[k],station)
            fixed.update(((k,i),(k,i+1)))
    for r in engine.rows.values():
        if (r["kind"]!="rail_rail" or r["status"]!="conflict"
                or r["clearance_m"] is None or r["clearance_m"]>0):
            continue
        a,b = engine.edges[r["a"]],engine.edges[r["b"]]
        if {a["structure"],b["structure"]}!={"ground","bridge"}:
            continue
        members = [(e["id"],i+t) for p,q in clearance._contacts(a,b,{}) or []
                   for e,i in ((a,p),(b,q)) for t in (0,1)]
        for m in members:
            coupled[m].update(members)
    heap = [(0., edge["id"], i) for i in sorted(indices)]
    seen = {}
    while heap:
        d, key, i = heapq.heappop(heap)
        if d >= reach:
            break
        if (key, i) in seen:
            continue
        e = engine.edges[key]
        n = len(e["samples"])
        if (e["network"] != edge["network"] or e["structure"] == "tunnel"
                or e["basis"][i] in ("authored", "unknown") or e["samples"][i][2] is None
                or e.get("locked") or n < 2 or (key,i) in fixed
                or dip and e["structure"]!="bridge"):
            reach = d
            break
        seen[key, i] = d
        for member in coupled.get((key,i),()):
            heapq.heappush(heap,(d,*member))
        if i in (0, n-1):
            peers = incident[e["a" if i == 0 else "b"]]
            if len(peers) == 1:
                reach = d
                break
            for other, j in peers:
                heapq.heappush(heap, (d, other, j))
        for j in (i-1, i+1):
            if 0 <= j < n:
                ds = 0. if min(i,j) == 0 or max(i,j) == n-1 else abs(e["s_m"][j]-e["s_m"][i])
                heapq.heappush(heap, (d+ds, key, j))
    return seen, reach


def _shape(engine, field, reach, delta, bound):
    changed, levels = {}, {}
    if reach < 3.:
        raise ValueError("No approach")
    for (k, i), d in field.items():
        if d >= reach:
            continue
        source = engine.edges[k]
        if k not in changed:
            if any(p[2] is None for p in source["samples"]):
                raise ValueError("Missing track heights")
            shifts = source.get("game_shift_m", [0.]*len(source["samples"]))
            changed[k] = dict(source, samples=[p[:] for p in source["samples"]], game_shift_m=shifts[:])
        e = changed[k]
        t = d/reach
        dz = delta*(1.-t*t*t*(10.-15.*t+6.*t*t))
        e["game_shift_m"][i] += dz
        if abs(e["game_shift_m"][i]) > bound+1e-6:
            raise ValueError("Exceeded total shift")
        e["samples"][i][2] += dz
        if i in (0, len(e["samples"])-1):
            node = e["a" if i == 0 else "b"]
            z = e["samples"][i][2]
            if node in levels and levels[node] != z:
                raise ValueError("Split node")
            levels[node] = z
    _fair(engine,changed,levels,delta)
    for k, e in changed.items():
        fit._check_edge(e)
        if max(map(abs,e["game_shift_m"]))>bound+1e-6:
            raise ValueError("Fairing exceeds total shift")
        if set(e["issues"])-set(engine.edges[k]["issues"]):
            raise ValueError("Excess grade")
        e["issues"] = engine.edges[k]["issues"][:]
    return changed, levels


def _seed(engine, row, need):
    upper, lower = (engine.edges[row[key]] for key in ("upper", "lower"))
    pairs = clearance._contacts(upper,lower,{})
    if not pairs:
        raise ValueError("Missing contact")
    failed = [(i,g) for i,j in pairs if (g:=clearance._gap(upper,lower,[(i,j)])) is not None and g < need+.05]
    if not failed:
        raise ValueError("No shortfall")
    return upper, {p for i,_ in failed for p in (i, i+1)}, need+.05-min(g for _,g in failed)

def _constraints(src):
    """Linear bounds on all grades and changes. Never worsen existing spikes."""
    pts = src["samples"]
    g = fit.GRADE[src["network"]]
    rate = fit.GRADE_RATE[src["network"]]
    a = None
    for i, (p, q) in enumerate(zip(pts,pts[1:])):
        if p[2] is None or q[2] is None:
            raise ValueError("Missing profile")
        b = math.dist(p[:2], q[:2])
        slope = (q[2]-p[2])/b
        yield ((i,-1/b),(i+1,1/b)), slope, max(g,abs(slope))
        if a:
            yield ((i-1,1/a),(i,-1/a-1/b),(i+1,1/b)), slope-prev, max(rate*(a+b)/2,abs(slope-prev))
        a, prev = b, slope


def _fair(engine, changed, levels, delta):
    """Bound slope and rate by projecting offsets on the sampled graph.

    Samples at a shared terminal chord have the same variable. A station
    within the contact footprint cannot move toward the vehicle.
    """
    sign = 1 if delta>0 else -1
    delta = abs(delta)
    groups, parent = {}, {}
    def representative(key):
        while key in parent:
            key = parent[key]
        return key
    for k,e in changed.items():
        for i, side in ((0,"a"), (-1,"b")):
            node = e[side]
            if node not in levels:
                continue
            points = e["samples"]
            # Small edges can join two groups through the same chord.
            for j in (i,1 if i==0 else -2):
                key = (k,j%len(points))
                a,b = representative(groups.get(key,node)),representative(node)
                if a!=b:
                    parent[a] = b
                groups[key] = b
    ids, offsets, limits, mapping = {},[],[],{}
    for k,e in changed.items():
        original = engine.edges[k]
        items = []
        for i,p in enumerate(e["samples"]):
            loc = (k,i)
            d = sign*(p[2]-original["samples"][i][2])
            if abs(d)<1e-9:
                items.append(-1)
                continue
            key = representative(groups.get(loc,loc))
            if key not in ids:
                ids[key] = len(offsets)
                offsets.append(d)
                limits.append(d if abs(delta-d)<1e-7 else 0.)
            items.append(ids[key])
        mapping[k] = items
    # Propagate available grade in both directions. For a rise `h`
    # at station i, the next rise j must be at least
    # h + z_i - z_j - (grade * length). For a fixed station this
    # same inequality bounds the rise of every upstream sample.
    arcs = defaultdict(list)
    for k,e in changed.items():
        src = engine.edges[k]
        ids_here = mapping[k]
        pts = src["samples"]
        stations = src["s_m"]
        for i,(a,b,p,q) in enumerate(zip(ids_here,ids_here[1:],pts,pts[1:])):
            if a == b:
                continue
            budget = .93*fit.GRADE[src["network"]]*math.dist(p[:2],q[:2])
            gap = sign*(q[2]-p[2])
            # Match the end chord before relaxing interior slopes. The
            # permitted grade change grows with distance from either end.
            span = stations[i+1]-stations[i]
            room = min(stations[i]-stations[0],stations[-1]-stations[i+1])
            taper = max(0.,room)*fit.GRADE_RATE[src["network"]]*.8*span
            arcs[a].append((b,min(taper,max(0.,budget+gap))))
            arcs[b].append((a,min(taper,max(0.,budget-gap))))
    # Stay above the desired taper wherever possible, propagate a
    # complementary upper envelope inward from the unaffected area.
    heap = [(-h,i) for i,h in enumerate(offsets)]
    heapq.heapify(heap)
    while heap:
        h,i = heapq.heappop(heap)
        if offsets[i] > -h:
            continue
        for j,cost in arcs[i]:
            if j != -1 and -h-cost > offsets[j]:
                offsets[j] = -h-cost
                heapq.heappush(heap,(h+cost,j))
    offsets.append(0.)
    heap = [(h,i) for i,h in enumerate(offsets)]
    heapq.heapify(heap)
    while heap:
        h,i = heapq.heappop(heap)
        if offsets[i] < h:
            continue
        for j,cost in arcs[-1 if i == len(offsets)-1 else i]:
            if j != -1 and h+cost < offsets[j]:
                offsets[j] = h+cost
                heapq.heappush(heap,(h+cost,j))
    if any(x < limit-1e-7 for x,limit in zip(offsets,limits)):
        raise ValueError("Approach too short")
    checks, links = [],defaultdict(list)
    for k,e in changed.items():
        items = mapping[k]
        for terms, orig, bound in _constraints(engine.edges[k]):
            by_id = defaultdict(float)
            for i,c in terms:
                if items[i]!=-1:
                    by_id[items[i]] += c
            terms = [(i,c) for i,c in by_id.items() if abs(c)>1e-10]
            norm = sum(c*c for _,c in terms)
            if not norm:
                continue
            for i,_ in terms:
                links[i].append(len(checks))
            checks.append((terms,sign*orig,bound,norm))
    active = range(len(checks))
    for step in range(80):
        next_checks = set()
        for j in active:
            terms,orig,bound,norm = checks[j]
            err = orig + sum(c*offsets[i] for i,c in terms)
            if abs(err) <= bound+.00002:
                continue
            adjust = (math.copysign(bound,err)-err)/norm
            for i,c in terms:
                x = min(delta, max(limits[i], offsets[i]+adjust*c))
                if abs(x-offsets[i]) > 1e-9:
                    next_checks.update(links[i])
                    offsets[i] = x
        if not next_checks:
            break
        active = sorted(next_checks)
    for k,e in changed.items():
        original = engine.edges[k]
        for i,j in enumerate(mapping[k]):
            if j==-1:
                continue
            dz = sign*offsets[j]
            e["samples"][i][2] = original["samples"][i][2]+dz
            e["game_shift_m"][i] = (original["game_shift_m"][i] if "game_shift_m" in original else 0.)+dz
            if i in (0,len(mapping[k])-1):
                levels[e["a" if i==0 else "b"]] = e["samples"][i][2]


def _required(edge):
    return OPENING_M + (edge.get("lining_m",cross.LINING_M) if edge["structure"]=="tunnel" else 0.)


def _recheck(engine, changed, target, *, bore=None, dip=False):
    """Screen previously clear neighbors and all touched contact regions."""
    rows, passed = [], []
    contacts, strips = {}, {}
    for old in engine.rows.values():
        if old["a"] not in changed and old["b"] not in changed:
            rows.append(old)
            continue
        r = dict(old)
        rows.append(r)
        for k in ("a","b"):
            if r[k] in changed:
                r["z_"+k+"_m"] = cross._at(changed[r[k]],r["s_"+k+"_m"])[2]
        if not r["b"]:
            if dip:
                # The prior opening bounds every sample in the compressed
                # terrain group. Subtract the largest descent on that strip.
                key = r["a"]
                drop = max(q[2]-p[2] for p,q in zip(changed[key]["samples"],engine.edges[key]["samples"]))
                if drop > 1e-8:
                    if (r["status"] not in ("clear","repaired") or r["clearance_m"] is None or
                            r["clearance_m"]-drop < r["required_m"]+.02):
                        raise ValueError("Track dip risks terrain intrusion")
                    r["clearance_m"] -= drop
                continue
            # Rising bridges increase ground clearance. Recompute if a
            # better conservative worst-case clearance may close the case.
            if r["status"]=="conflict" and r["kind"]=="terrain":
                probes = engine._probes(r["a"]).get(r["id"])
                if probes:
                    gap = min(replace(p,a=changed[r["a"]]).evaluate()[0] for p in probes)
                    if gap is not None and gap >= r["required_m"]+.02:
                        r.update(clearance_m=gap, status="repaired", reason="game_profile")
                        passed.append(r["id"])
            continue
        if r["reason"]=="disjoint_strips":
            continue
        if not r["upper"] or r["status"] in ("at_grade","unresolved"):
            raise ValueError("Protected crossing")
        a,b = r["upper"],r["lower"]
        can_shrink = a in changed if bore or dip else b in changed
        if bore and b==bore and r["overlap"] and r["status"]=="conflict":
            # Excavation ends at the physical mouth of the trimmed run,
            # not at the center of the adjoining open junction.
            tunnel = changed[b]
            trimmed = dict(tunnel,samples=junction._trim(tunnel,engine.data["junctions"]["trims"][b]))
            if clearance._contacts(engine.edges[a],trimmed,{})==[]:
                r.update(status="repaired",reason="disjoint_strips",clearance_m=None)
                passed.append(r["id"])
                continue
        if not can_shrink and r["status"]!="conflict":
            continue
        if (a,b) not in contacts:
            upper = changed.get(a,engine.edges[a])
            lower = changed.get(b,engine.edges[b])
            pairs = clearance._contacts(upper, lower, strips)
            gap = clearance._gap(upper,lower,pairs) if pairs else None
            prior = clearance._gap(engine.edges[a],engine.edges[b],pairs) if pairs else None
            contacts[a,b] = (gap,prior)
        gap,prior = contacts[a,b]
        if gap is None:
            if can_shrink:
                raise ValueError("Unknown footprint")
            continue
        if r["status"]=="conflict":
            if gap+1e-6 < prior or old["clearance_m"] is None or gap+1e-6 < old["clearance_m"]:
                if can_shrink and gap+1e-6 < prior:
                    raise ValueError("Worse unresolved gap")
                continue
            if gap >= r["required_m"]+.02:
                r.update(status="repaired", reason="game_profile")
                if not r.pop("game_clear",False):
                    passed.append(r["id"])
                r.pop("game_required_m",None)
            elif (not old.get("game_clear") and engine.edges[b]["network"]=="road"
                  and gap >= _required(engine.edges[b])+.02):
                r.update(game_clear=True,game_required_m=_required(engine.edges[b]),reason="game_profile")
                passed.append(r["id"])
            elif (dip and not old.get("game_clear") and engine.edges[b]["network"]=="rail"
                    and b in changed and engine.edges[a]["network"]=="road" and gap>=TRACK_SPACE_M+.02):
                r.update(game_clear=True,game_required_m=TRACK_SPACE_M,reason="game_profile")
                passed.append(r["id"])
        elif gap < r["required_m"]+.02:
            if gap+1e-6 < prior:
                raise ValueError("Reduced clearance")
            continue
        r.update(clearance_m=gap)
        r.pop("swept_lower_bound_m", None)
    if target["id"] not in passed:
        raise ValueError("Target still blocked")
    return rows,passed


def _posts(engine,changed):
    """Only free provisional posts can extend to the underside of a new deck."""
    mobile = support._Sites(dict(edges=list(changed.values()),checks=dict(supports=[])),engine.surface)
    for k,s in engine._shared():
        if not mobile.available(*s["cap"],support.CAP_HALF_M,s["cap_top_m"]-support.CAP_DEPTH_M,
                                s["cap_top_m"],{k:s["s"],s["source"]:s["source_s_m"]}):
            raise ValueError("Shared cap")
    posts, moved = [], []
    for post in engine.data["checks"]["supports"]:
        key,s = post["edge"],post["s_m"]
        p = (post["x"],post["y"])
        top = post["top_m"]
        if key in changed:
            dz = cross._at(changed[key],s)[2]-cross._at(engine.edges[key],s)[2]
            if abs(dz) > 1e-8:
                if (post["basis"]!="candidate" or "cap_m" in post or post.get("method")=="portal"):
                    raise ValueError("Fixed post")
                if dz < 0. and top+dz-post["foot_m"] < 2.:
                    raise ValueError("Insufficient bearing height")
                if dz > 0. and not engine.sites.available(p,p,support.RADIUS_M,top,top+dz,{key:s},p):
                    post = _relocate(engine,changed[key],s,moved,mobile)
                    top,s = post["top_m"],post["s_m"]
                    p = (post["x"],post["y"])
                else:
                    top += dz
                    post = dict(post, top_m=top)
        if not mobile.available(p,p,support.RADIUS_M,post["foot_m"],top,{key:s}):
            raise ValueError("New pier collision")
        if "cap_m" in post and not mobile.available(
                *post["cap_m"],support.CAP_HALF_M,top,top+support.CAP_DEPTH_M,{}):
            raise ValueError("New cap collision")
        posts.append(post)
    return posts,moved


def _relocate(engine,edge,station,moved,mobile):
    """Slide a single free bearing along the same bridge, avoiding traffic."""
    k = edge["id"]
    ends = [0.,edge["s_m"][-1]]
    for p in engine.data["checks"]["supports"]:
        if p["edge"] == k and p["s_m"] != station:
            ends.append(next((m["to_m"] for m in moved if m["edge"] == k and m["from_m"] == p["s_m"]), p["s_m"]))
    low, high = max(s for s in ends if s<station), min(s for s in ends if s>station)
    for i in range(1,41):
        for sign in (-1,1):
            s = station + sign*i/2.
            if not low+support.MIN_M <= s <= high-support.MIN_M:
                continue
            if s-low > (support.END_M if low==0. else support.LONG_M):
                continue
            if high-s > (support.END_M if high==ends[1] else support.LONG_M):
                continue
            for trial in engine.sites.stations(edge,s):
                post = trial["posts"][0]
                p = (post["x"],post["y"])
                if (any(math.dist(p,m["at_m"]) < support.MIN_M for m in moved)
                        or not mobile.available(p,p,support.RADIUS_M,post["foot_m"],post["top_m"],{k:s})):
                    continue
                moved.append(dict(edge=k,from_m=station,to_m=s,at_m=list(p)))
                return post
    raise ValueError("No free station for bearing")


def _trial(engine, row, need, step, bound):
    dip = engine.edges[row["lower"]]["network"]=="rail"
    if dip:
        upper = engine.edges[row["lower"]]
        idx,dz = set(),0.
        for item in engine.rows.values():
            if item["lower"]!=upper["id"] or item["kind"]!="road_rail" or item["status"]!="conflict":
                continue
            road = engine.edges[item["upper"]]
            pairs = clearance._contacts(road,upper,{})
            gap = clearance._gap(road,upper,pairs) if pairs else None
            if gap is not None and gap<TRACK_SPACE_M+.05:
                dz = min(dz,gap-(TRACK_SPACE_M+.05))
                idx.update(j+t for _,j in pairs for t in (0,1))
        if not idx or dz < -2.:
            raise ValueError("No short bridge dip")
    else:
        upper,idx,dz = _seed(engine,row,need)
    field,reach = _field(engine,upper,idx,step,dip=dip)
    changed,levels = _shape(engine,field,reach,dz,bound)
    rows,cleared = _recheck(engine,changed,row,dip=dip)
    posts,moved = _posts(engine,changed)
    scene = ramp._scene(engine,changed)
    checks = dict(engine.data["checks"],crossings=rows,supports=posts,
            issues=[x for x in engine.data["checks"]["issues"] if x.get("crossing") not in cleared])
    result = dict(engine.data,checks=checks,
        nodes=[dict(n,z=levels[n["id"]]) if n["id"] in levels else n for n in engine.data["nodes"]],
        edges=[changed.get(k,e) for k,e in engine.edges.items()],junctions=scene)
    return result,dict(op="lower_rail" if dip else "raise_rail",cleared=cleared,edge=upper["id"],joins=len(levels),
                       edges=sorted(changed),shift_m=dz,reach_m=reach,relocated=moved)

def _abutment(engine, row, edge):
    """Continue an actual adjoining deck over a short wet bank to dry land."""
    start = row["s_a_m"]<.001
    length = edge["s_m"][-1]
    if length<4 or not start and abs(length-row["s_a_m"])>.001:
        return None
    node = edge["a" if start else "b"]
    arms = ramp._ports(engine)[node]
    if len(arms)!=2:
        return None
    bridge = next((engine.edges[k] for k,_ in arms if k!=edge["id"]), None)
    if not bridge or bridge["structure"]!="bridge" or bridge["network"]!="road":
        return None
    p,q = edge["samples"][0 if start else -1],bridge["samples"][0 if node==bridge["a"] else -1]
    if p[:3]!=q[:3] or abs(p[3]-q[3])>.01:
        return None
    runs = engine.data["junctions"]["runs"]
    if not {edge["id"],bridge["id"]}.issubset(r["edge"] for r in runs):
        return None
    dry, least = 0, math.inf
    for step in range(1+int(min(9.,length)*4)):
        s = step*.25 if start else length-step*.25
        x,y,z,w,slope = cross._at(edge,s)
        if z is None or abs(w-p[3])>.75:
            return None
        dx,dy = cross._tangent(edge,s)
        count = math.ceil(w/.5)
        wet, landed = False, True
        for j in range(count+1):
            t = w*(j/count-.5)
            spot = engine.surface(x+t*dy,y-t*dx)
            deck = z+t*slope
            if spot.get("water"):
                if spot.get("level_m") is None:
                    return None
                least = min(least,deck-cross._depth(bridge)-spot["level_m"])
                wet = True
            elif spot.get("ground_m") is None or abs(deck-spot["ground_m"])>.75:
                landed = False
        dry = dry+1 if landed and not wet else 0
        if dry>=4:
            if math.isfinite(least) and least>=.10:
                return dict(edge=edge["id"],node=node,bridge=bridge["id"],length_m=step*.25,
                            clearance_m=least,basis="game_bank")
            break
    return None


def _bank_height(surface,x,y):
    """Estimate missing dry-bank elevation only where nearby ground exists."""
    points = []
    for radius in (2.,4.,8.,12.,18.,24.):
        for i in range(12):
            u = math.tau*i/12.
            item = surface(x+radius*math.cos(u),y+radius*math.sin(u))
            value = item.get("ground_m")
            if not item.get("water") and value is not None and math.isfinite(value):
                points.append(value)
        if len(points)>=4:
            return max(points)+.15
    return None


def _relief(engine,row,edge,cut):
    """Describe a local game terrain cut without overwriting a source sample."""
    probes = engine._probes(edge["id"]).get(row["id"],())
    if not probes or edge["structure"]!="bridge" or cut<=0.:
        return None
    stamps, bounds = [], []
    for probe in probes:
        x,y,z,w,fall = cross._at(edge,probe.sa)
        if z is None:
            return None
        ceiling = z-cross._depth(edge)-abs(fall)*w*.5
        limit = ceiling-.08
        dx,dy = cross._tangent(edge,probe.sa)
        count = math.ceil(w/.5)
        samples = []
        missing = False
        for j in range(count+1):
            offset = w*(j/count-.5)
            a,b = x+offset*dy,y-offset*dx
            info = engine.surface(a,b)
            if info.get("water"):
                continue
            base = info.get("ground_m")
            if base is None:
                missing = True
                base = _bank_height(engine.surface,a,b)
            if base is None or not math.isfinite(base):
                return None
            samples.append(base)
        if not samples or max(samples)-limit>cut:
            return None
        actual = min(max(samples),limit)
        bounds.append((ceiling-actual,probe.sa,actual))
        stamps.append(dict(x=x,y=y,s_m=probe.sa,radius_m=math.hypot(w*.5,2.5),
                           blend_m=3.,ceiling_m=limit,fill_m=actual if missing else None))
    # Preserve occupied foundations and verify any neighboring tunnel cover.
    nearby = set()
    for stamp in stamps:
        center = stamp["x"], stamp["y"]
        radius = stamp["radius_m"]+stamp["blend_m"]
        for cell in cross._cells(center,center,radius):
            for obs in engine.sites.obstacles.get(cell,()):
                k = obs[6]
                if k and engine.edges[k]["structure"]=="tunnel":
                    nearby.add(k)
        for post in engine.data["checks"]["supports"]:
            if math.dist(center,(post["x"],post["y"])) < radius+support.RADIUS_M:
                if post["foot_m"]>stamp["ceiling_m"]:
                    return None
    for k in sorted(nearby):
        e = engine.edges[k]
        for stamp in stamps:
            p = stamp["x"], stamp["y"]
            span = stamp["radius_m"]+stamp["blend_m"]
            for a,b in zip(e["samples"],e["samples"][1:]):
                radius = span+max(a[3],b[3])*.5+cross._margin(e)
                if support.distance(p,a,b)<=radius and (None in (a[2],b[2]) or
                        max(a[2],b[2])+cross._opening(e)+.1>stamp["ceiling_m"]):
                    return None
    gap,station,level = min(bounds)
    a,b,z = cross._at(edge,station)[:3]
    return dict(row,status="repaired",reason="game_bank_cut",clearance_m=gap,
                z_b_m=level,z_a_m=z,s_a_m=station,x=a,y=b,game_relief=stamps)


def terrain_surface(data,surface):
    """Evaluate the same reproducible dry cuts and inferred infill during baking."""
    index = defaultdict(list)
    for row in data["checks"]["crossings"]:
        for stamp in row.get("game_relief",()):
            p = stamp["x"],stamp["y"]
            for cell in cross._cells(p,p,stamp["radius_m"]+stamp["blend_m"]):
                index[cell].append(stamp)

    trenches = defaultdict(list)
    for edge in data["edges"]:
        if not edge.get("game_trench"):
            continue
        for i,(a,b) in enumerate(zip(edge["samples"],edge["samples"][1:])):
            width = max(a[3],b[3])*.5 + 1.
            for cell in cross._cells(a,b,width):
                trenches[cell].append((edge,i))

    def sample(x,y):
        info = surface(x,y)
        if info.get("water"):
            return info
        initial = info.get("ground_m")
        height = initial
        cell = (math.floor(x/cross.CELL_M),math.floor(y/cross.CELL_M))
        for stamp in index.get(cell,()):
            if stamp.get("fill_only") and initial is not None:
                continue
            d = math.hypot(x-stamp["x"],y-stamp["y"])-stamp["radius_m"]
            if d<stamp["blend_m"]:
                t = max(0.,d)/stamp["blend_m"]
                if initial is not None:
                    lower = min(initial,stamp["ceiling_m"])
                    height = min(height,lower+(initial-lower)*t*t*(3.-2.*t))
                elif stamp["fill_m"] is not None and d<=0:
                    height = min(stamp["fill_m"],height) if height is not None else stamp["fill_m"]
        # Open cuts along ground approaches taper over the outer meter.
        # Use the nearest section per trench to avoid a stair-stepped lip.
        closest = {}
        for edge,i in trenches.get(cell,()):
            a,b = edge["samples"][i:i+2]
            d = support.distance((x,y),a,b)
            key = edge["id"]
            if key not in closest or d<closest[key][0]:
                closest[key] = (d,edge,i)
        for d,edge,i in closest.values():
            s = cross._along(edge,i,(x,y))
            _,_,z,w,fall = cross._at(edge,s)
            t = max(0.,d-w*.5)
            if t<1. and height is not None:
                ceiling = z-.05-abs(fall)*w*.5
                height -= max(0.,height-ceiling)*(1.-t*t*(3.-2.*t))
        return dict(info,ground_m=height) if initial!=height else info
    return sample


def _surface(engine,targets,cut):
    checked, edits, abutments = [], [], []
    for r in engine.rows.values():
        checked.append(r)
        if r["id"] not in targets or r["b"] or r["status"] not in ("unresolved","conflict"):
            continue
        e = engine.edges[r["a"]]
        if e["network"]!="road" or not e["eligible"]:
            continue
        if r["kind"]=="water" and e["structure"]=="ground":
            extension = _abutment(engine,r,e)
            if not extension:
                continue
            abutments.append(extension)
            updated = dict(r,status="repaired",reason="game_bank",clearance_m=extension["clearance_m"])
        elif r["kind"]=="terrain":
            updated = _relief(engine,r,e,cut)
            if not updated:
                continue
        else:
            continue
        checked[-1] = updated
        edits.append(dict(op=updated["reason"],edge=e["id"],cleared=[r["id"]]))
    if not edits:
        return engine.data, []
    before = engine.data["checks"]
    cleared = {item["cleared"][0] for item in edits}
    checks = dict(before,crossings=checked,abutments=before.get("abutments",[])+abutments,
                  issues=[x for x in before["issues"] if x.get("crossing") not in cleared])
    return dict(engine.data,checks=checks), edits


def solve(data,surface,kit,*,targets=None,settings=None):
    """Resolve connected track and bank edits into an isolated game revision."""
    settings = {} if settings is None else settings
    if not isinstance(settings,dict) or set(settings)-{"reach_m","max_shift_m","terrain_cut_m"}:
        raise ValueError("Unknown profile setting")
    reach = patch._number(settings.get("reach_m",220.),60.,900.,"reach_m")
    bound = patch._number(settings.get("max_shift_m",11.),.1,12.,"max_shift_m")
    cut = patch._number(settings.get("terrain_cut_m",1.5),0.,3.,"terrain_cut_m")
    engine = patch.Engine(data,surface,kit)
    if targets is None:
        targets = set(engine.rows)
    if not targets:
        return data,[]
    sites = support._Sites(data,surface)
    engine.sites = sites
    entries = sorted((r for r in engine.rows.values() if r["id"] in targets and
                r["status"]=="conflict" and r["b"] and r["upper"] and
                r["kind"]=="road_rail" and
                any(engine.edges[k]["network"]=="rail" and engine.edges[k]["structure"]=="bridge"
                    for k in (r["upper"],r["lower"])) and
                r["clearance_m"] is not None),key=lambda x:(x["clearance_m"]-x["required_m"],x["id"]))
    edits = []
    for old in entries:
        row = engine.rows[old["id"]]
        if row["status"]!="conflict" or row.get("game_clear"):
            continue
        original,minimum = row["required_m"],_required(engine.edges[row["lower"]])
        plans = [(original,reach)]
        if "reach_m" not in settings:
            plans.extend(((original,150.),(original,320.),(minimum,180.),(minimum,260.),
                          (minimum,120.),(minimum,500.)))
            if row["clearance_m"]<0.:
                plans.extend(((original,820.),(minimum,820.),(minimum,770.),(minimum,860.)))
        else:
            plans.append((minimum,reach))
        if engine.edges[row["lower"]]["network"]=="rail":
            plans = [(TRACK_SPACE_M,s) for s in ([reach] if "reach_m" in settings else [reach,120.,90.,170.,300.,60.])]
        for need,span in plans:
            try:
                updated,info = _trial(engine,row,need,span,bound)
            except ValueError:
                continue
            edits.append(info)
            engine = patch.Engine(updated,surface,kit)
            # Keep old reservations conservative. Add moved obstacles to
            # account for previous successful trials in this same run.
            extra = support._Sites(dict(edges=[engine.edges[k] for k in info["edges"]],
                                        checks=dict(supports=[])),surface)
            for cell,items in extra.obstacles.items():
                sites.obstacles[cell].extend(items)
            for moved in info["relocated"]:
                point = moved["at_m"]
                sites.reserve(point,point,support.RADIUS_M)
            engine.sites = sites
            break
    if edits:
        checks = dict(engine.data["checks"],rail_groups=ramp._groups(engine.data["edges"]))
        engine.data = dict(engine.data,checks=checks)
    attempted = set()
    for item in tuple(engine.rows.values()):
        row = engine.rows[item["id"]]
        k = row.get("lower")
        if (row["id"] not in targets or row["status"]!="conflict" or k not in engine.edges or k in attempted):
            continue
        bore = engine.edges[k]
        if (bore["network"]!="road" or bore["structure"]!="tunnel"
                or any(engine.edges[t]["samples"][i][2] is None
                       for node in (bore["a"],bore["b"]) for t,i in ramp._ports(engine)[node])):
            continue
        attempted.add(k)
        if any(z["lower"]==k and not z["b"] and z["kind"]=="water" for z in engine.rows.values()):
            continue
        need = max((z["required_m"]-z["clearance_m"] for z in engine.rows.values() if z["lower"]==k
                    and z["status"]=="conflict" and z["clearance_m"] is not None),default=0.)
        for shift in dict.fromkeys([min(bound,math.ceil((need+.08)*100)/100),min(bound,5.8),
                                    min(bound,5.5),min(bound,5.)]):
            try:
                updated,info = _lower(engine,row,shift,bound)
            except ValueError:
                continue
            edits.append(info)
            engine = patch.Engine(updated,surface,kit)
            sites = support._Sites(updated,surface)
            engine.sites = sites
            break
    result,ground = _surface(engine,targets,cut)
    return result,edits+ground

def _approach(edge, node, trims, shift):
    """Refit an open trench to both old outer chords and the lowered portal."""
    if edge["structure"]!="ground" or edge["direction"]!="forward":
        raise ValueError("Expected an unbranched one-way portal")
    start = edge["a"]==node
    p,dist = [q[:] for q in edge["samples"]],edge["s_m"]
    first = next((i for i,s in enumerate(dist) if s>trims[0]+.005),None)
    last = next((i for i in range(len(dist)-1,-1,-1) if dist[i]<dist[-1]-trims[1]-.005),None)
    if first is None or last is None or first<=0 or last>=len(p)-1 or first+2>=last:
        raise ValueError("Short transition")
    for i in range(len(p)):
        if i<=first and start or i>=last and not start:
            p[i][2] -= shift
    length = dist[last]-dist[first]
    begin,end = p[first][2],p[last][2]
    before = (begin-p[first-1][2])/(dist[first]-dist[first-1])
    after = (p[last+1][2]-end)/(dist[last+1]-dist[last])
    for i in range(first+1,last):
        t = (dist[i]-dist[first])/length
        p[i][2] = min(p[i][2],begin+(end-begin)*t*t*(3.-2.*t)
                      +length*t*(1.-t)*(before*(1.-t)-after*t))
    return dict(edge,samples=p,game_trench=True)


def _portals(engine, edge, shift):
    """Lower the bore as one object. Each end needs a private approach."""
    if not edge["eligible"] or edge["direction"]!="forward" or any(p[2] is None for p in edge["samples"]):
        raise ValueError("Expected a one-way bore")
    nodes = {edge["a"], edge["b"]}
    if len(nodes)!=2:
        raise ValueError("Portal loop")
    if any(n.get("locked") or n.get("basis")=="authored" for n in engine.data["nodes"] if n["id"] in nodes):
        raise ValueError("Protected portal")
    changed = {edge["id"]:dict(edge,samples=[[x,y,z-shift,w,f] for x,y,z,w,f in edge["samples"]])}
    js = engine.data["junctions"]
    for node in sorted(nodes):
        peers = ramp._ports(engine)[node]
        approach = [k for k,_ in peers if k!=edge["id"]]
        if len(peers)!=2 or len(approach)!=1 or approach[0] in changed:
            raise ValueError("Portal joins multiple roads")
        k = approach[0]
        if (any(p[2] is None for p in engine.edges[k]["samples"]) or
                any(z["a"]==k and z["kind"]=="water" for z in engine.rows.values())):
            raise ValueError("Missing portal evidence")
        changed[k] = _approach(engine.edges[k],node,js["trims"][k],shift)
    for k,e in changed.items():
        if e.get("locked") or "authored" in e["basis"] or "game_shift_m" in e:
            raise ValueError("Protected approach")
        e["game_shift_m"] = [p[2]-q[2] for p,q in zip(e["samples"],engine.edges[k]["samples"])]
        fit._check_edge(e)
        if (set(e["issues"]) & {"grade_limit","grade_change"} or
                set(e["issues"])-set(engine.edges[k]["issues"])):
            raise ValueError("Portal grade")
    scene = ramp._scene(engine,changed)
    def shift_patch(p):
        return dict(p,vertices_m=[[x,y,round(z-shift,3)] for x,y,z in p["vertices_m"]])
    patches = {p["id"]:shift_patch(p) for p in scene["patches"] if p["node"] in nodes}
    if len(patches)!=2 or any(len(p["ports"])!=2 for p in patches.values()):
        raise ValueError("Missing exclusive mouth")
    site = scene["scene"]
    scene.update(patches=[patches.get(p["id"],p) for p in scene["patches"]],
                 scene=dict(site,patches=[shift_patch(p) if p["id"] in patches else p for p in site["patches"]]))
    result = dict(engine.data,junctions=scene,
        edges=[changed.get(k,e) for k,e in engine.edges.items()],
        nodes=[dict(n,z=n["z"]-shift) if n["id"] in nodes else n for n in engine.data["nodes"]])
    return changed,result

def _lower(engine,row,shift,bound):
    edge = engine.edges[row["lower"]]
    changed,result = _portals(engine,edge,shift)
    if any(max(map(abs,e["game_shift_m"]))>bound+1e-6 for e in changed.values()):
        raise ValueError("Portal exceeds shift limit")
    rows,cleared = _recheck(engine,changed,row,bore=edge["id"])
    unresolved = [z for z in rows if z["lower"]==edge["id"] and z["status"] in ("conflict","unresolved")]
    if unresolved:
        raise ValueError("Insufficient portal clearance")
    posts,moved = _posts(engine,changed)
    if moved or posts!=result["checks"]["supports"]:
        raise ValueError("Portal would alter a support")
    checks = dict(result["checks"],crossings=rows,
            issues=[x for x in result["checks"]["issues"] if x.get("crossing") not in cleared])
    return dict(result,checks=checks),dict(op="lower_bore",edge=edge["id"],edges=sorted(changed),
                                         cleared=cleared,joins=2,shift_m=-shift,relocated=[])
