# SPDX-License-Identifier: GPL-3.0-only
"""A connected work order, local coordinates and reversible edits to the game layer."""

from collections import defaultdict
import math

import network
import network_cases
import network_cross as cross
import network_evidence
import network_patch
import network_repair
import network_support
import production
import reconstruction

import game_impact as impact


def owners(root,record,data):
    # Recreate the initial grouping from the immutable parent, even if the queue was archived.
    ancestor = data.get("reconstruction",{}).get("parent")
    baseline = production.read(network.base(root),ancestor["result"]) if ancestor else data
    digest = (ancestor or record)["result"]
    return {k:j["id"] for j in reconstruction.tasks(digest,network_cases.group(baseline)) for k in j["cases"]}


def by_job(rows,actions=("repair","inspect")):
    groups = defaultdict(list)
    for row in rows:
        if row["action"] in actions:
            groups[row["job"]].append(row)
    return dict(sorted(groups.items()))


def sites(data,rows,actions=("repair","inspect")):
    cases = {c["id"]:c for c in network_cases.group(data)}
    for job,items in by_job(rows,actions).items():
        site = Site(job,items,cases)
        for row in items:
            if row["rule"]=="order":
                ends = [{e["a"],e["b"]} for e in data["edges"] if e["id"] in row["edges"]]
                if len(ends)==2:
                    site.extra_nodes.update(ends[0] & ends[1])
        yield site


class Site:
    def __init__(self,job,rows,cases):
        self.job,self.rows = job,rows
        self.group = cases[rows[0]["case"]]
        self.index = self.group["items"].index(rows[0]["source"])
        self.extra_nodes = set()

    def brief(self):
        origin = self.rows[0]["point"]
        return dict(issues=[dict(tags=r["tags"],layers=r["levels"],basis=r["evidence"],
                    offsets_m=[round(v-o,1) for v,o in zip(r["point"],origin)],
                    values={k:round(v,2) if type(v) is float else v for k,v in r["measurements"].items()})
                    for r in self.rows])

    def scope(self):
        return dict(nodes=self.extra_nodes | {r["source"][0] for r in self.rows if r["kind"]=="turn"},
                    crossings={r["id"] for r in self.rows if r["kind"] in ("conflict","unresolved")})


def advice(root,record,data,review,surface):
    rows = impact.inventory(data,owners(root,record,data))
    view = network_evidence.Evidence(root,data)
    engine = network_patch.Engine(data,surface,None)
    return {site.job:review.triage(site,view,survey_hint(site.rows,engine)) for site in sites(data,rows.values(),("inspect",))}


def bank_bounds(c,engine,radius):
    """Estimate only the missing part of a river bank. Check the full compressed span."""
    edge = engine.edges[c["a"]]
    if not (edge["structure"]=="bridge" and c["reason"]=="missing_height" and c["kind"]=="terrain"):
        return None
    estimates = []
    for probe in engine._probes(c["a"]).get(c["id"],()):
        x,y,z,width,slope = cross._at(edge,probe.sa)
        if z is None:
            return None
        dx,dy = cross._tangent(edge,probe.sa)
        top = z-abs(slope)*width/2-cross._depth(edge)
        samples = []
        for t in (0.,-width/2,width/2):
            a,b = x+dy*t,y-dx*t
            info = engine.surface(a,b)
            if info.get("water"):
                # Adjacent water is independently checked by the water probes.
                continue
            if info.get("ground_m") is not None:
                samples.append(dict(x=a,y=b,height_m=info["ground_m"],high_m=info["ground_m"],samples=0))
                continue
            dry,wet = [],[]
            for r in (4,8,12,16,20,24,28,32,36):
                if r>radius:
                    break
                for i in range(16):
                    theta = math.pi*i/8
                    point = engine.surface(a+r*math.cos(theta),b+r*math.sin(theta))
                    water = point.get("water")
                    h = point.get("level_m" if water else "ground_m")
                    if h is not None and math.isfinite(h):
                        (wet if water else dry).append((r,h,i))
            if not wet or len(dry)<5 or len({i for _,_,i in dry})<3:
                return None
            # A stylized bank can rise to the highest observed dry value plus a margin.
            # Do not extend this estimate away from the water's edge or into a tunnel.
            high = max(h for _,h,_ in dry+wet)+.75
            low = min(h for _,h,_ in wet)
            mean = sum(h/r for r,h,_ in dry)/sum(1/r for r,_,_ in dry)
            samples.append(dict(x=a,y=b,height_m=max(low,mean),high_m=high,samples=len(dry)))
        if not samples:
            return None
        bound = max(p["high_m"] for p in samples)
        estimates.append(dict(s_m=probe.sa,underside_m=top,high_m=bound,gap_m=top-bound,samples=samples))
    return estimates or None


