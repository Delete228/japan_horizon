// SPDX-License-Identifier: GPL-3.0-only
// Local east/north/up in meters. The map and the orthographic camera share a target.
"use strict";

const makeRelief = typeof module !== "undefined" ? require("./terrain.js").relief : relief;
const roadTools = typeof module !== "undefined" ? require("./roads.js") : Roads;
const colors = {
  rebuilt:"#e39a22",carriage:"#526877",viaduct:"#ba7750",
  tree:"#428460", vegetation:"#8cbb82", field:"#cfb369", parcel:"#9e5c91", terrain:"#a3b994",
  photo:"#2554ab", place:"#ba6549", outline:"#795c45", bands:"#007456", heights:"#2564a4",
  building: "#c8cdc5", water: "#81bcce", road: "#fffefa", street: "#c5b8a0",
  bridge: "#d89d40", elevated: "#c9492c", railway: "#755141", tunnel: "#8161a2",
  station: "#175947", furniture: "#5f8772", corridor: "#5481a4", candidate: "#158573"
};
const clamp = (x, lo, hi) => Math.min(hi, Math.max(lo, x));
const mid = (a, b) => (a + b) / 2;
const radians = degrees => degrees * Math.PI / 180;
const tag = value => value && !["false", "no", "0"].includes(value);

function layerOf({kind, attrs}) {
  if (kind === "railway") return tag(attrs.tunnel) ? "tunnel" : tag(attrs.bridge) ? "elevated" : kind;
  if (kind === "stop") return "corridor";
  return kind === "crossing" ? "station" : kind;
}

function coverColor(f) {
  if (f.attrs.land_type==="paddy" || f.attrs.crop==="rice") return "#79b49d";
  if (f.attrs.leaf_type==="needleleaved") return "#39785f";
  if (f.attrs.leaf_cycle==="deciduous") return "#a3bc60";
  return colors[f.layer];
}

function prepare(data) {
  const [w,s,e,n] = data.bbox;
  const lon = mid(w,e), lat = mid(s,n), mx = 111320 * Math.cos(radians(lat));
  const xy = ([x,y,z]) => [(x - lon) * mx, (y - lat) * 110950, z];
  const geo = ([x,y]) => [lon + x / mx, lat + y / 110950];
  const [rx,ry] = xy([e,n]);
  const bases = [];
  data.features.forEach((f,i) => {
    f.index = i;
    f.layer = layerOf(f);
    f.lines = f.paths.map(path => path.map(xy));
    f.faces = {};
    for (const [role, rings] of Object.entries(f.surfaces || {})) {
      f.faces[role] = rings.map(r => r.slice(0,3).map(xy));
    }
    if (f.layer === "building" && f.attrs.z_min_m != null) bases.push(f.attrs.z_min_m);
  });
  if (!bases.length && data.terrain?.z_m)
    for (const value of data.terrain.z_m) if (Number.isFinite(value)) bases.push(value);
  bases.sort((a,b) => a-b);
  const base = bases[Math.floor(bases.length / 2)] ?? 0;
  data.crossings.forEach(p => { p.xy = xy([p.lon,p.lat]); });
  const upper=upperGuides(data);
  const world={...data, xy, geo, rx, ry, base, upper, metersPerDegree:[mx,110950]};
  world.relief=makeRelief(world);
  world.transport=roadTools.compile(world);
  return world;
}

// Two schematic guide planes keep overlapping viaducts legible. Compare
// relative order only where the two elevated centerlines actually cross.
function upperGuides({features,crossings}) {
  const ends=new Map(), upper=new Set(), lower=new Set();
  function endpoints(f) {
    return f.paths.flatMap(path=>[path[0],path[path.length-1]]).map(p=>p.join(","));
  }
  for (const f of features) {
    if (f.layer!=="elevated" || !f.attrs.name) continue;
    for (const key of endpoints(f)) {
      if (!ends.has(key)) ends.set(key,[]);
      ends.get(key).push(f);
    }
  }
  for (const p of crossings) {
    if (p.kind!=="tracks") continue;
    const a=features[p.a], b=features[p.b];
    if (![a,b].every(f=>f.layer==="elevated" && /^-?\d+$/.test(f.attrs.layer))) continue;
    const delta=Number(a.attrs.layer)-Number(b.attrs.layer);
    if (!delta) continue;
    upper.add(delta>0 ? a : b);
    lower.add(delta>0 ? b : a);
  }
  // Extend only along unambiguous same-name continuations. Leave conflicts
  // on the default plane. No display offset enters the sampled elevations.
  for (const f of lower) upper.delete(f);
  for (const f of upper) {
    if (!f.attrs.name) continue;
    for (const key of endpoints(f)) {
      const neighbors=ends.get(key).filter(g=>g!==f && g.attrs.name===f.attrs.name);
      if (neighbors.length===1 && !lower.has(neighbors[0])) upper.add(neighbors[0]);
    }
  }
  return upper;
}

