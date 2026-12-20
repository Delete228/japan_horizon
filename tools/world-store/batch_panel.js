// SPDX-License-Identifier: GPL-3.0-only
"use strict";
const BatchPanel=(()=>{
  const number=n=>Number.isFinite(n) ? fmt(n) : "—";
  const offset=(v,d)=>v ? (Math.abs(v)>1?Math.abs(v):"")+d : "";
  const position=({x,y})=>offset(y,y>0?"N":"S")+offset(x,x>0?"E":"W") || "Center";
  const ready=t=>t.status==="ready";
  const title=s=>s.replaceAll("_"," ").replace(/^./,c=>c.toUpperCase());

  function area(tiles) {
    const km2=tiles.reduce((sum,{bbox=[]})=>{
      const [w,s,e,n]=bbox;
      const width=(e-w)*111320*Math.cos((n+s)*Math.PI/360);
      return sum+width*(n-s)*110950/1e6;
    },0);
    return Number.isFinite(km2) ? km2.toLocaleString("en-US",{
      minimumFractionDigits:2,maximumFractionDigits:km2<.01?6:2}) : "—";
  }

  function edges(s,tiles) {
    const panel=el("batchEdges");
    const expanded=panel.querySelector("details")?.open;
    const focused=document.activeElement===panel.querySelector("summary");
    panel.replaceChildren();
    add(panel,"h3","Shared edges");
    if (s?.seams!=null) {
      const both=(a,b)=>number(a)+" / "+number(b);
      pair(panel,"Edges checked",number(s.seams));
      pair(panel,"Street / rail joins",both(s.street_joins,s.rail_joins));
      pair(panel,"Height repairs / conflicts",both(s.height_resolved,s.height_conflicts));
      pair(panel,"Missing heights / unmatched",both(s.height_missing,s.unmatched));
      pair(panel,"Unique buildings / duplicates",both(s.buildings,s.duplicate_buildings));
      pair(panel,"Total issues",number(s.issues));
      const counts={};
      for (const tile of tiles) for (const [key,n] of Object.entries(tile.repairs || {}))
        counts[key]=(counts[key]||0)+n;
      if (Object.keys(counts).length) {
        const rows=add(panel,"details");
        rows.open=!!expanded;
        const label=add(rows,"summary","Draft repairs by tile");
        if (focused) label.focus({preventScroll:true});
        add(rows,"p","Includes repeated context on both sides of a boundary.");
        for (const [key,label] of [["footprint_rectangle","Rectangular footprints"],["footprint_simplified","Simpler outlines"],
          ["courtyard","Courtyards retained"],["estimated_floors","Estimated story counts"],["wider_bays","Wider bays"],
          ["tag_order","Tagged layer orders"],["lane_estimates","Lane estimates"],["shared_widths","Shared road widths"],
          ["height_estimates","Supported road samples"],["unresolved_height","Missing road samples"]])
          if (counts[key]) pair(rows,label,number(counts[key]));
      }
      if (s.issues) {
        const details=add(panel,"details");
        details.open=!!expanded;
        const label=add(details,"summary","Additional checks");
        if (focused) label.focus({preventScroll:true});
        for (const [key,label] of [["width","Width warnings"],["ambiguous","Ambiguous matches"],
          ["topology","Topology conflicts"],["structure","Structure conflicts"],
          ["terrain_missing","Missing terrain samples"],["terrain_conflicts","Terrain conflicts"]])
          if (s[key]!=null) pair(details,label,number(s[key]));
      }
    } else add(panel,"p","Edge checks unavailable for this run.");
  }

  function efficiency(panel,stats,expanded,focused) {
    if (!stats) return;
    const both=(a,b)=>number(a)+" / "+number(b);
    pair(panel,"Lower-priority diagnostics",number(stats.diagnostics));
    pair(panel,"Unique tasks claimed",number(stats.unique_calls));
    pair(panel,"Local rules / cache hits",both(stats.rule_hits,stats.cache_hits));
    pair(panel,"Abstentions / reversals",both(stats.abstentions,stats.reversals));
    if (stats.cached_unknown!=null) pair(panel,"Reused abstentions",number(stats.cached_unknown));
    if (stats.cached_holds) pair(panel,"Repeated policy holds",number(stats.cached_holds));
    const pending=Object.entries(stats.by_code || {}).filter(([,n])=>n>0);
    if (!pending.length) return;
    const details=add(panel,"details");
    details.open=!!expanded;
    const label=add(details,"summary","Pending tasks by category");
    if (focused) label.focus({preventScroll:true});
    for (const [key,n] of pending.sort(([a,x],[b,y])=>y-x || a.localeCompare(b)))
      pair(details,title(key),number(n));
  }

  function queue({queue:q,reviewed_sites:applied,changed_sites:changed,tiles,studio}) {
    show("studioWork",!!studio);
    if (studio) {
      const progress=el("studioProgress");
      progress.max=studio.total || 1;
      progress.value=studio.total ? studio.completed : Number(studio.published);
      set("studioTotals",number(studio.completed)+" of "+number(studio.total)+
        (studio.published?" ready":" in last checkpoint")+" · "+number(studio.reused)+" reused"+
        (studio.scenes?" · "+number(studio.scenes)+" scenes · "+number(studio.flagged)+" flagged":""));
    }
    show("batchWork",!!q?.automatic?.total);
    if (q?.automatic?.total) {
      const {processed,total}=q.automatic, progress=el("reviewProgress");
      progress.max=total;
      progress.value=processed;
      set("reviewTotals",number(processed)+" of "+number(total)+" processed");
      const active=q.active, cell=tiles.find(t=>t.window===active?.window);
      const task=active && ({use:"Building use",style:"Facade",photo_signs:"Photo signage",
        road_lanes:"Marked lanes",road_surface:"Road surface",height_m:"Building height",floors:"Floor count"})[active.code];
      const worker=active?.worker==="opencode"?"OpenCode":title(active?.worker || "local");
      set("reviewActive",active ? [worker,task || "Review",cell && position(cell)].filter(Boolean).join(" · "):
        processed===total?"No automatic checks left.":"Waiting for a worker.");
    }
    const panel=el("batchQueue");
    const expanded=panel.querySelector("details")?.open;
    const focused=document.activeElement===panel.querySelector("summary");
    panel.replaceChildren();
    add(panel,"h3","Review queue");
    if (q?.counts) {
      pair(panel,"Queue entries",number(q.total));
      pair(panel,"Automatic tasks left",number(Math.max(0,q.counts.pending-q.manual)));
      pair(panel,"Source diagnostics",number(q.manual));
      pair(panel,"Active tasks / proposals",number(q.counts.leased)+" / "+number(q.counts.proposed));
      pair(panel,"Accepted",number(q.counts.accepted ?? 0));
      pair(panel,"Deferred",number(q.counts.deferred ?? 0));
      efficiency(panel,q.efficiency,expanded,focused);
      if (applied!=null) pair(panel,"Buildings reviewed",number(applied));
      if (changed!=null) pair(panel,"Buildings changed",number(changed));
      const states=Object.entries(q.counts).filter(([key,n])=>!["pending","leased","proposed","accepted","deferred"].includes(key) && n>0);
      if (states.length) add(panel,"p",states.map(([key,n])=>title(key)+" "+number(n)).join(" · "));
      add(panel,"p","Automatic checks run independently of source warnings.");
    } else add(panel,"p","No review queue available.");
    if (!q?.budget) return;
    const table=add(panel,"table");
    const header=add(table,"tr");
    for (const label of ["Budget","Used","Reserved","Limit"]) add(header,"th",label).scope="col";
    for (const resource of ["calls","tokens","images"]) {
      const row=add(table,"tr");
      add(row,"th",title(resource)).scope="row";
      for (const group of ["used","reserved","limits"]) add(row,"td",number(q.budget[group]?.[resource]));
    }
  }

  function render(run) {
    const grid=el("batchGrid"), progress=el("batchProgress"), errors=el("batchErrors");
    const tiles=run.tiles.slice().sort((a,b)=>b.y-a.y || a.x-b.x);
    const failed=tiles.filter(t=>t.status==="failed" || t.error);
    progress.max=run.side**2;
    progress.value=tiles.filter(ready).length;
    set("batchTotals",title(run.status)+" · "+progress.value+" of "+progress.max+" ready"+
      (failed.length ? " · "+failed.length+" failed" : ""));
    set("batchArea","≈ "+area(tiles.filter(ready))+" of "+area(tiles)+" km² generated");
    errors.replaceChildren();
    for (const tile of failed) add(errors,"p",position(tile)+" · "+(tile.error || "Generation failed."),"note");
    errors.hidden=!failed.length;
    if (grid.dataset.run!==run.run || grid.children.length!==tiles.length) {
      grid.replaceChildren();
      grid.dataset.run=run.run;
      delete grid.dataset.detail;
      set("batchInfo","");
    }
    grid.style.gridTemplateColumns="repeat("+run.side+", minmax(0,1fr))";
    set("batchHint","Open a ready tile in "+(spatial?"3D":"2D")+" · Numbers show buildings.");
    for (const [index,tile] of tiles.entries()) {
      const name=position(tile);
      let info=name+" · "+(ready(tile) ? ["buildings","streets","railways","objects","unresolved","notices"]
        .filter(key=>tile[key]!=null).map(key=>number(tile[key])+" "+key).join(" · ") :
        tile.error || title(tile.status));
      const review=tile.review;
      if (review?.remaining_auto!=null) info+=" · "+number(review.remaining_auto)+" automatic left · "+number(review.manual)+
        " source diagnostics · "+number(review.leased)+" active · "+number(review.proposed)+" proposed · "+
        number(review.accepted)+" accepted · "+number(review.deferred ?? 0)+" deferred";
      const button=grid.children[index] || add(grid,"button",name);
      button.onclick=()=>{
        el("batches").close();
        if (selecting) selectMode(false);
        loadArea(tile.bbox,tile.window,run.run);
      };
      button.style.gridColumn=tile.x+1+Math.floor(run.side/2);
      button.style.gridRow=1+Math.floor(run.side/2)-tile.y;
      button.disabled=!ready(tile);
      button.dataset.state=tile.status;
      button.title=info;
      button.setAttribute("aria-label",ready(tile)?"Open "+info:info);
      const count=button.children[0] || add(button,"span");
      count.textContent=ready(tile)?number(tile.buildings):title(tile.status);
      const current=world?.batch?.run===run.run && world.window===tile.window;
      button.setAttribute("aria-current",String(current));
      button.onmouseenter=button.onfocus=()=>{
        grid.dataset.detail=name;
        set("batchInfo",info);
      };
      if (grid.dataset.detail===name || (!grid.dataset.detail && current)) {
        if (el("batchInfo").textContent!==info) set("batchInfo",info);
      }
    }
  }

  function bind() {
    const dialog=el("batches"), picker=el("batchRun");
    // Wait for each local read to finish before scheduling another.
    let generation=0,timer,runs=[];
    const signatures=new Map();
    function changed(id,values) {
      const next=JSON.stringify(values);
      if (next===signatures.get(id)) return false;
      signatures.set(id,next);
      return true;
    }
    function status(text) {
      if (el("batchStatus").textContent!==text) set("batchStatus",text);
    }
    picker.onchange=()=>{
      const run=runs[picker.selectedIndex];
      const readable=!!run?.side && Array.isArray(run.tiles);
      show("batchBody",readable);
      if (!readable) {
        status("Unable to read this grid. Check the batch files or select another run.");
        return;
      }
      status("Local snapshots · Updates every 5 seconds");
      if (changed("tiles",[run.run,run.status,run.side,run.tiles,spatial,world?.batch?.run,world?.window]))
        render(run);
      if (changed("edges",[run.run,run.stats,run.tiles.map(t=>t.repairs)])) edges(run.stats,run.tiles);
      if (changed("queue",[run.run,run.queue,run.reviewed_sites,run.changed_sites,run.studio])) queue(run);
    };
    async function refresh() {
      clearTimeout(timer);
      if (!dialog.open) return;
      const id=++generation;
      try {
        const data=await request("/api/batches");
        if (id!==generation || !dialog.open) return;
        runs=data.runs;
        if (changed("runs",runs.map(r=>[r.run,r.side]))) {
          const current=picker.value || world?.batch?.run ||
            runs.slice().reverse().find(r=>r.parent && ready(r) && r.side && Array.isArray(r.tiles))?.run;
          picker.replaceChildren();
          for (const run of runs) {
            const size=run.side ? run.side+" × "+run.side : "Unavailable";
            add(picker,"option",run.run+" · "+size).value=run.run;
          }
          picker.selectedIndex=Math.max(0,runs.findIndex(r=>r.run===current));
        }
        show("batchRun",!!runs.length);
        if (runs.length) picker.onchange();
        else {
          show("batchBody",false);
          status("No saved grids yet. Start a batch with the command-line tool.");
        }
      } catch (e) {
        if (id===generation && dialog.open) status("Unable to refresh saved grids. "+e.message);
      } finally {
        if (id===generation && dialog.open) timer=setTimeout(refresh,5000);
      }
    }
    dialog.onclose=()=>{
      ++generation;
      clearTimeout(timer);
      delete el("batchGrid").dataset.detail;
      signatures.delete("tiles");
      set("batchInfo","");
    };
    el("grid").onclick=()=>{dialog.showModal();return refresh();};
    el("batchRefresh").onclick=refresh;
  }
  return {bind,position};
})();
