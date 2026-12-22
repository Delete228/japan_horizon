# SPDX-License-Identifier: GPL-3.0-only
"""Store-local reuse of exact reviewed evidence and checked frontage rules."""
import json
from typing import NamedTuple

import opencode_review
import review_policy as policy
from world_store import encode


def evidence(task):
    # A move to another window or an urgency change alone preserves the question.
    return encode({k: v for k, v in task.items() if k not in ("priority", "window")})


def configured_profile(root):
    try:
        return policy.profile(*opencode_review.settings(root))
    except (OSError, UnicodeError):
        return None


def disabled_facades(db):
    """A vetoed rule or conflicting accepted choice disables its class for future offers."""
    disabled = set()
    for row in db.execute("""SELECT t.body,t.status,t.answer,e.event,e.detail FROM tasks t
            LEFT JOIN events e ON e.seq=(SELECT MAX(seq) FROM events WHERE run=t.run AND id=t.id
                AND revision=t.revision AND event IN ('rule','submitted','cached'))
            WHERE t.manual=0 AND t.status IN ('rejected','accepted') AND json_extract(t.body,'$.code')='style'"""):
        prediction = policy.facade(json.loads(row["body"]))
        if prediction:
            kind, choice = prediction
            if ((row["status"] == "accepted" and row["answer"] != choice)
                    or (row["status"] == "rejected" and row["event"] == "rule"
                        and json.loads(row["detail"]).get("version") == policy.FACADE_RULE)):
                disabled.add(kind)
    return disabled


class Prior(NamedTuple):
    answer: str
    seq: int
    human: bool
    held: bool = False


CONFLICT = Prior("", 0, False)


def match(db, run, item, profile):
    """Use original decisions only. A policy hold can suppress a repeat, never supply an approval."""
    rows = db.execute("""SELECT t.*,a.seq,a.event,a.detail,s.seq AS submission_seq,
            s.event AS submission_event,s.detail AS submission FROM tasks t
        LEFT JOIN events a ON a.seq=(SELECT MAX(seq) FROM events WHERE run=t.run AND id=t.id
            AND revision=t.revision AND event IN ('approved','automatic_approved','automatic_deferred'))
        LEFT JOIN events s ON s.seq=(SELECT MAX(seq) FROM events WHERE run=t.run AND id=t.id
            AND revision=t.revision AND event IN ('submitted','cached','rule','cached_unknown','cached_hold'))
        WHERE t.id=? AND t.revision=? AND t.run!=? AND t.manual=0
            AND t.status IN ('accepted','rejected','deferred')
        ORDER BY a.seq DESC,s.seq DESC""", (item["id"], item["revision"], run))
    human, model, abstention, hold = {}, {}, None, None
    for row in rows:
        if evidence(json.loads(row["body"])) != evidence(item):
            continue
        if row["status"] == "rejected":
            return CONFLICT
        vote = row["answer"]
        decision = json.loads(row["detail"] or "{}")
        source = json.loads(row["submission"] or "{}")
        verified = (profile and row["submission_event"] == "submitted" and source.get("profile") == profile
                    and source.get("worker") == "qwen" and source.get("answer") == vote
                    and source.get("images") == int(bool(item.get("photo"))))
        if row["status"] == "deferred":
            if (verified and item["code"] == "use" and source.get("status") == "proposed"
                    and row["event"] == "automatic_deferred" and decision.get("origin") == "qwen"
                    and decision.get("answer") == vote and decision.get("reason") == policy.USE_CONFLICT
                    and vote in item["choices"] and policy.use_conflict(item["facts"], vote)):
                hold = Prior(vote, row["submission_seq"], False, True)
            if verified and source.get("status") == "deferred" and abstention is None:
                abstention = Prior("unknown", row["submission_seq"], False)
            continue
        if vote == "unknown" or vote not in item["choices"] or decision.get("answer") != vote:
            return CONFLICT
        if row["event"] == "approved":
            if decision.get("policy") != list(policy.POLICY):
                return CONFLICT
            human.setdefault(vote, Prior(vote, row["seq"], True))
        elif decision.get("origin") == "qwen" and verified:
            model.setdefault(vote, Prior(vote, row["seq"], False))
    votes = human or model
    return CONFLICT if len(votes) > 1 else next(iter(votes.values()), abstention or hold)
