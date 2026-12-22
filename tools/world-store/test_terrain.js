// SPDX-License-Identifier: GPL-3.0-only
// Synthetic DEM samples, without media, geodata or browser dependencies.
"use strict";
const assert=require("node:assert/strict");
const {relief}=require("./terrain.js");

function terrain(z_m) {
  return relief({base:3, xy:p=>p, terrain:{cols:2, rows:2, bbox:[0,0,1,1], z_m}});
}
const ground=terrain([3,5,7,11]);
const close=(value,expected) => assert.ok(Math.abs(value-expected)<1e-6, value+" vs "+expected);
close(ground.sample([0,1]),3);
close(ground.sample([1,0]),11);
close(ground.sample([.5,.5]),7);
close(ground.sample([.75,.75]),6);
close(ground.sample([.25,.25]),7);
assert.equal(ground.sample([-1,1]),null);
const vertices=ground.mesh();
assert.equal(vertices.length,42);
for (let i=0; i<vertices.length; i+=7) {
  close(ground.sample([vertices[i],vertices[i+1]]),vertices[i+2]+3);
  assert.equal(vertices[i+6],-2);
  for (const c of vertices.slice(i+3,i+6)) assert.ok(c>=0 && c<=1);
}
const edge=terrain([null,5,7,11]);
assert.equal(edge.mesh().length,21);
assert.equal(edge.sample([.1,.9]),null);
close(edge.sample([.75,.25]),8.5);
close(edge.sample([1,1]),5);
assert.equal(terrain([null,null,4,-1]).mesh().length,0);
assert.equal(relief({}).mesh().length,0);
assert.equal(relief({}).sample([0,0]),null);

const plant={lines:[[[.5,.5]]],attrs:{height_m:10,crown_diameter_m:4,trunk_circumference_cm:80}};
const tree=[];
ground.tree(plant,(a,b,c,color)=>{
  tree.push(a,b,c);
  assert.ok(color.every(k=>k>=0 && k<=1));
});
assert.ok(tree.every(p=>p.every(Number.isFinite)));
close(Math.min(...tree.map(p=>p[2])),4);
close(Math.max(...tree.map(p=>p[2])),14);
close(Math.max(...tree.map(p=>Math.hypot(p[0]-.5,p[1]-.5))),2);
close(Math.hypot(tree[0][0]-.5,tree[0][1]-.5),.8/(2*Math.PI));
console.log("Terrain mesh, elevation, tree dimensions and missing observations passed.");
