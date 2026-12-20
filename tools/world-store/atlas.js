// SPDX-License-Identifier: GPL-3.0-only
"use strict";
const el = id => document.getElementById(id);
const show = (id,on) => { el(id).hidden = !on; };
const set = (id,text) => { el(id).textContent = text; };
const fmt = v => Math.round(v).toLocaleString("en-US");
const meters = z => z == null ? "Unknown" : z.toFixed(2)+" m";
const featureName = f => f.attrs["name:en"] || f.attrs.name || f.attrs.line ||
    (f.kind==="bridge" && f.attrs.function==="07" ? "Pedestrian bridge" : f.kind[0].toUpperCase()+f.kind.slice(1));
const categories = {
  elevated:"Rail over street", span:"Bridge over road", tracks:"Rail × rail",
  tunnel:"Rail tunnel × street", other:"Unclassified rail × street"
};
const layers = {
  building:"Buildings",road:"Road surfaces",street:"Street centerlines",water:"Water",bridge:"Bridge surfaces",
  elevated:"Elevated rail",railway:"Other rail",tunnel:"Tunnel",station:"Stations & crossings",
  furniture:"Street furniture",corridor:"Reference routes & stops",candidate:"Crossing markers"
};
const active = new Set(Object.keys(layers).filter(k=>!["furniture","corridor"].includes(k)));
let world, pilot, loading=false, spatial=false, selecting=false, pending, selected, group=[], cursor=0;
let inspected=[], hit=0, page="check", chosen=[], meshes=[];
const camera = {x:0,y:0,yaw:0,pitch:Math.PI/2,scale:1,stretch:1};
const canvas = el("overlay"), glCanvas = el("model");
const renderer = gpu(glCanvas);

function add(parent,tagName,text,cls) {
  const node = document.createElement(tagName);
  if (text != null) node.textContent=text;
  if (cls) node.className=cls;
  parent.append(node);
  return node;
}
function action(parent,title,fn,cls) {
  const button = add(parent,"button",title,cls);
  button.onclick=fn;
  return button;
}
function pair(parent,label,value) {
  const line=add(parent,"div",null,"pair");
  add(line,"span",label);
  add(line,"b",String(value));
}
function tab(id) {
  page=id;
  for (const [key,panel] of [["check","checks"],["layers","layerList"],["inspect","details"]]) {
    show(panel,key===id);
    el(key).setAttribute("aria-selected",String(key===id));
  }
  el("scroll").scrollTop=0;
  chosen = id==="inspect" ? inspected.slice(hit,hit+1).map(h=>h.id) :
    id==="check" && selected ? [selected.a,selected.b] : [];
  paint();
}
for (const key of ["check","layers","inspect"]) el(key).onclick=()=>tab(key);

function layerControls() {
  const panel=el("layerList");
  panel.replaceChildren();
  for (const [key,title] of Object.entries(layers)) {
    const count=key==="candidate" ? world.crossings.length : world.features.filter(f=>f.layer===key).length;
    const row=add(panel,"label",null,"row");
    const box=add(row,"input");
    box.type="checkbox";
    box.checked=active.has(key);
    box.disabled=!count;
    box.onchange=()=>{
      if (box.checked) active.add(key);
      else active.delete(key);
      el("blocks").checked=active.has("building");
      paint();
    };
    add(row,"i").style.background=colors[key];
    row.append(title);
    add(row,"span",fmt(count));
  }
  const n=world.features.filter(f=>f.kind==="road" && f.faces.deck).length;
  add(panel,"p",fmt(n)+" road objects have modeled elevations. Counts include objects touching the selection.");
  add(panel,"p","In 3D, turn off schematic rails to compare only mapped surfaces and laser samples.");
}

function inspect(hits) {
  inspected=hits;
  hit=0;
  describe();
  tab("inspect");
}
function describe() {
  const panel=el("details");
  panel.replaceChildren();
  if (!inspected.length) {
    add(panel,"p","Click an object on the map or in the 3D scene. Cycle through stacked objects here.");
    return;
  }
  const {id,z}=inspected[hit], f=world.features[id];
  const head=add(panel,"div",null,"head");
  add(head,"h2",featureName(f));
  if (inspected.length>1) action(head,"Next",()=>{
    hit=(hit+1)%inspected.length;
    describe();
    tab("inspect");
  });
  add(panel,"p", (hit+1)+" / "+inspected.length+" · "+layers[f.layer]);
  add(panel,"p",f.id);
  if (z!=null && (f.faces.deck || f.faces.underside)) pair(panel,"Selected face",meters(z));
  if (f.kind==="railway") add(panel,"p","OSM layer describes local order. Rail elevation is unknown.","note");
  for (const [key,value] of Object.entries(f.attrs)) pair(panel,key,value);
  for (const [key,faces] of Object.entries(f.faces)) pair(panel,key+" triangles",fmt(faces.length));
  add(panel,"p",world.sources[f.source].version);
}

