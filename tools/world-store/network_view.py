# SPDX-License-Identifier: GPL-3.0-only
"""Read-only review of published local networks. No Studio imports or worker launches."""

from collections import Counter, defaultdict
import json
import re

import network_dispatch
import production


def _record(root, name):
    if not isinstance(name, str) or not production.NAME.fullmatch(name):
        raise ValueError("Invalid network name")
    path = root/"network"/"v1"/"runs"/(name+".json")
    entry = json.loads(path.read_bytes())
    if entry.get("name") != name or entry.get("schema") != "jh.network.v1":
        raise ValueError("Invalid network record")
    return entry


def listing(root):
    folder = root/"network"/"v1"/"runs"
    rows = []
    for file in sorted(folder.glob("*.json")):
        if not production.NAME.fullmatch(file.stem):
            continue
        entry = _record(root,file.stem)
        if not entry["graph_only"]:
            rows.append(entry)
    return dict(runs=rows)


def _selection(root, body):
    if not isinstance(body, dict) or set(body) != {"name","result"}:
        raise ValueError("Select a saved network.")
    entry = _record(root,body["name"])
    if entry["graph_only"] or body["result"] != entry["result"]:
        raise ValueError("Network changed. Reload the list.")
    return entry


def view(root, body):
    entry = _selection(root, body)
    output = production.read(root/"network"/"v1", entry["result"])
    j, c = output["junctions"], output["checks"]
    missing = {e for row in output["audit"]["missing"] for e in row[1:]}
    edges = []
    for e in output["edges"]:
        record = {k:e[k] for k in ("id","a","b","network","structure","layer","direction","access",
                                   "width_m","lanes","material","basis","samples","s_m","issues",
                                   "source","core_m","eligible","warnings")}
        record.update(label=e["attrs"].get("name:en") or e["attrs"].get("name") or
                      e["attrs"].get("highway") or e["attrs"].get("railway") or e["network"],
                      material_basis=e.get("material_basis"), lost=e["id"] in missing)
        if e.get("game_shift_m"):
            record["basis"] = ["adjusted" if shift and basis=="observed" else basis
                               for basis,shift in zip(e["basis"],e["game_shift_m"],strict=True)]
        edges.append(record)
    play = output.get("gameplay")
    return dict(changes=_changes(output),decisions=play["observations"] if play else [],
                support_audit=play["supports"] if play else None,edges=edges, boxes=output["boxes"], record=entry, movements=output["movements"],
                crossings=c["crossings"], supports=c["supports"], issues=j["issues"],
                support_issues=[row for row in c["issues"] if row["code"] == "support_review"],
                runs=[dict(edge=r["edge"], samples=r["samples"]) for r in j["runs"]],
                patches=[{k:p[k] for k in ("node","vertices_m","triangles","movements")} for p in j["patches"]],
                missing=output["audit"]["missing"])


def _changes(data):
    if "gameplay" in data:
        return [dict(edges=r["edges"],point=r["point"],kind=r["kind"],count=1,methods=[r["method"]])
                for r in data["gameplay"]["observations"] if r["action"]=="repaired"]
    if "reconstruction" in data:
        rec = data["reconstruction"]
        methods = defaultdict(set)
        for edit in rec["edits"]:
            methods[edit["case"]].add(edit["patch"]["op"])
        return [dict(edges=row["edges"], point=row["point"], kind=row["kind"],
                     count=len(row["fixed"]), methods=sorted(methods[row["case"]] or {"nearby edit"}))
                for row in rec["changes"] if row["fixed"]]
    repair = data.get("repair")
    if not repair:
        return []
    from network_cross import _at
    edges_by_id = {e["id"]:e for e in data["edges"]}
    log = repair["log"]
    lane = {r["edge"]:("lane model" if r["question"] is not None else "lane rule")
            for r in log["lanes"]}
    structures = {(p["edge"],p["s_m"]):p["method"] for p in log.get("support",{}).get("plans",[])}
    crossings = {c["crossing"]:c for c in log.get("clearance",{}).get("resolved",[])}
    rows = []
    for row in repair["changes"]:
        point = row["point"]
        if row["kind"]=="turn":
            methods = {lane.get(a,"junction geometry") for n,a,b in row["fixed"]}
            edges = sorted({x for n,a,b in row["fixed"] for x in (a,b)})
        elif row["kind"]=="support":
            key, station = row["fixed"][0][:2]
            point = _at(edges_by_id[key],station)[:2]
            methods = {structures.get((p[0],p[1]),"support") for p in row["fixed"]}
            edges = row["edges"]
        else:
            first = crossings[row["fixed"][0]]["before"]
            point = [first["x"],first["y"]]
            methods = {crossings[ident]["method"] for ident in row["fixed"]}
            edges = row["edges"]
        rows.append(dict(edges=edges,point=point,kind=row["kind"],
                         count=len(row["fixed"]),methods=sorted(methods)))
    return rows


