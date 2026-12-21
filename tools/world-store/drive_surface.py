# SPDX-License-Identifier: GPL-3.0-only
"""Compile one pavement per level in the network's east, north, up frame (meters)."""

from collections import defaultdict
import math

import network_junction as junction


def bounds(data, margin=0.):
    west,south,east,north = zip(*data["boxes"])
    return min(west)-margin,min(south)-margin,max(east)+margin,max(north)+margin


def inside(rect,p):
    return rect[0]<=p[0]<=rect[2] and rect[1]<=p[1]<=rect[3]


def kind(edge):
    if edge["structure"]=="bridge":
        return 1
    if edge["structure"]=="tunnel":
        return 2
    return 3 if edge["material"] in ("gravel","dirt","earth","sand","unpaved","grass") else 0


def sections(run):
    """Use the Studio port heading and millimeter lattice on every strip."""
    points = run["samples"]
    for p,axis in zip(points,junction._tangents(points),strict=True):
        yield (tuple(junction._offset(p,axis,-p[3]/2)),tuple(junction._offset(p,axis,p[3]/2)))


def initial(data):
    """Use each solved approach and each junction once, irrespective of turn count."""
    j = data["junctions"]
    edges = {e["id"]:e for e in data["edges"]}
    owners = dict(enumerate(sorted(set(edges)|{n["id"] for n in data["nodes"]}),1))
    ids = {key:i for i,key in owners.items()}
    clip = bounds(data,40.)
    required = {pid for patch in j["patches"] if any(inside(clip,p) for p in patch["vertices_m"])
                for pid in patch["ports"]}
    portals = {}
    roads,spans = [],[]
    for run in j["runs"]:
        edge = edges[run["edge"]]
        if run["network"]!="road" or not edge["eligible"]:
            continue
        k = kind(edge)
        owner = ids[edge["id"]]
        portals[run["start"]] = portals[run["end"]] = k
        cross = list(sections(run))
        for (a,b),(c,d),p,q in zip(cross,cross[1:],run["samples"],run["samples"][1:]):
            linked = ((p is run["samples"][0] and run["start"] in required) or
                      (q is run["samples"][-1] and run["end"] in required))
            if not (linked or inside(clip,p) or inside(clip,q)):
                continue
            roads.extend(((owner,k,a,b,d),(owner,k,a,d,c)))
            spans.append((owner,k,tuple(p),tuple(q)))
    for patch in j["patches"]:
        kinds = {portals[s] for s in patch["ports"] if s in portals}
        points = [tuple(p) for p in patch["vertices_m"]]
        if kinds and any(inside(clip,p) for p in points):
            k = 1 if 1 in kinds else (next(iter(kinds)) if len(kinds)==1 else 0)
            owner = ids[patch["node"]]
            roads.extend((owner,k,points[a],points[b],points[c]) for a,b,c in patch["triangles"])
    return roads,owners,spans

def plane(a,b,c):
    area = junction._area(a,b,c)
    u,v = b[2]-a[2],c[2]-a[2]
    return ((u*(c[1]-a[1])-v*(b[1]-a[1]))/area,
            (v*(b[0]-a[0])-u*(c[0]-a[0]))/area)


def cells(t,size=8):
    a,b,c = t
    for x in range(math.floor(min(a[0],b[0],c[0])/size),math.floor(max(a[0],b[0],c[0])/size)+1):
        for y in range(math.floor(min(a[1],b[1],c[1])/size),math.floor(max(a[1],b[1],c[1])/size)+1):
            yield x,y


def intersects(u,v):
    # Both faces are counterclockwise. Common borders have zero overlap.
    for (a,b,c),other in ((u,v),(v,u)):
        for p,q in ((a,b),(b,c),(c,a)):
            dx,dy = q[0]-p[0],q[1]-p[1]
            r,s,t = other
            if (dx*(r[1]-p[1])-dy*(r[0]-p[0])<=1e-8 and
                dx*(s[1]-p[1])-dy*(s[0]-p[0])<=1e-8 and
                dx*(t[1]-p[1])-dy*(t[0]-p[0])<=1e-8):
                return False
    return True


