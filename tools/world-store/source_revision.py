# SPDX-License-Identifier: GPL-3.0-only
"""Resolve one private world-source revision from whole, uniquely owned records."""

from collections import defaultdict
from copy import deepcopy
from graphlib import CycleError, TopologicalSorter
from hashlib import sha256
import math

from world_store import encode


SCHEMA = "jh.source_revision.v1"


def _digest(value):
    return sha256(encode(value).encode()).hexdigest()


def _valid_id(value):
    return isinstance(value, str) and bool(value.strip())


def _point(point):
    return (isinstance(point, list) and len(point) in (2, 3)
            and all(type(v) in (float, int) and math.isfinite(v) for v in point)
            and abs(point[0]) <= 180 and abs(point[1]) <= 90)


def _lineage(mapping):
    if not isinstance(mapping, dict) or not all(_valid_id(w) for w in mapping):
        raise ValueError("Invalid lineage")
    result = {}
    for wid, successors in sorted(mapping.items()):
        if (not isinstance(successors, list) or not all(_valid_id(w) for w in successors)
                or len(set(successors)) != len(successors)):
            raise ValueError(f"Invalid successors of {wid}")
        result[wid] = sorted(successors)
    try:
        TopologicalSorter(result).prepare()
    except CycleError as exc:
        raise ValueError("Cycle in source lineage") from exc
    return result


def _boundaries(owners, inputs):
    """Use verified references only. Shared points do not authorize turns."""
    visits = defaultdict(list)
    for wid, record in owners.items():
        refs = record.get("node_ids")
        if refs is None:
            continue
        kind, paths = record["kind"], record["paths"]
        if (kind not in ("street", "railway") or not isinstance(refs, list)
                or len(paths) != 1 or not isinstance(paths[0], list) or len(refs) != len(paths[0])):
            raise ValueError(f"Invalid node references for {wid}")
        for i, ref in enumerate(refs):
            if ref is None:
                continue
            if not ((type(ref) is int and ref > 0) or _valid_id(ref)):
                raise ValueError(f"Invalid node reference for {wid}")
            visits[f"{kind}:{ref}"].append([wid, i])

    boundaries, links = {}, defaultdict(list)
    for key, members in sorted(visits.items()):
        participants = sorted({wid for wid, _ in members})
        if len(participants) < 2:
            continue
        first, index = members[0]
        point = owners[first]["paths"][0][index]
        if not _point(point) or any(owners[w]["paths"][0][i] != point for w, i in members):
            raise ValueError(f"Conflicting source coordinates at {key}")
        base = _digest([key, members, [inputs[wid] for wid in participants]])
        boundaries[key] = dict(at=list(point), members=members, base=base)
        for wid in participants:
            links[wid].append(key)
    return boundaries, links


def _target(wid, owners, lineage):
    if not _valid_id(wid):
        raise ValueError("Missing target ID")
    if wid in lineage:
        raise ValueError(f"Retired target {wid}, review replacement IDs {lineage[wid]}")
    if wid not in owners:
        raise ValueError(f"Missing target {wid}")
    record = owners[wid]
    if record.get("identity_review") or record.get("alternatives"):
        raise ValueError(f"Ambiguous identity for {wid}")


def _approved(edits, owners, inputs, lineage, boundaries):
    """Check the entire overlay against unedited evidence before resolving any object."""
    accepted = {}
    for edit in edits:
        if not isinstance(edit, dict) or edit.get("approved") is not True:
            raise ValueError("Expected an approved source edit")
        wid = edit.get("world_id")
        _target(wid, owners, lineage)
        if wid in accepted:
            raise ValueError(f"Duplicate edit for {wid}")
        if edit.get("base") != inputs[wid]:
            raise ValueError(f"Stale edit for {wid}")
        attrs = edit.get("attrs", {})
        allowed = {"world_id", "base", "approved", "attrs", "locked", "boundary", "author", "reason"}
        if (set(edit) - allowed or type(edit.get("locked", False)) is not bool
                or not isinstance(attrs, dict) or not all(_valid_id(k) for k in attrs)
                or any(type(val) not in (bool, float, int, str) for val in attrs.values())
                or any(not _valid_id(edit[k]) for k in ("author", "reason") if k in edit)
                or not (attrs or edit.get("locked") or "boundary" in edit)):
            raise ValueError(f"Invalid edit for {wid}")
        accepted[wid] = deepcopy(edit)

    for wid, edit in sorted(accepted.items()):
        if "boundary" not in edit:
            continue
        move = edit["boundary"]
        if (not isinstance(move, dict) or set(move) != {"id", "base", "at"}
                or not _valid_id(move["id"]) or not _point(move["at"])):
            raise ValueError(f"Invalid boundary edit for {wid}")
        key = move["id"]
        seam = boundaries.get(key)
        if not seam or move["base"] != seam["base"]:
            raise ValueError(f"Stale boundary edit for {key}")
        if "edited_by" in seam or len(move["at"]) != len(seam["at"]):
            raise ValueError(f"Duplicate edit or incompatible dimensions at {key}")
        participants = {owner for owner, _ in seam["members"]}
        if wid not in participants:
            raise ValueError(f"Unrelated boundary {key} for {wid}")
        for other in sorted(participants - {wid}):
            _target(other, owners, lineage)
            if accepted.get(other, {}).get("locked"):
                raise ValueError(f"Boundary {key} would move locked neighbor {other}")
        seam.update(at=list(move["at"]), edited_by=wid)
    return accepted


