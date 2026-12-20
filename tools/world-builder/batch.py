"""Deterministic building batches for small, already normalized local sites."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from builder import default_kit, generate, grid_transform, resolve_edit
from kit import canonical, digest
from mesh import glb_bytes
from records import ident, require
from traits import ensure_synced


def package(result):
    """Return immutable files. The caller decides where to save them."""
    ensure_synced(result)
    files = {lod + ".glb": glb_bytes(m) for lod, m in result["geometry"].items()}
    record = {k: v for k, v in result.items() if k != "geometry"}
    if "traits" in record:
        files["traits.json"] = canonical(record.pop("traits")) + b"\n"
    record["geometry"] = {
        name[:-4]: dict(file=name, sha256=digest(data), bytes=len(data))
        for name, data in files.items()
        if name.endswith(".glb")
    }
    files["resolved.json"] = canonical(record) + b"\n"
    return files


def volume_list(record):
    to_grid = grid_transform(record)

    def points(ring):
        return [[round(v, 3) for v in to_grid((x, 0, -d))[:2]] for x, d in ring]

    for p in record["obstacles"] + record["projections"]:
        bottom = round(record["anchor_m"][2] + p["base_m"], 3)
        yield dict(
            owner=record["id"],
            outer_m=points(p["outer_m"]),
            holes_m=[points(h) for h in p["holes_m"]],
            bottom_m=bottom,
            top_m=round(bottom + p["height_m"], 3),
            **(
                {"floor_m": [round(record["anchor_m"][2] + h, 3) for h in p["floor_m"]]}
                if "floor_m" in p
                else {}
            ),
        )


class Batch:
    """Reuse unchanged normalized sites in one pinned kit and world.

    A first pass resolves each building's envelope. A second pass reserves its
    neighbors' occupied volumes. The cache includes every nearby dependency.
    """

    def __init__(self, kit=None, world_key="world_demo"):
        self.kit = kit or default_kit()
        self.world = world_key
        self.cache = {}

    def run(self, records, edits=(), workers=1, *, traits=None):
        """Optionally pass a mapping of stable site IDs to companion dictionaries or exact bytes."""
        pairs = {} if traits is None else traits
        require(isinstance(pairs, dict), "traits", "expected a mapping by site ID")

        def keyed(items):
            result = {}
            for item in items:
                key = ident(item["id"], "id")
                require(key not in result, key, "duplicate ID")
                result[key] = item
            return result

        base = keyed(records)
        overlays = keyed(edits)
        require(pairs.keys() <= base.keys(), "traits", "missing source building")
        require(overlays.keys() <= base.keys(), "edits", "missing source building, review required")
        bindings = set()
        sources = {}
        for k in sorted(base):
            item = resolve_edit(base[k], overlays[k]) if k in overlays else base[k]
            b = item["build"]
            if b["mode"] == "landmark":
                require(b["id"] not in bindings, k, "landmark already bound")
                bindings.add(b["id"])
            inputs = [base[k], overlays.get(k)]
            if k in pairs:
                doc = pairs[k]
                require(isinstance(doc, (dict, bytes)), "traits." + k, "expected a companion")
                inputs.append(digest(doc if isinstance(doc, bytes) else canonical(doc)))
            sources[k] = digest(canonical(inputs))

        def first(k):
            cached = self.cache.get(k)
            if cached and cached[0] == sources[k]:
                return cached[1]
            return generate(
                base[k], self.kit, world_key=self.world, edit=overlays.get(k), traits=pairs.get(k)
            )

        def check(k):
            box = initial[k]["bounds_m"]
            volumes = []
            for other, plans in all_volumes.items():
                if k == other or initial[k]["grid"] != initial[other]["grid"]:
                    continue
                other_box = initial[other]["bounds_m"]
                if all(
                    max(a, c) < min(b, d)
                    for a, b, c, d in zip(box[0], box[1], other_box[0], other_box[1])
                ):
                    volumes.extend(plans)
            fingerprint = digest(canonical(volumes))
            cached = self.cache.get(k)
            if cached and cached[0] == sources[k] and cached[2] == fingerprint:
                return cached
            item = (
                generate(
                    base[k],
                    self.kit,
                    world_key=self.world,
                    edit=overlays.get(k),
                    traits=pairs.get(k),
                    reserves=volumes,
                )
                if volumes
                else initial[k]
            )
            return sources[k], initial[k], fingerprint, item

        with ThreadPoolExecutor(max_workers=workers) as pool:
            initial = dict(zip(sources, pool.map(first, sources)))
            all_volumes = {k: list(volume_list(r)) for k, r in initial.items()}
            self.cache = dict(zip(sources, pool.map(check, sources)))
        return {k: item[3] for k, item in self.cache.items()}
