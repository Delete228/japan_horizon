# SPDX-License-Identifier: GPL-3.0-only
"""Freeze saved survey evidence, retaining complete catalog features and original height references."""

from collections import defaultdict
from contextlib import closing
from hashlib import sha256
import json

import production
import registry
import roadgraph
import source_coverage
import world_store
from world_store import encode


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def selections(root, windows=(), run=None):
    """Read the exact requested snapshots, independently of UI and review state."""
    keys = set(windows)
    if run:
        state = production.load(root, run)
        base = production.folder(root, run)
        tiles = {t["window"]: t for t in state["tiles"]}
        if len(tiles) != len(state["tiles"]):
            raise ValueError("Duplicate source window in run")
        if state.get("result"):
            published = production.read(base, state["result"])
            if published["sources"] != {k: t.get("source") for k, t in tiles.items()}:
                raise ValueError("Stale run sources")
        for key in sorted(keys or tiles):
            if key not in tiles or tiles[key].get("status") != "ready":
                raise ValueError("Missing or unfinished tile " + key)
            yield production.tile_data(base, tiles[key])
    else:
        if not keys:
            keys = {row["window"] for row in registry.recent(root, limit=-1)}
        if not keys:
            raise ValueError("No saved selections")
        for key in sorted(keys):
            yield registry.restore(root, key, False)


def inventory(data, blocked=()):
    sources = data["sources"]
    rows = source_coverage.report(data, blocked=blocked)
    for row in rows:
        row["revisions"] = {key: digest(sources[key]) for key in row["sources"] if key in sources}
    return dict(window=data["window"], bbox=data["bbox"], layers=rows)


def _catalog_paths(db, f, source):
    # The viewer drops entire subpaths outside its rectangle, even in one building.
    key, _, native = f["id"].partition("/")
    row = db.execute("""SELECT f.kind, f.paths, s.digest FROM features f JOIN sources s
                       ON f.source=s.key WHERE f.source=? AND f.id=?""", (key, native)).fetchone()
    if not row or row[0] != f["kind"] or row[2] != source.get("sha256"):
        raise ValueError("No matching catalog revision for " + f["id"])
    full = json.loads(row[1])
    if key != f["source"] or len(full) < len(f["paths"]):
        raise ValueError("Invalid catalog subset for " + f["id"])
    if len(full) != len(f["paths"]):
        rings = {encode(path) for path in full}
        if not all(encode(path) in rings for path in f["paths"]):
            raise ValueError("Conflicting catalog geometry for " + f["id"])
    elif full != f["paths"]:
        raise ValueError("Changed catalog geometry for " + f["id"])
    return full


def freeze(root, data):
    """Keep the evidence needed for replay. Omit UI state and generated environment meshes."""
    sources = data["sources"]
    features = data["features"]
    if len({f["world_id"] for f in features}) != len(features):
        raise ValueError("Duplicate world ID in a saved selection")
    # read_ways also fills routing tags for the viewer. Recover only the verified node IDs.
    ways = [dict(f, attrs={}) for f in features if f["kind"] in ("street", "railway")]
    refs, notices = {}, []
    for kind in ("street", "railway"):
        ids, warnings = roadgraph.read_ways(root, ways, kind=kind)
        refs.update(ids)
        notices.extend(warnings)
    fields = ("world_id", "source_key", "source", "id", "kind", "paths", "attrs", "profile",
              "evidence", "derived_from", "conflicts", "outline", "alternatives",
              "identity_review", "within", "ambiguous", "surfaces")
    sites = {site["owner"]: site for site in (data.get("environment") or {}).get("buildings", [])
             if site.get("owner")}
    observations = []
    restored = 0
    with closing(world_store.connect(root)) as db:
        db.execute("BEGIN")
        for f in features:
            obs = {k: f[k] for k in fields if k in f}
            source = sources[f["source"]]
            if source.get("format") in ("citygml", "rail-reference", "overpass"):
                full = _catalog_paths(db, f, source)
                restored += len(full) - len(obs["paths"])
                obs["paths"] = full
            if f["id"] in refs:
                obs["node_ids"] = refs[f["id"]]
            design = f.get("design")
            if design:
                obs["proposals"] = {}
                for field, key in (("lanes", "lanes_source"), ("width_m", "width_source")):
                    method = design.get(key)
                    value = design.get(field)
                    state = ("unknown" if value is None else "observed" if method == "osm"
                             else "derived" if method == "plateau" else "estimated")
                    obs["proposals"][field] = dict(value=value, method=method, state=state)
            site = sites.get(f["world_id"])
            if site and site.get("record"):
                # Keep pilot suggestions distinct from surveyed building attributes.
                obs["proposals"] = {}
                for field in ("style", "district", "era", "build"):
                    if field in site["record"]:
                        value = site["record"][field]
                        evidence = site.get("evidence", {}).get(field, [])
                        states = {e["state"] for e in evidence}
                        state = "unknown" if value in (None, "unknown") else "generated"
                        if states == {"reported"}:
                            state = "observed"
                        elif states == {"derived"}:
                            state = "derived"
                        obs["proposals"][field] = dict(value=value, state=state, evidence=evidence)
            observations.append(obs)
    bad_refs = sorted({node["osm_id"] for node in data.get("graph", {}).get("nodes", [])
                       if node.get("osm_id") and (node.get("grade_conflict") or node.get("position_conflict"))})
    return dict(schema="jh.source_snapshot.v1", inventory=inventory(data), sources=sources,
                references={k: dict(crs=s.get("crs", "unspecified"),
                                    vertical=s.get("vertical", "native, conversion pending"))
                            for k, s in sources.items()},
                terrain=data.get("terrain"), features=sorted(observations, key=lambda f: f["world_id"]),
                restored_paths=restored, notices=notices, quarantined=bad_refs,
                frame=data.get("frame"), selection_digest=digest(data))