function view(camera, width, height) {
  const {x,y,scale,yaw,pitch,stretch} = camera;
  const a = Math.cos(yaw), b = Math.sin(yaw), c = Math.sin(pitch), d = Math.cos(pitch);
  const right = [a,b,0], up = [-b*c,a*c,d*stretch], front = [b*d,-a*d,c*stretch];
  const project = ([u,v,z=0]) => {
    const east = u-x, north = v-y;
    return [width/2 + (a*east+b*north)*scale,
      height/2 - (up[0]*east+up[1]*north+up[2]*z)*scale,
      front[0]*east+front[1]*north+front[2]*z];
  };
  const ground = (sx,sy) => {
    const u = (sx-width/2)/scale, v = (height/2-sy)/scale/c;
    return [x + a*u - b*v, y + b*u + a*v];
  };
  return {right,up,front,x,y,width,height,project,ground,scale};
}

function cross(a,b,p) {
  return (b[0]-a[0])*(p[1]-a[1]) - (b[1]-a[1])*(p[0]-a[0]);
}

function weights(a,b,c,p) {
  const det = cross(a,b,c);
  if (Math.abs(det) < 1e-10) return;
  const v = cross(a,p,c)/det, w = cross(a,b,p)/det, u = 1-v-w;
  if (Math.min(u,v,w) >= -1e-8) return [u,v,w];
}

// Ear clipping for simple exterior rings. Leave a malformed remainder open.
function triangulate(path, emit) {
  const points = path.filter((p,i) => {
    const next = path[(i+1)%path.length];
    return p[0] !== next[0] || p[1] !== next[1];
  });
  if (points.length < 3) return;
  const area = points.reduce((sum,p,i) => sum + cross([0,0],p,points[(i+1)%points.length]), 0);
  if (area < 0) points.reverse();
  while (points.length >= 3) {
    const size = points.length;
    for (let i = 0; i < size; i++) {
      const a = points[(i+size-1)%size], b = points[i], c = points[(i+1)%size];
      const turn = cross(a,b,c);
      if (turn < -1e-8) continue;
      if (turn > 1e-8) {
        if (points.some(p => p !== a && p !== b && p !== c && weights(a,b,c,p))) continue;
        emit(a,b,c);
      }
      points.splice(i,1);
      break;
    }
    if (size === points.length) break;
  }
}

function rgb(hex, light=1) {
  return [1,3,5].map(i => Math.min(1, parseInt(hex.slice(i,i+2),16) * light/255));
}

