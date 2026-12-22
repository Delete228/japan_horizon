#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Metric, fictional Akihabara pilot. Axes are east, north and up in meters."""

import json
from math import ceil, cos, hypot, pi, sin
from pathlib import Path
import sys

EXTENT = [-120, -72, 292, 240]
NORTH_BANK = [[-120, -10], [60, -10], [115, -22], [190, -22], [240, -18], [292, -18]]
WIDTH = {"arterial": 14, "local": 8, "service": 5, "access": 5}
# Only these street axes can carry traffic across a rail deck in this pilot.
CROSSINGS = {"sobu": {"repair", "west", "chuo", "east", "showa"},
             "yamanote": {"return", "north"}}
# Each shared crossing is a vertex of every incident centerline.
STREETS = [
    ("chuo", "arterial", 0, [-72, 0, 56, 108, 192, 240]),
    ("west", "local", -52, [0, 56, 108, 192, 240]),
    ("arcade", "local", 68, [0, 108]),
    ("east", "local", 202, [0, 56, 192, 240]),
    ("repair", "service", -94, [0, 56, 108, 192]),
    ("loading", "service", 36, [0, 56, 108]),
    ("return", "local", [-120, -94, -52, 0, 36, 68, 155.5, 202, 275, 292], 0),
    ("reveal", "local", [-120, -94, -52, 0, 36, 68], 108),
    ("north", "local", [-120, -94, -52, 0, 202, 275], 192),
    ("workshops", "service", [-120, -94, -52, 0, 36], 56),
    ("east_bay", "service", [202, 275, 292], 56),
    ("showa", "arterial", 275, [0, 56, 192, 240]),
    ("station_lane", "access", 155.5, [0, 95, 108]),
    ("frontage", "access", [68, 155.5], 108),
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
        sections.append(dict(id=name, kind=kind, width=WIDTH[kind], points=path))
    # Open the original four turns and two new pinch points. Other nodes
    # fit in the width of the wider road and need no added pavement.
    aprons = {(0, 0): 10.5, (0, 192): 10.5, (-52, 192): 7.75, (-52, 108): 7.75,
              (155.5, 108): 3.4, (275, 192): 8.0}
    junctions = []
    for (x, y), names in nodes.items():
        if len(names) > 1:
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
        block("radio_kaikan", 78, 54, 111, 95, 43, 2),
        block("sofmap", 112, 60, 130, 95, 26),
        block("namco", 131, 58, 151, 95, 33),
        block("atre", 87, 118, 123, 168, 11),
        block("station", 124, 118, 160, 175, 10),
        block("radio_center", 13, 124, 82, 149, 5),
        dict(id="yodobashi", base=0, height=44, footprint=[
            [210, 156], [263, 156], [263, 179], [258, 184], [215, 184], [210, 179]]),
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
                h = 4.5 if index == 1 else 6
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
        row(42, 60, y, v, [9, 8], [16, 12])
    row(13, 79, 154, 181, [12, 6, 10, 16, 7, 10], [29, 19, 23, 37, 19, 22])
    row(13, 146, 205, 238, [12, 11, 7, 8, 16, 19, 9, 11, 8, 23], [36, 25, 22, 23, 46, 32, 21, 16, 21, 28])
    row(78, 151, 11, 27, [13, 8, 20, 12, 16], [19, 12, 23, 28, 18])
    row(78, 151, 29, 48, [8, 9, 11, 9, 12, 6, 12], [13, 17, 28, 12, 14, 20, 24])
    row(212, 239, 11, 46, [16, 10], [27, 30])
    row(212, 239, 66, 109, [10, 16], [18, 16])
    row(212, 239, 203, 238, [9, 8, 8], [25, 30, 18])
    row(-118, -15, -71, -47, [12, 18, 8, 9, 14, 23, 13], [15, 12, 19, 16, 23, 24, 35])
    row(15, 151, -71, -47, [8, 13, 33, 16, 18, 12, 20, 9], [33, 29, 19, 24, 16, 17, 27, 20])
    # The lane runs along the edge of these shops. There is no opening
    # across the rail deck at the side of the arcade.
    seams = [9, 31, 54, 74, 95, 106, 118]
    for i, (a, b) in enumerate(zip(seams, seams[1:])):
        lots.append(block(f"under_rail_{i}", 160, a, 181, b, 5.4))
    # The crossing ends at shops, with the river behind them. Extend the
    # low shop under the rail span. The corner shop catches the southern view.
    for x, u, h in [(118, 132, 17), (133, 145, 22), (146, 159, 28),
                    (159, 181, 5.2), (182, 195, 19)]:
        lots.append(block(f"shop_{len(lots)}", x, -20, u, -9, h, base=ground(-9)))
    # Finish the east-facing backs of the existing blocks, preserving all
    # earlier shop IDs. No additional parcel along the Kaikan frontage.
    row(240, 263, 11, 46, [10, 12], [19, 25])
    row(240, 263, 66, 109, [14, 8], [28, 17])
    row(240, 263, 203, 238, [11, 11], [24, 32])
    row(212, 263, 111, 132, [13, 17, 19], [22, 13, 17])
    for i, (x,u) in enumerate([(211, 232), (233, 248), (249, 260)]):
        lots.append(block(f"sobu_shops_{i}", x, 136, u, 149, 6.2))
    # A shallow slice of the opposite Showa frontage terminates the view
    # from the T. Keep the railway span occupied below its clearance plane.
    for y, v, h in [(10, 27, 27), (28, 47, 16), (63, 78, 20), (79, 102, 28),
                    (103, 116, 12), (117, 133, 25), (134, 154, 6),
                    (155, 172, 20), (173, 184, 24), (185, 202, 34),
                    (203, 221, 16), (222, 239, 23)]:
        lots.append(block(f"shop_{len(lots)}", 288, y, EXTENT[2], v, h))
    return lots


def plan():
    sections, nodes = roads()
    return dict(extent=EXTENT, northBank=NORTH_BANK, roads=sections, junctions=nodes, buildings=buildings(),
                upper=[block("atre_upper", 124, 118, 160, 133, 18, base=10),
                       block("hotel_upper", 160, 11, 181, 117, 22, base=16),
                       block("showa_upper", 267.8, 0, 282.2, 240, 2, base=21.5)],
                rail=[block("sobu", -120, 135, 292, 153, 2.2, base=12.5),
                      block("yamanote", 160, -72, 181, 240, 2, base=7)],
                bollards=[point(78, y) for y in (98, 100, 102, 104, 112, 114, 116, 118)]
                + [point(x, 99) for x in range(82, 151, 3)]
                + [point(x, 112) for x in range(82, 160, 3)]
                + [point(x,y) for x,y in [(196.5,185), (207.5,198.8), (266,185), (284,198)]],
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

    # Every geometric street intersection has exactly one shared graph node.
    assert len({n['id'] for n in junctions}) == len(junctions)
    for i, r in enumerate(roads):
        (x, y, _), (u, v, _) = r["points"][0], r["points"][-1]
        for t in roads[:i]:
            (a, b, _), (e, f, _) = t["points"][0], t["points"][-1]
            if max(x, a) <= min(u, e) and max(y, b) <= min(v, f):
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
            assert distance(n['center'], a, b) >= n['radius'] + 1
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


def drawing(data, length):
    parts = []
    emit = parts.append

    def path(d, color, width, extra=""):
        emit(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" {extra}/>')

    def label(x, y, text, size=17, attrs=""):
        if 'class="light"' in attrs:
            attrs += ' style="fill:#fbf8ef"'
        emit(f'<text x="{x}" y="{y}" font-size="{size}" {attrs}>{text}</text>')

    def points(rows):
        return "M" + " ".join(f"{p[0]:g},{p[1]:g}" for p in rows)

    ink, cream, blue, green = "#183844", "#fbf8ef", "#234db7", "#057766"
    colors = dict(arterial="#db7547", local="#687e90", service="#acbfc1", access="#a8957c")
    emit(f'''<svg xmlns="http://www.w3.org/2000/svg" width="1610" height="1000" viewBox="0 0 1610 1000" role="img" aria-labelledby="title desc">
<title id="title">Akihabara at street scale</title>
<desc id="desc">An original game proposal. Follow the left lane off Manseibashi, turn under the rail viaduct, reach the station corner and return. A second choice leads past Radio Kaikan and south alongside namco. The station entrance stays pedestrian.</desc>
<style>
text {{font-family:Arial,Helvetica,sans-serif;fill:{ink}}}
.b {{font-weight:bold}}
.cap {{font-weight:bold;letter-spacing:2px}}
.small {{font-weight:bold;letter-spacing:1px;fill:{ink}}}
.light {{fill:{cream};font-weight:bold}}
</style>
<defs><clipPath id="crop"><rect x="48" y="133" width="1030" height="780"/></clipPath></defs>
<rect width="1610" height="1000" fill="{cream}"/>''')
    label(48, 41, "JAPAN HORIZON   /   KANTO    •    1A", 16, 'class="cap"')
    label(46, 102, "Akihabara at street scale", 54, 'class="b"')
    for x, key, value in [(808, "DRIVE", f"{length:.0f} m"), (995, "STREETS", len(data["roads"])),
                          (1157, "JUNCTIONS", len(data["junctions"])), (1320, "LOTS", len(data["buildings"]))]:
        label(x+130, 54, key, 14, 'class="cap"')
        label(x+130, 95, value, 36, 'class="b"')
    emit('<g clip-path="url(#crop)"><g transform="translate(348 733) scale(2.5 -2.5)">')
    emit('<rect x="-120" y="-72" width="412" height="312" fill="#efece1"/>')
    bank = points(data["northBank"])
    emit(f'<path d="{bank}V-42H-120Z" fill="#aedbe1"/>')
    path("M-120-42H292" + bank, "#549499", 1)
    path("M-120-26Q-50-24 10-30T130-32T292-31", "#d9ebec", .7)
    path("M0-43V-9", ink, 22)
    path("M0-43V-9", cream, 20)
    # Keep the through route visible when comparing with the regional map.
    for r in data["roads"]:
        if r["kind"] == "arterial":
            path(points(r["points"]), "#fffefa", r["width"]+3)
    emit('<g id="side-streets">')
    for r in data["roads"]:
        if r["kind"] != "arterial":
            path(points(r["points"]), "#fffefa", r["width"]+3)
    for n in data["junctions"]:
        x, y, _ = n["center"]
        emit(f'<circle cx="{x}" cy="{y}" r="{n["radius"]}" fill="{colors["local"]}"/>')
    for r in reversed(data["roads"]):
        if r["kind"] != "arterial":
            path(points(r["points"]), colors[r["kind"]], r["width"])
    emit(f'<path d="{points(data["loadingBay"])}Z" fill="{colors["access"]}"/>')
    emit('</g>')
    for r in data["roads"]:
        if r["kind"] == "arterial":
            path(points(r["points"]), colors[r["kind"]], r["width"])
    path("M0-72V240", "#fbdeb8", .7)
    path("M-3.5-72V240M3.5-72V240", "#ffddb4", .32, 'stroke-dasharray="3 2"')
    path("M275 0V240", "#fbdeb8", .7)
    path("M271.5 0V240M278.5 0V240", "#ffddb4", .32, 'stroke-dasharray="3 2"')
    emit('<path d="M78 95H151V99H78ZM78 112H160V118H78ZM78 48H151V54H78ZM12 118H87V124H12ZM210 149H263V156H210Z" fill="#9bdac5"/>')
    landmarks = dict(radio_kaikan="#f8cb52", sofmap="#82b7db", namco="#f39070",
                     station=ink, atre="#b7cebb", radio_center="#5f9484", yodobashi="#e8b791")
    emit('<g id="buildings" stroke="#a3ada6" stroke-width=".35">')
    for lot in data["buildings"]:
        color = landmarks.get(lot["id"], "#cad2cc" if lot["height"] >= 22 else "#e0dcd1")
        if lot["id"].startswith(("under_rail_", "sobu_shops_")):
            color = "#977761"
        emit(f'<path d="{points(lot["footprint"])}Z" fill="{color}"/>')
    # Frontage fragments on Chuo-dori give a rhythm to the approach.
    emit('</g><g class="fronts">')
    for side in (-13, 13):
        for row, tone in [(13, "#32869f"), (26, "#c65a50"), (66, "#d0a433"), (83, "#c65a50"),
                          (167, "#32869f"), (205, "#c65a50"), (217, "#d0a433")]:
            path(f"M{side} {row}v10", tone, 1.7)
    emit('</g><g id="rail">')
    for d in ("M170.5-72V240", "M-120 144H292"):
        path(d, ink, 23, 'opacity=".14" transform="translate(1 -2)"')
        path(d, "#506876", 17)
        path(d, "#d6e0de", 14)
        path(d, "#7d9498", 12, 'stroke-dasharray="1 2"')
        path(d, "#4a646e", 9)
        path(d, "#d6e0de", 7)
        path(d, "#4a646e", 3)
        path(d, "#d6e0de", 1)
    emit('</g><g class="fronts">')
    path("M275 0V240", "#4a646e", 14.4, 'opacity=".32"')
    path("M268 0V240M282 0V240", "#4a646e", .75)
    path("M160 9V48M160 95V106", "#ac432a", 1.5)
    path("M160 48V95M160 106V118", "#176353", 1.5)
    emit('</g><g id="walk">')
    path("M135 117V97H102V95M135 114H85V121H31", green, 1.7, 'stroke-dasharray="1.8 1.7"')
    path("M135 97H152V5M208 186V152H267", green, 1.3, 'stroke-dasharray="1.8 1.7"')
    path("M135 105.5V110.5", cream, 4.2, 'stroke-dasharray=".5 .5"')
    path("M155.5 4V-4", cream, 5.2, 'stroke-dasharray=".9 .7"')
    for x in (152.65, 158.35):
        path(f"M{x} 10V94", ink, .65, 'stroke-dasharray=".7 3"')
    for x, y, _ in data["bollards"]:
        emit(f'<circle cx="{x}" cy="{y}" r=".65" fill="{ink}"/>')
    emit('</g><g id="drive">')
    # Straight segments can be reduced to endpoints at the drawing scale.
    route = data["drive"]
    trace = [route[0]]
    for i, p in enumerate(route[1:-1], 1):
        if not any(route[i-1][k] == p[k] == route[i+1][k] for k in [0, 1]):
            trace.append(p)
    d = points(trace+[route[-1]])
    path(d, cream, 3.3)
    path(d, blue, 2)
    for x, y, angle in [(-5.25,-25,90), (-5.25,77,90), (-5.25,160,90), (-30,190,180),
                        (-50,130,-90), (-24,110,0), (26,110,0), (70,60,-90),
                        (31,-2,180), (5.25,-34,-90)]:
        emit(f'<path d="M5 0L-4 3.7 -2 0 -4-3.7Z" fill="{blue}" stroke="{cream}" stroke-width=".6" transform="translate({x} {y}) rotate({angle})"/>')
    emit('</g></g></g><rect x="48" y="133" width="1030" height="780" stroke="#97a59f" fill="none"/>')
    def tag(x, y, w, title, rotation=0):
        emit(f'<g transform="translate({x} {y}) rotate({rotation})">')
        emit(f'<rect x="{-w/2}" y="-11" width="{w}" height="22" rx="3" fill="{cream}"/>')
        label(0, 5, title, 13, 'class="small" text-anchor="middle"')
        emit('</g>')

    emit('<rect x="56" y="149" width="38" height="78" rx="9" fill="#fbf8ef"/>')
    label(68, 177, "N", 19, 'class="small"')
    emit(f'<path d="M75 188L65 219L75 210L85 219Z" fill="{ink}"/>')
    tag(425, 163, 90, "NORTH ↑")
    tag(119, 373, 104, "SOBU LINE")
    tag(450, 409, 132, "RADIO CENTER")
    tag(940, 308, 106, "YODOBASHI")
    label(682, 426, "JR", 16, 'class="light"')
    label(555, 549, "Radio", 16, 'class="b"')
    label(553, 569, "Kaikan", 16, 'class="b"')
    label(657, 570, "Sofmap", 15, 'class="b" transform="rotate(-90 657 570)"')
    label(705, 566, "namco", 15, 'class="b" transform="rotate(-90 705 566)"')
    tag(625, 605, 111, "CARD ALLEY")
    tag(779, 527, 146, "SHOPS BELOW", -90)
    tag(371, 630, 101, "CHUO-DORI", -90)
    label(104, 804, "KANDA RIVER", 17, 'class="cap"')
    label(392, 803, "Manseibashi", 18, 'class="b"')
    tag(78, 699, 55, "WEST")
    tag(1036, 632, 115, "SHOWA-DORI", -90)
    for x, y, key, tone in [(686, 446, "A", green), (335, 847, "B", blue), (458, 458, "C", blue)]:
        emit('<g class="walk-pin">' if key == "A" else '<g class="drive-pin">')
        emit(f'<circle cx="{x}" cy="{y}" r="15" fill="{tone}" stroke="{cream}" stroke-width="2"/>')
        label(x, y+6, key, 17, 'class="light" text-anchor="middle"')
        emit('</g>')
    label(48, 959, "412 × 312 m   /   Authored geometry for the game", 17, 'class="b"')
    path("M694 952H944", ink, 9)
    path("M756.5 952H819M881.5 952H944", "#98bbb6", 9)
    for x, dist in [(694, "0"), (819, "50"), (943, "100 m")]:
        label(x, 940, dist, 14, 'text-anchor="middle"')

    emit('<g transform="translate(130 0)">')
    emit('<rect x="983" y="133" width="451" height="382" rx="9" fill="#e9ece4"/>')
    label(1010, 176, "ONE DISTRICT   /   FOUR SCALES", 16, 'class="cap"')
    samples = [(colors["arterial"], 14, "Chuo and Showa", "14 m   /   Four through lanes"),
               (colors["local"], 8, "Local streets", "8 m   /   Links between blocks"),
               (colors["service"], 5, "Service and access", "5 m   /   Slow, shared access"),
               (green, 1.8, "Pedestrians", "Stalls, card alley and JR walk")]
    for i, (color, width, name, note) in enumerate(samples):
        y = 235 + 76*i
        path(f"M1012 {y}h60", color, width*2.5, 'stroke-dasharray="5 4"' if i == 3 else "")
        label(1093, y-3, name, 22, 'class="b"')
        label(1093, y+21, note)
    label(987, 567, "FOLLOW THE BLUE LANE", 17, 'class="cap"')
    for y, key, title, first, second in [
        (612, "B", "Cross the river", "Keep left on the bridge. Turn west", "after the tracks, then turn left twice."),
        (724, "C", "Read the corner", "Look ahead to the yellow frontage.", "Turn right or pass the shops."),
        (836, "A", "Walk the last few meters", "The exit faces the arcade. Turn right", "for Radio Kaikan and the market.")]:
        emit(f'<circle cx="1004" cy="{y}" r="17" fill="{green if key == "A" else blue}"/>')
        label(1004, y+6, key, 18, 'class="light" text-anchor="middle"')
        label(1038, y+7, title, 24, 'class="b"')
        label(1038, y+37, first, 19)
        label(1038, y+63, second, 19)
    label(987, 961, "Concept only   /   No real traffic directions", 16)
    emit("</g></svg>")
    return "\n".join(parts) + "\n"


if __name__ == "__main__":
    if not __debug__ or sys.argv[1:] not in ([], ["--json"], ["--write"]):
        sys.exit("Run python3 plan.py [--write | --json] without -O")
    data = plan()
    length = check(data)
    if "--json" in sys.argv:
        print(json.dumps(data, separators=(",", ":")))
    else:
        output = Path(__file__).with_name("streets.svg")
        rendered = drawing(data, length).encode()
        if "--write" in sys.argv:
            output.write_bytes(rendered)
        elif output.read_bytes() != rendered:
            sys.exit("Unexpected drawing. Regenerate with --write and review.")
        print(f"Verified {length:.2f} m and {len(data['junctions'])} junctions.")
