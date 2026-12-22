#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compile a pinned, private Studio district for local driving. No network or inference."""

import argparse
from collections import Counter, defaultdict, deque
import math
import os
from pathlib import Path
import struct
import sys
from tempfile import NamedTemporaryFile
import zlib

import production as p
import bake_grades as grades
import bake_studio
import studio_store as studio
import tile_seams


def require(condition, message):
    if not condition:
        raise ValueError(message)


def installed_map():
    if sys.platform == "darwin":
        base = Path.home()/"Library"/"Application Support"
    elif os.name == "nt":
        base = Path(os.environ["LOCALAPPDATA"])
    else:
        base = Path(os.getenv("XDG_CONFIG_HOME") or Path.home()/".config")
    require(base.is_absolute(), "Expected an absolute game settings path")
    return base/"JapanHorizon"/"maps"/"tokyo.jhmap"


class Ground:
    """One regular metric grid for all tiles, including shared samples at seams."""

    def __init__(self, grid, bounds):
        self.lon, self.lat = grid["origin_lon_lat"]
        self.mx, self.my = grid["meters_per_degree"]
        w, n = self.xz(min(t[0] for t in bounds), max(t[3] for t in bounds))
        e, s = self.xz(max(t[2] for t in bounds), min(t[1] for t in bounds))
        self.step = max(2, min(8, math.ceil(max(e-w, s-n)/260)), math.ceil(max(e-w, s-n)/510))
        self.cols, self.rows = round((e-w)/self.step)+1, round((s-n)/self.step)+1
        require(3 <= min(self.cols, self.rows) and max(self.cols, self.rows) <= 513
                and min(e-w, s-n) >= 12, "Grid is too small or too large to drive")
        self.x, self.z = -(self.cols-1)*self.step/2, -(self.rows-1)*self.step/2
        self.h = [None]*(self.rows*self.cols)

    def xz(self, lon, lat):
        return (lon-self.lon)*self.mx, (self.lat-lat)*self.my

    def local(self, grid, east, north, *_):
        lon, lat = grid["origin_lon_lat"]
        mx, my = grid["meters_per_degree"]
        return self.xz(lon+east/mx, lat+north/my)

    def add(self, terrain):
        require(terrain and terrain.get("z_m"), "Missing elevation grid")
        w, s, e, n = terrain["bbox"]
        cols, rows, h = terrain["cols"], terrain["rows"], terrain["z_m"]
        merc = lambda lat: math.asinh(math.tan(math.radians(lat)))
        top, bottom = merc(n), merc(s)
        x0, z0 = self.xz(w, n)
        x1, z1 = self.xz(e, s)
        for j in range(self.rows):
            z = self.z+j*self.step
            if not z0 <= z <= z1:
                continue
            y = (top-merc(self.lat-z/self.my))/(top-bottom)*(rows-1)
            for i in range(self.cols):
                x = self.x+i*self.step
                k = j*self.cols+i
                if not x0 <= x <= x1 or self.h[k] is not None:
                    continue
                u = (x-x0)/(x1-x0)*(cols-1)
                self.h[k] = h[min(rows-1, max(0, round(y)))*cols+min(cols-1, max(0, round(u)))]

    def finish(self):
        # Fill small DEM voids from the nearest valid grid cell, then filter
        # survey noise once. No tile-local padding, including across rivers.
        q = deque(i for i, h in enumerate(self.h) if h is not None)
        require(q, "No usable elevation samples")
        missing = len(self.h)-len(q)
        require(missing < len(self.h)*0.5, "Insufficient terrain coverage")
        def neighbors(i):
            if i >= self.cols:
                yield i-self.cols
            if i+self.cols < len(self.h):
                yield i+self.cols
            if i % self.cols:
                yield i-1
            if i % self.cols < self.cols-1:
                yield i+1
        while q:
            i = q.popleft()
            for near in neighbors(i):
                if self.h[near] is None:
                    self.h[near] = self.h[i]
                    q.append(near)
        for _ in range(2):
            self.h = [h*0.5+sum(self.h[n] for n in neighbors(i))*0.5/len(list(neighbors(i)))
                      for i, h in enumerate(self.h)]
        require(all(-500 <= h <= 4500 for h in self.h), "Invalid terrain")
        return missing

    def height(self, x, z):
        u = min(self.cols-1, max(0, (x-self.x)/self.step))
        v = min(self.rows-1, max(0, (z-self.z)/self.step))
        i, j = min(int(u), self.cols-2), min(int(v), self.rows-2)
        a = j*self.cols+i
        b = a+self.cols
        h, u, v = self.h, u-i, v-j
        if u+v <= 1:
            return h[a]*(1-u-v)+h[a+1]*u+h[b]*v
        return h[b+1]*(u+v-1)+h[b]*(1-u)+h[a+1]*(1-v)