// Build geometry only on selection changes. Each vertex carries the source index for picking.
function mesh(world) {
  const groups = new Map();
  const localZ = p => (world.relief.sample(p) ?? world.base)-world.base;
  for (const f of world.features) {
    const {attrs,layer} = f;
    if (!groups.has(layer)) groups.set(layer, []);
    let out = groups.get(layer);
    const triangle = (a,b,c,color) => {
      for (const p of [a,b,c]) out.push(...p,...color,f.index);
    };
    const flat = (path,z,color) => triangulate(path.map(([x,y]) => [x,y,z]),
      (a,b,c) => triangle(a,b,c,color));
    const wall = (a,b,z,color) => {
      const c = [a[0],a[1],z], d = [b[0],b[1],z];
      triangle(a,b,c,color);
      triangle(b,c,d,color);
    };
    const beam = (a,b,z,width,color,depth=0,endZ=z) => {
      const dx=b[0]-a[0], dy=b[1]-a[1], len=Math.hypot(dx,dy);
      if (!len) return;
      const u=-dy*width/len/2, v=dx*width/len/2;
      const p=[a[0]+u,a[1]+v,z], q=[a[0]-u,a[1]-v,z];
      const r=[b[0]+u,b[1]+v,endZ], s=[b[0]-u,b[1]-v,endZ];
      triangle(p,q,r,color);
      triangle(q,s,r,color);
      if (depth) {
        const side = color.map(k => k*0.66);
        wall(p,r,z-depth,side);
        wall(q,s,z-depth,side);
      }
    };
    if (f.profile?.length) {
      const key=layer==="street" ? "heights" : "bands";
      if (!groups.has(key)) groups.set(key,[]);
      out=groups.get(key);
      let prev=null;
      for (const point of f.profile) {
        const p=point[2]==null ? null : world.xy(point);
        if (prev && p)
          beam(prev,p,prev[2]-world.base,key==="bands"?2.6:1.45,rgb(colors[key]),0,p[2]-world.base);
        prev=p;
      }
      out=groups.get(layer);
    }
    if (layer==="tree") {
      if (!attrs.possible_match) world.relief.tree(f,triangle);
      continue;
    }
    if (f.faces.deck || f.faces.underside) {
      for (const [label,faces] of Object.entries(f.faces)) {
        const color = rgb(layer === "road" ? "#fbfbf6" : label === "deck" ? "#efad49" : "#784928");
        for (const face of faces) {
          const [a,b,c] = face.map(([x,y,z]) => [x,y,z-world.base]);
          triangle(a,b,c,color);
        }
      }
      continue;
    }
    if (layer==="bridge" && attrs.geometry==="RoofSurface") continue;
    for (const path of f.lines) {
      if (layer === "building") {
        const ground = attrs.z_min_m==null ? localZ(path[0]) : attrs.z_min_m-world.base;
        const height = attrs.height_m || 0;
        const top = ground + height;
        flat(path, top, rgb(height ? "#f3eee1" : "#b7b4a8"));
        for (let i=1; height && i<path.length; i++) {
          const [x,y] = path[i-1], [u,v] = path[i];
          const light = 0.81 + 0.18*(u-x+0.5*(v-y))/(Math.hypot(u-x,v-y) || 1);
          wall([x,y,top],[u,v,top],ground,rgb("#c6cec9",light));
        }
      } else if (["parcel","outline","field","vegetation"].includes(layer)) {
        const color=rgb(coverColor(f));
        if (["field","vegetation"].includes(layer) && f.lines.length===1 && path.length<=500) {
          triangulate(path.map(([x,y])=>[x,y,localZ([x,y])+.06]),(a,b,c)=>triangle(a,b,c,color));
        }
        for (let i=1; i<path.length; i++) {
          const a=path[i-1], b=path[i];
          beam(a,b,localZ(a)+.2,.5,color,0,localZ(b)+.2);
        }
      } else if (["road","water","furniture","bridge"].includes(layer)) {
        if (layer==="road" && world.terrain?.z_m) {
          triangulate(path.map(([x,y])=>[x,y,localZ([x,y])+.08]),
            (a,b,c)=>triangle(a,b,c,rgb("#e1e3de")));
        } else flat(path, {road:-0.5, water:-3, furniture:0.2, bridge:0}[layer],
                    rgb(layer === "road" ? "#e1e3de" : colors[layer]));
      } else if (path.length === 1) {
        const [x,y] = path[0];
        beam([x-2,y],[x+2,y],localZ([x,y])+2,4,rgb(colors[layer]),2);
      } else {
        // Guide planes are purely diagrammatic. OSM layer never supplies metric Z.
        const z = {tunnel:-7, elevated:world.upper.has(f)?14:8, railway:0.5, street:0.05, corridor:0.1}[layer];
        const rail = layer === "elevated" || layer === "railway";
        for (let i=1; i<path.length; i++) {
          const a=path[i-1], b=path[i];
          beam(a,b,z,rail ? 3.8 : layer==="tunnel" ? 2 : 0.55,rgb(colors[layer]),rail ? 1.3 : 0);
          if (rail) beam(a,b,z+0.05,1.25,rgb("#f4cbb2"));
        }
      }
    }
  }
  const result=[...groups].map(([layer,values]) => ({layer, vertices:new Float32Array(values)}));
  if (world.terrain?.z_m) result.push({layer:"terrain", vertices:world.relief.mesh()});
  result.push(...roadTools.geometry(world,rgb));
  return result;
}

