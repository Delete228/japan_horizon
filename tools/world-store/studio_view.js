// SPDX-License-Identifier: GPL-3.0-only
// Fetch only a small block around the requested building or structure. Keep complete spans together.
"use strict";
const StudioView=(()=>{
  async function asset(kind,digest,signal) {
    const response=await fetch("/api/studio",{method:"POST",signal,headers:{"Content-Type":"application/json",
      "X-World-Viewer":"1"},body:JSON.stringify({kind,digest})});
    if (!response.ok) throw Error("Cannot load a stored Studio asset.");
    return kind==="png" ? createImageBitmap(await response.blob()) : response.arrayBuffer();
  }

  const anchor=row=>row.scene ? row.anchor : row.record.anchor_m;
  const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);

  function nearest(world,index,center,limit) {
    const dist=row=>distance(world.xy(index.generated[row.owner].origin),anchor(center));
    const rows=world.environment.buildings.filter(r=>r.record && index.generated[r.owner] && r!==center);
    rows.sort((a,b)=>dist(a)-dist(b) || a.feature-b.feature);
    return center.scene ? rows.filter(r=>dist(r)<150).slice(0,limit) : [center,...rows.slice(0,limit-1)];
  }

  // A long carrier can cross several streets. Use only the verified source pairs
  // owned by this scene in this window. Reference elevations are not headroom.
  function underpasses(world,entry) {
    const local=entry.coverage?.[world.window];
    if (!local?.rail?.length || !local.road?.length) return [];
    const network=world.reconstruction;
    const tracks=new Set(local.rail.map(i=>network?.runs[i]?.feature));
    const result=[];
    for (const check of network?.checks || []) {
      const p=world.crossings[check.crossing];
      if (p?.kind!=="elevated" || !tracks.has(p.a) || !local.road.includes(p.b) ||
          check.upper!=="a" || check.order!=="ordered" ||
          !["observed","restored"].includes(check.a?.status)) continue;
      const top=check.a.z_m, bottom=p.evidence?.road_z_m;
      if (!Number.isFinite(top) || !Number.isFinite(bottom)) continue;
      const point=world.xy([p.lon,p.lat,(top+bottom)/2]);
      const track=network.runs[local.rail.find(i=>network.runs[i].feature===p.a)].path;
      let angle=0, closest=Infinity;
      for (let i=1;i<track.length;i++) {
        const a=world.xy(track[i-1]), b=world.xy(track[i]);
        const length=distance(a,b);
        if (!length) continue;
        const error=distance(point,a)+distance(point,b)-length;
        if (error<closest) {closest=error;angle=Math.atan2(b[1]-a[1],b[0]-a[0]);}
      }
      result.push({point,angle,top,bottom,status:check.a.status});
    }
    return result.sort((a,b)=>distance(a.point,[0,0])-distance(b.point,[0,0]));
  }

  // The generated bounds stay fixed while comparing an edited scene with the original.
  function places(world) {
    const index=world.batch.studio;
    return Object.entries(index.scenes || {}).map(([scene,entry])=>{
      const bounds=entry.bounds.map(world.xy);
      const anchor=bounds[0].map((p,i)=>(p+bounds[1][i])/2);
      const types=new Set(Object.values(entry.objects).map(child=>child.generator));
      const rail=types.has("rail_v1"), road=types.has("road_v1");
      const track=types.has("bridge_v1")?"Rail viaduct":"Rail approach";
      const title=rail && road?"Rail and street":rail?track:road?"Road bridge":"Structure";
      const edit=index.authoredScenes?.[scene];
      return {scene,anchor,bounds,title,passages:underpasses(world,entry),crossing:rail && road,edited:!!edit,
        warnings:(edit?.checks ?? entry.checks ?? []).length};
    }).sort((a,b)=>Number(b.edited)-Number(a.edited) || Number(b.crossing)-Number(a.crossing)
      || a.warnings-b.warnings || distance(a.anchor,[0,0])-distance(b.anchor,[0,0])
      || a.scene.localeCompare(b.scene,"en"));
  }

  async function load(world,center,lod,authored,signal,gpu) {
    const index=world.batch.studio, textures=new Map(), groups=[], ids=new Set(), scenes=new Set();
    const limit=gpu ? {near:12,mid:24,far:48}[lod] : 1;
    const rows=nearest(world,index,center,limit);
    const coverage={rail:new Map(),road:new Map()};
    const features=new Map((world.features || []).map(f=>[f.world_id,f]));
    let triangles=0, changes=0;
    const close=()=>{for (const bitmap of textures.values()) bitmap.close();};

    async function decode(model,feature,scale) {
      const record={anchor_m:world.xy(model.origin),yaw_deg:model.yaw};
      return StudioMesh.decode(await asset("glb",model[lod],signal),record,world.base,feature,scale);
    }
    async function append(decoded) {
      const count=decoded.reduce((n,g)=>n+g.vertices.length/21,0);
      if (triangles && triangles+count>180000) return false;
      triangles+=count;
      for (const group of decoded) {
        if (gpu && group.material!=="SOLID") {
          const digest=index.textures[group.material];
          if (!textures.has(digest)) textures.set(digest,await asset("png",digest,signal));
          group.image=textures.get(digest);
        }
        groups.push(group);
      }
      return true;
    }
    async function building(row) {
      const edit=authored && index.authored[row.owner];
      if (!await append(await decode(edit || index.generated[row.owner],row.feature))) return false;
      ids.add(row.feature);
      if (edit) changes++;
      return true;
    }
    async function structure(id) {
      const base=index.scenes[id], edit=authored && index.authoredScenes?.[id];
      const entry=edit || base, decoded=[];
      // The geographic origin is already in the viewing frame. Rescale only local
      // offsets when the source grid and viewing window have different horizontal scales.
      const scale=entry.meters_per_degree?.map((m,i)=>world.metersPerDegree[i]/m);
      const rail=Object.values(entry.objects).some(m=>m.generator==="rail_v1");
      for (const [key,model] of Object.entries(entry.objects)) {
        const uid=entry.child_sources?.[key], source=uid && features.get(uid);
        // A span can continue into a neighboring tile. As with terrain, leave unbound parts unpickable.
        const parts=await decode(model,source?.index ?? -2,scale);
        const layer=source?.kind==="railway" || model.generator==="rail_v1" || (rail && model.generator==="bridge_v1")
          ? "rebuilt" : "carriage";
        for (const part of parts) decoded.push(Object.assign(part,{scene:id,layer}));
      }
      if (!decoded.length || !await append(decoded)) return false;
      const local=base.coverage?.[world.window];
      function claim(owners,key) {
        if (key==null || owners.has(key)) throw Error("Invalid or duplicate Studio coverage.");
        owners.set(key,id);
      }
      for (const i of local?.rail || []) claim(coverage.rail,world.transport.rebuilt[i]);
      for (const i of local?.road || []) claim(coverage.road,i);
      scenes.add(id);
      if (edit) changes++;
      return true;
    }

    try {
      if (!center.scene) await building(rows.shift());
      const dist=place=>distance(place.anchor,anchor(center));
      const nearby=places(world).filter(p=>p.scene!==center.scene && dist(p)<150);
      nearby.sort((a,b)=>dist(a)-dist(b));
      if (center.scene && !await structure(center.scene)) throw Error("No mesh in this scene.");
      for (const p of nearby) {
        if (scenes.size>=limit || !await structure(p.scene)) break;
      }
      for (const row of rows) if (!await building(row)) break;
      return {center,lod,authored,groups,ids,scenes,coverage,triangles,changes,close};
    } catch (error) {
      close();
      throw error;
    }
  }
  return {load,nearest,places};
})();
if (typeof module!=="undefined") module.exports=StudioView;
