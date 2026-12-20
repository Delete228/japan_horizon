# SPDX-License-Identifier: GPL-3.0-only
"""Persistent, revision-bound review work with separate proposal and decision steps."""

from contextlib import closing, contextmanager
import json
from pathlib import Path
import secrets
import sqlite3
import time

import review_policy as policy
import review_reuse
from world_store import encode


MAX_ATTEMPTS = 3
LIMITS = dict(calls=32, tokens=16384, images=4)
STATES = ("pending", "leased", "proposed", "deferred", "accepted", "rejected", "exhausted")
MANAGED = {"status", "attempts", "lease", "expires", "answer", "note", "reason", "worker", "origin"}
WORKERS = {"opencode": "OpenCode", "qwen": "Qwen", "codex": "Codex", "mcp": "MCP", "api": "API"}
AUTOMATIC = {"rule", "qwen", "cache"}
NEIGHBOR_HOLD = "Review changed neighboring street or land objects"


class BudgetError(ValueError):
    """The next reservation would exceed a limit for this run."""


def _number(value, key, low=0, high=10**12):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"Expected an integer for {key} in [{low}, {high}]")
    return value


def _text(value, key, optional=False):
    if not isinstance(value, str) or len(value) > 1024 or not (optional or value.strip()):
        raise ValueError(f"Invalid review {key}")
    return value


def _task(item):
    if not isinstance(item, dict) or MANAGED.intersection(item):
        raise ValueError("Invalid task or reserved queue field")
    for key in ("id", "revision", "owner", "window", "code", "question"):
        _text(item.get(key), key, optional=key in ("owner", "window"))
    options = item.get("choices")
    if not isinstance(options, list) or "unknown" not in options:
        raise ValueError("Review choices must include unknown")
    for choice in options:
        _text(choice, "choice")
    if len(set(options)) != len(options):
        raise ValueError("Duplicate review choices")
    _number(item.get("priority"), "priority", -10**9, 10**9)
    if (not isinstance(item.get("facts"), dict) or type(item.get("manual", False)) is not bool
            or (item.get("photo") is not None and not isinstance(item["photo"], dict))):
        raise ValueError("Invalid review facts, manual flag or photo")
    return dict(item, photo=item.get("photo"))


def _public(row):
    if not row:
        raise ValueError("No active review task")
    body = json.loads(row["body"])
    return dict(body, status=row["status"], attempts=row["attempts"], answer=row["answer"],
                note=row["note"], reason=row["reason"])


