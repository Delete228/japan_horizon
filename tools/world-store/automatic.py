# SPDX-License-Identifier: GPL-3.0-only
"""Finalize routine draft choices. Keep uncertainty out of the generated inputs."""
from collections import defaultdict

import review_policy as policy
import review_tasks


class UnsafeChange(ValueError):
    """A specific draft comparison failed. Never hide unrelated compiler errors."""

    def __init__(self, message, owners):
        super().__init__(message)
        self.owners = set(owners)


def protected(data):
    """Any protected copy vetoes automatic changes to the entire site."""
    for row in data["environment"]["buildings"]:
        record = row["record"]
        f = data["features"][row["feature"]]
        if (not record or row.get("direction") or f.get("identity_review")
                or {"stale_direction", "Check changed identity"} & set(row["issues"])
                or record["build"]["mode"] != "generator"
                or record["use"] == "religious" or set(record["tags"]) & {"historic", "landmark"}
                or f["attrs"].get("heritage") or f["attrs"].get("tourism") == "attraction"):
            yield row["owner"]


def hold_reason(root, task, blocked):
    code, answer, facts = task["code"], task["answer"], task["facts"]
    if answer == "unknown" or answer not in task["choices"] or task.get("manual"):
        return "No supported automatic choice"
    if task["origin"] == "rule":
        if code == "style":
            prediction = policy.facade(task)
            if not prediction or prediction[1] != answer:
                return "Unverified facade rule"
        elif code not in ("height_m", "floors") or answer != task.get("suggestion"):
            return "Unverified rule proposal"
    elif task["origin"] not in ("qwen", "cache"):
        return "Unverified worker"
    if code in policy.IMAGE_ONLY:
        return None if review_tasks.photo_bytes(root, task) else "Missing photo evidence"
    if task["owner"] in blocked:
        return "Protected or conflicting site"
    if code in ("height_m", "floors"):
        if task["origin"] != "rule" or (code == "height_m" and answer != "survey"):
            return "Keep measured dimensions until independently supported"
    elif code == "style":
        shops = policy.SHOPS
        if (facts.get("front_m") or 0) <= 0 or facts["ground"] not in shops:
            return "Insufficient street frontage evidence"
        if answer == "shop_stack" and facts["front_m"] >= 8 and not shops.intersection(facts["upper"]):
            return "Wide frontage lacks evidence of stacked shops"
    elif code == "use":
        types = set(facts["upper"]) | {facts["ground"]}
        types.discard("unknown")
        if (not facts["upper"] or facts["known_levels"] < 2
                or 2 * facts["known_levels"] < facts["levels"]):
            return "Too few occupied levels with known uses"
        if answer == "mixed":
            if len(types) < 2 and "mixed" not in types:
                return "Mixed use lacks independent support"
        elif policy.use_conflict(facts, answer):
            return policy.USE_CONFLICT
    else:
        return "Unsupported field"
    return None


def decide(root, queue, inventory, blocked, assemble):
    """Validate a provisional batch, remove failing sites, then settle by revision."""
    active = {t["id"]: t for t in inventory}
    approved = queue.accepted()
    groups, deferred = defaultdict(list), []

    def decision(t, reason):
        return t["id"], t["revision"], t["answer"], reason

    for task in queue.automatic_candidates():
        current = active.get(task["id"])
        if not current or current["revision"] != task["revision"]:
            raise ValueError("Review inputs changed during finalization")
        reason = hold_reason(root, task, blocked)
        if reason:
            deferred.append(decision(task, reason))
        else:
            groups[task["owner"]].append(task)
    while True:
        accepted = [t for group in groups.values() for t in group]
        tentative = approved + [dict(t, status="accepted") for t in accepted]
        try:
            result = assemble(review_tasks.patches(tentative, inventory))
            break
        except UnsafeChange as exc:
            # Rebuild every affected neighbor with failed sites restored. A failure
            # in a pre-existing human decision must leave the last assembly intact.
            failures = exc.owners & groups.keys()
            if not failures:
                raise
            for owner in sorted(failures):
                for task in groups.pop(owner):
                    deferred.append(decision(task, str(exc)))
    if accepted or deferred:
        queue.settle_automatic([decision(t, "Evidence and draft checks passed") for t in accepted], deferred)
    return result
