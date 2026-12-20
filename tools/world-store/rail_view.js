// SPDX-License-Identifier: GPL-3.0-only
// Compare the same camera, way and crossing without modifying survey evidence.
"use strict";
const RailView=(()=>{
  const names={observed:"Observed",restored:"Restored",estimated:"Estimated"};
  const details={
    observed:"Unchanged screened airborne elevation",
    restored:"Interpolated between anchors or close to an observed interval",
    estimated:"Weak evidence, long gap or adjusted elevation. Review before use."
  };
  let continuous=true, available=false, checks=new Map(), runs=new Map(), planRuns=[];
  const enabled=()=>available && continuous;
  const current=p=>enabled() ? checks.get(p) : null;
  const marker=p=>current(p)?.a || current(p)?.b;
  const pieces=f=>runs.get(f.index) || [];
  const lengthText=v=>v>=1000 ? (v/1000).toFixed(2)+" km" : fmt(v)+" m";

  function reset() {
    const model=world.reconstruction;
    checks=new Map();runs=new Map();planRuns=[];
    available=Boolean(model?.runs.length);
    if (available) {
      for (const check of model.checks) checks.set(world.crossings[check.crossing],check);
      for (const run of model.runs) {
        if (!runs.has(run.feature)) runs.set(run.feature,[]);
        runs.get(run.feature).push(run);
      }
      planRuns=world.transport.rebuilt.slice().sort((a,b)=>{
        const level=r=>Number(world.features[r.feature].attrs.layer) || 0;
        return level(a)-level(b);
      });
    }
    el("observed").onclick=()=>compare(false);
    el("rebuilt").onclick=()=>compare(true);
    controls();
  }
  function controls() {
    show("railModes",available && !Network.levels());
    if (!available) return;
    const stats=world.reconstruction.stats;
    el("observed").setAttribute("aria-pressed",String(!continuous));
    el("rebuilt").setAttribute("aria-pressed",String(continuous));
    const legend=el("railLegend");
    legend.replaceChildren();
    if (continuous) {
      set("railLength",lengthText(stats.length_m)+" · "+stats.piers+" trial piers");
      for (const key of Object.keys(names)) {
        const mark=add(legend,"span");
        add(mark,"i").style.background=Roads.railColors[key];
        mark.append(names[key]);
        mark.title=details[key]+" · "+lengthText(stats.lengths_m[key]);
      }
    } else {
      set("railLength",fmt(stats.samples.observed+stats.adjusted)+" LiDAR samples");
      add(legend,"span",stats.samples.observed+stats.adjusted ?
        "Screened returns · survey gaps stay open" : "No screened observations in this area");
    }
  }
  function compare(on) {
    continuous=on;
    toggleLayer(on?"rebuilt":"bands",true);
    if (!on) toggleLayer("viaduct",false);
    el("guides").checked=false;
    controls();
    layerControls();
    section();
    if (page==="inspect" && world.features[inspected[hit]?.id]?.kind==="railway") describe();
    paint();
  }
  function hide(key) {
    if (!available) return key==="rebuilt";
    if (key==="rebuilt") return !continuous;
    if (continuous && (key==="bands" || key==="viaduct")) return true;
    return key==="elevated" && (!spatial || continuous);
  }
  function plan(ctx) {
    if (!visible("rebuilt")) return;
    ctx.save();
    ctx.globalAlpha=aerial ? .45 : 1;
    for (const r of planRuns) {
      const width=Math.max(3.2,cam.scale*r.width_m);
      const path=linePath(r.path);
      targets.push({id:r.feature,path,width});
      ctx.lineWidth=width+(chosen.includes(r.feature)?3:1.4);
      ctx.strokeStyle=chosen.includes(r.feature)?"#153b3c":"white";
      ctx.stroke(path);
      ctx.lineWidth=width;
      for (let i=1;i<r.path.length;i++) {
        const a=r.path[i-1], b=r.path[i];
        ctx.strokeStyle=Roads.railColors[Roads.railStatus(a[4],b[4])];
        ctx.stroke(linePath([a,b]));
      }
      if (cam.scale>1.8 && !aerial) for (const [x,y,,,radius] of r.piers)
        circle(ctx,...cam.project([x,y]).slice(0,2),Math.max(2,radius*cam.scale),"#523d31","white");
    }
    ctx.restore();
  }
  function rows(list,p) {
    const check=current(p);
    if (!check) return;
    for (const role of ["a","b"]) {
      const q=check[role];
      if (!q) continue;
      const title=(p.kind==="tracks"?role.toUpperCase()+" · ":"")+names[q.status];
      const color={estimated:"#aa3c2b",observed:"#08765a",restored:"#946300"}[q.status];
      list.push([title,q.z_m,color]);
    }
  }
  function information(panel,p) {
    const check=current(p);
    if (!check) return;
    if (check.order_basis==="structure-layers")
      add(panel,"p","Structure layers establish relative order. Clearance remains unknown.");
    if (check.upper && (p.kind==="tracks" || check.order_basis==="structure-layers"))
      pair(panel,"Upper alignment",featureName(world.features[p[check.upper]]));
    if (p.kind==="tracks") {
      if (check.order==="unknown") add(panel,"p","The available profiles do not establish level order.","warning");
    } else {
      const runs=pieces(world.features[p.a]);
      pair(panel,"Trial piers on way",runs.reduce((n,r)=>n+r.piers.length,0));
      if (check.a && check.a.status!=="observed")
        pair(panel,"Screened LiDAR",meters(p.evidence?.band_z_m));
    }
    if (check.order==="review") add(panel,"p","Check vertical separation. The trial envelopes conflict.","note");
  }
  function profile(f) {
    if (!enabled() || !runs.has(f.index)) return null;
    const out=[];
    for (const r of pieces(f)) {
      if (out.length) out.push([null,null,null,r.path[0][3]]);
      out.push(...r.path);
    }
    return out;
  }
  return {reset,enabled,current,marker,hide,plan,rows,information,profile,pieces,names};
})();