def intervals(rings, depth):
    hits = []
    for ring in rings:
        for (a, b), (c, d) in zip(ring, ring[1:]+ring[:1]):
            if (b <= depth < d) or (d <= depth < b):
                hits.append(a+(depth-b)*(c-a)/(d-b))
    hits.sort()
    return zip(hits[::2], hits[1::2])


def footprints(volume):
    """Fit oriented walls. Keep holes and setbacks open with separate horizontal bands."""
    outer = volume["outer_m"]
    a, b = max(zip(outer, outer[1:]+outer[:1]), key=lambda pair: math.dist(*pair))
    angle = math.atan2(b[1]-a[1], b[0]-a[0])
    c, s = math.cos(angle), math.sin(angle)
    rings = [[(c*x+s*y, -s*x+c*y) for x, y in ring]
             for ring in [outer, *volume.get("holes_m", [])]]
    depths = sorted({round(v, 2) for ring in rings for _, v in ring})
    for low, high in zip(depths, depths[1:]):
        if high-low < 0.05:
            continue
        mid = (low+high)*0.5
        for left, right in intervals(rings, mid):
            if right-left >= 0.05:
                u = (left+right)*0.5
                yield c*u-s*mid, s*u+c*mid, (right-left)/2, (high-low)/2, angle


def building(ground, directory, uid, model):
    resolved = p.read(directory, model["resolved"])
    traits = p.read(directory, model["traits"])
    require(resolved["id"] == uid == traits["id"] and resolved["grid"] == model["grid"],
            "Mismatched Studio building")
    lon, lat, _ = model["origin"]
    x, z = ground.xz(lon, lat)
    yaw = math.radians(model["yaw"])
    c, s = math.cos(yaw), math.sin(yaw)
    color = int(traits["values"].get("facade.wall_color", "#B6B4A9").removeprefix("#"), 16)
    base = ground.height(x, z)
    for part in resolved["obstacles"]:
        h = part["height_m"]
        y = base+part["base_m"]
        if h < 0.05:
            continue
        for u, v, hw, hd, angle in footprints(part):
            bx, bz = x+c*u+s*v, z+s*u-c*v
            bottom = y if part["base_m"] > 0 else min(y, ground.height(bx, bz))-0.45
            top = y+h
            yield (bx, (top+bottom)/2, bz, hw, (top-bottom)/2, hd,
                   math.remainder(yaw-angle, math.tau), color, 0)


def profile(ground, path, width, kind):
    points = []
    for lon, lat, height, *_ in path:
        x, z = ground.xz(lon, lat)
        y = ground.height(x, z)+0.08
        points.append((x, y, z, height))
    if len(points) < 2:
        return
    # Maintain a continuous grade across a bridge even where returns on
    # water are missing. Keep valid deck observations above the terrain.
    first, last = points[0], points[-1]
    out = []
    for i, (x, y, z, height) in enumerate(points):
        if kind == 1:
            if height is None:
                t = i/(len(points)-1)
                height = (1-t)*first[1]+t*last[1]
            y = max(y, height+0.08)
        elif kind == 2:
            y = max(y+0.12, height if height is not None else y)
        elif height is not None:
            y = max(y, height+0.08)
        out.append((x, y, z))
    # Combine collinear samples only while both the lateral and height residual
    # stay below 4 cm. Preserve the two endpoints of every source alignment.
    start = 0
    while start < len(out)-1:
        end = start+1
        a = out[start]
        while end+1 < len(out):
            b = out[end+1]
            dx, dy, dz = (v-u for u, v in zip(a, b))
            length = dx*dx+dz*dz
            if length < 0.01 or length > 144:
                break
            for x, y, z in out[start+1:end+1]:
                t = ((x-a[0])*dx+(z-a[2])*dz)/length
                if not 0 < t < 1 or math.dist((x,y,z), (a[0]+t*dx,a[1]+t*dy,a[2]+t*dz)) > 0.04:
                    break
            else:
                end += 1
                continue
            break
        b = out[end]
        if math.hypot(a[0]-b[0], a[2]-b[2]) >= 0.02:
            yield (*a, *b, min(32, max(0.2, width/2)), kind)
        start = end


