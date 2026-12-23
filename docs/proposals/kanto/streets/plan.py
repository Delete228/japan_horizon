#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Metric, fictional Akihabara pilot. Axes are east, north and up in meters."""

import json
from math import ceil, cos, hypot, pi, sin
from pathlib import Path
import sys

EXTENT = [-120, -72, 332, 600]
NORTH_BANK = [[-120, -10], [60, -10], [115, -22], [190, -22], [240, -18], [332, -18]]
WIDTH = {"arterial": 14, "local": 8, "service": 5, "access": 5}
# Only these street axes can carry traffic across a rail deck in this pilot.
CROSSINGS = {"sobu": {"repair", "west", "chuo", "east", "showa"},
             "yamanote": {"return", "myojin"}}
# The simulation represents a street by a constant width. Use four six-metre
# steps after the last supports. These joints are not intersections.
FLARE = {f"chuo_flare_{i}": 14.5+i for i in range(4)}
WIDTH_BY_ID = {"west": 7, "arcade": 7, "reveal": 7, "chuo_north": 18, **FLARE}
STREETS = [
    ("chuo", "arterial", 0, [-72, 0, 56, 108, 160]),
    *((name, "arterial", 0, [160+6*i, 166+6*i]) for i, name in enumerate(FLARE)),
    ("chuo_north", "arterial", 0, [184, 192, 246, 330, 432, 552, 600]),
    ("west", "local", -52, [0, 56, 108, 192, 330, 432, 552, 600]),
    ("arcade", "local", 68, [0, 108]),
    ("east", "local", 224, [0, 56, 165, 225, 246, 284]),
    ("repair", "service", -94, [0, 56, 108, 192]),
    ("loading", "service", 36, [0, 56, 108]),
    ("return", "local", [-120, -94, -52, 0, 36, 68, 155.5, 224, 307, 332], 0),
    ("reveal", "local", [-120, -94, -52, 0, 36, 68], 108),
    ("north", "local", [-120, -94, -52, 0], 192),
    ("myojin", "local", [0, 224, 307], 246),
    ("terminal_south", "service", [202, 224], 165),
    ("terminal_west", "service", 202, [165, 225]),
    ("terminal_north", "service", [202, 224], 225),
    ("workshops", "service", [-120, -94, -52, 0, 36], 56),
    ("east_bay", "service", [224, 307, 332], 56),
    ("showa", "arterial", 307, [0, 56, 246, 284]),
    ("station_lane", "access", 155.5, [0, 95, 108]),
    ("frontage", "access", [68, 155.5], 108),
    ("parts", "local", [-120, -52, 0, 58, 100], 330),
    ("annex", "service", [-52, 0, 58, 100], 432),
    ("outer", "arterial", [-120, -52, 0, 58, 100], 552),
    ("backstreet", "service", 58, [330, 432, 552]),
]


def ground(y):
    t = min(1, max(0, -y/38))
    return 1.25*t*t*(3-2*t)


def point(x, y):
    return [round(x, 5), round(y, 5), round(ground(y), 5)]


def roads():
    sections, nodes = [], {}
    for name, kind, xs, ys in STREETS:
        corners = [(x, ys) for x in xs] if isinstance(xs, list) else [(xs, y) for y in ys]
        for x, y in corners:
            nodes.setdefault((x, y), []).append(name)
        path = []
        for (x, y), (u, v) in zip(corners, corners[1:]):
            steps = ceil(hypot(u-x, v-y) / 2) if y < 0 else 1
            path.extend(point(x+(u-x)*i/steps, y+(v-y)*i/steps) for i in range(steps))
        path.append(point(*corners[-1]))
        sections.append(dict(id=name, kind=kind, width=WIDTH_BY_ID.get(name, WIDTH[kind]), points=path))
    # Allow for the swept path of the station and north turns. Other nodes
    # fit in the width of the wider road and need no added pavement.
    aprons = {(0, 0): 10.5, (0, 192): 10.5, (-52, 192): 8.75, (-52, 108): 8.75,
              (0, 108): 10.5, (68, 108): 6, (68, 0): 6, (155.5, 108): 3.4,
              (202, 165): 7.25, (224, 165): 7.5, (224, 225): 7.5, (202, 225): 8,
              (224, 246): 8, (307, 246): 10.5, (-52, 552): 9, (0, 552): 11}
    junctions = []
    for (x, y), names in nodes.items():
        if len(names) > 1 and not all(name.startswith("chuo") for name in names):
            radius = max(r["width"]/2 for r in sections if r["id"] in names)
            junctions.append(dict(id=f"j{len(junctions)}", center=point(x, y),
                                  streets=names, radius=aprons.get((x, y), radius)))
    return sections, junctions


