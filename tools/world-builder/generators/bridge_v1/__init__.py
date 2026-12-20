# SPDX-License-Identifier: GPL-3.0-only

from itertools import pairwise
from math import sqrt

from mesh import Mesh
from records import EPS, enum, length, require, sequence, turn
from scene_geometry import area, clip, cut, extrude, intersects, local, mm


def validate(obj, ctx):
    path = obj["id"] + ".build.params"
    p = obj["build"]["params"]
    run = ctx.runs[p["carrier"]]
    enum(p["form"], "slab girder arch truss", path + ".form")
    length(p["thickness_m"], path + ".thickness_m", 0.001)
    for i, pier in enumerate(sequence(p["piers"], path + ".piers", 0, 1024)):
        key = f"{path}.piers[{i}]"
        sequence(pier, key, 5, 5)
        s, t, width, size, foot = pier
        length(s, key, 0, run.length)
        length(t, key)
        length(width, key, 0.001)
        length(size, key, 0.001)
        length(foot, key, -1e9, 1e9)
        a, b = s - size / 2, s + size / 2
        require(0 <= a < b <= run.length, key, "bearing outside span")
        require(
            all(
                abs(t) + width / 2 <= run.width(x) / 2
                for x in (a, b, *[q for q in run.stations if a < q < b])
            ),
            key,
            "bearing outside carrier width",
        )