def survey_hint(rows,engine):
    hints = []
    for row in rows:
        c = engine.rows[row["id"]]
        points = bank_bounds(c,engine,36)
        if points:
            hints.append(dict(bound_available=True,probes=len(points),
                              conservative_clearance_m=round(min(p["gap_m"] for p in points),3)))
        else:
            hints.append(dict(bound_available=False,level_a_m=c["z_a_m"],level_b_m=c["z_b_m"]))
    return hints


def fit_banks(data,surface,rows,advice):
    engine = network_patch.Engine(data,surface,None)
    changes,edits = {},[]
    for r in rows:
        if r["rule"]!="unknown_terrain":
            continue
        answer = advice.get(r["job"],{})
        if answer.get("check")!="bank":
            continue
        radius = answer["radius_m"]
        if type(radius) not in (float,int) or not 12<=radius<=36:
            raise ValueError("Invalid bank radius")
        c = engine.rows[r["id"]]
        points = bank_bounds(c,engine,radius)
        if not points or min(p["gap_m"] for p in points)<.25:
            continue
        worst = min(points,key=lambda p:p["gap_m"])
        x,y,z = cross._at(engine.edges[c["a"]],worst["s_m"])[:3]
        changes[c["id"]] = dict(c,status="repaired",reason="estimated_terrain",
            game_relief=[dict(x=p["x"],y=p["y"],radius_m=2.5,blend_m=1.,fill_m=p["height_m"],
                              ceiling_m=p["high_m"],fill_only=True)
                         for probe in points for p in probe["samples"] if p["samples"]],
            x=x,y=y,z_a_m=z,s_a_m=worst["s_m"],z_b_m=worst["high_m"],clearance_m=worst["gap_m"],
            estimates=[v for p in points for v in p["samples"] if v["samples"]])
        edits.append(dict(op="fit_bank",actor="qwen",estimated=True,cleared=[c["id"]],
                          radius_m=radius,probes=len(points),min_gap_m=worst["gap_m"]))
    return engine._resolved(changes,"terrain")[0] if changes else data, edits


def screen_posts(data,surface):
    """Test physical columns and portal caps separately from an absent visual support."""
    roads = [dict(e,clear_height_m=impact.OPENING_M) for e in data["edges"] if impact.playable(e)]
    if not data["checks"]["supports"]:
        return []
    sites = network_support._Sites(dict(edges=roads,checks={"supports":[]},
        junctions=data["junctions"]),surface)
    conflicts = []
    for i,p in enumerate(data["checks"]["supports"]):
        xy = (p["x"],p["y"])
        on = {p["edge"]:p["s_m"]}
        if not sites.available(xy,xy,p["width_m"]/2,p["foot_m"],p["top_m"],on):
            conflicts.append(i)
        elif "cap_m" in p and not sites.available(*p["cap_m"],network_support.CAP_HALF_M,
                         p["top_m"],p["top_m"]+network_support.CAP_DEPTH_M,on):
            conflicts.append(i)
    return conflicts


def supports(data,surface):
    """Try a displaced column or portal. Reserve unfilled gaps for visual work."""
    before = data["checks"]
    conflicts = screen_posts(data,surface)
    moved, hidden, blocked = [],[],[]
    posts = list(before["supports"])
    sites = network_support._Sites(data,surface) if conflicts else None
    for i in conflicts:
        p = posts[i]
        if p["basis"]!="candidate" or "cap_m" in p or p.get("method")=="portal":
            blocked.append(i)
            continue
        edge = sites.edges[p["edge"]]
        # Remove neither surveyed foundations nor shared load-bearing caps.
        replacement = None
        for delta in (5.5,-5.5,7.,-7.,9.,-9.):
            s = p["s_m"]+delta
            if s<network_support.MIN_M or edge["s_m"][-1]-s<network_support.MIN_M:
                continue
            replacement = next(sites.stations(edge,s),None)
            if replacement:
                break
        if replacement:
            posts[i] = replacement["posts"][0]
            for args in network_support._space(replacement):
                sites.reserve(*args)
            moved.append(i)
        else:
            hidden.append(i)
    out = dict(data,checks=dict(before,supports=[p for i,p in enumerate(posts) if i not in hidden]))
    unresolved = screen_posts(out,surface) if moved or hidden else conflicts
    if len(unresolved)>len(blocked):
        raise ValueError("Relocated support failed the road envelope test")
    report = dict(tested=len(posts),conflicts=conflicts,moved=moved,omitted_candidates=hidden,
                  remaining=unresolved)
    return out,report


