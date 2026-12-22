# SPDX-License-Identifier: GPL-3.0-only
"""Classify pinned observations before editing the game layer. Never change source evidence."""

from collections import Counter, defaultdict

import network_cases
import network_cross as cross
from network_graph import key

VERSION = "driving-1"
OPENING_M = 3.0  # Vertical space above a playable road in the passenger car pilot.
TRACK_SPACE_M = .30  # Visual track bed below a road. There are no trains in this build.
ACTIONS = {"blocker":"repair", "uncertain":"inspect", "visual":"defer", "acceptable":"accept"}


def playable(edge):
    return bool(edge and edge["network"] == "road" and edge["eligible"])


def classify(c, edges, ports):
    """Return impact, rule, explanation and minimum game clearance in meters."""
    a, b = edges[c["a"]], edges.get(c["b"])
    gap = c["clearance_m"]
    upper, lower = edges.get(c["upper"]), edges.get(c["lower"])
    if not (playable(a) or playable(b)):
        if any(e and e["network"] == "rail" and e["structure"] == "tunnel" for e in (a,b)):
            return "acceptable","hidden_rail","No train or tunnel interior is rendered here. Omit the buried track in the game layer.",None
        if gap is not None and gap >= TRACK_SPACE_M and c["kind"]=="rail_rail":
            return "acceptable","no_trains","The tracks are separate. No moving train needs this overhead space.",TRACK_SPACE_M
        return "visual","scenery","Only scenery is involved. Check visible overlap or floating decks.",None
    if c["kind"] == "water":
        if gap is None or a["structure"]=="tunnel":
            return "uncertain","water_unknown","A playable surface or tunnel may depend on unknown water or bed height.",None
        if gap < .05:
            return "blocker","wet_deck","Water reaches the driving surface or its margin.",.05
        if c["reason"]=="unknown_water_crossing":
            for end,offset in (("a",c["s_a_m"]),("b",a["s_m"][-1]-c["s_a_m"])):
                if offset <= .001 and gap >= .50 and any(
                        e["id"]!=a["id"] and playable(e) and e["structure"]=="bridge"
                        for e in ports[a[end]]):
                    return "acceptable","dry_abutment","Dry shared endpoint at an existing bridge. Preserve the water below.",.50
            return "uncertain","water_path","A dry sample alone cannot prove a continuous bridge approach.",.05
    if c["reason"]=="crossing_step":
        return "blocker","step","A step at a level crossing can lift the wheels.",None
    if c["kind"]=="terrain":
        if gap is None:
            return "uncertain","unknown_terrain","Missing terrain samples can conceal a blocked opening.",None
        if a["structure"]=="bridge":
            if gap < 0:
                return "blocker","deck_cut","Terrain enters the bridge envelope. Fit the bank to the underside.",0.
            return "acceptable","dry_clear","Terrain stays below the deck.",0.
    if gap is None or (b and not (upper and lower)):
        return "uncertain","order","Establish the order of levels or the missing elevation before approval.",None
    if playable(lower):
        needed = OPENING_M + (lower.get("lining_m",cross.LINING_M) if lower["structure"]=="tunnel" else 0.)
        if gap < needed:
            return "blocker","low_opening","The road below needs more vertical space for the car.",needed
        return "acceptable","car_fits","The passenger car envelope fits below the upper surface.",needed
    if lower and lower["network"]=="rail" and lower["structure"]=="tunnel":
        return "acceptable","hidden_rail","Omit the underground rail bore below this road. No rail interior is playable.",None
    if lower and lower["network"]=="rail":
        if gap >= TRACK_SPACE_M:
            return "acceptable","no_trains","The rail bed fits below the road. No moving train needs headroom.",TRACK_SPACE_M
        return "blocker","track_overlap","The track profile overlaps the road envelope.",TRACK_SPACE_M
    return "uncertain","other","Check the actual opening at this crossing.",None