# The driver holds the outer northbound lane on Chuo. All turn endpoints are
# tangent to the connecting straights. Right turns cross opposing traffic.
CORNERS = [(-5.25, -65), (-5.25, 190), (-50, 190), (-50, 110),
           (70, 110), (70, -2), (5.25, -2), (5.25, -65)]


def drive():
    samples = []

    def straight(a, b):
        n = ceil(hypot(b[0]-a[0], b[1]-a[1]))
        samples.extend(point(a[0]+(b[0]-a[0])*i/n, a[1]+(b[1]-a[1])*i/n) for i in range(n))

    def direction(a, b):
        length = hypot(b[0]-a[0], b[1]-a[1])
        return (b[0]-a[0])/length, (b[1]-a[1])/length

    previous = CORNERS[0]
    for a, b, c, r in zip(CORNERS, CORNERS[1:], CORNERS[2:], [7, 7, 7, 10, 10, 7]):
        dx, dy = direction(a, b)
        ux, uy = direction(b, c)
        entry = b[0]-r*dx, b[1]-r*dy
        straight(previous, entry)
        n = ceil(r*pi/2)
        for i in range(n):
            theta = i*pi/(2*n)
            samples.append(point(entry[0]+r*(dx*sin(theta)+ux*(1-cos(theta))),
                                 entry[1]+r*(dy*sin(theta)+uy*(1-cos(theta)))))
        previous = b[0]+r*ux, b[1]+r*uy
    straight(previous, CORNERS[-1])
    return samples + [point(*CORNERS[-1])]


def block(name, x, y, u, v, height, cut=0, base=0):
    ring = [[x, y], [u, y], [u, v], [x, v]]
    if cut:
        ring[-1:] = [[x+cut, v], [x, v-cut]]
    return dict(id=name, footprint=ring, height=height, base=base)


