# SPDX-License-Identifier: GPL-3.0-only
"""Constrained numerical edits for a single unresolved transport case.

The external worker sees relative distances and rounded quantities. Never use
a rounded value to accept a change. All clearances refer to the pinned data.
"""

import math

import network_clearance as clearance
import network_cross as cross
import network_support as support


def _number(value, low, high, field):
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError(f"Expected {field} from {low:.3f} to {high:.3f}")
    return float(value)


def _fields(patch, op, *names):
    if not isinstance(patch, dict) or patch.get("op") != op or set(patch) != {"op", *names}:
        raise ValueError(f"Expected {op} with exactly " + ", ".join(names))


def _stop(reason):
    return dict(actionable=False, instruction=reason, example={})


def _task(instruction, example, **facts):
    return dict(actionable=True, instruction=instruction, example=example, **facts)


def _fill(surface, x, y, radius, power):
    """Estimate only a small dry DEM void. Bound acceptance by every neighbor."""
    points = []
    for i in range(8):
        u, v = math.cos(i*math.pi/4), math.sin(i*math.pi/4)
        for distance in range(2, math.floor(radius)+1, 2):
            info = surface(x+u*distance, y+v*distance)
            if info.get("water"):
                break
            h = info.get("ground_m")
            if h is not None and math.isfinite(h):
                points.append((i, h, distance**-power))
                break
    # Require measurements around the hole, never extrapolate one bank.
    if len(points) < 3 or max((b[0]-a[0]) % 8 for a,b in zip(points, points[1:]+points[:1])) > 4:
        raise ValueError("Insufficient dry terrain around the void")
    low, high = min(p[1] for p in points), max(p[1] for p in points)
    if high-low > 2.:
        raise ValueError("Neighboring terrain varies by over 2 m")
    mean = sum(h*w for _, h, w in points)/sum(w for _, _, w in points)
    return dict(x=x, y=y, height_m=mean, low_m=low-.25, high_m=high+.25, samples=len(points))


