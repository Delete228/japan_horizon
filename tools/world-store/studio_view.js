// SPDX-License-Identifier: GPL-3.0-only
// Fetch only a small block around the requested building. No executable Studio code on the server.
"use strict";
const StudioView=(()=>{
  async function asset(kind,digest,signal) {
    const response=await fetch("/api/studio",{method:"POST",signal,headers:{"Content-Type":"application/json",
      "X-World-Viewer":"1"},body:JSON.stringify({kind,digest})});
    if (!response.ok) throw Error("Cannot load a stored Studio asset.");
    return kind==="png" ? createImageBitmap(await response.blob()) : response.arrayBuffer();
  }

  function nearest(world,index,center,limit) {
    const distance=row=>Math.hypot(...row.record.anchor_m.slice(0,2).map((v,i)=>v-center.record.anchor_m[i]));
    const rows=world.environment.buildings.filter(r=>r.record && index.generated[r.owner] && r!==center);
    rows.sort((a,b)=>distance(a)-distance(b) || a.feature-b.feature);
    return [center,...rows.slice(0,limit-1)];
  }

  async function load(world,center,lod,authored,signal,gpu) {
    const index=world.batch.studio, textures=new Map(), groups=[], ids=new Set();
    const rows=nearest(world,index,center,gpu ? {near:12,mid:24,far:48}[lod] : 1);
    let triangles=0, changes=0;
    try {
      for (const row of rows) {
        const edit=authored && index.authored[row.owner];
        const model=edit || index.generated[row.owner];
        const record={anchor_m:world.xy(model.origin),yaw_deg:model.yaw};
        const glb=await asset("glb",model[lod],signal);
        const decoded=StudioMesh.decode(glb,record,world.base,row.feature);
        const count=decoded.reduce((n,g)=>n+g.vertices.length/21,0);
        if (triangles && triangles+count>180000) break;
        triangles+=count;
        for (const group of decoded) {
          if (gpu && group.material!=="SOLID") {
            const digest=index.textures[group.material];
            if (!textures.has(digest)) textures.set(digest,await asset("png",digest,signal));
            group.image=textures.get(digest);
          }
          groups.push(group);
        }
        ids.add(row.feature);
        if (edit) changes++;
      }
      return {center,lod,authored,groups,ids,triangles,changes,
        close(){for (const bitmap of textures.values()) bitmap.close();}};
    } catch (error) {
      for (const bitmap of textures.values()) bitmap.close();
      throw error;
    }
  }
  return {load,nearest};
})();
if (typeof module!=="undefined") module.exports=StudioView;
