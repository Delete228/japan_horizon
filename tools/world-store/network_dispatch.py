# SPDX-License-Identifier: GPL-3.0-only
"""Private reconstruction work. A Codex handoff only enqueues the task."""

from contextlib import closing, contextmanager
from hashlib import sha256
import json
import math
from pathlib import Path
import secrets
import sqlite3
import time


LANES = ("qwen", "codex")
STATES = (*LANES, "claimed", "solved", "blocked")


def _text(value):
    if not isinstance(value, str) or not value.strip() or "\0" in value:
        raise ValueError("Expected a nonempty dispatch identifier")
    return value


def _body(value):
    if not isinstance(value, dict) or not value:
        raise ValueError("Expected a nonempty dispatch record")
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, OverflowError, RecursionError) as exc:
        raise ValueError("Invalid dispatch record") from exc


def _expiry(now, ttl):
    try:
        if type(ttl) in (float, int) and now + ttl > now and math.isfinite(now + ttl):
            return now + ttl
    except OverflowError:
        pass
    raise ValueError("Expected a positive lease duration in seconds")


def _digest(token):
    return sha256(_text(token).encode()).digest()


def _where(run, state, revision, task_id=None):
    if state is not None and state not in STATES:
        raise ValueError("Invalid dispatch state")
    filters = dict(run=run, state=state, revision=revision, id=task_id)
    values = {k: _text(v) for k, v in filters.items() if v is not None}
    return " AND ".join(f"t.{k}=:{k}" for k in values) or "1", values


