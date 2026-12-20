// SPDX-License-Identifier: GPL-3.0-only
import { createViewer } from "./viewer.js";
import { editList, folders, revise, selected } from "./project.js";

const $=id=>document.getElementById(id);
const offline=JSON.parse($("review-data")?.textContent??"null");
const labels={area:"Whole area",building:"Selected building",station_corner:"Shop & viaduct",s_underpass:"Rail underpass",s_station:"Station approach",
  s_footbridge:"Pedestrian bridge",s_crossing:"Level crossing",s_interchange:"Interchange",
  s_tunnel:"Tunnel",s_landscape:"Fields & canal"};
const show=(parent,tag,text)=>{
  const el=document.createElement(tag);
  el.textContent=text;
  parent.append(el);
  return el;
};
function press(key,value) {
  for (const btn of document.querySelectorAll("[data-"+key+"]"))
    btn.setAttribute("aria-pressed",btn.dataset[key]===value);
}

const view=createViewer($("scene"),state=>{
  press("camera",state.camera);
  press("m",String(state.meters));
  $("play").textContent=state.speed?"Stop":"Drive by";
});
let catalog,source,initial,base=false,lod="near",version=0,name;
let drafts={},dirty=false;
function download(blob,file) {
  const a=document.createElement("a");
  a.href=URL.createObjectURL(blob);
  a.download=file;
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}
function status(text,err="") {
  $("status").textContent=text;
  $("error").hidden=!err;
  $("error").textContent=err;
}
function controls() {
  $("save").disabled=!source?.project["project.json"] || dirty || base;
  $("build").disabled=!source || dirty;
  $("editor").hidden=!source?.project["project.json"] || base;
  $("compare").hidden=!offline && !source?.project["project.json"];
  press("mode",base?"base":"edit");
  press("lod",lod);
}
async function request(data,operation,options={}) {
  if (offline) {
    const pair=offline.studies[data.key];
    const packed=pair[(options.base?"base":"edit")+"-"+options.lod];
    const bytes=Uint8Array.from(atob(packed),ch=>ch.charCodeAt(0));
    const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
    return new Response(stream).json();
  }
  const r=await fetch("/api/district",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({...data,operation,base,lod,...options})});
  if (!r.ok) throw Error((await r.json()).error);
  return operation==="preview"?r.json():r.blob();
}
function report(data) {
  const members=$("members"),ports=$("ports");
  members.replaceChildren(); ports.replaceChildren();
  const edits=new Set([...data.edited,...Object.values(data.changes).flatMap(v=>[...v.changed,...v.added])]);
  for (const key of data.objects) {
    const row=show(members,"span",key);
    if (edits.has(key)) {
      row.classList.add("edited");
      show(row,"small","edited");
    }
  }
  for (const d of Object.values(data.changes)) for (const key of d.removed)
    show(members,"s",key+" removed");
  $("joinCount").textContent=data.ports.length+" ports · "+data.movements+" movements";
  for (const p of data.ports) show(ports,"div",p.id+" · "+p.level+" · "+p.at_m.join(", ")+" m");
  for (const p of data.entrances) show(ports,"div","Entrance · "+p.join(", ")+" m");
  $("log").textContent=data.diagnostics.map(d=>d.path+"  "+d.reason).join("\n") || "All checks passed.";
  $("stats").textContent=data.grid+"  ·  "+data.triangles.toLocaleString("en-US")+" triangles";
}
function draft(path,value) {
  ++version;
  drafts[path]=value;
  dirty=true;
  if (path===$("files").value) $("code").value=value;
  controls();
  status("Unapplied edits");
}
function editor() {
  drafts={}; dirty=false;
  const paths=$("files"),params=$("parameters");
  paths.replaceChildren(); params.replaceChildren();
  if (!source.project["project.json"]) return;
  const project=JSON.parse(source.project["project.json"]);
  for (const {path} of editList(project)) {
    paths.add(new Option(path.split("/").slice(-2).join("/"),path));
    const doc=JSON.parse(source.project[path]);
    const replacement=doc.replacement;
    if (!replacement) continue;
    function field(label,type,value,write) {
      const input=show(show(params,"label",label),"input","");
      input.type=type;
      if (type==="number") input.step=.1;
      input.value=value;
      input.oninput=()=>{
        const item=JSON.parse(drafts[path]??source.project[path]);
        write(item.replacement,input.value);
        draft(path,JSON.stringify(item,null,2)+"\n");
      };
    }
    if (replacement.schema==="jh.building.v1") {
      field("Variation · "+doc.id,"text",replacement.generation_key??"0",(r,v)=>r.generation_key=v);
    } else {
      replacement.objects.forEach((obj,i)=>{
        obj.build.params.piers?.forEach((pier,j)=>{
          field(obj.id+" · pier "+(j+1)+" station (m)","number",pier[0],
            (r,v)=>r.objects[i].build.params.piers[j][0]=Number(v));
        });
      });
    }
  }
  paths.onchange=()=>{ $("code").value=drafts[paths.value]??source.project[paths.value]; };
  paths.onchange();
  $("code").oninput=()=>{
    draft(paths.value,$("code").value);
    for(const input of params.querySelectorAll("input")) input.disabled=true;
  };
}
async function render(data=source,options={}) {
  const token=++version;
  status("Checking assembly");
  const before=base,oldLod=lod;
  const nextBase=options.base??base, nextLod=options.lod??lod;
  try {
    const camera=options.reset && data.project["camera.json"]?JSON.parse(data.project["camera.json"]):null;
    const result=await request(data,"preview",{base:nextBase,lod:nextLod});
    if (token!==version) return false;
    base=nextBase; lod=nextLod;
    const replace=source!==data;
    source=data;
    view.load(result,catalog.materials,!!options.reset);
    if (options.reset) view.setApproach(result.approach??0);
    if (options.reset) {
      initial=data;
      view.setCamera("orbit");
      if (camera) view.restore(camera);
    }
    if (replace || options.reset) editor();
    report(result); controls();
    status(dirty?"Unapplied edits":"Ready");
    return true;
  } catch (err) {
    if (token===version) {
      base=before; lod=oldLod;
      controls();
      status("Last valid view retained",err.message);
    }
    return false;
  }
}
async function load(key) {
  const value=offline?{key,project:{}}:await (await fetch("/api/sample/"+key)).json();
  if (await render(value,{reset:true,base:false,lod:"near"})) name=key;
  $("library").value=name;
}
$("library").onchange=e=>load(e.target.value);
$("reset").onclick=()=>render(initial,{reset:true,base:false});
$("apply").onclick=async()=>{
  const token=++version;
  try {
    const next=await revise(source,{...drafts});
    if (token===version) await render(next,{base:false});
  }
  catch(err) { status("Cannot apply edits",err.message); }
};
for (const b of document.querySelectorAll("[data-mode]")) b.onclick=()=>render(source,{base:b.dataset.mode==="base"});
for (const b of document.querySelectorAll("[data-lod]")) b.onclick=()=>render(source,{lod:b.dataset.lod});
for (const b of document.querySelectorAll("[data-camera]")) b.onclick=()=>view.setCamera(b.dataset.camera);
for (const b of document.querySelectorAll("[data-m]")) b.onclick=()=>view.approach(Number(b.dataset.m),0);
$("play").onclick=()=>$("play").textContent==="Stop"?view.stop():view.approach(230,Number($("speed").value));
$("snap").onclick=()=>view.snapshot(blob=>download(blob,name+"-"+(base?"base":"review")+"-"+lod+".png"));
async function save(operation) {
  try {
    const zip=await request(source,operation,{camera:view.view()});
    download(zip,name+"-"+operation+".zip");
    status("Saved "+operation);
  } catch(err) { status("Export blocked",err.message); }
}
$("save").onclick=()=>save("project");
$("build").onclick=()=>save("build");
$("open").onclick=()=>$("dialog").showModal();
$("cancel").onclick=()=>$("dialog").close();
$("accept").onclick=async()=>{
  try {
    const file=$("single").files[0];
    const data=file?{export:{"scene.json":await file.text()},project:{}}:
      await selected(folders($("folder").files),folders($("baseFolder").files));
    if (await render(data,{reset:true,base:false,lod:"near"})) {
      name="imported";
      const picker=$("library");
      picker.querySelector('[value="imported"]')?.remove();
      picker.add(new Option("Imported review",name,false,true));
      picker.querySelector('[value="imported"]').disabled=true;
      $("dialog").close();
      $("single").value="";
    } else $("importError").textContent=$("error").textContent;
  } catch(err) { $("importError").textContent=err.message; }
};
async function start() {
  if (offline) {
    for (const id of ["open","save","build"]) $(id).hidden=true;
    catalog={scenes:Object.keys(offline.studies),materials:offline.materials};
  } else catalog=await (await fetch("/api/catalog")).json();
  for(const k of catalog.scenes) $("library").add(new Option(labels[k]??k,k));
  await load(catalog.scenes[0]);
}
start().catch(err=>status("Cannot open review",err.message));