def water(ground, polygons):
    """Rasterize clipped PLATEAU triangles together to avoid internal shorelines."""
    bands = defaultdict(list)
    for ring in polygons:
        z = math.ceil(min(t[1] for t in ring)/4)*4
        while z < max(t[1] for t in ring):
            bands[z].extend(intervals([ring], z))
            z += 4
    for z, strips in sorted(bands.items()):
        end = -math.inf
        for left, right in sorted(strips):
            if left > end+0.2:
                if end > -math.inf:
                    yield from river_strip(ground, start, end, z)
                start = left
            end = max(end, right)
        if end > -math.inf:
            yield from river_strip(ground, start, end, z)


def river_strip(ground, x, end, z):
    while x < end-0.1:
        u = min(end, x+8)
        yield x, ground.height(x,z)+0.12, z, u, ground.height(u,z)+0.12, z, 2.03, 4
        x = u

def cells(x, z, r):
    for i in range(math.floor((x-r)/16), math.floor((x+r)/16)+1):
        for j in range(math.floor((z-r)/16), math.floor((z+r)/16)+1):
            yield i, j


def corridors(spans):
    lookup = defaultdict(list)
    for i, (x, y, z, u, v, w, r, kind) in enumerate(spans):
        if kind in (0,1,3):
            for cell in cells((x+u)/2, (z+w)/2, math.hypot(x-u,z-w)/2+2.5):
                lookup[cell].append(i)
    return lookup


def openings(spans, blocks, counts, cuts=None, lookup=None):
    """Leave a narrow driving corridor through conflicting generated solids.

    Cut the same boxes used for rendering and contact. Keep upper floors and
    side walls where possible. This is a local approximation, never a source edit.
    """
    if lookup is None:
        lookup = corridors(spans)
    for block in blocks:
        x, y, z, hw, hh, hd, angle, color, kind = block
        if kind:
            yield block
            continue
        c, s = math.cos(angle), math.sin(angle)
        def local(a, b):
            return (a-x)*c+(b-z)*s, (b-z)*c-(a-x)*s
        bottom, top = y-hh, y+hh
        left, right, front, back, above = hw, -hw, hd, -hd, bottom
        candidates = {i for key in cells(x,z,hw+hd) for i in lookup.get(key, ())}
        for i in candidates:
            a, b, d, u, v, w, r, _ = spans[i]
            if min(b, v) > top-0.08 or max(b, v)+3.4 < bottom:
                continue
            ax, az = local(a,d)
            bx, bz = local(u,w)
            # Intersect the line with an expanded footprint in building space.
            margin = max(1.4, min(2., r))
            lo, hi = 0., 1.
            for start, delta, extent in ((ax,bx-ax,hw+margin), (az,bz-az,hd+margin)):
                if abs(delta) < 1e-8:
                    if abs(start) >= extent:
                        hi = -1
                        break
                else:
                    t1, t2 = (-extent-start)/delta, (extent-start)/delta
                    lo, hi = max(lo,min(t1,t2)), min(hi,max(t1,t2))
            if lo >= hi:
                continue
            for t in (lo, hi):
                px, pz = ax+t*(bx-ax), az+t*(bz-az)
                left, right = min(left,px-margin), max(right,px+margin)
                front, back = min(front,pz-margin), max(back,pz+margin)
                above = max(above, b+t*(v-b)+3.4)
        if above <= bottom:
            yield block
            continue
        counts["clearance_cuts"] += 1
        left, right = max(left,-hw), min(right,hw)
        front, back = max(front,-hd), min(back,hd)
        cap = min(above, top)
        if cuts is not None and right > left and back > front and cap > bottom:
            u, v = (left+right)/2, (front+back)/2
            cuts.append((x+c*u-s*v, (bottom+cap)/2, z+s*u+c*v, (right-left)/2,
                         (cap-bottom)/2, (back-front)/2, angle))
        for l, r, f, b, base in ((-hw,left,-hd,hd,bottom), (right,hw,-hd,hd,bottom),
                                  (left,right,-hd,front,bottom), (left,right,back,hd,bottom),
                                  (left,right,front,back,above)):
            if min(r-l, b-f, top-base) < 0.08:
                continue
            u, v = (l+r)/2, (f+b)/2
            yield (x+c*u-s*v, (base+top)/2, z+s*u+c*v, (r-l)/2, (top-base)/2,
                   (b-f)/2, angle, color, kind)


