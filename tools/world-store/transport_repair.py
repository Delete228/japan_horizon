# SPDX-License-Identifier: GPL-3.0-only
"""Offline improvements to a pinned transport preview, before environment placement."""

import carriageways
import rail_profile
import rail_sites
import viaducts


def repair(data, index=None):
    """Update derived fields in place. Return whether a new snapshot is needed."""
    streets = [f for f in data.get("features", [])
               if f.get("kind") == "street" and "profile" in f.get("design", {})]
    model = data.get("reconstruction", {})
    if not streets and not model.get("checks"):
        return False
    if model.get("checks"):
        rail_profile.check_tags(model, data["crossings"], data["features"])
    sections = profiles = False
    if streets:
        junctions = carriageways.junctions(data)
        for feature in streets:
            sections |= carriageways.reconcile(feature)
            profiles |= carriageways.recover(feature, junctions)
            key = data.get("window"), feature.get("world_id")
            if index and key in index:
                sections |= carriageways.reconcile(feature, index[key])
        if sections or profiles:
            roads = data.setdefault("roads", {})
            roads.update(carriageways.summary(streets, roads.get("warnings", [])))
        if sections and "viaducts" in data:
            # The wider reservation can invalidate a trial pier site.
            features, terrain, bounds = data["features"], data["terrain"], data["bbox"]
            data["viaducts"] = viaducts.build(features, data["crossings"], terrain, bounds)
            if model.get("runs"):
                model["stats"]["piers"] = rail_sites.add(model["runs"], features, terrain, bounds)
    designs = [f["design"] for f in streets]
    stats = dict(tag_order=model.get("stats", {}).get("tag_order", 0),
                 lane_estimates=sum(d.get("lanes_source") == "plateau" for d in designs),
                 shared_widths=sum("shared_section" in d for d in designs),
                 height_estimates=sum(p[4] == "supported" for d in designs for p in d["profile"]),
                 unresolved_height=sum(p[2] is None for d in designs for p in d["profile"]))
    changed = data.get("transport_repairs") != stats
    data["transport_repairs"] = stats
    return changed or sections or profiles
