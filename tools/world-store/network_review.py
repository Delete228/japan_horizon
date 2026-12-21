# SPDX-License-Identifier: GPL-3.0-only
"""Group uncertain surface priors. Send only fixed categories through the serial review lock."""

from collections import Counter, defaultdict
from contextlib import nullcontext
import json
import time

from network_graph import key
import opencode_review
import production
from world_store import encode


INSTRUCTION = ("Choose a provisional game surface for one class of Japanese roads with missing "
               "surface tags. The facts describe a group, not a survey of a specific street. "
               "Return exactly one word: paved, unpaved or unknown. Prefer unknown for weak "
               "evidence. No tools, explanations or JSON.")
OPTIONS = {"paved", "unpaved", "unknown"}
HARD = {"paved", "asphalt", "concrete", "paving"}
SOFT = {"gravel", "dirt", "unpaved"}


def _class(edge):
    tags = edge["attrs"]
    highway = tags.get("highway")
    if highway not in {"residential", "service", "track", "unclassified", "living_street"}:
        return "other"
    if highway == "service" and tags.get("service") in ("alley", "parking_aisle", "driveway"):
        return tags["service"]
    return highway


def questions(edges, land):
    """Use distinct ways as evidence. Splitting one way into many pieces adds no votes."""
    examples = defaultdict(dict)
    for edge in edges:
        if edge["network"] != "road" or not edge["core_m"]:
            continue
        value = edge["material"]
        if value in HARD | SOFT and edge.get("material_basis") == "observed":
            examples[_class(edge)][edge["owner"]] = "paved" if value in HARD else "unpaved"
    groups = defaultdict(list)
    for edge in edges:
        if edge["material"] != "unknown" or not edge["core_m"]:
            continue
        category = _class(edge)
        highway = edge["attrs"].get("highway", "").removesuffix("_link")
        grade = edge["attrs"].get("tracktype")
        counts = Counter(examples[category].values())
        if highway in ("motorway", "trunk", "primary", "secondary", "tertiary") or grade == "grade1":
            edge.update(material="paved", material_basis="class_prior")
        elif grade in ("grade3", "grade4", "grade5"):
            edge.update(material="unpaved", material_basis="track_prior")
        elif len(counts) == 1 and sum(counts.values()) >= 3:
            edge.update(material=next(iter(counts)), material_basis="local_consensus")
        elif category != "other":
            facts = dict(road=category, setting=land, local_paved=counts["paved"],
                         local_unpaved=counts["unpaved"])
            groups[encode(facts)].append(edge["id"])
    return [dict(id=key("q", INSTRUCTION, body), facts=json.loads(body), edges=sorted(ids))
            for body, ids in sorted(groups.items())]


def answer(root, tasks, limit=0, *, provider=None):
    """Persist each answer independently. Offline replays use the pinned decision list."""
    base = root/"network"/"v1"/"answers"
    resolved, report = [], dict(calls=0, cached=0, failures=0, seconds=0., tokens=0)
    if not tasks:
        return resolved, report
    with production.lock(root, "inference") if limit else nullcontext():
        for task in tasks:
            identity = key("q", INSTRUCTION, encode(task["facts"]))
            if identity != task["id"]:
                raise ValueError("Question content changed")
            path = base/(identity+".json")
            if path.exists():
                data = json.loads(path.read_bytes())
                if data.get("id") != identity or data.get("choice") not in OPTIONS:
                    raise ValueError("Invalid cached decision")
                resolved.append(data)
                report["cached"] += 1
                continue
            if report["calls"] >= limit or report["failures"]:
                continue
            if provider is None:
                provider = opencode_review.OpenCode(root)
                provider.brief = True
            start = time.perf_counter()
            report["calls"] += 1
            try:
                reply = provider.post([INSTRUCTION, encode(task["facts"])], None)
                value = reply["choices"][0]["message"]["content"].strip().lower()
                if value not in OPTIONS:
                    raise ValueError("Expected a surface category")
                report["tokens"] += (reply.get("usage") or {}).get("total_tokens", 0)
            except (ValueError, KeyError, TypeError, IndexError, AttributeError, OSError):
                report["failures"] += 1
                continue
            finally:
                report["seconds"] += time.perf_counter()-start
            data = dict(id=identity, choice=value, model=provider.model)
            production.atomic(path, encode(data).encode())
            resolved.append(data)
    return resolved, report


def apply(edges, tasks, answers):
    lookup = {item["id"]: item["choice"] for item in answers}
    if not set(lookup).issubset({q["id"] for q in tasks}) or any(v not in OPTIONS for v in lookup.values()):
        raise ValueError("Mismatched review answers")
    by_id = {edge["id"]: edge for edge in edges}
    for task in tasks:
        value = lookup.get(task["id"])
        for ident in task["edges"]:
            edge = by_id[ident]
            if value and value != "unknown" and edge["material"] == "unknown":
                edge.update(material=value, material_basis="model_prior", decision=task["id"])
