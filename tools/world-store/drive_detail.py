# SPDX-License-Identifier: GPL-3.0-only
"""Fit roadside details and static structures to the final driving triangles.

Coordinates are east, north, up in meters until the map writer converts them.
All new triangles are visual. Only screened support boxes join the colliders.
"""

from collections import Counter, defaultdict
from math import atan2, floor, hypot

from game_impact import OPENING_M
import network_cross as cross
import network_support as support


# Material codes in the JHMAP003 mesh table.
BALLAST, STEEL = 4, 5
CONCRETE, SOFFIT, CURB, WALK, WHITE, AMBER, BARRIER = range(7, 14)
BANK, WALL, LINING, PORTAL, MEDIAN, WEB = range(14, 20)
CELL = 8.
PAINT_M = .012


def _up(p, dz):
    return p[0], p[1], p[2]+dz


def _xy(p, dx, dy, dz=0.):
    return p[0]+dx, p[1]+dy, p[2]+dz


def _length(a, b):
    return hypot(a[0]-b[0], a[1]-b[1])


def _axis(a, b):
    size = _length(a,b)
    return ((b[0]-a[0])/size, (b[1]-a[1])/size) if size else (0.,0.)


def _normal(a, b, c):
    """Unit outward normal of a boundary edge, independent of winding."""
    u,v = _axis(a,b)
    if u*(c[1]-a[1]) > v*(c[0]-a[0]):
        return v,-u
    return -v,u


def _quad(out, owner, kind, a, b, c, d):
    out.append((owner,kind,a,b,c))
    out.append((owner,kind,a,c,d))


