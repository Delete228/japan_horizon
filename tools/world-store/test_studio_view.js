// SPDX-License-Identifier: GPL-3.0-only
"use strict";
const assert=require("node:assert/strict");
const panel=require("./studio_view.js");
const rows=[1,2,0].map(i=>({feature:i,owner:String(i),record:{anchor_m:[i,0,0]}}));
const model={origin:[10,20,30],yaw:45,near:"n",mid:"m",far:"f"};
const studio={generated:{0:model,1:model,2:model},authored:{0:{...model,near:"edited"}},textures:{glass:"paint"}};
const world={base:8,xy:([x,y,z])=>[x-5,y-5,z],batch:{studio},environment:{buildings:rows}};
const fetched=[];
let closed=0,fail;
global.fetch=async (url,opts)=>{
  assert.equal(url,"/api/studio");
  assert.equal(opts.headers["X-World-Viewer"],"1");
  const {digest}=JSON.parse(opts.body);
  fetched.push(digest);
  return {ok:fail!==digest,blob:async()=>digest,arrayBuffer:async()=>digest};
};
global.createImageBitmap=async()=>({close(){closed++;}});
global.StudioMesh={decode(glb,record,base,id){
  assert.deepEqual(record,{anchor_m:[5,15,30],yaw_deg:45});
  assert.equal(base,8);
  return [{vertices:new Float32Array(21),material:"glass",id}];
}};
(async()=>{
  const block=await panel.load(world,rows[2],"near",true,undefined,true);
  assert.equal(block.changes,1);
  assert.deepEqual([...block.ids],[0,1,2]);
  assert.deepEqual(fetched,["edited","paint","n","n"]);
  block.close();
  assert.equal(closed,1);
  const solo=await panel.load(world,rows[2],"mid",false,undefined,false);
  assert.equal(solo.groups.length,1);
  assert.equal(fetched.at(-1),"m");
  fail="n";
  await assert.rejects(panel.load(world,rows[2],"near",true,undefined,true));
  assert.equal(closed,2);
  console.log("Studio owner transforms, block ordering, texture lifetime and software fallback passed.");
})().catch(error=>{console.error(error);process.exitCode=1;});
