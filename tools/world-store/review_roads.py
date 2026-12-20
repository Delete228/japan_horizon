# SPDX-License-Identifier: GPL-3.0-only
"""Pick bounded observations of a visible road, without geolocating it from camera position."""
from collections import Counter

from environment import digest


LANE_ISSUES = {"Check section width against lane count", "Narrow strip for lane count",
               "Conflicting directional lanes"}
QUESTIONS = {
    "road_lanes": (98, "Count marked motor lanes on the road at bottom center, both directions. "
                   "Ignore parking. If edges or markings are hidden or the road is ambiguous, answer unknown.",
                   [str(n) for n in range(1, 9)]),
    "road_surface": (94, "What material is visible on the motor road at bottom center? "
                     "If unclear, hidden or not a road, answer unknown. Never guess from district.",
                     ["asphalt", "concrete", "paving", "gravel", "dirt"]),
}


def nearby_roads(data, photos, hashes=None):
    """Order by safety impact and proximity. Each frame gets each question at most once."""
    options = []
    for index, f in enumerate(data["features"]):
        d = f.get("design", {})
        if f["kind"] != "street" or d.get("structure") != "ground":
            continue
        codes = []
        if LANE_ISSUES.intersection(d.get("issues", [])):
            codes.append("road_lanes")
        if d.get("surface") == "unknown":
            codes.append("road_surface")
        for distance, wid in f.get("nearby", []):
            if wid not in photos or not 0 <= distance <= 30:
                continue
            key = photos[wid]["preview"]
            if hashes is not None and key not in hashes:
                continue
            for code in codes:
                options.append((-QUESTIONS[code][0], distance, f["world_id"], wid, code, index))
    used, assigned = set(), set()
    for _, distance, owner, wid, code, index in sorted(options):
        key = photos[wid]["preview"]
        picture = hashes[key] if hashes is not None else key
        if (picture, code) in used or (owner, code) in assigned:
            continue
        used.add((picture, code))
        assigned.add((owner, code))
        yield code, data["features"][index], wid, distance


def questions(data, photos, hashes, question):
    districts = Counter((r.get("record") or {}).get("district") for r in data["environment"]["buildings"])
    district = "unknown"
    for key, label in (("electric", "urban_commercial"), ("old_town", "old_town"), ("rural", "rural")):
        if districts[key] >= 5 and districts[key]*2 > sum(districts.values()):
            district = label
    for code, feature, wid, distance in nearby_roads(data, photos, hashes):
        attrs, design = photos[wid], feature["design"]
        photo = {k: attrs[k] for k in ("preview", "credit", "source_url", "license", "license_url")}
        photo.update(distance_m=distance, photo_id=wid, sha256=hashes[attrs["preview"]])
        facts = dict(district_estimate=district)
        if design.get("class") in ("highway", "ramp", "street", "track", "service"):
            facts["nearby_class"] = design["class"]
        if design.get("width_source") in ("plateau", "osm"):
            facts["nearby_width_m"] = design.get("width_m")
        priority, prompt, options = QUESTIONS[code]
        basis = digest([feature.get("paths"), feature.get("source_key"),
                        {k: design.get(k) for k in ("lanes", "lanes_source", "surface", "width_source")},
                        sorted(design.get("issues", []))])
        yield question(data["window"], feature["world_id"], code, facts, priority, prompt,
                       options, basis, photo)
