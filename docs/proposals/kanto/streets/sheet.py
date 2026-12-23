# SPDX-License-Identifier: GPL-3.0-only
"""Draw the district and the station from one set of authored metric layers."""

from contextlib import contextmanager
from html import escape
from math import atan2, degrees

INK, PAPER, MUTED = "#153845", "#fbf8ef", "#47636a"
BLUE, BERRY, GREEN = "#204ebf", "#b12058", "#006f59"
ROADS = dict(arterial="#e58855", local="#728899", service="#acc0c2", access="#b19a7e")
LANDMARKS = dict(radio_kaikan="#fed158", sofmap="#83bfe1", namco="#fb916f",
                 station=INK, atre="#acccbf", radio_center="#67ad96", terminal_island="#629b7d", yodobashi="#efb782")
OVERVIEW = "M48 112H378V586H726V1120H48Z"
STATION = "M782 112H1632V792H782Z"
DISTRICT_VIEW = (228, 1012, 1.5)
STATION_VIEW = (802, 782, 2.5)


def project(east, north, view=STATION_VIEW):
    x, y, scale = view
    return x + east*scale, y - north*scale


def points(rows):
    return "M" + " ".join(f"{p[0]:g},{p[1]:g}" for p in rows)


def trace(rows):
    """Omit interior points on straight runs. Keep every sample in the bends."""
    return points([rows[0]] + [
        b for a, b, c in zip(rows, rows[1:], rows[2:])
        if not any(a[k] == b[k] == c[k] for k in (0, 1))
    ] + [rows[-1]])