def overlaps(roads):
    index = defaultdict(list)
    boxes = []
    for i,(_,_,a,b,c) in enumerate(roads):
        west,south = min(a[0],b[0],c[0]),min(a[1],b[1],c[1])
        east,north = max(a[0],b[0],c[0]),max(a[1],b[1],c[1])
        t = (a,b,c)
        candidates = set()
        for key in cells(t):
            candidates.update(index[key])
            index[key].append(i)
        for j in sorted(candidates):
            w,s,e,n = boxes[j]
            if w<east and e>west and s<north and n>south and intersects(t,roads[j][2:]):
                yield j,i
        boxes.append((west,south,east,north))

def split(poly,a,b):
    """Cut a convex face at the oriented line a-b, carrying its own elevation."""
    left,right = [],[]
    p = poly[-1]
    h = junction._area(a,b,p)
    for q in poly:
        k = junction._area(a,b,q)
        if min(h,k)<-1e-9 and max(h,k)>1e-9:
            v = tuple(x+(y-x)*h/(h-k) for x,y in zip(p,q))
            left.append(v)
            right.append(v)
        if k>=-1e-9:
            left.append(q)
        if k<=1e-9:
            right.append(q)
        p,h = q,k
    return left,right


def subtract(poly,mask):
    outside = []
    a,b,c = mask
    for p,q in ((a,b),(b,c),(c,a)):
        poly,cut = split(poly,p,q)
        if len(cut)>=3:
            outside.append(cut)
        if len(poly)<3:
            break
    return outside,poly


def height(triangle,p):
    a = triangle[0]
    dx,dy = plane(*triangle)
    return a[2]+(p[0]-a[0])*dx+(p[1]-a[1])*dy


def single_cover(roads,roles=None,locked=frozenset()):
    """Cut overlapping approaches once. Independent stacked decks retain both surfaces."""
    masks = defaultdict(list)
    # Some solved ramp patches fold back over their own carrier. Only
    # coalesce larger discrepancies where the street or ramp is continuous.
    weld = set()
    overlap_count = 0
    wide = 0
    for i,j in overlaps(roads):
        u,v = roads[i][2:],roads[j][2:]
        _,inside = subtract(v,u)
        if len(inside)<3:
            continue
        gap = max(abs(p[2]-height(u,p)) for p in inside)
        same = False
        if roles and gap<2.8:
            left = roles.get(roads[i][0],())
            right = roles.get(roads[j][0],())
            same = any(level==other and (ports & ends or name and name==peer)
                       for level,ports,name in left for other,ends,peer in right)
        if gap<=.8 or same:
            if locked and roads[i][0] in locked and roads[j][0] in locked and gap>.001:
                raise ValueError("Conflicting locked pavement heights")
            if same and gap>.8:
                weld.update((roads[i][0],roads[j][0]))
            masks[j].append(i)
            overlap_count += 1
        elif gap<3.:
            wide += 1
    # Split the opposite side too at the new vertices. This avoids interpolating
    # two different heights along the same border of a T junction.
    faces = {}
    candidates = defaultdict(dict)
    for j,prior in masks.items():
        parts = [roads[j][2:]]
        for i in prior:
            mask = roads[i][2:]
            new = []
            for poly in parts:
                cut,inside = subtract(poly,mask)
                new.extend(cut if len(inside)>=3 else [poly])
            parts = new
        faces[j] = parts
        for poly in parts:
            for x,y,z in poly:
                candidates[math.floor(x/8),math.floor(y/8)][round(x,6),round(y,6)] = z
    heights = defaultdict(list)
    result = []
    for i,(owner,k,a,b,c) in enumerate(roads):
        join_limit = 2.8 if owner in weld else .8
        near = [rows for cell in cells((a,b,c)) if (rows:=candidates.get(cell))]
        if not near and i not in faces:
            result.append((owner,k,a,b,c))
            continue
        for poly in faces.get(i,[(a,b,c)]):
            ring = []
            for p,q in zip(poly,poly[1:]+poly[:1]):
                dx,dy = q[0]-p[0],q[1]-p[1]
                norm = dx*dx+dy*dy
                if norm<1e-14:
                    continue
                ring.append(p)
                inserts = []
                for group in near:
                    for (x,y),z in group.items():
                        t = ((x-p[0])*dx+(y-p[1])*dy)/norm
                        if not 0.<t<1. or min(t,1.-t)**2*norm<1e-10:
                            continue
                        level = p[2]+t*(q[2]-p[2])
                        if abs(z-level)<=join_limit and (x-p[0]-dx*t)**2+(y-p[1]-dy*t)**2<1e-11:
                            inserts.append((t,(x,y,level)))
                ring.extend(p for _,p in sorted(inserts))
            if len(ring)<3:
                continue
            # Average contact heights for coincident vertices before slope fitting.
            for p in ring:
                heights[round(p[0],5),round(p[1],5)].append((p[2],owner))
            if len(ring)==3:
                result.append((owner,k,*ring))
            else:
                center = tuple(sum(row)/len(ring) for row in zip(*ring))
                result.extend((owner,k,center,p,q) for p,q in zip(ring,ring[1:]+ring[:1]))
    def snap(p,owner):
        x,y = round(p[0],5),round(p[1],5)
        if (zs:=heights.get((x,y))):
            if owner in locked:
                return p
            levels = []
            for z,key in zs:
                if abs(z-p[2])<=(2.8 if owner in weld and key in weld else .8):
                    if key in locked:
                        return x,y,z
                    levels.append(z)
            if levels:
                return x,y,sum(levels)/len(levels)
        return p
    joined = []
    for owner,k,a,b,c in result:
        points = tuple(snap(p,owner) for p in (a,b,c))
        if junction._area(*points)>1e-7:
            joined.append((owner,k,*points))
    return joined,dict(planar_overlaps=overlap_count,low_pairs=wide)