def buildings():
    lots = [
        block("radio_kaikan", 78, 67, 111, 95, 43, 2),
        block("sofmap", 112, 60, 130, 95, 26),
        block("namco", 131, 58, 151, 95, 33),
        block("atre", 87, 118, 123, 168, 11),
        block("station", 124, 118, 160, 175, 10),
        block("radio_center", 13, 124, 82, 149, 11.6),
        dict(id="yodobashi", base=0, height=44, footprint=[
            [255, 156], [295, 156], [295, 232], [289, 238], [239, 238],
            [233, 232], [233, 178], [234, 171], [237, 165], [242, 160], [248, 157]]),
    ]

    def row(x, u, y, v, widths, heights):
        cursor = x
        # Reverse adjacent frontages to avoid mirrored facades across a seam.
        if y in (33, 66, 84, 141, 203):
            widths = widths[::-1]
        if y in (33, 84, 164, 220):
            heights = heights[1:] + heights[:1]
        for index, span in enumerate(widths):
            end = cursor + span
            cut = min(2, span/3) if index % 3 == 0 else 0
            h = heights[index]
            if y < 153 and v > 135:
                h = 11.4 if index == 1 else 11.6
            lots.append(block(f"shop_{len(lots)}", cursor, y, end, v, h, cut, ground(y)))
            cursor = end + 1
        assert cursor == u+1, (x, u, y, cursor-1)

    # Narrow shops share back lanes. Different frontages on opposite sides.
    for y, v in [(11, 31), (33, 46), (66, 82), (84, 97), (119, 139),
                 (141, 159), (164, 181), (203, 218), (220, 239)]:
        row(-119, -103, y, v, [6, 9], [12, 22])
        row(-85, -62, y, v, [9, 6, 6], [19, 10, 15])
        row(-42, -13, y, v, [8, 9, 10], [24, 28, 35])
    for y, v in [(11, 25), (27, 46), (66, 80), (82, 97)]:
        row(13, 30, y, v, [6, 10], [24, 33])
        row(42, 60, y, v, [9, 8], [16, 38 if y == 82 else 12])
    row(13, 79, 154, 181, [12, 6, 10, 16, 7, 10], [29, 19, 23, 37, 19, 22])
    row(13, 146, 216, 237, [12, 11, 7, 8, 16, 19, 9, 11, 8, 23], [36, 25, 22, 23, 46, 32, 21, 16, 21, 28])
    row(78, 151, 11, 27, [13, 8, 20, 12, 16], [19, 12, 23, 28, 18])
    row(78, 151, 29, 48, [8, 9, 11, 9, 12, 6, 12], [13, 17, 28, 12, 14, 20, 24])
    row(234, 261, 11, 46, [16, 10], [27, 30])
    row(234, 261, 66, 109, [10, 16], [18, 16])
    row(234, 261, 255, 282, [9, 8, 8], [25, 30, 18])
    row(-118, -15, -71, -47, [12, 18, 8, 9, 14, 23, 13], [15, 12, 19, 16, 23, 24, 35])
    row(15, 151, -71, -47, [8, 13, 33, 16, 18, 12, 20, 9], [33, 29, 19, 24, 16, 17, 27, 20])
    # The lane runs along the edge of these shops. There is no opening
    # across the rail deck at the side of the arcade.
    seams = [9, 31, 54, 74, 95, 106, 118]
    for i, (a, b) in enumerate(zip(seams, seams[1:])):
        lots.append(block(f"under_rail_{i}", 160, a, 181, b, 6.4))
    # The crossing ends at shops, with the river behind them. Extend the
    # low shop under the rail span. The corner shop catches the southern view.
    for x, u, h in [(118, 132, 17), (133, 145, 22), (146, 159, 28),
                    (159, 181, 6.2), (182, 195, 19)]:
        lots.append(block(f"shop_{len(lots)}", x, -20, u, -9, h, base=ground(-9)))
    # Finish the east-facing backs of the existing blocks, preserving all
    # earlier shop IDs. The larger parcels reach the new Showa frontage.
    row(262, 295, 11, 46, [14, 18], [19, 25])
    row(262, 295, 66, 109, [20, 12], [28, 17])
    row(262, 295, 255, 282, [15, 17], [24, 32])
    row(234, 295, 111, 132, [20, 19, 20], [22, 13, 17])
    for i, (x,u) in enumerate([(233, 252), (253, 273), (274, 294)]):
        lots.append(block(f"sobu_shops_{i}", x, 136, u, 149, 11.6))
    # A shallow slice of the opposite Showa frontage terminates the view
    # from the T. Keep the railway span occupied below its clearance plane.
    for y, v, h in [(10, 27, 27), (28, 47, 16), (63, 78, 20), (79, 102, 28),
                    (103, 116, 12), (117, 133, 25), (134, 154, 11.6),
                    (155, 172, 20), (173, 184, 24), (185, 202, 34),
                    (203, 221, 16), (222, 283, 23)]:
        lots.append(block(f"shop_{len(lots)}", 320, y, EXTENT[2], v, h))
    lots.append(block("shop_180", 78, 54, 111, 66, 19))
    # Fill the space on the south side of the new eastbound crossing.
    row(13, 82, 199, 214, [13, 22, 14, 17], [25, 18, 32, 20])
    row(87, 151, 181, 214, [19, 23, 20], [20, 43, 26])
    for i, (a, b) in enumerate([(118, 148), (148, 175), (175, 238), (254, 284)]):
        lots.append(block(f"station_bays_{i}", 160, a, 181, b, 6.4))

    # Street-facing parcels in metres. One through-lot between Chuo and
    # the quieter west street avoids a hidden road down the middle.
    def strip(x, u, start, end, sections):
        cursor = start
        for length, height in sections:
            lots.append(block(f"shop_chuo_{len(lots)}", x, cursor, u, cursor+length, height))
            cursor += length + 1
        assert cursor == end + 1, (x, start, end, cursor)

    # Parts shops, a pair of larger retail anchors, then the long approach
    # to the crossroads. Offset the seams and leave room at the corners.
    strip(-46, -13, 241, 322, [(12, 22), (9, 32), (15, 28), (10, 17), (13, 31), (17, 39)])
    strip(13, 54, 256, 322, [(16, 34), (11, 22), (9, 27), (14, 18), (12, 26)])
    strip(-45, -14, 338, 426, [(34, 44), (14, 18), (9, 17), (28, 31)])
    strip(14, 52, 338, 426, [(23, 27), (42, 49), (21, 25)])
    strip(-46, -13, 438, 541, [(18, 29), (13, 15), (10, 23), (32, 36), (26, 22)])
    strip(13, 53, 438, 541, [(23, 40), (17, 22), (30, 24), (15, 32), (14, 15)])
    strip(-46, -14, 564, 600, [(20, 25), (15, 17)])
    strip(14, 47, 565, 600, [(35, 82)])
    # Lower west-side workshops and the opposite service fronts.
    strip(-96, -58, 241, 322, [(33, 14), (18, 20), (28, 11)])
    strip(-86, -59, 338, 540, [(32, 16), (22, 11), (29, 14), (40, 21), (34, 10), (40, 17)])
    strip(-99, -59, 564, 600, [(36, 21)])
    strip(64, 98, 338, 426, [(45, 19), (42, 27)])
    strip(64, 98, 438, 541, [(40, 16), (26, 20), (35, 26)])
    strip(61, 98, 564, 600, [(36, 25)])
    strip(56, 98, 258, 322, [(36, 21), (27, 14)])
    # The raised island is one closed ground ring. Both the street mesh
    # and the contact solver leave the road on all four sides open.
    lots.append(dict(id="terminal_island", base=0, height=0.32, footprint=[
        [211, 174], [215, 174], [218, 177], [218, 214],
        [215, 217], [211, 217], [208, 214], [208, 177]]))
    lots.append(block("shop_242", 101, 256, 127, 281, 25))
    lots.append(block("shop_243", 128, 256, 151, 281, 36))
    # Station-side back walls face the traffic loop across a low, sheltered square.
    lots.append(block("sobu_shops_3", 183, 135, 215, 149, 11.6))
    lots.append(block("shop_245", 183, 12, 212, 49, 20))
    lots.append(block("shop_246", 183, 51, 213, 91, 24))
    lots.append(block("shop_247", 183, 92, 212, 132, 28))
    lots.append(block("shop_248", 183, 234, 213, 240, 13))
    lots.append(block("shop_249", 183, 256, 214, 281, 24))
    return lots


