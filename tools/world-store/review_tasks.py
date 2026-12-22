# SPDX-License-Identifier: GPL-3.0-only
"""Turn map conflicts into small, revision-bound questions. Raw tags stay private."""
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
import re

import building_records
import context_layers
import review_roads
from review_policy import IMAGE_ONLY, ROAD_CODES, SHOPS
from environment import digest


def licensed(meta):
    if not isinstance(meta, dict):
        return False
    license_id = meta.get("license", "")
    if license_id == "CC0":
        path = "publicdomain/zero/1.0"
    elif re.fullmatch(r"CC BY(-SA)? (2\.0|2\.5|3\.0|4\.0)", license_id):
        _, kind, version = license_id.lower().split()
        path = f"licenses/{kind}/{version}"
    else:
        return False
    return bool(meta.get("credit") and meta.get("source_url", "").startswith(
        "https://commons.wikimedia.org/wiki/File:") and
        meta.get("license_url") == "https://creativecommons.org/"+path+"/" and
        re.fullmatch("[0-9a-f]{64}", meta.get("preview", "")))


def photo_bytes(root, task):
    """Look up a previously cached thumbnail by hash, never by a requester-supplied URL."""
    meta = task.get("photo")
    if not licensed(meta):
        return None
    body = context_layers.thumbnail(root, meta["preview"], False)
    if (not body or len(body) > 2*1024*1024 or not body.startswith(b"\xff\xd8\xff")
            or not body.endswith(b"\xff\xd9") or sha256(body).hexdigest() != meta.get("sha256")):
        return None
    return body


def cached(root):
    if not (root/"context.sqlite3").exists():
        return {}
    with closing(context_layers.connect(root)) as db:
        return dict(db.execute("SELECT key,digest FROM photos WHERE body IS NOT NULL"))


def nearby(feature, photos, hashes):
    for distance, wid in feature.get("nearby", []):
        attrs = photos.get(wid)
        if licensed(attrs) and distance <= 40 and attrs["preview"] in hashes:
            meta = {k: attrs[k] for k in ("preview", "credit", "source_url", "license", "license_url")}
            return dict(meta, distance_m=distance, sha256=hashes[attrs["preview"]])


def question(window, owner, code, facts, priority, prompt, options=None, basis=None, photo=None,
             location=None, diagnostic=False):
    key = "q_"+digest([owner or window, code, location])[:24]
    body = dict(owner=owner, code=code, question=prompt, choices=[*(options or ["confirmed_gap"]), "unknown"],
                facts=facts, manual=diagnostic or not options, photo=photo)
    return dict(body, id=key, window=window, priority=priority, revision=digest([body, basis]))


def road_previews(data):
    """Return bounded candidate keys in priority order without fetching photos."""
    photos = {f["world_id"]: f["attrs"] for f in data["features"]
              if f["kind"] == "photo" and licensed(f["attrs"])}
    return list(dict.fromkeys(photos[wid]["preview"]
                              for _, _, wid, _ in review_roads.nearby_roads(data, photos)))