function chart(parent, rows) {
  if (!rows.length) return;
  const graph=add(parent,"canvas",null,"profile");
  graph.width=572;
  graph.height=224;
  const ctx=graph.getContext("2d");
  ctx.scale(2,2);
  const values=rows.map(row=>row[1]);
  const lo=Math.min(...values)-1, hi=Math.max(...values)+1;
  const at=z=>96-(z-lo)*80/(hi-lo);
  ctx.lineWidth=1;
  ctx.strokeStyle="#c3d3cb";
  ctx.beginPath();
  ctx.moveTo(18,10);ctx.lineTo(18,102);ctx.stroke();
  const labels=rows.slice().sort((a,b)=>b[1]-a[1]);
  let last=-5;
  labels.forEach(([label,z,color],i)=>{
    const y=at(z), textY=clamp(Math.max(last+18,y),12,99-(labels.length-i-1)*18);
    last=textY;
    ctx.fillStyle=ctx.strokeStyle=color;
    ctx.fillRect(14,y-2,61,4);
    ctx.beginPath();ctx.moveTo(75,y);ctx.lineTo(92,textY);ctx.stroke();
    ctx.font="600 12px -apple-system,system-ui,sans-serif";
    ctx.textAlign="left";
    ctx.fillText(label,99,textY+4);
    ctx.textAlign="right";
    ctx.fillText(meters(z),272,textY+4);
  });
  graph.setAttribute("aria-label",rows.map(([k,z])=>k+" "+meters(z)).join(", "));
}
function section() {
  const p=selected, panel=el("section");
  panel.replaceChildren();
  show("step",!!p);
  if (!p) {
    add(panel,"p","No crossings of this type in the selection. Try a larger area.");
    return;
  }
  const a=world.features[p.a], b=world.features[p.b];
  set("number",(cursor+1)+" of "+group.length);
  const head=add(panel,"div",null,"head");
  add(head,"h2",featureName(a));
  action(head,"Focus",focusPoint,"plain");
  add(panel,"p","× "+featureName(b));
  const at=(role,id)=>{
    const matches=(p.levels[role] || []).filter(([,i])=>id==null || id===i);
    return matches.length===1 ? matches[0][0] : null;
  };
  const bridge=p.kind==="span";
  const road=at("road",bridge?p.b:null), deck=at("deck",bridge?p.a:null), bottom=at("underside",bridge?p.a:null);
  const rows=[];
  if (road!=null) rows.push(["Road surface",road,"#485e65"]);
  if (deck!=null) rows.push(["Deck",deck,"#a15a10"]);
  if (bottom!=null) rows.push(["Underside",bottom,"#926435"]);
  if (p.lidar) rows.push(["LiDAR band",p.lidar.z_m,"#087761"]);
  chart(panel,rows);
  if (p.trace?.length || p.profile?.length)
    action(panel,"Open section  ↗",openSection,"plain sectionLink");
  if (road==null && p.kind!=="tracks") pair(panel,"Road surface",p.levels.road?"Multiple faces":"Unknown");
  if (bridge) {
    pair(panel,"Local difference",bottom!=null && road!=null ? meters(bottom-road) : "Unknown");
    add(panel,"p","One modeled point. Check the full width, supports and traffic surface before using this gap.","note");
  } else {
    if (p.kind==="tracks") {
      pair(panel,"OSM layers",(a.attrs.layer??"?")+" / "+(b.attrs.layer??"?"));
      if (world.upper.has(a)!==world.upper.has(b) && a.layer==="elevated" && b.layer==="elevated")
        pair(panel,"Upper guide",featureName(world.upper.has(a)?a:b));
    }
    else pair(panel,"Rail layer",a.attrs.layer??"Unknown");
    if (b.attrs.maxheight && b.attrs.maxheight!=="default") pair(panel,"OSM maxheight",b.attrs.maxheight);
    if (p.lidar) pair(panel,"LiDAR band",p.lidar.count+" / "+p.lidar.total+" returns");
    pair(panel,"Rail elevation","Unknown");
    const note=p.lidar ? "Airborne returns can hit roofs or equipment. Clearance is unknown." :
      "Relative order only. No confirmed rail profile or clearance at this point.";
    add(panel,"p",note,"note");
  }
  add(panel,"p",p.lat.toFixed(6)+"° N  ·  "+p.lon.toFixed(6)+"° E","sub");
  const buttons=add(panel,"div",null,"actions");
  action(buttons,"Inspect pair",()=>inspect([{id:p.a},{id:p.b}]));
  action(buttons,"Fit area",fit);
}
function choose(p,center) {
  if (p && p.kind!==el("kind").value) el("kind").value=p.kind;
  group=world.crossings.filter(c=>c.kind===el("kind").value);
  selected=p || group[0];
  cursor=group.indexOf(selected);
  section();
  tab("check");
  if (center && selected) focusPoint();
}
el("kind").onchange=()=>choose(null,true);
for (const [id,direction] of [["previous",-1],["next",1]]) el(id).onclick=()=>{
  if (group.length) choose(group[(cursor+direction+group.length)%group.length],true);
};

