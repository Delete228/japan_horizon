#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compile a pinned driving review into a private building-free JHMAP003 map."""

import argparse
from collections import defaultdict
from hashlib import sha256
import itertools
import json
import math
import os
from pathlib import Path
import struct
import zlib

import drive_detail
import drive_surface as mesh
import drive_terrain
import drive_routes
import game_profiles
import game_impact
import island
import network
import network_junction as junction
import production
from bake import require


def xyz(p):
    return p[0],p[2],-p[1]


def select_start(data,roads,owners,spans,blocks):
    """Start on a clear directed lane approaching the requested bridge when present."""
    edges = {e["id"]:e for e in data["edges"]}
    w,s,e,n = mesh.bounds(data)
    bounds = w+6,s+6,e-6,n-6
    near = [r for r in edges.values() if r["structure"]=="bridge" and
            "万世橋" in r["attrs"].get("name","") and r["samples"][0][1]<r["samples"][-1][1]]
    target = near[0]["samples"][0] if near else (0.,0.)
    def priority(section):
        owner,k,a,b = section
        edge = edges[owners[owner]]
        north = b[1]>a[1]
        avenue = near and north and edge["attrs"].get("ref") == near[0]["attrs"].get("ref")
        aim = (target[0]-33,target[1]-100) if avenue else target[:2]
        return (not avenue,math.dist(aim,a[:2])-4*min(10.,a[3]),owner)
    options = [row for row in spans if row[1] in (0,1,3) and row[2][3]>=3.
               and mesh.inside(bounds,row[2]) and mesh.inside(bounds,row[3])]
    by_owner = defaultdict(list)
    for o,k,*pts in roads:
        by_owner[o].append(pts)
    for owner,k,a,b in sorted(options,key=priority):
        x,y,z = ((u+v)/2 for u,v in zip(a[:3],b[:3]))
        for tri in by_owner[owner]:
            if min(junction._area(p,q,(x,y)) for p,q in zip(tri,tri[1:]+tri[:1])) < -1.e-8:
                continue
            h = mesh.height(tri,(x,y))
            if abs(h-z)>.25 or any(t+hh>h and t-hh<h+2.5 and
                    math.hypot(x-u,y-v)<math.hypot(hu+2.7,hv+2.7) for u,v,t,hu,hv,hh,*_ in blocks):
                continue
            yaw = math.atan2(b[0]-a[0],b[1]-a[1])
            pitch = math.atan2(b[2]-a[2],math.dist(a[:2],b[:2]))
            return (x,h,-y,yaw,pitch,a[3]/2), owner
    raise ValueError("No clear road for the starting position")