def draw(obj, ctx, result):
    p = obj["build"]["params"]
    path = obj["id"] + ".build.params"
    run = ctx.runs[p["carrier"]]
    carrier = ctx.carriers[run.id]["build"]["params"]
    bed = carrier.get("bed_m", 0)
    depth = p["thickness_m"]
    form = p["form"]
    piers = sorted(p["piers"])
    supports = sorted({0, run.length, *[pier[0] for pier in piers]})
    # Chords define the actual underside. End bearings use the maximum structural depth.
    sections = set(run.stations)
    if form in ("arch", "truss"):
        for a, b in pairwise(supports):
            sections.update(a + (b - a) * i / 16 for i in range(17))

    def thickness(s):
        if form in ("slab", "girder"):
            return depth
        for a, b in pairwise(supports):
            if a <= s <= b:
                f = (s - a) / (b - a)
                if form == "arch":
                    return depth * (1 - 0.75 * sqrt(max(0, 4 * f * (1 - f))))
                return depth * 0.25

    # Subdivide the exact carrier triangles in station/offset space. Rebuilding
    # a single quad across the full width would change crossfall at a bend.
    top_points = []
    bottom_points = []
    for (s, t), (start, end) in zip(pairwise(run.stations), pairwise(run.sections)):
        cuts = sorted({s, t, *[k for k in sections if s < k < t]})
        count = len(start) - 1
        for j in range(count):
            a, b, c, d = start[j], start[j + 1], end[j], end[j + 1]
            for tri in (
                ((*a, s, 0.0), (*b, s, 1.0), (*d, t, 1.0)),
                ((*a, s, 0.0), (*d, t, 1.0), (*c, t, 0.0)),
            ):
                for offset, (left, right) in enumerate(pairwise(cuts)):
                    part = cut(tri, lambda v, left=left: v[3] - left)
                    part = cut(part, lambda v, right=right: right - v[3])
                    for pair in pairwise(part[1:]):
                        piece = (part[0], *pair)
                        if turn(*piece) <= EPS:
                            continue
                        top = [(x, y, h - bed) for x, y, h, _, _ in piece]
                        lower = [(x, y, h - bed - thickness(k)) for x, y, h, k, _ in piece]
                        extrude(
                            result,
                            top,
                            lower,
                            "CONCRETE",
                            "#969498",
                            "deck",
                            lid=carrier.get("kind") == "monorail",
                        )
                        top_points.extend(top)
                        bottom_points.extend(lower)
                        if form == "truss" and j in (0, count - 1):
                            # Warren trusses on the two outer edges. The hollow
                            # center and triangular openings remain available.
                            side = 0 if j == 0 else 1
                            edge = cut(piece, lambda v, side=side: 0.13 - abs(v[4] - side))
                            for corners in pairwise(edge[1:]):
                                segment = (edge[0], *corners)
                                if turn(*segment) <= EPS:
                                    continue
                                for diagonal in (False, True):
                                    beam = []
                                    for x, y, h, station, _ in segment:
                                        f = (station - left) / (right - left)
                                        if offset % 2:
                                            f = 1 - f
                                        z = (
                                            h
                                            - bed
                                            - depth * (0.25 + 0.64 * f if diagonal else 0.89)
                                        )
                                        beam.append((x, y, z))
                                    under = [(x, y, h - depth * 0.11) for x, y, h in beam]
                                    extrude(result, beam, under, "METAL", "#3E6565", "truss")
                                    bottom_points.extend(under)
    result["deck"] = {
        "carrier": run.id,
        "form": form,
        "top_m": list(dict.fromkeys(top_points)),
        "underside_m": list(dict.fromkeys(bottom_points)),
    }
    origin = result["origin_m"]
    if form == "girder":
        for start, end in pairwise(run.sections):
            for a, b in ((start[0], end[0]), (start[-1], end[-1])):

                def member(pt):
                    e, n, z = pt
                    h = min(0.16, 0.2 * depth)
                    return local(origin, (e, n, z - bed - depth + h))

                for lod in ("near", "mid"):
                    result["geometry"][lod].beam(
                        member(a), member(b), min(0.17, 0.2 * depth), "METAL", "#335A64"
                    )
    result["piers"] = []
    for i, (s, t, width, size, foot) in enumerate(piers):
        center = run.point(s, t)
        e, n = run.tangent(s)
        ring = [
            (mm(center[0] + j * n + k * e), mm(center[1] - j * e + k * n))
            for j, k in (
                (-width / 2, -size / 2),
                (width / 2, -size / 2),
                (width / 2, size / 2),
                (-width / 2, size / 2),
            )
        ]
        expected = area(ring)
        support_area = sum(area(clip(tri, ring)) for tri in run.triangles)
        require(
            expected > EPS and abs(expected - support_area) < EPS,
            path + ".piers",
            "pier extends beyond the deck",
        )
        top = mm(center[2] - bed - depth)
        require(top > foot, f"{path}.piers[{i}]", "foot must be below the underside")
        obstacle = {"kind": "pier", "outer_m": ring, "bottom_m": foot, "top_m": top}
        require(
            not any(intersects(obstacle, b) for b in result["obstacles"] if b["kind"] == "pier"),
            path + ".piers",
            "overlapping piers",
        )
        result["obstacles"].append(obstacle)
        result["piers"].append({"at_m": [*center[:2], foot], "top_m": top, "s_m": s})
        if form == "truss":
            # A cap beam joins both trusses over the supporting column.
            section = run.width(s) / 2
            cap_size = min(size / 2, 0.5)
            cap = [
                (center[0] + (j - t) * n + k * e, center[1] - (j - t) * e + k * n, top)
                for j, k in (
                    (-section, -cap_size),
                    (section, -cap_size),
                    (section, cap_size),
                    (-section, cap_size),
                )
            ]
            for tri in ([cap[0], cap[1], cap[2]], [cap[0], cap[2], cap[3]]):
                extrude(
                    result,
                    [(x, y, z + 0.18 * depth) for x, y, z in tri],
                    tri,
                    "METAL",
                    "#3E6565",
                    "bearing",
                )
        length_m = top - foot
        for lod, mesh in result["geometry"].items():
            column = Mesh()
            column.box((0, length_m / 2, 0), (width, length_m, size), "CONCRETE", "#B8B4AD")
            if lod == "near":
                band = min(0.2, length_m * 0.2)
                for y in (band / 2, length_m - band / 2):
                    column.box((0, y, 0), (width + 0.001, band, size + 0.001), "METAL", "#6D767B")
            mesh.add(column, local(origin, (*center[:2], foot)), (n, 0, e))
