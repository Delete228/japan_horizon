"""Separate jh.traits.v1 companions. The map owns the catalog and resolves incoming choices.

SPDX-License-Identifier: GPL-3.0-only
"""

import math
from copy import deepcopy

from kit import ROOT, canonical, digest
from mesh import tint
from records import (
    USES,
    color,
    enum,
    fields,
    ident,
    occupants,
    require,
    resolve_generator,
    sequence,
    strict_json,
)

CATALOG = ROOT / "tools/world-store/building_traits.json"
EXAMPLES = ROOT / "docs/art/examples"
SCHEMA = "jh.traits.v1"
SLOTS = {
    "wall": "facade.wall",
    "wall_color": "facade.wall_color",
    "accent": "facade.accent",
    "window": "windows.module",
    "roof_material": "roof.material",
}


def exact(obj, path, keys):
    require(isinstance(obj, dict), path, "expected an object")
    for key in sorted(keys):
        require(key in obj, f"{path}.{key}", "missing field")
    for key in obj:
        require(key in keys, f"{path}.{key}", "unknown field")


def read_catalog(path=CATALOG):
    data = path.read_bytes()
    catalog = strict_json(data, metric_precision=False)
    exact(catalog, "catalog", {"schema", "fields"})
    enum(catalog["schema"], [SCHEMA], "catalog.schema")
    require(isinstance(catalog["fields"], dict), "catalog.fields", "expected a field dictionary")
    return catalog["fields"], digest(data)


def validate(document, site_id, catalog):
    exact(
        document,
        "traits",
        {"schema", "id", "profile", "references", "context", "values", "origins"},
    )
    enum(document["schema"], [SCHEMA], "traits.schema")
    require(document["id"] == site_id, "traits.id", "must match the site ID")
    profile = document["profile"]
    refs = document["references"]
    require(isinstance(refs, list), "traits.references", "expected a list of reference IDs")
    if profile is None:
        require(not refs, "traits.references", "an unassigned profile has no references")
    else:
        ident(profile, "traits.profile")
        require(refs, "traits.references", "an assigned profile needs reference IDs")
    for index, ref in enumerate(refs):
        ident(ref, f"traits.references[{index}]")
    info = document["context"]
    exact(info, "traits.context", {"ground_use", "top_use", "front_m"})
    for use in ("ground_use", "top_use"):
        enum(info[use], USES, "traits.context." + use)
    width = info["front_m"]
    if width is not None:
        require(
            type(width) in (float, int) and 0 < width < math.inf,
            "traits.context.front_m",
            "expected a positive length or null",
        )
    origins = document["origins"]
    exact(origins, "traits.origins", {"default", "profile", "authored"})
    enum(origins["default"], ["generated"], "traits.origins.default")
    for source in ("profile", "authored"):
        path = "traits.origins." + source
        for key in sequence(origins[source], path, 0, len(catalog), True):
            enum(key, catalog, path)
    require(
        profile is not None or not origins["profile"],
        "traits.origins.profile",
        "an unassigned profile cannot supply values",
    )
    values = document["values"]
    exact(values, "traits.values", catalog)
    for key, spec in catalog.items():
        value = values[key]
        path = "traits.values." + key
        kind = spec["type"]
        if kind == "enum":
            enum(value, spec["values"], path)
        elif kind == "rgb":
            color(value, path)
        elif kind == "boolean":
            require(type(value) is bool, path, "expected a boolean")
        elif kind in ("integer", "number"):
            numeric = type(value) is int or (kind == "number" and type(value) is float)
            require(
                numeric and spec["min"] <= value <= spec["max"],
                path,
                f"expected {kind} from {spec['min']} to {spec['max']}",
            )
        else:
            raise ValueError(f"catalog.fields.{key}: unknown type")
    return document


def read(source, site_id, kit):
    if isinstance(source, bytes):
        data = source
        source = strict_json(data, metric_precision=False)
    else:
        data = None
    doc = validate(source, site_id, kit.trait_fields)
    return deepcopy(doc), digest(data if data is not None else canonical(doc))


