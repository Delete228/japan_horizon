// SPDX-License-Identifier: GPL-3.0-only
"use strict";
// Drive the building browser with a synthetic tile and no network or file downloads.
const assert=require("node:assert/strict");
const vm=require("node:vm");
const script=require("node:fs").readFileSync(require("node:path").join(__dirname,"world_panel.js"),"utf8");

class Node {
  constructor(tag,text,cls) {Object.assign(this,{tag,text,cls,children:[],style:{}});}
  replaceChildren() {this.children=[];}
  append(child) {if (child instanceof Node) this.children.push(child);}
  setAttribute(key,value) {this[key]=value;}
  click() {this.onclick?.();}
  all() {return [this,...this.children.flatMap(c=>c.all())];}
  querySelector(selector) {return this.all().find(n=>n.tag===selector || "."+n.cls===selector);}
}
function add(parent,tag,text,cls) {
  const child=new Node(tag,text,cls);
  parent.append(child);
  return child;
}
const site=feature=>({feature,owner:"source"+feature,issues:[],evidence:{},
  record:{id:"b"+feature,style:"tile_office",use:"office",tags:[],build:{id:"office"},anchor_m:[feature,0,0],
    parts:[{height_m:14.5,floors:4,roof:"flat",occupancy:[]}]},
  traits:{context:{ground_use:"office",top_use:"office"},values:{},references:[]}});
const world={environment:{schema:"jh.environment.v1",objects:[],buildings:[site(0),site(1),site(2)],
  stats:{buildings:3,styles:{tile_office:3},issues:{},objects:{},states:{},rejected:{}}},
  batch:{proposals:{
    source1:[{code:"floors",value:5,id:"t1",revision:"r1",source:"OpenCode",facts:{outline:5}},
      {code:"height_m",value:15,id:"t2",source:"Local rule"}],
    source2:[{code:"style",value:"shop_stack",id:"t3",source:"Codex"},
      {code:"use",value:"retail",id:"t4",source:"MCP"}]}}};
const original=JSON.stringify(world);
const panel=new Node("section"), nodes={worldPanel:panel,surroundings:{}};
let inspected,download;
const context=vm.createContext({
  world,add,el:id=>nodes[id],fmt:String,meters:n=>n.toFixed(2)+" m",
  action(parent,text,fn,cls){const b=add(parent,"button",text,cls);b.onclick=fn;return b;},
  pair(parent,key,value){add(parent,"div",key+" "+value);},
  Scenery:{ring:r=>[r.anchor_m]},canvas:{clientWidth:400,clientHeight:600},camera:{},
  inspect:hits=>{inspected=hits[0].id;},active:new Set(["building"]),page:"surroundings",spatial:false,
  layerControls(){},paint(){},toggleLayer(){},setTimeout(){},
  Blob:class{constructor([json]){download=JSON.parse(json);}},
  document:{createElement:tag=>new Node(tag)},URL:{createObjectURL(){}}
});
const ui=vm.runInContext(script+"\nWorldPanel",context);
const find=(parent,text)=>parent.all().find(n=>n.text===text);
const describe=index=>{const box=new Node("section");ui.describe(box,{index});return box;};
ui.reset();
const menu=panel.querySelector("select");
menu.value=find(menu,"Review proposals · 2").value;
menu.onchange();
assert.equal(context.camera.x,1);
find(panel,"Inspect building").click();
assert.equal(inspected,1);
const first=describe(inspected);
for (const text of ["Unapplied · Current → proposed","Stories 4 → 5","Height 14.50 m → 15.00 m",
  "OpenCode · Task t1","Revision r1","Outline 5","Local rule · Task t2"]) assert.ok(find(first,text),text);