def pack(meta,ground,spawn,spans,blocks,layers):
    header = json.dumps(meta,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    require(len(header)<=1<<20 and len(spans)<=240000 and len(blocks)<=64000,"Oversized driving core")
    buf = bytearray(struct.pack("<I",len(header))+header)
    buf.extend(struct.pack("<3f4I6f",*ground.grid,len(spans),len(blocks),*spawn))
    buf.extend(struct.pack("<%df"%len(ground.h),*ground.h))
    for _,k,a,b in spans:
        require(.011<=math.dist(a[:2],b[:2])<=255.99 and .1<=a[3]/2<=32,"Invalid minimap span")
        buf.extend(struct.pack("<7fI",*xyz(a),*xyz(b),a[3]/2,0 if k==2 else k))
    for x,y,h,w,l,r,yaw,color,k in blocks:
        require(k==1 and .02<=min(w,l,r) and max(w,l,r)<=512 and abs(yaw)<=6.29,"Invalid support")
        buf.extend(struct.pack("<7fII",x,h,-y,w,r,l,yaw,color,k))
    count = sum(len(rows) for rows in layers)
    require(0<count<=2_000_000,"Too many triangles")
    buf.extend(struct.pack("<I",count))
    face = struct.Struct("<9fII")
    for owner,k,a,b,c in itertools.chain(*layers):
        require(0<=k<=19 and owner>0 and all(-4096<=x<=4096 and -4096<=y<=4096 and -500<=z<=5000
                for x,y,z in (a,b,c)), "Invalid face")
        buf.extend(face.pack(*xyz(a),*xyz(b),*xyz(c),owner,k))
    require(len(buf)+12<=96<<20,"Map is too large for the game")
    return b"JHMAP003"+struct.pack("<I",zlib.crc32(buf))+buf


def compile_map(data,record,surface):
    roads,owners,spans,stats = mesh.build(data)
    ground = drive_terrain.Ground(data,surface,roads,len(owners)+1)
    detail,blocks,extras = drive_detail.build(data,ground.surface,roads,owners)
    spawn,first = select_start(data,roads,owners,spans,blocks)
    report = dict(network=record["name"],source=record["result"],owners=owners,start=first,
                  start_xyz_yaw=spawn[:4],spans=len(spans),tops=len(roads),buildings=0,
                  details=len(detail),solids=len(blocks),surface=stats,
                  terrain=ground.stats,structures=extras,
                  remaining=data["gameplay"]["summary"]["remaining"])
    meta = dict(schema="jh.local_map.v3",studio=data["kit"],region="tokyo",
                result=record["result"],sources=dict(revision=record["source_revision"],
                input=record["input"],terrain=record["terrain"],frame=data["frame"],
                credits="OpenStreetMap contributors (ODbL), GSI, Project PLATEAU. Private pilot."))
    buf = pack(meta,ground,spawn,spans,blocks,(roads,ground.water,detail))
    report.update(size=len(buf),sha256=sha256(buf).hexdigest())
    return buf,report,mesh.Index(roads)


def bake(root,name,path):
    rec = network.read(root,name)
    require(rec.get("gameplay",{}).get("version")==game_impact.VERSION,"Expected a reviewed driving map")
    data = production.read(network.base(root),rec["result"])
    src = production.read(network.base(root),rec["input"])
    require(src["terrain"]==rec["terrain"] and src["sources"]==rec["source_revision"]
            and data["input"]==rec["input"] and data["name"]==name,"Mismatched source")
    terrain = network.Terrain(src,island.Island(root,src["terrain"]))
    surface = game_profiles.terrain_surface(data,terrain.surface)
    buf,report,index = compile_map(data,rec,surface)
    lines = [json.dumps(dict(crc32=zlib.crc32(buf),schema="jh.driving_routes.v1"))]
    for row in drive_routes.routes(data,report["owners"],report["start"],report["start_xyz_yaw"],index):
        lines.append(json.dumps(row,separators=(",",":"),allow_nan=False))
    with production.lock(root,"network"):
        require(network.read(root,name)["result"]==rec["result"],"Map changed during bake")
        production.atomic(path.with_suffix(".routes.jsonl"),("\n".join(lines)+"\n").encode())
        production.atomic(path.with_suffix(".audit.json"),json.dumps(report,sort_keys=True).encode())
        production.atomic(path,buf)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("--store",type=Path,default=os.getenv("JH_WORLD_STORE"))
    parser.add_argument("--output",type=Path)
    args = parser.parse_args()
    if not args.store or not args.name.endswith("_play"):
        parser.error("Set JH_WORLD_STORE and supply a *_play network")
    root = args.store.expanduser().resolve()
    path = (args.output or root/"driving"/args.name/"maps"/"tokyo.jhmap").expanduser().resolve()
    require(path.suffix==".jhmap" and not path.is_relative_to(Path(network.__file__).resolve().parents[2]),
            "Save a private .jhmap outside the checkout")
    with production.lock(root,"bake"):
        report = bake(root,args.name,path)
    del report["owners"]
    print(json.dumps(dict(report,output=str(path)),sort_keys=True))


if __name__=="__main__":
    main()
