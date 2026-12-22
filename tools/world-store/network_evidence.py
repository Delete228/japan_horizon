# SPDX-License-Identifier: GPL-3.0-only
"""Read-only case evidence. Keep geographic keys and untrusted annotations local."""

from collections import Counter
from math import ceil, cos, hypot, radians, sin
import struct
import zlib

import network_cross as cross
import network_fit
import network_junction


def _tool(name, description, **options):
    props = dict(item=dict(type="integer", minimum=0, default=0, description="Observation index in the case."))
    props.update(options)
    return dict(name=name, description=description,
                inputSchema=dict(type="object", properties=props, additionalProperties=False))


_EDGE = dict(type="string", default="e0", description="Alias from get_area or get_neighbors.")
_RADIUS = dict(type="number", minimum=10, maximum=100, default=40)
TOOLS = [
    _tool("get_area", "Get the problem, local edge aliases and remaining observations."),
    _tool("get_object", "Inspect one road or railway at the selected observation.", edge=_EDGE),
    _tool("get_neighbors", "Inspect the nearest surrounding roads and railway tracks.", radius_m=_RADIUS),
    _tool("get_elevation_profile", "Read nearby fitted and measured stations in meters.", edge=_EDGE,
          station_m=dict(type="number", minimum=0, maximum=100000)),
    _tool("get_cross_section", "Slice nearby carriers perpendicular to increasing station. Right is positive.",
          edge=_EDGE, radius_m=_RADIUS, image=dict(type="boolean", default=False)),
    _tool("get_map_image", "North-up schematic of the local alignments and proposed supports.", radius_m=_RADIUS),
    _tool("get_3d_view", "Oblique schematic clockwise from north or street=true for an approach along edge.",
          radius_m=_RADIUS, azimuth_deg=dict(type="number", minimum=0, maximum=360, default=35),
          street=dict(type="boolean",default=False),edge=_EDGE),
    _tool("get_source_evidence", "Separate measured, estimated and missing evidence."),
    _tool("get_aerial_image", "Request a verified local aerial preview if available."),
    _tool("get_street_photos", "One licensed nearby camera candidate. Subject and direction are unverified.",
          index=dict(type="integer", minimum=0, maximum=2, default=0)),
]
_SCHEMAS = {t["name"]: t["inputSchema"]["properties"] for t in TOOLS}
_BASIS = "observed authored inferred terrain"
_CAUSES = ("insufficient_clearance unknown_order unknown_water_crossing unknown_bed missing_height "
           "placement intersecting_approaches duplicate_corner unavailable_turn lane_tag_excluded missing_arm "
           "estimated_terrain estimated_bed estimated_slab connected_ramp")


def _arguments(name, args):
    schema = _SCHEMAS.get(name)
    if not schema or not isinstance(args, dict) or args.keys()-schema.keys():
        raise ValueError("Unknown evidence request or argument")
    result = {key: spec["default"] for key,spec in schema.items() if "default" in spec}
    for key, value in args.items():
        spec = schema[key]
        if spec["type"] in ("integer", "number"):
            types = (int,) if spec["type"] == "integer" else (int, float)
            if type(value) not in types or not spec["minimum"] <= value <= spec.get("maximum", 100000):
                raise ValueError("Invalid evidence range for " + key)
        elif type(value) is not (bool if spec["type"] == "boolean" else str):
            raise ValueError("Invalid evidence argument " + key)
        result[key] = value
    return result


def _code(value, allowed):
    return value if value in allowed.split() else "unknown"


def _m(value):
    if value is None:
        return None
    if type(value) not in (float, int) or not -1e6 <= value <= 1e6:
        raise ValueError("Invalid local measurement")
    return round(value, 3)


