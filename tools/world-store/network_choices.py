# SPDX-License-Identifier: GPL-3.0-only
"""Bounded choices over tested game representations. Keep case identities local."""

from collections import defaultdict
import json
import math
import time

import network_graph
import network_junction
import opencode_review
import production
import source_area
from world_store import encode


LANE = ("Choose how to represent an extra turn pocket in a simplified Japanese game road. "
        "Keep the approach width and lane count. Each row is one lane, left to right. "
        "The listed plans already preserve every modeled direction. Prefer a through lane "
        "with a shared turn over losing through capacity. Do not invent a new turn.")
SUPPORT = ("Choose one plausible bridge support strategy for a Japanese game map. "
           "All listed plans passed geometric screening. Prefer small changes, avoid new posts "
           "when the gap is short. peak_m is the longest resulting span rounded up to meters. "
           "new_posts counts additional piers. shift moves posts along the deck, offset moves them laterally, "
           "portal straddles an obstacle, shared uses a compatible railway support, "
           "span extends the clear span within a bound.")
FORMAT = " Reply with one exact choice word only. Use unknown for insufficient evidence. No tools."
VOCAB = {"left", "right", "through", "none", "slight_left", "slight_right", "sharp_left",
         "sharp_right", "merge_to_left", "merge_to_right", ""}
SUPPORT_VALUES = dict(network={"road","rail"}, width={"narrow","wide"},
                      gap={"short","medium","long"}, parallel={"yes","no"})
STRATEGIES = {"shift","offset","portal","shared","span"}


def _pattern(kind, facts, options):
    if kind == "lane":
        reduced = {k:facts[k] for k in ("lanes", "markings", "plans", "width_basis")}
    else:
        reduced = {k:facts[k] for k in ("network", "width", "gap")}
        # A preferred arrangement cannot transfer if the post cost or
        # the need for an extended span changes for any candidate.
        reduced["costs"] = {name:[row["new_posts"],row["peak_m"]>34]
                            for name,row in facts["plans"].items()}
    return network_graph.key("rule", kind, reduced, sorted(options), LANE if kind == "lane" else SUPPORT, FORMAT)


def _location(data, point):
    lon, lat, _ = source_area.to_global(data["frame"], [point[0],point[1],0.])
    return network_graph.key("cell", math.floor(lon*160), math.floor(lat*200))


def _valid_rule(rule, options):
    # A transfer requires independent accepted choices in two geographic cells
    # and two prompt contexts. Duplicate cache hits do not create new witnesses.
    rows = rule.get("votes", [])
    values = {vote["choice"] for vote in rows}
    if (len(values) == 1 and values <= set(options) and len({v["cell"] for v in rows}) >= 2
            and len({v["site"] for v in rows}) >= 2 and len({v["task"] for v in rows}) >= 2):
        return rows[0]["choice"]
    return None