function install(data) {
  if (renderer) renderer.dispose(meshes);
  meshes=[];
  world=prepare(data);
  const akiba=Math.abs(world.geo([0,0])[0]-139.771)<.006 && Math.abs(world.geo([0,0])[1]-35.6976)<.005;
  set("region",akiba?"TOKYO  /  JAPAN":"JAPAN");
  set("name",akiba?"Akihabara":"Selected area");
  set("summary",fmt(world.rx*2)+" × "+fmt(world.ry*2)+" m  ·  "+fmt(world.features.length)+" objects");
  set("mode",world.online?"Local + online":"Offline cache");
  el("records").replaceChildren();
  for (const text of new Set(Object.values(world.sources).map(s=>s.credit))) add(el("records"),"p",text);
  const warnings=el("warnings");
  warnings.hidden=!data.warnings.length;
  warnings.querySelector("summary").textContent="Source notices ("+data.warnings.length+")";
  warnings.querySelector("div").replaceChildren();
  for (const msg of data.warnings) add(warnings.querySelector("div"),"p",msg);
  inspected=[];
  describe();
  layerControls();
  el("kind").replaceChildren();
  for (const [key,title] of Object.entries(categories)) {
    const count=world.crossings.filter(p=>p.kind===key).length;
    if (count) add(el("kind"),"option",title+"  ·  "+count).value=key;
  }
  el("kind").hidden=!world.crossings.length;
  // Start with observed evidence near the center. Keep stable stepping order afterwards.
  const ranked=p=>Math.hypot(...p.xy.slice(0,2));
  const samples=world.crossings.filter(p=>p.lidar).sort((a,b)=>ranked(a)-ranked(b));
  choose(samples[0],false);
  fit();
}

async function request(url,options) {
  const response=await fetch(url,options);
  const data=await response.json();
  if (!response.ok) throw Error(data.error || "Unable to load this selection.");
  return data;
}
function message(text) {
  set("error",text);
  show("error",true);
  clearTimeout(message.timer);
  message.timer=setTimeout(()=>show("error",false),6500);
}
async function loadArea(bounds) {
  if (loading) return;
  loading=true;
  pending=bounds;
  show("loading",true);
  show("error",false);
  el("loading").querySelector("span").textContent="Loading selection";
  for (const id of ["select","locate","reload"]) el(id).disabled=true;
  const timer=setInterval(async()=>{
    try {
      const status=await request("/api/status");
      el("loading").querySelector("span").textContent=status.message;
    } catch { /* The main request reports any connection failure. */ }
  },800);
  try {
    const data=await request("/api/area",{method:"POST",headers:{"Content-Type":"application/json",
      "X-World-Viewer":"1"},body:JSON.stringify(bounds)});
    install(data);
  } catch (error) { message(error.message); }
  finally {
    clearInterval(timer);
    loading=false;
    show("loading",false);
    for (const id of ["select","locate","reload"]) el(id).disabled=false;
  }
}
el("reload").onclick=()=>loadArea(pending || pilot);
el("sourceList").onclick=el("credits").onclick=()=>el("sources").showModal();
el("locate").onclick=()=>{
  const [lon,lat]=world ? world.geo([camera.x,camera.y]) : [139.771,35.6976];
  el("lat").value=lat.toFixed(7);
  el("lon").value=lon.toFixed(7);
  el("go").returnValue="";
  el("go").showModal();
};
el("go").onclose=()=>{
  const how=el("go").returnValue;
  if (how==="pilot") loadArea(pilot);
  if (how!=="load") return;
  const y=+el("lat").value,x=+el("lon").value,r=+el("size").value/2;
  const dx=r/(111320*Math.cos(radians(y))),dy=r/110950;
  loadArea([x-dx,y-dy,x+dx,y+dy]);
};

