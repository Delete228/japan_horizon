// SPDX-License-Identifier: GPL-3.0-only
"use strict";
const assert=require("node:assert/strict");
const {decode}=require("./studio_mesh.js");
const {view,pick}=require("./scene.js");

function glb(change=()=>{}) {
  const points=[0,1,0,0,0, 2,1,0,1,0, 0,1,-2,0,1];
  const primitive={attributes:{POSITION:0,TEXCOORD_0:1},material:0};
  const doc={
    asset:{version:"2.0",generator:"Japan Horizon building kit v1"},
    scene:0,scenes:[{nodes:[0]}],nodes:[{mesh:0}],meshes:[{primitives:[primitive]}],
    buffers:[{byteLength:60}],bufferViews:[{buffer:0,byteOffset:0,byteLength:60,byteStride:20}],
    accessors:[{bufferView:0,componentType:5126,count:3,type:"VEC3"},
      {bufferView:0,componentType:5126,count:3,type:"VEC2",byteOffset:12}],
    materials:[{name:"tile",pbrMetallicRoughness:{baseColorFactor:[.21404114,0,1,1]}}]
  };
  change(doc,points);
  const text=Buffer.from(JSON.stringify(doc)), size=(text.length+3)&~3;
  const bytes=Buffer.alloc(28+size+60,32);
  bytes.write("glTF");
  bytes.writeUInt32LE(2,4);
  bytes.writeUInt32LE(bytes.length,8);
  bytes.writeUInt32LE(size,12);
  bytes.write("JSON",16);
  text.copy(bytes,20);
  bytes.writeUInt32LE(60,20+size);
  bytes.write("BIN\0",24+size);
  points.forEach((v,i)=>bytes.writeFloatLE(v,28+size+4*i));
  return bytes.buffer;
}

const record={anchor_m:[10,-4,30],yaw_deg:90};
const [g]=decode(glb(),record,25,81);
assert.equal(g.material,"tile");
assert.equal(g.studio,true);
assert.equal(g.layer,"architecture");
assert.deepEqual([...g.uv],[0,0,1,0,0,1]);
assert.deepEqual([...g.vertices].filter((_,i)=>i%7<3),[10,-4,6, 10,-6,6, 12,-4,6]);
assert.ok(Math.abs(g.vertices[3]/g.vertices[5]-.5)<1e-6);
assert.equal(g.vertices[4],0);
const cam=view({x:10.5,y:-4.5,yaw:0,pitch:Math.PI/2,scale:10,stretch:1},80,80);
const [hit]=pick([g],cam,{base:25},[40,40]);
assert.equal(hit.id,81);
assert.equal(hit.z,31);
const [rescaled]=decode(glb(),record,25,81,[.5,2]);
assert.deepEqual([...rescaled.vertices].filter((_,i)=>i%7<3),[10,-4,6, 10,-8,6, 11,-4,6]);
assert.throws(()=>decode(glb(),record,25,81,[0,1]));
assert.deepEqual(pick(decode(glb(),record,25,-2),cam,{base:25},[40,40]),[]);
assert.throws(()=>decode(glb(),record,25,-1));
const [solid]=decode(glb(doc=>{doc.materials[0].name="SOLID";}),{...record,yaw_deg:0},30,0);
assert.equal(solid.material,"SOLID");
assert.deepEqual([...solid.vertices].filter((_,i)=>i%7<3),[10,-4,1, 12,-4,1, 10,-2,1]);

for (const change of [
  d=>{d.buffers[0].uri="bad";}, d=>{d.materials[0].name="../tile";},
  d=>{d.nodes[0].translation=[1,2,3];}, d=>{d.meshes[0].primitives[0].indices=2;},
  d=>{d.accessors[1].count=12;}, d=>{d.accessors[0].count=1e10;}, d=>{d.bufferViews[0].byteStride=12;},
  (_,p)=>{p[0]=NaN;}, (_,p)=>{p[4]=Infinity;}
]) assert.throws(()=>decode(glb(change),record,0,0));
assert.throws(()=>decode(glb().slice(0,-1),record,0,0));
assert.throws(()=>decode(glb(),record,NaN,0));
console.log("Studio mesh placement, UVs, tint, picking and validation passed.");