class Review:
    """Share the production inference lock. Cache exact replies before compiling."""

    def __init__(self, root, data, limit=0, *, replay=None, provider=None, rules=True):
        self.root = root
        self.folder = root/"network"/"v1"/"repair"
        self.edges = {e["id"]:e for e in data["edges"]}
        self.data = data
        self.limit = limit
        self.replay = replay
        self.provider = provider
        self.model = (provider.model if provider else opencode_review.settings(root)[0]) if replay is None else None
        self.log = []
        self.info = dict(calls=0, cached=0, rules=0, failures=0, retries=0, tokens=0, seconds=0.,
                         deferred=0, unknown=0)
        self.rules = {}
        self.use_rules = rules
        self.book = self.folder/"rules.json"
        if replay is None and rules and self.book.exists():
            saved = json.loads(self.book.read_bytes())
            if saved["schema"] != "jh.network_rules.v1":
                raise ValueError("Unknown rule book")
            self.rules = saved["patterns"]

    def _request(self, task, system, body, options):
        dest = self.folder/"answers"/(task+".json")
        if dest.is_file():
            answer = json.loads(dest.read_bytes())
            if (answer.get("task") != task or answer.get("model") != self.model or
                    answer.get("choice") not in options):
                raise ValueError("Bad cached repair answer")
            self.info["cached"] += 1
            return answer["choice"], "exact"
        if self.info["calls"] >= self.limit:
            self.info["deferred"] += 1
            return "unknown", "deferred"
        with production.lock(self.root, "inference"):
            if self.provider is None:
                self.provider = opencode_review.OpenCode(self.root)
                self.provider.brief = True
            for attempt in range(2):
                if self.info["calls"] >= self.limit:
                    break
                self.info["calls"] += 1
                self.info["retries"] += attempt
                start = time.perf_counter()
                try:
                    reply = self.provider.post([system, body], None)
                    usage = (reply.get("usage") or {}).get("total_tokens")
                    if type(usage) is int and usage >= 0:
                        self.info["tokens"] += usage
                    choice = reply["choices"][0]["message"]["content"].strip().lower()
                    if choice not in options:
                        raise ValueError("Unexpected answer")
                except (ValueError, KeyError, TypeError, IndexError, AttributeError, OSError):
                    self.info["failures"] += 1
                    continue
                finally:
                    self.info["seconds"] += time.perf_counter()-start
                production.atomic(dest, encode(dict(task=task, choice=choice, model=self.model)).encode())
                return choice, "model"
        return "unknown", "failed"

    def choose(self, kind, site, point, facts, options):
        if kind not in ("lane","support") or not options or len(set(options)) != len(options):
            raise ValueError("Invalid repair proposal")
        allowed = sorted(options)+["unknown"]
        system = (LANE if kind=="lane" else SUPPORT)+FORMAT
        body = encode(dict(facts=facts, choices=allowed))
        pattern = _pattern(kind, facts, options)
        identity = network_graph.key("prompt", system, body)
        record = dict(kind=kind, site=site, cell=_location(self.data,point), pattern=pattern,
                      prompt=identity, options=allowed, facts=facts)
        if self.replay is not None:
            if len(self.log) >= len(self.replay):
                raise ValueError("New question during replay")
            frozen = self.replay[len(self.log)]
            if any(frozen.get(k)!=v for k,v in record.items()) or frozen["choice"] not in allowed:
                raise ValueError("Changed repair evidence")
            self.log.append(frozen)
            return frozen["choice"]
        task = network_graph.key("reply", identity, self.model)
        rule = self.rules.get(pattern, {})
        # New contexts can only inherit a ranking, never a geometric exemption.
        choice = _valid_rule(rule, options)
        if choice and not (self.folder/"answers"/(task+".json")).exists():
            how = "rule"
            self.info["rules"] += 1
        else:
            choice, how = self._request(task,system,body,allowed)
        self.info["unknown"] += int(choice == "unknown")
        self.log.append(dict(record, task=task, choice=choice, origin=how, model=self.model))
        return choice

    def support(self, facts, options):
        public = {k:v for k,v in facts.items() if k not in ("_site","_station_m")}
        plans = public.get("plans")
        if (set(public) != set(SUPPORT_VALUES) | {"plans"} or not set(options) <= STRATEGIES
                or any(public[k] not in allowed for k,allowed in SUPPORT_VALUES.items())
                or not isinstance(plans,dict) or set(plans)!=set(options)
                or any(not isinstance(row,dict) or set(row)!={"peak_m","new_posts"} or
                       any(type(v) is not int for v in row.values()) or
                       not 1<=row["peak_m"]<=44 or row["new_posts"]<0 for row in plans.values())):
            raise ValueError("Unexpected support evidence")
        edge, start = self.edges[facts["_site"]], facts["_station_m"]
        idx = min(range(len(edge["s_m"])),key=lambda k:abs(edge["s_m"][k]-start))
        site = dict(edge=edge["id"], station=start)
        return self.choose("support",site,edge["samples"][idx],public,options)

    def promote(self, accepted):
        if not self.use_rules or self.replay is not None:
            return 0
        added = 0
        for i in accepted:
            row = self.log[i]
            if row["origin"] not in ("model","exact") or row["choice"] == "unknown":
                continue
            rule = self.rules.setdefault(row["pattern"], {"votes":[]})
            # A site gets one vote, even when the same area is rebuilt many times.
            vote = dict(task=row["task"], site=row["site"]["edge"], cell=row["cell"], choice=row["choice"])
            if not any(v["site"]==vote["site"] and v["task"]==vote["task"] for v in rule["votes"]):
                before = _valid_rule(rule, row["options"][:-1])
                rule["votes"].append(vote)
                after = _valid_rule(rule, row["options"][:-1])
                added += int(not before and bool(after))
        production.atomic(self.book, encode(dict(schema="jh.network_rules.v1",patterns=self.rules)).encode())
        return added


