// SPDX-License-Identifier: GPL-3.0-only
// The static, interleaved triangles emitted by Building Studio mesh.glb_bytes.
"use strict";
const StudioMesh=(()=>{
  function check(ok) {
    if (!ok) throw new Error("Invalid Building Studio mesh");
  }

  function parse(buffer) {
    check(buffer instanceof ArrayBuffer && buffer.byteLength>=28 && buffer.byteLength<=16*1024*1024);
    const view=new DataView(buffer), uint=i=>view.getUint32(i,true);
    const end=20+uint(12);
    check(uint(0)===0x46546c67 && uint(4)===2 && uint(8)===buffer.byteLength &&
      uint(16)===0x4e4f534a && end%4===0 && end+8<=buffer.byteLength &&
      uint(end+4)===0x004e4942 && uint(end)===buffer.byteLength-end-8);
    const doc=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(new Uint8Array(buffer,20,end-20)));
    check(doc.asset?.version==="2.0" && doc.asset.generator==="Japan Horizon building kit v1" &&
      doc.buffers?.length===1 && doc.buffers[0].byteLength===uint(end) && !("uri" in doc.buffers[0]) &&
      doc.scene===0 && doc.scenes?.length===1 && doc.scenes[0].nodes?.length===1 &&
      doc.scenes[0].nodes[0]===0 && doc.nodes?.length===1 && doc.nodes[0].mesh===0 &&
      Object.keys(doc.nodes[0]).length===1 && doc.meshes?.length===1 &&
      !doc.extensionsRequired && !doc.animations && !doc.skins && !doc.images && !doc.textures);
    const groups=doc.meshes[0].primitives;
    check(Array.isArray(groups) && groups.length>0 && groups.length===doc.materials?.length &&
      groups.length===doc.bufferViews?.length && groups.length*2===doc.accessors?.length);
    return {doc,groups,data:new DataView(buffer,end+8)};
  }

  function srgb(v) {
    return v<=.0031308?12.92*v:1.055*Math.pow(v,1/2.4)-.055;
  }

  function shade(vertices,i,tint) {
    const dx=vertices[i+7]-vertices[i], dy=vertices[i+8]-vertices[i+1], dz=vertices[i+9]-vertices[i+2];
    const ux=vertices[i+14]-vertices[i], uy=vertices[i+15]-vertices[i+1], uz=vertices[i+16]-vertices[i+2];
    const x=dy*uz-dz*uy, y=dz*ux-dx*uz, z=dx*uy-dy*ux;
    const light=.82+(.06*x-.15*y+.3*z)/(Math.hypot(x,y,z)||1);
    for (let j=i;j<i+21;j+=7) {
      vertices[j+3]=tint[0]*light;
      vertices[j+4]=tint[1]*light;
      vertices[j+5]=tint[2]*light;
    }
  }

  function decode(buffer,record,worldBase,featureIndex,[eastScale,northScale]=[1,1]) {
    const {doc,groups,data}=parse(buffer);
    const [east,north,up]=record.anchor_m, angle=record.yaw_deg*Math.PI/180;
    check([east,north,up,worldBase,angle,eastScale,northScale].every(Number.isFinite) &&
      eastScale>0 && northScale>0 &&
      Number.isInteger(featureIndex) && (featureIndex===-2 || featureIndex>=0) && featureIndex<2**24);
    const c=Math.cos(angle), s=Math.sin(angle);
    let offset=0;
    const meshes=groups.map((group,i)=>{
      const view=doc.bufferViews[i], pos=doc.accessors[i*2], tex=doc.accessors[i*2+1];
      const mat=doc.materials[i], material=mat.name, rgba=mat.pbrMetallicRoughness.baseColorFactor;
      check(group.material===i && group.attributes.POSITION===2*i && group.attributes.TEXCOORD_0===2*i+1 &&
        (group.mode??4)===4 && !("indices" in group) && !group.targets && !group.extensions &&
        typeof material==="string" && /^[a-zA-Z][a-zA-Z0-9_]{0,62}$/.test(material) &&
        (mat.alphaMode??"OPAQUE")==="OPAQUE" && Array.isArray(rgba) && rgba.length===4 && rgba[3]===1 &&
        rgba.every(v=>Number.isFinite(v) && v>=0 && v<=1));
      const count=pos.count;
      check(Number.isInteger(count) && count>0 && count%3===0 && view.buffer===0 && view.byteStride===20 &&
        view.byteOffset===offset && view.byteLength===count*20 && offset+view.byteLength<=data.byteLength &&
        pos.type==="VEC3" && (pos.byteOffset??0)===0 && tex.type==="VEC2" && tex.byteOffset===12 &&
        [pos,tex].every(a=>a.count===count && a.bufferView===i && a.componentType===5126 &&
          !a.sparse && !a.normalized));
      const tint=rgba.map(srgb), vertices=new Float32Array(count*7), uv=new Float32Array(count*2);
      for (let j=0;j<count;j++,offset+=20) {
        const x=data.getFloat32(offset,true), y=data.getFloat32(offset+4,true), z=data.getFloat32(offset+8,true);
        const k=7*j;
        // Studio GLB axes are right, up and negative depth. Yaw is clockwise.
        vertices[k]=east+(x*c-z*s)*eastScale;
        vertices[k+1]=north-(x*s+z*c)*northScale;
        vertices[k+2]=up+y-worldBase;
        vertices[k+6]=featureIndex;
        uv[j*2]=data.getFloat32(offset+12,true);
        uv[j*2+1]=data.getFloat32(offset+16,true);
        if (j%3===2) shade(vertices,k-14,tint);
      }
      check(vertices.every(Number.isFinite) && uv.every(Number.isFinite));
      return {layer:"architecture",studio:true,vertices,uv,material};
    });
    check(offset===data.byteLength);
    return meshes;
  }
  return {decode};
})();
if (typeof module!=="undefined") module.exports=StudioMesh;
