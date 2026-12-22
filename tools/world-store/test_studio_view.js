// SPDX-License-Identifier: GPL-3.0-only
"use strict";
const assert=require("node:assert/strict");
const panel=require("./studio_view.js");
const rows=[1,2,0].map(i=>({feature:i,owner:String(i),record:{anchor_m:[i,0,0]}}));
const model={origin:[10,20,30],yaw:45,near:"n",mid:"m",far:"f"};
const studio={generated:{0:model,1:model,2:model},authored:{0:{...model,near:"edited"}},textures:{glass:"paint"}};
const world={base:8,xy:([x,y,z])=>[x-5,y-5,z],batch:{studio},environment:{buildings:rows}};
const fetched=[], scales=[];
let closed=0,fail;
global.fetch=async (url,opts)=>{
  assert.equal(url,"/api/studio");
  assert.equal(opts.headers["X-World-Viewer"],"1");
  const {digest}=JSON.parse(opts.body);
  fetched.push(digest);
  return {ok:fail!==digest,blob:async()=>digest,arrayBuffer:async()=>digest};
};
global.createImageBitmap=async()=>({close(){closed++;}});
global.StudioMesh={decode(glb,record,base,id,scale){
  scales.push(scale);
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

  const track={index:8,world_id:"track",kind:"railway"};
  const road={index:3,world_id:"street",kind:"street"};
  const run={feature:8};
  Object.assign(world,{features:[road,track],window:"here",transport:{rebuilt:[run]}});
  const rail={...model,generator:"rail_v1",mid:"rail"};
  const span={...model,generator:"bridge_v1",mid:"bridge"};
  const street={...model,generator:"road_v1",mid:"street"};
  const scene={bounds:[[0,15,25],[20,25,35]],objects:{rail,span,street},
    child_sources:{rail:"track",span:"track",street:"street"},
    sources:["track","street"],coverage:{here:{rail:[0],road:[3]},next:{road:[9]}}};
  studio.scenes={crossing:scene};
  studio.authoredScenes={crossing:{...scene,objects:{rail,span:{...span,mid:"new"},street}}};
  const [place]=panel.places(world);
  assert.deepEqual(place.anchor,[5,15,30]);
  assert.equal(place.title,"Rail and street");
  assert.equal(place.edited,true);
  const auto=await panel.load(world,place,"mid",false,undefined,true);
  assert.equal(auto.changes,0);
  assert.deepEqual([...auto.coverage.rail],[[run,"crossing"]]);
  assert.deepEqual([...auto.coverage.road],[[3,"crossing"]]);
  assert.deepEqual([...auto.scenes],["crossing"]);
  assert.deepEqual(auto.groups.filter(g=>g.scene).map(g=>[g.layer,g.id]),
    [["rebuilt",8],["rebuilt",8],["carriage",3]]);
  assert.equal(auto.ids.size,3);
  assert.deepEqual(fetched.slice(-7),["rail","bridge","street","paint","m","m","m"]);
  auto.close();
  const edit=await panel.load(world,rows[2],"mid",true,undefined,true);
  assert.equal(edit.changes,2);
  assert.deepEqual(fetched.slice(-7),["m","paint","rail","new","street","m","m"]);
  edit.close();
  world.features=[road];
  world.environment.buildings=[];
  const next=await panel.load(world,place,"mid",false,undefined,false);
  assert.deepEqual(next.groups.map(g=>g.id),[-2,-2,3]);
  next.close();
  fail="m";
  world.environment.buildings=rows;
  await assert.rejects(panel.load(world,place,"mid",false,undefined,true));
  assert.equal(closed,5);
  fail=null;
  world.features=[road,track];
  world.metersPerDegree=[90000,110950];
  scene.meters_per_degree=[100000,110950];
  scene.child_sources={street:"street"};
  const combined=await panel.load(world,place,"mid",false,undefined,false);
  assert.deepEqual(combined.groups.map(g=>g.id),[-2,-2,3,0]);
  assert.deepEqual(combined.groups.map(g=>g.layer),["rebuilt","rebuilt","carriage",undefined]);
  assert.deepEqual(scales.slice(-4),[[.9,1],[.9,1],[.9,1],undefined]);
  combined.close();
  world.reconstruction={runs:[{feature:8,path:[[0,10],[20,10]]}],
    checks:[{crossing:0,order:"ordered",upper:"a",a:{z_m:14,status:"restored"}}]};
  world.crossings=[{kind:"elevated",a:8,b:3,lon:15,lat:10,evidence:{road_z_m:6}}];
  assert.deepEqual(panel.places(world)[0].passages,
    [{point:[10,5,10],angle:0,top:14,bottom:6,status:"restored"}]);
  world.reconstruction.checks[0].a.status="estimated";
  assert.deepEqual(panel.places(world)[0].passages,[]);
  studio.scenes.duplicate=scene;
  await assert.rejects(panel.load(world,place,"mid",false,undefined,true),/duplicate Studio coverage/);
  console.log("Whole scene groups, automatic and edited meshes, local coverage and failure cleanup passed.");
})().catch(error=>{console.error(error);process.exitCode=1;});