def fixed(data,owners):
    protected = {e["id"] for e in data["edges"] if e.get("locked")
                 or set(e.get("basis",())) & {"authored","locked"}}
    protected.update(n["id"] for n in data["nodes"] if n.get("locked") or n.get("basis")=="authored")
    return {i for i,key in owners.items() if key in protected}


def lower_spikes(roads,locked,roles=None):
    """A lower road can borrow the overpass elevation for several samples.

    Propagate the maximum reachable height from both sides of the spike,
    never between layers. Touch only discontinuities, before clipping.
    """
    import heapq
    limits,incident = {},defaultdict(list)
    pins = defaultdict(list)
    # Group coincident samples only if the carriers share a real node.
    # A bad reading on a street may exactly match an unrelated bridge.
    def linked(left,right):
        if left==right:
            return True
        if roles is None:
            return left[1]==right[1]
        return any(nodes & ends for _,nodes,_ in roles[left[0]]
                   for _,ends,_ in roles[right[0]])
    for i,(owner,k,a,b,c) in enumerate(roads):
        if owner in locked:
            for p in (a,b,c):
                pins[p].append((owner,k))
        for p,q in ((a,b),(b,c),(c,a)):
            incident[p].append(i)
            if abs(p[2]-q[2])>.16*math.dist(p[:2],q[:2])+.03:
                p,q = sorted((p,q),key=lambda x:x[2])
                limits[p,(owner,k)] = p[2]
    heap = [(z,p,carrier) for (p,carrier),z in limits.items()]
    heapq.heapify(heap)
    while heap:
        z,p,carrier = heapq.heappop(heap)
        if z>limits[p,carrier]:
            continue
        for i in incident[p]:
            next_carrier = roads[i][:2]
            if not linked(carrier,next_carrier):
                continue
            for q in roads[i][2:]:
                bound = z+.135*math.dist(p[:2],q[:2])
                if (bound<limits.get((q,next_carrier),q[2])-1e-8
                        and not any(linked(next_carrier,pin) for pin in pins.get(q,()))):
                    limits[q,next_carrier] = bound
                    heapq.heappush(heap,(bound,q,next_carrier))
    return [(o,k,*((p[0],p[1],limits.get((p,(o,k)),p[2])) for p in points)) for o,k,*points in roads]


def shared_samples(roads,locked):
    """Reuse one variable for intersections computed from opposite sides.

    The same junction cut can round to adjacent hundredths of a millimeter.
    Independent slope constraints can amplify that difference into a step.
    Match in XYZ before fitting and preserve authored samples exactly.
    """
    points = {}
    def key(p):
        return tuple(round(c*10000) for c in p)
    if locked:
        for owner,_,*tri in roads:
            if owner in locked:
                for p in tri:
                    points[key(p)] = p
    def canonical(p):
        return points.setdefault(key(p),p)
    result = []
    for face in roads:
        owner,k,a,b,c = face
        if owner not in locked:
            a,b,c = canonical(a),canonical(b),canonical(c)
        if junction._area(a,b,c)>1e-7:
            result.append((owner,k,a,b,c))
    return result