// Navigation and drawing.
let frame, cam, drag, ratio, markers=[], targets=[];
const tiles=new Map();
function basemap(ctx) {
  const z=clamp(Math.round(Math.log2(cam.scale*40075017*Math.cos(radians(world.geo([0,0])[1]))/256)),5,18);
  const dim=2**z;
  function tile([lon,lat]) {
    return [(lon/360+0.5)*dim,(1-Math.asinh(Math.tan(radians(lat)))/Math.PI)*dim/2].map(Math.floor);
  }
  function pos(x,y) {
    return cam.project(world.xy([360*x/dim-180, Math.atan(Math.sinh(Math.PI*(1-2*y/dim)))*180/Math.PI]));
  }
  const [x0,y0]=tile(world.geo(cam.ground(0,0))), [x1,y1]=tile(world.geo(cam.ground(cam.width,cam.height)));
  if ((x1-x0+1)*(y1-y0+1)>100) return;
  ctx.globalAlpha=selecting ? .78 : .20;
  for (let x=x0;x<=x1;x++) for (let y=y0;y<=y1;y++) {
    const key=[z,x,y].join("/");
    if (!tiles.has(key)) {
      const img=new Image();
      img.onload=paint;
      img.src="https://cyberjapandata.gsi.go.jp/xyz/pale/"+key+".png";
      if (tiles.size>150) tiles.delete(tiles.keys().next().value);
      tiles.set(key,img);
    }
    const img=tiles.get(key);
    if (!img.naturalWidth) continue;
    const [a,b]=pos(x,y),[c,d]=pos(x+1,y+1);
    ctx.drawImage(img,Math.floor(a),Math.floor(b),Math.ceil(c)-Math.floor(a),Math.ceil(d)-Math.floor(b));
  }
  ctx.globalAlpha=1;
}
function context(canvas) {
  const ctx=canvas.getContext("2d");
  ctx.setTransform(ratio,0,0,ratio,0,0);
  ctx.clearRect(0,0,cam.width,cam.height);
  return ctx;
}
function linePath(points,close=false) {
  const path=new Path2D();
  for (const p of points) {
    const [x,y]=cam.project(p);
    path.lineTo(x,y);
  }
  if (close) path.closePath();
  return path;
}
function visible(key) {
  return active.has(key) && (!spatial || el("guides").checked ||
    !["railway","elevated","tunnel","corridor"].includes(key));
}
function diagram(ctx) {
  const {rx,ry}=world;
  const box=linePath([[-rx,ry],[rx,ry],[rx,-ry],[-rx,-ry]],true);
  const online=!spatial && world.online;
  show("base",online);
  if (online) basemap(ctx);
  ctx.lineWidth=1;
  ctx.strokeStyle="#738e861f";
  const gap=10**Math.ceil(Math.log10(35/cam.scale));
  const corners=[[0,0],[0,cam.height],[cam.width,0],[cam.width,cam.height]].map(([x,y])=>cam.ground(x,y));
  for (const axis of [0,1]) {
    const range=corners.map(p=>p[axis]), other=corners.map(p=>p[1-axis]);
    for (let u=Math.ceil(Math.min(...range)/gap)*gap;u<=Math.max(...range);u+=gap) {
      ctx.stroke(linePath([Math.min(...other),Math.max(...other)].map(v=>axis?[v,u]:[u,v])));
    }
  }
  ctx.fillStyle=spatial ? "#dde1d7" : "#efeee7";
  if (world.features.length) ctx.fill(box);
  ctx.lineWidth=1.5;
  ctx.strokeStyle="#648e82";
  ctx.stroke(box);
  if (spatial) return;
  ctx.save();
  ctx.clip(box);
  ctx.lineJoin=ctx.lineCap="round";
  targets=[];
  for (const layer of ["water","road","building","furniture","street","bridge","corridor","tunnel",
                       "railway","elevated","station"]) {
    if (!visible(layer)) continue;
    const area=["water","road","building","furniture","bridge"].includes(layer);
    const paths=[];
    for (const f of world.features) {
      if (f.layer!==layer) continue;
      for (const points of f.lines) {
        const path=linePath(points,area);
        if (points.length===1) {
          const [x,y]=cam.project(points[0]);
          path.arc(x,y,6,0,Math.PI*2);
        }
        const item={path,id:f.index,fill:area || points.length===1};
        paths.push(item);
        targets.push(item);
      }
    }
    const color=colors[layer], rail=["railway","elevated"].includes(layer);
    const width=rail ? clamp(cam.scale*3.4,2.8,28) : layer==="tunnel" ? 3 : 1.2;
    if (rail) {
      ctx.lineWidth=width+1.8;
      ctx.strokeStyle="#f9f8ef";
      for (const {path} of paths) ctx.stroke(path);
    }
    if (layer==="tunnel") ctx.setLineDash([7,5]);
    for (const {path,fill,id} of paths) {
      const highlight=chosen.includes(id);
      if (fill) {
        ctx.fillStyle=highlight ? "#5abbac" : color;
        ctx.fill(path);
        if (layer==="building" || layer==="bridge" || highlight || layer==="station") {
          ctx.strokeStyle=highlight ? "#176958" : layer==="station" ? "white" :
            layer==="bridge" ? "#aa752a" : "#aeb7b0";
          ctx.lineWidth=highlight || layer==="station" ? 2 : .7;
          ctx.stroke(path);
        }
      } else {
        ctx.lineWidth=width+(highlight ? 1.5 : 0);
        ctx.strokeStyle=highlight ? "#087963" : color;
        ctx.stroke(path);
        if (rail) {
          ctx.lineWidth=width*.27;
          ctx.strokeStyle="#f8edda";
          ctx.stroke(path);
        }
      }
    }
    ctx.setLineDash([]);
  }
  ctx.restore();
}
function circle(ctx,x,y,r,color,border="white",width=1) {
  ctx.beginPath();ctx.arc(x,y,r,0,2*Math.PI);
  ctx.fillStyle=color;ctx.fill();
  ctx.lineWidth=width;ctx.strokeStyle=border;ctx.stroke();
}
function label(ctx,text,x,y,color) {
  ctx.font="600 12px -apple-system,system-ui,sans-serif";
  ctx.lineWidth=3;
  ctx.textAlign="center";
  ctx.strokeStyle="#fffffff0";ctx.strokeText(text,x,y);
  ctx.fillStyle=color;ctx.fillText(text,x,y);
}
function annotations(ctx) {
  markers=[];
  if (!spatial && active.has("station")) {
    for (const f of world.features) if (f.kind==="station") {
      const [x,y]=cam.project(f.lines[0][0]);
      label(ctx,featureName(f)+" Sta.",x,y-12,"#1d483c");
    }
  }
  if (visible("candidate")) {
    for (const p of group) {
      const z=p.kind==="span" ? p.levels.deck?.[0]?.[0] : p.lidar?.z_m ?? p.levels.road?.[0]?.[0];
      const [east,north]=p.xy;
      const [x,y]=cam.project([east,north,(z??world.base)-world.base]);
      markers.push({p,x,y});
      if (spatial && p.lidar) {
        ctx.fillStyle="#00866a";
        for (const [dx,dy,h] of p.lidar.samples) {
          const [u,v]=cam.project([east+dx,north+dy,h-world.base]);
          ctx.fillRect(u-1.3,v-1.3,2.6,2.6);
        }
      }
      if (!spatial || p.lidar || p.kind==="span" || page==="check")
        circle(ctx,x,y,p.lidar?3:2.6,p.lidar?"#00866a":"#fbf7ed",p.lidar?"white":"#45665d");
    }
    const spot=markers.find(m=>m.p===selected);
    if (spot && page==="check") {
      const {x,y,p}=spot;
      if (p.axis && !spatial && camera.scale>2) {
        const [dx,dy]=p.axis.map(k=>k*20*camera.scale);
        ctx.strokeStyle="#086552";ctx.lineWidth=1.8;ctx.setLineDash([5,4]);
        ctx.beginPath();ctx.moveTo(x-dx,y+dy);ctx.lineTo(x+dx,y-dy);ctx.stroke();ctx.setLineDash([]);
        label(ctx,"A",x-dx,y+dy-5,"#075142");label(ctx,"B",x+dx,y-dy-5,"#075142");
      }
      if (spatial && p.profile) {
        ctx.fillStyle="#007960bd";
        for (const [distance,z] of p.profile) {
          const [u,v]=cam.project([p.xy[0]+distance*p.axis[0],p.xy[1]+distance*p.axis[1],z-world.base]);
          ctx.fillRect(u-1.2,v-1.2,2.4,2.4);
        }
      }
      if (spatial && p.levels.road?.length===1) {
        const [u,v]=cam.project([p.xy[0],p.xy[1],p.levels.road[0][0]-world.base]);
        ctx.setLineDash([3,3]);ctx.strokeStyle="#15564f";ctx.lineWidth=1.8;
        ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(u,v);ctx.stroke();ctx.setLineDash([]);
        circle(ctx,u,v,4,"#374c52");
      }
      circle(ctx,x,y,10,"#0d826233","#0c6553",2);
      circle(ctx,x,y,4,"#087761","white",1.5);
      if (p.lidar) label(ctx,"LiDAR  "+meters(p.lidar.z_m),x,y-18,"#075142");
    }
  }
  if (drag?.mode==="box") {
    const {x,y,end}=drag;
    const w=end[0]-x,h=end[1]-y;
    ctx.fillStyle="#14907740";ctx.fillRect(x,y,w,h);
    ctx.strokeStyle="#006b55";ctx.lineWidth=2;ctx.strokeRect(x,y,w,h);
    label(ctx,fmt(Math.abs(w)/cam.scale)+" × "+fmt(Math.abs(h)/cam.scale)+" m",x+w/2,y+h/2,"#133937");
  }
}
function draw() {
  frame=null;
  if (!world) return;
  const {clientWidth:w,clientHeight:h}=canvas;
  if (!w || !h) return;
  ratio=Math.min(2,window.devicePixelRatio || 1);
  for (const c of [canvas,el("paper"),glCanvas]) {
    if (c.width!==Math.round(w*ratio) || c.height!==Math.round(h*ratio)) {
      c.width=Math.round(w*ratio);
      c.height=Math.round(h*ratio);
    }
  }
  cam=view(camera,w,h);
  diagram(context(el("paper")));
  if (spatial) {
    if (!meshes.length) meshes=mesh(world);
    const groups=meshes.filter(g=>visible(g.layer));
    if (renderer) renderer.render(world,groups,cam,chosen);
    else software(glCanvas,world,groups,cam,chosen);
  }
  annotations(context(canvas));
  el("north").querySelector("svg").style.transform="rotate("+camera.yaw+"rad)";
  const step=10**Math.floor(Math.log10(85/camera.scale));
  const dist=([5,2,1].find(v=>step*v*camera.scale<=85) || 1)*step;
  set("scale",Number(dist.toPrecision(3))+" m");
  el("scale").style.width=dist*camera.scale+"px";
  const [lon,lat]=world.geo([camera.x,camera.y]);
  set("coordinates",lat.toFixed(5)+"° N  ·  "+lon.toFixed(5)+"° E");
}
function paint() {
  if (!frame) frame=requestAnimationFrame(draw);
}
function fit() {
  if (!world) return;
  camera.x=camera.y=0;
  camera.yaw=spatial ? radians(26) : 0;
  camera.pitch=spatial ? radians(41) : Math.PI/2;
  const halfWidth=Math.abs(Math.cos(camera.yaw))*world.rx+Math.abs(Math.sin(camera.yaw))*world.ry;
  const halfHeight=(Math.abs(Math.cos(camera.yaw))*world.ry+Math.abs(Math.sin(camera.yaw))*world.rx)*Math.sin(camera.pitch);
  camera.scale=Math.min(canvas.clientWidth/(2*halfWidth),canvas.clientHeight/(2*halfHeight))*(spatial?.84:.91);
  paint();
}
function focusPoint() {
  if (!selected) return;
  [camera.x,camera.y]=selected.xy;
  camera.scale=Math.max(camera.scale,Math.min(canvas.clientWidth,canvas.clientHeight)/92);
  if (spatial && selected.axis) {
    camera.yaw=Math.atan2(selected.axis[1],selected.axis[0]) - radians(73);
    camera.pitch=radians(30);
  }
  paint();
}
function mode(enable) {
  if (enable===spatial) return;
  const full=!camera.x && !camera.y;
  spatial=enable;
  camera.yaw=enable?radians(26):0;
  camera.pitch=enable?radians(41):Math.PI/2;
  el("flat").setAttribute("aria-pressed",String(!enable));
  el("orbit").setAttribute("aria-pressed",String(enable));
  show("model",enable);
  show("sceneTools",enable);
  show("help",enable);
  selectMode(false);
  if (full) fit();
  else if (enable && selected && page==="check" && selected.xy[0]===camera.x && selected.xy[1]===camera.y)
    focusPoint();
  paint();
}
function selectMode(on) {
  if (on) mode(false);
  selecting=on;
  el("map").classList.toggle("drawing",on);
  el("select").classList.toggle("active",on);
  el("select").lastChild.textContent=on?"Cancel":"Select area";
  set("hint",on?"Drag a rectangle to load · 5 m to 1 km per side":"");
  drag=null;
  paint();
}
function zoom(factor,x=canvas.clientWidth/2,y=canvas.clientHeight/2) {
  if (!cam) return;
  const old=view(camera,cam.width,cam.height).ground(x,y);
  camera.scale=clamp(camera.scale*factor,.014,150);
  const next=view(camera,cam.width,cam.height).ground(x,y);
  camera.x+=old[0]-next[0];camera.y+=old[1]-next[1];paint();
}
el("select").onclick=()=>selectMode(!selecting);
el("flat").onclick=()=>mode(false);
el("orbit").onclick=()=>mode(true);
el("plus").onclick=()=>zoom(1.5);
el("minus").onclick=()=>zoom(1/1.5);
el("north").onclick=()=>{camera.yaw=0;paint();};
el("fit").onclick=fit;
el("stretch").oninput=()=>{
  camera.stretch=+el("stretch").value;
  document.querySelector("output").textContent=camera.stretch+"×";
  paint();
};
el("blocks").onchange=()=>{
  if (el("blocks").checked) active.add("building");
  else active.delete("building");
  layerControls();paint();
};
el("guides").onchange=paint;
canvas.onwheel=e=>{
  e.preventDefault();
  if (!drag) zoom(Math.exp(clamp(-e.deltaY*.002,-.6,.6)),e.offsetX,e.offsetY);
};
canvas.oncontextmenu=e=>e.preventDefault();
canvas.onpointerdown=e=>{
  if (!world || drag || !cam) return;
  canvas.setPointerCapture(e.pointerId);
  drag={id:e.pointerId,x:e.offsetX,y:e.offsetY,end:[e.offsetX,e.offsetY],
    mode:selecting?"box":spatial && !e.shiftKey && e.button===0?"rotate":"pan",cam,start:{...camera}};
};
canvas.onpointermove=e=>{
  if (!drag || drag.id!==e.pointerId) return;
  const {x,y,mode,start,cam}=drag;
  drag.end=[e.offsetX,e.offsetY];
  if (mode==="rotate") {
    camera.yaw=start.yaw+(e.offsetX-x)*.008;
    camera.pitch=clamp(start.pitch+(e.offsetY-y)*.006,radians(8),radians(88));
  } else if (mode==="pan") {
    const [a,b]=cam.ground(x,y), [u,v]=cam.ground(...drag.end);
    camera.x=start.x+a-u;camera.y=start.y+b-v;
  }
  paint();
};
canvas.onpointercancel=()=>{drag=null;paint();};
canvas.onpointerup=e=>{
  if (!drag || e.pointerId!==drag.id) return;
  const {x,y,mode,cam:origin}=drag;
  drag=null;
  const u=e.offsetX,v=e.offsetY;
  if (mode==="box") {
    const [w,n]=world.geo(origin.ground(Math.min(x,u),Math.min(y,v)));
    const [east,s]=world.geo(origin.ground(Math.max(x,u),Math.max(y,v)));
    selectMode(false);
    loadArea([w,s,east,n]);
  } else if (Math.hypot(x-u,y-v)<4) {
    const distance=m=>Math.hypot(m.x-u,m.y-v);
    const point=markers.filter(m=>distance(m)<=6).sort((a,b)=>distance(a)-distance(b))[0];
    if (point && page==="check" && visible("candidate")) { choose(point.p,false);return; }
    if (spatial) inspect(pick(meshes.filter(g=>visible(g.layer)),cam,world,[u,v]));
    else {
      const [east,north]=cam.ground(u,v);
      const ctx=el("paper").getContext("2d");
      ctx.save();ctx.resetTransform();ctx.lineWidth=8;
      const hits=new Set();
      if (Math.abs(east)<=world.rx && Math.abs(north)<=world.ry)
        for (const {id,fill,path} of targets.slice().reverse())
          if (fill ? ctx.isPointInPath(path,u,v) : ctx.isPointInStroke(path,u,v)) hits.add(id);
      ctx.restore();
      inspect([...hits].map(id=>({id})));
    }
  }
  paint();
};
window.onkeydown=e=>{if(e.key==="Escape")selectMode(false);};
new ResizeObserver(paint).observe(el("map"));
request("/api/status").then(info=>{
  pilot=info.pilot;
  loadArea(pilot);
}).catch(error=>message(error.message));