def inventory(data, owners=None):
    """One immutable identity per observation, even when several belong to one case."""
    edges = {e["id"]:e for e in data["edges"]}
    ports = defaultdict(list)
    for e in edges.values():
        for end in ("a","b"):
            ports[e[end]].append(e)
    crossings = {c["id"]:c for c in data["checks"]["crossings"]}
    result = {}
    for g in network_cases.group(data):
        kind = g["kind"]
        for index,item in enumerate(g["items"]):
            ident = item if isinstance(item,str) else key("obs",kind,item)
            point = g["point"]
            actual = required = None
            measurements = {}
            if kind=="turn":
                impact,rule = "blocker","missing_turn"
                reason = "A directed entrance to exit movement is missing."
                affected = item[1:]
                cause = next(iter(g["causes"]))
            elif kind=="support":
                impact,rule = "visual","missing_support"
                reason = "The support was never placed. Inspect the span and test existing columns separately."
                affected = [item[0]]
                point = cross._at(edges[item[0]],(item[1]+item[2])/2)[:2]
                cause = "placement"
                measurements = dict(from_m=item[1],to_m=item[2],stations=item[3])
            else:
                c = crossings[item]
                impact,rule,reason,required = classify(c,edges,ports)
                point,affected = [c["x"],c["y"]],g["edges"]
                cause,actual = c["reason"],c["clearance_m"]
                measurements = dict(clearance_m=actual,source_limit_m=c["required_m"],game_limit_m=required,
                                    delta_m=actual-required if None not in (actual,required) else None)
            actors = [edges[k] for k in affected]
            levels = sorted({f'{e["network"]}_{e["structure"]}' for e in actors})
            visibility = "hidden" if rule=="hidden_rail" else "visible" if any(
                e["structure"]!="tunnel" for e in actors) else "underground"
            tags = sorted({kind,cause,rule,visibility,*levels,
                           "on_route" if any(map(playable,actors)) else "scenery_only",
                           "contact_risk" if impact in ("blocker","uncertain") else "no_contact_flag"})
            if ident in result:
                raise ValueError("Duplicate observation")
            result[ident] = dict(id=ident,kind=kind,case=g["id"],item=index,source=item,
                    job=owners[g["id"]] if owners is not None else g["id"],point=point,edges=affected,
                    levels=[e.get("layer") for e in actors],evidence=sorted({b for e in actors for b in e["basis"]}),
                    tags=tags,cause=cause,impact=impact,action=ACTIONS[impact],rule=rule,reason=reason,
                    measurements=measurements)
    return result


def secondary(data):
    """Keep warnings outside the four original counters, with their own attribution."""
    profiles = []
    for e in data["edges"]:
        if e["issues"]:
            profiles.append(dict(edge=e["id"],tags=sorted(set(e["issues"])),
                    point=e["samples"][len(e["samples"])//2][:2],
                    impact="uncertain" if playable(e) else "visual"))
    return dict(profiles=profiles,relations=[dict(relation=r,impact="uncertain",tags=["turn_restriction"])
                                             for r in data["turns"]["unresolved"]])


def ledger(before, data, edits):
    """Derive outcomes from the new geometry. Never count a waiver as a fix."""
    current = inventory(data)
    if current.keys()-before.keys():
        raise ValueError("New observation outside the original ledger")
    checks = {r["id"]:r for r in data["checks"]["crossings"]}
    changes = {}
    for edit in edits:
        for k in edit.get("cleared",[]):
            changes[k] = edit
        for triplet in edit.get("restored",[]):
            changes[key("obs","turn",triplet)] = edit
    rows = []
    for ident,old in before.items():
        row = dict(old)
        if ident in checks:
            row["final_m"] = checks[ident]["clearance_m"]
        now = current.get(ident)
        if old["impact"]=="acceptable" and not now and ident in changes:
            row.update(incidental=changes[ident]["op"])
        elif not now or (old["impact"] in ("uncertain","blocker") and now["impact"]=="acceptable"):
            if ident not in changes:
                raise ValueError("Missing edit for observation "+ident)
            edit = changes[ident]
            row.update(action="repaired",method=edit["op"],actor=edit.get("actor","solver"))
        elif now["impact"]!=old["impact"]:
            raise ValueError("Impact changed without a verified repair")
        rows.append(row)
    return rows


def summary(rows):
    jobs = defaultdict(list)
    for r in rows:
        jobs[r["job"]].append(r)
    states = Counter()
    for group in jobs.values():
        work = [r for r in group if r["impact"] in ("blocker","uncertain")]
        states["optional" if not work else "open" if any(r["action"]!="repaired" for r in work)
               else "qwen" if any(r.get("actor")=="qwen" for r in work) else "solver"] += 1
    return dict(total=len(rows),jobs=len(jobs),job_outcomes=dict(states),
                impact=dict(Counter(r["impact"] for r in rows)),actions=dict(Counter(r["action"] for r in rows)),
                remaining=dict(Counter(r["impact"] for r in rows if r["action"] in ("inspect","repair"))),
                repaired=dict(Counter(r["impact"] for r in rows if r["action"]=="repaired")),
                kinds={k:dict(Counter(r["action"] for r in rows if r["kind"]==k)) for k in network_cases.KINDS})
