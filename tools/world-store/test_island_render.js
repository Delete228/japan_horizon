// SPDX-License-Identifier: GPL-3.0-only
// Exercise camera conventions, shared geometry and ray picking using invented elevations.
"use strict";
const assert = require("node:assert/strict");
const renderer = require("./island_render.js");

const grid = {
  west:139, south:35, east:139.02, north:35.02, cols:3, rows:3,
  heights:[0, 0, 0, 0, 30, 0, 0, 0, 0],
  models:[1, 2, 3, 1, 5, 4, 1, 2, 3],
  deltas:[0, 0, 0, 0, -7, 0, 0, 0, 0],
  cover:["bamboo","paddy","forest","bare","urban","grass","field","wetland","snow"]
};
const camera = {lon:139.01, lat:35.01, alt:2600, yaw:0, pitch:-90};
const close = (a,b,tol=1e-6) => assert.ok(Math.abs(a-b)<tol,`${a} vs ${b}`);
function look(g=grid, edits=false, water=true, cam={}, stretch=1) {
  return renderer.view(renderer.mesh(g,edits,water),{...camera,...cam},1200,800,stretch);
}

const m=renderer.mesh(grid,false);
assert.ok(m.data.every(Number.isFinite));
assert.equal(m.indices.length,24);
assert.equal(new Set(m.indices).size,9);
assert.equal(m.indices.filter(i=>i===4).length,6);
assert.throws(()=>renderer.mesh({...grid,rows:1}),/grid/);
assert.throws(()=>renderer.mesh({...grid,north:35}),/grid/);

// Both triangles of the northwest cell share NW to SE. A change in source resolution
// has no effect on topology or reprojection. Project and pick use canvas CSS pixels.
for (const stretch of [1,4,8]) {
  for (const yaw of [0,33,90,178,270]) {
    const v=look(grid,false,true,{yaw},stretch);
    for (const [u,t] of [[1,1],[.8,.8],[.64,.9],[.97,.23],[.32,.65]]) {
      const lon=139+u*.01, lat=35.02-t*.01, z=Math.min(u,t)*30;
      const screen=v.project(lon,lat,z);
      const hit=v.pick(screen.x,screen.y);
      close(hit.lon,lon);
      close(hit.lat,lat);
      close(hit.height,z);
      assert.equal(hit.index,Math.round(t)*3+Math.round(u));
    }
  }
}
const edited=look(grid,true);
close(edited.pick(600,400).height,23);
close(look().pick(600,400).height,30);
assert.equal(grid.heights[4],30);
assert.equal(look().pick(-1,0),null);
assert.equal(look().pick(0,0),null);
assert.equal(look().project(139.01,35.01,3000),null);
assert.equal(look(grid,false,true,{pitch:30}).pick(600,400),null);
assert.ok(look().project(139.01,35.015,0).y<400);
assert.ok(look(grid,false,true,{yaw:90}).project(139.015,35.01,0).y<400);

// A ray arriving from outside the tile should land on the near face of a hill,
// including at pitch zero, and never select a point beyond the first ridge.
const ridge=look(grid,false,true,{lon:138.99,yaw:90,pitch:0,alt:15});
const ridgeHit=ridge.pick(600,400);
close(ridgeHit.lon,139.005);
close(ridgeHit.height,15);
assert.equal(ridge.pick(600,0),null);

const submerged={...grid, heights:[0,0,0,0,-4,0,0,0,0],
  water:[null,null,null,null,"river"], levels:[null,null,null,null,2]};
close(look(submerged).pick(600,400).height,2);
close(look(submerged,false,false).pick(600,400).height,-4);
const gap={...grid, heights:grid.heights.map(()=>null)};
assert.equal(look(gap).pick(600,400).height,null);
const sea={...gap,water:Array(9).fill("sea")};
close(look(sea).pick(600,400).height,0);
assert.equal(look(sea,false,false).pick(600,400).height,null);
assert.throws(()=>renderer.create({getContext:()=>null}), /WebGL 2/);
console.log("Island relief, water, gaps, shared resolution transitions and ray picks passed.");
