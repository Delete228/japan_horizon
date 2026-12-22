// SPDX-License-Identifier: GPL-3.0-only
"use strict";
// Exercise the viewer entry point without a browser or network access.
const assert=require("node:assert/strict");
const vm=require("node:vm");
const read=file=>require("node:fs").readFileSync(require("node:path").join(__dirname,file),"utf8");

class Element {
  constructor() {this.replaceChildren();this.style={};this.dataset={};this.selectedIndex=0;}
  replaceChildren() {this.children=[];}
  append(child) {this.children.push(child);}
  setAttribute(k,v) {this[k]=v;}
  querySelector() {return new Element();}
  showModal() {this.open=true;}
  close() {this.open=false;this.onclose?.();}
  click() {if (!this.disabled) return this.onclick();}
}
const nodes=Object.fromEntries([...read("atlas.html").matchAll(/ id="([^"]+)"/g)].map(m=>[m[1],new Element()]));
const text=node=>[node.textContent,...node.children.map(text)].join(" ").trim();
// 500 m square near 60° N. Check that longitude scaling includes latitude.
const bbox=[1,60-250/110950,1+1000/111320,60+250/110950];
const center={repairs:{footprint_rectangle:28},window:"tile",x:0,y:0,status:"ready",buildings:320,railways:12,bbox,
  review:{remaining_auto:4,manual:4,leased:1,proposed:3,accepted:2}};
const run={run:"sample",studio:{total:100,completed:80,reused:12,published:false},reviewed_sites:2,changed_sites:1,side:3,status:"partial",tiles:[center,{x:-1,y:1,status:"pending",bbox},
  {x:1,y:-1,status:"failed",error:"Missing data",bbox}],stats:{seams:2,height_resolved:2,height_conflicts:3},
  queue:{automatic:{processed:3,total:8},active:{window:"tile",worker:"opencode",code:"use"},counts:{pending:8,accepted:2,leased:1,proposed:3},manual:4,total:14,budget:{reserved:{tokens:1400}}}};
let runs=[run,{run:"next",side:1,status:"planned",tiles:[center]},{run:"bad",status:"unreadable",tiles:[]}];
const requests=[];
const pilot="6477408379af0a9b980a";
const journal={available:true,online:true,studio:true,qwen:true,bake_available:true};
for (const [,id,value] of read("atlas.html").matchAll(/<input id="(gen\w+)"[^>]*value="([^"]+)"/g))
  nodes[id].value=value;
nodes.genSide.value="5";
nodes.genOnline.checked=nodes.genStudio.checked=true;
let timer;
const context=vm.createContext({
  document:{getElementById:id=>nodes[id],createElement:()=>new Element()},
  setTimeout(fn,ms){assert.equal(ms,5000);assert.equal(timer,undefined);timer=fn;return fn;},
  clearTimeout(fn){if (fn===timer) timer=undefined;},
  clearInterval,ResizeObserver:class{observe(){}},gpu(){},window:{},Network:{reset(){}},RailView:{reset(){}},
  prepare(data){return {...data,geo:()=>[139.77,35.698],transport:{edges:new Set()}};},
  WorldPanel:{reset(){},change(on){this.generated=on;}},
  fetch:async(url,options)=>{
    requests.push([url,options]);
    if (url==="/api/status") return new Promise(()=>{});
    if (url==="/api/batches") return {ok:true,json:async()=>({runs})};
    if (url==="/api/windows") return {ok:true,json:async()=>({windows:[{window:pilot,bbox}]})};
    if (url==="/api/generation") {
      if (options) {
        assert.equal(options.method,"POST");
        assert.equal(options.headers["X-World-Viewer"],"1");
        const body=JSON.parse(options.body);
        if (body.action==="start" && runs.some(r=>r.run===body.run))
          return {ok:false,json:async()=>({error:"Choose another name."})};
        if (body.action==="bake") journal.bake={...body,state:"running",message:"Preparing"};
        else journal.job={...body,state:body.action==="pause"?"paused":"running",phase:"collect",message:"Preparing"};
      }
      return {ok:true,json:async()=>({...journal})};
    }
    if (url!=="/api/batch") throw Error("Unexpected request");
    return {ok:true,json:async()=>({batch:{run:"sample",x:0,y:0},online:true,window:"tile",
      features:[],sources:{},warnings:[],crossings:[]})};
  }
});
for (const file of ["batch_panel.js","atlas.js"]) vm.runInContext(read(file),context);
vm.runInContext("toggleLayer=describe=layerControls=choose=fit=tab=()=>{}; spatial=true;",context);

(async()=>{
  assert.deepEqual(requests.map(r=>r[0]),["/api/status"]);
  await nodes.grid.click();
  const [nw,mid,se]=nodes.batchGrid.children;
  assert.equal(nodes.reviewProgress.value,3);
  assert.equal(nodes.reviewProgress.max,8);
  assert.equal(nodes.reviewActive.textContent,"OpenCode · Building use · Center");
  assert.equal(nw.textContent,"NW");
  assert.deepEqual([nw.disabled,mid.disabled,se.disabled],[true,false,true]);
  assert.deepEqual([mid.style.gridColumn,mid.style.gridRow],[2,2]);
  assert.equal(nodes.batchProgress.value,1);
  assert.equal(nodes.batchProgress.max,9);
  assert.match(text(nodes.batchErrors),/Missing data/);
  assert.match(text(nodes.batchEdges),/2 \/ 3/);
  assert.match(text(nodes.batchQueue),/Reserved/);
  assert.match(text(nodes.batchQueue),/1,400/);
  assert.match(text(nodes.batchHint),/3D/);
  assert.match(text(nodes.batchArea),/0.25 of 0.75 km²/);
  assert.match(text(nodes.batchQueue),/Automatic tasks left 4/);
  assert.match(text(nodes.batchQueue),/Source diagnostics 4/);
  assert.match(text(nodes.batchQueue),/Automatic checks run independently of source warnings/);
  assert.match(text(nodes.batchEdges),/Rectangular footprints 28/);
  assert.equal(nodes.studioProgress.value,80);
  assert.match(text(nodes.studioTotals),/80 of 100 in last checkpoint · 12 reused/);
  assert.match(text(nodes.batchQueue),/Accepted 2/);
  assert.match(text(nodes.batchQueue),/Buildings reviewed 2/);
  assert.match(text(nodes.batchQueue),/Buildings changed 1/);
  assert.match(text(nodes.batchQueue),/Deferred 0/);
  assert.match(text(nodes.batchQueue),/Active tasks \/ proposals 1 \/ 3/);
  assert.equal(typeof timer,"function");
  mid.onfocus();
  assert.match(text(nodes.batchInfo),/12 railways/);
  assert.match(text(nodes.batchInfo),/4 source diagnostics/);
  nw.click();
  mid.click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(nodes.batches.open,false);
  assert.equal(timer,undefined);
  assert.equal(context.WorldPanel.generated,true);
  assert.equal(vm.runInContext("spatial && !world.online",context),true);
  await nodes.reload.click();
  assert.deepEqual(requests.map(r=>r[0]),["/api/status","/api/batches","/api/generation","/api/batch","/api/batch"]);
  for (const [,opts] of requests.slice(3)) {
    assert.equal(opts.method,"POST");
    assert.equal(opts.headers["X-World-Viewer"],"1");
    assert.deepEqual(JSON.parse(opts.body),{run:"sample",window:"tile"});
  }
  await nodes.grid.click();
  assert.equal(nodes.batchGrid.children[1]["aria-current"],"true");
  const button=nodes.batchGrid.children[1],edge=nodes.batchEdges.children[0];
  button.onfocus();
  await timer();
  assert.equal(nodes.batchGrid.children[1],button);
  assert.equal(nodes.batchEdges.children[0],edge);
  assert.match(text(nodes.batchInfo),/4 automatic left/);
  center.review.remaining_auto=3;
  run.queue.counts.pending=7;
  Object.assign(run.studio,{published:true,completed:100,scenes:5,flagged:2});
  await timer();
  assert.match(text(nodes.studioTotals),/100 of 100 ready · 12 reused · 5 scenes · 2 flagged/);
  assert.equal(nodes.batchGrid.children[1],button);
  assert.match(text(nodes.batchInfo),/3 automatic left/);
  assert.match(text(nodes.batchQueue),/Automatic tasks left 3/);
  run.queue.efficiency={diagnostics:3,unique_calls:7,rule_hits:15,cache_hits:2,abstentions:1,reversals:0,cached_unknown:4,
    by_code:{street:1,access:3,road_lanes:2}};
  run.queue.active={window:"tile",worker:"qwen",code:"road_lanes"};
  await timer();
  assert.equal(nodes.reviewActive.textContent,"Qwen · Marked lanes · Center");
  assert.match(text(nodes.batchQueue),/Lower-priority diagnostics 3/);
  assert.match(text(nodes.batchQueue),/Unique tasks claimed 7/);
  assert.match(text(nodes.batchQueue),/Local rules \/ cache hits 15 \/ 2/);
  assert.match(text(nodes.batchQueue),/Abstentions \/ reversals 1 \/ 0/);
  assert.match(text(nodes.batchQueue),/Reused abstentions 4/);
  assert.match(text(nodes.batchQueue),/Pending tasks by category Access 3 Road lanes 2 Street 1/);
  run.queue.active=null;
  run.queue.counts.leased=0;
  run.queue.counts.deferred=2;
  run.queue.automatic.processed=5;
  center.review.deferred=2;
  await timer();
  assert.equal(nodes.reviewActive.textContent,"Waiting for a worker.");
  assert.match(text(nodes.batchQueue),/Deferred 2/);
  assert.match(text(nodes.batchInfo),/2 deferred/);
  run.queue.counts.pending=run.queue.manual;
  run.queue.automatic.processed=run.queue.automatic.total;
  await timer();
  assert.equal(nodes.reviewActive.textContent,"No automatic checks left.");
  assert.match(text(nodes.batchQueue),/Automatic tasks left 0/);
  assert.match(text(nodes.batchQueue),/Source diagnostics 4/);
  nodes.batchRun.selectedIndex=1;
  nodes.batchRun.onchange();
  assert.equal(nodes.batchProgress.max,1);
  assert.match(text(nodes.batchQueue),/No review queue/);
  await timer();
  assert.equal(nodes.batchRun.selectedIndex,1);
  nodes.batchRun.selectedIndex=2;
  nodes.batchRun.onchange();
  assert.equal(nodes.batchBody.hidden,true);
  assert.match(text(nodes.batchStatus),/Unable to read this grid/);
  runs=[];
  await nodes.batchRefresh.click();
  assert.equal(nodes.batchBody.hidden,true);
  assert.match(text(nodes.batchStatus),/No saved grids/);
  runs=[run,{...run,run:"first",status:"ready",parent:"sample"},
    {...run,run:"last",status:"ready",parent:"sample"},{...run,run:"busy",parent:"sample"}];
  await nodes.batchRefresh.click();
  assert.equal(nodes.batchRun.selectedIndex,0,"Respect the open map");
  vm.runInContext("world=null",context);
  nodes.batchRun.value="";
  runs.push({...run,run:"new",status:"ready"});
  await nodes.batchRefresh.click();
  assert.equal(nodes.batchRun.selectedIndex,2,"Prefer the last ready derived run");
  nodes.batchRun.value="first";
  runs.push({...run,run:"newer",status:"ready",parent:"sample"});
  await nodes.batchRefresh.click();
  assert.equal(nodes.batchRun.selectedIndex,1,"Keep the user's selection");
  nodes.batches.close();
  await nodes.generate.click();
  assert.equal(nodes.generation.open,true);
  await nodes.generation.ontoggle();
  assert.equal(nodes.genCenter.value,pilot);
  assert.equal(nodes.genStart.textContent,"Start with Qwen");
  assert.match(nodes.genConsent.textContent,/cached images/);
  assert.equal(nodes.genStart.disabled,false);
  const submit=()=>nodes.genForm.onsubmit({preventDefault(){}});
  const last=()=>JSON.parse(requests.filter(([url,opt])=>url==="/api/generation" && opt).at(-1)[1].body);
  nodes.genSide.value="3";
  nodes.genSide.onchange();
  assert.equal(nodes.genName.value,"akihabara_3x3");
  nodes.genSide.value="5";
  nodes.genSide.onchange();
  await submit();
  const id="akihabara_5x5";
  assert.deepEqual(last(),{action:"start",run:id,center:pilot,side:5,online:true,photos:100,qwen:1000,studio:true,jobs:4});
  assert.equal(nodes.generation.open,false);
  assert.equal(nodes.genStart.disabled,true);
  assert.match(nodes.batchStatus.textContent,/Waiting for akihabara/);
  runs.push({...run,run:id,side:5});
  await timer();
  assert.equal(nodes.batchRun.selectedIndex,runs.length-1);
  assert.equal(nodes.batchProgress.max,25);
  assert.equal(nodes.bake.disabled,true);
  assert.equal(nodes.genAction.textContent,"Pause");
  await nodes.genAction.click();
  assert.deepEqual(last(),{action:"pause",run:id});
  assert.equal(nodes.genAction.textContent,"Resume");
  await nodes.genAction.click();
  assert.deepEqual(last(),{action:"resume",run:id});
  journal.job.phase="studio";
  await timer();
  assert.equal(nodes.genAction.hidden,true);
  journal.job.state="completed";
  runs.at(-1).status="ready";
  await timer();
  assert.equal(nodes.bake.disabled,false);
  await nodes.bake.click();
  assert.deepEqual(last(),{action:"bake",run:id});
  assert.equal(nodes.bake.disabled,true);
  assert.match(nodes.bakeStatus.textContent,/Preparing/);
  await submit();
  assert.match(nodes.genError.textContent,/another name/);
  journal.online=journal.studio=false;
  await timer();
  assert.equal(nodes.genOnline.checked,false);
  assert.equal(nodes.genCalls.disabled,true);
  assert.equal(nodes.genPhotos.disabled,true);
  assert.equal(nodes.genWorkers.disabled,true);
  nodes.genName.value="local";
  await submit();
  assert.deepEqual(last(),{action:"start",run:"local",center:pilot,side:5,online:false,photos:0,qwen:0,studio:false,jobs:4});
  context.fetch=async()=>{throw Error("Offline");};
  await nodes.batchRefresh.click();
  assert.match(text(nodes.batchStatus),/Offline/);
  nodes.batches.close();
  assert.equal(timer,undefined);
  console.log("Grid selection, progress, generation, pause, resume, bake and offline retry passed.");
})().catch(err=>{console.error(err);process.exitCode=1;});