class Queue:
    """One run per grid. Use a fresh SQLite transaction for every operation."""

    def __init__(self, root: Path, run: str):
        self.run = _text(run, "run")
        self.root = Path(root)
        self.path = self.root / "automation" / "queue.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=30)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS budgets(
                    run TEXT PRIMARY KEY, calls INTEGER, tokens INTEGER, images INTEGER,
                    used_calls INTEGER DEFAULT 0, used_tokens INTEGER DEFAULT 0, used_images INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS tasks(
                    run TEXT, id TEXT, revision TEXT, body TEXT, priority INTEGER, manual INTEGER,
                    active INTEGER DEFAULT 1, status TEXT DEFAULT 'pending', attempts INTEGER DEFAULT 0,
                    lease TEXT UNIQUE, expires REAL, worker TEXT, tokens INTEGER DEFAULT 0, images INTEGER DEFAULT 0,
                    answer TEXT, note TEXT DEFAULT '', reason TEXT DEFAULT '', PRIMARY KEY(run,id,revision));
                CREATE UNIQUE INDEX IF NOT EXISTS current_task ON tasks(run,id) WHERE active=1;
                CREATE INDEX IF NOT EXISTS identical_task ON tasks(id,revision,status);
                CREATE INDEX IF NOT EXISTS dispatch ON tasks(run,status,active,priority DESC,attempts,id);
                CREATE TABLE IF NOT EXISTS events(
                    seq INTEGER PRIMARY KEY, run TEXT, id TEXT, revision TEXT, at REAL, event TEXT, detail TEXT);
                CREATE INDEX IF NOT EXISTS log_by_task ON events(run,id,seq);
            """)
            db.execute("INSERT OR IGNORE INTO budgets(run,calls,tokens,images) VALUES(?,?,?,?)",
                       (run, LIMITS["calls"], LIMITS["tokens"], LIMITS["images"]))

    @contextmanager
    def _transaction(self):
        with closing(sqlite3.connect(self.path, timeout=30)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE")
            stale = db.execute("SELECT * FROM tasks WHERE run=? AND status='leased' AND expires<=?",
                               (self.run, time.time())).fetchall()
            for row in stale:
                self._settle(db, row, "expired")
            yield db

    def _event(self, db, row, event, **detail):
        db.execute("INSERT INTO events(run,id,revision,at,event,detail) VALUES(?,?,?,?,?,?)",
                   (self.run, row["id"], row["revision"], time.time(), event, encode(detail)))

    def _row(self, db, task_id):
        return db.execute("SELECT * FROM tasks WHERE run=? AND id=? AND active=1",
                          (self.run, task_id)).fetchone()

    def _conflict(self, db, item):
        reason = "Conflicting or vetoed prior decision requires explicit review"
        db.execute("""UPDATE tasks SET status='deferred',reason=?
                      WHERE run=? AND id=? AND revision=?""", (reason, self.run, item["id"], item["revision"]))
        self._event(db, item, "decision_conflict", reason=reason)

    def _suggest(self, db, item, disabled, profile):
        """Local rules and cache hits are proposals. Production still validates each one."""
        if item.get("manual"):
            if "suggestion" in item:
                raise ValueError("Invalid dimension rule proposal")
            return
        facade = policy.facade(item)
        cached = review_reuse.match(db, self.run, item, profile)
        if cached == review_reuse.CONFLICT:
            self._conflict(db, item)
            return
        answer, event, detail = None, "rule", {}
        if "suggestion" in item:
            answer = item["suggestion"]
            if (item["code"] not in ("floors", "height_m")
                    or answer not in ("survey", "outline") or answer not in item["choices"]):
                raise ValueError("Invalid dimension rule proposal")
            note = "Local dimension check. Verify against independent evidence."
        elif facade and facade[0] not in disabled:
            kind, answer = facade
            detail = dict(version=policy.FACADE_RULE, category=kind)
            note = "Local facade check based on frontage and known floors."
        if cached and cached.held:
            # Preserve the reason, without promoting a previously unsupported use to a proposal.
            db.execute("""UPDATE tasks SET status='deferred',reason=?
                          WHERE run=? AND id=? AND revision=?""",
                       (policy.USE_CONFLICT, self.run, item["id"], item["revision"]))
            self._event(db, item, "cached_hold", submission_seq=cached.seq, reason=policy.USE_CONFLICT)
            return
        if cached and cached.answer == "unknown" and answer is None:
            reason = "Qwen previously abstained on this evidence. Retry for a new assessment."
            db.execute("""UPDATE tasks SET status='deferred',answer='unknown',reason=?
                          WHERE run=? AND id=? AND revision=?""", (reason, self.run, item["id"], item["revision"]))
            self._event(db, item, "cached_unknown", answer="unknown", submission_seq=cached.seq, reason=reason)
            return
        if cached and (answer is None or cached.human and cached.answer != answer):
            answer = cached.answer
            event, detail = "cached", dict(approval_seq=cached.seq)
            note = "Exact reviewed evidence. Recheck against this draft."
        if answer is None:
            return
        db.execute("""UPDATE tasks SET status='proposed',answer=?,note=?
                      WHERE run=? AND id=? AND revision=?""",
                   (answer, note, self.run, item["id"], item["revision"]))
        self._event(db, item, event, answer=answer, **detail)

    def sync(self, tasks, suggest=False):
        """Replace the inventory atomically. Exact duplicates collapse without consuming new work."""
        incoming = {}
        for raw in tasks:
            item = _task(raw)
            previous = incoming.setdefault(item["id"], item)
            if previous is not item and encode(previous) != encode(item):
                raise ValueError("Conflicting task ID in one inventory")
        profile = review_reuse.configured_profile(self.root) if suggest else None
        with self._transaction() as db:
            disabled = review_reuse.disabled_facades(db) if suggest else set()
            for row in db.execute("SELECT * FROM tasks WHERE run=? AND active=1", (self.run,)).fetchall():
                current = incoming.get(row["id"])
                if current and current["revision"] == row["revision"]:
                    continue
                if row["status"] == "leased":
                    self._settle(db, row, "superseded")
                db.execute("UPDATE tasks SET active=0 WHERE run=? AND id=?", (self.run, row["id"]))
                self._event(db, row, "retired")
            for task_id, item in incoming.items():
                key = (self.run, task_id, item["revision"])
                previous = db.execute("SELECT active,body,status,attempts FROM tasks WHERE run=? AND id=? AND revision=?",
                                      key).fetchone()
                body = encode(item)
                if previous:
                    if (suggest and previous["status"] == "pending" and not previous["attempts"]
                            and not item.get("manual") and not db.execute(
                                """SELECT 1 FROM events WHERE run=? AND id=? AND revision=?
                                   AND event='retried' LIMIT 1""", key).fetchone()):
                        # A concurrent grid can finish an identical review after the initial sync.
                        self._suggest(db, item, disabled, profile)
                    if previous["active"] and previous["body"] == body:
                        continue
                    if review_reuse.evidence(json.loads(previous["body"])) != review_reuse.evidence(item):
                        raise ValueError("Changed evidence requires a new review revision")
                    db.execute("""UPDATE tasks SET active=1,body=?,priority=?
                                  WHERE run=? AND id=? AND revision=?""", (body, item["priority"], *key))
                    if not previous["active"]:
                        self._event(db, item, "restored")
                else:
                    db.execute("INSERT INTO tasks(run,id,revision,body,priority,manual) VALUES(?,?,?,?,?,?)",
                               (*key, body, item["priority"], item.get("manual", False)))
                    self._event(db, item, "queued")
                    if suggest:
                        self._suggest(db, item, disabled, profile)
            if suggest:
                self._withdraw_stale(db, disabled, profile)
            return self._stats(db)

    def _withdraw_stale(self, db, disabled, profile):
        """Retire unaccepted predictions invalidated by a veto or profile change."""
        for task in list(self._proposals(db, (disabled, profile))):
            if task["origin"] == "vetoed":
                self._conflict(db, task)
                continue
            if task["origin"] != "stale":
                continue
            db.execute("""UPDATE tasks SET status='pending',answer=NULL,note=''
                          WHERE run=? AND id=? AND revision=?""", (self.run, task["id"], task["revision"]))
            self._event(db, task, "withdrawn", reason="Check changed rule or decision evidence")

    def _budget(self, db):
        record = db.execute("SELECT * FROM budgets WHERE run=?", (self.run,)).fetchone()
        held = db.execute("""SELECT COUNT(*) calls,COALESCE(SUM(tokens),0) tokens,COALESCE(SUM(images),0) images
                             FROM tasks WHERE run=? AND status='leased'""", (self.run,)).fetchone()
        return dict(limits={key: record[key] for key in LIMITS},
                    used={key: record["used_"+key] for key in LIMITS}, reserved=dict(held))

    def configure(self, calls=None, tokens=None, images=None):
        """Change absolute limits without resetting spent or currently reserved usage."""
        with self._transaction() as db:
            budget = self._budget(db)
            limits = budget["limits"]
            for k, value in (("calls", calls), ("tokens", tokens), ("images", images)):
                if value is not None:
                    limits[k] = _number(value, k)
            db.execute("UPDATE budgets SET calls=?,tokens=?,images=? WHERE run=?",
                       (limits["calls"], limits["tokens"], limits["images"], self.run))
            self._event(db, dict(id=None, revision=None), "configured", limits=limits)
            return self._stats(db)

    def _efficiency(self, db):
        events = dict(db.execute("SELECT event,COUNT(*) FROM events WHERE run=? GROUP BY event", (self.run,)))
        unique = db.execute("""SELECT COUNT(*) FROM (SELECT id,revision FROM events
                                WHERE run=? AND event='claimed' GROUP BY id,revision)""", (self.run,)).fetchone()[0]
        abstentions = db.execute("""SELECT COUNT(*) FROM events WHERE run=? AND event='submitted'
                                    AND json_extract(detail,'$.answer')='unknown'""", (self.run,)).fetchone()[0]
        pending = db.execute("""SELECT json_extract(body,'$.code'), COUNT(*), SUM(manual AND priority<=40)
                            FROM tasks WHERE run=? AND status='pending' AND active=1 GROUP BY 1""", (self.run,)).fetchall()
        return dict(unique_calls=unique, cache_hits=events.get("cached", 0), rule_hits=events.get("rule", 0),
                    abstentions=abstentions, cached_unknown=events.get("cached_unknown", 0), cached_holds=events.get("cached_hold", 0),
                    reversals=events.get("revoked", 0),
                    diagnostics=sum(row[2] for row in pending), by_code={row[0]:row[1] for row in pending})

    def _stats(self, db):
        counts = dict.fromkeys(STATES, 0)
        counts.update(db.execute("SELECT status,COUNT(*) FROM tasks WHERE run=? AND active=1 GROUP BY status",
                                 (self.run,)))
        manual = db.execute("""SELECT COUNT(*) FROM tasks
                              WHERE run=? AND status='pending' AND active=1 AND manual=1""", (self.run,)).fetchone()[0]
        total, waiting = db.execute("""SELECT COUNT(*),COALESCE(SUM(status IN ('pending','leased')),0)
                                      FROM tasks WHERE run=? AND active=1 AND manual=0""", (self.run,)).fetchone()
        running = db.execute("""SELECT worker,body FROM tasks WHERE run=? AND active=1 AND status='leased'
                                ORDER BY expires,id LIMIT 1""", (self.run,)).fetchone()
        active = None
        if running:
            task = json.loads(running["body"])
            worker = running["worker"]
            active = dict(window=task["window"], code=task["code"],
                          worker=worker if worker in WORKERS else "local")
        return dict(counts=counts, budget=self._budget(db), total=sum(counts.values()), manual=manual,
                    automatic=dict(total=total, processed=total-waiting), active=active,
                    efficiency=self._efficiency(db))

    def stats(self):
        with self._transaction() as db:
            return self._stats(db)

    def list(self, status=None, limit=20, offset=0, manual=None):
        if status is not None and status not in STATES:
            raise ValueError("Unknown review task status")
        if manual is not None and type(manual) is not bool:
            raise ValueError("Expected boolean manual flag")
        with self._transaction() as db:
            rows = db.execute("""SELECT * FROM tasks WHERE run=? AND active=1
                                 AND (? IS NULL OR status=?) AND (? IS NULL OR manual=?)
                                 ORDER BY priority DESC,attempts,id LIMIT ? OFFSET ?""",
                              (self.run, status, status, manual, manual,
                               _number(limit, "limit", 1), _number(offset, "offset")))
            return [_public(row) for row in rows]

    def by_window(self):
        """Compute progress for the grid without exposing answers or lease tokens."""
        counts = {}
        with self._transaction() as db:
            for row in db.execute("SELECT body,status,manual FROM tasks WHERE run=? AND active=1", (self.run,)):
                key = json.loads(row["body"])["window"]
                if key not in counts:
                    counts[key] = dict.fromkeys((*STATES, "manual", "remaining_auto"), 0)
                counts[key][row["status"]] += 1
                if row["status"] == "pending":
                    counts[key]["manual" if row["manual"] else "remaining_auto"] += 1
        return counts

    def _proposals(self, db, checks=None):
        # The latest proposal for this revision wins, including after a retry or cache restore.
        rows = db.execute("""SELECT t.*,e.event,e.detail FROM tasks t
            JOIN events e ON e.seq=(SELECT MAX(seq) FROM events WHERE run=t.run AND id=t.id
                AND revision=t.revision AND event IN ('rule','submitted','cached'))
            WHERE t.run=? AND t.status='proposed' AND t.manual=0 AND t.active=1
            ORDER BY t.id""", (self.run,))
        for row in rows:
            task = _public(row)
            detail = json.loads(row["detail"])
            answer = task["answer"]
            if answer == "unknown" or answer not in task["choices"] or detail.get("answer") != answer:
                continue
            worker = detail.get("worker")
            # A worker cannot identify itself as a local rule.
            if row["event"] == "cached":
                task["origin"] = "cache"
            elif row["event"] == "rule":
                task["origin"] = "rule"
            else:
                task["origin"] = worker if worker in WORKERS else "local"
            if checks and task["origin"] in AUTOMATIC:
                disabled, profile = checks
                prior = review_reuse.match(db, self.run, json.loads(row["body"]), profile)
                if prior == review_reuse.CONFLICT or (prior and prior.human and prior.answer != answer):
                    task["origin"] = "vetoed"
                elif task["origin"] == "cache" and (not prior or prior.held or prior.answer != answer):
                    task["origin"] = "stale"
                elif (task["origin"] == "rule" and task["code"] == "style"
                      and (detail.get("version") != policy.FACADE_RULE or detail.get("category") in disabled)):
                    task["origin"] = "stale"
            yield task

    def building_proposals(self, window):
        """Supply only unapplied choices on the owning tile, with a safe origin label."""
        proposals = {}
        with self._transaction() as db:
            for task in self._proposals(db):
                code = task["code"]
                if task["window"] != window or code not in ("use", "style", "height_m", "floors"):
                    continue
                answer = task["answer"]
                origin = task["origin"]
                value = task["facts"][answer] if code in ("height_m", "floors") else answer
                source = {"rule": "Local rule", "cache": "Reviewed evidence"}.get(origin, WORKERS.get(origin, "Local"))
                item = dict(code=code, value=value, id=task["id"], revision=task["revision"],
                            source=source, facts=task["facts"])
                proposals.setdefault(task["owner"], []).append(item)
        return proposals

    def road_observations(self, window):
        """Only report nearby image annotations. No street dimensions or graph edits."""
        result = {}
        with self._transaction() as db:
            rows = db.execute("""SELECT * FROM tasks WHERE run=? AND active=1 AND manual=0
                         AND status IN ('proposed','accepted') AND json_extract(body,'$.window')=?
                         AND json_extract(body,'$.code') IN ('road_lanes','road_surface') ORDER BY id""",
                              (self.run, window))
            for row in rows:
                task = _public(row)
                photo = task["photo"]
                value = int(task["answer"]) if task["code"] == "road_lanes" else task["answer"]
                item = dict(code=task["code"], value=value, photo_id=photo["photo_id"], distance_m=photo["distance_m"],
                            status=task["status"], id=task["id"], revision=task["revision"])
                result.setdefault(task["owner"], []).append(item)
        return result

    def recheck_neighbors(self):
        """Reopen only current proposals held by the neighbor check, after a validator update."""
        with self._transaction() as db:
            profile = review_reuse.configured_profile(self.root)
            rows = db.execute("""SELECT t.*,h.event,h.detail,s.detail AS proposal FROM tasks t
                JOIN events h ON h.seq=(SELECT MAX(seq) FROM events WHERE run=t.run AND id=t.id
                    AND revision=t.revision)
                JOIN events s ON s.seq=(SELECT MAX(seq) FROM events WHERE run=t.run AND id=t.id
                    AND revision=t.revision AND event IN ('submitted','rule','cached'))
                WHERE t.run=? AND t.active=1 AND t.manual=0 AND t.status='deferred' AND t.reason=?
                ORDER BY t.id""", (self.run, NEIGHBOR_HOLD)).fetchall()
            reopened = 0
            for row in rows:
                decision, proposal = json.loads(row["detail"]), json.loads(row["proposal"])
                origin = decision.get("origin")
                if (row["event"] != "automatic_deferred" or origin not in AUTOMATIC
                        or row["answer"] in (None, "unknown") or decision.get("answer") != row["answer"]
                        or proposal.get("answer") != row["answer"] or decision.get("reason") != NEIGHBOR_HOLD
                        or (origin == "qwen" and (not profile or proposal.get("profile") != profile))):
                    continue
                db.execute("UPDATE tasks SET status='proposed',reason='' WHERE run=? AND id=? AND active=1",
                           (self.run, row["id"]))
                self._event(db, row, "neighbor_recheck", origin=origin, answer=row["answer"])
                reopened += 1
            self._withdraw_stale(db, review_reuse.disabled_facades(db), profile)
            return reopened

    def automatic_candidates(self):
        """Return current rule and approved-worker proposals for a separate policy check."""
        with self._transaction() as db:
            checks = (review_reuse.disabled_facades(db), review_reuse.configured_profile(self.root))
            candidates = [t for t in self._proposals(db, checks) if t["origin"] in AUTOMATIC]
        return sorted(candidates, key=lambda t: (-t["priority"], t["id"]))

    def settle_automatic(self, approved, deferred):
        """Apply two batches of (id, revision, answer, reason) or roll back the entire decision."""
        with self._transaction() as db:
            # The immediate write lock holds from the eligibility check through the last event.
            checks = (review_reuse.disabled_facades(db), review_reuse.configured_profile(self.root))
            current = {t["id"]: t for t in self._proposals(db, checks) if t["origin"] in AUTOMATIC}
            for batch, status, event in ((approved, "accepted", "automatic_approved"),
                                         (deferred, "deferred", "automatic_deferred")):
                for decision in batch:
                    if not isinstance(decision, (tuple, list)) or len(decision) != 4:
                        raise ValueError("Expected a task ID, revision, answer and reason")
                    task_id, revision, answer, reason = decision
                    task = current.pop(_text(task_id, "task ID"), None)
                    if not task or task["revision"] != revision or task["answer"] != answer:
                        raise ValueError("Duplicate, ineligible or changed automatic proposal")
                    _text(reason, "decision reason")
                    db.execute("""UPDATE tasks SET status=?,reason=? WHERE run=? AND id=? AND active=1""",
                               (status, reason, self.run, task_id))
                    self._event(db, task, event, reason=reason, answer=answer,
                                status=status, origin=task["origin"])

    def get(self, task_id):
        with self._transaction() as db:
            return _public(self._row(db, task_id))

    def accepted(self):
        with self._transaction() as db:
            return [_public(row) for row in db.execute("""SELECT * FROM tasks
                WHERE run=? AND active=1 AND status='accepted' ORDER BY id""", (self.run,))]

    def history(self, task_id=None, limit=100):
        with self._transaction() as db:
            rows = db.execute("""SELECT * FROM events WHERE run=? AND (? IS NULL OR id=?)
                                 ORDER BY seq DESC LIMIT ?""",
                              (self.run, task_id, task_id, _number(limit, "limit", 1)))
            return [dict(seq=r["seq"], at=r["at"], id=r["id"], revision=r["revision"],
                         event=r["event"], **json.loads(r["detail"])) for r in rows]

    def claim(self, worker, tokens=1024, images=0, ttl=300, task_id=None, revision=None, allow_manual=False):
        """Reserve a request and return an opaque, one-use lease to exactly one worker."""
        _text(worker, "worker")
        _number(tokens, "reserved tokens", 1)
        _number(images, "reserved images", 0, 1)
        _number(ttl, "lease lifetime", 1, 86400)
        if allow_manual and task_id is None:
            raise ValueError("A manual claim requires an explicit task ID")
        with self._transaction() as db:
            budget = self._budget(db)
            available = {k: budget["limits"][k] - budget["used"][k] - budget["reserved"][k] for k in LIMITS}
            candidates = db.execute("""SELECT * FROM tasks WHERE run=? AND active=1 AND status='pending'
                AND (? IS NULL OR id=?) AND (? IS NULL OR revision=?) AND (? OR manual=0)
                ORDER BY priority DESC,attempts,id""",
                                    (self.run, task_id, task_id, revision, revision, allow_manual is True))
            skipped = False
            for row in candidates:
                task = _public(row)
                held = images if task["photo"] else 0
                if available["calls"] < 1:
                    raise BudgetError("Call budget exhausted")
                if available["tokens"] < tokens:
                    raise BudgetError("Insufficient token budget")
                if held and available["images"] < held:
                    skipped = True
                    continue
                lease = secrets.token_hex(24)
                expires = time.time()+ttl
                db.execute("""UPDATE tasks SET status='leased',attempts=attempts+1,
                              lease=?,expires=?,worker=?,tokens=?,images=?,note=''
                              WHERE run=? AND id=? AND active=1""",
                           (lease, expires, worker, tokens, held, self.run, row["id"]))
                self._event(db, row, "claimed", worker=worker, tokens=tokens, images=held, expires=expires)
                return dict(task, status="leased", attempts=row["attempts"]+1, note="", lease=lease, expires=expires)
            if skipped:
                raise BudgetError("Insufficient image budget")
            return None

    def _settle(self, db, row, event, answer=None, note="", tokens=None, images=None, profile=None):
        # A timeout, crash or invalidated snapshot might have incurred the full reserved cost.
        cost = row["tokens"] if tokens is None else _number(tokens, "used tokens")
        count = row["images"] if images is None else _number(images, "used images")
        status = "exhausted" if row["attempts"] >= MAX_ATTEMPTS else "pending"
        if event == "submitted":
            if answer not in json.loads(row["body"])["choices"]:
                raise ValueError("Answer must match one of the current choices")
            status = "deferred" if answer == "unknown" else "proposed"
        db.execute("""UPDATE budgets SET used_calls=used_calls+1,used_tokens=used_tokens+?,
                      used_images=used_images+? WHERE run=?""", (cost, count, self.run))
        db.execute("""UPDATE tasks SET status=?,answer=?,note=?,lease=NULL,expires=NULL,worker=NULL,tokens=0,images=0
                      WHERE run=? AND id=? AND active=1""", (status, answer, note, self.run, row["id"]))
        extra = dict(profile=profile) if row["worker"] == "qwen" and profile else {}
        self._event(db, row, event, worker=row["worker"], status=status, answer=answer, note=note, **extra,
                    tokens=cost, images=count, estimated_tokens=tokens is None, estimated_images=images is None)

    def _finish(self, lease, event, answer, note, tokens, images, profile=None):
        _text(lease, "lease")
        _text(note, "note", optional=True)
        with self._transaction() as db:
            row = db.execute("SELECT * FROM tasks WHERE run=? AND lease=? AND active=1",
                             (self.run, lease)).fetchone()
            if not row:
                raise ValueError("Unknown, stale or expired lease")
            self._settle(db, row, event, answer, note, tokens, images, profile)
            return _public(self._row(db, row["id"]))

    def submit(self, lease, answer, note="", tokens=None, images=None, profile=None):
        return self._finish(lease, "submitted", answer, note, tokens, images, profile)

    def fail(self, lease, note="", tokens=None, images=None):
        return self._finish(lease, "failed", None, note, tokens, images)

    def propose(self, task_id, revision, answer, note):
        """Record a local manual proposal without consuming a model request."""
        _text(note, "manual proposal note")
        with self._transaction() as db:
            row = self._row(db, task_id)
            if not row or row["revision"] != revision or not row["manual"] or row["status"] != "pending":
                raise ValueError("Expected a current pending manual review")
            if answer not in json.loads(row["body"])["choices"]:
                raise ValueError("Answer must match one of the current choices")
            status = "deferred" if answer == "unknown" else "proposed"
            db.execute("UPDATE tasks SET status=?,answer=?,note=? WHERE run=? AND id=? AND active=1",
                       (status, answer, note, self.run, task_id))
            self._event(db, row, "manual", answer=answer, note=note, status=status)
            return _public(self._row(db, task_id))

    def _decide(self, task_id, revision, reason, event, previous, status, answer=None):
        _text(reason, "decision reason")
        with self._transaction() as db:
            row = self._row(db, task_id)
            if not row or row["revision"] != revision:
                raise ValueError("Review task has been retired or changed")
            if row["status"] not in previous or (answer is not None and row["answer"] != answer):
                raise ValueError("Review state or proposed answer changed")
            if status == "pending":
                db.execute("""UPDATE tasks SET attempts=0,answer=NULL,note='',reason='',status='pending'
                              WHERE run=? AND id=? AND active=1""", (self.run, task_id))
            else:
                db.execute("UPDATE tasks SET status=?,reason=? WHERE run=? AND id=? AND active=1",
                           (status, reason, self.run, task_id))
            extra = dict(policy=policy.POLICY) if event == "approved" else {}
            self._event(db, row, event, reason=reason, answer=row["answer"], status=status, **extra)
            return _public(self._row(db, task_id))

    def approve(self, task_id, revision, reason, answer=None):
        return self._decide(task_id, revision, reason, "approved", ("proposed",), "accepted", answer)

    def reject(self, task_id, revision, reason, answer=None):
        return self._decide(task_id, revision, reason, "rejected", ("proposed",), "rejected", answer)

    def revoke(self, task_id, revision, reason):
        return self._decide(task_id, revision, reason, "revoked", ("accepted",), "rejected")

    def retry(self, task_id, revision, reason):
        return self._decide(task_id, revision, reason, "retried",
                            ("rejected", "deferred", "exhausted"), "pending")