class Engine:
    """Use one instance per immutable network result. A successful trial returns a new result."""

    def __init__(self, data, surface, kit):
        self.data = data
        self.surface = surface
        self.kit = kit
        self.edges = {e["id"]:e for e in data["edges"]}
        self.rows = {r["id"]:r for r in data["checks"]["crossings"]}
        self.groups = {}
        self.sites = None

    def _probes(self, key):
        if key not in self.groups:
            self.groups[key] = clearance._surface_groups(self.edges[key], self.surface)
        return self.groups[key]

    def describe(self, case):
        kind = case["kind"]
        if kind == "unresolved":
            rows = [self.rows[r] for r in case["items"]]
            if all(r["reason"] == "unknown_bed" for r in rows):
                room = max(self._depth_limit(r) for r in rows)
                if room < 2.:
                    return _stop("No room for a 2 m bed depth plus 1 m of cover over the tunnel")
                return _task("Propose a common game river depth in meters. Keep at least 1 m of cover. "
                             "It will remain an estimate. Each crossing is verified separately.",
                             dict(op="bed", depth_m=2.5), minimum_m=2., maximum_m=math.floor(room*100)/100,
                             available_depths_m=[math.floor(self._depth_limit(r)*100)/100 for r in rows])
            if all(r["reason"] == "missing_height" and r["kind"] == "terrain" for r in rows):
                return _task("Fill dry DEM gaps from nearby dry samples. Set the search radius in meters "
                             "and the inverse distance exponent. At least three surrounding samples are required.",
                             dict(op="terrain", radius_m=10, power=2), radius_range_m=[4,16],
                             power_range=[1,3], gaps=len(rows), structure=self.edges[rows[0]["a"]]["structure"])
            return _stop("Needs survey evidence of bank geometry or crossing order")
        if kind == "support":
            return self._supports(case)
        if kind == "turn":
            return self._junction(case)
        if kind == "conflict":
            isolated = self._profile(case)
            if isolated["actionable"]:
                return isolated
            import network_ramp
            return network_ramp.ramp(self,case)
        return _stop("Unknown kind")

    def trial(self, case, patch):
        if not isinstance(patch,dict) or not isinstance(patch.get("op"), str):
            raise ValueError("Expected a numerical edit object with op")
        kind = case["kind"]
        if kind == "unresolved":
            return self._surface(case, patch)
        if kind == "support":
            return self._supports(case, patch)
        if kind == "turn":
            try:
                return self._junction(case, patch)
            except ValueError as exc:
                # The Studio reader can prefix diagnostics with local object IDs.
                raise ValueError(str(exc).split(": ")[-1]) from None
        if kind == "conflict":
            if patch["op"]=="ramp":
                import network_ramp
                return network_ramp.ramp(self,case,patch)
            return self._profile(case, patch)
        raise ValueError("Unknown case kind")

    def _depth_limit(self, row):
        edge = self.edges[row["a"]]
        if row["kind"]!="water" or edge["structure"]!="tunnel" or row["status"]!="unresolved":
            return 0.
        probes = self._probes(row["a"]).get(row["id"], ())
        if not probes or any(p.row["reason"] != "unknown_bed" for p in probes):
            return 0.
        return min(8., min(p.row["clearance_m"]-p.row["required_m"]-1. for p in probes))

    def _terrain_sample(self, probe, radius, power):
        edge = probe.a
        x,y,z,width,slope = cross._at(edge,probe.sa)
        if z is None or edge["structure"] not in ("bridge","tunnel"):
            raise ValueError("No carrier elevation")
        dx,dy = cross._tangent(edge,probe.sa)
        half = width/2+cross._margin(edge)
        tunnel = edge["structure"]=="tunnel"
        heights, estimates = [], []
        for t in (0., -half, half):
            a,b = x+dy*t, y-dx*t
            info = self.surface(a,b)
            if info.get("water"):
                continue
            height = info.get("ground_m")
            if height is None:
                fill = _fill(self.surface,a,b,radius,power)
                estimates.append(fill)
                height = fill["low_m" if tunnel else "high_m"]
            if not math.isfinite(height):
                raise ValueError("Unknown elevation")
            heights.append(height)
        if not estimates:
            raise ValueError("Terrain evidence changed")
        conservative = min(heights) if tunnel else max(heights)
        gap = conservative-z if tunnel else z-conservative-cross._depth(edge)
        gap -= abs(slope)*half
        if gap < probe.row["required_m"]+.02:
            raise ValueError("Terrain estimate cannot certify opening")
        return gap, conservative, estimates

    def _surface(self, case, patch):
        op = patch["op"]
        if op == "bed":
            _fields(patch,op,"depth_m")
            depth = _number(patch["depth_m"], 2., 8., "depth_m")
        else:
            _fields(patch,"terrain","radius_m","power")
            radius = _number(patch["radius_m"],4.,16.,"radius_m")
            power = _number(patch["power"],1.,3.,"power")
        rows = {}
        reason = "No matching probes in the open case"
        for key in case["items"]:
            row = self.rows[key]
            if row["status"] != "unresolved":
                continue
            if op=="bed" and row["reason"]=="unknown_bed":
                if depth > self._depth_limit(row):
                    reason = "Bed depth exceeds available cover"
                    continue
                rows[key] = dict(row, status="repaired", reason="estimated_bed",
                                 water_level_m=row["z_b_m"], z_b_m=row["z_b_m"]-depth,
                                 depth_m=depth, clearance_m=row["clearance_m"]-depth)
            elif op=="terrain" and row["kind"]=="terrain" and row["reason"]=="missing_height":
                probes = self._probes(row["a"]).get(key,())
                if not probes:
                    continue
                try:
                    samples = [self._terrain_sample(p,radius,power) for p in probes]
                except ValueError as exc:
                    reason = str(exc)
                    continue
                i = min(range(len(samples)), key=lambda j:samples[j][0])
                gap, bound, _ = samples[i]
                worst = probes[i].row
                rows[key] = dict(row, status="repaired", reason="estimated_terrain", z_b_m=bound,
                                 s_a_m=worst["s_a_m"], z_a_m=worst["z_a_m"], x=worst["x"], y=worst["y"],
                                 clearance_m=gap, estimates=[v for _,_,fills in samples for v in fills])
        if not rows:
            raise ValueError(reason)
        return self._resolved(rows, op)

    def _resolved(self, rows, op):
        before = self.data["checks"]
        checks = dict(before, crossings=[rows.get(c["id"], c) for c in before["crossings"]],
                      issues=[i for i in before["issues"] if i.get("crossing") not in rows])
        details = dict(op=op, cleared=len(rows), estimated=True)
        return dict(self.data,checks=checks),details

    def _shared(self):
        # A borrowed bearing has a cap but no post of its own. Its geometry
        # lives on the original repair plan rather than in checks.supports.
        for plan in self.data.get("repair",{}).get("log",{}).get("support",{}).get("plans",[]):
            for station in plan["stations"]:
                if station["method"]=="shared":
                    yield plan["edge"],station

    def _gaps(self, case):
        if self.sites is None:
            self.sites = support._Sites(self.data, self.surface)
            for _,station in self._shared():
                self.sites.reserve(*station["cap"], support.CAP_HALF_M)
        edge = self.edges[case["edges"][0]]
        key = edge["id"]
        bearings = [b["s_m"] for b in self.sites.bearings[key]]
        bearings.extend(p["s"] for owner,p in self._shared() if owner==key)
        length = edge["s_m"][-1]
        for i,(ident,first,last,count) in enumerate(case["items"]):
            low = max((s for s in bearings if s < first),default=0.)
            high = min((s for s in bearings if s > last),default=length)
            if ident!=key or high-low < 2*support.MIN_M or edge["structure"]!="bridge":
                continue
            if any(p[2] is None for p in edge["samples"][cross._segment(edge,low):cross._segment(edge,high)+2]):
                continue
            yield i, edge, low, high, low==0., high==length

    def _station(self, edge, s, lateral):
        x,y,z,width,slope = cross._at(edge,s)
        dx,dy = cross._tangent(edge,s)
        top = z-cross._depth(edge)
        if len(lateral)==1:
            t = lateral[0]
            if abs(t)+support.RADIUS_M > width/2:
                return None
            post = self.sites.post(edge,s,(x+dy*t,y-dx*t),top+t*slope-abs(slope)*support.RADIUS_M,"custom")
            if post:
                return dict(s=s,posts=[post])
        elif len(lateral)==2 and abs(slope)*width<=.25:
            a,b = lateral
            if min(-a,b)<width/2+support.RADIUS_M or not support.MIN_M<=b-a<=20:
                return None
            top -= abs(slope)*width/2
            ends = [[x+dy*t,y-dx*t] for t in lateral]
            posts = [self.sites.post(edge,s,p,top-support.CAP_DEPTH_M,"portal") for p in ends]
            if all(posts) and self.sites.cap(*ends,top,{edge["id"]:s}):
                posts[0]["cap_m"] = ends
                return dict(s=s,posts=posts,cap=ends)
        return None

    @staticmethod
    def _spacing(a,b,left,right):
        bound = support.END_M if left or right else support.LONG_M
        return support.MIN_M <= b-a <= bound

    def _windows(self, edge, low, high, left, right):
        # Probe occupied space. A feasible sample only seeds the search, it
        # never reserves a pier or grants the worker a clearance exception.
        if high-low > 200:
            return []
        path = {}
        for step in range(math.ceil((low+5)*2),math.floor((high-5)*2)+1):
            station = step/2
            if self._spacing(low,station,left,False):
                previous = []
            else:
                prior = [s for s in path if self._spacing(s,station,False,False)]
                if not prior:
                    continue
                previous = path[max(prior)]
            width = cross._at(edge,station)[3]
            side = math.floor((width/2-support.RADIUS_M)*10)/10
            offsets = [[0.], [side], [-side]]
            if width<18:
                offsets.extend([[-half,half] for half in (3.,4.5,6.,7.5,9.,10.)])
            for offset in offsets:
                row = self._station(edge,station,offset)
                if row and all(support._compatible(p[1],row) for p in previous):
                    path[station] = [*previous,([station,*offset],row)]
                    if self._spacing(station,high,False,right):
                        return [p[0] for p in path[station]]
                    break
        return []

    def _supports(self, case, patch=None):
        if patch is not None:
            _fields(patch,"supports","gap","posts")
            if type(patch["gap"]) is not int:
                raise ValueError("Expected integer gap")
        for i,edge,low,high,left,right in self._gaps(case):
            if patch is None:
                free = self._windows(edge,low,high,left,right)
                if not free:
                    continue
                return _task("Design pier stations between bearings. Each row is [station_m, right_offset_m] "
                             "or [station_m, left_negative_m, right_positive_m] for a portal. "
                             "Use free samples as evidence. Favor fewer posts and even spacing. "
                             "Keep at least 5 m and at most 44 m between bearings.",
                             dict(op="supports",gap=i,posts=[[12,0]]), free_probes_m=free,
                             start_m=round(low,3),end_m=round(high,3),
                             first_max_m=28 if left else 44,last_max_m=28 if right else 44)
            if patch["gap"]!=i:
                continue
            posts = patch["posts"]
            if type(posts) is not list or not 1<=len(posts)<=64:
                raise ValueError("Give a complete list of 1 to 64 station rows")
            chosen = []
            for j,p in enumerate(posts):
                if type(p) is not list or len(p) not in (2,3):
                    raise ValueError("Expected station followed by one or two offsets")
                station = _number(p[0],low+5,high-5,"station_m")
                lateral = [_number(x,-12,12,"offset_m") for x in p[1:]]
                if not self._spacing(chosen[-1]["s"] if chosen else low,station,left and not j,False):
                    raise ValueError("Station out of sequence or span outside limits")
                row = self._station(edge,station,lateral)
                if not row or not all(support._compatible(prev,row) for prev in chosen):
                    raise ValueError("Pier or cap lacks dry foundation or intersects a reserved envelope")
                chosen.append(row)
            if not self._spacing(chosen[-1]["s"],high,False,right):
                raise ValueError("Final interval outside limits")
            key = edge["id"]
            checks = self.data["checks"]
            first = case["items"][i][1]
            keep = [q for q in checks["issues"] if not (q["code"]=="support_review"
                    and q["edge"]==key and q["s_m"]==first)]
            if len(keep)+1 != len(checks["issues"]):
                raise ValueError("Support gap changed")
            added = [post for row in chosen for post in row["posts"]]
            updated = dict(checks, issues=keep,supports=checks["supports"]+added)
            return dict(self.data,checks=updated),dict(op="supports",cleared=1,estimated=True,added=len(added))
        if patch is None:
            return _stop("No complete dry bearing path found. Investigate wider or shared structures")
        raise ValueError("Unknown or incomplete bearing gap")

    def _slab(self, row):
        """Thin an assumed game slab only when all existing anchors remain intact."""
        edge = self.edges.get(row["upper"])
        if (not edge or edge["structure"]!="bridge" or "thickness_m" in edge
                or row["status"]!="conflict" or row["reason"]!="insufficient_clearance"):
            return None
        key = edge["id"]
        # Existing caps, borrowed posts and an extended bank use a fixed seat elevation.
        checks = self.data["checks"]
        if (any(post["edge"]==key for post in checks["supports"])
                or any(item["bridge"]==key for item in checks.get("abutments",()))):
            return None
        if any(owner==key for owner,_ in self._shared()):
            return None
        rail = edge["network"]=="rail"
        stock = cross.DEPTH_M-cross.BED_M if rail else cross.ROAD_DEPTH_M
        floor = .45 if rail else .35
        if row["b"]:
            other = self.edges[row["lower"]]
            pairs = clearance._contacts(edge,other,{})
            gap = clearance._gap(edge,other,pairs) if pairs else None
        else:
            probes = self._probes(key).get(row["id"],())
            gap = min((p.evaluate()[0] for p in probes),default=None)
        if gap is None:
            return None
        maximum = min(stock-.001,math.floor((stock+gap-row["required_m"]-.02)*1000)/1000)
        return (edge,stock,floor,maximum,gap) if maximum>=floor else None

    def _profile(self, case, patch=None):
        # Keep heights and grade intact where a slab change alone can certify
        # the opening. Moving a short viaduct instead would move shared nodes.
        trials = {}
        for ident in case["items"]:
            proposal = self._slab(self.rows[ident])
            if proposal:
                trials[ident] = proposal
        if not trials:
            if patch is None:
                return _stop("Requires connected elevation changes or additional crossing evidence")
            raise ValueError("No isolated deck edit fits this crossing")
        edge,stock,floor,_,_ = next(iter(trials.values()))
        key = edge["id"]
        maximum = min(v[3] for v in trials.values())
        if patch is None:
            return _task("Specify a game slab thickness to fit all checked openings. Use a millimeter "
                         "increment and retain as much depth as practical. Heights and bed stay fixed.",
                         dict(op="slab",thickness_m=.5),network=edge["network"],stock_m=round(stock,3),
                         minimum_m=floor,maximum_m=maximum,
                         deficits_m=[round(self.rows[i]["required_m"]-v[4],3) for i,v in trials.items()])
        _fields(patch,"slab","thickness_m")
        value = _number(patch["thickness_m"],floor,maximum,"thickness_m")
        if abs(value-round(value,3))>1e-9:
            raise ValueError("Use millimeter precision")
        value = round(value,3)
        rows = {}
        for ident,(owner,_,_,_,gap) in trials.items():
            if owner["id"]!=key:
                raise ValueError("The open case spans different decks")
            rows[ident] = dict(self.rows[ident], status="repaired",reason="estimated_slab",
                               clearance_m=gap+stock-value)
        # Reducing slab depth can only increase other openings. Their previous
        # conservative bounds remain valid. Only explicit trial targets close.
        updated, detail = self._resolved(rows,"slab")
        replacement = dict(edge,thickness_m=value)
        updated["edges"] = [replacement if e["id"]==key else e for e in self.data["edges"]]
        original = self.data["junctions"]
        scene = original["scene"]
        pending = {r["id"] for r in original["runs"] if r["edge"]==key}
        if not pending or not scene:
            raise ValueError("No compiled bridge")
        objects = []
        for obj in scene["objects"]:
            build = obj["build"]
            params = build["params"]
            if build["id"]=="bridge_v1" and params["carrier"] in pending:
                if params["piers"] or abs(params["thickness_m"]-stock)>1e-6:
                    raise ValueError("Fixed pier or assigned slab")
                pending.remove(params["carrier"])
                obj = dict(obj,build=dict(build,params=dict(params,thickness_m=value)))
            objects.append(obj)
        if pending:
            raise ValueError("Missing compiled bridge")
        updated["junctions"] = dict(original,scene=dict(scene,objects=objects))
        return updated,detail

    def _guard_bearings(self, patches):
        sites = support._Sites(dict(edges=[],checks=dict(supports=[]),
                                    junctions=dict(patches=patches)), self.surface)
        for p in self.data["checks"]["supports"]:
            a = (p["x"],p["y"])
            if not sites.available(a,a,support.RADIUS_M,p["foot_m"],p["top_m"],{}):
                raise ValueError("Changed junction hits a support")
            if "cap_m" in p:
                # A portal beam starts at the top of the two posts.
                base = p["top_m"]
                if not sites.available(*p["cap_m"],support.CAP_HALF_M,base,base+support.CAP_DEPTH_M,{}):
                    raise ValueError("Changed junction hits a portal cap")
        for _,p in self._shared():
            top = p["cap_top_m"]
            if not sites.available(*p["cap"],support.CAP_HALF_M,top-support.CAP_DEPTH_M,top,{}):
                raise ValueError("Changed junction hits a shared cap")

    def _junction(self, case, patch=None):
        import network_junction as junction
        import network_rejoin as rejoin
        import network_choices
        node = case["items"][0][0]
        original = self.data["junctions"]
        arms = [(e,i) for e in sorted(self.edges.values(),key=lambda e:e["id"])
                if e["network"]=="road" for i,x in enumerate(("a","b")) if e[x]==node]
        keys = {e["id"] for e,_ in arms}
        protected = any(c["status"]=="at_grade" and keys.intersection((c["a"],c["b"]))
                        for c in self.rows.values())
        if (len(keys)!=len(arms) or not 2<=len(arms)<=10 or protected
                or any(e["structure"]!="ground" for e,_ in arms)
                or set(case["causes"]).intersection(("lane_tag_excluded","duplicate_corner"))):
            if patch is None:
                return _stop("Split levels, coincident approaches or protected lanes require joint edits")
            raise ValueError("Protected approach")
        try:
            desired = junction._cuts(arms)
        except ValueError:
            if patch is None:
                return _stop("Coincident approach axes")
            raise
        suggested, current, maxima, widths = [],[],[],[]
        for edge,i in arms:
            key = edge["id"]
            cuts = original["trims"][key]
            maximum = min(edge["s_m"][-1]-cuts[1-i]-.25, cuts[i]+min(8.,edge["width_m"]))
            maxima.append(math.floor(maximum*100)/100)
            suggested.append(min(maxima[-1],round(desired[key,i],2)))
            current.append(round(cuts[i],2))
            widths.append(round(edge["width_m"],2))
        if min(maxima)<.5:
            if patch is None:
                return _stop("Approach is too short to retain its far junction")
            raise ValueError("Approach too short")
        if patch is None:
            return _task("Reposition junction mouths along all outward axes in the given order. "
                         "Choose lengths close to the ideal cuts without exceeding maxima. "
                         "Each must be at least 0.5 m. Keep every turn and avoid overlapping strips.",
                         dict(op="cuts",cuts_m=suggested),maxima_m=maxima,current_m=current,
                         widths_m=widths,ideal_m=[round(desired[e["id"],i],2) for e,i in arms])
        _fields(patch,"cuts","cuts_m")
        values = patch["cuts_m"]
        if not isinstance(values,list) or len(values)!=len(arms):
            raise ValueError("Provide one numerical cut for each arm")
        updates = {}
        for j,(edge,i) in enumerate(arms):
            key = edge["id"]
            cuts = original["trims"][key][:]
            cuts[i] = _number(values[j],.5,maxima[j],"cut")
            updates[key] = cuts
        log = self.data.get("repair",{}).get("log",{})
        trial = network_choices.apply_lanes(self.data,log.get("lanes",[]))
        edges = {e["id"]:e for e in trial["edges"]}
        nodes = {n["id"]:n for n in trial["nodes"]}
        ends,ports = [],{}
        for e,i in arms:
            key = e["id"]
            if any(p[2] is None for p in e["samples"]):
                raise ValueError("Missing approach height")
            levels = {e["a"]:"local",e["b"]:"local"}
            for run,_,pair,_ in junction._compile(edges[key],updates[key],levels,self.kit,[],retry=True):
                ends.append((run,bool(i)==(run["direction"]=="forward")))
                ports.update((p["id"],p) for p in pair)
        targets = sorted((a,b) for n,a,b in trial["movements"] if n==node)
        local = junction._patch(nodes[node], ends, ports, edges, targets, [], self.kit)
        if not any(t in local["movements"] for t in case["items"]):
            raise ValueError("No missing turn restored")
        known = {p["node"]:(p,rejoin._box(p)) for p in original["patches"]}
        if not rejoin._clear(local, ends) or not rejoin._room({node:(local,rejoin._box(local))},known):
            raise ValueError("Approach overlaps a neighbor")
        prior = {k:original["trims"][k] for t in log.get("junctions",{}).get("accepted",[])
                 for k in t["cuts"]}
        prior.update(original.get("custom_cuts",{}))
        prior.update(updates)
        rebuilt = junction.solve(trial["nodes"],trial["edges"],trial["movements"],
                                 grid=original["scene"]["grid"], kit=self.kit,
                                 crossings=self.data["checks"]["crossings"],repairs=prior)
        rebuilt["custom_cuts"] = {**original.get("custom_cuts",{}),**updates}
        changed = {p["node"]:(p,rejoin._box(p)) for p in rebuilt["patches"]
                   if p["node"] not in known or p["vertices_m"]!=known[p["node"]][0]["vertices_m"]}
        if not rejoin._room(changed,known):
            raise ValueError("Far junction overlap")
        self._guard_bearings([p for p,_ in changed.values()])
        import network_repair
        updated = dict(self.data,junctions=rebuilt)
        network_repair._check_junctions(self.data,updated,self.kit)
        restored = len(rebuilt["movements"])-len(original["movements"])
        if restored<=0 or not any(t in rebuilt["movements"] for t in case["items"]):
            raise ValueError("Missing target turn after recompilation")
        return updated,dict(op="cuts",cleared=restored,estimated=True)
