// SPDX-License-Identifier: GPL-3.0-only
// Synthetic continuous rail mesh checks. All distances in the fixtures are meters.
"use strict";
const assert=require("node:assert/strict");
const Roads=require("./roads.js");
const {view,pick}=require("./scene.js");

const camera=view({x:0,y:0,scale:10,pitch:Math.PI/2,yaw:0,stretch:1},500,500);
const rgb=hex=>[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255);
const point=(x,y,node=null,status="restored",z=15)=>[x,y,z,0,status,node];
const run=(feature,...path)=>({feature,path,width_m:3.4,depth_m:1.2,piers:[]});

function build(runs) {
  const features=runs.map(()=>({attrs:{gauge:"1435"}}));
  const world={features,xy:p=>p,base:4,rx:25,ry:25,reconstruction:{runs}};
  const original=JSON.stringify(runs);
  world.transport=Roads.compile(world);
  const groups=Roads.geometry(world,rgb);
  assert.equal(JSON.stringify(runs),original);
  assert.deepEqual(groups.map(g=>g.layer),["rebuilt"]);
  const v=groups[0].vertices;
  assert.ok(v.every(Number.isFinite));
  const vertices=[];
  for (let i=0;i<v.length;i+=7) vertices.push(v.slice(i,i+7));
  const hits=(x,y)=>pick(groups,camera,world,camera.project([x,y]));
  return {vertices,hits,rebuilt:world.transport.rebuilt};
}

const single=run(0,point(-6,0,null,"observed"),point(-2,0,null,"observed"),
  point(2,0,"middle"),point(6,0,null,"estimated",16));
single.path[2][3]=8;
single.piers.push([-2,0,5,13.8,.65]);
const mixed=build([single]);
assert.deepEqual(mixed.rebuilt[0].path[2],[2,0,11,8,"restored","middle"]);
assert.deepEqual(mixed.rebuilt[0].piers[0],[-2,0,1,9.8,.65]);
assert.equal(Math.min(...mixed.vertices.map(v=>v[2])),1);
assert.ok(Math.abs(mixed.hits(4,0)[0].z-15.5)<1e-5);
for (const [i,status] of ["observed","restored","estimated"].entries()) {
  const row=single.path[i], next=single.path[i+1];
  assert.equal(Roads.railStatus(next[4],row[4]),status);
  const expected=rgb(Roads.railColors[status]).map(Math.fround);
  assert.ok(mixed.vertices.some(v=>v[0]===row[0] && v[2]===11 && expected.every((c,j)=>c===v[3+j])));
}

// Two run ends face the same node in source order. Both must use exactly
// the same pair of deck corners despite opposite local normals.
const west=run(0,point(-8,0),point(0,0,"joint"));
const north=run(1,point(0,8),point(0,0,"joint"));
const bend=build([west,north]);
for (const side of [-1,1]) {
  const corner=bend.vertices.filter(([x,y,z])=>x===Math.fround(1.7*side) && y===-x && z===11);
  assert.deepEqual(new Set(corner.map(v=>v[6])),new Set([0,1]));
}
assert.equal(bend.hits(-4,0)[0].id,0);
assert.equal(bend.hits(0,4)[0].id,1);
assert.ok(bend.hits(.9,-.8).length);
assert.equal(build([west,run(1,point(0,8),point(0,0,"other"))]).hits(.9,-.8).length,0);

// No spike at a near reversal. The outer bevel covers the exposed wedge.
const tight=build([run(0,point(-8,0),point(0,0),point(-8,.0001),point(-8,.0001))]);
assert.ok(tight.vertices.every(([x,y])=>x<=1.701 && Math.abs(y)<=1.701));
assert.equal(tight.hits(1,0)[0].id,0);
const fork=build([west,north,run(2,point(0,0,"joint"),point(-8,8))]);
assert.ok(fork.hits(.9,-.8).length);
assert.equal(fork.hits(-4,4)[0].id,2);

// Clipped pieces of one way have no implied segment across the missing area.
const separate=build([run(0,point(-8,0),point(-4,0)),run(0,point(4,0),point(8,0))]);
assert.equal(separate.hits(0,0).length,0);
const invalid=build([run(0,point(-8,0),point(-4,0),point(0,0,null,"estimated",null),point(8,0))]);
assert.equal(invalid.hits(0,0).length,0);
// Only one of two separate runs belonging to the same source receives a Studio span.
const preview={transport:{rebuilt:separate.rebuilt,edges:new Map(),nodes:new Map(),spans:[]},
  features:[{attrs:{}}],studioCoverage:{rail:new Map([[separate.rebuilt[0],"one"]])}};
const stacks=Roads.geometry(preview,rgb);
assert.equal(stacks.length,2);
for (const group of stacks) {
  assert.equal(group.layer,"rebuilt");
  assert.ok(group.vertices.every((v,i)=>i%7!==0 || (group.proxy ? v<0 : v>0)));
}
const forks=fork.rebuilt;
preview.transport.rebuilt=forks;
preview.features=forks.map(()=>({attrs:{}}));
preview.studioCoverage.rail=new Map(forks.map((r,i)=>[r,"span"+i]));
assert.ok(Roads.geometry(preview,rgb).some(g=>!g.proxy && g.vertices.length));
preview.studioCoverage.rail=new Map(forks.map(r=>[r,"same"]));
assert.ok(Roads.geometry(preview,rgb).every(g=>g.proxy));
console.log("Rail deck continuity, status colors, forks, picking and clipped runs passed.");
