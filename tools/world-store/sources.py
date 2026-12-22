# SPDX-License-Identifier: GPL-3.0-only
"""Read small Overpass exports and the two PLATEAU rail reference layers."""

import json
from pathlib import Path
from zipfile import ZipFile

import plateau


OSM_FIELDS = frozenset("""
    name name:en operator ref railway station highway surface tracktype smoothness
    width lanes maxspeed maxheight access motor_vehicle oneway turn:lanes
    bridge tunnel layer level covered cutting embankment service electrified gauge
""".split())
TRACKS = {"rail", "subway", "light_rail", "tram", "monorail", "narrow_gauge", "funicular"}
STOPS = {"station", "halt", "tram_stop"}
CROSSINGS = {"level_crossing", "crossing"}


def overpass(path: Path):
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict) or "remark" in data or not isinstance(data.get("elements"), list):
        raise ValueError("Expected a complete Overpass JSON response")
    for item in data["elements"]:
        tags = item["tags"]
        rail = tags.get("railway")
        if item["type"] == "way" and (rail in TRACKS or "highway" in tags):
            kind = "railway" if rail in TRACKS else "street"
            points = [[p["lon"], p["lat"]] for p in item["geometry"]]
            if len(points) < 2:
                raise ValueError("A way needs at least two points")
        elif item["type"] == "node" and rail in STOPS | CROSSINGS:
            kind = "station" if rail in STOPS else "crossing"
            points = [[item["lon"], item["lat"]]]
        else:
            raise ValueError("Expected railway or street ways, stations or crossings")
        attrs = {k: v for k, v in tags.items() if k in OSM_FIELDS}
        yield kind, f'{item["type"]}/{item["id"]}', [points], attrs


def rail_reference(path: Path):
    """Chiyoda's related archive has route lines and station points, without stable IDs."""
    fields = {"駅名": "name", "運営会社": "operator", "路線名": "line", "鉄道区分": "type"}
    with ZipFile(path) as archive:
        for layer, kind in (("railway", "corridor"), ("station", "stop")):
            files = [f for f in archive.infolist() if f.filename.endswith(f"_{layer}.geojson")]
            if len(files) != 1 or files[0].file_size > 32 * 1024 * 1024:
                raise ValueError(f"Expected one small {layer} GeoJSON file")
            data = json.loads(archive.read(files[0]))
            for index, feature in enumerate(data["features"]):
                props = feature["properties"]
                geometry = feature["geometry"]
                shape, coords = geometry["type"], geometry["coordinates"]
                if kind == "stop" and shape == "Point":
                    paths = [[coords]]
                elif kind == "corridor" and shape in ("MultiLineString", "LineString"):
                    paths = coords if shape == "MultiLineString" else [coords]
                    if any(len(line) < 2 for line in paths):
                        raise ValueError("Incomplete route line")
                else:
                    raise ValueError(f"Unsupported {layer} geometry")
                attrs = {name: props[key] for key, name in fields.items() if key in props}
                yield kind, f"{layer}/{index}", paths, attrs


# Coordinate labels must match the source. This preview only swaps the CityGML axes.
READERS = {
    "citygml": ("EPSG:6697", plateau.read),
    "overpass": ("OGC:CRS84", overpass),
    "rail-reference": ("OGC:CRS84", rail_reference),
}
