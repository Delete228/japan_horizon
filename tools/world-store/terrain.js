// SPDX-License-Identifier: GPL-3.0-only
// Viewer-only terrain and tree geometry, in the same east/north/up frame as the street mesh.
"use strict";

function relief(world) {
  const grid = world.terrain || {};
  const {cols, rows, z_m: z, bbox} = grid;
  const valid = cols >= 2 && rows >= 2 && z?.length === cols*rows;
  const xs = [], ys = [];
  if (valid) {
    const [w,s,e,n] = bbox;
    // GSI pixels are evenly spaced in Web Mercator, including across tile seams.
    const project = lat => Math.asinh(Math.tan(lat*Math.PI/180));
    const top = project(n), bottom = project(s);
    for (let i=0; i<cols; i++) xs.push(world.xy([w+(e-w)*i/(cols-1),n])[0]);
    for (let j=0; j<rows; j++) {
      const lat = Math.atan(Math.sinh(top+(bottom-top)*j/(rows-1)))*180/Math.PI;
      ys.push(world.xy([w,lat])[1]);
    }
  }

  // Each cell uses NW–SE unless that would hide a triangle of three valid samples.
  function diagonal(k) {
    return Number.isFinite(z[k]) && Number.isFinite(z[k+cols+1]);
  }

  // Find the bracketing interval in an increasing (east) or decreasing (north) axis.
  function interval(axis, x, sign) {
    let lo=0, hi=axis.length-1;
    if ((x-axis[lo])*sign < -1e-7 || (x-axis[hi])*sign > 1e-7) return -1;
    while (hi-lo>1) {
      const mid=(lo+hi)>>1;
      if ((x-axis[mid])*sign < 0) hi=mid;
      else lo=mid;
    }
    return lo;
  }

  function sample([x,y]) {
    if (!valid || !Number.isFinite(x) || !Number.isFinite(y)) return null;
    const i=interval(xs,x,1), j=interval(ys,y,-1);
    if (i<0 || j<0) return null;
    const u=(x-xs[i])/(xs[i+1]-xs[i]), v=(y-ys[j])/(ys[j+1]-ys[j]);
    const k=j*cols+i;
    const nw=z[k], ne=z[k+1], sw=z[k+cols], se=z[k+cols+1];
    // Piecewise linear interpolation on the same triangles as mesh(). At a
    // vertex or an edge keep exact observations even beside a no-data cell.
    const term=(value,weight) => Math.abs(weight)<1e-8 ? 0 : Number.isFinite(value) ? value*weight : NaN;
    let h;
    if (diagonal(k)) {
      h = u>v ? term(nw,1-u)+term(ne,u-v)+term(se,v) : term(nw,1-v)+term(sw,v-u)+term(se,u);
    } else {
      h = u+v<=1 ? term(nw,1-u-v)+term(ne,u)+term(sw,v) : term(se,u+v-1)+term(ne,1-v)+term(sw,1-u);
    }
    return Number.isFinite(h) ? h : null;
  }

  function mesh() {
    if (!valid) return new Float32Array(0);
    const out=new Float32Array((cols-1)*(rows-1)*42);
    let offset=0;
    function face(a,b,c) {
      if (!Number.isFinite(a[2]) || !Number.isFinite(b[2]) || !Number.isFinite(c[2])) return;
      const ux=b[0]-a[0], uy=b[1]-a[1], uz=b[2]-a[2];
      const vx=c[0]-a[0], vy=c[1]-a[1], vz=c[2]-a[2];
      const nx=uy*vz-uz*vy, ny=uz*vx-ux*vz, nz=ux*vy-uy*vx;
      const sun=(-.46*nx+.52*ny+.72*nz)/Math.hypot(nx,ny,nz);
      const shade=.75+.33*Math.max(0,sun);
      for (const p of [a,b,c]) {
        out[offset++]=p[0]; out[offset++]=p[1]; out[offset++]=p[2]-world.base;
        out[offset++]=.85*shade; out[offset++]=.88*shade; out[offset++]=.81*shade;
        out[offset++]=-2;
      }
    }
    for (let j=0; j<rows-1; j++) for (let i=0; i<cols-1; i++) {
      const k=j*cols+i;
      const nw=[xs[i],ys[j],z[k]], ne=[xs[i+1],ys[j],z[k+1]];
      const sw=[xs[i],ys[j+1],z[k+cols]], se=[xs[i+1],ys[j+1],z[k+cols+1]];
      if (diagonal(k)) {
        face(nw,sw,se);
        face(nw,se,ne);
      } else {
        face(nw,sw,ne);
        face(ne,sw,se);
      }
    }
    return out.subarray(0,offset);
  }

  function tree(f, triangle) {
    const [x,y]=f.lines[0][0], attrs=f.attrs;
    const ground=(sample([x,y]) ?? world.base)-world.base;
    // Geometry defaults stay local to the preview. Never write them to evidence.
    function meters(raw, fallback) {
      const v=Number(raw);
      return v>0 && v<=100 ? v : fallback;
    }
    const h=meters(attrs.height_m ?? attrs.height,5.5);
    const crown=meters(attrs.crown_diameter_m ?? attrs.diameter_crown,Math.min(.64*h,7))/2;
    const trunk=attrs.trunk_circumference_cm>0 ? attrs.trunk_circumference_cm/(200*Math.PI) : .017*h;
    const needles=attrs.leaf_type==="needleleaved";
    const foliage=needles ? [.22,.42,.33] : attrs.leaf_cycle==="evergreen" ? [.29,.51,.35] : [.45,.62,.39];
    const count=6;
    function ring(radius, fraction) {
      return Array.from({length:count},(_,i)=>{
        const angle=i*2*Math.PI/count;
        return [x+radius*Math.cos(angle), y+radius*Math.sin(angle), ground+fraction*h];
      });
    }
    const foot=ring(trunk,0), neck=ring(trunk,.44);
    const skirt=ring(crown,needles ? .32 : .50), rim=ring(crown*(needles ? .5 : .81),.77);
    const bottom=[x,y,ground+.28*h], top=[x,y,ground+h];
    for (let i=0; i<count; i++) {
      const j=(i+1)%count;
      const light=.87+.17*Math.sin((i+.5)*2*Math.PI/count-.73);
      const bark=[.43*light,.36*light,.27*light], side=foliage.map(v=>v*light);
      triangle(foot[i],foot[j],neck[i],bark);
      triangle(neck[i],foot[j],neck[j],bark);
      triangle(bottom,skirt[j],skirt[i],side.map(v=>v*.65));
      triangle(skirt[i],skirt[j],rim[i],side);
      triangle(rim[i],skirt[j],rim[j],side);
      triangle(rim[i],rim[j],top,side.map(v=>v*1.16));
    }
  }

  return {sample,mesh,tree};
}

if (typeof module !== "undefined") module.exports={relief};