def candidates(data, hashes):
    """Extract facts from a single window. Never send coordinates, names or survey text to workers."""
    features = data["features"]
    window = data["window"]
    photos = {f["world_id"]: f["attrs"] for f in features if f["kind"] == "photo"}
    available = {owner: attrs for owner, attrs in photos.items() if licensed(attrs)}
    yield from review_roads.questions(data, available, hashes, question)
    for owner, attrs in available.items():
        if attrs["preview"] in hashes:
            meta = {k: attrs[k] for k in ("preview", "credit", "source_url", "license", "license_url")}
            meta["sha256"] = hashes[attrs["preview"]]
            # Annotate the image only. The camera coordinates do not identify a parcel.
            yield question(window, owner, "photo_signs", {}, 45,
                           "On the most prominent facade, where are commercial signs visible?",
                           ["ground_only", "several_floors", "none"], photo=meta)
    for row in data["environment"]["buildings"]:
        f = features[row["feature"]]
        owner, attrs = f["world_id"], f["attrs"]
        source = digest([f["paths"], f.get("source_key"), f.get("outline", {}).get("id"),
                         attrs.get("floors"), attrs.get("height_m"), attrs.get("usage"),
                         attrs.get("building"), f.get("conflicts", {})])
        issues = set(row["issues"])
        r = row["record"]
        if not r:
            yield question(window, owner, "geometry", dict(issues=sorted(issues)), 100,
                           "Verify the missing or invalid building geometry against the survey.", basis=source)
            continue
        part = r["parts"][0]
        if issues.intersection({"building_overlap", "road_axis_in_footprint", "Check changed identity"}):
            yield question(window, owner, "placement", dict(issues=sorted(issues)), 95,
                           "Inspect the footprint against adjacent sites and street geometry.", basis=source)
        if any(i.startswith("approach_") or i == "No supported ground approach" for i in issues):
            yield question(window, owner, "access", dict(issues=sorted(issues)), 10,
                           "Check the ground entrance and access line against the site.", basis=source)
        if row.get("direction") or "stale_direction" in issues or f.get("identity_review"):
            continue
        photo = nearby(f, photos, hashes)
        # Distinguish a business on one floor from the use of the whole building.
        levels = {o["from"]: o["use"] for o in part["occupancy"]}
        # Keep the worker prompt short while binding reuse to the exact occupied levels and district.
        occupancy = sorted((o["from"], o["to"], o["use"]) for o in part["occupancy"])
        site = digest([source, r.get("district"), part["floors"], occupancy])
        alt = building_records.BUILDING.get(attrs.get("building")) or building_records._activity(attrs)
        if "Conflicting building uses" in issues and alt and alt != r["use"]:
            facts = dict(survey=r["use"], outline=alt, levels=part["floors"],
                         ground=levels.get(1, "unknown"), upper=sorted(set(v for k,v in levels.items() if k>1)))
            # Contradictory building labels are hypotheses. Only observed tenant
            # classes support mixed use. One isolated storefront cannot break a tie.
            observed = set(levels.values()) - {"unknown"}
            mixed = len(observed) >= 2 or "mixed" in observed
            options = {r["use"], alt} - {"unknown", "mixed"}
            if mixed:
                options.add("mixed")
            facts["known_levels"] = len(levels)
            eligible = bool(facts["upper"]) and (mixed or bool(observed & options))
            sparse = not eligible or len(levels) < 2 or 2*len(levels) < part["floors"]
            yield question(window, owner, "use", facts, 20 if sparse else 55,
                           "Pick whole-building use supported by known upper tenants. Survey and outline are "
                           "competing labels. If evidence is too sparse, choose unknown.",
                           sorted(options) if eligible else None, site, photo, diagnostic=sparse)
        # Repaired floor counts cannot validate measured heights or resolve survey conflicts.
        comparisons = () if "estimated_floors" in row.get("repairs", []) else (
            ("floors", "height_m"), ("height_m", "floors"))
        for field, other in comparisons:
            value = f.get("conflicts", {}).get(field)
            if type(value) not in (int, float) or value <= 0 or field not in attrs:
                continue
            if field == "floors" and (type(value) is not int or value > 200):
                continue
            if field == "height_m" and value > 10000:
                continue
            if field == "height_m":
                value = round(value, 3)
            # If both inputs only differ by rounding, keep the survey precision.
            if field == "height_m" and abs(value-part[field]) <= .25:
                continue
            facts = {other:part[other], "survey":part[field], "outline":value, "use":r["use"],
                     "highest_known_floor":max(levels, default=0)}
            label = "floor count" if field == "floors" else "total height in meters"
            # A guessed dimension cannot independently confirm another guess.
            supported = attrs.get(other) and other not in f["conflicts"]

            def plausible(v):
                n, h = (v, part[other]) if field == "floors" else (part[other], v)
                return n >= facts["highest_known_floor"] and 2.6 <= h/n <= 5.0

            automatic = supported and plausible(value) != plausible(part[field])
            if not supported:
                del facts[other]
            task = question(window, owner, field, facts, 50 if automatic else 20,
                            f"Which {label} fits 2.6 to 5 m per floor and all known levels? "
                            "If both or neither fit, choose unknown.",
                            ["survey", "outline"] if automatic else None, source)
            if automatic:
                task["suggestion"] = "outline" if plausible(value) else "survey"
                task["revision"] = digest([task["revision"], task["suggestion"]])
            yield task
        # One visual choice can be made without overriding overall occupancy.
        if (1 in levels and levels[1] in SHOPS
                and part["floors"] >= 3 and r["style"] in ("tile_office", "glass_office")
                and "shop_stack" in building_records.STYLES and r["style"] in building_records.STYLES
                and "Conflicting building uses" not in issues and row.get("approach")):
            facts = dict(ground=levels[1], floors=part["floors"], front_m=row["traits"]["context"]["front_m"],
                         current=r["style"], upper=sorted(set(v for k,v in levels.items() if k>1)))
            yield question(window, owner, "style", facts, 80,
                           "Pick a facade preset. Favor shop_stack below 8 m frontage or for stacked shops. Keep a broad office facade.",
                           ["shop_stack", r["style"]], site, photo)

    if not any(f["kind"] == "street" for f in features):
        yield question(window, "", "street_coverage", {}, 100,
                       "Check street coverage or confirm that this tile has no streets.")
    for f in features:
        issues = f.get("design", {}).get("issues", [])
        if issues:
            priority = 35 if set(issues) == {"Unknown surface"} else 85
            yield question(window, f["world_id"], "street", dict(issues=sorted(issues)), priority,
                           "Check road section and lane evidence. Do not invent measurements.", location=window)
    for c in data.get("reconstruction", {}).get("checks", []):
        if c.get("order") != "ordered":
            crossing = data["crossings"][c["crossing"]]
            ids = sorted(features[crossing[k]]["world_id"] for k in ("a","b"))
            point = [round(crossing[k], 8) for k in ("lon", "lat")]
            yield question(window, ids[0], "rail_order", dict(other=ids[1], order=c.get("order"), point=point),
                           90, "Verify vertical order with independent height evidence.",
                           basis=c, location=[ids[1], point])


