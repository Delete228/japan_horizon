// SPDX-License-Identifier: GPL-3.0-only
"use strict";
const assert=require("node:assert/strict");
const Scenery=require("./environment.js");
const {triangulate,view,pick}=require("./scene.js");
const paint=(hex,t=1)=>[1,3,5].map(i=>t*parseInt(hex.slice(i,i+2),16)/255);
const part={outer_m:[[0,0],[8,0],[8,4],[0,4]],height_m:8,floors:2,rise_m:1.8,roof:"gable",
  faces:[{edge:0,role:"front"}]};
const record={yaw_deg:90,parts:[part],anchor_m:[-2,4,7],build:{mode:"generator",params:{bay_m:2.4}}};
const values={"facade.wall_color":"#998877","facade.accent":"#FF7733","roof.color":"#485A5A",
  "windows.tint":"blue","windows.width_ratio":.65,"windows.height_ratio":.5,"windows.sill_m":.8,
  "signs.format":"both","signs.blade_width_m":.8,"signs.panel_count":2,"signs.fascia_height_m":.5,
  "entry.width_m":1.4,"storefront.type":"display","balcony.type":"none"};
const site={record,feature:1,traits:{values},approach:{entrance_m:[-2,0,7]}};
const environment={buildings:[{record:null},site],objects:[]};
const world={rx:10,ry:10,base:5,environment};
assert.ok(Math.abs(Scenery.ring(record)[1][1]+4)<1e-9);
const cam=view({x:0,y:0,yaw:0,pitch:Math.PI/2,scale:4,stretch:1},80,80);
const mesh=()=>Scenery.mesh(world,paint,triangulate);
for (const roof of ["flat","hip","gable","mono","irimoya","sawtooth"]) {
  part.roof=roof;
  const [g]=mesh();
  assert.equal(g.layer,"architecture");
  assert.ok(g.vertices.every(Number.isFinite));
  const heights=g.vertices.filter((_,i)=>i%7===2);
  assert.equal(Math.max(...heights),10);
  assert.equal(Math.min(...heights),2);
  const [hit]=pick([g],cam,world,[40,40]);
  assert.equal(hit.id,1);
  if (roof==="flat") assert.ok(Math.abs(hit.z-15)<1e-9);
}
// The center of an open courtyard has no roof hit, even after rotating the site.
part.roof="flat";
part.holes_m=[[[3,1],[3,3],[5,3],[5,1]]];
assert.ok(Math.abs(Scenery.holes(record)[0][0][0]+1)<1e-9);
assert.equal(pick(mesh(),cam,world,[40,40]).length,0);
assert.equal(pick(mesh(),cam,world,[46,40])[0].id,1);
world.studioIds=new Set([site.feature]);
assert.equal(mesh().length,0);
world.studioIds.clear();
assert.ok(mesh().length>0);
part.holes_m=[];
// A solid entrance replaces the first-floor window at the same bay.
values["storefront.type"]="none";
const withDoor=mesh()[0].vertices.length;
const approach=site.approach;
site.approach=null;
assert.ok(withDoor-mesh()[0].vertices.length < 4*21);
site.approach=approach;
const before=mesh();
values["facade.wall_color"]="#FF0000";
assert.notDeepEqual(mesh(),before);
for (const [layer,types] of Object.entries(Scenery.layers)) for (const kind of types) {
  const shape=["tree","shrub","vending","pole","lamp","signal","sign","bus_stop"].includes(kind)?"point":
    ["water","vegetation","lot","field"].includes(kind)?"polygon":"line";
  const o={kind,shape,feature:2,params:{width_m:.55,height_m:1,crown_m:.7,kind:"paddy",yaw_deg:15},
    points_m:[[0,0,6],[2,1,6],[0,1,6],[0,0,6]]};
  assert.equal(Scenery.layerOf(o),layer);
  environment.objects=[o];
  const g=mesh().find(g=>g.layer===layer);
  assert.ok(g.vertices.length>0 && g.vertices.every(Number.isFinite),kind);
  assert.ok(g.vertices.every((v,i)=>i%7!==6 || v===2));
}
assert.notEqual(Scenery.ink({kind:"crop_row",params:{kind:"paddy"}}),Scenery.ink({kind:"field",params:{kind:"paddy"}}));
console.log("Environment profiles, axes, roof bounds, layer coverage and picking passed.");