function gpu(canvas) {
  const gl = canvas.getContext("webgl", {alpha:true, antialias:true});
  if (!gl) return null;
  const program = gl.createProgram();
  function shader(type, text) {
    const s = gl.createShader(type);
    gl.shaderSource(s, text);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s));
    gl.attachShader(program,s);
    gl.deleteShader(s);
  }
  shader(gl.VERTEX_SHADER, `
    attribute vec3 position, color;
    attribute float object;
    attribute vec2 uv;
    uniform vec3 right, up, front;
    uniform vec2 center, scale, chosen;
    varying vec3 tint;
    varying highp vec2 xy, texCoords;
    void main(){
      vec3 p = position - vec3(center,0.);
      gl_Position = vec4(dot(right,p)*scale.x, dot(up,p)*scale.y, -dot(front,p)/5000.,1.);
      tint = object == chosen.x || object == chosen.y ? mix(color,vec3(0.,0.73,0.57),0.55) : color;
      xy = position.xy;
      texCoords = uv;
    }`);
  shader(gl.FRAGMENT_SHADER, `
    precision highp float;
    varying vec3 tint;
    varying highp vec2 xy, texCoords;
    uniform vec2 extent;
    uniform bool clipExtent;
    uniform sampler2D albedo;
    void main(){
      if(clipExtent && any(greaterThan(abs(xy),extent))) discard;
      gl_FragColor = vec4(tint*texture2D(albedo,texCoords).rgb,1.);
    }`);
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
  const uniform = name => gl.getUniformLocation(program,name);
  const attr = name => gl.getAttribLocation(program,name);
  gl.useProgram(program);
  gl.enable(gl.DEPTH_TEST);
  for (const name of ["position","color","object"]) gl.enableVertexAttribArray(attr(name));
  // Non-textured geometry uses one opaque white texel for the life of the program.
  gl.activeTexture(gl.TEXTURE0);
  gl.uniform1i(uniform("albedo"),0);
  const white=gl.createTexture(), uv=attr("uv"), images=new WeakMap();
  gl.bindTexture(gl.TEXTURE_2D,white);
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array([255,255,255,255]));
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);

  function acquire(image) {
    let entry=images.get(image);
    if (!entry) {
      const texture=gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D,texture);
      // Kit UVs start at the top left, the same row order as decoded PNGs.
      try {
        gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,image);
        const power=n=>n>0 && (n&(n-1))===0;
        if (power(image.naturalWidth||image.width) && power(image.naturalHeight||image.height)) {
          gl.generateMipmap(gl.TEXTURE_2D);
          gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
        } else {
          gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
          gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
          gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
        }
      } catch (error) {
        gl.deleteTexture(texture);
        throw error;
      }
      entry={texture,users:0};
      images.set(image,entry);
    }
    entry.users++;
    return entry;
  }

  function material(group) {
    if (!group.image || !group.uv) {
      gl.disableVertexAttribArray(uv);
      gl.bindTexture(gl.TEXTURE_2D,white);
      return;
    }
    if (!group.uvBuffer) {
      group.albedo=acquire(group.image);
      group.uvBuffer=gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER,group.uvBuffer);
      gl.bufferData(gl.ARRAY_BUFFER,group.uv,gl.STATIC_DRAW);
    } else gl.bindBuffer(gl.ARRAY_BUFFER,group.uvBuffer);
    gl.enableVertexAttribArray(uv);
    gl.vertexAttribPointer(uv,2,gl.FLOAT,false,8,0);
    gl.bindTexture(gl.TEXTURE_2D,group.albedo.texture);
  }

  return {
    dispose(groups) {
      for (const g of groups) {
        if (g.buffer) gl.deleteBuffer(g.buffer);
        if (g.uvBuffer) gl.deleteBuffer(g.uvBuffer);
        if (g.albedo && --g.albedo.users===0) {
          images.delete(g.image);
          gl.deleteTexture(g.albedo.texture);
        }
        delete g.buffer;
        delete g.uvBuffer;
        delete g.albedo;
      }
    },
    render(world,groups,cam,chosen) {
      gl.viewport(0,0,canvas.width,canvas.height);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      for (const key of ["right","up","front"]) gl.uniform3fv(uniform(key),cam[key]);
      gl.uniform2f(uniform("extent"),world.rx,world.ry);
      gl.uniform2f(uniform("center"),cam.x,cam.y);
      gl.uniform2f(uniform("scale"),2*cam.scale/cam.width,2*cam.scale/cam.height);
      for (const group of groups) {
        // Keep evidence colors stable when a track is selected.
        const selected=group.studio || group.layer==="rebuilt" || group.layer==="bands" ? [] : chosen;
        gl.uniform1i(uniform("clipExtent"),group.studio || group.layer==="architecture"?0:1);
        gl.uniform2f(uniform("chosen"),selected[0] ?? -1,selected[1] ?? -1);
        // Give surface profiles priority over coincident road faces without changing Z.
        if (group.layer==="carriage") {
          gl.enable(gl.POLYGON_OFFSET_FILL);
          gl.polygonOffset(-.5,-1);
        } else if (group.layer==="heights" || group.layer==="bands") {
          gl.enable(gl.POLYGON_OFFSET_FILL);
          gl.polygonOffset(-1,-2);
        } else gl.disable(gl.POLYGON_OFFSET_FILL);
        if (!group.buffer) {
          group.buffer = gl.createBuffer();
          gl.bindBuffer(gl.ARRAY_BUFFER,group.buffer);
          gl.bufferData(gl.ARRAY_BUFFER,group.vertices,gl.STATIC_DRAW);
        } else gl.bindBuffer(gl.ARRAY_BUFFER,group.buffer);
        gl.vertexAttribPointer(attr("position"),3,gl.FLOAT,false,28,0);
        gl.vertexAttribPointer(attr("color"),3,gl.FLOAT,false,28,12);
        gl.vertexAttribPointer(attr("object"),1,gl.FLOAT,false,28,24);
        material(group);
        gl.drawArrays(gl.TRIANGLES,0,group.vertices.length/7);
      }
    }
  };
}

