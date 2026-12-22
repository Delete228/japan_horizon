# SPDX-License-Identifier: GPL-3.0-only
"""A single serial OpenCode client. Model recommendations never waive an opening."""

from collections import Counter
from hashlib import sha256
import json
import time

import opencode_review
import production
from world_store import encode


TRIAGE = """Review one local site for an offline Japanese driving game. Every listed observation is uncertain.
The game needs continuous dry pavement, separated levels and passenger car headroom of 3 m plus lining.
A positive conservative_clearance_m above 0.25 m ALREADY includes the worst nearby terrain
plus margin under a road bridge over a river. There is NO road under these bank samples.
Use check "bank" and radius 36 to fit such missing bank samples. At road-road crossings use "levels".
A shared junction at one end cannot authorize joining two roads elsewhere. A missing bank under
a bridge may use a conservative game surface if independent samples bound the entire gap. Never
approve a hidden collision or infer access from a photo. Suggest which check to run. Return only
{"check":"bank" or "levels" or "survey","radius_m":number from 12 to 36,"reason":"one short English sentence"}.
Choose a search radius large enough for a river bank. Diagrams are estimates. No external tools."""

PROPOSE = """Resolve a connected road site in an offline driving game. Preserve every directed movement and
separate levels. Respect protected endpoints. Prefer moving scenery rail over disturbing playable roads.
The numerical solver smooths all approaches and checks neighbors. Propose new dimensions for the whole
site using the supplied units and ranges, informed by any previous failure. Return only
{"settings":{...},"reason":"one short English sentence"} or {"unknown":"reason"}. No tools."""
INSPECT = """Compare the two schematic site views, before on the left and after on the right.
Use the measured validation results first. Reject any new disconnected approach, abrupt step, loss
of route or overlap. This is advisory, not certification. Return only
{"decision":"keep" or "retry","reason":"short English sentence"}."""


class Offline(Exception):
    pass


class Reviewer:
    def __init__(self,root,limit,*,client=None,photos=False):
        self.root, self.limit, self.client, self.photos = root,limit,client,photos
        self.stats = Counter()
        self.records = []
        self.cache = root/"network"/"v1"/"play"/"advice"

    def ask(self,system,facts,image=None):
        if self.client is None:
            self.client = opencode_review.OpenCode(self.root)
            if "qwen" not in self.client.model.lower():
                raise ValueError("Select a Qwen model for site review")
        request = encode(facts)
        cache_id = sha256(encode([self.client.model,system,request,
                                  sha256(image).hexdigest() if image else None]).encode()).hexdigest()
        path = self.cache/(cache_id+".json")
        if path.is_file():
            self.stats["cached"] += 1
            return json.loads(path.read_bytes())
        if self.stats["calls"] >= self.limit:
            raise Offline("Review budget exhausted")
        start = time.monotonic()
        self.stats["calls"] += 1
        try:
            result = self.client.post([system,request],image,structured=True)
        except (OSError,ValueError) as error:
            raise Offline("OpenCode unavailable. Retry to reuse saved answers.") from error
        self.stats["tokens"] += (result.get("usage") or {}).get("total_tokens",0)
        self.stats["inference_ms"] += round(1000*(time.monotonic()-start))
        text = result["choices"][0]["message"]["content"].strip()
        if text.startswith("```") and text.endswith("```"):
            text = text[3:-3].removeprefix("json").strip()
        try:
            answer = json.loads(text)
            if not isinstance(answer,dict) or len(text)>2048:
                raise ValueError
            payload = encode(answer)
        except (ValueError,RecursionError):
            self.stats["invalid"] += 1
            return {}
        production.atomic(path,payload.encode())
        return answer

    def triage(self,site,view,hints):
        facts = dict(site.brief(),local_measurements=hints)
        image = None
        if self.photos and not view.data["name"].startswith("game_") and any(r["rule"] in ("order","water_path","water_unknown") for r in site.rows):
            for tool in ("get_aerial_image","get_street_photos"):
                result = view.call(site.group,tool,{"item":site.index})
                if isinstance(result,bytes):
                    image = result
                    self.stats["licensed_images"] += 1
                    break
        if not image:
            image = view.call(site.group,"get_map_image",{"item":site.index})
        for _ in range(2):
            ans = self.ask(TRIAGE,facts,image)
            choice, radius, reason = ans.get("check"),ans.get("radius_m"),ans.get("reason")
            if (choice in ("bank","levels","survey") and type(radius) in (int,float)
                    and 12<=radius<=36 and isinstance(reason,str) and reason.strip()):
                return dict(check=choice,radius_m=radius,reason=reason.strip()[:240])
            facts["feedback"] = "Use exactly check, radius_m and reason. A numeric radius is always required."
        return dict(check="survey",radius_m=24,reason="No usable recommendation.")

    def improve(self,trial,limit=0,attempts=2):
        """One work order at a time. A failed proposal leaves the previous site intact."""
        import game_site
        recipes = []
        jobs = list(trial.open())
        tried = 0
        for name in jobs:
            if limit and tried>=limit:
                break
            if not trial.orders:
                trial.open()
            site = trial.orders.get(name)
            if not site or not any(r["impact"]=="blocker" for r in site.rows):
                continue
            tried += 1
            facts = dict(site.brief(),settings_ranges_m=game_site.ranges(site),
                         instruction="Use nested groups exactly as in settings_ranges_m, with numeric values in meters. "
                         "Try a longer reach or narrower lanes after the automatic fit failed.")
            image = trial.snapshot(site)
            for _ in range(attempts):
                try:
                    reply = self.ask(PROPOSE,facts,image)
                    if isinstance(reply.get("unknown"),str):
                        self.records.append(dict(site=name,outcome="unknown",reason=reply["unknown"][:240]))
                        break
                    settings = reply.get("settings")
                    metrics = trial.validate(site,settings)
                    comparison = trial.compare(site)
                    verdict = self.ask(INSPECT,dict(validation=metrics,proposal=settings),comparison)
                    if verdict.get("decision")!="keep":
                        raise ValueError("Check the comparison again or choose different dimensions")
                    trial.commit(site)
                    recipes.append(dict(site=name,settings=settings))
                    self.records.append(dict(site=name,outcome="kept",metrics=metrics))
                    break
                except (ValueError,OverflowError) as exc:
                    facts["feedback"] = str(exc)[:220]
                    self.records.append(dict(site=name,outcome="rejected",reason=str(exc)[:220]))
                except Offline:
                    self.stats["interrupted"] += 1
                    return recipes
        return recipes
