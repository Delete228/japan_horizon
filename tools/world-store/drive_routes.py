# SPDX-License-Identifier: GPL-3.0-only
"""Generate private driving probes for the exact directed movements in a bake."""

import math

import drive_surface as mesh


def path(run,lane):
    # The two directional halves of a single narrow street share the road.
    samples = run["samples"]
    count = run["lanes"]
    offset = (lane+.5)/count-.5
    if run.get("lane_basis")=="shared_lane":
        offset = .47
    return [(p[0]+axis[1]*p[3]*offset,p[1]-axis[0]*p[3]*offset,p[2])
            for p,axis in zip(samples,mesh.junction._tangents(samples))]


def take(points,length):
    result = [points[0]]
    for p,q in zip(points,points[1:]):
        size = math.dist(p[:2],q[:2])
        if size>=length:
            result.append(tuple(a+(b-a)*length/size for a,b in zip(p,q)))
            break
        result.append(q)
        length -= size
    return result


def arc(before,after):
    p,q = before[-1],after[0]
    # Tangent matched cubic across the common junction. This defines steering
    # targets only. All ground contact still comes from the installed triangles.
    length = math.dist(p[:2],q[:2])
    if length>30.:
        # Long diverging ramps can span hundreds of meters. Follow their
        # straight-sided strip. Limit the tangent handles to their mouths.
        reach = 5./length
        near = [tuple(a+(b-a)*t for a,b in zip(p,q)) for t in (reach,1.-reach)]
        yield from arc(before,near)
        steps = max(1,math.ceil((length-10.)/1.5))
        for i in range(steps+1):
            yield tuple(a+(b-a)*i/steps for a,b in zip(*near))
        yield from arc(near,after)
        return
    def control(x,y):
        scale = .4*length/max(.001,math.dist(x[:2],y[:2]))
        return tuple(a+(a-b)*scale for a,b in zip(x,y))
    u,v = control(p,before[-2]),control(q,after[1])
    steps = max(2,math.ceil(length/1.5))
    for i in range(1,steps):
        t = i/steps
        yield tuple((1-t)**3*a+3*t*(1-t)**2*b+3*t*t*(1-t)*c+t**3*d for a,b,c,d in zip(p,u,v,q))


def routes(data,owners,first,spawn,index):
    indices = {key:i for i,key in owners.items()}
    j = data["junctions"]
    runs = {r["start"]:r for r in j["runs"] if r["network"]=="road"}
    arrivals = {r["end"]:r for r in runs.values()}
    candidates = {}
    for patch in j["patches"]:
        for src,i,dst,k in patch["turns"]:
            a,b = arrivals[src],runs[dst]
            key = patch["node"],a["edge"],b["edge"]
            # Prefer an inner lane on through roads.
            score = abs(2*i+1-a["lanes"])+abs(2*k+1-b["lanes"])
            if key not in candidates or candidates[key][0]>score:
                candidates[key] = score,a,i,b,k
    def record(mode,refs,points):
        return dict(mode=mode,owners=refs,points=[[x,h,-y] for x,y,h in points])
    # A longer road starting exactly at the selected spawn. Continue along
    # the straightest legal exit, preserving the current direction of travel.
    current = min((r for r in runs.values() if r["edge"]==owners[first]),
                  key=lambda r:min(math.hypot(p[0]-spawn[0],p[1]+spawn[2]) for p in r["samples"]))
    position = min(range(len(current["samples"])-1),key=lambda i:
                   math.hypot((current["samples"][i][0]+current["samples"][i+1][0])/2-spawn[0],
                              (current["samples"][i][1]+current["samples"][i+1][1])/2+spawn[2]))
    points = [(spawn[0],-spawn[2],spawn[1])]+[tuple(p[:3]) for p in current["samples"][position+1:]]
    refs = [first]
    visited = set()
    while current["id"] not in visited and len(points)<280:
        visited.add(current["id"])
        options = []
        for (node,a,b),(_,before,i,after,k) in candidates.items():
            if before["id"]!=current["id"]:
                continue
            ps = after["samples"]
            u = mesh.junction._direction(points[-2],points[-1])
            v = mesh.junction._direction(ps[0],ps[1])
            options.append((math.dist(u,v),node,b,after["start"]))
        if not options:
            break
        _,node,b,key = min(options)
        current = runs[key]
        refs.extend((indices[node],indices[b]))
        more = [tuple(p[:3]) for p in current["samples"]]
        points.extend(list(arc(points,more)))
        points.extend(more)
    w,s,e,n = mesh.bounds(data)
    # Keep the full vehicle inside this bake. The transport network also
    # contains approaches from neighboring regions beyond the terrain grid.
    local = []
    for p in take(points,350.):
        if not (w+5<p[0]<e-5 and s+5<p[1]<n-5):
            if local:
                a = local[-1]
                t = min((limit-a[i])/(p[i]-a[i]) for i,limit,sign in
                        ((0,w+5,-1),(0,e-5,1),(1,s+5,-1),(1,n-5,1))
                        if sign*(p[i]-a[i])>0.)
                if t>0.:
                    local.append(tuple(u+(v-u)*t for u,v in zip(a,p)))
            break
        local.append(p)
    if len(local)<2:
        raise ValueError("No interior drive from the selected start")
    yield record("corridor",refs,local)
    for node,a,b in j["movements"]:
        _,before,i,after,k = candidates[node,a,b]
        start = take(path(before,i)[::-1],10.)[::-1]
        end = take(path(after,k),8.)
        start = [index.project(p,indices[a]) for p in start]
        end = [index.project(p,indices[b]) for p in end]
        route = [*start,*arc(start,end),*end]
        mode = "branch" if all(w+3<x<e-3 and s+3<y<n-3 for x,y,z in route) else "boundary"
        yield record(mode,[indices[a],indices[node],indices[b]],route)