def _lane_plans(labels, count):
    """Merge adjacent permission slots while preserving order and every direction."""
    if len(labels) != count+1 or not 2 <= count <= 6:
        return {}
    rows = [row.split(";") for row in labels]
    if any(not set(r) <= VOCAB for r in rows):
        return {}
    plans = {}
    for i in range(count):
        merged = set(rows[i]+rows[i+1])
        if (any(x.endswith("left") for x in merged) and any(x.endswith("right") for x in merged)):
            continue
        if "" in merged and len(merged)>1:
            continue  # Do not invent permissions on an unspecified lane.
        candidate = labels[:i]+[";".join(sorted(merged))]+labels[i+2:]
        if candidate not in plans.values():
            plans[chr(97+i)] = candidate
    return plans


def lane_edits(data, review):
    """Return solver-only tag overrides for one-way approaches with an extra marking slot."""
    js = data["junctions"]
    ports = {p["id"]:p for p in js["scene"]["ports"]}
    runs = {r["edge"]:r for r in js["runs"] if r["direction"]=="forward"}
    departure = {(r["edge"],r["direction"]):r for r in js["runs"]}
    missing = defaultdict(list)
    for issue in js["issues"]:
        if issue["code"] == "lane_tag_count":
            missing[issue["edge"]].append(issue["target"])
    edits = []
    for key, targets in sorted(missing.items()):
        edge = review.edges[key]
        attrs = edge["attrs"]
        if edge["direction"] != "forward" or not edge["eligible"] or key not in runs:
            continue
        field = "turn:lanes:forward" if "turn:lanes:forward" in attrs else "turn:lanes"
        labels = attrs.get(field,"").split("|")
        plans = _lane_plans(labels,edge["lanes"])
        tested = {}
        for letter, candidate in plans.items():
            proposal = dict(edge,attrs=dict(attrs,**{field:"|".join(candidate)}))
            hits = []
            for other in sorted(set(targets)):
                side = "forward" if review.edges[other]["a"]==edge["b"] else "reverse"
                out = departure.get((other,side))
                if out and network_junction._lanes(proposal,runs[key],out,ports)[0]:
                    hits.append(other)
            if hits and len(hits)==len(set(targets)):
                tested[letter] = candidate
        if not tested:
            continue
        selected, index = next(iter(tested)), None
        if len(tested)>1:
            category = attrs.get("highway")
            facts = dict(markings=labels,lanes=edge["lanes"],plans=tested,
                         width_basis="estimated" if edge["width_source"]=="lane_estimate" else "survey",
                         road=category if category in ("primary","secondary","tertiary","trunk") else "other",
                         exits=len(set(targets)), approach="short" if edge["core_m"]<25 else "regular")
            index = len(review.log)
            selected = review.choose("lane",dict(edge=key,node=edge["b"]),edge["samples"][-1],facts,list(tested))
            if selected == "unknown":
                continue
        edits.append(dict(edge=key,node=edge["b"],field=field,before=attrs[field],
                          after="|".join(tested[selected]),targets=sorted(set(targets)),question=index,
                          options=tested, choice=selected))
    return edits


def apply_lanes(data, edits):
    """Use copies to prevent one segment's override leaking into the next segment of a way."""
    by_id = {p["edge"]:p for p in edits}
    edges = []
    for edge in data["edges"]:
        override = by_id.get(edge["id"])
        if override:
            field = override["field"]
            if edge["attrs"][field] != override["before"]:
                raise ValueError("Lane evidence changed")
            edge = dict(edge,attrs=dict(edge["attrs"],**{field:override["after"]}))
        edges.append(edge)
    return dict(data,edges=edges)