BOUNDS = {"profile":{"reach_m":(60,900),"max_shift_m":(.1,12),"terrain_cut_m":(0,3)},
          "junction":{"reach_m":(5,60),"lane_width_m":(2.5,3.5),"lateral_m":(1,8)}}


def ranges(site):
    scope = site.scope()
    allowed = {}
    if scope["crossings"]:
        allowed["profile"] = BOUNDS["profile"]
    if scope["nodes"]:
        allowed["junction"] = {k:v for k,v in BOUNDS["junction"].items() if k!="lateral_m" or site.extra_nodes}
    return allowed


def check_settings(site,settings):
    allowed = ranges(site)
    if not isinstance(settings,dict) or not settings or set(settings)-set(allowed):
        raise ValueError("Select a group of dimensions for this site")
    for name,params in settings.items():
        if not isinstance(params,dict) or not params or set(params)-set(allowed[name]):
            raise ValueError("Unknown or empty dimensions")
        for field,value in params.items():
            low,high = allowed[name][field]
            if type(value) not in (int,float) or not low<=value<=high:
                raise ValueError(f"{field} must be within {low} to {high} meters")


def validate(original,data,kit):
    """A separate game adjustment may move survey geometry but never rewrite the survey."""
    import network_fit
    if data["turns"]!=original["turns"] or data.get("closed")!=original.get("closed"):
        raise ValueError("Access or turn restrictions changed")
    if len(original["edges"])!=len(data["edges"]):
        raise ValueError("Changed edge count")
    copies = [dict(e,issues=list(e["issues"])) for e in data["edges"]]
    network_fit.validate(data["nodes"],copies)
    for old,new in zip(original["edges"],copies):
        if any(old.get(k)!=new.get(k) for k in ("id","a","b","observed","eligible","direction","attrs","access")):
            raise ValueError("Source observation or route changed")
        if old["samples"]!=new["samples"]:
            if len(old["samples"])!=len(new["samples"]) and "authored" in old["basis"]:
                raise ValueError("Resampled an authored profile")
            for i,b in enumerate(old["basis"]):
                if b=="authored" and old["samples"][i]!=new["samples"][i]:
                    raise ValueError("Authored anchor moved")
            if "join_mismatch" in new["issues"] and "join_mismatch" not in old["issues"]:
                raise ValueError("New disconnected approach")
    checks = {r["id"]:r for r in data["checks"]["crossings"]}
    if len(checks)!=len(original["checks"]["crossings"]) or len(checks)!=len(data["checks"]["crossings"]):
        raise ValueError("Lost a crossing")
    for r in original["checks"]["crossings"]:
        n = checks.get(r["id"])
        if not n or any(r[k]!=n[k] for k in ("kind","a","b")):
            raise ValueError("Crossing identity changed")
        if r["status"]=="at_grade" and n["status"]!="at_grade":
            raise ValueError("Lost a shared crossing")
        if n["status"] in ("clear","repaired") and n!=r and n["reason"]!="disjoint_strips":
            if n["clearance_m"] is None or n["clearance_m"]+1e-6<n["required_m"]:
                raise ValueError("Insufficient clearance for declared repair")
    result = dict(data,edges=copies)
    network_repair._check_junctions(original,result,kit)
    return result


def solve(data,surface,kit,rows,site=None,settings=None):
    """Fit one site as a single transaction, or make the automatic pass over a full window."""
    import game_profiles
    import game_junctions
    if site:
        check_settings(site,settings)
    crossings = {r["id"] for r in rows if r["kind"] in ("conflict","unresolved")
                 and r["impact"] in ("blocker","uncertain")}
    if site:
        crossings &= site.scope()["crossings"]
    out, edits = data,[]
    if crossings and (not site or "profile" in settings):
        out,changes = game_profiles.solve(out,surface,kit,targets=crossings,
                                          settings=settings.get("profile") if site else None)
        edits.extend(changes)
    if not site or "junction" in settings:
        out,changes = game_junctions.solve(out,surface,kit,targets=site.scope()["nodes"] if site else None,
                                           settings=settings.get("junction") if site else None)
        edits.extend(changes)
    return out,edits