def planted_edges():
    """Short pedestrian rails beside planted pockets, staggered across Chuo."""
    for x, runs in [
        (-10.25, [(275, 282), (301, 308), (369, 377), (395, 402), (466, 475), (511, 519)]),
        (10.25, [(270, 278), (300, 307), (358, 365), (400, 409), (458, 466), (506, 514)]),
    ]:
        for start, end in runs:
            yield [x, start, x, end]


def plan():
    sections, nodes = roads()
    return dict(extent=EXTENT, plantedEdges=list(planted_edges()), northBank=NORTH_BANK, roads=sections, junctions=nodes, buildings=buildings(),
                upper=[block("atre_upper", 124, 118, 160, 133, 18, base=10),
                       block("atre_south", 87, 118, 123, 134, 15.2, base=11),
                       block("atre_north", 87, 154, 123, 168, 3.8, base=11),
                       block("hotel_upper", 160, 11, 181, 117, 22, base=16),
                       block("showa_upper", 299.8, 0, 314.2, 284, 2, base=21.5)],
                rail=[block("sobu", -120, 135, 332, 153, 2.2, base=12.5),
                      block("yamanote", 160, -72, 181, 284, 2, base=7)],
                bollards=[point(78, y) for y in (98, 100, 102, 104, 112, 114, 116, 118)]
                + [point(x, 99) for x in range(82, 151, 3)]
                + [point(x, 112) for x in range(82, 160, 3)]
                + [point(x,y) for x,y in [(218.5,239), (229.5,252.8), (298,239), (316,252)]],
                loadingBay=[[87, 105.5], [91, 102.5], [106, 102.5], [110, 105.5]],
                drive=drive())


