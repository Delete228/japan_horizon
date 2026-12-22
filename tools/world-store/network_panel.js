// SPDX-License-Identifier: GPL-3.0-only
// The browser evaluates possible paths against the saved, directed movements.
"use strict";
const Network=(()=>{
  let pane, start, goal, route, crossings, cursor, review, reviewIndex, noExample, component;
  const levels=()=>page==="network" && pane==="Levels" && !selecting;
  const ink="#bc3b2b", violet="#7143ae";
  const source={osm:"OSM",plateau:"PLATEAU estimate","osm-directional":"OSM split",
    "osm-estimate":"OSM estimate","class-estimate":"class estimate","lane-estimate":"lane estimate"};

  function reset() {
    pane="Route";start=goal=route=null;component=0;cursor=0;reviewIndex=-1;noExample=false;
    crossings=world.graph.crossings.slice().sort((a,b)=>
      Number(a.kind!=="separated")-Number(b.kind!=="separated"));
    review=world.features.filter(f=>f.design?.issues.length).sort((a,b)=>
      b.design.issues.length-a.design.issues.length);
    render();
  }
  function change(next) {
    pane=next;
    if (pane==="Surface" && !active.has("carriage")) {
      toggleLayer("carriage",true);
      layerControls();
    }
    render();
    paint();
  }
  function openLevels() {
    change("Levels");tab("network");
  }
  function describe(panel,f) {
    const d=f.design;
    if (d) {
      add(panel,"h3","Reconstructed street");
      pair(panel,"Surface",d.surface+" · "+d.structure);
      pair(panel,"Width",meters(d.width_m)+" · "+source[d.width_source]);
      if (d.width_evidence) pair(panel,"Section check",meters(d.width_evidence.width_m)+" · "+d.width_evidence.cuts+" cuts");
      pair(panel,"Lanes",d.lanes+" · "+source[d.lanes_source]);
      if (d.section_repair) {
        const before=d.section_repair;
        pair(panel,"Previous width",meters(before.width_m)+" · "+source[before.width_source]);
        pair(panel,"Previous lanes",before.lanes+" · "+source[before.lanes_source]);
        add(panel,"p",d.shared_section
          ? "The same road continues into a neighboring tile. Both sides use one estimate from compatible cross sections."
          : "Repeated cross sections suggest a different width and lane count. Lane dividers are illustrative.");
      }
      if (d.lanes_forward!=null || d.lanes_backward!=null)
        pair(panel,"Along / against way",(d.lanes_forward??"?")+" / "+(d.lanes_backward??"?"));
      const n=f.network;
      pair(panel,"Direction / access",n.direction+" · "+n.access);
      pair(panel,"Travel preview",n.edge_ids.some(id=>world.transport.edges.get(id).eligible)?"Included":"Withheld");
      pair(panel,"Graph",n.edge_ids.length+" edges · group "+(n.components.join(", ") || "—"));
      const samples={};
      for (const p of d.profile) samples[p[4]]=(samples[p[4]] || 0)+1;
      for (const [kind,count] of Object.entries(samples)) pair(panel,"Samples · "+kind,fmt(count));
      if (samples.supported)
        add(panel,"p","Supported samples estimate short gaps between modeled road or junction heights.");
      if (d.issues.length) add(panel,"p",d.issues.join(" · "),"note");
      const observations=world.batch?.road_observations?.[f.world_id];
      if (observations?.length) {
        add(panel,"h3","Nearby photos");
        for (const row of observations) {
          pair(panel,row.code==="road_surface"?"Surface":"Lane count",row.value+" · "+row.status);
          pair(panel,"Photo "+row.photo_id,meters(row.distance_m)+" away");
        }
        add(panel,"p","Distance alone cannot confirm that a photo shows this street. These observations leave the design unchanged.","note");
      }
    }
    if (f.kind==="railway") {
      if (RailView.enabled() && RailView.pieces(f).length) {
        for (const run of RailView.pieces(f)) {
          add(panel,"h3",run.connector?"Embankment approach":"Continuous deck · trial");
          pair(panel,"Length",meters(run.path[run.path.length-1][3]-run.path[0][3]));
          pair(panel,"Proposed pier sites",run.piers.length);
          for (const [status,label] of Object.entries(RailView.names))
            pair(panel,label+" samples",run.path.filter(p=>p[4]===status).length);
        }
        return;
      }
      for (const span of world.transport.spans.filter(s=>s.features.includes(f.index))) {
        add(panel,"h3","Proposed span · "+fmt(span.length_m)+" m");
        pair(panel,"Tracks / pier sites",span.tracks+" / "+span.piers.length);
        pair(panel,"Trial width / depth",meters(span.width_m)+" / "+meters(span.depth_m));
        for (const [name,n] of Object.entries(span.blocked)) pair(panel,"Rejected · "+name,n);
      }
    }
  }
  function update(a,b) {
    start=a;goal=b;noExample=false;component=0;
    route=b ? Roads.search(world.transport,a,b) : null;
    render();paint();
  }
  function routePanel(panel) {
    const {stats:g,turns}=world.graph;
    const buttons=add(panel,"div",null,"actions");
    action(buttons,"Example",()=>{
      const pair=Roads.example(world.transport);
      if (pair) {update(...pair);fit();}
      else {noExample=true;render();}
    },"strong");
    action(buttons,"Reverse",()=>update(goal,start)).disabled=!goal;
    action(buttons,"Clear",()=>update(null,null)).disabled=!start && !component && !noExample;
    if (g.components>1) {
      action(panel,"Show smaller groups · "+(g.components-1),()=>{
        component=component<2 || component===g.components ? 2 : component+1;
        start=goal=route=null;noExample=false;
        render();fit();
      },"plain");
    }
    if (component) {
      const nodes=world.graph.nodes.filter(n=>n.component===component);
      const count=world.graph.edges.filter(e=>e.component===component).length;
      add(panel,"h3","Group "+component+" · "+count+" edges");
      add(panel,"p",nodes.filter(n=>n.kind==="boundary").length+" boundary nodes · "+
        nodes.filter(n=>n.kind==="end").length+" interior ends. Connections may continue beyond this window.");
    } else if (route) {
      add(panel,"h2",fmt(route.length_m)+" m · "+route.path.length+" edges");
      const gaps=route.path.filter(({edge})=>edge.points.length<2 || edge.points.includes(null)).length;
      add(panel,"p",gaps ? gaps+" edges have height gaps. The dashed route follows the plan." :
        "Shortest path in this window. Select another dot to restart.");
    } else if (goal || noExample) add(panel,"p","No path found under the preview rules in this window.","note");
    else add(panel,"p",start?"Select a destination dot.":"Choose two dots or try an example. Teal marks junctions, coral marks interior ends and white marks the boundary.");
    add(panel,"h3","Street network · "+(g.length_m/1000).toFixed(2)+" km");
    pair(panel,"Edges in preview",g.eligible+" / "+g.edges);
    pair(panel,"Junctions / components",g.junctions+" / "+g.components);
    pair(panel,"Interior ends / boundary",g.ends+" / "+g.boundaries);
    pair(panel,"Grade / position conflicts",g.grade_conflicts+" / "+g.position_conflicts);
    pair(panel,"Allowed transitions",fmt(g.movements));
    pair(panel,"Turn rules applied",turns.available ? g.rules : "Unavailable");
    if (g.blocked) pair(panel,"Withheld transitions",g.blocked);
    if (turns.unresolved.length) pair(panel,"Rules for review",turns.unresolved.length);
    add(panel,"p","Connectivity check only. Unknown access is allowed. Conditional, restricted and unverified edges are excluded. Turn coverage is partial.","note");
    if (route) {
      const list=add(panel,"details");
      add(list,"summary","Inspect route edges");
      for (const {edge,reverse} of route.path) action(list,(reverse?"← ":"→ ")+featureName(world.features[edge.feature])+" · "+
        fmt(edge.length_m)+" m",()=>inspect([{id:edge.feature}]),"plain");
    }
  }
  function locate(xy) {
    [camera.x,camera.y]=xy;
    camera.scale=Math.min(canvas.clientWidth,canvas.clientHeight)/145;
    paint();
  }
  function surfacePanel(panel) {
    const d=world.roads;
    add(panel,"h3","Surfaces · "+d.ways+" ways");
    for (const [key,n] of Object.entries(d.surfaces).sort((a,b)=>b[1]-a[1])) {
      const row=add(panel,"div",null,"pair"), mark=add(row,"span");
      add(mark,"i").style.background=Roads.materials[key];
      mark.append(" "+key);
      add(row,"b",n);
    }
    add(panel,"h3","Width sources");
    for (const [key,n] of Object.entries(d.widths)) pair(panel,source[key],n);
    pair(panel,"Lane counts from tags",(d.lanes.osm||0)+(d.lanes["osm-directional"]||0));
    if (d.lanes.plateau) pair(panel,"Lane counts from section estimates",d.lanes.plateau);
    if (d.samples?.supported) pair(panel,"Supported height estimates",d.samples.supported);
    add(panel,"p","Lane dividers show a possible split. Zoom in to see them. Select a street for its sources.");
    if (review.length) action(panel,"Review streets · "+review.length,()=>{
      reviewIndex=(reviewIndex+1)%review.length;
      const f=review[reviewIndex], edge=world.transport.edges.get(f.network.edge_ids[0]);
      if (edge) locate(edge.xy[Math.floor(edge.xy.length/2)]);
      inspect([{id:f.index}]);
    });
  }
  function levelPanel(panel) {
    const d=world.roads.structures,g=world.graph.stats;
    add(panel,"h3","Level diagram");
    pair(panel,"Bridge / tunnel ways",(d.bridge||0)+" / "+(d.tunnel||0));
    pair(panel,"Ordered / review",g.separated+" / "+(g.uncertain+g.conflicts));
    add(panel,"p","OSM layers show relative order. The spacing and ramp slopes are illustrative.");
    if (!crossings.length) {add(panel,"p","No separate street crossings. Try Locate → Edobashi.");return;}
    const row=add(panel,"div",null,"actions");
    const move=i=>{
      cursor=(i+crossings.length)%crossings.length;
      const p=crossings[cursor];
      locate(world.xy([p.lon,p.lat]));render();
    };
    action(row,"←",()=>move(cursor-1)).ariaLabel="Previous road crossing";
    action(row,(cursor+1)+" / "+crossings.length+" · Focus",()=>move(cursor));
    action(row,"→",()=>move(cursor+1)).ariaLabel="Next road crossing";
    const p=crossings[cursor];
    for (const id of [p.a,p.b]) {
      const f=world.features[id];
      const row=add(panel,"div",null,"crossRoad");
      add(row,"i").style.background=id===p.a ? ink : violet;
      add(row,"b",featureName(f));
      add(panel,"p",(p.upper==null ? "Unresolved" : id===p.upper ? "Upper" : "Lower")+
        " · "+f.design.structure+" · layer "+(f.attrs.layer??"?"));
    }
    add(panel,"p","No shared connection at this point.",p.upper==null?"note":"");
    const actions=add(panel,"div",null,"actions");
    action(actions,"Inspect pair",()=>inspect([{id:p.a},{id:p.b}]));
    if (g.uncertain+g.conflicts) action(actions,"Review · "+(g.uncertain+g.conflicts),()=>{
      move(cursor<g.separated || cursor===crossings.length-1 ? g.separated : cursor+1);
    });
  }
  function render() {
    const panel=el("roadPanel");
    panel.replaceChildren();
    if (!world.transport.edges.size) {add(panel,"p","No street edges in this area.");return;}
    const tabs=add(panel,"div",null,"switch");
    for (const title of ["Route","Surface","Levels"])
      action(tabs,title,()=>change(title)).setAttribute("aria-pressed",String(pane===title));
    ({Route:routePanel,Surface:surfacePanel,Levels:levelPanel})[pane](panel);
  }

  // Draw street widths below tracks and point markers in the plan.
  function plan(ctx) {
    const diagram=levels();
    ctx.save();
    if (aerial && !diagram) ctx.globalAlpha=.28;
    if (diagram || visible("carriage")) for (const e of world.transport.ordered) {
      const d=e.design, width=Math.max(1.4,cam.scale*d.width_m);
      const path=linePath(e.xy);
      targets.push({id:e.feature,path,width});
      if (e.level) {
        ctx.strokeStyle="#fff7e7";ctx.lineWidth=width+2;ctx.stroke(path);
      }
      if (d.structure==="tunnel") ctx.setLineDash([6,4]);
      ctx.lineWidth=width;
      ctx.strokeStyle=chosen.includes(e.feature)?"#0b8b73":diagram?e.color:Roads.materials[d.surface];
      ctx.stroke(path);
      ctx.setLineDash([]);
      if (!diagram && visible("laneGuide") && d.lanes>1 && width/d.lanes>=5) {
        ctx.save();
        ctx.strokeStyle="#fffcee";ctx.lineWidth=.75;ctx.setLineDash([3*cam.scale,3*cam.scale]);
        for (let k=1;k<d.lanes;k++) ctx.stroke(linePath(Roads.offsetLine(e.xy,width*(k/d.lanes-.5)/cam.scale)));
        ctx.restore();
      }
    }
    if (visible("viaduct")) for (const s of world.transport.spans) {
      const path=linePath(s.path), width=Math.max(2,cam.scale*s.width_m);
      ctx.strokeStyle=colors.viaduct;ctx.lineWidth=width;ctx.stroke(path);
      for (const id of s.features) targets.push({id,path,width});
    }
    ctx.restore();
  }
  function stroke(ctx,points,color,width,dash=false) {
    const path=linePath(points);
    ctx.setLineDash(dash?[8,5]:[]);
    ctx.strokeStyle="white";ctx.lineWidth=width+3;ctx.stroke(path);
    ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke(path);
    ctx.setLineDash([]);
  }
  function draw(ctx) {
    const model=world.transport;
    if (!spatial && visible("viaduct") && !aerial)
      for (const s of model.spans) for (const [x,y,,,r] of s.piers)
        circle(ctx,...cam.project([x,y]).slice(0,2),Math.max(2.8,r*cam.scale),"#643515","#ffdb9a",1.5);
    if (page!=="network" || selecting) return;
    ctx.save();ctx.lineJoin=ctx.lineCap="round";
    if (levels() && crossings.length) {
      const p=crossings[cursor], center=world.xy([p.lon,p.lat]);
      for (const id of [p.a,p.b]) {
        const color=id===p.a ? ink : violet;
        let near, min=Infinity;
        for (const e of model.ordered) if (e.feature===id) {
          stroke(ctx,e.guide,color,3.3);
          for (const point of e.guide) {
            const dist=Math.hypot(point[0]-center[0],point[1]-center[1]);
            if (dist<min) {near=point;min=dist;}
          }
        }
        if (near) {
          const [x,y]=cam.project([center[0],center[1],near[2]]);
          circle(ctx,x,y,id===p.a?9:5,color,"white",1.6);
        }
      }
    } else if (pane==="Route") {
      if (component) for (const e of model.ordered) if (e.component===component) {
        const gap=e.points.length<2 || e.points.includes(null);
        stroke(ctx,gap?e.xy:e.points,violet,5,gap);
      }
      for (const n of model.nodes.values()) {
        if (component && n.component!==component) continue;
        const [x,y]=cam.project(n.xy);
        const color=n.kind==="boundary"?"white":n.kind==="end"?ink:"#00795f";
        circle(ctx,x,y,n.kind==="through"?1.8:3,color,n.kind==="boundary"?"#365b62":"white",1);
      }
      for (const {edge,reverse} of route?.path || []) {
        const gap=edge.points.length<2 || edge.points.includes(null);
        const path=gap ? edge.xy : edge.points;
        stroke(ctx,path,violet,4.5,gap);
        const i=Math.floor(path.length/2), a=cam.project(path[i-1]), b=cam.project(path[i]);
        if (edge.length_m*cam.scale>30) {
          ctx.save();ctx.translate((a[0]+b[0])/2,(a[1]+b[1])/2);
          ctx.rotate(Math.atan2(b[1]-a[1],b[0]-a[0])+(reverse?Math.PI:0));
          ctx.strokeStyle="white";ctx.lineWidth=1.8;
          ctx.beginPath();ctx.moveTo(-3,-3);ctx.lineTo(1,0);ctx.lineTo(-3,3);ctx.stroke();
          ctx.restore();
        }
      }
      for (const [id,text,color] of [[start,"A","#006b50"],[goal,"B",ink]]) if (id) {
        const [x,y]=cam.project(model.nodes.get(id).xy);
        circle(ctx,x,y,11,color,"white",2);
        ctx.font="bold 13px system-ui";ctx.textAlign="center";ctx.fillStyle="white";ctx.fillText(text,x,y+4);
      }
    }
    ctx.restore();
  }
  function click(x,y) {
    if (page!=="network" || pane!=="Route") return false;
    let best=13, selected;
    for (const n of world.transport.nodes.values()) {
      if (component && n.component!==component) continue;
      const [u,v]=cam.project(n.xy), distance=Math.hypot(x-u,y-v);
      if (distance<best) {best=distance;selected=n;}
    }
    if (!selected) return false;
    if (goal || !start || start===selected.id) update(selected.id,null);
    else update(start,selected.id);
    return true;
  }
  return {reset,levels,openLevels,describe,plan,draw,click};
})();
