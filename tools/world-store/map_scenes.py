# SPDX-License-Identifier: GPL-3.0-only
"""Local transport studies from final, seam-corrected map snapshots.

Keep nominal dimensions and reconstructed rail references out of the game.
The desktop kit supplies geometry and checks. It never fills a missing height.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
import math

from environment import digest
import production
import tile_seams


# The model uses the existing desktop profile as a provisional rail-head reference.
# Keep the bed inside the preview depth. Pier tops follow the final seam corrections.
BED_M = .3
ROAD_DEPTH_M = .75
HEADROOM_M = 4.5


@dataclass
class Piece:
    window: str
    network: str
    link: object
    index: int
    source: str
    path: list
    width: float
    level: str
    params: dict
    depth: float
    piers: list
    trimmed: int = 0
    line: tuple = ()

    @property
    def key(self):
        return self.window, self.network, self.link


def _level(tags, default):
    layer = str(tags.get("layer", ""))
    return "layer_" + layer.replace("-", "minus_") if layer.lstrip("-").isdigit() else default


def _rail(window, index, run, feature):
    tags = feature["attrs"]
    gauge = str(tags.get("gauge", ""))
    kind = tags.get("railway")
    if kind not in ("rail", "tram", "subway", "light_rail") or not gauge.isdigit():
        raise ValueError("Missing gauge or unsupported track")
    if len(run["path"]) < 2:
        raise ValueError("Incomplete rail alignment")
    params = dict(kind="tram" if kind == "tram" else "rail", gauge_m=int(gauge)/1000, bed_m=BED_M)
    depth = 0 if run.get("connector") else run["depth_m"] - BED_M
    return Piece(window, "rail", index, index, feature["world_id"], run["path"], run["width_m"],
                 _level(tags, "upper"), params, depth, run["piers"],
                 line=tuple(tags.get(k) for k in ("railway", "name", "operator", "oneway")))


def _road(window, index, feature, edges):
    design = feature["design"]
    bridge = design["structure"] == "bridge"
    path = design["profile"]
    known = [i for i, point in enumerate(path) if point[2] is not None]
    if len(known) < 2 or known[-1] - known[0] + 1 != len(known):
        raise ValueError("Missing continuous road height")
    trimmed = len(path) - len(known)
    if trimmed and not bridge:
        raise ValueError("Incomplete lower road")
    if len(edges) != 1 or not edges[0]["verified"]:
        raise ValueError("Road requires junction or topology review")
    edge = edges[0]
    if edge["direction"] not in ("forward", "reverse"):
        raise ValueError("Road needs separate directed strips")
    if any("lanes" in msg or "lane count" in msg for msg in design["issues"]):
        raise ValueError("Unresolved lane section")
    path = path[known[0]:known[-1]+1]
    if edge["direction"] == "reverse":
        path.reverse()
    params = {k: design[k] for k in ("class", "lanes", "surface")}
    return Piece(window, "road", edge["id"], index, feature["world_id"], path, design["width_m"],
                 _level(feature["attrs"], "upper" if bridge else "ground"),
                 params, ROAD_DEPTH_M if bridge else 0, [], trimmed)


def _chains(pieces, seams):
    """Only join confirmed, coincident ends of the same unchanged section."""
    following = {}
    for seam in seams:
        for join in seam["joins"]:
            network = "rail" if join["kind"] == "rail" else "road"
            a, b = [pieces.get((seam[k], network, join[k])) for k in ("a", "b")]
            if a is None or b is None or a.source != b.source or a.source != join["owner"]:
                continue
            # A road can run opposite its mapped direction. Compare actual end samples.
            def at_join(point):
                return [round(x, 10) for x in point[:2]] == join["point"][:2] and point[2] == join["point"][2]
            if at_join(b.path[-1]) and at_join(a.path[0]):
                a, b = b, a
            if (at_join(a.path[-1]) and at_join(b.path[0])
                    and (a.width, a.level, a.params, a.depth) == (b.width, b.level, b.params, b.depth)):
                if a.key in following:
                    raise ValueError("Ambiguous transport seam")
                following[a.key] = b.key
    pending = set(pieces)
    for start in sorted(pending.difference(following.values())):
        chain = []
        key = start
        while key is not None:
            if key not in pending:
                raise ValueError("Ambiguous transport seam")
            pending.remove(key)
            chain.append(pieces[key])
            key = following.get(key)
        yield chain
    if pending:
        raise ValueError("Cyclic transport seam")


def _continuous(chains, degree):
    """Use one shared cross section at an unambiguous change of source way.

    A pair of separate perpendicular end cuts at a curve creates a sliver of
    overlapping concrete. Keep the actual node and let the kit bisect the bend.
    """
    starts = {c[0].path[0][5]: i for i, c in enumerate(chains) if c[0].network == "rail"}
    following = {}
    for i, chain in enumerate(chains):
        last = chain[-1]
        if last.network != "rail":
            continue
        node = last.path[-1][5]
        if not node or degree[node] != 2 or node not in starts:
            continue
        j = starts[node]
        first = chains[j][0]
        if (first.window == last.window and first.source != last.source
                and first.path[0][:3] == last.path[-1][:3] and first.line == last.line
                and first.params == last.params and first.width == last.width
                and first.level == last.level and first.depth == last.depth):
            following[i] = j
    remaining = set(range(len(chains)))
    for i in sorted(remaining.difference(following.values())):
        group = []
        while i in remaining:
            remaining.remove(i)
            group.append(chains[i])
            i = following.get(i)
        yield group
    # A loop has no distinguished outside ports. Keep its original open pieces.
    for i in sorted(remaining):
        yield [chains[i]]


def _local(grid, pt):
    from scene_geometry import mm
    return [mm((pt[i]-grid["origin_lon_lat"][i])*grid["meters_per_degree"][i]) for i in (0, 1)]


def _port(name, piece, point, a, b):
    x, y, z = [v-u for u, v in zip(a, b)]
    length = math.hypot(x, y)
    if length == 0:
        raise ValueError("Coincident port samples")
    return dict(id=name, at_m=point, network=piece.network, level=piece.level, width_m=piece.width,
                heading_deg=round(math.degrees(math.atan2(x, y)) % 360, 3) % 360,
                grade=round(z/length, 6), crossfall=0)


def _pier(grid, run, pier):
    from scene_geometry import mm
    x, y = _local(grid, pier)
    # The adjusted seam determines the cap. Retain only the original footing.
    _, _, foot, _, radius = pier
    candidates = []
    for a, b, u, v in zip(run.samples, run.samples[1:], run.stations, run.stations[1:]):
        dx, dy = b[0]-a[0], b[1]-a[1]
        t = max(0, min(1, ((x-a[0])*dx + (y-a[1])*dy)/(dx*dx+dy*dy)))
        candidates.append((math.hypot(x-a[0]-t*dx, y-a[1]-t*dy), mm(u+t*(v-u))))
    error, station = min(candidates)
    if error > .005:
        raise ValueError("Trial support outside centerline")
    # Inscribe a square in the reserved disc, allowing for projection and mm rounding.
    side = mm((radius-error-.003)*math.sqrt(2))
    return [station, 0, side, side, foot]


def _carrier(row, chain, suffix):
    from scene_geometry import Run, mm
    piece = chain[0]
    grid, site = row["grid"], row["site"]
    path = list(piece.path)
    for next_piece in chain[1:]:
        path.extend(next_piece.path[1:])
    points = [[*_local(grid, p), mm(p[2])] for p in path]
    start = _port("start_"+suffix, piece, points[0], *points[:2])
    end = _port("end_"+suffix, piece, points[-1], *points[-2:])
    record = dict(id="run_"+suffix, start=start["id"], end=end["id"],
                  via=[[*pt, piece.width, 0] for pt in points[1:-1]])
    site["ports"].extend([start, end])
    site["runs"].append(record)
    run = Run(record, {p["id"]: p for p in (start, end)}, piece.params.get("lanes", 1))

    def add(name, **params):
        child = name+"_"+suffix
        site["objects"].append(dict(id=child, build=dict(mode="generator", id=name+"_v1", params=params)))
        if all(p.source == piece.source for p in chain):
            row["child_sources"][child] = piece.source
        return child

    owner = add(piece.network, run=record["id"], **piece.params)
    if piece.depth:
        piers = sorted(_pier(grid, run, p) for part in chain for p in part.piers)
        add("bridge", carrier=run.id, form="slab", thickness_m=mm(piece.depth), piers=piers)
    if piece.network == "road" and not piece.depth:
        # Match the kit's cut at every station, including bend tangents. Protect
        # the full strip from its lowest edge to the higher end plus headroom.
        for i, (a, b) in enumerate(zip(run.sections, run.sections[1:])):
            z = [a[0][2], b[0][2]]
            ring = [list(pt[:2]) for pt in (a[0], a[-1], b[-1], b[0])]
            site["reserves"].append(dict(id=f"free_{suffix}_{i}", owner=owner, outer_m=ring,
                                         bottom_m=min(z), top_m=mm(max(z)+HEADROOM_M)))
    for part in chain:
        coverage = row["coverage"].setdefault(part.window, dict(rail=[], road=[]))
        coverage[piece.network].append(part.index)
    row["evidence"][owner] = dict(samples=dict(Counter(pt[4] for pt in path)),
                                  omitted_end_samples=sum(p.trimmed for p in chain),
                                  sources=list(dict.fromkeys(p.source for p in chain)),
                                  joins=sum(a.window != b.window for a, b in zip(chain, chain[1:])),
                                  way_joins=sum(a.source != b.source for a, b in zip(chain, chain[1:])))


def _scene(kit, grid, chain, suffix, lower=()):
    from scene_builder import generate_scene
    scene_id = "scene_" + suffix
    site = dict(schema="jh.scene.v1", id=scene_id, grid=grid["id"], ports=[], runs=[], objects=[], reserves=[])
    row = dict(window=chain[0].window, grid=grid, site=site, coverage={}, child_sources={},
               provisional=True, evidence={})
    _carrier(row, chain, suffix)
    for road in lower:
        _carrier(row, [road], digest([road.source, road.window])[:24])
    generate_scene(site, dict(kit=kit, world_key=grid["world_key"]))
    return dict(row, external_ports=sorted(p["id"] for p in site["ports"]),
                windows=sorted(row["coverage"]), sources=sorted({p.source for p in chain+list(lower)}))


def _collect(data, pieces, roads, crossings, skipped, degree):
    window, features = data["window"], data["features"]
    reconstruction = data.get("reconstruction", {})
    raw_tracks = reconstruction.get("runs", [])
    tracks, edges = defaultdict(list), defaultdict(list)
    for i, run in enumerate(raw_tracks):
        f = features[run["feature"]]
        for j, point in enumerate(run["path"]):
            if point[5]:
                degree[point[5]] += 1 if j in (0, len(run["path"])-1) else 2
        try:
            track = _rail(window, i, run, f)
            tracks[run["feature"]].append(track)
            pieces[track.key] = track
        except ValueError as error:
            skipped[str(error)] += 1
    for edge in data.get("graph", {}).get("edges", []):
        edges[edge["feature"]].append(edge)
    for i, feature in enumerate(features):
        if feature.get("design", {}).get("structure") != "bridge":
            continue
        try:
            road = _road(window, i, feature, edges[i])
            pieces[road.key] = road
        except ValueError as error:
            skipped[str(error)] += 1
    # A layer number alone is no height evidence. A single source may appear
    # in multiple disjoint sections, so only use unambiguous checked crossings.
    for check in reconstruction.get("checks", []):
        crossing = data["crossings"][check["crossing"]]
        if crossing["kind"] != "elevated":
            continue
        i = crossing["b"]
        if (check.get("order") != "ordered" or check.get("upper") != "a"
                or check.get("a", {}).get("status") not in ("observed", "restored")
                or crossing.get("evidence", {}).get("road_z_m") is None
                or len(tracks[crossing["a"]]) != 1
                or features[i].get("design", {}).get("structure") != "ground"):
            skipped["Crossing lacks a single supported track above a ground road"] += 1
            continue
        track, = tracks[crossing["a"]]
        if not track.depth:
            skipped["No span above road"] += 1
            continue
        try:
            road = _road(window, i, features[i], edges[i])
        except ValueError as error:
            skipped[str(error)] += 1
            continue
        roads[road.key] = road
        crossings[track.key].append(road.key)


def prepare(root, state, kit):
    """Prepare private preview inputs. Never claim an inferred level as surveyed clearance."""
    if not {"rail_v1", "road_v1", "bridge_v1"} <= getattr(kit, "scene_generators", {}).keys():
        raise ValueError("Use a Studio kit with transport generators")
    base = production.folder(root, state["run"])
    result = production.read(base, state["result"])
    seams = production.read(base, result["seams"])
    grids, pieces, roads = {}, {}, {}
    crossings, skipped, degree = defaultdict(list), Counter(), Counter()
    for tile in sorted(state["tiles"], key=lambda t: t["window"]):
        window = tile["window"]
        if result["sources"].get(window) != tile["source"]:
            raise ValueError("Stale transport snapshot")
        data = production.tile_data(base, tile)
        tile_seams.apply(data, seams, window)
        if window in result["environments"]:
            data["environment"] = production.read(base, result["environments"][window])
        grid = data["environment"]["grid"]
        if (grid["id"] != "grid_"+window or grid["axes"] != ["east", "north", "up"]
                or data["environment"]["inputs"] != result["inputs"]):
            raise ValueError("Wrong transport grid")
        grids[window] = grid
        _collect(data, pieces, roads, crossings, skipped, degree)
    rows, assigned = {}, set()
    chains = list(_chains(pieces, seams["seams"]))
    counts = Counter(c[0].source for c in chains)
    # Project geographical samples once into the central frame, before the
    # builder computes bearings, widths or cuts. Ownership stays with the start.
    center = next((t["window"] for t in state["tiles"] if t.get("x") == t.get("y") == 0), min(grids))
    grid = grids[center]
    supported = []
    for chain in chains:
        first = chain[0]
        if any(grids[p.window][k] != grid[k] for p in chain for k in ("world_key", "elevation")):
            raise ValueError("Incompatible transport grids")
        if first.network == "rail" and not any(pt[4] in ("observed", "restored")
                                               for part in chain for pt in part.path):
            skipped["Only estimated rail heights"] += 1
            continue
        if any(pt[2] is None for part in chain for pt in part.path):
            skipped["Incomplete rail alignment"] += 1
            continue
        supported.append(chain)

    def compile_group(group):
        chain = [p for c in group for p in c]
        first = chain[0]
        # Fragment IDs discriminate disjoint or unresolved ends of the same way.
        identity = [first.network, *(c[0].source for c in group)]
        if any(counts[c[0].source] > 1 for c in group):
            identity.extend([first.path[0][:2], chain[-1].path[-1][:2]])
        suffix = digest(identity)[:24]
        row, lower = None, []
        # Bind the lower road once. Other tracks keep their own owners. A district
        # edit checks their combined clearances in a single assembly frame.
        for key in sorted({k for part in chain for k in crossings[part.key]} - assigned):
            try:
                row = _scene(kit, grid, chain, suffix, lower+[roads[key]])
                lower.append(roads[key])
                assigned.add(key)
            except ValueError as error:
                skipped["Underpass: "+str(error)] += 1
        if row is None:
            try:
                row = _scene(kit, grid, chain, suffix)
            except ValueError as error:
                if len(group) > 1:
                    for single in group:
                        compile_group([single])
                else:
                    skipped["Carrier: "+str(error)] += 1
                return
        uid = row["site"]["id"]
        if uid in rows:
            raise ValueError("Duplicate scene "+uid)
        rows[uid] = row
    for group in _continuous(supported, degree):
        compile_group(group)
    objects = [obj["build"] for row in rows.values() for obj in row["site"]["objects"]]
    evidence = [item for row in rows.values() for item in row["evidence"].values()]
    report = dict(provisional=True, scenes=len(rows), generators=dict(Counter(o["id"] for o in objects)),
                  way_joins=sum(e["way_joins"] for e in evidence),
                  piers=sum(len(o["params"].get("piers", ())) for o in objects),
                  underpasses=len(assigned), joins=sum(e["joins"] for e in evidence),
                  omitted_end_samples=sum(e["omitted_end_samples"] for e in evidence),
                  skipped=dict(sorted(skipped.items())))
    return rows, report