find(first,"Studio JSON").click();
assert.deepEqual(download,world.environment.buildings[1].record);
find(panel,"→").click();
find(panel,"Inspect building").click();
assert.equal(inspected,2);
const second=describe(inspected);
assert.ok(find(second,"Style Tile office → Shop stack"));
assert.ok(find(second,"Use Office → Retail"));
assert.equal(find(describe(0),"Unapplied · Current → proposed"),undefined);
assert.equal(JSON.stringify(world),original);
// Count buildings once even with multiple edits. Keep accepted changes accessible
// after the last proposal has been processed.
const [base,one,two]=world.environment.buildings;
base.review={};
one.review={floors:{value:5,task:"t1"},height_m:{value:15,task:"t2"}};
two.review={use:{value:"retail",task:"t4"}};
Object.assign(one.record.parts[0],{floors:5,height_m:15});
two.record.use="retail";
ui.reset();
assert.ok(find(panel,"Review proposals · 2"));
assert.ok(find(panel,"All reviewed · 2"));
world.batch.previous={source1:{floors:4}};
world.batch.proposals={};
ui.reset();
assert.equal(find(panel,"Review proposals · 2"),undefined);
const accepted=panel.querySelector("select");
accepted.value=find(accepted,"Changed buildings · 1").value;
accepted.onchange();
assert.equal(context.camera.x,1);
accepted.value=find(accepted,"All reviewed · 2").value;
accepted.onchange();
assert.equal(context.camera.x,1);
find(panel,"Inspect building").click();
assert.equal(inspected,1);
const applied=describe(inspected);
assert.ok(find(applied,"Accepted decisions"));
assert.ok(find(applied,"Floors 4 → 5 · t1"));
assert.ok(find(applied,"Height Confirmed · 15.00 m · t2"));
assert.equal(find(applied,"Unapplied · Current → proposed"),undefined);
find(panel,"→").click();
assert.equal(context.camera.x,2);
assert.equal(panel.querySelector("select").value,accepted.value);
const style=panel.querySelector("select");
style.value=find(style,"Tile office · 3").value;
style.onchange();
assert.equal(context.camera.x,0);
delete world.batch;
ui.reset();
assert.equal(find(panel,"Review proposals · 2"),undefined);
assert.equal(find(describe(1),"OpenCode · Task t1"),undefined);
console.log("Accepted and proposed building filters, focus, inspection and unchanged Studio export passed.");

// A structure can be the only editable member of a window. Preserve the source view,
// and replace only the covered proxy after all of the requested assets have loaded.
(async()=>{
  const StudioView=require("./studio_view.js");
  const source={proxy:true,layer:"rebuilt"}, unclaimed={layer:"rebuilt"};
  const bridge={generator:"bridge_v1",origin:[10,12,6],near:"automatic",mid:"mid",far:"far"};
  const scene={bounds:[[5,8,5],[15,16,7]],sources:["line"],child_sources:{bridge:"line"},
    objects:{bridge},coverage:{tile:{rail:[0]}},checks:["Check the north pier"]};
  const edited={...scene,objects:{bridge:{...bridge,near:"edited"}},checks:[]};
  world.environment.buildings=[];
  Object.assign(world,{xy:p=>p,base:4,window:"tile",features:[{index:0,world_id:"line",kind:"railway"}],
    transport:{rebuilt:[{}]},batch:{run:"demo",studio:{generated:{},authored:{},scenes:{main:scene},
      authoredScenes:{main:edited},kit_revision:3}}});
  const messages=[];
  Object.assign(context,{StudioView,AbortController,renderer:null,meshes:[],
    mode:on=>{context.spatial=on;},tab:id=>{context.page=id;},visible:()=>true,
    Scenery:{mesh:()=>[]},rgb(){},triangulate(){},radians:d=>d*Math.PI/180,show(){},message:text=>messages.push(text),
    RailView:{enabled:()=>true},camera:{stretch:1}});
  nodes.returnArea={};
  global.StudioMesh={decode:mesh=>[{mesh,studio:true,vertices:new Float32Array(21)}]};
  global.fetch=async(_,opts)=>{
    const {digest}=JSON.parse(opts.body);
    return {ok:digest!=="far",arrayBuffer:()=>digest};
  };
  const draw=()=>{
    if (!context.meshes.length) context.meshes.push(source,unclaimed);
    ui.extend();
    return Array.from(ui.groups(),g=>g.mesh || (g.proxy?"proxy":"unclaimed"));
  };
  ui.reset();
  assert.ok(find(panel,"Explore structures · 1"));
  await ui.openScene("main");
  assert.deepEqual(draw(),["unclaimed","edited"]);
  assert.equal(find(panel,"Potential overlaps · 1"),undefined);
  const camera={...context.camera};
  assert.ok(Object.values(camera).every(Number.isFinite));
  find(panel,"Source layers").click();
  assert.deepEqual(draw(),["proxy","unclaimed"]);
  find(panel,"Generated").click();
  await find(panel,"Automatic").onclick();
  assert.deepEqual(draw(),["unclaimed","automatic"]);
  assert.ok(find(panel,"Potential overlaps · 1"));
  assert.ok(find(panel,"Check the north pier"));
  assert.deepEqual(context.camera,camera);
  find(panel,"Isolate structure").click();
  assert.deepEqual(draw(),["automatic"]);
  await find(panel,"Mid").onclick();
  assert.deepEqual(draw(),["mid"]);
  await find(panel,"Far").onclick();
  assert.equal(messages.length,1);
  assert.deepEqual(draw(),["mid"]);
  nodes.returnArea.onclick();
  assert.deepEqual(draw(),["unclaimed","mid"]);
  find(panel,"Proxies").click();
  assert.equal(world.studioCoverage,undefined);
  console.log("Scene focus, isolated details, proxy removal, source comparison and failed reload passed.");
})().catch(error=>{console.error(error);process.exitCode=1;});
