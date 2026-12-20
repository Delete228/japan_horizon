# SPDX-License-Identifier: GPL-3.0-only
"""Inventory a restored selection without consulting current catalogs or generated previews."""

from collections import Counter, defaultdict
import math

from acquire import osm_query


def _valid(z):
    return type(z) in (int, float) and math.isfinite(z)


def _surveys(selection):
    """Require a known selection query before interpreting zero records as an empty survey."""
    keys = defaultdict(set)
    sources = selection.get("sources", {})
    if selection.get("bbox"):
        for layers in ({"street"}, {"rail"}, {"rail", "street"}):
            key, _ = osm_query(selection["bbox"], layers)
            if key in sources:
                for layer in layers:
                    keys[layer].add(key)
    if "osm-sites" in sources:
        keys["building"].add("osm-sites")
    if "osm-cover" in sources:
        keys["land"].add("osm-cover")
    return keys


def report(selection: dict, *, blocked=()) -> list[dict]:
    """Return source counts, never inferred area completeness or permission to publish.

    A blocked row retains inventory counts. Rerun selection with permitted evidence
    before using mixed-source observations. Zero accepted heights means missing
    height evidence even when a surface or terrain layer exists.
    """
    sources = selection.get("sources", {})
    blocked = set(blocked)
    surveys = _surveys(selection)
    by_kind = defaultdict(list)
    for feature in selection.get("features", ()):
        by_kind[feature["kind"]].append(feature)

    def keys(*kinds):
        return {f["source"] for kind in kinds for f in by_kind[kind]}

    rows = []

    def add(layer, count, unit, refs, gaps, fallback, *, total=None, surveyed=False,
            partial=False, conflicts=0, **details):
        known = sorted(refs.intersection(sources))
        excluded = sorted(refs.intersection(blocked))
        unknown = sorted(refs.difference(sources))
        if excluded:
            status = "blocked"
            gaps = "Excluded source. " + gaps
        elif conflicts:
            status = "conflicting"
        elif not count:
            status = "empty" if surveyed else "missing"
            gaps = ("No matching records in survey. " if surveyed else "No evidence. ") + gaps
        elif partial or unknown or not known or (total is not None and count < total):
            status = "partial"
        else:
            status = "available"
        if unknown or (count and not known):
            gaps = "Incomplete source metadata. " + gaps
        rows.append(dict(layer=layer, status=status, count=count, total=total, unit=unit,
                         sources=known, versions={k: sources[k].get("version") for k in known},
                         blocked=excluded, gaps=gaps.strip(), fallback=fallback,
                         details=dict(details, conflicts=conflicts, unknown_sources=unknown)))

    terrain = selection.get("terrain") or {}
    samples = terrain.get("z_m", ())
    valid = sum(map(_valid, samples))
    total = terrain.get("cols", 0) * terrain.get("rows", 0) or len(samples)
    if total != len(samples):
        raise ValueError("Terrain dimensions disagree with the saved grid")
    add("terrain", valid, "samples", {terrain["source"]} if terrain.get("source") else set(),
        f"{total-valid} voids, possibly water." if total > valid else "",
        "Check water masks and compatible coarser ground grids.", total=total or None,
        models=terrain.get("models", []))

    add("water", len(by_kind["water"]), "features", keys("water"),
        "Extent and levels need separate checks.", "Check open hydrography and bank elevations.")

    graph = selection.get("graph", {})
    nodes = graph.get("nodes", [])
    crossings = Counter(c["kind"] for c in graph.get("crossings", []))
    unresolved = crossings["uncertain"] + crossings["conflict"]
    ways = by_kind["street"]
    refs = keys("street") | surveys["street"]
    verified = sum(bool(f.get("network", {}).get("verified")) for f in ways)
    position_conflicts = sum(bool(n.get("position_conflict")) for n in nodes)
    add("road_positions", len(ways), "ways", refs,
        f"{len(ways)-verified} unverified ways. {unresolved} of {sum(crossings.values())} "
        "crossings need level review.",
        "Check shared nodes and approaches. Preserve disconnected crossings.",
        surveyed=bool(surveys["street"]), verified_ways=verified,
        crossings=sum(crossings.values()), unresolved=unresolved,
        partial=verified < len(ways) or bool(unresolved),
        conflicts=position_conflicts + crossings["conflict"])

    sampled = sum(_valid(n.get("z_m")) for n in nodes)
    rejected = Counter()
    for f in ways:
        rejected.update(f.get("evidence", {}).get("gaps", {}))
    add("road_heights", sampled, "nodes", refs | keys("road", "bridge"),
        f"{len(nodes)-sampled} nodes lack road samples." if nodes else "No road graph nodes.",
        "Fit a labeled profile to supported approaches and check clearances.",
        total=len(nodes) or None, rejected_samples=dict(sorted(rejected.items())),
        conflicts=sum(bool(n.get("grade_conflict")) for n in nodes))

    tracks = by_kind["railway"]
    rail_refs = keys("railway") | surveys["rail"]
    if any(f.get("evidence", {}).get("tiles") for f in tracks):
        rail_refs.add("tokyo-lidar")
    supported = sum(any(_valid(p[2]) for p in f.get("profile", [])) for f in tracks)
    add("rail", len(tracks), "ways", rail_refs,
        f"{supported} ways have screened samples. Deck clearance unverified." if tracks else "",
        "Inspect neighboring track profiles and confirm deck levels.",
        surveyed=bool(surveys["rail"]), ways_with_samples=supported, partial=supported < len(tracks))

    buildings = by_kind["building"] + by_kind["outline"]
    fields = Counter(k for f in buildings for k in f.get("conflicts", {}))
    ambiguous = sum(bool(f.get("alternatives") or f.get("identity_review")) for f in buildings)
    add("buildings", len(buildings), "records", keys("building", "outline") | surveys["building"],
        f"{ambiguous} ambiguous matches. {sum(fields.values())} conflicting fields.",
        "Match outlines before estimating missing dimensions.",
        surveyed=bool(surveys["building"]), shells=len(by_kind["building"]),
        outlines=len(by_kind["outline"]), ambiguous=ambiguous, partial=bool(ambiguous),
        conflicts=sum(fields.values()), conflict_fields=dict(sorted(fields.items())))

    fields = len(by_kind["field"])
    add("land_cover", len(by_kind["vegetation"]) + fields, "areas",
        keys("vegetation", "field") | surveys["land"],
        "Area records can overlap. Tree points do not establish cover.",
        "Compare vegetation and farm polygons. Leave unmatched land unknown.",
        surveyed=bool(surveys["land"]), fields=fields, vegetation=len(by_kind["vegetation"]))
    return rows