def safe_start(ground, spans, blocks):
    """Select a wide street near the center with a clear launch and sightline."""
    roads, solids = defaultdict(list), defaultdict(list)

    candidates = []
    for link in spans:
        x, y, z, u, v, w, r, kind = link
        if kind not in (0, 3) or r < 1.5:
            continue
        for cell in cells((x+u)/2, (z+w)/2, math.hypot(x-u,z-w)/2+r):
            roads[cell].append(link)
        candidates.append(link)
    for b in blocks:
        x, y, z, hw, hh, hd, angle, _, kind = b
        if kind < 2:
            for cell in cells(x, z, math.hypot(hw+3, hd+3)):
                solids[cell].append((x,y,z,hw,hh,hd,math.cos(angle),math.sin(angle)))

    def clear(x, z, margin):
        if abs(x) > -ground.x-3.2 or abs(z) > -ground.z-3.2:
            return False
        cell = math.floor(x/16), math.floor(z/16)
        y = ground.height(x, z)+0.08
        for bx, by, bz, hw, hh, hd, c, s in solids[cell]:
            if by-hh > y+2.8 or by+hh < y-0.3:
                continue
            dx, dz = x-bx, z-bz
            if abs(dx*c+dz*s) < hw+margin and abs(dz*c-dx*s) < hd+margin:
                return False
        for a, b, d, u, v, w, r, _ in roads[cell]:
            dx, dz = u-a, w-d
            t = max(0, min(1, ((x-a)*dx+(z-d)*dz)/(dx*dx+dz*dz)))
            if math.hypot(x-a-dx*t, z-d-dz*t) <= r-1 and abs(y-b-(v-b)*t) < 0.45:
                return True
        return False

    def score(link):
        x, y, z, u, v, w, r, _ = link
        return math.hypot(x, z)-min(r, 10)*24+abs(y-v)*100

    for distance in (100, 48, 16, 4):
        for a, b, d, u, v, w, r, _ in sorted(candidates, key=score):
            x, y, z = (a+u)/2, (b+v)/2, (d+w)/2
            length = math.hypot(u-a,w-d)
            if abs(ground.height(x,z)+0.08-y) > 0.1 or abs(v-b) > length*0.08 or not clear(x,z,3):
                continue
            for sign in (1, -1):
                dx, dz = sign*(u-a)/length, sign*(w-d)/length
                if all(clear(x+dx*k, z+dz*k, 1.8) for k in range(-3, distance+1)):
                    return (x, y, z, math.atan2(dx, -dz), math.atan(sign*(v-b)/length), r), distance
    raise ValueError("No safe start on these streets")


def encode(ground, spans, blocks, meta):
    require(0 < len(spans) <= 120000 and len(blocks) <= 64000, "District exceeds the local pilot budget")
    records = bytearray()
    for link in spans:
        x,y,z,u,v,w,r,kind = link
        require(0.01 <= math.hypot(x-u,z-w) <= 256 and 0.1 <= r <= 32 and 0 <= kind <= 4
                and all(-4096 <= n <= 4096 for n in (x,z,u,w))
                and -500 <= y <= 5000 and -500 <= v <= 5000, "Invalid span")
        records.extend(struct.pack("<7fI", *link))
    for block in blocks:
        x,y,z,hw,hh,hd,yaw,color,kind = block
        require(-4096 <= x <= 4096 and -4096 <= z <= 4096 and -500 <= y <= 5000
                and all(0.02 <= n <= 512 for n in (hw,hh,hd)) and abs(yaw) <= 6.29
                and 0 <= color <= 0xffffff and 0 <= kind <= 2, "Invalid building or support")
        records.extend(struct.pack("<7f2I", *block))
    spawn, clear = safe_start(ground, spans, blocks)
    meta.update(clear_m=clear, spans=len(spans), blocks=len(blocks))
    info = p.encode(meta).encode()
    require(len(info) <= 1_048_576, "Manifest too large")
    data = bytearray(struct.pack("<I", len(info))+info)
    data.extend(struct.pack("<3f4I6f", ground.x, ground.z, ground.step, ground.cols, ground.rows,
                            len(spans), len(blocks), *spawn))
    data.extend(struct.pack(f"<{len(ground.h)}f", *ground.h))
    data.extend(records)
    return b"JHMAP001"+struct.pack("<I", zlib.crc32(data))+data