def fit(roads,data,owners):
    """Project steep junction faces onto bounded along-edge and transverse grades.

    The variables are shared 3D vertices. Correcting a seam also rechecks all
    adjoining facets. Pinned artwork keeps its original geometry.
    """
    pins = fixed(data,owners)
    original_count = len(roads)
    roads = shared_samples(roads,pins)
    fixed_points = {p for owner,k,*tri in roads if owner in pins for p in tri}
    incident = defaultdict(list)
    pending = []
    for i,(_,_,a,b,c) in enumerate(roads):
        for p in (a,b,c):
            incident[p].append(i)
        if math.hypot(*plane(a,b,c))>.135:
            pending.append(i)
    levels = {}
    constraints = {}
    def limits(i):
        tri = roads[i][2:]
        a,b,c = max(((tri[n-2],tri[n-1],tri[n]) for n in range(3)),
                    key=lambda t:math.dist(t[0][:2],t[1][:2]))
        dx,dy = b[0]-a[0],b[1]-a[1]
        length = math.hypot(dx,dy)
        f = ((c[0]-a[0])*dx+(c[1]-a[1])*dy)/(length*length)
        yield ((a,-1.),(b,1.)),length*.119
        yield ((c,1.),(a,f-1.),(b,-f)),junction._area(a,b,c)*.091/length
    for _ in range(300):
        todo = set()
        for i in pending:
            if i not in constraints:
                constraints[i] = list(limits(i))
            for terms,cap in constraints[i]:
                value = sum(u*levels.get(p,p[2]) for p,u in terms)
                if abs(value)<=cap+.00002:
                    continue
                norm = sum(u*u for p,u in terms if p not in fixed_points)
                if norm<1e-12:
                    continue
                excess = (value-math.copysign(cap,value))/norm
                for p,u in terms:
                    if p not in fixed_points and abs(u*excess)>1e-10:
                        levels[p] = levels.get(p,p[2])-u*excess
                        todo.update(incident[p])
        if not todo:
            break
        pending = sorted(todo)
    # Cast once, before the final area and slope audit. Both runtimes use f32.
    import struct
    point = struct.Struct("<3f")
    final,cast = [],{}
    for owner,k,*tri in roads:
        out = []
        for p in tri:
            if p not in cast:
                cast[p] = point.unpack(point.pack(p[0],p[1],levels.get(p,p[2])))
            out.append(cast[p])
        if junction._area(*out)>1e-7:
            final.append((owner,k,*out))
    return final,dict(relaxed_vertices=len(levels),collapsed=original_count-len(final),
                      steep_faces=sum(math.hypot(*plane(*r[2:]))>.18 for r in final))


def build(data):
    roads,owners,spans = initial(data)
    locked = fixed(data,owners)
    roles = defaultdict(list)
    ids = {k:i for i,k in owners.items()}
    for edge in data["edges"]:
        if edge["eligible"]:
            role = (edge["layer"],{edge["a"],edge["b"]},edge["attrs"].get("name"))
            for k in (edge["a"],edge["b"],edge["id"]):
                roles[ids[k]].append(role)
    lowered = lower_spikes(roads,locked,roles)
    roads,stats = single_cover(lowered,roles,locked)
    roads,extra = fit(roads,data,owners)
    return roads,owners,spans,{**stats,**extra}

class Index:
    """Transfer seam corrections to probe heights without moving steering targets."""

    def __init__(self,roads):
        self.bins = defaultdict(list)
        self.faces = roads
        for i,(_,_,*tri) in enumerate(roads):
            for key in cells(tri):
                self.bins[key].append(i)

    def project(self,p,owner):
        key = math.floor(p[0]/8),math.floor(p[1]/8)
        for i in self.bins.get(key,()):
            o,_,a,b,c = self.faces[i]
            if o==owner and min(junction._area(a,b,p),junction._area(b,c,p),junction._area(c,a,p))>=-1e-7:
                return p[0],p[1],height((a,b,c),p)
        return p