def _patch(value):
    """Only numeric proposal fields and the operation name belong in the inspector."""
    def metric(x, depth=0):
        return (type(x) in (float, int) or
                (depth < 2 and isinstance(x, list) and all(metric(v, depth+1) for v in x)))

    if not isinstance(value, dict):
        return {}
    fields = {"depth_m", "radius_m", "power", "gap", "posts", "cuts_m",
              "delta_m", "shift_m", "reach_m", "thickness_m"}
    data = {k:v for k,v in value.items() if k in fields and metric(v)}
    op = value.get("op")
    if isinstance(op, str) and re.fullmatch("[a-z_]{1,32}", op):
        data["op"] = op
    return data


def _activity(event, cases):
    """Keep lease metadata, tool payloads, raw model text and image bytes private."""
    kind = event.get("event")
    if kind == "inference":
        return dict(event=kind, case=event.get("case"), seconds=event.get("seconds", 0),
                    tokens=event.get("tokens", 0))
    if kind == "accepted":
        edit = event["edit"]
        return dict(event=kind, actor=edit["actor"], case=cases.index(edit["case"]),
                    patch=_patch(edit["patch"]), reason=edit["reason"],
                    cleared=edit["result"].get("cleared"), estimated=edit["result"].get("estimated", False))
    fields = {"tool": ("name", "case"), "skipped": ("case", "reason"),
              "rejected": ("case", "error"), "handoff": ("reason", "remaining"),
              "complete": ("reason", "remaining"), "unknown": ("case", "reason"),
              "cache_miss": ("case",), "reused": ("case",), "transport_error": ("case",)}
    if kind not in fields:
        return None
    item = {k:event[k] for k in fields[kind] if k in event and type(event[k]) in (str, int)}
    if isinstance(event.get("patch"), dict):
        item["patch"] = _patch(event["patch"])
    return dict(item, event=kind)


def queue(root, body):
    """Read dispatch progress for a saved revision. Deep runs share the parent queue."""
    entry = _selection(root, body)
    if "reconstruction" in entry:
        rec = entry["reconstruction"]
        name, result = rec["base"], rec["parent"]
    elif "repair" in entry:
        name, result = entry["name"], entry["result"]
    else:
        raise ValueError("Select a repaired or reconstructed network.")
    jobs = []
    for row in network_dispatch.Queue.snapshot(root, name, result):
        payload = row["payload"]
        events = [_activity(e, payload["cases"]) for e in row["history"]]
        jobs.append(dict(id=row["id"], kind=row["kind"], state=row["state"], lane=row["lane"],
                         updated=row["updated"], attempts=row["attempts"], point=payload["point"],
                         observations=payload["observations"], cases=len(payload["cases"]),
                         causes=payload["causes"], history=[e for e in events if e]))
    return dict(run=name, revision=result, jobs=jobs, states=dict(Counter(j["state"] for j in jobs)))