def drawing(data, length):
    parts = []
    emit = parts.append

    def path(d, color, width, extra=""):
        emit(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" {extra}/>')

    def label(x, y, text, size=17, color=INK, anchor="start", weight=700, extra=""):
        emit(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" '
             f'text-anchor="{anchor}" {extra}>{escape(text)}</text>')

    def tag(x, y, text, width, angle=0, color=INK):
        emit(f'<g transform="translate({x} {y}) rotate({angle})">'
             f'<rect x="{-width/2}" y="-11" width="{width}" height="22" rx="3" fill="{PAPER}"/>')
        label(0, 5, text, 13, color, "middle", extra='letter-spacing="1"')
        emit('</g>')

    @contextmanager
    def layer(name, tags=()):
        # Both clips live in sheet pixels. Each layer stores its geometry once
        # in east/north metres, with one control for both views in the atlas.
        emit(f'<defs><g id="plot-{name}">')
        yield
        emit(f'</g></defs><g id="{name}">')
        for clip, (x, y, scale) in (("district", DISTRICT_VIEW), ("station", STATION_VIEW)):
            emit(f'<g clip-path="url(#{clip}-crop)"><use xlink:href="#plot-{name}" '
                 f'transform="translate({x} {y}) scale({scale} {-scale})"/></g>')
        for item in tags:
            tag(*item)
        emit('</g>')

    emit(f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
 width="1680" height="1160" viewBox="0 0 1680 1160" font-family="Arial,Helvetica,sans-serif"
 role="img" aria-labelledby="title desc">
<title id="title">Akihabara from the river to the north junction</title>
<desc id="desc">Two north-up views of an authored game district. Follow the blue station drive or
continue north on Chuo-dori and return on the west street. Hide the elevated decks to inspect
the shops below. The lane beside namco turns south and never crosses the railway.</desc>
<defs>
<clipPath id="district-crop"><path d="{OVERVIEW}"/></clipPath>
<clipPath id="station-crop"><path d="{STATION}"/></clipPath>
</defs>
<rect width="1680" height="1160" fill="{PAPER}"/>
<path d="{OVERVIEW}{STATION}" fill="#eeebdf"/>''')

    for x, subtitle, title, bar, span, distance in (
            (48, "KANTO   /   1A     •     DISTRICT", "Akihabara", 485, 150, 100),
            (782, "STATION DETAIL   /   EAST OF CHUO-DORI", "Electric Town & Yodobashi", 1428, 125, 50)):
        label(x, 36, subtitle, 15, MUTED, extra='letter-spacing="2"')
        label(x-2, 87, title, 44)
        path(f"M{bar} 78h{span}", INK, 8)
        path(f"M{bar+span/4} 78h{span/4}m{span/4} 0h{span/4}", "#87aea7", 8)
        for i in range(3):
            value = str(distance*i//2) + (" m" if i == 2 else "")
            label(bar+span*i/2, 63, value, 14, INK, "middle")
        label(bar+span+60, 45, "N", 16, INK, "middle")
        emit(f'<path d="M{bar+span+60} 49l-10 34 10-8 10 8Z" fill="{INK}"/>')

    with layer("ground"):
        bank = points(data["northBank"])
        emit(f'<path d="{bank}V-42H-120Z" fill="#afd9e0"/>')
        path("M-120-42H332" + bank, "#57969f", .9)
        path("M-120-25Q-50-31 10-26T130-32T332-31", "#d5eaec", .8)
        path("M0-43V-9", INK, 22)
        path("M0-43V-9", PAPER, 20)
        for road in data["roads"]:
            if road["kind"] == "arterial":
                path(points(road["points"]), "#fffefa", road["width"]+3)

    # Plazas and alleys sit below the street and lot outlines. In particular
    # the service spur into the north square stays visible under the walkway.
    emit('<g class="walk-pin">')
    with layer("paving"):
        emit('<path d="M52 95H125V99H52ZM52 112H134V118H52ZM52 55H125V60H52Z'
             'M12 118H61V124H12ZM210 149H295V156H210ZM82 175H134V238H82Z" fill="#9bdac5"/>')
    emit('</g>')

    with layer("side-streets"):
        side = [r for r in data["roads"] if r["kind"] != "arterial"]
        for road in side:
            path(points(road["points"]), "#fffefa", road["width"]+3)
        for node in data["junctions"]:
            x, y = node["center"][:2]
            emit(f'<circle cx="{x}" cy="{y}" r="{node["radius"]}" fill="{ROADS["local"]}"/>')
        for road in reversed(side):
            path(points(road["points"]), ROADS[road["kind"]], road["width"])
        emit(f'<path d="{points(data["loadingBay"])}Z" fill="{ROADS["access"]}"/>')

    with layer("arteries"):
        for road in data["roads"]:
            if road["kind"] == "arterial":
                d = points(road["points"])
                path(d, ROADS["arterial"], road["width"])
                path(d, "#ffe7be", .65)

    def under_tracks(ring):
        # Both decks are axis-aligned. Include the small corner shops that
        # meet a deck at the water and on the far side of Showa-dori.
        xs, ys = zip(*ring)
        for deck in data["rail"]:
            (x, y), _, (u, v), _ = deck["footprint"]
            if min(xs) < u and max(xs) > x and min(ys) < v and max(ys) > y:
                return True
        return False

    with layer("buildings"):
        for lot in data["buildings"]:
            name, ring = lot["id"], lot["footprint"]
            tone = "#c0cec9" if lot["height"] >= 22 else "#ddd9ce"
            if name not in LANDMARKS and under_tracks(ring):
                tone = "#956c58"
            emit(f'<path d="{points(ring)}Z" fill="{LANDMARKS.get(name, tone)}" '
                 'stroke="#94a69f" stroke-width=".35"/>')
            # Highlight only facade edges that actually face the avenue.
            if name.startswith("shop_"):
                for (x, y), (u, v) in zip(ring, ring[1:]+ring[:1]):
                    if x == u and 9 < abs(x) < 16 and max(y, v) > 0:
                        tone = ("#23778c", "#ba503f", "#bf922f")[int(lot["height"]) % 3]
                        path(f"M{x} {y}V{v}", tone, 1.45)

    with layer("rail", [(97, 796, "SOBU", 62), (*project(157.5, 204), "YAMANOTE", 102, -90),
                        (*project(252, 144), "SOBU LINE", 103)]):
        for deck in data["rail"]:
            (x, y), _, (u, v), _ = deck["footprint"]
            if u-x > v-y:
                d, width = f"M{x} {(y+v)/2}H{u}", v-y
            else:
                d, width = f"M{(x+u)/2} {y}V{v}", u-x
            path(d, INK, width+1, 'opacity=".13" transform="translate(1 -2)"')
            path(d, "#546c75", width)
            path(d, "#d4e0dc", width-2)
            # The wider north-south deck uses several track symbols.
            tracks = [d] if u-x > v-y else [f"M{(x+u)/2+offset} {y}V{v}" for offset in (-15, 0, 15)]
            for rail in tracks:
                path(rail, "#789094", 12, 'stroke-dasharray="1 2"')
                for color, w in (("#4a646e", 9), ("#d6e0de", 7), ("#4a646e", 3), ("#d6e0de", 1)):
                    path(rail, color, w)
        for deck in data["upper"]:
            if deck["id"] == "showa_upper":
                emit(f'<path d="{points(deck["footprint"])}Z" fill="#405862" fill-opacity=".36" '
                     'stroke="#4a646e" stroke-width=".8"/>')

    with layer("walk", [(*project(127, 206), "NORTH PLAZA", 122, -90, GREEN)]):
        for x, n, _, v in data["plantedEdges"]:
            path(f"M{x} {n}V{v}", GREEN, 1.55)
        path("M110 117V97H76V95M110 114H59V121H31M110 97H126V45"
             "M183 154H209L213 152H297M220 152L239 162", GREEN, 1.6, 'stroke-dasharray="1.8 1.7"')
        path("M110 105.5V110.5", PAPER, 4.2, 'stroke-dasharray=".5 .5"')
        path("M129.5 44V36", PAPER, 5.2, 'stroke-dasharray=".9 .7"')
        for x in (126.65, 132.35):
            path(f"M{x} 50V94", INK, .65, 'stroke-dasharray=".7 3"')
        for deck in data["walkDecks"]:
            d = points(deck["footprint"]) + "Z"
            emit(f'<path d="{d}" fill="{INK}" opacity=".25" transform="translate(1 -2)"/>')
            emit(f'<path d="{d}" fill="#eff7db" stroke="{GREEN}" stroke-width=".8"/>')
        for x, y, _ in data["bollards"]:
            emit(f'<circle cx="{x}" cy="{y}" r=".65" fill="{INK}"/>')

    emit('<g class="walk-pin">')
    for deck in data["walkDecks"]:
        if deck["id"] == "plaza_walk":
            a, b, c, d = deck["footprint"]
            x, y = project((a[0]+b[0]+c[0]+d[0])/4, (a[1]+c[1])/2)
            angle = degrees(atan2(d[1]-a[1], a[0]-d[0]))
            label(x, y+4, "FOOTBRIDGE", 11, GREEN, "middle",
                  extra=f'transform="rotate({angle} {x} {y})" letter-spacing="1"')
    emit('</g>')

    with layer("drive"):
        # Northern drive test, shown only where it leaves the station guide.
        north = ("M-5.25 160L-6.5 184V543.25A7 7 0 0 1 -13.5 550.25H-43.25"
                 "A7 7 0 0 1 -50.25 543.25V116.75A7 7 0 0 1 -43.25 109.75"
                 "H-9.25A11 11 0 0 0 1.75 98.75V80L5.25 25V-12")
        for d, color, w in ((north, BERRY, 1.95), (trace(data["drive"]), BLUE, 2.6)):
            path(d, PAPER, w+1.45)
            path(d, color, w)
        # Snap each directional arrow to the actual lane and local tangent.
        guide = data["drive"]
        arrows = []
        for e, n in [(-5, -25), (-5, 77), (-5, 160), (-30, 190), (-50, 130),
                     (-24, 110), (12, 110), (44, 75), (25, 32), (5, -34)]:
            i = min(range(1, len(guide)-1), key=lambda j: (guide[j][0]-e)**2+(guide[j][1]-n)**2)
            a, b = guide[i-1], guide[i+1]
            arrows.append((*guide[i][:2], degrees(atan2(b[1]-a[1], b[0]-a[0]))))
        for color, turns in [
            (BERRY, [(-6.5, 275, 90), (-6.5, 480, 90), (-34, 550.25, 180),
                     (-50.25, 370, -90), (-50.25, 227, -90), (1.75, 90, -90)]),
            (BLUE, arrows)]:
            for x, y, angle in turns:
                emit(f'<path d="M5 0L-4 3.7 -2 0 -4-3.7Z" fill="{color}" stroke="{PAPER}" '
                     f'stroke-width=".6" transform="translate({x} {y}) rotate({angle})"/>')

    path(OVERVIEW + STATION, "#9aa9a5", 1)
    tag(258, 438, "CHUO-DORI", 108, -90)
    tag(108, 1051, "KANDA RIVER", 115)
    tag(313, 1051, "MANSEIBASHI", 130)
    tag(*project(312, 63), "SHOWA-DORI", 118, -90)
    tag(*project(15, 65), "CHUO-DORI", 108, -90)

    def center(name):
        ring = next(lot["footprint"] for lot in data["buildings"] if lot["id"] == name)
        return tuple((min(axis)+max(axis))/2 for axis in zip(*ring))

    emit('<g class="fronts">')
    tag(*project(*center("yodobashi"), DISTRICT_VIEW), "YODOBASHI", 100, -90)
    tag(*project(116, 129, DISTRICT_VIEW), "JR", 37)
    tag(*project(35.5, 130), "Radio Center", 107)
    tag(*project(88.5, 57.5), "CARD ALLEY", 114)
    tag(*project(157.5, 79), "SHOPS BELOW", 135, -90)
    x, y = project(*center("yodobashi"))
    label(x, y-2, "Yodobashi", 23, INK, "middle")
    label(x, y+22, "AKIBA", 14, INK, "middle", extra='letter-spacing="3"')
    x, y = project(*center("terminal_island"))
    label(x, y+5, "BUS", 13, PAPER, "middle", extra=f'transform="rotate(-90 {x} {y})"')
    tag(*project(191, 168), "TAXI", 48, -90)
    label(*project(79.5, 127), "atré", 20, INK, "middle")
    label(*project(116.5, 127), "JR", 21, PAPER, "middle")
    x, y = project(*center("radio_kaikan"))
    label(x, y-5, "Radio", 17, INK, "middle")
    label(x, y+16, "Kaikan", 17, INK, "middle")
    for name, text in [("sofmap", "Sofmap"), ("namco", "namco")]:
        x, y = project(*center(name))
        label(x, y+5, text, 16, INK, "middle", extra=f'transform="rotate(-90 {x} {y})"')
    emit('</g><g class="drive-pin">')
    tag(123, 435, "WEST RETURN", 130, -90, BERRY)
    emit('</g>')

    def pin(x, y, key):
        tone = dict(A=GREEN, B=BLUE, C=BLUE, D=BERRY)[key]
        emit(f'<circle cx="{x}" cy="{y}" r="16" fill="{tone}" stroke="{PAPER}" stroke-width="2"/>')
        label(x, y+6, key, 17, PAPER, "middle")

    for x, y, key in [(*project(110, 117), "A"), (220, 1101, "B"),
                      (*project(26, 110), "C"), (201, 187, "D")]:
        emit('<g class="walk-pin">' if key == "A" else '<g class="drive-pin">')
        pin(x, y, key)
        emit('</g>')

    # Use the inside corner of the L for a key at the overview scale.
    label(410, 136, "READ THE MAP", 15, MUTED, extra='letter-spacing="2"')
    path("M410 153H726M410 319H726M410 526H726", "#c6cfc8", 1.5)
    for y, text, color, width in [
        (186, f"Station drive  /  {length:.0f} m", BLUE, 5),
        (235, "Northern loop", BERRY, 3),
        (284, "On foot", GREEN, 3),
        (350, "Main road", ROADS["arterial"], 21),
        (396, "Local street", ROADS["local"], 11),
        (442, "Service or shared lane", ROADS["service"], 8),
        (488, "Occupied rail bay", "#956c58", 21),
    ]:
        path(f"M410 {y}h62", color, width, 'stroke-dasharray="6 4"' if color == GREEN else "")
        if y == 442:
            path(f"M441 {y}h31", ROADS["access"], width)
        label(491, y+6, text, 18)
    label(410, 550, "Hide Rail to see the ground floor", 18)
    label(410, 573, "under the tracks and expressway.", 18, MUTED, weight=400)

    for x, y, key, title, first, second in [
        (800, 847, "B", "From Manseibashi", "Keep left over the river. Pass under",
         "the tracks and turn west for the station."),
        (1230, 847, "C", "At the yellow corner", "Turn right for the bridge or pass Radio",
         "Kaikan and turn south beside namco."),
        (800, 972, "D", "The longer return", "Stay on Chuo-dori to the north junction.",
         "Take the quieter west street back."),
        (1230, 972, "A", "Electric Town exit", "Cross on foot for Radio Kaikan. The shops",
         "under the tracks close the way east."),
    ]:
        pin(x, y, key)
        label(x+32, y+7, title, 24)
        label(x+32, y+39, first, 18, MUTED, weight=400)
        label(x+32, y+64, second, 18, MUTED, weight=400)
    path("M782 1071H1632", "#c6cfc8", 1.5)
    label(782, 1114, "JAPAN HORIZON   /   KANTO", 15, MUTED, extra='letter-spacing="2"')
    label(1632, 1114, "Authored game streets   •   No real traffic directions", 16, MUTED, "end")
    emit("</svg>")
    return "\n".join(parts) + "\n"
