// SPDX-License-Identifier: GPL-3.0-only
"use strict";
const WorldPanel=(()=>{
  const labels={architecture:"Buildings",landscape:"Land & water",planting:"Trees & shrubs",
    streetscape:"Walks & markings",props:"Street furniture"};
  const swatches={architecture:"#c49e76",landscape:"#86b59c",planting:"#428460",streetscape:"#918f86",props:"#40618c"};
  const enabled=new Set(Object.keys(labels));
  let draft=false, available=false, sites, items, built=false, candidate=0, filter="";
  let isolated=null;
  let studio=null, pendingStudio=null;
  function clearStudio(update) {
    pendingStudio?.abort();pendingStudio=null;
    if (studio) {
      if (update) {
        restore();
        if (renderer) renderer.dispose(meshes);
        meshes=[];built=false;
        delete world.studioIds;
      }
      studio.close();studio=null;
    }
  }
  async function loadStudio(row,lod="near",authored=true,move=true) {
    pendingStudio?.abort();
    const task=pendingStudio=new AbortController(), source=world;
    draft=true;enabled.add("architecture");toggleLayer("building",true);layerControls();
    mode(true);tab("surroundings");
    restore();
    if (move) focus(row);
    render(row);
    try {
      const block=await StudioView.load(source,row,lod,authored,task.signal,!!renderer);
      if (task.signal.aborted || source!==world) {block.close();return;}
      pendingStudio=null;
      clearStudio(true);
      studio=block;
      if (built && renderer) renderer.dispose(meshes);
      meshes=[];built=false;
      world.studioIds=block.ids;
      render(row);paint();
    } catch (error) {
      if (task.signal.aborted || source!==world) return;
      pendingStudio=null;
      message("Building Studio · "+error.message);render(row);
    }
  }
  function openSite(id) {
    const row=[...sites.values()].find(item=>item.owner===id && item.record);
    if (!row) {message("No matching complete building in this tile.");return;}
    if (world.batch?.studio?.generated[id]) loadStudio(row);
    else {mode(true);change(true);render(row);focus(row);}
  }
  function studioControls(panel) {
    const index=world.batch?.studio;
    if (!index) return;
    const rows=[...sites.values()].filter(r=>r.record && index.generated[r.owner]);
    if (!rows.length) return;
    const featured=rows.find(r=>r.owner===index.focus);
    const edited=rows.find(r=>index.authored[r.owner]);
    const center=studio?.center || edited || featured || rows.reduce((a,b)=>
      Math.hypot(...a.record.anchor_m.slice(0,2))<=Math.hypot(...b.record.anchor_m.slice(0,2)) ? a:b);
    add(panel,"h3","Building Studio · kit "+index.kit_revision);
    const bar=add(panel,"div",null,"actions");
    action(bar,"Studio block",()=>loadStudio(center,studio?.lod,studio?.authored)).disabled=!!pendingStudio;
    if (studio || pendingStudio) action(bar,"Proxies",()=>{clearStudio(true);render();paint();});
    if (pendingStudio) add(panel,"p","Loading local models…");
    else if (studio) {
      const level=add(panel,"div",null,"switch");
      for (const lod of ["near","mid","far"])
        action(level,name(lod),()=>loadStudio(center,lod,studio.authored,false))
          .setAttribute("aria-pressed",String(studio.lod===lod));
      if (edited) {
        const version=add(panel,"div",null,"switch");
        for (const [label,on] of [["Automatic",false],["Authored",true]])
          action(version,label,()=>loadStudio(center,studio.lod,on,false))
            .setAttribute("aria-pressed",String(studio.authored===on));
      }
      add(panel,"p",fmt(studio.ids.size)+" models · "+fmt(studio.triangles)+" triangles"+
        (edited?" · "+studio.changes+" authored":"")+(renderer?"":" · software colors only"));
      action(panel,"Isolate Studio model",()=>{change(true);mode(true);focus(center,true);});
    } else {
      add(panel,"p",fmt(rows.length)+" models available. Load nearby buildings in 3D. Other sites keep their simple shapes.");
    }
    if (edited) action(panel,"View authored site",()=>loadStudio(edited));
    if (featured && featured!==center) action(panel,"View featured site",()=>loadStudio(featured));
  }
  const activeDraft=()=>available && draft && !["check","network"].includes(page);
  const name=s=>s.replaceAll("_"," ").replace(/^./,c=>c.toUpperCase());
  const proposals=row=>world.batch?.proposals?.[row.owner] || [];
  const stats=(panel,values)=>{
    for (const [key,value] of Object.entries(values).sort((a,b)=>b[1]-a[1])) pair(panel,name(key),fmt(value));
  };
  function details(parent,title) {
    const box=add(parent,"details");
    add(box,"summary",title);
    return box;
  }
  function save(filename,value) {
    const url=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:"application/json"}));
    const a=document.createElement("a");
    a.download=filename+".json";a.href=url;a.click();
    setTimeout(()=>URL.revokeObjectURL(url),2000);
  }
  function restore() {
    if (!isolated) return;
    if (renderer) renderer.dispose(isolated);
    isolated=null;
    show("returnArea",false);
    paint();
  }
  function isolate(row) {
    restore();
    isolated=studio?.ids.has(row.feature) ? studio.groups.filter(g=>g.vertices[6]===row.feature) :
      Scenery.mesh({base:world.base, environment:{buildings:[row],objects:[]}},rgb,triangulate);
    show("returnArea",true);
    el("returnArea").onclick=()=>focus(row);
  }
  function groups() {
    return isolated || meshes.filter(g=>visible(g.layer));
  }
  function reset() {
    restore();clearStudio(false);
    sites=new Map();items=new Map();candidate=0;filter="";built=false;draft=false;
    const env=world.environment;
    available=env?.schema==="jh.environment.v1";
    el("surroundings").disabled=!available;
    if (!available) return;
    for (const row of env.buildings) sites.set(row.feature,row);
    for (const o of env.objects) {
      if (!items.has(o.feature)) items.set(o.feature,[]);
      items.get(o.feature).push(o);
    }
    render();
  }
  function change(on) {
    restore();
    draft=on;
    render();
    paint();
  }
  function visibility(key) {
    if (key==="laneGuide") return active.has("carriage") && !(activeDraft() && enabled.has("streetscape"));
    if (key in labels) return activeDraft() && enabled.has(key) &&
      (key!=="architecture" || active.has("building"));
    if (!activeDraft()) return null;
    if (["heights","street","candidate","furniture","building","tree","field","vegetation","water"].includes(key))
      return false;
    return null;
  }
  function extend() {
    if (activeDraft() && !built) {
      meshes.push(...Scenery.mesh(world,rgb,triangulate));
      if (studio) meshes.push(...studio.groups);
      built=true;
    }
  }
  function plan(ctx,key) {
    if (!visible(key)) return;
    ctx.save();
    ctx.globalAlpha=aerial?.37:1;
    if (key==="architecture") {
      for (const row of sites.values()) {
        if (!row.record) continue;
        const id=row.feature, r=row.record, path=linePath(Scenery.ring(r),true);
        for (const hole of Scenery.holes(r)) path.addPath(linePath(hole,true));
        targets.push({id,path,fill:true,whole:true});
        ctx.fillStyle=chosen.includes(id)?"#55b7a3":row.traits.values["facade.wall_color"];
        ctx.fill(path);
        ctx.lineWidth=chosen.includes(id)?2:.7;
        ctx.strokeStyle=chosen.includes(id)?"#07594f":"#897f77";
        ctx.stroke(path);
        if (row.approach && (chosen.includes(id) || cam.scale>5)) {
          const {entrance_m:a,road_m:b}=row.approach;
          if (chosen.includes(id)) {
            ctx.strokeStyle="#147e66";ctx.setLineDash([4,3]);ctx.stroke(linePath([a,b]));ctx.setLineDash([]);
          }
          const [x,y]=cam.project(a);
          circle(ctx,x,y,2.6,"#08493d","white",1);
        }
      }
    } else for (const o of world.environment.objects) {
      if (Scenery.layerOf(o)!==key || (o.kind==="lot" && o.params.kind==="unknown")) continue;
      const id=o.feature, fill=o.shape!=="line", path=linePath(o.points_m,o.shape==="polygon");
      if (o.shape==="point") {
        const [x,y]=cam.project(o.points_m[0]);
        path.arc(x,y,Math.max(1.8,cam.scale*(o.params.crown_m || o.params.width_m || .6)*.5),0,2*Math.PI);
      }
      const width=Math.max(.65,cam.scale*(o.params.width_m || .15));
      targets.push({id,path,fill,width});
      ctx.fillStyle=ctx.strokeStyle=chosen.includes(id)?"#088871":Scenery.ink(o);
      ctx.lineWidth=width;
      if (o.kind==="crosswalk") ctx.setLineDash([cam.scale*.44,cam.scale*.4]);
      ctx.lineCap="butt";
      if (fill) ctx.fill(path);else ctx.stroke(path);
      ctx.setLineDash([]);
    }
    ctx.restore();
  }
  function focus(row,solo=false) {
    restore();
    const r=row.record, a=row.approach;
    const points=r?Scenery.ring(r):world.features[row.feature].lines[0];
    if (!points?.length) return;
    const extent=i=>points.map(p=>p[i]);
    const center=i=>(Math.max(...extent(i))+Math.min(...extent(i)))*.5;
    camera.x=center(0);camera.y=center(1);
    const height=r?.parts[0].height_m || 6;
    const width=Math.max(...points.map(p=>Math.hypot(p[0]-camera.x,p[1]-camera.y)))*2;
    camera.scale=Math.min(canvas.clientWidth,canvas.clientHeight)/(solo ? Math.max(10,width*1.24,height*1.48) : Math.max(42,width*2,height*2.3));
    if (spatial) {
      if (a) {
        const p=points[a.edge], q=points[(a.edge+1)%points.length];
        camera.yaw=Math.atan2(q[1]-p[1],q[0]-p[0])-.22;
      }
      camera.pitch=radians(solo?18:34);
      const shift=((r?.anchor_m[2]??world.base)-world.base+height*.4)*camera.stretch/Math.tan(camera.pitch);
      camera.x-=Math.sin(camera.yaw)*shift;camera.y+=Math.cos(camera.yaw)*shift;
    }
    if (spatial && solo) isolate(row);
    paint();
  }
  function render(selected=null) {
    const panel=el("worldPanel"), env=world.environment, s=env.stats;
    panel.replaceChildren();
    const bar=add(panel,"div",null,"switch");
    for (const [label,on] of [["Source layers",false],["Generated",true]]) {
      action(bar,label,()=>change(on)).setAttribute("aria-pressed",String(on===draft));
    }
    add(panel,"p",draft?"Procedural preview · click a building for its input, evidence and facade settings.":
      "Source geometry and reconstructed transport. Switch views to compare the same location.");
    studioControls(panel);
    const counts={architecture:s.buildings};
    for (const o of env.objects) {
      const key=Scenery.layerOf(o);
      counts[key]=(counts[key]||0)+1;
    }
    if (draft) for (const [key,title] of Object.entries(labels)) {
      const row=add(panel,"label",null,"row");
      const box=add(row,"input");
      box.type="checkbox";box.checked=!!counts[key] && visibility(key);box.disabled=!counts[key];
      if (key==="architecture") box.id="worldBuildings";
      box.onchange=()=>{
        restore();
        if (key!=="architecture") {
          if (box.checked) enabled.add(key);else enabled.delete(key);
        }
        if (key==="architecture") {toggleLayer("building",box.checked);layerControls();}
        paint();
      };
      add(row,"i").style.background=swatches[key];row.append(title);
      add(row,"span",fmt(counts[key]||0));
    }
    if (sites.size) {
      add(panel,"h3","Explore buildings");
      const select=add(panel,"select");
      select.setAttribute("aria-label","Building style, review or issue");
      add(select,"option","All styles · "+s.buildings).value="";
      const all=[...sites.values()];
      const accepted=all.filter(row=>row.review && Object.keys(row.review).length);
      const suggested=all.filter(row=>proposals(row).length);
      const changed=accepted.filter(row=>world.batch?.previous?.[row.owner]);
      if (changed.length) add(select,"option","Changed buildings · "+changed.length).value="@changed";
      if (accepted.length) add(select,"option","All reviewed · "+accepted.length).value="@accepted";
      if (suggested.length) add(select,"option","Review proposals · "+suggested.length).value="@proposals";
      for (const [k,n] of Object.entries(s.styles).sort()) add(select,"option",name(k)+" · "+n).value=k;
      if (s.unresolved) add(select,"option","Unresolved · "+s.unresolved).value="?";
      for (const [k,n] of Object.entries(s.issues).sort()) add(select,"option",name(k)+" · "+n).value="!"+k;
      select.value=filter;
      const rows=filter==="@changed" ? changed : filter==="@accepted" ? accepted : filter==="@proposals" ? suggested : all.filter(row=>{
        if (filter==="?") return !row.record;
        if (filter.startsWith("!")) return row.issues.includes(filter.slice(1));
        return row.record && (!filter || row.record.style===filter);
      });
      const score=row=>row.record ? (row.approach ? 0 : 1000)+Math.hypot(...row.record.anchor_m.slice(0,2)) : 0;
      rows.sort((a,b)=>score(a)-score(b));
      if (selected) candidate=Math.max(0,rows.indexOf(selected));
      const visit=i=>{
        candidate=(i+rows.length)%rows.length;
        const row=rows[candidate];
        if (!row) return;
        draft=!!row.record;
        if (!draft) {toggleLayer("building",true);toggleLayer("outline",true);layerControls();}
        if (draft) {enabled.add("architecture");toggleLayer("building",true);layerControls();}
        render();focus(row);
      };
      select.onchange=()=>{
        filter=select.value;candidate=0;render();
        panel.querySelector(".visit")?.click();
      };
      const current=rows[candidate];
      if (current) {
        const line=add(panel,"div",null,"actions");
        action(line,"←",()=>visit(candidate-1)).ariaLabel="Previous building";
        action(line,(candidate+1)+" / "+rows.length+" · Focus",()=>visit(candidate),"visit");
        action(line,"→",()=>visit(candidate+1)).ariaLabel="Next building";
        action(panel,"Inspect building",()=>{focus(current);inspect([{id:current.feature}]);},"inspectSite");
      }
    }
    pair(panel,"Base styles",Object.keys(s.styles).length+" / 24");
    pair(panel,"Settings per building",s.traits);
    pair(panel,"Reference profiles applied",s.profiles);
    pair(panel,"Unresolved footprints",s.unresolved);
    stats(details(panel,"Land and street objects"),s.objects);
    stats(details(panel,"Object evidence"),s.states);
    stats(details(panel,"Building checks"),s.issues);
    stats(details(panel,"Omitted details"),s.rejected);
    action(panel,"Save area JSON",()=>save(world.window,{...env,terrain:world.terrain,sources:world.sources}),"inspectSite");
    add(panel,"p",world.batch?.studio ? "Offline design preview. Road clearances and game performance still need verification." :
      "Local draft only. Shapes and colors approximate the design. Final assets and fit require Building Studio.");
  }
  function compare(panel,row) {
    const edits=proposals(row);
    if (!edits.length) return;
    const r=row.record,part=r?.parts[0];
    const fields={floors:["Stories",part?.floors],height_m:["Height",part?.height_m],
      use:["Use",r?.use],style:["Style",r?.style]};
    add(panel,"h3","Review proposals · "+edits.length);
    add(panel,"p","Unapplied · Current → proposed","note");
    for (const {code,value,id,source,revision,facts} of edits) {
      const [label,current]=fields[code];
      const display=v=>v==null?"Unknown":code==="height_m"?meters(Number(v)):name(String(v));
      pair(panel,label,display(current)+" → "+display(value));
      const task=details(panel,source+" · Task "+id);
      for (const [key,v] of Object.entries(facts || {})) {
        const value=Array.isArray(v) ? v.map(name).join(", ") || "Unknown" :
          typeof v==="string" ? name(v) : v;
        pair(task,name(key),value);
      }
      if (revision) pair(task,"Revision",revision);
    }
  }
  function describe(panel,f) {
    const row=sites.get(f.index), list=items.get(f.index);
    if (list) {
      const box=details(panel,"Generated surroundings · "+list.length);
      const counts={};
      for (const item of list) counts[item.kind]=(counts[item.kind]||0)+1;
      stats(box,counts);
      for (const o of list.slice(0,8)) {
        const entry=details(box,name(o.kind)+" · "+o.state);
        for (const [k,v] of Object.entries(o.params)) pair(entry,name(k),v);
        if (o.issues?.length) add(entry,"p",o.issues.join(" · "));
      }
    }
    if (!row) return;
    const r=row.record;
    compare(panel,row);
    add(panel,"h3",r?"Building input":"Unresolved building");
    if (row.issues.length) add(panel,"p",row.issues.map(name).join(" · "),"note");
    if (!r) return;
    const t=row.traits,p=r.parts[0];
    pair(panel,"Site ID",r.id);
    if (row.repairs?.length) pair(panel,"Geometry checks",row.repairs.map(name).join(" · "));
    if (world.batch?.studio?.authored[r.id]) pair(panel,"Project",world.batch.studio.authored[r.id].project);
    pair(panel,"Style",name(r.style));
    pair(panel,"Use",name(r.use));
    pair(panel,"Ground / top",name(t.context.ground_use)+" / "+name(t.context.top_use));
    const floorSource=n=>p.occupancy.some(o=>o.from<=n && n<=o.to)?"POI level":"Use fallback";
    pair(panel,"Floor basis",floorSource(1)+" / "+floorSource(p.floors));
    pair(panel,"Stories / height",p.floors+" / "+meters(p.height_m));
    pair(panel,"Roof",name(p.roof));
    pair(panel,"Build",r.build.id);
    pair(panel,"Reference profile",t.profile || "Unassigned");
    if (t.references.length) pair(panel,"References",t.references.join(", "));
    if (row.approach) pair(panel,"Entry to street axis",meters(row.approach.distance_m));
    if (r.tags.length) pair(panel,"Tags",r.tags.map(name).join(", "));
    const actions=add(panel,"div",null,"actions");
    action(actions,"View facade",()=>{
      draft=true;enabled.add("architecture");toggleLayer("building",true);layerControls();
      mode(true);tab("surroundings");filter=r.style;render(row);focus(row,true);
    });
    if (world.batch?.run && typeof window!=="undefined" && window.location) {
      const link=new URL(window.location.href);
      link.search=new URLSearchParams({run:world.batch.run,window:world.window,site:r.id});
      link.hash="";
      const info=details(panel,"Share this local view or start a project");
      add(info,"a","Open this site in 3D").href=link.href;
      add(info,"p","Run from the map checkout with JH_WORLD_STORE and JH_STUDIO_ROOT set.");
      add(info,"code","python3.14 tools/world-store/authoring.py --run "+world.batch.run+
        ' init --project "$JH_WORLD_STORE/authoring/'+r.id+'" --id '+r.id+" --site "+r.id);
    }
    if (world.batch?.studio?.generated[r.id])
      action(actions,"Load Studio block",()=>loadStudio(row));
    action(actions,"Studio JSON",()=>save(r.id,r));
    const section=details(panel,"Appearance · "+Object.keys(t.values).length+" settings");
    add(section,"p","Generated unless labeled as a profile or site edit.");
    const folders=new Map();
    for (const key of Object.keys(t.values).sort()) {
      const [group,field]=key.split(".");
      if (!folders.has(group)) folders.set(group,details(section,name(group)));
      const origin=t.origins.authored.includes(key)?" · edit":t.origins.profile.includes(key)?" · profile":"";
      pair(folders.get(group),name(field)+origin,t.values[key]);
    }
    action(section,"Save settings JSON",()=>save(r.id+"_traits",t),"inspectSite");
    if (row.review) {
      const reviewed=details(panel,"Accepted decisions");
      const previous=world.batch?.previous?.[row.owner];
      for (const [key,edit] of Object.entries(row.review)) {
        const display=v=>key==="height_m"?meters(v):name(String(v));
        const prefix=previous?.[key]!=null ? display(previous[key])+" → " : "Confirmed · ";
        pair(reviewed,key==="height_m"?"Height":name(key),prefix+display(edit.value)+" · "+edit.task);
      }
    }
    const evidence=details(panel,"Field evidence");
    for (const [key,values] of Object.entries(row.evidence))
      for (const v of values) pair(evidence,key,v.state+" · "+v.confidence);
    add(evidence,"p","Direction base SHA-256 · "+row.base_sha256);
    action(evidence,"Save full evidence",()=>save(r.id+"_review",row),"inspectSite");
  }
  return {reset,change,visibility,extend,plan,describe,activeDraft,restore,groups,openSite};
})();