def check(data):
    """Validate the authored blockout geometry before passing it to a viewer."""
    roads = data['roads']
    junctions = data['junctions']
    sites = data['buildings']
    drive = data['drive']

    def distance(p, a, b):
        return hypot(*(v-max(lo, min(hi, v)) for v, lo, hi in zip(p[:2], a, b)))

    def bounds(site):
        axes = list(zip(*site["footprint"]))
        return tuple(map(min, axes)), tuple(map(max, axes))

    # A repeated ID would make asset selection and the blockout disagree.
    objects = roads + sites + data["rail"] + data["upper"]
    assert len({s["id"] for s in objects}) == len(objects)
    # Every geometric street intersection has exactly one shared graph node.
    assert len({n['id'] for n in junctions}) == len(junctions)
    for i, r in enumerate(roads):
        (x, y, _), (u, v, _) = r["points"][0], r["points"][-1]
        for t in roads[:i]:
            (a, b, _), (e, f, _) = t["points"][0], t["points"][-1]
            if max(x, a) <= min(u, e) and max(y, b) <= min(v, f):
                if all(s["id"].startswith("chuo") for s in (r, t)):
                    assert t["points"][-1] == r["points"][0]
                    continue
                shared = [n for n in junctions if {t["id"], r["id"]} <= set(n["streets"])]
                assert len(shared) == 1
                p = shared[0]["center"]
                assert p in r["points"] and p in t["points"]

    for i, site in enumerate(sites):
        a, b = bounds(site)
        for other in sites[:i] + data["rail"]:
            c, d = bounds(other)
            if a[0] < d[0] and a[1] < d[1] and b[0] > c[0] and b[1] > c[1]:
                assert site["base"] + site["height"] < other["base"], (site["id"], other["id"])
        for n in junctions:
            assert distance(n["center"], a, b) >= n["radius"] + 1, (site["id"], n["center"])
        for r in roads:
            p, q = r["points"][0], r["points"][-1]
            assert any(b[k] + r["width"]/2 + 1 <= p[k] or a[k] - r["width"]/2 - 1 >= q[k]
                       for k in (0, 1)), (site["id"], r["id"])
    assert set(CROSSINGS) == {r["id"] for r in data["rail"]}
    for span in data["rail"]:
        a, b = bounds(span)
        crossings = set()
        for r in roads:
            p, q = r["points"][0], r["points"][-1]
            if all(p[k] <= b[k] and q[k] >= a[k] for k in (0, 1)):
                crossings.add(r["id"])
                assert span["base"] - max(p[2], q[2]) >= 5
        assert crossings == CROSSINGS[span["id"]], (span["id"], crossings)

    # Preserve both conditions. The south lane remains open beside namco,
    # and occupied bays prevent a cross-track shortcut through the shops.
    by_id = {s["id"]: bounds(s) for s in sites}
    arcade = by_id["namco"][1]
    station = by_id["station"][0]
    deck = next(r for r in data["rail"] if r["id"] == "yamanote")
    west_edge, east_edge = (p[0] for p in bounds(deck))
    upper = {b["id"]: b for b in data["upper"]}
    hotel = upper["hotel_upper"]
    assert bounds(hotel)[0][0] == west_edge and bounds(hotel)[1][0] == east_edge
    assert hotel["base"] - deck["base"] - deck["height"] >= 6
    jr = next(b for b in sites if b["id"] == "station")
    atrium = upper["atre_upper"]
    assert atrium["base"] == jr["base"] + jr["height"]
    assert bounds(atrium)[0] == station and bounds(atrium)[1][0] <= west_edge
    sobu = next(r for r in data["rail"] if r["id"] == "sobu")
    assert max(bounds(b)[1][1] for b in (atrium, hotel)) < bounds(sobu)[0][1]
    # Three storeys in the centre, four extra on the south, one on the north.
    body = next(b for b in sites if b["id"] == "atre")
    for key, levels in [("atre_south", 4), ("atre_north", 1)]:
        wing = upper[key]
        assert wing["base"] == body["height"] and wing["height"] == 3.8 * levels
        a, b = bounds(wing)
        assert all(distance(p, *bounds(body)) == 0 for p in (a, b))
        assert b[1] < bounds(sobu)[0][1] or a[1] > bounds(sobu)[1][1]
    assert upper["showa_upper"]["base"] > sobu["base"] + sobu["height"] + 5
    lane = next(r for r in roads if r["id"] == "station_lane")
    first, last = lane["points"][0], lane["points"][-1]
    assert first[1] == 0 and arcade[1] < last[1] < station[1]
    assert lane["kind"] == "access"
    assert all(p[0] - lane["width"]/2 >= arcade[0]+2 and
               p[0] + lane["width"]/2 <= west_edge-2 for p in lane["points"])
    joins = [j for j in junctions if lane["id"] in j["streets"]]
    assert len(joins) == 2 and joins[0]["center"] == first and "return" in joins[0]["streets"]
    assert joins[1]["center"] == last and "frontage" in joins[1]["streets"]
    frontage = next(r for r in roads if r["id"] == "frontage")
    assert frontage["points"][-1] == last
    assert any({"reveal", "arcade", "frontage"} <= set(j["streets"]) for j in junctions)
    for r in (lane, frontage):
        for post in data["bollards"]:
            assert distance(post, r["points"][0], r["points"][-1]) >= r["width"]/2 + 0.2
    cursor = 9
    shops = [s for s in sites if s["id"].startswith("under_rail_")]
    for s in sorted(shops, key=lambda s: bounds(s)[0][1]):
        (x, y), (u, v) = bounds(s)
        if v > cursor:
            assert s["footprint"] == [[x, y], [u, y], [u, v], [x, v]]
            assert y <= cursor and x == west_edge and u >= east_edge
            assert s["base"] == 0 and 3 <= s["height"] < deck["base"]
            cursor = v
    assert cursor >= station[1] and by_id["station"][1][0] == west_edge

    # The view across the zebra must end at a shop, with dry land behind it.
    bank = data["northBank"]
    assert all(a[0] < b[0] for a, b in zip(bank, bank[1:]))
    assert any(a[0] < first[0] < b[0] and b[1] == -9 for a, b in by_id.values())
    for (x, y), (u, v) in by_id.values():
        if y < 0 and v > -42:
            for (a, b), (c, d) in zip(bank, bank[1:]):
                if a < u and c > x:
                    for t in [max(x, a), min(u, c)]:
                        assert y > b + (t-a)*(d-b)/(c-a)

    # Test a 2.5 m corridor along the chosen lane, including the rounded aprons.
    for p in drive:
        clear = max(n["radius"]-distance(p, n["center"], n["center"]) for n in junctions)
        clear = max(clear, *(r["width"]/2-distance(p, r['points'][0], r['points'][-1]) for r in roads))
        assert clear >= 1.25, p
        assert all(hypot(p[0]-x, p[1]-y) > 1.5 for x, y, _ in data['bollards'])
    length = 0
    for p, q in zip(drive, drive[1:]):
        dx, dy = q[0]-p[0], q[1]-p[1]
        run = hypot(dx, dy)
        assert 0 < run <= 1.001 and abs(q[2]-p[2])/run <= .05
        length += run
        # On straights the lane offset must face left of travel.
        if dx == 0:
            axis = min((0, -52, 68), key=lambda x: abs(p[0]-x))
            assert (p[0]-axis)*dy < 0
        if dy == 0:
            axis = min((0, 108, 192), key=lambda y: abs(p[1]-y))
            assert (p[1]-axis)*dx > 0
    assert 500 <= length <= 800
    return length


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] not in ([], ["--json"], ["--write"]):
        sys.exit("Run python3 plan.py [--write | --json] without -O")
    data = plan()
    length = check(data)
    if "--json" in sys.argv:
        print(json.dumps(data, separators=(",", ":")))
    else:
        output = Path(__file__).with_name("streets.svg")
        from sheet import drawing
        rendered = drawing(data, length).encode()
        if "--write" in sys.argv:
            output.write_bytes(rendered)
        elif output.read_bytes() != rendered:
            sys.exit("Unexpected drawing. Regenerate with --write and review.")
        print(f"Verified {length:.2f} m and {len(data['junctions'])} junctions.")