def context(record):
    """Match the map's first-part convention and prefer per-floor evidence."""
    occupants(record)
    p = record["parts"][0]
    front = next((f for f in p.get("faces", []) if f["role"] == "front"), None)
    width = None
    if front:
        edge = front["edge"]
        points = p["outer_m"]
        width = round(math.dist(points[edge], points[(edge + 1) % len(points)]), 3)

    def use(level):
        fallback = "unknown" if record["use"] == "mixed" else record["use"]
        return next((o["use"] for o in p["occupancy"] if o["from"] <= level <= o["to"]), fallback)

    return {"front_m": width, "ground_use": use(1), "top_use": use(p.get("floors", 1))}


def companion(record, profile=None, kit=None, *, world_key="japan_horizon"):
    """Create values only on an explicit editor or review request. Never re-roll input."""
    from builder import default_kit
    from trait_presets import create

    kit = kit or default_kit()
    r = fields(record, kit)
    if r["build"]["mode"] == "generator":
        resolve_generator(r, kit.styles[r["style"]], kit)
    doc = create(r, kit, profile, world_key, context(r), record.get("appearance", {}))
    return validate(doc, r["id"], kit.trait_fields)


def ensure_synced(result):
    for key in result.get("trait_conflicts", {}):
        raise ValueError(f"traits.{key}: synchronize with the site before exporting")


class TraitUsage:
    """Status is collected on the near pass. Applied on any eligible bay wins."""

    def begin(self, record, source, kit):
        self.traits = None
        self.trait_status = {}
        self.trait_conflicts = {}
        self.trait_document = None
        self.trait_dependencies = {}
        self.trait_near = True
        if source is None:
            return
        doc, fingerprint = read(source, record["id"], kit)
        self.site_context = context(record) if record["build"]["mode"] != "generator" else None
        self.trait_document = doc
        self.trait_dependencies = {
            "traits/" + record["id"] + ".json": fingerprint,
            "building_traits.json": kit.trait_digest,
        }
        self.traits = doc["values"].copy()
        self.original_appearance = record.get("appearance", {}).copy()

    def bind(self, record, fixed):
        if self.traits is None:
            return
        self.fixed = fixed
        info = self.site_context if fixed else context(record)
        for k, v in info.items():
            if self.trait_document["context"][k] != v:
                self.trait_conflicts["context." + k] = v
        if fixed:
            self.omitted("Whole models keep their authored finishes.", *self.traits)
            return
        appearance = record["appearance"]
        appearance.pop("streetscape", None)
        for slot, key in SLOTS.items():
            if (
                slot in self.original_appearance
                and self.original_appearance[slot] != self.traits[key]
            ):
                self.traits[key] = self.original_appearance[slot]
                self.trait_conflicts["values." + key] = self.traits[key]
            appearance[slot] = self.traits[key]
        self.applied("facade.wall", "facade.wall_color", "facade.accent", "roof.material")

    def applied(self, *keys):
        if self.trait_near:
            for k in keys:
                self.trait_status[k] = {"status": "applied", "reason": ""}

    def omitted(self, reason, *keys):
        if self.trait_near:
            for k in keys:
                self.trait_status.setdefault(k, {"status": "omitted", "reason": reason})

    def light(self, color="#FFFFFF"):
        self.applied("lighting.kelvin", "lighting.night_brightness")
        # Approximate warm and cool lamps in the opaque preview palette.
        t = (self.traits["lighting.kelvin"] - 1800) / 7200
        rgb = (min(1, 1.36 - 0.6 * t), 1 - 0.57 * abs(t - 0.63), min(1, 0.36 + 1.12 * t))
        scale = self.traits["lighting.night_brightness"]
        return tint(color, "#" + bytes(round(255 * v * scale) for v in rgb).hex())

    def report(self):
        if self.traits is None:
            return {}
        self.trait_near = True
        requests = {}
        for key, value in self.traits.items():
            if not self.fixed and key.startswith("frontage."):
                if value not in (False, "none", "unknown"):
                    requests[key] = value
                    self.trait_status[key] = {
                        "status": "deferred",
                        "reason": "Awaiting placement and access checks in the world pass.",
                    }
                else:
                    self.omitted("No exterior object requested.", key)
            self.trait_status.setdefault(
                key, {"status": "unsupported", "reason": "No treatment in this generator."}
            )
        for key in self.trait_conflicts:
            self.warn("traits." + key, "Site takes priority. Synchronize before exporting.")
        return {
            "traits": self.trait_document,
            "trait_status": self.trait_status,
            "trait_conflicts": self.trait_conflicts,
            "frontage_requests": requests,
        }