def compile_map(root, state, pointer):
    base = p.folder(root, state["run"])
    result = p.read(base, state["result"])
    report = p.read(base, result["seams"])
    kit = studio.read(root, state, pointer["base"])
    if pointer["active"] != pointer["base"]:
        edit = studio.read(root, state, pointer["active"])
        require(edit["base"] == pointer["base"], "Stale Studio edit")
        for section in ("models", "scenes", "textures"):
            kit[section].update(edit[section])
    owners = report["owners"]
    require(kit["models"].keys() == owners["buildings"].keys(), "Missing or duplicate Studio buildings")
    directory = root/"automation"/"studio"
    windows = state["tiles"]
    require(len(windows) == len(result["sources"]) == state["side"]**2
            and windows[0]["window"] == state["center"], "Incomplete source grid")
    grids, credits, roads, parks, trees, supports = {}, {}, [], [], [], []
    tracks, highways = [], []
    covered = {(key, i) for scene in kit["scenes"].values() for key, part in scene["coverage"].items()
               for i in part["rail"]}
    counts = Counter()
    ground = None
    for tile in windows:
        key = tile["window"]
        require(tile["status"] == "ready" and result["sources"].get(key) == tile["source"], "Stale tile")
        data = p.tile_data(base, tile)
        tile_seams.apply(data, report, key)
        env = (p.read(base, result["environments"][key]) if key in result["environments"]
               else data["environment"])
        grid = env["grid"]
        require(env["inputs"] == result["inputs"] and grid["id"] == "grid_"+key, "Stale environment")
        grids[grid["id"]] = grid
        if ground is None:
            ground = Ground(grid, [t["bbox"] for t in windows])
        ground.add(data["terrain"])
        for name, source in data["sources"].items():
            # Preserve attribution and pin the full private inventory by source digest.
            record = {k:source[k] for k in ("publisher","license","credit","version","terms","url","sha256")
                      if k in source}
            if record not in credits.setdefault(name, []):
                credits[name].append(record)
        for row in env["objects"]:
            if row["kind"] == "tree" and owners["props"].get(row["id"]) == key:
                x, z = ground.local(grid, *row["points_m"][0])
                trees.append((x,z,row["params"]))
            elif row["kind"] == "water" and row["shape"] == "polygon":
                parks.append([ground.local(grid, *point) for point in row["points_m"]])
        faces = grades.deck_index(data)
        for f in data["features"]:
            design = f.get("design")
            if not design:
                continue
            if design["structure"] == "tunnel":
                counts["tunnels_omitted"] += 1
                continue
            kind = 1 if design["structure"] == "bridge" else 0
            if not kind and design["surface"] in ("gravel", "dirt", "unpaved", "ground", "sand", "earth"):
                kind = 3
            if kind == 1:
                grades.bridge_samples(f, faces, counts)
                if f["attrs"].get("highway") == "motorway":
                    highways.append(design["profile"])
            roads.append((design["profile"], design["width_m"], kind))
        for index, run in enumerate(data["reconstruction"]["runs"]):
            roads.append((run["path"], run["width_m"], 2))
            if run.get("feature") is not None:
                tracks.append((key, data["features"][run["feature"]]["world_id"], run["path"]))
            if (key, index) not in covered:
                for lon, lat, foot, cap, radius in run["piers"]:
                    supports.append((*ground.xz(lon, lat), foot, cap, radius, radius))
    counts["filled_dem"] = ground.finish()
    grades.approaches(ground, roads, highways, counts)
    grades.rail_joins(tracks, counts)
    for scene in kit["scenes"].values():
        counts["flagged_scenes"] += bool(scene.get("checks"))
        for child in scene["objects"].values():
            if child["generator"] != "bridge_v1":
                continue
            obj = p.read(directory, child["resolved"])
            require(len(obj["piers"]) == len(obj["params"]["piers"]), "Inconsistent Studio piers")
            for pier, spec in zip(obj["piers"], obj["params"]["piers"]):
                x, z = ground.local(grids[obj["grid"]], *pier["at_m"])
                supports.append((x, z, pier["at_m"][2], pier["top_m"], spec[2]/2, spec[3]/2))
    spans = list(dict.fromkeys(link for path, width, kind in roads for link in profile(ground, path, width, kind)))
    spans.extend(water(ground, parks))
    # Preserve the core order (generated, authored, supports, trees). Each
    # owner retains one contiguous interval even when a cut removes all boxes.
    blocks, placements = [], {}
    lookup = corridors(spans)
    for uid, model in sorted(kit["models"].items(), key=lambda pair: (bool(pair[1].get("project")), pair[0])):
        require(model["grid"] == "grid_"+owners["buildings"][uid], "Wrong building owner")
        first, cuts = len(blocks), []
        solids = building(ground, directory, uid, model)
        blocks.extend(solids if model.get("project") else openings(spans, solids, counts, cuts, lookup))
        x, z = ground.xz(*model["origin"][:2])
        placements[uid] = (x, ground.height(x, z), z, math.radians(model["yaw"]), first, len(blocks)-first, cuts)
    for x,z,foot,cap,hw,hd in sorted(set(supports)):
        bottom = min(foot, ground.height(x,z))-0.15
        if cap > bottom+0.1:
            blocks.append((x,(bottom+cap)/2,z,hw,(cap-bottom)/2,hd,0,0x969188,1))
    for x,z,params in trees:
        h = min(50, max(1, params["height_m"]))
        r = min(10, max(0.2, params["crown_m"]/2))
        blocks.append((x,ground.height(x,z)+h/2,z,r,h/2,r,0,0x638656,2))

    counts.update(buildings=len(kit["models"]), scenes=len(kit["scenes"]), trees=len(trees),
                  piers=sum(b[-1] == 1 for b in blocks), rail=sum(s[-1] == 2 for s in spans))
    meta = dict(schema="jh.local_map.v1", run=state["run"], result=state["result"],
                studio=pointer["active"], sources=credits, windows=result["sources"],
                region="tokyo" if 139.5 < ground.lon < 139.95 and 35.5 < ground.lat < 35.9 else "local",
                origin=[ground.lon, ground.lat], meters_per_degree=[ground.mx, ground.my],
                counts=dict(counts), seams=report["stats"], usage="private driving preview")
    return encode(ground, spans, blocks, meta), meta, kit, placements


def bake(root, run, target):
    with p.lock(root, "bake"):
        state = p.load(root, run)
        require(state["status"] == "ready" and state.get("result"), "Finish the grid first")
        pointer = studio.pointer(root, state)
        require(pointer.get("active") and pointer.get("base"), "Build Studio models first")
        core, meta, kit, placements = compile_map(root, state, pointer)
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = NamedTemporaryFile(dir=target.parent, prefix=target.name+".", delete=False)
        pending = Path(temp.name)
        try:
            with temp:
                bake_studio.write(temp, root, core, kit, placements)
                temp.flush()
                os.fsync(temp.fileno())
            require(p.load(root, run).get("result") == state["result"] and studio.pointer(root, state) == pointer,
                    "Sources or Studio revision changed. Bake again.")
            pending.replace(target)
        finally:
            pending.unlink(missing_ok=True)
        return meta


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    try:
        meta = bake(args.store, args.run, installed_map())
        print(f"Installed {len(meta['windows'])} tiles and {meta['counts']['buildings']:,} buildings. "
              "Open the desktop pause menu and choose World.")
    except (ValueError, OSError, KeyError) as error:
        parser.exit(1, f"Map bake failed — {error}\n")
