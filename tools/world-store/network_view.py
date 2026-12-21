# SPDX-License-Identifier: GPL-3.0-only
"""Read-only review of published local networks. No Studio imports or worker launches."""

import json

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


def view(root, body):
    if not isinstance(body, dict) or set(body) != {"name","result"}:
        raise ValueError("Select a saved network.")
    entry = _record(root,body["name"])
    if entry["graph_only"] or body["result"] != entry["result"]:
        raise ValueError("Network changed. Reload the list.")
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
        edges.append(record)
    return dict(changes=_changes(output),edges=edges, boxes=output["boxes"], record=entry, movements=output["movements"],
                crossings=c["crossings"], supports=c["supports"], issues=j["issues"],
                support_issues=[row for row in c["issues"] if row["code"] == "support_review"],
                runs=[dict(edge=r["edge"], samples=r["samples"]) for r in j["runs"]],
                patches=[{k:p[k] for k in ("node","vertices_m","triangles","movements")} for p in j["patches"]],
                missing=output["audit"]["missing"])


def _changes(data):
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
