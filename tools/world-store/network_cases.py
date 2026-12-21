# SPDX-License-Identifier: GPL-3.0-only
"""Group the four pilot diagnostics without losing affected movements or individual checks."""

from collections import Counter
import math

from network_graph import key


KINDS = ("turn","conflict","unresolved","support")


def measures(data):
    c = data["checks"]
    crossing = Counter(row["status"] for row in c["crossings"])
    missing = data["audit"]["missing"]
    support = [row for row in c["issues"] if row["code"] == "support_review"]
    counts = dict(turn=len(missing), conflict=crossing["conflict"],
                  unresolved=crossing["unresolved"], support=len(support))
    live = {row[0] for row in data["junctions"]["movements"]}
    return dict(counts,total=sum(counts.values()),groups=len(group(data)),
                nodes_without_turns=len({row[0] for row in missing}-live),
                support_stations=sum(row["span_count"] for row in support),
                profile_edges=sum(bool(e["issues"]) for e in data["edges"]),
                unresolved_rules=len(data["turns"]["unresolved"]))


def group(data):
    cases = {}
    def add(kind, owners, where, reason, edges, item):
        ident = key("case",kind,owners)
        case = cases.setdefault(ident,dict(id=ident,kind=kind,point=where,edges=set(),
                                           causes=Counter(),items=[]))
        case["causes"][reason] += 1
        case["items"].append(item)
        case["edges"].update(edges)
    nodes = {n["id"]:n for n in data["nodes"]}
    reasons = {}
    for row in data["junctions"]["issues"]:
        if "node" in row:
            reasons[row["node"],row.get("edge"),row.get("target")] = (
                row.get("detail") if row["code"]=="invalid_patch" else row["code"])
    for n,a,b in data["audit"]["missing"]:
        node = nodes[n]
        reason = reasons.get((n,a,b)) or reasons.get((n,None,None)) or "missing_arm"
        add("turn",n,[node["x"],node["y"]],reason,[a,b],[n,a,b])
    for c in data["checks"]["crossings"]:
        if c["status"] not in ("conflict","unresolved"):
            continue
        ids = sorted([c["a"]]+([c["b"]] if c["b"] else []))
        add(c["status"],[c["kind"],ids],[c["x"],c["y"]],c["reason"],ids,c["id"])
    for p in data["checks"]["issues"]:
        if p["code"]=="support_review":
            add("support",p["edge"],[p["x"],p["y"]],"placement",[p["edge"]],
                [p["edge"],p["s_m"],p["end_m"],p["span_count"]])
    for item in cases.values():
        item.update(edges=sorted(item["edges"]),causes=dict(item["causes"]))
    return sorted(cases.values(),key=lambda row:(KINDS.index(row["kind"]),-len(row["items"]),row["id"]))


def inspect(data, ident):
    """Return neighboring alignments and both sides of the local profile for one case."""
    case = next((g for g in group(data) if g["id"]==ident),None)
    if case is None:
        raise ValueError("Unknown case in this result")
    focus = case["point"]
    edges = []
    for e in data["edges"]:
        pts = e["samples"]
        i = min(range(len(pts)),key=lambda j: math.dist(pts[j][:2],focus))
        gap = math.dist(pts[i][:2],focus)
        if gap > 25 and e["id"] not in case["edges"]:
            continue
        section = [[e["s_m"][j],*pts[j],e["basis"][j]]
                   for j in range(max(0,i-5),min(len(pts),i+6))]
        edges.append(dict(edge=e["id"], distance_m=round(gap,3), profile=section,
                          source=e["source"],structure=e["structure"],layer=e["layer"],
                          lanes=e["lanes"],width_basis=e.get("width_source"),warnings=e["issues"],
                          traffic={k:v for k,v in e["attrs"].items()
                                   if k in ("oneway","highway","railway","bridge","tunnel") or "lanes" in k}))
    checks = [x for x in data["checks"]["crossings"] if x["id"] in case["items"]]
    trace = [x for x in data.get("repair",{}).get("decisions",[]) if x["site"]["edge"] in case["edges"]]
    return dict(case=case,edges=sorted(edges,key=lambda row:(row["distance_m"],row["edge"])),
                checks=checks,decisions=trace,frame=data["frame"],input=data["input"])


def compare(a, b):
    before, after = group(a), group(b)
    pending = {row["id"]:row for row in after}
    changes = []
    for row in before:
        leftover = pending.get(row["id"],{}).get("items",[])
        if leftover != row["items"]:
            changes.append(dict(case=row["id"],kind=row["kind"],point=row["point"],edges=row["edges"],
                                before=len(row["items"]), after=len(leftover),
                                fixed=[x for x in row["items"] if x not in leftover]))
    return dict(before=measures(a),after=measures(b),changes=changes,remaining=after)