// Projected triangles also provide depth-sorted picking when several objects overlap.
function projected(groups,cam,visit) {
  for (const {vertices:v,layer,studio} of groups) {
    const p = i => cam.project([v[i],v[i+1],v[i+2]]);
    for (let i=0;i<v.length;i+=21) visit(p(i),p(i+7),p(i+14),v,i,layer,studio);
  }
}

function pick(groups,cam,world,xy) {
  const hits = new Map();
  projected(groups,cam,(a,b,c,v,i,layer,studio) => {
    if (v[i+6]<0) return;
    const t = weights(a,b,c,xy);
    if (!t) return;
    const at = j => t[0]*v[i+j] + t[1]*v[i+7+j] + t[2]*v[i+14+j];
    if (!studio && layer!=="architecture" && (Math.abs(at(0))>world.rx || Math.abs(at(1))>world.ry)) return;
    const depth = t[0]*a[2]+t[1]*b[2]+t[2]*c[2], id = v[i+6];
    if (!hits.has(id) || depth > hits.get(id).depth) hits.set(id,{id,depth,z:at(2)+world.base});
  });
  return [...hits.values()].sort((a,b) => b.depth-a.depth);
}

// Software fallback for browsers with WebGL disabled. Clip triangles in world space.
function software(canvas,world,groups,cam,chosen) {
  const ctx = canvas.getContext("2d"), stack = [];
  ctx.setTransform(canvas.width/cam.width,0,0,canvas.height/cam.height,0,0);
  ctx.clearRect(0,0,cam.width,cam.height);
  projected(groups,cam,(a,b,c,v,i,layer,studio) => {
    let poly=[a,b,c];
    if (!studio && layer!=="architecture" && [0,7,14].some(k => Math.abs(v[i+k])>world.rx || Math.abs(v[i+k+1])>world.ry)) {
      let pts = [0,7,14].map(k => [...v.subarray(i+k,i+k+3)]);
      for (const [axis,sign,limit] of [[0,1,world.rx],[0,-1,world.rx],[1,1,world.ry],[1,-1,world.ry]]) {
        const next=[];
        for (let j=0;j<pts.length;j++) {
          const p=pts[j], q=pts[(j+1)%pts.length], u=p[axis]*sign-limit, t=q[axis]*sign-limit;
          if (u<=0) next.push(p);
          if ((u<=0)!==(t<=0)) next.push(p.map((x,k) => x+(q[k]-x)*u/(u-t)));
        }
        pts=next;
      }
      if (!pts.length) return;
      poly=pts.map(cam.project);
    }
    const color=!studio && layer!=="rebuilt" && layer!=="bands" && chosen.includes(v[i+6]) ? "#39ac91" :
      "rgb("+[3,4,5].map(k=>Math.round(255*v[i+k])).join(",")+")";
    stack.push({poly,color,z:(a[2]+b[2]+c[2])/3});
  });
  stack.sort((a,b)=>a.z-b.z);
  for (const {poly,color} of stack) {
    ctx.beginPath();
    for (const [x,y] of poly) ctx.lineTo(x,y);
    ctx.closePath();
    ctx.fillStyle=ctx.strokeStyle=color;
    ctx.lineWidth=0.5;
    ctx.fill();
    ctx.stroke();
  }
}

if (typeof module !== "undefined") module.exports = {prepare,view,mesh,pick,triangulate,weights,coverColor,gpu,software};