def _nearest(edge, x, y):
    """Use segment projections so a short approach cannot disappear between stations."""
    ss, samples = edge["s_m"], edge["samples"]
    best = (float("inf"), 0.)
    for i, (a,b) in enumerate(zip(samples, samples[1:])):
        dx, dy = b[0]-a[0], b[1]-a[1]
        t = min(1., max(0., ((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy)))
        best = min(best, (hypot(x-a[0]-dx*t, y-a[1]-dy*t), ss[i]+t*(ss[i+1]-ss[i])))
    return best


def _bounds(edge):
    xs, ys = zip(*(p[:2] for p in edge["samples"]))
    return min(xs), min(ys), max(xs), max(ys)


def _summary(alias, row):
    edge, distance, station = row
    _, _, z, width, _ = cross._at(edge, station)
    return dict(edge=alias, network=_code(edge["network"], "road rail"),
                structure=_code(edge["structure"], "bridge ground tunnel"),
                layer=_m(edge.get("layer")), width_m=_m(width), z_m=_m(z),
                distance_m=_m(distance), station_m=_m(station))


class Evidence:
    """One instance per immutable result or local trial. No source downloads."""

    def __init__(self, root, data):
        self.root, self.data = root, data
        self.edges = {e["id"]: e for e in data["edges"]}
        self.checks = {c["id"]: c for c in data["checks"]["crossings"]}
        self.bounds = self.photos = None

    def _local(self, case, x, y):
        selected = {f"e{i}": self.edges[key] for i,key in enumerate(case["edges"])}
        rows = {k: (e, *_nearest(e, x, y)) for k,e in selected.items()}
        if self.bounds is None:
            self.bounds = {key:_bounds(e) for key,e in self.edges.items()}
        nearby = []
        for key, (w,s,e,n) in self.bounds.items():
            if key in case["edges"] or x < w-140 or x > e+140 or y < s-140 or y > n+140:
                continue
            d, station = _nearest(self.edges[key], x, y)
            if d <= 140:
                nearby.append((d,key,station))
        rows.update({f"n{i}": (self.edges[key],d,station)
                     for i,(d,key,station) in enumerate(sorted(nearby))})
        return rows

    def _focus(self, case, item):
        if item >= len(case["items"]):
            raise ValueError("Observation outside this case")
        names = {key:f"e{i}" for i,key in enumerate(case["edges"])}
        row = case["items"][item]
        if case["kind"] == "turn":
            return case["point"], {"incoming":names[row[1]], "outgoing":names[row[2]]}
        if case["kind"] == "support":
            edge, start, end, count = row
            return cross._at(self.edges[edge], start)[:2], dict(
                edge=names[edge], from_m=_m(start), to_m=_m(end), missing=_m(count))
        c = self.checks[row]
        facts = {k:_m(c.get(k)) for k in ("required_m","clearance_m","z_a_m","z_b_m","s_a_m","s_b_m")}
        facts.update({k:names.get(c.get(k), _code(c.get(k), "terrain water")) for k in ("a","b","upper","lower")})
        facts["reason"] = _code(c["reason"], _CAUSES)
        return [c["x"],c["y"]], facts

    def call(self, case, tool, args):
        opts = _arguments(tool, args)
        (x,y), focus = self._focus(case, opts["item"])
        if tool in ("get_street_photos", "get_aerial_image"):
            return self._photo(x,y, tool == "get_aerial_image", opts.get("index",0))
        rows = self._local(case, x, y)
        active = {k:v for k,v in rows.items() if k.startswith("e")}
        if tool == "get_area":
            return dict(kind=_code(case["kind"],"turn support conflict unresolved"),
                        count=len(case["items"]), item=opts["item"], observation=focus,
                        causes=sorted({_code(code, _CAUSES) for code in case["causes"]}),
                        axes="East and north from observation, up in local network frame, meters",
                        edges=[_summary(k,v) for k,v in active.items()])
        if tool == "get_source_evidence":
            return dict(observation=focus, basis={k:dict(
                height_counts=dict(Counter(_code(b,_BASIS) for b in e["basis"])),
                lanes=_code(e.get("lanes_source"), "osm class-estimate"),
                width=_code(e.get("width_source"), "lane_estimate track_estimate plateau width width:carriageway est_width"))
                for k,(e,_,_) in active.items()})
        radius = opts.get("radius_m")
        if tool == "get_neighbors":
            neighbors = [_summary(k,row) for k,row in rows.items() if k.startswith("n") and row[1]<=radius]
            return dict(count=len(neighbors), closest=neighbors[:16])
        alias = opts.get("edge","e0")
        if alias not in rows or (alias not in active and (int(alias[1:])>=16 or rows[alias][1]>100)):
            raise ValueError("Use an edge alias from this observation")
        edge, _, s = rows[alias]
        if tool in ("get_map_image","get_3d_view"):
            supports = self.data["checks"].get("supports",[])
            if opts.get("street"):
                return _street(rows,radius,supports,alias)
            patch,caption = self._overlay(case,opts["item"],focus)
            return _render(rows,x,y,radius,opts.get("azimuth_deg"),supports,patch,caption)
        if tool == "get_object":
            return dict(_summary(alias, rows[alias]),length_m=_m(edge["s_m"][-1]),
                        direction=_code(edge.get("direction"),"forward reverse both"),
                        access=_code(edge.get("access"),"open separate restricted"),
                        lanes=_m(edge.get("lanes")), depth_m=_m(cross._depth(edge)),
                        warnings=[v for v in edge.get("issues",[]) if v in network_fit.CHECKS])
        if tool == "get_cross_section":
            cut = _section(rows,edge,s,x,y,radius)
            return _diagram(cut, radius) if opts["image"] else cut
        station = opts.get("station_m",s)
        if abs(station-s)>100 or station > edge["s_m"][-1]+.001:
            raise ValueError("Station outside this observation")
        i = cross._segment(edge, station)
        samples = []
        for j in range(max(0,i-7),min(len(edge["samples"]),i+9)):
            a,b,z,w,f = edge["samples"][j]
            samples.append([_m(edge["s_m"][j]),_m(a-x),_m(b-y),_m(z),_m(w),_m(f),_code(edge["basis"][j],_BASIS)])
        return dict(columns=["s_m","east_m","north_m","z_m","width_m","crossfall","basis"],samples=samples)

    def _overlay(self, case, item, focus):
        """Show the trial outcome even when only a vertical parameter changed."""
        row = case["items"][item]
        if case["kind"] == "turn":
            patch = next((p for p in self.data.get("junctions",{}).get("patches",[])
                          if p["node"]==row[0]),None)
            state = "BUILT" if patch and list(row) in patch["movements"] else "OPEN"
            return patch, f'{focus["incoming"]} TO {focus["outgoing"]}  {state}'
        if case["kind"] == "support":
            posts = [p for p in self.data["checks"].get("supports",[]) if p["edge"]==row[0]]
            status = any(r["code"]=="support_review" and r["edge"]==row[0] and r["s_m"]==row[1]
                         for r in self.data["checks"].get("issues",[]))
            return None, f'{len(posts)} POSTS IN EDGE  '+("GAP OPEN" if status else "GAP COVERED")
        c = self.checks[row]
        if c.get("reason")=="unknown_bed":
            return None,"BED UNKNOWN"
        if c.get("clearance_m") is None or c.get("required_m") is None:
            return None,"OPENING UNKNOWN"
        estimate = " EST" if c["reason"] in ("estimated_terrain","estimated_bed","estimated_slab","connected_ramp") else ""
        return None, f'GAP {c["clearance_m"]:.2f} M  NEED {c["required_m"]:.2f} M'+estimate

    def _photo(self, x, y, aerial, index):
        """Only vetted Commons thumbnails from the pinned selection can be queried."""
        import network_graph
        import production
        import review_tasks
        unavailable = dict(status="unavailable",reason="No verified local image for this observation")
        if not self.root or "input" not in self.data:
            return unavailable
        if self.photos is None:
            hashes = review_tasks.cached(self.root)
            photos = {}
            if hashes:
                inputs = production.read(self.root/"network"/"v1", self.data["input"])
                for shot in inputs["shots"]:
                    survey = production.read(self.root/"world_sources"/"v1", shot["snapshot"])
                    for feature in survey["features"]:
                        if feature["kind"] != "photo":
                            continue
                        attrs = feature["attrs"]
                        if review_tasks.licensed(attrs) and attrs["preview"] in hashes:
                            key = attrs["preview"]
                            coords = network_graph.xy(self.data["frame"],feature["paths"][0][0])
                            photos[key] = (coords,dict(attrs,sha256=hashes[key]))
            self.photos = photos
        candidates = []
        for key, ((a,b),attrs) in self.photos.items():
            # Never relabel a generic geotagged image as an aerial survey.
            if (attrs.get("view") == "aerial") == aerial and hypot(a-x,b-y)<=30:
                candidates.append((hypot(a-x,b-y),key))
        if index >= len(candidates):
            return unavailable
        _, key = sorted(candidates)[index]
        jpeg = review_tasks.photo_bytes(self.root, {"photo":self.photos[key][1]})
        # Restrict model attachments to metadata-free previews. Reject APP and
        # comment markers instead of forwarding embedded GPS or free text.
        if not jpeg or any(bytes((255,tag)) in jpeg for tag in (*range(224,240),254)):
            return unavailable
        return jpeg

def _ribbons(rows, x, y, radius):
    """Local crossfall-aware centerline strips for measurement and schematic views."""
    for alias, (edge,d,_) in rows.items():
        if d > radius+30:
            continue
        pts = edge["samples"]
        tangents = network_junction._tangents(pts)
        for i,(a,b) in enumerate(zip(pts,pts[1:])):
            if (min(a[0],b[0]) > x+radius+30 or min(a[1],b[1]) > y+radius+30 or
                    max(a[0],b[0]) < x-radius-30 or max(a[1],b[1]) < y-radius-30):
                continue
            corners = []
            for index,side in ((i,-1),(i+1,-1),(i+1,1),(i,1)):
                p = pts[index]
                dx,dy = tangents[index]
                offset = side*p[3]*.5
                z = p[2]+offset*p[4] if p[2] is not None else None
                corners.append((p[0]-x+dy*offset,p[1]-y-dx*offset,z))
            yield alias,edge,corners


def _section(rows, edge, station, x, y, radius):
    """Intersect each nearby surface with a vertical slice, including parallel decks."""
    dx, dy = cross._tangent(edge,station)
    a, b = cross._at(edge,station)[:2]
    sections = []
    for alias, carrier, quad in _ribbons(rows,x,y,radius):
        projected = [((u+x-a)*dx+(v+y-b)*dy,(u+x-a)*dy-(v+y-b)*dx,z) for u,v,z in quad]
        cuts = []
        for (fa,sa,za), (fb,sb,zb) in zip(projected,projected[1:]+projected[:1]):
            if abs(fa)<1e-7:
                cuts.append((sa,za))
            elif fa*fb<0:
                t = fa/(fa-fb)
                cuts.append((sa+(sb-sa)*t,None if za is None or zb is None else za+(zb-za)*t))
        if len(cuts)<2:
            continue
        cuts.sort(key=lambda c:c[0])
        (left,z0),(right,z1) = cuts[0],cuts[-1]
        if left>radius or right < -radius or right-left<.001:
            continue
        lo,hi = max(-radius,left),min(radius,right)
        if z0 is not None and z1 is not None:
            slope = (z1-z0)/(right-left)
            z0,z1 = z0+(lo-left)*slope,z1-(right-hi)*slope
        else:
            z0 = z1 = None
        strip = dict(edge=alias,network=_code(carrier["network"],"road rail"),
                     left_m=_m(lo),right_m=_m(hi),left_z_m=_m(z0),right_z_m=_m(z1),
                     depth_m=_m(cross._depth(carrier)))
        if not sections or sections[-1] != strip:
            sections.append(strip)
    # A long crossing can contribute many quads. Keep the focus in a bounded reply.
    sections.sort(key=lambda row:(not row["edge"].startswith("e"),
                                  abs(row["left_m"]+row["right_m"])))
    return dict(station_m=_m(station), center_m=[_m(a-x),_m(b-y)],
                right_east_north=[_m(dy),_m(-dx)], count=len(sections), surfaces=sections[:64])


# A small RGB raster avoids a GUI or platform font dependency on headless workers.
_W, _H = 576,448
_BACK = bytes.fromhex("10222e")
_GRID = bytes.fromhex("284250")
_TEXT = bytes.fromhex("ecf5ff")
_ROAD = bytes.fromhex("86c7fb")
_RAIL = bytes.fromhex("56e2bf")
_ALERT = bytes.fromhex("ff896a")
_PIER = bytes.fromhex("ffdb88")
_FONT = dict(zip("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ.- ",
                 "75557 26227 71747 71717 55711 74717 74757 71111 75757 75717 "
                 "25755 65656 74447 65556 74647 74644 74557 55755 72227 11152 55655 44447 "
                 "57755 57775 75557 75744 75573 75765 74717 72222 55557 55552 55775 55255 "
                 "55222 71247 00002 00700 00000".split()))


def _color(alias, network):
    if alias.startswith("e"):
        return _RAIL if network=="rail" else _ROAD
    return bytes.fromhex("295f59" if network=="rail" else "345771")


class _Canvas:
    def __init__(self):
        self.rows = [bytearray(_BACK*_W) for _ in range(_H)]

    def box(self,x,y,w,h,color):
        a,b = max(0,round(x)),min(_W,round(x+w))
        if b>a:
            bar = color*(b-a)
            for i in range(max(0,round(y)),min(_H,round(y+h))):
                self.rows[i][a*3:b*3] = bar

    def text(self,x,y,label,color=_TEXT):
        for ch in label.upper():
            for i, mask in enumerate(_FONT[ch]):
                for j in range(3):
                    if int(mask) & (4>>j):
                        self.box(x+2*j,y+2*i,2,2,color)
            x += 8

    def polygon(self, xy, color):
        ys = [y for _,y in xy]
        for row in range(max(0,round(min(ys))),min(_H,ceil(max(ys)))):
            y = row+.5
            hits = [x+(y-v)*(u-x)/(w-v) for (x,v),(u,w) in zip(xy,xy[1:]+xy[:1])
                    if v<=y<w or w<=y<v]
            if hits:
                self.box(min(hits),row,max(hits)-min(hits),1,color)

    def image(self, title, scale):
        self.box(0,0,_W,30,_BACK)
        self.text(14,10,title)
        self.text(350,10,"ROAD",_ROAD)
        self.text(408,10,"RAIL",_RAIL)
        self.text(468,10,"PIER",_PIER)
        self.text(526,10,"SITE",_ALERT)
        if scale is not None:
            distance = next(size for size in (50,20,10,5,2,1) if scale*size<=110)
            self.box(8,_H-35,128,30,_BACK)
            self.text(15,_H-29,str(distance)+" M")
            self.box(15,_H-13,distance*scale,2,_TEXT)
        def chunk(kind, body):
            return struct.pack(">I",len(body))+kind+body+struct.pack(">I",zlib.crc32(kind+body))
        header = struct.pack(">II5B",_W,_H,8,2,0,0,0)
        rows = b"".join(b"\0"+row for row in self.rows)
        return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",header)+chunk(b"IDAT",zlib.compress(rows,3))+chunk(b"IEND",b"")


def _diagram(cut, radius):
    c = _Canvas()
    spans = [s for s in cut["surfaces"] if s["left_z_m"] is not None]
    if not spans:
        c.text(225,210,"HEIGHT UNKNOWN")
        return c.image("SECTION  Z M  RIGHT POSITIVE",250/radius)
    heights = [s[side+"_z_m"] for side in ("left","right") for s in spans] or [0.]
    zmin,zmax = min(heights)-4,max(heights)+4
    scale, up = 250/radius,310/(zmax-zmin)
    def screen(offset,z):
        return (_W/2+offset*scale,380-(z-zmin)*up)
    for value in range(ceil(zmin),ceil(zmax)):
        if value % max(1,ceil(30/up)):
            continue
        _,v = screen(0,value)
        c.box(40,v,_W-42,1,_GRID)
        c.text(3,v-5,str(value))
    c.box(_W/2,36,1,352,_ALERT)
    labels = set()
    for s in reversed(spans):
        alias = s["edge"]
        p,q = [screen(s[side+"_m"],s[side+"_z_m"]) for side in ("left","right")]
        depth = max(3.,s["depth_m"]*up)
        color = _color(alias,s["network"])
        c.polygon([p,q,(q[0],q[1]+depth),(p[0],p[1]+depth)],color)
        if alias.startswith("e") and alias not in labels:
            c.text(p[0],p[1]-15,alias,color)
            labels.add(alias)
    return c.image("SECTION  Z M  RIGHT POSITIVE",scale)


def _render(rows,x,y,radius,angle,supports,patch,caption):
    c = _Canvas()
    scale = 186/radius
    theta = radians(angle or 0)
    u,v = cos(theta),sin(theta)
    tilt = angle is not None
    z = next((p[2] for edge,_,s in rows.values() if (p:=cross._at(edge,s))[2] is not None),0.)
    def screen(a,b,h):
        east, north = a*u-b*v,a*v+b*u
        rise = north*.6+(h-z)*.8 if tilt else north
        return (_W/2+east*scale,234-rise*scale)
    plane = radius*1.6
    step = 5 if radius<35 else 10
    for i in range(-int(plane),int(plane)+1):
        if i%step:
            continue
        for j in range(-int(plane),int(plane)+1,step):
            a,b = screen(i,j,z)
            c.box(a,b,2,2,_GRID)
    layers = []
    for alias,e,quad in _ribbons(rows,x,y,plane):
        if any(p[2] is None for p in quad):
            if tilt:
                continue
            quad = [(a,b,z) for a,b,_ in quad]
        height = sum(p[2] for p in quad)/4
        layers.append((height,alias,e["network"],quad))
    for h,alias,network,quad in sorted(layers,key=lambda row:(row[0],row[1].startswith("e"))):
        c.polygon([screen(*p) for p in quad],_color(alias,network))
    if patch:
        verts = [screen(p[0]-x,p[1]-y,p[2]) for p in patch["vertices_m"]]
        for tri in patch["triangles"]:
            c.polygon([verts[i] for i in tri],bytes.fromhex("db9b69"))
    for pier in supports:
        a,b = pier["x"]-x,pier["y"]-y
        if hypot(a,b)<=plane:
            px,py = screen(a,b,pier["top_m"])
            bottom = screen(a,b,pier["foot_m"])[1]
            c.box(px-2,py-2,4,max(4,bottom-py),_PIER)
    for alias,(edge,_,s) in rows.items():
        if not alias.startswith("e"):
            continue
        ds = min(radius*.6,max(s,edge["s_m"][-1]-s))
        p = cross._at(edge,s-ds if s>edge["s_m"][-1]/2 else s+ds)
        if tilt and p[2] is None:
            continue
        a,b = screen(p[0]-x,p[1]-y,z if p[2] is None else p[2])
        c.box(a-11,b-8,22,16,_BACK)
        c.text(a-7,b-5,alias,_color(alias,edge["network"]))
    for sign in (-1,1):
        c.box(_W/2+sign*11-4,233,8,3,_ALERT)
        c.box(_W/2-1,234+sign*11-4,3,8,_ALERT)
    panel = len(caption)*8+18
    c.box(_W-panel-8,_H-35,panel,30,_BACK)
    c.text(_W-panel,_H-25,caption)
    title = "OBLIQUE  "+str(round(angle))+" DEG" if tilt else "PLAN  NORTH UP"
    return c.image(title+"  GRID "+str(step)+" M",scale)

def _street(rows, radius, supports, alias):
    """Project the carrier strips and supports from a local point on one approach."""
    edge, _, station = rows[alias]
    length = edge["s_m"][-1]
    # Sightlines can face against traffic. Aim from the longer available side.
    backward = station < length/2
    offset = min(18.,radius*.7,length-station if backward else station)
    camera = station+offset if backward else station-offset
    a,b,h,_,_ = cross._at(edge,camera)
    if h is None:
        return dict(status="unavailable",reason="Unknown eye elevation")
    eye = h+1.5
    u,v = cross._tangent(edge, camera)
    if backward:
        u,v = -u,-v
    horizon, focal = 202, 335
    def view(dx,dy,z):
        return (dx*v-dy*u,z-eye,dx*u+dy*v)
    def project(p):
        return (_W/2+focal*p[0]/p[2],horizon-focal*p[1]/p[2])

    layers = []
    def surface(ring,color):
        # Clip at the near plane before dividing by depth.
        clipped = []
        for m,n in zip(ring,ring[1:]+ring[:1]):
            if m[2] >= .25:
                clipped.append(m)
            if (m[2] >= .25) != (n[2] >= .25):
                t = (.25-m[2])/(n[2]-m[2])
                clipped.append(tuple(i+(j-i)*t for i,j in zip(m,n)))
        if len(clipped)>=3 and min(p[2] for p in clipped)<=radius:
            layers.append((sum(p[2] for p in clipped)/len(clipped),color,[project(p) for p in clipped]))

    for key,carrier,quad in _ribbons(rows,a,b,radius):
        if any(z is None for _,_,z in quad):
            continue
        ring = [view(*p) for p in quad]
        color = _color(key,carrier["network"])
        depth = cross._depth(carrier)
        shade = bytes(c//2 for c in color)
        if depth>0:
            lower = [(l,z-depth,d) for l,z,d in ring]
            for i in (0,2):
                left, right = ring[i],ring[i+1]
                if left[0]*right[2]-right[0]*left[2]>0:
                    surface([left,right,lower[i+1],lower[i]],shade)
            if sum(p[1] for p in lower)>0:
                ring,color = lower,shade
        surface(ring,color)
    for post in supports:
        if hypot(post["x"]-a,post["y"]-b)>radius*1.5:
            continue
        w = post["width_m"]*.5
        def corner(side,z):
            return view(post["x"]-a+side*v,post["y"]-b-side*u,z)
        surface([corner(i,post[k]) for i,k in ((-w,"top_m"),(w,"top_m"),
                                                 (w,"foot_m"),(-w,"foot_m"))],_PIER)
    c = _Canvas()
    c.box(0,0,_W,horizon,_GRID)
    for _,color,quad in sorted(layers,key=lambda item:item[0],reverse=True):
        c.polygon(quad,color)
    target = cross._at(edge,station)
    if target[2] is not None:
        aim = view(target[0]-a,target[1]-b,target[2])
        if aim[2]>.25:
            sx,sy = project(aim)
            c.box(sx-8,sy,16,3,_ALERT)
            c.box(sx-1,sy-7,3,16,_ALERT)
    return c.image(f"APPROACH {alias}  EYE 1.5 M  RANGE {round(radius)} M",None)
