// SPDX-License-Identifier: GPL-3.0-only
"use strict";
const assert=require("node:assert/strict");
const {move,page,presets,region,polygon}=require("./island.js");

const [lon,lat,alt,yaw,pitch]=presets.bay;
const camera={lon,lat,alt,yaw,pitch};
const base=page(camera,alt,17);
assert.deepEqual(base,page({...camera,lon:lon+1e-9},alt,17));
assert.equal(page(camera,alt,14).zoom,14);
assert.equal(page(camera,alt,14).size,base.size);
assert.ok(page(camera,alt/2,17).bbox[2]-page(camera,alt/2,17).bbox[0]<base.bbox[2]-base.bbox[0]);

// A westbound flight crosses several resolution tiers. The eye stays in the grid,
// and adjacent pages in the same row and scale align exactly at shared columns.
camera.yaw=270;
let prev,changes=0;
for(let i=0;i<100;i++){
  const next=page(camera,10500,17);
  const [w,s,e,n]=next.bbox;
  assert.ok(w<=camera.lon && s<=camera.lat && e>=camera.lon && n>=camera.lat);
  if (prev && prev!==w) {
    changes++;
    const shift=(prev-w)/(e-w)*(next.size-1);
    assert.ok(Math.abs(shift-Math.round(shift))<1e-5);
  }
  prev=w;
  move(camera,1000,0,0);
}
assert.ok(changes>5 && camera.lon<139);
assert.equal(camera.lat,lat);
move(camera,0,100,50);
assert.ok(camera.lat>lat && camera.alt===alt+50);
move(camera,0,0,-1e7);
assert.ok(camera.alt>0);

for(const [lon,lat,alt,yaw,pitch] of Object.values(presets)){
  const {bbox,size}=page({lon,lat,alt,yaw,pitch},alt,17);
  const [w,s,e,n]=bbox;
  assert.ok(w<=lon && s<=lat && e>=lon && n>=lat && size<=257);
  assert.ok(JSON.stringify({action:"grid",bbox,size,zoom:17}).length<=256);
}
const a={lon:139.4,lat:35.7},b={lon:139.5,lat:35.6};
const area=region(a,b);
assert.deepEqual(area,region(b,a));
const geometry=polygon(area);
assert.equal(geometry.type,"Polygon");
assert.deepEqual(geometry.coordinates[0],[[139.4,35.6],[139.5,35.6],[139.5,35.7],[139.4,35.7],[139.4,35.6]]);
console.log("Flight controls, shared grid columns and area export passed.");
