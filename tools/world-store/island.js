// SPDX-License-Identifier: GPL-3.0-only
"use strict";

const IslandFlight = (() => {
  const rad=Math.PI/180, my=110950, mx=lat=>111320*Math.cos(lat*rad);
  const bounds=[130.7,33.35,142.2,41.65];
  const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
  const presets={
    fuji:[138.763,35.283,4930,339,-18,1,4.4],
    honshu:[136.45,37.5,1040000,0,-90,8,8],
    bay:[139.777,35.605,1770,354,-46,3,4],
    kanda:[139.770965,35.697132,310,0,-90,2,2.8],
    hachioji:[139.404,35.628,760,354,-36,2,3.6],
    biwa:[136.1,35.24,76000,0,-90,3,6.4]
  };
  const models=["No tile","DEM10B","DEM5C","DEM5B","DEM5A","DEM1A"];
  const meters=d=>d>=1000 ? (d/1000).toFixed(1)+" km" : Number(d.toFixed(d<10 ? 2 : 0))+" m";
  const label=s=>s.replaceAll("_"," ").replace(/^./,c=>c.toUpperCase());
  const speed=v=>2*4**Number(v);
  const east=(c,d)=>d/mx(c.lat);
  function move(c,forward,right,up) {
    const a=c.yaw*rad;
    c.lon=clamp(c.lon+east(c,forward*Math.sin(a)+right*Math.cos(a)),bounds[0],bounds[2]);
    c.lat=clamp(c.lat+(forward*Math.cos(a)-right*Math.sin(a))/my,bounds[1],bounds[3]);
    c.alt=clamp(c.alt+up,12,1400000);
  }

  // Snap to a common lattice. A replacement uses one mesh and one source snapshot,
  // and the old mesh stays on screen while the next request is pending.
  function page(c,clearance,limit) {
    const down=Math.max(0,-Math.sin(c.pitch*rad));
    const desired=clamp(clearance*(12-8*down),120,1600000);
    const span=2**(Math.round(Math.log2(desired)*2)/2);
    if (span>=1048576) return {bbox:bounds,zoom:limit,size:257};
    const lead=.26*Math.cos(c.pitch*rad)*span;
    const step=span/8, unit=mx(Math.round(c.lat));
    const x=Math.round(((c.lon-136)*unit+lead*Math.sin(c.yaw*rad))/step)*step;
    const y=Math.round(((c.lat-37)*my+lead*Math.cos(c.yaw*rad))/step)*step;
    const bbox=[136+(x-span/2)/unit,37+(y-span/2)/my,136+(x+span/2)/unit,37+(y+span/2)/my];
    return {bbox:bbox.map((v,i)=>Number(clamp(v,i%2 ? 20 : 122,i%2 ? 46 : 154).toFixed(9))),
            zoom:limit,size:257};
  }

  function region(a,b) {
    return [Math.min(a.lon,b.lon),Math.min(a.lat,b.lat),Math.max(a.lon,b.lon),Math.max(a.lat,b.lat)];
  }
  function polygon([w,s,e,n]) {
    return {type:"Polygon",coordinates:[[[w,s],[e,s],[e,n],[w,n],[w,s]]]};
  }

  function init() {
    const $=id=>document.getElementById(id);
    const canvas=$("terrain"), render=IslandRender.create(canvas);
    const opts={mode:"relief",water:true,edits:true,exaggeration:1,selection:null};
    const keys=new Set();
    let c, grid, info, current="", busy=false, requested, failed="", dirty=true, last=0;
    let pointer=null, drag=null, selecting=false, messageUntil=0, epoch=0;
    const tell=(text,ms=4000)=>{
      $("status").textContent=text;
      messageUntil=performance.now()+ms;
    };
    const api=async body=>{
      const response=await fetch("/api/island",{method:"POST",
        headers:{"Content-Type":"application/json","X-World-Viewer":"1"},body:JSON.stringify(body)});
      const data=await response.json();
      if (!response.ok) throw Error(data.error||"Cannot load terrain.");
      return data;
    };
    async function metadata() {
      info=await api({action:"info"});
      $("revision").textContent=info.revision.slice(0,12)+" · "+info.tiles+" DEM tiles · "+info.edits+
        " local edits · "+(info.project||"No local project")+" · "+(info.online?"Downloads enabled":"Offline");
      $("fetch").disabled=!info.online;
      $("fetch").title=info.online?"Download the selected area":"Offline mode";
      $("edits").title=info.edits+" saved terrain adjustments";
    }
    function jump(values) {
      const [lon,lat,alt,yaw,pitch,stretch,rate]=values;
      c={lon,lat,alt,yaw,pitch};
      opts.exaggeration=stretch;
      $("stretch").value=stretch;
      $("scale").textContent=stretch+"×";
      $("speed").value=rate;
      $("rate").textContent=meters(speed(rate))+"/s";
      epoch++;
      current=failed="";
      grid=null;
      pointer=null;
      dirty=true;
      keys.clear();
      choose(false,true);
      tell("Loading terrain…",60000);
    }
    function floor() {
      if (!grid) return 0;
      const x=Math.round((c.lon-grid.west)/(grid.east-grid.west)*(grid.cols-1));
      const y=Math.round((grid.north-c.lat)/(grid.north-grid.south)*(grid.rows-1));
      if (x<0 || x>=grid.cols || y<0 || y>=grid.rows) return 0;
      const i=x+y*grid.cols;
      const h=opts.water && grid.levels[i]!=null ? grid.levels[i] :
        (grid.heights[i]??0)+(opts.edits ? grid.deltas[i] : 0);
      return h*opts.exaggeration;
    }
    async function stream() {
      if (busy || !requested || !info || requested.key===current || requested.key===failed) return;
      const {body,key}=requested, token=epoch;
      busy=true;
      try {
        const next=await api({action:"grid",...body});
        if (token!==epoch) return;
        grid=next;
        render.setGrid(grid);
        current=key;
        failed="";
        dirty=true;
        if ($("status").textContent==="Loading terrain…") tell("");
      } catch(error) {
        if (token===epoch) {
          failed=key;
          tell(error.message+" Click to retry.",60000);
        }
      } finally {
        busy=false;
      }
    }
    $("status").onclick=()=>{
      failed="";
      tell("");
      if (!info) metadata().catch(error=>tell(error.message,Infinity));
    };
    function inspect() {
      const hit=render.pick(...(pointer||[canvas.clientWidth/2,canvas.clientHeight/2]));
      const step=(grid.north-grid.south)*my/(grid.rows-1);
      const stepX=(grid.east-grid.west)*mx((grid.north+grid.south)/2)/(grid.cols-1);
      $("where").textContent=pointer?"POINTER":"CENTER";
      $("spacing").textContent="Preview grid "+(Math.abs(stepX-step)>.04*step?meters(stepX)+" × ":"")+meters(step)+" · "+grid.revision.slice(0,8);
      $("coord").textContent=$("class").textContent=$("change").textContent=$("source").textContent="";
      if (!hit) { $("elevation").textContent="Outside grid"; return; }
      const i=hit.index, h=grid.heights[i], z=grid.zooms[i], delta=grid.deltas[i], water=grid.water[i];
      const x=grid.west+i%grid.cols*(grid.east-grid.west)/(grid.cols-1);
      const y=grid.north-Math.floor(i/grid.cols)*(grid.north-grid.south)/(grid.rows-1);
      $("coord").textContent=y.toFixed(5)+"° N  "+x.toFixed(5)+"° E";
      const adjusted=h==null?null:h+(opts.edits?delta:0);
      const wet=opts.water && water && grid.levels[i]!=null;
      const display=wet?grid.levels[i]:adjusted;
      $("elevation").textContent=display==null ? (z?"DEM void":"No tile") : display.toFixed(2)+" m";
      const coverage=grid.coverSource[i], basis=grid.basis[i];
      const bank=grid.banks[i];
      $("class").textContent=water && opts.water ? label(water)+" · "+(basis==="sea"?"Sea level":basis?label(basis):"Level unknown")+
        (bank==null?"":" · Bank "+meters(Math.abs(bank))) :
        label(grid.cover[i])+(coverage==="glcnmo2"?" · GLCNMO v2":coverage?" · Local":" cover");
      $("source").textContent=(wet?(h==null?(z?"DEM void":"No tile"):"Ground "+h.toFixed(2)+" m")+" · ":"")+
        (z?models[grid.models[i]]+" · z"+z+" · "+meters(40075016.686*Math.cos(y*rad)/(256*2**z))+"/px":
          wet?"Water mask":"No elevation coverage");
      if (grid.editSource[i]) $("change").textContent="Base "+h.toFixed(2)+" m · "+
        (delta>=0?"+":"")+delta.toFixed(2)+" m"+(opts.edits?"":" (off)");
    }
    let lastProbe=0;
    function frame(t) {
      const dt=clamp((t-last)*.001,0,.1);
      last=t;
      if (keys.size) {
        const amount=speed($("speed").value)*dt*(keys.has("ShiftLeft")||keys.has("ShiftRight")?5:1);
        const dir=(a,b)=>Number(keys.has("Key"+a))-Number(keys.has("Key"+b));
        move(c,amount*dir("W","S"),amount*dir("D","A"),amount*dir("E","Q"));
        free();
      }
      if (dirty || !grid) {
        const base=floor();
        c.alt=Math.max(c.alt,base+12);
        const body=page(c,c.alt-base,Number($("zoom").value));
        requested={body,key:JSON.stringify(body)};
        if (grid) {
          render.draw(c,opts);
          $("altitude").textContent=meters(c.alt)+" altitude";
          $("north").querySelector("svg").style.transform="rotate("+(-c.yaw)+"deg)";
          inspect();
          lastProbe=t;
        }
        dirty=false;
      } else if (pointer && t-lastProbe>100) {
        inspect();
        lastProbe=t;
      }
      stream();
      if (t>messageUntil) {
        const text=busy ? "Updating terrain…" : "";
        if ($("status").textContent!==text) $("status").textContent=text;
      }
      requestAnimationFrame(frame);
    }

    function free() {
      $("place").value="custom";
      dirty=true;
    }
    function choose(active,clear=false) {
      selecting=active;
      if (clear) opts.selection=null;
      $("select").setAttribute("aria-pressed",String(active));
      canvas.classList.toggle("select",active);
      $("area").hidden=!active&&!opts.selection;
      $("chosen").hidden=!opts.selection;
      if (!opts.selection) $("size").textContent="Drag across the terrain";
      dirty=true;
    }
    canvas.onpointerdown=e=>{
      if (e.button!==0 || !grid) return;
      const anchor=render.pick(e.clientX,e.clientY);
      if (selecting && !anchor) return;
      drag={x:e.clientX,y:e.clientY,yaw:c.yaw,pitch:c.pitch,anchor};
      canvas.setPointerCapture(e.pointerId);
    };
    canvas.onpointermove=e=>{
      pointer=[e.clientX,e.clientY];
      if (!drag) return;
      if (!selecting) {
        c.yaw=drag.yaw+(e.clientX-drag.x)*.25;
        c.pitch=clamp(drag.pitch-(e.clientY-drag.y)*.18,-90,70);
        free();
        return;
      }
      const hit=render.pick(...pointer);
      if (!hit) return;
      const box=region(drag.anchor,hit);
      const w=(box[2]-box[0])*mx(hit.lat),h=(box[3]-box[1])*my;
      if (w<1 || h<1) return;
      opts.selection=box;
      $("size").textContent=meters(w)+" × "+meters(h);
      dirty=true;
    };
    canvas.onlostpointercapture=()=>{
      if (drag && selecting && opts.selection) choose(false);
      drag=null;
    };
    canvas.onpointerleave=()=>{pointer=null;dirty=true;};
    canvas.onwheel=e=>{
      e.preventDefault();
      const hit=grid && render.pick(e.clientX,e.clientY);
      const fraction=1-Math.exp(clamp(e.deltaY*.0018,-.5,.5));
      if (hit) {
        c.lon+=(hit.lon-c.lon)*fraction;
        c.lat+=(hit.lat-c.lat)*fraction;
      }
      move(c,0,0,((hit?.height??0)*opts.exaggeration-c.alt)*fraction);
      free();
    };
    canvas.ondblclick=e=>{
      if (!grid || selecting || opts.selection) return;
      const hit=render.pick(e.clientX,e.clientY);
      if (hit) {
        const clearance=clamp((c.alt-floor())/4,45,60000);
        free();
        jump([clamp(hit.lon,bounds[0],bounds[2]),clamp(hit.lat,bounds[1],bounds[3]),
          (hit.height??0)*opts.exaggeration+clearance,0,-90,opts.exaggeration,
          clamp(Math.log(clearance/5)/Math.log(4),0,8)]);
      }
    };
    window.onkeydown=e=>{
      if (document.querySelector("dialog[open]") || e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.code==="Escape") choose(false,true);
      if (e.code==="KeyN") $("north").click();
      if (/^(Key[WASDQE]|ShiftLeft|ShiftRight)$/.test(e.code)) {
        e.preventDefault();
        keys.add(e.code);
      }
    };
    window.onkeyup=e=>keys.delete(e.code);
    window.onblur=()=>keys.clear();
    window.onresize=()=>{dirty=true;};
    canvas.addEventListener("webglcontextrestored",()=>{dirty=true;});
    $("place").onchange=()=>jump(presets[$("place").value]);
    $("north").onclick=()=>{c.yaw=0;free();};
    $("up").onclick=()=>{move(c,0,0,(c.alt-floor())*.5);free();};
    $("down").onclick=()=>{move(c,0,0,-(c.alt-floor())/3);free();};
    $("locate").onclick=()=>{
      keys.clear();
      $("lat").value=c.lat.toFixed(6);
      $("lon").value=c.lon.toFixed(6);
      $("alt").value=Math.round(c.alt);
      $("jump").showModal();
    };
    $("coords").onsubmit=e=>{
      e.preventDefault();
      $("jump").close();
      free();
      jump([+$("lon").value,+$("lat").value,+$("alt").value,0,-90,1,+$("speed").value]);
    };
    $("cancel").onclick=()=>$("jump").close();
    $("help").onclick=$("credits").onclick=()=>{keys.clear();$("guide").showModal();};
    $("select").onclick=()=>choose(!selecting,true);
    $("clear").onclick=()=>choose(false,true);
    $("save").onclick=()=>{
      const link=document.createElement("a");
      link.href=URL.createObjectURL(new Blob([JSON.stringify(polygon(opts.selection))],{type:"application/geo+json"}));
      link.download="honshu-area.geojson";
      link.click();
      setTimeout(()=>URL.revokeObjectURL(link.href),1000);
    };
    $("fetch").onclick=async()=>{
      if (busy) {tell("Wait for the preview to finish loading.");return;}
      const zoom=Number($("detail").value);
      busy=$("fetch").disabled=true;
      tell("Checking GSI detail…",120000);
      try {
        const result=await api({action:"detail",zoom,bbox:opts.selection});
        await metadata();
        $("zoom").value="17";
        current=failed="";
        dirty=true;
        tell(result.available+" available · "+result.missing+" missing");
      } catch(error) { tell(error.message,8000); }
      finally {busy=false;$("fetch").disabled=!info.online;}
    };
    $("speed").oninput=()=>$("rate").textContent=meters(speed($("speed").value))+"/s";
    $("stretch").oninput=()=>{
      const ground=floor();
      opts.exaggeration=Number($("stretch").value);
      c.alt+=floor()-ground;
      $("scale").textContent=opts.exaggeration+"×";
      dirty=true;
    };
    $("zoom").onchange=()=>{dirty=true;};
    for (const key of ["water","edits"]) $(key).onchange=()=>{opts[key]=$(key).checked;dirty=true;};
    for (const button of document.querySelectorAll("[data-mode]")) button.onclick=()=>{
      opts.mode=button.dataset.mode;
      for (const el of document.querySelectorAll("[data-mode]")) el.setAttribute("aria-pressed",String(el===button));
      const legend=$("legend");
      legend.hidden=opts.mode==="relief";
      legend.replaceChildren();
      const title=document.createElement("small");
      title.textContent=button.textContent.toUpperCase();
      legend.append(title);
      const colors=opts.mode==="land"?Object.entries(IslandRender.coverColors):
        IslandRender.modelColors.map((color,i)=>[i===1?"DEM10B · darker at low zoom":i?models[i]:"Missing height",color]);
      for (const [key,color] of [...colors,["Water",IslandRender.waterColor]]) {
        const row=document.createElement("div"), dot=document.createElement("i");
        dot.style.background=color;
        row.append(dot,label(key));
        legend.append(row);
      }
      dirty=true;
    };
    if (innerWidth<800 || innerHeight<620) $("settings").open=false;
    jump(presets.fuji);
    metadata().catch(error=>tell(error.message,Infinity));
    requestAnimationFrame(frame);
  }
  return {init,page,move,region,polygon,presets};
})();

if (typeof module!=="undefined") module.exports=IslandFlight;
if (typeof window!=="undefined") {
  try { IslandFlight.init(); }
  catch (error) { document.getElementById("status").textContent=error.message; }
}