class Queue:
    """Share one serial Qwen lane and independent manual leases across all runs.

    Each method has a short transaction. Never hold the database lock while a
    worker calls a model or evaluates a patch. Deadlines use Unix time so that
    a new process can recover abandoned tasks. Only claim returns a lease token.
    """

    def __init__(self, root):
        self.path = Path(root) / "network" / "v1" / "dispatch" / "queue.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with closing(sqlite3.connect(self.path, timeout=30)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS tasks(
                    id TEXT PRIMARY KEY, run TEXT NOT NULL, revision TEXT NOT NULL,
                    kind TEXT NOT NULL, priority INTEGER NOT NULL, payload TEXT NOT NULL,
                    state TEXT DEFAULT 'qwen', lane TEXT DEFAULT 'qwen',
                    owner TEXT, lease BLOB, expires REAL,
                    attempts INTEGER DEFAULT 0, updated REAL NOT NULL);
                CREATE UNIQUE INDEX IF NOT EXISTS serial_qwen ON tasks(lane)
                    WHERE lane='qwen' AND state='claimed';
                CREATE INDEX IF NOT EXISTS ready ON tasks(state, priority DESC, id);
                CREATE INDEX IF NOT EXISTS by_run ON tasks(run, revision, state);
                CREATE TABLE IF NOT EXISTS events(
                    seq INTEGER PRIMARY KEY, task TEXT NOT NULL, at REAL NOT NULL,
                    lane TEXT NOT NULL, owner TEXT NOT NULL, action TEXT NOT NULL,
                    body TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS by_task ON events(task, seq);
            """)

    @contextmanager
    def _transaction(self):
        with closing(sqlite3.connect(self.path, timeout=30)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE")
            now = time.time()
            db.execute("""UPDATE tasks SET state=lane, owner=NULL, lease=NULL, expires=NULL, updated=?
                          WHERE state='claimed' AND expires<=?""", (now, now))
            yield db, now

    def seed(self, run, revision, tasks):
        """Insert immutable inputs atomically. Reseeding never resets work."""
        _text(run)
        _text(revision)
        added = 0
        with self._transaction() as (db, now):
            for task in tasks:
                body = _body(task)
                key = _text(task.get("id"))
                kind = _text(task.get("kind"))
                priority = task.get("priority")
                if type(priority) is not int or not -(2**63) <= priority < 2**63:
                    raise ValueError("Invalid task priority")
                old = db.execute("SELECT run, revision, payload FROM tasks WHERE id=?", (key,)).fetchone()
                if old:
                    if tuple(old) != (run, revision, body):
                        raise ValueError("Task ID already bound to a different input")
                    continue
                db.execute("""INSERT INTO tasks(id, run, revision, kind, priority, payload, updated)
                              VALUES(?,?,?,?,?,?,?)""", (key, run, revision, kind, priority, body, now))
                added += 1
        return added

    @staticmethod
    def _rows(db, where, params):
        records = {}
        for row in db.execute(f"""SELECT id, run, revision, kind, priority, payload, state, lane,
                                         owner, expires, attempts, updated FROM tasks t
                                  WHERE {where} ORDER BY priority DESC, id""", params):
            records[row["id"]] = dict(row, payload=json.loads(row["payload"]), history=[])
        for row in db.execute(f"""SELECT e.task, e.body FROM tasks t JOIN events e ON e.task=t.id
                                  WHERE {where} ORDER BY e.seq""", params):
            records[row["task"]]["history"].append(json.loads(row["body"]))
        return list(records.values())

    @classmethod
    def snapshot(cls, root, run, revision):
        """Poll a pinned generation without creating a database or recovering leases."""
        path = Path(root) / "network" / "v1" / "dispatch" / "queue.sqlite3"
        if not path.is_file():
            return []
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN")
            rows = cls._rows(db, *_where(_text(run), None, _text(revision)))
            now = time.time()
            for row in rows:
                if row["state"] == "claimed" and row["expires"] <= now:
                    row.update(state=row["lane"], owner=None, expires=None)
            return rows

    def list(self, run=None, state=None, revision=None):
        with self._transaction() as (db, _):
            return self._rows(db, *_where(run, state, revision))

    def get(self, id):
        with self._transaction() as (db, _):
            rows = self._rows(db, "t.id=?", (_text(id),))
            if not rows:
                raise ValueError("Unknown dispatch task")
            return rows[0]

    def claim(self, lane, owner, run=None, revision=None, task_id=None, ttl=900):
        """Take the highest priority matching task or return None if busy or empty."""
        if lane not in LANES:
            raise ValueError("Invalid dispatch lane")
        _text(owner)
        where, params = _where(run, lane, revision, task_id)
        with self._transaction() as (db, now):
            expires = _expiry(now, ttl)
            if lane == "qwen" and db.execute(
                    "SELECT 1 FROM tasks WHERE lane='qwen' AND state='claimed'").fetchone():
                return None
            task = db.execute(f"""SELECT id FROM tasks t WHERE {where}
                                  ORDER BY priority DESC, id LIMIT 1""", params).fetchone()
            if not task:
                return None
            token = secrets.token_urlsafe(32)
            db.execute("""UPDATE tasks SET state='claimed', owner=?, lease=?, expires=?,
                          attempts=attempts+1, updated=? WHERE id=?""",
                       (owner, _digest(token), expires, now, task["id"]))
            row, = self._rows(db, "t.id=?", (task["id"],))
            return dict(row, token=token)

    @staticmethod
    def _owned(db, id, token):
        row = db.execute("""SELECT lane, owner FROM tasks
                            WHERE id=? AND state='claimed' AND lease=?""",
                         (_text(id), _digest(token))).fetchone()
        if not row:
            raise ValueError("Missing, stale or expired task lease")
        return row

    def renew(self, id, token, ttl=900):
        with self._transaction() as (db, now):
            self._owned(db, id, token)
            expires = _expiry(now, ttl)
            db.execute("UPDATE tasks SET expires=?, updated=? WHERE id=?", (expires, now, id))
            return expires

    def _record(self, id, token, event, state):
        body = _body(event)
        if _text(token) in body:
            raise ValueError("Lease token in dispatch event")
        with self._transaction() as (db, now):
            lane, owner = self._owned(db, id, token)
            db.execute("""INSERT INTO events(task, at, lane, owner, action, body)
                          VALUES(?,?,?,?,?,?)""", (id, now, lane, owner, state or "note", body))
            if state is None:
                db.execute("UPDATE tasks SET updated=? WHERE id=?", (now, id))
                return
            if state != "solved" and (lane, state) not in (("qwen", "codex"), ("codex", "blocked")):
                raise ValueError("Invalid dispatch handoff")
            destination = "codex" if state == "codex" else lane
            db.execute("""UPDATE tasks SET state=?, lane=?, owner=NULL, lease=NULL,
                          expires=NULL, updated=? WHERE id=?""", (state, destination, now, id))

    def note_many(self, id, token, events):
        """Commit a complete validated edit set with one lease check."""
        bodies = [_body(event) for event in events]
        if not bodies or any(_text(token) in body for body in bodies):
            raise ValueError("Invalid dispatch events")
        with self._transaction() as (db, now):
            lane, owner = self._owned(db, id, token)
            db.executemany("""INSERT INTO events(task, at, lane, owner, action, body)
                              VALUES(?,?,?,?,?,?)""",
                           [(id,now,lane,owner,"note",body) for body in bodies])
            db.execute("UPDATE tasks SET updated=? WHERE id=?", (now,id))

    def note(self, id, token, event):
        self._record(id, token, event, None)

    def finish(self, id, token, state, event):
        """Record a validated result or the reason to escalate or block, in one commit."""
        if state not in ("solved", "codex", "blocked"):
            raise ValueError("Invalid dispatch outcome")
        self._record(id, token, event, state)

    def release(self, id, token):
        with self._transaction() as (db, now):
            self._owned(db, id, token)
            db.execute("""UPDATE tasks SET state=lane, owner=NULL, lease=NULL,
                          expires=NULL, updated=? WHERE id=?""", (now, id))

    def requeue(self, id, lane):
        """Explicit operator action. Keep all earlier attempts and never steal a lease."""
        if lane not in LANES:
            raise ValueError("Invalid dispatch lane")
        with self._transaction() as (db, now):
            changed = db.execute("""UPDATE tasks SET state=?, lane=?, updated=?
                                    WHERE id=? AND state!='claimed'""", (lane, lane, now, _text(id)))
            if not changed.rowcount:
                raise ValueError("Unknown or claimed dispatch task")