function openSection() {
  const p=selected, a=world.features[p.a], b=world.features[p.b];
  if (!el("slice").open) el("slice").showModal();
  set("sliceTitle",featureName(a)+" × "+featureName(b));
  const bearing=(Math.atan2(p.axis[0],p.axis[1])*180/Math.PI+360)%360;
  const info=p.kind==="span" ? "West to east" : "Along "+featureName(b);
  set("direction",info+" · A to B at "+Math.round(bearing)+"° · Center at "+p.lat.toFixed(6)+"° N, "+p.lon.toFixed(6)+"° E");
  const style={air:"#00856c",road:"#385363",deck:"#d89d40",underside:"#ad452a"};
  const samples=(p.profile || []).map(([distance,z])=>[distance,z,"air"]);
  const values=samples.concat(p.trace);
  const cloud=el("plot"), ctx=cloud.getContext("2d");
  const hint=samples.length ? samples.length+" sampled LiDAR returns · 2 m wide strip" : "No LiDAR returns in this strip";
  set("sample",hint+" · PLATEAU faces sampled every 0.5 m");
  ctx.setTransform(2,0,0,2,0,0);
  ctx.fillStyle="#f6f8f5";ctx.fillRect(0,0,820,345);
  ctx.font="13px -apple-system,system-ui,sans-serif";
  if (!values.length) {
    ctx.fillStyle="#34594b";ctx.fillText("No surface or point samples here.",60,110);
    cloud.onpointermove=null;
    return;
  }
  const zs=values.map(row=>row[1]);
  const min=Math.floor(Math.min(...zs))-1, max=Math.ceil(Math.max(...zs))+1;
  const x=d=>430+18*d, y=z=>292-254*(z-min)/(max-min);
  function guide(a,b,c,d,color="#d6e0dc") {
    ctx.strokeStyle=color;
    ctx.beginPath();ctx.moveTo(a,b);ctx.lineTo(c,d);ctx.stroke();
  }
  ctx.fillStyle="#49645d";ctx.textAlign="right";
  for (let z=min;z<=max;z+=Math.ceil((max-min)/7)) {
    guide(70,y(z),790,y(z));
    ctx.fillText(z+" m",58,y(z)+4);
  }
  ctx.textAlign="center";
  for (let d=-20;d<=20;d+=5) {
    guide(x(d),30,x(d),292,d===0?"#708d82":"#d6e0dc");
    ctx.fillText(d+" m",x(d),317);
  }
  ctx.fillText("A",70,20);ctx.fillText("B",790,20);ctx.fillText("Crossing",430,20);
  for (const [dist,z,role] of values) {
    const r=role==="air" ? 1.9 : 3;
    ctx.fillStyle=style[role];ctx.beginPath();ctx.arc(x(dist),y(z),r,0,2*Math.PI);ctx.fill();
  }
  cloud.onpointermove=e=>{
    const sx=e.offsetX*820/cloud.clientWidth, sy=e.offsetY*345/cloud.clientHeight;
    const distance=([d,z])=>Math.hypot(x(d)-sx,y(z)-sy);
    const row=values.reduce((a,b)=>distance(a)<distance(b)?a:b);
    set("sample",distance(row)<26 ? (row[2]==="air"?"LiDAR":row[2])+" · "+meters(row[1])+
      " elevation · "+meters(row[0])+" along section" : hint);
  };
}
el("back").onclick=()=>{el("previous").click();openSection();};
el("forward").onclick=()=>{el("next").click();openSection();};
