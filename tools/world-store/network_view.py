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
    return dict(edges=edges, boxes=output["boxes"], record=entry, movements=output["movements"],
                crossings=c["crossings"], supports=c["supports"], issues=j["issues"],
                support_issues=[row for row in c["issues"] if row["code"] == "support_review"],
                runs=[dict(edge=r["edge"], samples=r["samples"]) for r in j["runs"]],
                patches=[{k:p[k] for k in ("node","vertices_m","triangles","movements")} for p in j["patches"]],
                missing=output["audit"]["missing"])
