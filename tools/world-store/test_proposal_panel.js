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
delete world.batch;
ui.reset();
assert.equal(find(panel,"Review proposals · 2"),undefined);
assert.equal(find(describe(1),"OpenCode · Task t1"),undefined);
console.log("Proposal filtering, focus, inspection and unchanged Studio export passed.");
