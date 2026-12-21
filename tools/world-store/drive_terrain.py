# SPDX-License-Identifier: GPL-3.0-only
"""Drape a shared terrain grid beneath solved pavement and water in the local frame."""

from collections import deque
import math

import drive_surface


def layout(data):
    west,south,east,north = drive_surface.bounds(data)
    width = max(abs(west),abs(east))
    depth = max(abs(south),abs(north))
    step = max(2, math.ceil(max(width,depth)/256))
    if step>32 or max(width,depth)>2980:
        raise ValueError("Split the region before baking a local driving map")
    w,h = max(2,math.ceil(width/step)),max(2,math.ceil(depth/step))
    return -w*step,-h*step,step,2*w+1,2*h+1


def sample(data,surface):
    x,z,step,cols,rows = layout(data)
    heights,levels = [],[]
    for j in range(rows):
        for i in range(cols):
            info = surface(x+i*step,-z-j*step)
            heights.append(info["ground_m"])
            levels.append(info.get("level_m") if info.get("water") else None)
    return heights,levels


class Ground:
    def __init__(self,data,surface,roads,water_owner):
        self.grid = layout(data)
        x,z,step,cols,rows = self.grid
        h,water = sample(data,surface)
        queue = deque(i for i,height in enumerate(h) if height is not None)
        if len(queue)<len(h)/2:
            raise ValueError("Insufficient elevation coverage")
        self.stats = dict(dem_voids=h.count(None))
        while queue:
            i = queue.popleft()
            for k in (i-cols,i+cols,i-1,i+1):
                if 0<=k<len(h) and h[k] is None and (abs(k-i)!=1 or i//cols==k//cols):
                    h[k] = h[i]
                    queue.append(k)
        # Every grid vertex of every cell touched by a face must be below
        # its plane. Barycentric interpolation then preserves the clearance
        # everywhere inside the cell, including on the terrain diagonal.
        caps = [math.inf]*len(h)
        for _,kind,a,b,c in roads:
            u,v = drive_surface.plane(a,b,c)
            west,east = (math.floor((p-x)/step) for p in (min(a[0],b[0],c[0]),max(a[0],b[0],c[0])))
            top,bottom = (math.floor((-p-z)/step) for p in (max(a[1],b[1],c[1]),min(a[1],b[1],c[1])))
            low = min(a[2],b[2],c[2])
            for j in range(max(0,top),min(rows,bottom+2)):
                base = a[2]+v*(-z-step*j-a[1])
                for i in range(max(0,west),min(cols,east+2)):
                    k = j*cols+i
                    level = base+u*(x+i*step-a[0])
                    # Avoid extending a near-vertical sliver into a deep trench.
                    bound = max(level,low-.8)-(.8 if kind==1 else .055)
                    if bound<caps[k]:
                        caps[k] = bound
        self.h = [min(val,cap,level-.9 if level is not None else math.inf)
                  for val,cap,level in zip(h,caps,water)]
        self.water = []
        dry = 0
        # Suppress flooding at vertices shared with an obstructed cell. This
        # keeps the shoreline identical on its neighbors, even under a ramp.
        wet_cells = []
        include = [level is not None for level in water]
        for j in range(rows-1):
            for i in range(cols-1):
                k = j*cols+i
                indices = (k,k+cols,k+cols+1,k+1)
                wet = [water[p] for p in indices if water[p] is not None]
                if not wet:
                    continue
                level = max(wet)
                if any(caps[p]<level+.05 for p in indices):
                    dry += 1
                    for p in indices:
                        include[p] = False
                else:
                    wet_cells.append(indices)

        # Follow the measured edge between wet and dry samples. Reuse the
        # same crossing on both sides of each cell and on its diagonal.
        crossings = {}
        def point(p):
            return (x+p%cols*step,-z-p//cols*step,water[p])
        def bank(a,b):
            if not include[a]:
                a,b = b,a
            if (a,b) not in crossings:
                u,v,level = point(a)
                i,j,_ = point(b)
                for _ in range(6):
                    east,north = (u+i)/2,(v+j)/2
                    if surface(east,north).get("water"):
                        u,v = east,north
                    else:
                        i,j = east,north
                # A strict interior midpoint leaves a nonzero clipped face
                # even if the only wet sample is exactly the original vertex.
                # The grid and the 1/128 station fractions are exact in f32.
                u,v = (u+i)/2,(v+j)/2
                low = (u,v,level)
                high = (u,v,max(level,min(self.h[b],caps[a],caps[b])))
                crossings[a,b] = low,high
            return crossings[a,b]
        def add(tri):
            if not any(include[p] for p in tri):
                return
            # Each water centroid identifies exactly one original terrain
            # triangle in the renderer. Cover the rest of that same triangle
            # with a dry cap from the bank crest to the original dry heights.
            poly,land,wall = [],[],[]
            for a,b in zip(tri,tri[1:]+tri[:1]):
                if include[a]:
                    poly.append(point(a))
                else:
                    land.append((*point(a)[:2],self.h[a]))
                if include[a]!=include[b]:
                    pair = bank(a,b)
                    poly.append(pair[0])
                    land.append(pair[1])
                    wall.append(pair)
            for kind,ring in ((6,poly),(10,land)):
                self.water.extend((water_owner,kind,ring[0],p,q) for p,q in zip(ring[1:],ring[2:]))
            if wall:
                (a,b),(c,d) = wall
                if b[2]>a[2]:
                    self.water.append((water_owner,15,a,c,b))
                if d[2]>c[2]:
                    self.water.append((water_owner,15,b,c,d))
        for a,b,c,d in wet_cells:
            add((a,b,d))
            add((b,c,d))
        self.stats.update(water_faces=sum(k==6 for _,k,*_ in self.water),
                          dry_bank_faces=sum(k==10 for _,k,*_ in self.water),
                          bank_stations=len(crossings),dry_fringe_cells=dry,
                          ground_cuts=sum(a<b for a,b in zip(self.h,h)))
        self.levels = water

    def surface(self,east,north):
        x,z,step,cols,rows = self.grid
        u = max(0.,min(cols-1,(east-x)/step))
        v = max(0.,min(rows-1,(-north-z)/step))
        i,j = min(int(u),cols-2),min(int(v),rows-2)
        level = self.levels[round(v)*cols+round(u)]
        u,v = u-i,v-j
        a = j*cols+i
        b = a+cols
        h = self.h
        if u+v<=1:
            y = h[a]+(h[a+1]-h[a])*u+(h[b]-h[a])*v
        else:
            y = h[b+1]+(h[b]-h[b+1])*(1.-u)+(h[a+1]-h[b+1])*(1.-v)
        return dict(ground_m=y,water=level is not None,level_m=level)
