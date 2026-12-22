// SPDX-License-Identifier: GPL-3.0-only
// Run with Node.js. The viewer itself only needs a browser.
"use strict";
const assert = require("node:assert/strict");
const {prepare,view,mesh,pick,triangulate} = require("./scene.js");

const ring = [[139,35],[139.001,35],[139.001,35.001],[139,35.001],[139,35]];
const building = {kind:"building",attrs:{height_m:16,z_min_m:3},paths:[ring]};
const road = {kind:"road",attrs:{},paths:[ring],surfaces:{deck:[
  ring.slice(0,3).map(([x,y])=>[x,y,5]),
  [ring[0],ring[2],ring[3]].map(([x,y])=>[x,y,5])
]}};
const data={bbox:[139,35,139.001,35.001],features:[building,road],crossings:[]};
const world=prepare(data);
const cam=view({x:0,y:0,yaw:0,pitch:Math.PI/2,scale:3,stretch:1},800,600);
const groups=mesh(world);
assert.ok(groups.every(g=>g.vertices.every(Number.isFinite)));
const hits=pick(groups,cam,world,[400,300]);
assert.deepEqual(hits.map(h=>h.id),[0,1]);
assert.equal(hits[0].z,19);
assert.equal(hits[1].z,5);
assert.deepEqual(pick(groups,cam,world,[20,10]),[]);

const tilted=view({x:51,y:-20,yaw:.6,pitch:.34,scale:1.25,stretch:2},800,600);
const [x,y]=tilted.ground(...tilted.project([17,-10,0]));
assert.ok(Math.abs(x-17)<1e-8 && Math.abs(y+10)<1e-8);
const concave=[[0,0],[0,3],[1,3],[1,1],[3,1],[3,0],[0,0]];
let area=0;
triangulate(concave,([x,y],[a,b],[u,v])=>{area+=((a-x)*(v-y)-(b-y)*(u-x))/2;});
assert.equal(area,5);

function track(i,layer,name) {
  return {kind:"railway",attrs:{bridge:"yes",name,layer},paths:[[ring[i],ring[i+1]]]};
}
const rail={...data,features:[track(0,"4","A"),track(1,"2","A"),track(2,"1","B")],
  crossings:[{lon:139,lat:35,kind:"tracks",a:0,b:2}]};
const stack=prepare(rail);
assert.deepEqual([...stack.upper].map(f=>f.index),[0,1]);
const before=mesh(stack);
rail.features[0].attrs.layer="20";
assert.deepEqual(mesh(prepare(rail)),before);
rail.features[0].attrs.layer="unknown";
assert.equal(prepare(rail).upper.size,0);
console.log("Scene projection, picking, triangulation and relative guide checks passed.");

const gap=track(0,"9","Observation");
gap.profile=[[139,35,8,0],[139.0002,35,10,18],[139.0004,35,null,36],[139.0006,35,15,54]];
const layered=prepare({...data,features:[building,gap],
  terrain:{cols:2,rows:2,bbox:data.bbox,z_m:[4,4,4,4]}});
const observed=mesh(layered);
const band=observed.find(g=>g.layer==="bands").vertices;
assert.equal(band.length,42);
assert.equal(Math.min(...band.filter((v,i)=>i%7===2)),5);
assert.equal(Math.max(...band.filter((v,i)=>i%7===2)),7);
assert.deepEqual(pick(observed,cam,layered,[400,300]).map(h=>h.id),[0]);
assert.ok(observed.every(g=>g.vertices.every(Number.isFinite)));
console.log("Profile gaps, local elevations and terrain picking passed.");

// An owner may span two windows. Keep the whole resolved building visible and pickable.
const {gpu,software}=require("./scene.js");
const outside={layer:"architecture",vertices:new Float32Array([
  2,0,1,.5,0,0,7, 4,0,1,.5,0,0,7, 2,2,1,.5,0,0,7
])};
const crop={rx:1,ry:1,base:0};
const source={...outside,layer:"building"};
const fitted={...outside,studio:true,image:{width:128,height:128},uv:new Float32Array([0,0,1,0,0,1])};
const cursor=cam.project([2.5,.5,0]);
assert.deepEqual(pick([source],cam,crop,cursor),[]);
assert.equal(pick([outside],cam,crop,cursor)[0].id,7);
assert.equal(pick([fitted],cam,crop,cursor)[0].id,7);
const fills=[];
const brush={setTransform(){},clearRect(){},beginPath(){},lineTo(){},closePath(){},stroke(){},
  fill(){ fills.push(this.fillStyle); }};
software({width:800,height:600,getContext:()=>brush},crop,[outside,source,fitted],cam,[7]);
assert.deepEqual(fills,["#39ac91","rgb(128,0,0)"]);

// Verify that shared images upload once and survive disposal of just one material group.
const draws=[], textures=[], buffers=[], uploads=[];
let chosen, clip;
const gl=new Proxy({
  getProgramParameter:()=>true,getShaderParameter:()=>true,
  getUniformLocation:(_,name)=>name, getAttribLocation:(_,name)=>name,
  createBuffer:()=>({}),createTexture:()=>({}),
  uniform1i(key,value){ if (key==="clipExtent") clip=value; },
  uniform2f(key,value){ if (key==="chosen") chosen=value; },
  drawArrays(){ draws.push([clip,chosen]); },
  texImage2D(...args){ uploads.push(args.at(-1)); },
  deleteTexture(t){ textures.push(t); },deleteBuffer(b){ buffers.push(b); }
},{get(obj,key){return obj[key]??(()=>{});}});
const renderer=gpu({getContext:()=>gl,width:800,height:600});
const second={...fitted,layer:"rebuilt"};
assert.equal(pick([second],cam,crop,cursor)[0].id,7);
software({width:800,height:600,getContext:()=>brush},crop,[second],cam,[7]);
assert.equal(fills[2],"rgb(128,0,0)");
renderer.render(crop,[source,fitted,outside,second],cam,[7]);
assert.deepEqual(draws,[[1,7],[0,-1],[0,7],[0,-1]]);
renderer.render(crop,[fitted],cam,[7]);
assert.equal(uploads.filter(img=>img===fitted.image).length,1);
renderer.dispose([source,fitted,outside]);
assert.equal(textures.length,0);
renderer.dispose([second,fitted]);
assert.equal(textures.length,1);
assert.equal(new Set(buffers).size,6);
renderer.render(crop,[fitted],cam,[7]);
assert.equal(uploads.filter(img=>img===fitted.image).length,2);
renderer.dispose([fitted]);
assert.equal(textures.length,2);
console.log("Whole buildings, image sharing, release and proxy fallback passed.");
