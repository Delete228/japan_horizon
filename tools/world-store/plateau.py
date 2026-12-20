# SPDX-License-Identifier: GPL-3.0-only
"""Stream PLATEAU CityGML 2.0 into a 2D preview. Retain the source for baking."""

import math
from collections.abc import Iterator
from pathlib import Path
from xml.etree import ElementTree as ET


GML = "{http://www.opengis.net/gml}"
CORE = "{http://www.opengis.net/citygml/2.0}"
CRS = {"http://www.opengis.net/def/crs/EPSG/0/6697", "urn:ogc:def:crs:EPSG::6697", "EPSG:6697"}
KINDS = {
    "{http://www.opengis.net/citygml/building/2.0}Building": "building",
    "{http://www.opengis.net/citygml/transportation/2.0}Road": "road",
    "{http://www.opengis.net/citygml/bridge/2.0}Bridge": "bridge",
    "{http://www.opengis.net/citygml/cityfurniture/2.0}CityFurniture": "furniture",
    "{http://www.opengis.net/citygml/waterbody/2.0}WaterBody": "water",
}

# Prefer simple outlines for preview. Higher road LODs may reference many
# triangles from traffic areas. A roof edge is only a proxy for a footprint.
SHAPES = {
    "building": (
        (2, "GroundSurface", "{*}boundedBy/{*}GroundSurface/{*}lod2MultiSurface"),
        (0, "lod0FootPrint", "{*}lod0FootPrint"),
        (0, "lod0RoofEdge", "{*}lod0RoofEdge"),
    ),
    "bridge": (
        (2, "OuterFloorSurface", "{*}boundedBy/{*}OuterFloorSurface/{*}lod2MultiSurface"),
        # Some bridge members have a roof and ceiling only. Index their outline
        # for inspection without interpreting that roof as a traffic surface.
        (2, "RoofSurface", "{*}boundedBy/{*}RoofSurface/{*}lod2MultiSurface"),
    ),
    "road": ((1, "lod1MultiSurface", "{*}lod1MultiSurface"),),
    "water": ((1, "lod1MultiSurface", "{*}lod1MultiSurface"),),
    "furniture": ((1, "lod1Geometry", "{*}lod1Geometry"), (3, "lod3Geometry", "{*}lod3Geometry")),
}


def _building_fields(obj: ET.Element) -> dict:
    fields = {}
    height = obj.find("{*}measuredHeight")
    if height is not None:
        if height.get("uom") != "m":
            raise ValueError("Expected measuredHeight in meters")
        meters = float(height.text or "")
        if not math.isfinite(meters):
            raise ValueError("Invalid building height")
        if meters > 0:
            fields["height_m"] = meters
    floors = int(obj.findtext("{*}storeysAboveGround", "0"))
    if 0 < floors < 9999:
        fields["floors"] = floors
    usage = obj.findtext("{*}usage")
    if usage and usage != "461":  # Unknown in the pilot Building_usage code list.
        fields["usage"] = usage
    return fields


def _preview(obj: ET.Element, kind: str) -> tuple[list, dict]:
    for lod, label, selector in SHAPES[kind]:
        surfaces = obj.findall(selector)
        if surfaces:
            break
    else:
        raise ValueError("Unsupported preview geometry")

    paths = []
    heights = []
    for surface in surfaces:
        for ring in surface.iterfind(".//{*}Polygon/{*}exterior/{*}LinearRing"):
            values = list(map(float, ring.findtext(GML + "posList", "").split()))
            if len(values) < 12 or len(values) % 3 or values[:3] != values[-3:]:
                raise ValueError("Expected a closed ring of EPSG:6697 triples")
            if not all(map(math.isfinite, values)):
                raise ValueError("Non-finite coordinate")
            # EPSG:6697 gives latitude, longitude and elevation in meters.
            points = list(zip(values[1::3], values[::3]))
            if len(set(points)) < 3:  # Vertical sides project to lines.
                continue
            paths.append([[lon, lat] for lon, lat in points])
            heights.extend(values[2::3])
    if not paths:
        raise ValueError("No usable exterior ring")

    attrs = {"lod": lod, "geometry": label}
    for level in range(3, lod, -1):
        if any(
            obj.find(f"{{*}}lod{level}{name}") is not None
            for name in ("Solid", "MultiSurface", "Geometry")
        ):
            attrs["max_lod"] = level
            break
    if label in ("GroundSurface", "OuterFloorSurface"):
        # Sampled face elevations. These do not establish clearance.
        attrs.update(z_min_m=min(heights), z_max_m=max(heights))
    if kind == "building":
        attrs.update(_building_fields(obj))
    name = obj.findtext(GML + "name")
    if name and name != "Null" and kind in ("water", "bridge", "road"):
        attrs["name"] = name
    function = obj.findtext("{*}function")
    if function:
        attrs["function"] = function
    return paths, attrs


def _members(source) -> Iterator[ET.Element]:
    root = None
    in_member = declared = seen = False
    for event, element in ET.iterparse(source, events=("start", "end")):
        if event == "start":
            if root is None:
                root = element
                if root.tag != CORE + "CityModel":
                    raise ValueError("Expected a CityGML 2.0 CityModel")
            if "srsName" in element.attrib and element.get("srsName") not in CRS:
                raise ValueError("Only EPSG:6697 is supported")
            if element.get("srsDimension", "3") != "3":
                raise ValueError("Only 3D coordinates are supported")
            if element.tag == GML + "Envelope" and not in_member:
                declared = element.get("srsName") in CRS
            if element.tag == CORE + "cityObjectMember":
                if not declared:
                    raise ValueError("Missing EPSG:6697 envelope")
                in_member = True
            continue
        if element.tag == CORE + "cityObjectMember":
            if len(element) != 1 or element[0].tag not in KINDS:
                raise ValueError("Expected one supported PLATEAU feature per member")
            yield element[0]
            seen = True
            in_member = False
            root.clear()
        if not in_member:
            # Appearance records may be larger than all features combined.
            element.clear()
    if not seen:
        raise ValueError("No CityGML features found")


def read(path: Path) -> Iterator[tuple[str, str, list, dict]]:
    """Yield kind, source ID, exterior rings in lon/lat order and selected attributes."""
    try:
        with path.open("rb") as source:
            for obj in _members(source):
                kind = KINDS[obj.tag]
                source_id = obj.get(GML + "id")
                if not source_id:
                    raise ValueError("Missing gml:id")
                try:
                    paths, attrs = _preview(obj, kind)
                except ValueError as exc:
                    raise ValueError(f"{source_id}: {exc}") from exc
                yield kind, source_id, paths, attrs
    except ET.ParseError as exc:
        raise ValueError(f"Invalid CityGML XML: {exc}") from exc
