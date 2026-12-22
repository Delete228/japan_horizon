// SPDX-License-Identifier: GPL-3.0-only
// Exercise the street inspector with a derived section and optional off-road evidence.
"use strict";
const assert=require("node:assert/strict");
const vm=require("node:vm");
const fs=require("node:fs");
const path=require("node:path");
const source=fs.readFileSync(path.join(__dirname,"network_panel.js"),"utf8");
const panel=[];
const context=vm.createContext({
  world:{},
  meters:v=>v+" m", fmt:String,
  add:(el,tag,text)=>el.push(text), pair:(el,name,text)=>el.push(name+" "+text)
});
const describe=vm.runInContext(source+"\nNetwork.describe",context);
const road={world_id:"test", kind:"street", network:{direction:"forward",access:"open",edge_ids:[],components:[]},
  design:{surface:"unknown",structure:"ground",lanes:2,lanes_source:"plateau",width_m:7,width_source:"plateau",
    profile:[[0,0,4,0,"supported"]],issues:["Unknown surface"],shared_section:true,
    section_repair:{lanes:1,width_m:4,width_source:"class-estimate",lanes_source:"class-estimate"}}};
const before=JSON.stringify(road);
describe(panel,road);
assert.ok(panel.includes("Previous width 4 m · class estimate"));
assert.ok(panel.some(s=>s.includes("neighboring tile")));
assert.ok(panel.some(s=>s.includes("short gaps")));
assert.ok(!panel.includes("Nearby photos"));
panel.length=0;
context.world.batch={road_observations:{
  test:[{code:"road_surface",value:"asphalt",photo_id:"near",distance_m:6,status:"proposed"},
        {code:"road_lanes",value:1,photo_id:"near",distance_m:6,status:"accepted"}],
  other:[{code:"road_surface",value:"gravel"}]
}};
describe(panel,road);
assert.ok(panel.includes("Surface asphalt · proposed"));
assert.ok(panel.includes("Lane count 1 · accepted"));
assert.ok(panel.includes("Photo near 6 m away"));
assert.ok(panel.some(s=>s.includes("Distance alone")));
assert.ok(!panel.some(s=>s.includes("gravel")));
assert.equal(JSON.stringify(road),before);
console.log("The street inspector distinguishes section and elevation estimates from nearby photos.");
