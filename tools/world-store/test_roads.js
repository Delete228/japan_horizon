// SPDX-License-Identifier: GPL-3.0-only
// Synthetic turn, profile, pier and level diagram checks. Run with Node.js.
"use strict";
const assert=require("node:assert/strict");
const Roads=require("./roads.js");
const {prepare,mesh}=require("./scene.js");

function fixture() {
  const nodes=["A","B","C","D"].map((id,i)=>({id,lon:139+i*.0002,lat:35,
    kind:i===0||i===3 ? "end" : "junction",z_m:5}));
  const features=[], edges=[];
  for (const [id,i,j,length_m] of [["fast",0,1,5],["detour",0,2,12],["back",1,2,12],["end",1,3,23]]) {
    const path=[i,j].map(k=>[nodes[k].lon,nodes[k].lat]);
    const profile=path.map((p,k)=>[...p,5,k*length_m,"modeled"]);
    const design={profile,width_m:6,lanes:2,surface:"asphalt",structure:"ground"};
    edges.push({id,feature:features.length,a:nodes[i].id,b:nodes[j].id,length_m,path,
      start_m:0,end_m:length_m,eligible:true,direction:id==="back"?"reverse":"forward"});
    features.push({attrs:{},kind:"street",paths:[path],design});
  }
  const movements=[["C","detour","back"],["B","back","end"]];
  return {features,bbox:[138.999,34.999,139.001,35.001],graph:{nodes,edges,movements},crossings:[]};
}
const data=fixture();
const model=prepare(data).transport;
const route=Roads.search(model,"A","D");
assert.equal(route.length_m,47);
assert.deepEqual(route.path.map(step=>[step.edge.id,step.reverse]),[["detour",false],["back",true],["end",false]]);
assert.equal(Roads.search(model,"A","B").length_m,5);
assert.equal(Roads.search(model,"D","A"),null);
assert.equal(Roads.search(model,"missing","A"),null);
assert.deepEqual(Roads.example(model),["A","D"]);
data.graph.edges[1].eligible=false;
assert.equal(Roads.search(prepare(data).transport,"A","D"),null);
assert.equal(Roads.search(model,"A","D").length_m,47);
assert.ok(Roads.offsetLine([[0,0],[1,0],[1,0],[0,0]],2).flat().every(Number.isFinite));

const gap=fixture();
gap.graph.edges.splice(1);
gap.graph.movements=[];
gap.features.splice(1);
const street=gap.features[0];
street.design.profile.splice(1,0,[139.0001,35,null,2.5,"unknown"]);
street.design.structure="bridge";
street.attrs.layer="70";
gap.viaducts={spans:[{features:[1],path:[[139,35,11],[139.0002,35,11]],width_m:3.4,
  depth_m:1.2,piers:[[139,35,3,9.8,.65]]}]};
gap.features.push({kind:"railway",attrs:{bridge:"yes"},paths:[street.paths[0]]});
const original=JSON.stringify(street.design);
const groups=mesh(prepare(gap));
assert.ok(groups.every(g=>g.vertices.every(Number.isFinite)));
const byLayer=layer=>groups.find(g=>g.layer===layer).vertices;
assert.equal(byLayer("carriage").length,0);
assert.ok(byLayer("roadGuide").length>0);
assert.ok(Math.max(...byLayer("roadGuide").filter((_,i)=>i%7===2))<13);
assert.equal(Math.min(...byLayer("viaduct").filter((_,i)=>i%7===2)),3);
assert.equal(JSON.stringify(street.design),original);
street.attrs.layer="1";
assert.deepEqual(mesh(prepare(gap)),groups);

const roof=prepare({bbox:gap.bbox,crossings:[],features:[{kind:"bridge",
  attrs:{geometry:"RoofSurface"},paths:[[[139,35],[139.0002,35],[139.0002,35.0002],[139,35]]]}]});
assert.ok(mesh(roof).every(g=>!g.vertices.length));

const stack=fixture();
stack.features[0].attrs.layer="-2";
stack.features[3].attrs.layer="3";
const network=prepare(stack).transport;
const lower=network.edges.get("fast").guide;
assert.equal(lower[lower.length-1][2],network.edges.get("end").guide[0][2]);
assert.equal(network.edges.get("fast").points[0][2],5);
const covered=prepare(fixture());
covered.studioCoverage={road:new Map([[0,"first"]]),rail:new Map()};
const drawing=mesh(covered);
assert.ok(drawing.find(g=>g.layer==="carriage" && g.proxy).vertices.length);
for (const layer of ["carriage","laneGuide"]) {
  const regular=drawing.find(g=>g.layer===layer && !g.proxy).vertices;
  assert.ok(regular.length);
  assert.ok(regular.every((v,i)=>i%7!==6 || v!==0));
  const all=mesh(prepare(fixture())).find(g=>g.layer===layer).vertices.length;
  assert.equal(all,regular.length+drawing.find(g=>g.layer===layer && g.proxy).vertices.length);
}
assert.ok(drawing.find(g=>g.layer==="roadGuide" && !g.proxy).vertices.some((v,i)=>i%7===6 && v===0));
const owners=covered.studioCoverage.road;
for (const i of [1,2,3]) owners.set(i,"other");
assert.ok(mesh(covered).some(g=>g.layer==="carriage" && !g.proxy && g.vertices.length));
owners.set(0,"other");
assert.ok(mesh(covered).filter(g=>g.layer==="carriage").every(g=>g.proxy));
console.log("Turn-aware paths, one-way travel, profile gaps, rail supports and diagram levels passed.");
