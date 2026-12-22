# SPDX-License-Identifier: GPL-3.0-only
"""Explicit, append-only split and merge decisions in the private identity registry."""

from contextlib import closing
from hashlib import sha256
import json
import sqlite3

from world_store import encode


def _event(change):
    if (not isinstance(change, dict) or set(change) != {"before", "after", "approved", "reason"}
            or change["approved"] is not True or not isinstance(change["reason"], str)
            or not change["reason"].strip()):
        raise ValueError("Expected an approved identity change with before, after and reason")
    before, after = change["before"], change["after"]
    for group in (before, after):
        if (not isinstance(group, list) or not all(isinstance(i, str) and i for i in group)
                or len(set(group)) != len(group)):
            raise ValueError("Expected distinct world IDs")
    if (min(len(before), len(after)) != 1 or max(len(before), len(after)) < 2
            or set(before).intersection(after)):
        raise ValueError("Use one split or one merge with fresh successor IDs")
    return dict(change, before=sorted(before), after=sorted(after))


def _events(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='source_lineage'").fetchone():
        return []
    result = []
    for digest, data in db.execute("SELECT digest,data FROM source_lineage ORDER BY rowid"):
        if sha256(data.encode()).hexdigest() != digest:
            raise ValueError("Damaged identity change")
        result.append(_event(json.loads(data)))
    return result


def mappings(events):
    """Follow one step only. An old edit must never migrate automatically."""
    return {old: event["after"] for event in events for old in event["before"]}


def history(root):
    path = root / "identities.sqlite3"
    if not path.exists():
        return []
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        return _events(db)


def register(root, change):
    """Record lineage without rebinding original observations or changing older snapshots."""
    event = _event(change)
    data = encode(event)
    digest = sha256(data.encode()).hexdigest()
    uri = (root / "identities.sqlite3").as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS source_lineage (digest TEXT PRIMARY KEY, data TEXT NOT NULL)")
        events = _events(db)
        if event in events:
            return digest
        retired = mappings(events)
        created = {i for e in events for i in e["after"]}
        for wid in event["before"] + event["after"]:
            if not db.execute("SELECT 1 FROM bindings WHERE world_id=? LIMIT 1", (wid,)).fetchone():
                raise ValueError("Unknown world ID " + wid)
            if wid in retired or (wid in event["after"] and wid in created):
                raise ValueError("Conflicting identity change for " + wid)
        db.execute("INSERT INTO source_lineage VALUES(?,?)", (digest, data))
    return digest