def _resolve(source, edit, joins, boundaries):
    record = deepcopy(source)
    record["attrs"].update(edit.get("attrs", {}))
    if "fields" in record:
        for name in edit.get("attrs", {}):
            record["fields"][name] = dict(state="authored", approved=True)
    if not joins:
        return record
    path = record["paths"][0]
    changed = set()
    for key in joins:
        seam = boundaries[key]
        if "edited_by" not in seam:
            continue
        for wid, i in seam["members"]:
            if wid == record["world_id"]:
                path[i] = list(seam["at"])
                changed.add(i)
    if changed and "paths" in record.get("fields", {}):
        record["fields"]["paths"] = dict(state="authored", approved=True)
    for i in changed:
        if any(path[i][:2] == path[j][:2] for j in (i-1, i+1) if 0 <= j < len(path)):
            raise ValueError(f"Collapsed segment in {record['world_id']}")
    return record


def _order(owners):
    graph = {}
    for wid, source in owners.items():
        deps = source.get("depends_on", [])
        if not isinstance(deps, list) or any(not _valid_id(d) or d not in owners for d in deps):
            raise ValueError(f"Unknown dependency of {wid}")
        graph[wid] = sorted(set(deps))
    try:
        return graph, list(TopologicalSorter(graph).static_order())
    except CycleError as exc:
        raise ValueError("Cycle in source dependencies") from exc


def build(records, edits=None, previous=None, lineage=None):
    """Omit edits to retain the previous overlay. Supply a complete list to replace it.

    Omit lineage to keep the previous retired-ID mapping.
    Inputs are normalized source records, before profiles and derived geometry.
    Each one may declare directed depends_on IDs. Verified node_ids on roads and
    railways create local shared-point dependencies, never a transitive road graph.
    """
    if previous is not None:
        if (not isinstance(previous, dict) or previous.get("schema") != SCHEMA
                or previous.get("revision") != _digest({k: v for k, v in previous.items()
                                                        if k not in ("revision", "stats")})):
            raise ValueError("Damaged or incompatible previous source revision")
    prior = previous or {}
    if edits is None:
        edits = prior.get("edits", [])
    if not isinstance(edits, (list, tuple)):
        raise ValueError("Expected a list of edits")
    sources = {}
    for record in records:
        if (not isinstance(record, dict) or not _valid_id(record.get("world_id"))
                or not _valid_id(record.get("kind")) or not isinstance(record.get("paths"), list)
                or not isinstance(record.get("attrs"), dict)
                or not isinstance(record.get("fields", {}), dict)):
            raise ValueError("Invalid source owner")
        wid = record["world_id"]
        if wid in sources:
            raise ValueError(f"Duplicate source owner {wid}")
        sources[wid] = record
    owners = dict(sorted(sources.items()))
    inputs = {wid: _digest(record) for wid, record in owners.items()}
    boundaries, links = _boundaries(owners, inputs)
    lineage = _lineage(prior.get("lineage", {}) if lineage is None else lineage)
    accepted = _approved(edits, owners, inputs, lineage, boundaries)
    direct, order = _order(owners)

    # Each boundary depends on all of its original participants and their edits.
    # This invalidates both sides of a join without traversing every connected road.
    joins = {key: _digest([seam, [accepted.get(w) for w, _ in seam["members"]]])
             for key, seam in boundaries.items()}
    dependencies, objects = {}, {}
    reused = 0
    for wid in order:
        edit = accepted.get(wid, {})
        stamp = _digest([SCHEMA, inputs[wid], edit, [joins[key] for key in links[wid]],
                         [dependencies[d]["stamp"] for d in direct[wid]]])
        dep = dict(stamp=stamp, depends_on=direct[wid], boundaries=links[wid])
        dependencies[wid] = dep
        if prior.get("dependencies", {}).get(wid) == dep:
            objects[wid] = prior["objects"][wid]
            reused += 1
        else:
            objects[wid] = _resolve(owners[wid], edit, links[wid], boundaries)
    result = dict(schema=SCHEMA, inputs=inputs, dependencies=dependencies, boundaries=boundaries,
                  lineage=lineage, edits=[accepted[w] for w in sorted(accepted)], objects=objects)
    stats = dict(rebuilt=len(objects)-reused, reused=reused,
                 removed=len(prior.get("objects", {}).keys() - owners.keys()))
    return dict(result, revision=_digest(result), stats=stats)
