# SPDX-License-Identifier: GPL-3.0-only
"""Review directed road connections and OSM turn relations in a small selection."""

from collections import defaultdict
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time
from urllib.parse import urlencode

import acquire
import context_layers
from world_store import encode


SOURCE = "osm-turns"
RULES = {"no_right_turn", "no_left_turn", "no_straight_on", "no_u_turn",
         "only_right_turn", "only_left_turn", "only_straight_on", "no_entry", "no_exit"}


def read(data):
    if "remark" in data:
        raise ValueError("Incomplete restriction response")
    rows = []
    for item in data["elements"]:
        tags = item["tags"]
        members = [(m["type"], int(m["ref"]), m["role"]) for m in item["members"]]
        rule = next((tags[k] for k in ("restriction:motorcar", "restriction:motor_vehicle",
                                        "restriction:vehicle", "restriction") if k in tags), "")
        rows.append(dict(id=int(item["id"]), rule=rule, members=members,
                         qualified=bool(tags.get("except")) or any("conditional" in k for k in tags)))
    return rows, data["osm3s"]["timestamp_osm_base"]


def load(root, bbox, progress, online):
    progress("Checking turn restrictions")
    w, s, e, n = bbox
    with closing(context_layers.connect(root)) as db:
        match = db.execute("""SELECT version,data,digest FROM windows
            WHERE source=? AND w<=? AND s<=? AND e>=? AND n>=?
            ORDER BY (e-w)*(n-s), fetched DESC LIMIT 1""", (SOURCE, *bbox)).fetchone()
        if match:
            version, data, digest = match
            if sha256(data.encode()).hexdigest() != digest:
                raise ValueError("Damaged restriction snapshot")
            rows = json.loads(data)
        elif online:
            query = (f"[out:json][timeout:20][bbox:{s:.7f},{w:.7f},{n:.7f},{e:.7f}];"
                     'rel["type"="restriction"];out body;')
            with TemporaryDirectory() as tmp:
                path = Path(tmp)/"turns"
                acquire._Downloads().get(acquire.OVERPASS+"?"+urlencode({"data": query}), path, 4*acquire.MIB)
                rows, version = read(json.loads(path.read_bytes()))
            data = encode(rows)
            digest = sha256(data.encode()).hexdigest()
            with db:
                db.execute("INSERT OR REPLACE INTO windows VALUES(?,?,?,?,?,?,?,?,?)",
                           (SOURCE, *bbox, version, time(), data, digest))
        else:
            return None, {}
    return rows, {SOURCE: dict(url=acquire.OVERPASS, publisher="OpenStreetMap contributors",
                               version=version, sha256=digest, license="ODbL-1.0",
                               credit="© OpenStreetMap contributors · ODbL 1.0 · "
                                      + acquire.OSM_TERMS + " · selected turn relations")}


def allowed(edge):
    return (edge["verified"] and not edge.get("conditional") and edge["access"] in ("open", "unknown")
            and edge["direction"] in ("both", "forward", "reverse"))


def build(graph, features, relations):
    """A movement requires a shared graph node and compatible direction. Never join XY crossings."""
    nodes = {n["id"]: n for n in graph["nodes"]}
    osm = {n["osm_id"]: n["id"] for n in nodes.values() if n.get("osm_id") is not None}
    roads, incoming, outgoing = {}, defaultdict(list), defaultdict(list)
    for edge in graph["edges"]:
        f = features[edge["feature"]]
        ref = f["id"].rsplit("/", 1)[-1]
        way = int(ref) if ref.isdecimal() else None
        roads[edge["id"]] = way
        edge["eligible"] = allowed(edge)
        if not edge["eligible"]:
            continue
        a, b = edge["a"], edge["b"]
        if edge["direction"] != "reverse":
            incoming[b].append(edge)
            outgoing[a].append(edge)
        if edge["direction"] != "forward":
            incoming[a].append(edge)
            outgoing[b].append(edge)
    known = set(roads.values())
    rules, relevant = defaultdict(list), {}
    via_entries = defaultdict(list)
    for r in relations or []:
        ends = defaultdict(list)
        for kind, ref, role in r["members"]:
            ends[role, kind].append(ref)
        origins, targets = ends["from", "way"], ends["to", "way"]
        via = ends["via", "node"]
        if not set(origins+targets).intersection(known):
            continue
        relevant[r["id"]] = r
        if ends["via", "way"]:
            # A via-way constraint needs more history than one previous edge.
            # Withhold entry into its via ways and report the relation for review.
            for way in origins:
                via_entries[way].append((r["id"], ends["via", "way"]))
        if len(via) != 1 or via[0] not in osm or ends["via", "way"] or not origins or not targets:
            continue
        node = osm[via[0]]
        for way in origins:
            rules[node, way].append((r, targets))

    transitions, decisions, applied = [], [], set()
    for key in sorted(incoming):
        node = nodes[key]
        if node.get("grade_conflict") or node.get("position_conflict") or node["kind"] == "boundary":
            continue
        for before in incoming[key]:
            way = roads[before["id"]]
            for after in outgoing[key]:
                if before["id"] == after["id"]:
                    continue
                other = roads[after["id"]]
                denied = [rid for rid, via in via_entries[way] if other in via]
                for record, targets in rules[key, way]:
                    rule, rid = record["rule"], record["id"]
                    if record["qualified"] or rule not in RULES:
                        denied.append(rid)
                        continue
                    applied.add(rid)
                    # Changing to the opposite direction on the same edge is already excluded.
                    if rule == "no_u_turn" and targets == [way]:
                        continue
                    if (other in targets) == rule.startswith("no_"):
                        denied.append(rid)
                link = [key, before["id"], after["id"]]
                if denied:
                    decisions.append(link+[sorted(set(denied))])
                else:
                    transitions.append(link)
    graph["movements"] = transitions
    graph["turns"] = dict(available=relations is not None, applied=sorted(applied),
                          blocked=decisions, unresolved=sorted(set(relevant)-applied),
                          outside=len(relations or [])-len(relevant), rules=list(relevant.values()))
    graph["stats"].update(movements=len(transitions), blocked=len(decisions), rules=len(applied),
                          eligible=sum(e["eligible"] for e in graph["edges"]))