def _area(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def _axes(poly):
    for a,b in zip(poly,poly[1:]+poly[:1]):
        yield b[1]-a[1], a[0]-b[0]


def _overlap(a, b):
    # Adjacent surfaces may touch. A complete separation axis must work for
    # every point of both convex footprints, including narrow crossing arms.
    for ring in (a,b):
        for u,v in _axes(ring):
            x = [p[0]*u + p[1]*v for p in a]
            y = [p[0]*u + p[1]*v for p in b]
            pad = .0002*hypot(u,v)
            if max(x) <= min(y)+pad or max(y) <= min(x)+pad:
                return False
    return True


def _cells(left, south, right, north):
    for i in range(floor(left/CELL),floor(right/CELL)+1):
        for j in range(floor(south/CELL),floor(north/CELL)+1):
            yield i,j


class _Envelope:
    """Use the complete final surface, including patches absent from raw centerlines."""

    def __init__(self, roads):
        self.index = defaultdict(list)
        for owner,kind,p,q,r in roads:
            a,b,c,d = min(p[0],q[0],r[0]),min(p[1],q[1],r[1]),max(p[0],q[0],r[0]),max(p[1],q[1],r[1])
            entry = (a,b,c,d,min(p[2],q[2],r[2]),max(p[2],q[2],r[2]),owner,(p,q,r))
            for cell in _cells(a,b,c,d):
                self.index[cell].append(entry)

    def contacts(self, poly, low, high, skip=None):
        """A conservative vehicle envelope over all overlapping triangle interiors."""
        left,right = min(p[0] for p in poly),max(p[0] for p in poly)
        south,north = min(p[1] for p in poly),max(p[1] for p in poly)
        seen = set()
        for cell in _cells(left,south,right,north):
            for item in self.index.get(cell,()):
                a,b,c,d,floor_z,road_z,owner,tri = item
                if (c<=left or a>=right or d<=south or b>=north or owner==skip
                        or road_z+OPENING_M<=low or floor_z>=high or id(item) in seen):
                    continue
                seen.add(id(item))
                if _overlap(tri,poly):
                    yield road_z

    def blocked(self, poly, low, high, skip=None):
        return next(self.contacts(poly,low,high,skip),None) is not None


def _inside(box, point):
    return box[0]<=point[0]<=box[2] and box[1]<=point[1]<=box[3]


def _box(data):
    if not data.get("boxes"):
        return -3940.,-3940.,3940.,3940.
    west,south,east,north = zip(*data["boxes"])
    return min(west)-40.,min(south)-40.,max(east)+40.,max(north)+40.


def _columns(data, surface, envelope, box, stats):
    """A visible column and its collision share one box. Reject both on conflict."""
    blocks = []
    for post in data.get("checks",{}).get("supports",()):
        x,y = post["x"],post["y"]
        if not _inside(box,(x,y)):
            continue
        half = post["width_m"]/2
        top = post["top_m"]
        base = surface(x,y)
        foot = base.get("ground_m")
        if foot is None:
            foot = post["foot_m"]
        foot -= .18
        poly = ((x-half,y-half),(x+half,y-half),(x+half,y+half),(x-half,y+half))
        if (base.get("water") or top-foot<.1 or envelope.blocked(poly,foot,top)):
            stats["rejected_supports"] += 1
            continue
        if "cap_m" in post:
            a,b = post["cap_m"]
            u,v = _axis(a,b)
            width,depth = support.CAP_HALF_M,support.CAP_DEPTH_M
            beam = [(p[0]+i*width*v,p[1]-i*width*u) for p,i in ((a,-1),(b,-1),(b,1),(a,1))]
            if _length(a,b)<.1 or envelope.blocked(beam,top,top+depth):
                stats["rejected_supports"] += 1
                continue
            blocks.append(((a[0]+b[0])/2,(a[1]+b[1])/2,top+depth/2,
                           width,_length(a,b)/2,depth/2,atan2(u,v),0x98938b,1))
            stats["caps"] += 1
        blocks.append((x,y,(top+foot)/2,half,half,(top-foot)/2,0.,0xb0aaa4,1))
        stats["supports"] += 1
    return blocks


def _rail_ends(edges):
    """Pair adjacent track ends before clipping to avoid seams at survey boundaries."""
    ports = defaultdict(list)
    for e in edges:
        for i,side in ((0,"a"),(-1,"b")):
            a,b = e["samples"][i],e["samples"][1 if i==0 else -2]
            ports[e[side]].append(((e["id"],i),_axis(a,b)))
    ends = {}
    for pair in ports.values():
        if len(pair)!=2:
            continue
        (a,(u,v)),(b,(x,y)) = pair
        k = hypot(u-x,v-y)
        if k>1.8:
            for (key,i),sign in ((a,1),(b,-1)):
                s = sign if i==0 else -sign
                ends[key,i] = s*(u-x)/k,s*(v-y)/k
    return ends


def _terminal(point, next_point, depth, owner, surface, envelope, rails, blocks, detail, stats):
    """Finish a documented dead-end siding without connecting it to another line."""
    x,y,z,w,fall = point
    u,v = _axis(point,next_point)
    half = w/2
    a,b = _xy(point,-v*half,u*half,-fall*half),_xy(point,v*half,-u*half,fall*half)
    # Close the exposed slab, then set the end stop behind its face.
    _quad(detail,owner,CONCRETE,_up(a,-depth),_up(b,-depth),b,a)
    behind = _xy(a,u*.45,v*.45)
    other = _xy(b,u*.45,v*.45)
    if not envelope.blocked((a,b,other,behind),z-.3,z+.78):
        base = a,b,other,behind
        top = [_up(p,.7) for p in base]
        _quad(detail,owner,PORTAL,*top)
        for i,p in enumerate(base):
            _quad(detail,owner,WALL,base[i-1],p,top[i],top[i-1])
        _quad(detail,owner,AMBER,_xy(a,-u*.01,-v*.01,.38),_xy(b,-u*.01,-v*.01,.38),
              _xy(b,-u*.01,-v*.01,.55),_xy(a,-u*.01,-v*.01,.55))
        stats["buffer_stops"] += 1

    # Use a short abutment close to the terminal. Reject an occupied
    # foundation or an opening below it and retain the unsupported end count.
    length = .7
    # A single narrow pier can fit beside a lower parallel line when a
    # full-width end wall would intersect its bed.
    for inset,width in ((1.1,half*.88),(2.3,half*.88),(1.1,.65),(2.3,.65)):
        if inset+length>_length(point,next_point):
            continue
        cx,cy = x+inset*u,y+inset*v
        footprint = [(cx+t*v+s*u,cy-t*u+s*v) for t,s in
                     ((-width,-length),(width,-length),(width,length),(-width,length))]
        samples = [surface(*p) for p in [*footprint,(cx,cy)]]
        if any(s.get("water") or s.get("ground_m") is None for s in samples):
            continue
        footing = min(s["ground_m"] for s in samples)-.3
        cap = z+inset*(next_point[2]-z)/_length(point,next_point)-depth+.035
        if (cap-footing<.5 or envelope.blocked(footprint,footing,cap)
                or rails.blocked(footprint,footing,cap,owner)):
            continue
        if any(_length((cx,cy),block)<hypot(width,length)+hypot(block[3],block[4]) for block in blocks):
            continue
        blocks.append((cx,cy,(cap+footing)/2,width,length,(cap-footing)/2,atan2(u,v),0x99918d,1))
        stats["terminal_abutments"] += 1
        break
    else:
        stats["unsupported_terminals"] += 1


def _rails(data, owners, box, envelope, surface, blocks, detail, stats):
    tracks = [e for e in data["edges"] if e["network"]=="rail"
              and e["structure"]!="tunnel" and len(e["samples"])>=2]
    ends = _rail_ends(tracks)
    degree = Counter(e[side] for e in data["edges"] if e["network"]=="rail" for side in ("a","b"))
    terminals = []
    for e in tracks:
        points = e["samples"]
        owner = owners[e["id"]]
        axes = [_axis(p,q) for p,q in zip(points,points[1:])]
        normals = []
        for i in range(len(points)):
            u,v = axes[max(i-1,0)]
            x,y = axes[min(i,len(axes)-1)]
            k = hypot(u+x,v+y)
            axis = ((u+x)/k,(v+y)/k) if k>.01 else (u,v)
            if i in (0,len(points)-1):
                axis = ends.get((e["id"],0 if i==0 else -1),axis)
            normals.append((axis[1],-axis[0]))

        def offset(i, distance, dz):
            x,y,z,_,slope = points[i]
            u,v = normals[i]
            return x+distance*u,y+distance*v,z+distance*slope+dz

        gauge = str(e["attrs"].get("gauge","1067"))
        gauge = int(gauge)/1000 if gauge.isdecimal() and 600<=int(gauge)<=2000 else 1.067
        bed = e.get("bed_m",cross.BED_M)
        bridge = e["structure"]=="bridge"
        depth = cross._depth(e)
        segments = {}
        for i,(p,q) in enumerate(zip(points,points[1:])):
            if not (_inside(box,p) or _inside(box,q)):
                continue
            if p[2] is None or q[2] is None or not .001<_length(p,q)<240.:
                stats["missing_track_sections"] += 1
                continue
            corners = [offset(j,s*points[j][3]/2,0.) for j,s in ((i,-1),(i,1),(i+1,1),(i+1,-1))]
            bottom = min(p[2] for p in corners)
            high = max(p[2] for p in corners)
            # Preserve the head height. A thin visual soffit can recover
            # headroom when the measured train slab is unnecessarily deep.
            floor_z = max(envelope.contacts(corners,bottom-depth-.015,high+.01),default=None)
            dz = depth
            if floor_z is not None:
                if not bridge and abs(bottom-floor_z)<.3:
                    dz = 0.  # Flush rail crossing, no ballast through the street.
                else:
                    dz = min(depth,bottom-floor_z-OPENING_M-.015)
                    if dz < .06:
                        stats["omitted_track_obstructions"] += 1
                        continue
                    if dz<depth:
                        stats["thin_rail_sections"] += 1
            segments[i] = dz
        # Open survey boundaries are not terminals. Require an explicit
        # siding or yard tag and a single rail incident at the source node.
        if bridge and e["attrs"].get("service") in ("yard","siding","spur"):
            for side,k,t,idx in (("a",0,1,0),("b",-1,-2,len(points)-2)):
                if degree[e[side]]==1 and idx in segments and _inside(box,points[k]):
                    terminals.append((points[k],points[t],segments[idx],owner))
        for i,dz in segments.items():
            j = i+1
            if dz:
                # Share the thinner underside with each neighbor at a transition.
                left = min(dz,segments.get(i-1,dz))
                right = min(dz,segments.get(j,dz))
                da,db = min(bed,left*.6),min(bed,right*.6)
                sides = [(i,-1,da,left),(i,1,da,left),(j,1,db,right),(j,-1,db,right)]
                crown = [offset(k,s*points[k][3]/2,-d) for k,s,d,_ in sides]
                _quad(detail,owner,BALLAST,*crown)
                if bridge:
                    underside = [offset(k,s*points[k][3]/2,-h) for k,s,_,h in sides]
                    _quad(detail,owner,SOFFIT,*reversed(underside))
                    for a,b in ((0,3),(2,1)):
                        _quad(detail,owner,CONCRETE,crown[a],crown[b],underside[b],underside[a])
            else:
                da,db = 0.,0.
            for sign in (-1,1):
                toe = gauge/2*sign
                lip = toe+.108*sign
                height = 0. if dz else PAINT_M
                _quad(detail,owner,STEEL,offset(i,toe,height),offset(i,lip,height),
                      offset(j,lip,height),offset(j,toe,height))
                if da+db>.01:
                    _quad(detail,owner,WEB,offset(i,lip,0.),offset(i,lip,-da),
                          offset(j,lip,-db),offset(j,lip,0.))
            stats["rail_sections"] += 1
    if terminals:
        occupied = _Envelope(t for t in detail if t[1]==BALLAST)
        for args in terminals:
            _terminal(*args,surface,envelope,occupied,blocks,detail,stats)

def _limit(poly, axis, at, sign):
    """Clip a stripe in road coordinates while interpolating exact triangle heights."""
    if not poly:
        return []
    result = []
    a = poly[-1]
    da = (a[axis]-at)*sign
    for b in poly:
        db = (b[axis]-at)*sign
        if da*db<0.:
            f = da/(da-db)
            result.append(tuple(a[k]+f*(b[k]-a[k]) for k in range(5)))
        if db>=0.:
            result.append(b)
        da,a = db,b
    return result


def _paint(out, owner, kind, poly):
    for i in range(1,len(poly)-1):
        a,b,c = poly[0],poly[i],poly[i+1]
        if abs(_area(a,b,c))>1e-6:
            out.append((owner,kind,_up(a,PAINT_M),_up(b,PAINT_M),_up(c,PAINT_M)))


def _markings(out, owner, edge, poly):
    """White broken dividers, a solid two-way separator and selected shoulders.

    Each vertex in poly carries east, north, height, road station and a
    normalized side coordinate. Vary stripe offsets with the current width.
    """
    attrs = edge["attrs"]
    lanes = edge["lanes"]
    width = edge["width_m"]
    if lanes<2 or width<4.7 or attrs.get("lane_markings")=="no":
        return
    s0 = min(p[3] for p in poly)
    s1 = max(p[3] for p in poly)
    t0 = min(p[4] for p in poly)
    t1 = max(p[4] for p in poly)
    two_way = edge["direction"]=="both"
    split = edge.get("lanes_forward") or lanes//2
    border = attrs.get("highway","").split("_")[0] in ("motorway","trunk")
    half = .061/width
    for lane in range(0 if border else 1,lanes+int(border)):
        center = lane/lanes-.5
        if lane in (0,lanes):
            center *= 1.-.49/width
        if center+half<=t0 or center-half>=t1:
            continue
        stripe = _limit(_limit(poly,4,center-half,1),4,center+half,-1)
        if lane in (0,lanes):
            _paint(out,owner,WHITE,stripe)
        elif two_way and lane==split:
            _paint(out,owner,AMBER,stripe)
        else:
            # Dashes continue across section cuts in either travel direction.
            for j in range(floor(s0/8.),floor(s1/8.)+1):
                _paint(out,owner,WHITE,_limit(_limit(stripe,3,j*8.,1),3,j*8.+4.,-1))


class _Frame:
    """Keep side and station coordinates continuous across triangle boundaries."""

    def __init__(self, edge):
        self.axes = []
        self.cache = {}
        samples = edge["samples"]
        for a,b,s in zip(samples,samples[1:],edge["s_m"]):
            dx,dy = b[0]-a[0],b[1]-a[1]
            length = hypot(dx,dy)
            if length>.0001:
                self.axes.append((a[0],a[1],dx/length,dy/length,s,length,a[3],b[3]-a[3]))

    def locate(self,p):
        key = p[:2]
        if key not in self.cache:
            best = float("inf")
            for x,y,u,v,s,length,w,dw in self.axes:
                dx,dy = p[0]-x,p[1]-y
                along = min(length,max(0.,dx*u+dy*v))
                distance = (dx-u*along)**2+(dy-v*along)**2
                if distance<best:
                    best = distance
                    self.cache[key] = s+along,(dx*v-dy*u)/max(.1,w+dw*along/length),v,-u
        return self.cache[key]

    def point(self,p):
        s,t,_,_ = self.locate(p)
        return p[0],p[1],p[2],s,t


def _sides(roads):
    """Cancel twin half-edges over the entire area, including cuts between owners."""
    boundary = {}
    headers = []
    for owner,kind,a,b,c in roads:
        for p,q,r in ((a,b,c),(b,c,a),(c,a,b)):
            key = (p,q) if p<q else (q,p)
            pair = boundary.pop(key,None)
            if pair is None:
                boundary[key] = owner,kind,p,q,r
            elif (pair[1]==2)!=(kind==2):
                headers.append((owner if kind==2 else pair[0],p,q))
    return boundary.values(),headers


def _shells(roads, edges, envelope, detail, stats):
    """Use the driving faces once, then build only the lower or upper shell."""
    for owner,kind,a,b,c in roads:
        if kind not in (1,2):
            continue
        edge = edges.get(owner)
        z0,z1 = min(a[2],b[2],c[2]),max(a[2],b[2],c[2])
        if kind==1:
            depth = cross._depth(edge) if edge else cross.ROAD_DEPTH_M
            if envelope.blocked((a,b,c),z0-depth,z1,owner):
                stats["omitted_bridge_faces"] += 1
                continue
            detail.append((owner,SOFFIT,_up(c,-depth),_up(b,-depth),_up(a,-depth)))
        else:
            if envelope.blocked((a,b,c),z0+OPENING_M,z1+OPENING_M+.02,owner):
                stats["omitted_tunnel_faces"] += 1
                continue
            detail.append((owner,LINING,_up(c,OPENING_M),_up(b,OPENING_M),_up(a,OPENING_M)))


def _walk(edge, side):
    attrs = edge["attrs"]
    tag = attrs.get("sidewalk:"+side,attrs.get("sidewalk"))
    if tag is not None:
        return tag in ("yes","both","separate",side)
    return attrs.get("highway") in ("primary","secondary","tertiary","trunk")


def _miter(normals, owner, p, u, v):
    x,y = normals[owner,p]
    scale = x*u+y*v
    return (x/scale,y/scale) if scale>1.2 else (u,v)


def _medians(rims, edges):
    """Require two separate, opposing one-way carriageways before adding an island.

    In left-hand traffic their right edges face one another. Never repurpose
    a painted separator as a raised median. Return only the first owner.
    """
    grid = defaultdict(list)
    eligible = []
    for owner,kind,p,q,u,v,side in rims:
        if kind!=0:
            continue
        edge = edges[owner]
        if (edge["attrs"].get("highway") not in ("motorway","trunk","primary","secondary")
                or edge["direction"]!=("forward" if side=="right" else "reverse")):
            continue
        key = owner,p,q
        eligible.append((key,u,v))
        for cell in _cells(min(p[0],q[0]),min(p[1],q[1]),max(p[0],q[0]),max(p[1],q[1])):
            grid[cell].append((owner,p,q,u,v))
    widths = {}
    for (owner,p,q),u,v in eligible:
        x,y,z = ((a+b)/2 for a,b in zip(p,q))
        for cell in _cells(x-2.,y-2.,x+2.,y+2.):
            for other,a,b,n,m in grid.get(cell,()):
                if other<=owner or u*n+v*m>-.985:
                    continue
                along = ((x-a[0])*(b[0]-a[0])+(y-a[1])*(b[1]-a[1]))/_length(a,b)**2
                if not (0.<=along<=1. and abs(a[2]+along*(b[2]-a[2])-z)<.20):
                    continue
                gap = (x-a[0])*n+(y-a[1])*m
                if .48<gap<1.9:
                    widths[owner,p,q] = min(gap-.08,1.35)
    return widths


def _boundaries(roads, edges, frames, detail, envelope, surface, stats):
    boundary,headers = _sides(roads)
    normals = defaultdict(lambda:(0.,0.))
    rims = []
    for owner,kind,p,q,r in boundary:
        u,v = _normal(p,q,r)
        if _length(p,q)<.01:
            continue
        edge = edges.get(owner)
        if edge:
            # Reject end cuts, including clipped district edges and open
            # driveways. A curb may follow only the side of a carrier.
            mid = ((p[0]+q[0])/2,(p[1]+q[1])/2)
            _,offset,x,y = frames[owner].locate(mid)
            if abs(u*x+v*y)<.72 or (offset<0.) != (u*x+v*y<0.) or abs(offset)<.35:
                if kind==2 and abs(u*x+v*y)<.35:
                    headers.append((owner,p,q))
                continue
            side = "left" if offset<0 else "right"
        elif kind not in (1,2):
            continue
        else:
            side = None
        for point in (p,q):
            a,b = normals[owner,point]
            normals[owner,point] = a+u,b+v
        rims.append((owner,kind,p,q,u,v,side))

    for owner,p,q in headers:
        if _length(p,q)<.1:
            continue
        a,b = _axis(p,q)
        footprint = (p,q,_xy(q,.15*b,-.15*a),_xy(p,.15*b,-.15*a))
        z = OPENING_M
        if not envelope.blocked(footprint,min(p[2],q[2])+z,max(p[2],q[2])+z+.25,owner):
            _quad(detail,owner,PORTAL,_up(p,z),_up(q,z),_up(q,z+.25),_up(p,z+.25))
            stats["portal_headers"] += 1

    medians = _medians(rims,edges)
    for owner,kind,p,q,u,v,side in rims:
        edge = edges.get(owner)
        a,b = _miter(normals,owner,p,u,v)
        c,d = _miter(normals,owner,q,u,v)
        low,high = min(p[2],q[2]),max(p[2],q[2])
        # Check every outer strip against *all* carriers. Intersections,
        # joins and roads on the lower level must stay open.
        lip = (p,q,_xy(q,c*.10,d*.10),_xy(p,a*.10,b*.10))
        if kind==1:
            depth = cross._depth(edge) if edge else cross.ROAD_DEPTH_M
            if not envelope.blocked(lip,low-depth,high):
                _quad(detail,owner,CONCRETE,p,q,_up(q,-depth),_up(p,-depth))
            if not envelope.blocked(lip,low,high+.82):
                _quad(detail,owner,BARRIER,p,q,_up(q,.82),_up(p,.82))
                _quad(detail,owner,BARRIER,_up(p,.82),_up(q,.82),_up(lip[2],.82),_up(lip[3],.82))
                stats["barrier_sections"] += 1
            continue
        if kind==2:
            if not envelope.blocked(lip,low,high+OPENING_M):
                _quad(detail,owner,LINING,p,q,_up(q,OPENING_M),_up(p,OPENING_M))
                stats["tunnel_walls"] += 1
            continue
        if not edge:
            continue
        if (width:=medians.get((owner,p,q))):
            near,far = _xy(p,a*width,b*width),_xy(q,c*width,d*width)
            if not envelope.blocked((p,q,far,near),low-.01,high+.18):
                _quad(detail,owner,MEDIAN,p,q,_up(q,.18),_up(p,.18))
                _quad(detail,owner,MEDIAN,_up(p,.18),_up(q,.18),_up(far,.18),_up(near,.18))
                _quad(detail,owner,MEDIAN,far,near,_up(near,.18),_up(far,.18))
                stats["median_sections"] += 1
                continue
        if kind==0 and _walk(edge,side):
            for width in (1.6,.8):
                near = _xy(p,a*width,b*width)
                far = _xy(q,c*width,d*width)
                if ((q[0]-p[0])*(far[0]-near[0])+(q[1]-p[1])*(far[1]-near[1])<=0.
                        or envelope.blocked((p,q,far,near),low-.01,high+.115)):
                    continue
                _quad(detail,owner,CURB,p,q,_up(q,.11),_up(p,.11))
                _quad(detail,owner,WALK,_up(p,.11),_up(q,.11),_up(far,.11),_up(near,.11))
                stats["sidewalk_sections"] += 1
                break
        if kind==3 or edge["attrs"].get("highway")=="service":
            continue
        # Follow the actual approach. Only connect to dry land. The deck
        # underside is deliberately left open over lower roads and water.
        midpoint = surface((p[0]+q[0])/2+u*.4,(p[1]+q[1])/2+v*.4)
        alt = midpoint.get("ground_m")
        if midpoint.get("water") or alt is None or abs(alt-(low+high)/2)<.48:
            continue
        is_cut = alt>high
        width = .14 if is_cut else min(2.8,max(.35,low-alt))
        near,far = _xy(p,a*width,b*width),_xy(q,c*width,d*width)
        if envelope.blocked((p,q,far,near),min(low,alt)-.15,max(high,alt)):
            continue
        z = alt+(.15 if is_cut else -.15)
        _quad(detail,owner,WALL if is_cut else BANK,p,q,(*far[:2],z),(*near[:2],z))
        stats["retaining_walls" if is_cut else "embankments"] += 1


def build(data, surface, roads, owners):
    """Return the visual triangles, screened solid boxes and diagnostics for one bake."""
    box = _box(data)
    envelope = _Envelope(roads)
    ids = {value:key for key,value in owners.items()}
    edges = {ids[e["id"]]:e for e in data["edges"] if e["network"]=="road" and e["id"] in ids}
    stats = Counter()
    detail = []
    blocks = _columns(data,surface,envelope,box,stats)
    _rails(data,ids,box,envelope,surface,blocks,detail,stats)
    _shells(roads,edges,envelope,detail,stats)
    frames = {owner:_Frame(e) for owner,e in edges.items()}
    for owner,kind,a,b,c in roads:
        edge = edges.get(owner)
        if edge and kind!=3 and edge["lanes"]>=2 and edge["attrs"].get("lane_markings")!="no":
            f = frames[owner]
            _markings(detail,owner,edge,(f.point(a),f.point(b),f.point(c)))
    _boundaries(roads,edges,frames,detail,envelope,surface,stats)
    stats.update({"kind_"+str(k):v for k,v in Counter(r[1] for r in detail).items()})
    return detail,blocks,dict(stats)
