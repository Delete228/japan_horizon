// SPDX-License-Identifier: GPL-3.0-only
// Geometry and reachability for the desktop preview. No coordinates are written back.
"use strict";
const Roads=(()=>{
  const materials={asphalt:"#526877",concrete:"#aca58b",paving:"#b57662",gravel:"#b58b43",
    dirt:"#995031",paved:"#7b8f94",unpaved:"#d7a953",unknown:"#aaa7b6"};
  const railColors={observed:"#08765a",restored:"#e39a22",estimated:"#cf5646"};
  function railStatus(a,b) {
    if (a==="observed" && b==="observed") return "observed";
    return [a,b].every(k=>k==="observed" || k==="restored") ? "restored" : "estimated";
  }
  const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);

  function compile(world) {
    const graph=world.graph || {nodes:[],edges:[],movements:[]};
    const nodes=new Map(), edges=new Map(), turns=new Map();
    for (const node of graph.nodes) {
      const xy=world.xy([node.lon,node.lat]);
      const z=node.z_m ?? world.relief.sample(xy);
      nodes.set(node.id,{...node,xy:[xy[0],xy[1],(z ?? world.base)-world.base],arcs:[],ports:[]});
      turns.set(node.id,new Map());
    }
    for (const [via,incoming,outgoing] of graph.movements) {
      const map=turns.get(via);
      if (!map.has(incoming)) map.set(incoming,new Set());
      map.get(incoming).add(outgoing);
    }
    for (const edge of graph.edges) {
      const f=world.features[edge.feature], d=f.design;
      const a=nodes.get(edge.a), b=nodes.get(edge.b);
      const sample=d.profile.filter(p=>p[3]>=edge.start_m && p[3]<=edge.end_m);
      const points=sample.map(p=>{
        const [x,y]=world.xy(p);
        return p[2]==null ? null : [x,y,p[2]-world.base];
      });
      // Co-locate the ends of compatible, measured approaches. Keep gaps and
      // terrain estimates separate from the original PLATEAU observations.
      for (const [node,i] of [[a,0],[b,points.length-1]]) {
        const p=points[i];
        if (!p || distance(p,node.xy)>.02) continue;
        if (node.z_m!=null && sample[i][4]==="modeled" && Math.abs(p[2]-node.xy[2])<=.5)
          p[2]=node.xy[2];
        node.ports.push({z:p[2],feature:f.index,width:d.width_m});
      }
      const xy=edge.path.map(p=>world.xy(p).slice(0,2));
      const item={...edge,xy,points,design:d};
      edges.set(edge.id,item);
      if (edge.eligible) {
        if (edge.direction!=="reverse") a.arcs.push({edge:item,to:b});
        if (edge.direction!=="forward") b.arcs.push({edge:item,to:a});
      }
    }
    // Parallel display planes for the stand-alone level diagram only.
    // Rank layers so an unusually large OSM value cannot stretch the model.
    const order=new Set([0]);
    for (const e of edges.values()) {
      const raw=world.features[e.feature].attrs.layer;
      e.level=/^-?\d{1,6}$/.test(raw) ? Number(raw) :
        e.design.structure==="bridge" ? 1 : e.design.structure==="tunnel" ? -1 : 0;
      order.add(e.level);
    }
    const levels=[...order].sort((a,b)=>a-b);
    const ordered=[...edges.values()].sort((a,b)=>a.level-b.level);
    for (const e of ordered) {
      const plane=12*(levels.indexOf(e.level)-levels.indexOf(0));
      e.color=e.level<0 ? "#8463aa" : e.level===0 ? "#7a8f96" :
        ["#cb6828","#16776a","#2e5d94"][(plane/12-1)%3];
      for (const id of [e.a,e.b]) {
        const n=nodes.get(id);
        if (n.plane==null || Math.abs(plane)<Math.abs(n.plane)) n.plane=plane;
      }
      e.plane=plane;
    }
    for (const e of ordered) {
      const left=nodes.get(e.a).plane, right=nodes.get(e.b).plane;
      e.guide=[];
      let s=0;
      for (let i=1;i<e.xy.length;i++) {
        const a=e.xy[i-1], b=e.xy[i], len=distance(a,b);
        const count=Math.max(1,Math.ceil(len/5));
        for (let j=i===1?0:1;j<=count;j++) {
          const t=j/count, offset=s+t*len, ramp=Math.max(.001,Math.min(25,e.length_m/2));
          const z=e.plane+(left-e.plane)*Math.max(0,1-offset/ramp)
            +(right-e.plane)*Math.max(0,Math.min(1,1-(e.length_m-offset)/ramp));
          e.guide.push([a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1]),z]);
        }
        s+=len;
      }
    }
    const localSpan=s=>({...s,
      path:s.path.map(([lon,lat,z,...metadata])=>{
        const [x,y]=world.xy([lon,lat]);
        return [x,y,Number.isFinite(z)?z-world.base:null,...metadata];
      }),
      piers:(s.piers || []).map(([lon,lat,foot,cap,r])=>{
        const [x,y]=world.xy([lon,lat]);
        return [x,y,foot-world.base,cap-world.base,r];
      })});
    const spans=(world.viaducts?.spans || []).map(localSpan);
    const rebuilt=(world.reconstruction?.runs || []).map(localSpan);
    return {nodes,edges,turns,spans,ordered,rebuilt};
  }

  // Dijkstra over (junction, incoming edge). Arriving at one node on two
  // different approaches can give entirely different permitted continuations.
  function search(model,start,goal) {
    const origin=model.nodes.get(start);
    if (!origin) return null;
    const queue=[], best=new Map(), reached=new Map();
    function push(row) {
      let i=queue.length;
      while (i && queue[(i-1)>>1].cost>row.cost) {
        queue[i]=queue[(i-1)>>1];
        i=(i-1)>>1;
      }
      queue[i]=row;
    }
    function pop() {
      const root=queue[0], last=queue.pop();
      if (!queue.length) return root;
      let i=0;
      while (i*2+1<queue.length) {
        let j=i*2+1;
        if (j+1<queue.length && queue[j+1].cost<queue[j].cost) j++;
        if (queue[j].cost>=last.cost) break;
        queue[i]=queue[j];i=j;
      }
      queue[i]=last;
      return root;
    }
    push({node:origin,edge:null,cost:0});
    while (queue.length) {
      const state=pop(), {node,edge,cost}=state;
      if (edge && cost>best.get(state.key)) continue;
      if (!reached.has(node.id)) reached.set(node.id,state);
      if (node.id===goal) {
        const path=[];
        for (let row=state;row.edge;row=row.prev)
          path.unshift({edge:row.edge,reverse:row.edge.b!==row.node.id});
        return {path,length_m:cost,start,goal};
      }
      const allowed=edge && model.turns.get(node.id)?.get(edge.id);
      for (const arc of node.arcs) {
        if (edge && !allowed?.has(arc.edge.id)) continue;
        const key=arc.to.id+"|"+arc.edge.id, next=cost+arc.edge.length_m;
        if (next>=(best.get(key) ?? Infinity)) continue;
        best.set(key,next);
        push({node:arc.to,edge:arc.edge,cost:next,key,prev:state});
      }
    }
    return goal==null ? reached : null;
  }

  function example(model) {
    const candidates=[...model.nodes.values()].filter(n=>n.arcs.length);
    if (!candidates.length) return null;
    // Favor a continuous crossing or ramp when available.
    const score=e=>e.design.class==="ramp"?3:e.design.structure==="bridge"?2:0;
    const starts=candidates.filter(n=>n.kind==="boundary" || n.kind==="end");
    const ranked=(starts.length ? starts : candidates).sort((a,b)=>a.id.localeCompare(b.id,"en"));
    let result, value=-1;
    for (const n of ranked.slice(0,32)) {
      const reached=search(model,n.id);
      for (const dest of reached.values()) {
        if (!dest.edge || dest.cost<20) continue;
        let priority=0;
        for (let s=dest;s.edge;s=s.prev) priority=Math.max(priority,score(s.edge));
        const weight=priority*10000+dest.cost;
        if (weight>value) {value=weight;result=[n.id,dest.node.id];}
      }
    }
    return result;
  }

  // Unit miter vector at each station. Clamp sharp turns and drop zero chords.
  function offsets(path) {
    const normals=path.slice(1).map((b,i)=>{
      const a=path[i], length=distance(a,b);
      return length<1e-5 ? null : [(a[1]-b[1])/length,(b[0]-a[0])/length];
    });
    return path.map((p,i)=>{
      const u=normals[i-1], v=normals[i];
      if (!u || !v) return u || v || [0,0];
      const dot=u[0]*v[0]+u[1]*v[1];
      if (dot<-.7) return v;
      return [(u[0]+v[0])/(1+dot),(u[1]+v[1])/(1+dot)];
    });
  }

  // Each end faces out from its node. Share a miter between adjoining runs
  // regardless of way orientation. A plan crossing alone cannot join them.
  function railSegments(runs) {
    const nodes=new Map(), segments=[], bevels=[];
    function end(p,n,run,status,length) {
      const key=p[5]==null ? p : JSON.stringify([p[5],p[0],p[1],p[2]]);
      if (!nodes.has(key)) nodes.set(key,[]);
      const item={p,n,run,status,length,cap:false};
      nodes.get(key).push(item);
      return item;
    }
    for (const run of runs) {
      for (let i=1;i<run.path.length;i++) {
        const a=run.path[i-1], b=run.path[i], len=distance(a,b);
        if (!(len>1e-5) || !Number.isFinite(a[2]) || !Number.isFinite(b[2])) continue;
        const x=(a[1]-b[1])/len, y=(b[0]-a[0])/len, status=railStatus(a[4],b[4]);
        segments.push([end(a,[x,y],run,status,len),end(b,[-x,-y],run,status,len)]);
      }
    }
    const angle=e=>Math.atan2(e.n[1],e.n[0]);
    for (const ends of nodes.values()) {
      if (ends.length===1) {ends[0].cap=true;continue;}
      if (ends.length===2) {
        const [a,b]=ends, u=a.n, v=b.n, dot=u[0]*v[0]+u[1]*v[1];
        // Limit the reach to half the shorter chord so neighboring joins
        // cannot fold a short strip back on itself.
        const reach=a.run.width_m*Math.abs(u[0]*v[1]-u[1]*v[0]);
        if (dot<=0 && reach<Math.min(a.length,b.length)*(1-dot)) {
          a.n=[(u[0]-v[0])/(1-dot),(u[1]-v[1])/(1-dot)];
          b.n=[-a.n[0],-a.n[1]];
          continue;
        }
      }
      // At a fork or a tight bend, fill just the outside wedge. A full disc
      // would obscure the adjacent status colors with overlapping faces.
      ends.sort((a,b)=>angle(a)-angle(b));
      for (let i=0;i<ends.length;i++) {
        const a=ends[i], b=ends[(i+1)%ends.length];
        const arc=angle(b)-angle(a)+(i===ends.length-1 ? Math.PI : -Math.PI);
        if (arc>1e-7) bevels.push({a,b,arc});
      }
    }
    return {segments,bevels};
  }

  function geometry(world,paint) {
    const groups=new Map(), proxies=new Map(), model=world.transport;
    const coverage=world.studioCoverage;
    let buffer, index, target;
    function start(key,id,replaced=false) {
      target=replaced ? proxies : groups;
      if (!target.has(key)) target.set(key,[]);
      buffer=target.get(key);index=id;
    }
    function tri(a,b,c,color) {
      for (const p of [a,b,c]) buffer.push(...p,...color,index);
    }
    function quad(a,b,c,d,color) {
      tri(a,b,c,color);tri(a,c,d,color);
    }
    function disc([x,y,z],r,color,low=null) {
      const at=(i,h)=>[x+r*Math.cos(i*Math.PI/6),y+r*Math.sin(i*Math.PI/6),h];
      for (let i=0;i<12;i++) {
        const a=at(i,z), b=at(i+1,z);
        tri([x,y,z],a,b,color);
        if (low!=null) quad(a,b,at(i+1,low),at(i,low),color.map(v=>v*(.74+.18*Math.cos(i*Math.PI/6))));
      }
    }
    function strip(path,width,depth,color,lanes,rails=false,ends=null) {
      if (path.length<2) return;
      const normals=ends ? [ends[0].n,ends[1].n.map(v=>-v)] : offsets(path), half=width/2;
      const at=(i,u,h=0)=>[path[i][0]+normals[i][0]*u,path[i][1]+normals[i][1]*u,path[i][2]+h];
      const side=color.map(v=>v*.65), dark=color.map(v=>v*.45);
      let along=0;
      for (let j=1;j<path.length;j++) {
        const i=j-1, len=distance(path[i],path[j]);
        if (len<1e-5) continue;
        const a=at(i,half), b=at(i,-half), c=at(j,-half), d=at(j,half);
        quad(a,b,c,d,color);
        if (depth) {
          const p=at(i,half,-depth), q=at(i,-half,-depth), r=at(j,-half,-depth), s=at(j,half,-depth);
          quad(a,d,s,p,side);quad(b,c,r,q,side);quad(p,s,r,q,dark);
          if (!i && (!ends || ends[0].cap)) quad(a,p,q,b,side);
          if (j===path.length-1 && (!ends || ends[1].cap)) quad(d,c,r,s,side);
        }
        if (rails) {
          for (const sign of [-1,1]) {
            const u=sign*(half-.12);
            quad(at(i,u),at(j,u),at(j,u,.38),at(i,u,.38),side);
            if (ends) {
              const rim=sign*half;
              quad(at(i,rim),at(j,rim),at(j,rim,.38),at(i,rim,.38),side);
              quad(at(i,u,.38),at(j,u,.38),at(j,rim,.38),at(i,rim,.38),color);
              // Schematic rail lines. Use a single plausible gauge in millimeters
              // when supplied. The small drawing offset has no survey meaning.
              const gauge=Number(world.features[index].attrs.gauge);
              const track=sign*(gauge>=600 && gauge<=2000 ? gauge/2000 : .54);
              quad(at(i,track+.045,.04),at(i,track-.045,.04),
                   at(j,track-.045,.04),at(j,track+.045,.04),[.89,.89,.82]);
            }
          }
        } else if (Math.floor(along/3)%2===0) {
          const previous=buffer;
          if (lanes>1 && buffer===target.get("carriage")) start("laneGuide",index,target===proxies);
          for (let lane=1;lane<lanes;lane++) {
            const u=half-width*lane/lanes;
            quad(at(i,u+.06,.035),at(i,u-.06,.035),at(j,u-.06,.035),at(j,u+.06,.035),[.96,.95,.85]);
          }
          buffer=previous;
        }
        along+=len;
      }
    }
    for (const edge of model.edges.values()) {
      const d=edge.design, color=paint(materials[d.surface] || materials.unknown);
      start("roadGuide",edge.feature);
      strip(edge.guide,d.width_m,edge.level ? 1 : 0,paint(edge.color),d.lanes);
      start("carriage",edge.feature,coverage?.road.has(edge.feature));
      let run=[];
      for (const p of edge.points.concat([null])) {
        if (p) run.push(p);
        else {
          strip(run,d.width_m,d.structure==="bridge" ? .75 : 0,color,d.lanes);
          run=[];
        }
      }
    }
    for (const n of model.nodes.values()) {
      if (n.ports.length<2 || n.grade_conflict || n.position_conflict) continue;
      const p=n.ports.reduce((a,b)=>a.width>b.width?a:b);
      if (n.ports.some(port=>Math.abs(port.z-p.z)>.02)) continue;
      // Keep a shared junction fill unless one scene owns every approach.
      const owner=coverage?.road.get(p.feature);
      start("carriage",p.feature,owner && n.ports.every(port=>coverage.road.get(port.feature)===owner));
      disc([n.xy[0],n.xy[1],p.z],p.width/2,paint(materials[world.features[p.feature].design.surface]));
    }
    for (const span of model.spans) {
      start("viaduct",span.features[0]);
      strip(span.path,span.width_m,span.depth_m,paint("#ba7750"),0,true);
      for (const [x,y,bottom,top,r] of span.piers) disc([x,y,top],r,paint("#b6a899"),bottom);
    }
    const {segments,bevels}=railSegments(model.rebuilt);
    for (const [a,b] of segments) {
      const {feature,width_m,depth_m}=a.run;
      start("rebuilt",feature,coverage?.rail.has(a.run));
      strip([a.p,b.p],width_m,depth_m,paint(railColors[a.status]),0,true,[a,b]);
    }
    for (const {a,b,arc} of bevels) {
      const owner=coverage?.rail.get(a.run);
      start("rebuilt",a.run.feature,owner && coverage.rail.get(b.run)===owner);
      const [x,y,z]=a.p, radius=a.run.width_m/2, low=z-a.run.depth_m;
      const color=paint(railColors[railStatus(a.status,b.status)]);
      const count=Math.ceil(arc/(Math.PI/6)), angle=Math.atan2(a.n[1],a.n[0]);
      const rim=(k,h)=>[x+radius*Math.cos(angle+arc*k/count),y+radius*Math.sin(angle+arc*k/count),h];
      for (let k=0;k<count;k++) {
        tri([x,y,z],rim(k,z),rim(k+1,z),color);
        tri([x,y,low],rim(k+1,low),rim(k,low),color.map(v=>v*.45));
        quad(rim(k,z),rim(k+1,z),rim(k+1,low),rim(k,low),color.map(v=>v*.65));
      }
    }
    for (const run of model.rebuilt) {
      start("rebuilt",run.feature,coverage?.rail.has(run));
      for (const [x,y,bottom,top,r] of run.piers) disc([x,y,top],r,paint("#b6a899"),bottom);
    }
    // Preserve the complete reconstruction for source, profile and network comparisons.
    const result=[...groups].map(([layer,values])=>({layer,vertices:new Float32Array(values)}));
    for (const [layer,values] of proxies)
      result.push({layer,proxy:true,vertices:new Float32Array(values)});
    return result;
  }
  function offsetLine(path,offset) {
    return offsets(path).map(([nx,ny],i)=>[path[i][0]+offset*nx,path[i][1]+offset*ny]);
  }
  return {compile,materials,search,example,geometry,offsetLine,railColors,railStatus};
})();
if (typeof module!=="undefined") module.exports=Roads;