def inventory(per_tile, seams):
    owners = seams["owners"]["buildings"]
    merged = {}
    used = set()
    def rank(t):
        return (t["window"] != owners.get(t["owner"]), (t.get("photo") or {}).get("distance_m", 0),
                t["window"], t["id"], t["revision"])

    for task in sorted(per_tile, key=rank):
        if task["owner"] in owners and task["window"] != owners[task["owner"]]:
            continue
        if task["code"] in ROAD_CODES:
            key = (task["code"], task["photo"]["sha256"])
            if key in used or task["id"] in merged:
                continue
            used.add(key)
        merged.setdefault(task["id"], task)
    grouped = defaultdict(list)
    for issue in seams["issues"]:
        grouped[issue["window"], issue["owner"], issue["code"]].append(issue["facts"])
    for (window,owner,code), facts in sorted(grouped.items()):
        item = question(window, owner, code, dict(count=len(facts), first=facts[0]), 99,
                        "Check the adjacent windows and resolve the boundary in the source model.",
                        basis=facts, location=window)
        merged[item["id"]] = item
    return sorted(merged.values(),key=lambda item:item["id"])


def patches(accepted, tasks):
    """Translate the accepted enum into a known, typed value. Never accept arbitrary model patches."""
    active = {t["id"]:t for t in tasks}
    result = defaultdict(dict)
    for task in accepted:
        t = active.get(task["id"])
        if (not t or t["revision"] != task["revision"] or t["manual"]
                or task.get("status") != "accepted" or t["code"] in IMAGE_ONLY):
            continue
        answer, code = task["answer"], t["code"]
        if answer == "unknown" or answer not in t["choices"] or code not in ("floors","height_m","use","style"):
            raise ValueError("Invalid approved answer")
        value = t["facts"][answer] if code in ("floors","height_m") else answer
        result[t["owner"]][code] = dict(value=value, task=t["id"], revision=t["revision"])
    return dict(result)