def _owner(group):
    """Prefer a shell over its secondary outline. Never splice two competing geometries."""
    group.sort(key=lambda pair: (pair[1]["kind"] == "outline", pair[0]))
    _, first = group[0]
    record = {k: first[k] for k in ("world_id", "kind", "paths", "source_key")}
    attrs, evidence, candidates = {}, {}, set()
    # A second window observing the same facts must not invalidate an author's base.
    record.update(attrs=attrs, fields=evidence)
    evidence["paths"] = dict(state="observed", source_key=first["source_key"])
    hosts = {f["within"] for _, f in group if f.get("within")}
    if len(hosts) == 1:
        record["within"] = next(iter(hosts))
    elif hosts:
        record["identity_review"] = True
    conflicts = set()
    for _, obs in group:
        if obs.get("identity_review") or obs.get("alternatives") or obs.get("ambiguous"):
            conflicts.add("identity")
        if obs["source_key"] != first["source_key"] or obs["kind"] != first["kind"]:
            if first.get("outline", {}).get("key") != obs["source_key"]:
                conflicts.add("identity")
            continue
        if obs["paths"] != first["paths"]:
            conflicts.add("paths")
            continue
        if obs.get("node_ids"):
            candidates.add(tuple(obs["node_ids"]))
        for k, value in obs["attrs"].items():
            if k in attrs and attrs[k] != value:
                conflicts.add(k)
            elif k not in attrs:
                attrs[k] = value
                derived = obs.get("derived_from", {}).get(k)
                state = "unknown" if value is None else ("derived" if derived else "observed")
                evidence[k] = dict(state=state, source_key=derived or obs["source_key"])
        conflicts.update(obs.get("conflicts", {}))
    if len(candidates) > 1:
        conflicts.add("node_ids")
    if conflicts:
        record["conflicts"] = sorted(conflicts)
    if conflicts.intersection(("identity", "paths", "node_ids", "bridge", "tunnel", "layer", "level")):
        record["identity_review"] = True
    elif candidates:
        record["node_ids"] = list(next(iter(candidates)))
    return record


def reconcile(snapshots):
    groups = defaultdict(list)
    invalid = set()
    bindings = defaultdict(set)
    for window, snapshot in sorted(snapshots.items()):
        invalid.update(snapshot["quarantined"])
        for obs in snapshot["features"]:
            groups[obs["world_id"]].append((window, obs))
            bindings[obs["source_key"]].add(obs["world_id"])
    owners = {wid: _owner(group) for wid, group in sorted(groups.items())}
    for ids in bindings.values():
        if len(ids) > 1:
            for wid in ids:
                owners[wid]["identity_review"] = True
                owners[wid].pop("node_ids", None)
    # Profiles belong to individual survey windows. Use only as approach hints.
    hints = {}
    for wid, group in groups.items():
        samples = [p for _, f in group for p in f.get("profile", []) if len(p) >= 3]
        if samples:
            hints[wid] = samples
    for kind in ("street", "railway"):
        roads, refs, heights = [], {}, {}
        by_node = defaultdict(list)
        for wid, record in owners.items():
            if record["kind"] == kind and "node_ids" in record:
                roads.append((wid, dict(record, id=wid)))
                refs[wid] = record["node_ids"]
                samples = defaultdict(list)
                for p in hints.get(wid, []):
                    if p[2] is not None:
                        samples[roadgraph._xy(p)].append(p[2])
                heights[wid] = {xy: zs[0] for xy, zs in samples.items()}
                for ref, point in zip(refs[wid], record["paths"][0]):
                    zs = samples.get(roadgraph._xy(point))
                    if zs:
                        by_node[ref].extend(zs)
        disputed = {ref for ref, zs in by_node.items() if max(zs)-min(zs) > roadgraph.GRADE_LIMIT_M}
        position, grade = roadgraph._conflicts(roads, refs, heights)
        bad = disputed | position | grade | (invalid if kind == "street" else set())
        for wid, _ in roads:
            if bad.intersection(refs[wid]):
                owners[wid]["node_ids"] = [None if node in bad else node for node in refs[wid]]
                owners[wid]["withheld_nodes"] = sorted(bad.intersection(refs[wid]))
    return owners, hints
