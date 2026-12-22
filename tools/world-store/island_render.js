// SPDX-License-Identifier: GPL-3.0-only
// Browser terrain inspection only. Coordinates are local east, north, up in meters.
"use strict";

const IslandRender = (() => {
  const modelColors = ["#815a86", "#5989b9", "#d39e60", "#a3b55c", "#45aa8b", "#ffda73"];
  const waterColor = "#307e9b";
  const coverColors = {
    unknown:"#c4bfae", evergreen_broadleaf:"#507b52", deciduous_broadleaf:"#92a858",
    evergreen_conifer:"#305d53", deciduous_conifer:"#5c8a73", bamboo:"#c4c96f",
    mixed:"#5d8a54", forest:"#558564", grass:"#adbf77", paddy:"#8bc6a1",
    field:"#ddbb72", urban:"#b1a3a0", bare:"#ba9e7d", snow:"#ecf4fa", wetland:"#6aa89c"
  };
  const rgb = hex => [1,3,5].map(i => parseInt(hex.slice(i,i+2),16)/255);
  const covers = Object.fromEntries(Object.entries(coverColors).map(([key,hex]) => [key,rgb(hex)]));
  const models = modelColors.map(rgb);
  const rad = Math.PI/180, tan = Math.tan(55*rad/2);
  const dot = (a,b) => a[0]*b[0] + a[1]*b[1] + a[2]*b[2];
  const clamp = (v,lo,hi) => Math.min(hi, Math.max(lo,v));
  const stride = 16;

  // The old global land-cover pixels can be a kilometer across. Soften just the
  // relief tint in two sliding passes. The land-cover view retains the classes.
  function tint(data,cols,rows,dx,dy) {
    const tmp=new Float32Array(data.length);
    function pass(src,dst,lines,length,step,spacing) {
      const radius=clamp(Math.round(500/spacing),1,16);
      for (let line=0;line<lines;line++) {
        const base=line*(step===1?cols:1);
        for (let ch=4;ch<8;ch++) {
          let sum=0;
          const at=i=>src[(base+clamp(i,0,length-1)*step)*stride+ch];
          for(let i=-radius;i<=radius;i++) sum+=at(i);
          for(let i=0;i<length;i++) {
            dst[(base+i*step)*stride+ch]=sum/(2*radius+1);
            sum+=at(i+radius+1)-at(i-radius);
          }
        }
      }
    }
    pass(data,tmp,rows,cols,1,dx);
    pass(tmp,data,cols,rows,cols,dy);
  }

  // A complete grid is uploaded as one indexed mesh. Adjacent triangles reference the
  // very same vertices even where the source changes sampling resolution.
  function mesh(grid, edits=true, water=true) {
    const {west,east,south,north,cols,rows,heights} = grid;
    const count = cols*rows;
    if (!Number.isInteger(cols) || !Number.isInteger(rows) || cols<2 || rows<2 ||
        count>2048*2048 || ![west,south,east,north].every(Number.isFinite) ||
        west>=east || south>=north || south<=-90 || north>=90 || heights?.length!==count) {
      throw Error("Invalid terrain grid");
    }
    const lon = (west+east)/2, lat = (north+south)/2;
    const mx = 111320*Math.cos(lat*rad), my = 110950;
    const dx = (east-west)*mx/(cols-1), dy = (north-south)*my/(rows-1);
    const x0 = (west-lon)*mx, y0 = (north-lat)*my;
    const data = new Float32Array(count*stride);
    const indices = new Uint32Array((cols-1)*(rows-1)*6);
    let next = 0;
    for (let i=0;i<count;i++) {
      const x=i%cols, y=Math.floor(i/cols), j=i*stride;
      const kind = water && grid.water?.[i];
      const level = grid.levels?.[i] ?? (kind==="sea" ? 0 : null);
      const wet = kind && Number.isFinite(level);
      const valid = Number.isFinite(heights[i]);
      const change = edits && Number.isFinite(grid.deltas?.[i]) ? grid.deltas[i] : 0;
      const cover = Object.hasOwn(covers,grid.cover?.[i]) ? grid.cover[i] : "unknown";
      const model = valid && models[grid.models?.[i]] || models[0];
      data[j]=x0+dx*x;
      data[j+1]=y0-dy*y;
      data[j+2]=wet ? level : valid ? heights[i]+change : 0;
      data[j+3]=wet ? 1 : 0;
      data.set(covers[cover],j+4);
      data[j+7]=cover==="unknown" ? 0 : 1;
      const intensity=valid && grid.zooms?.[i] && grid.models?.[i]===1 ? clamp(1-(14-grid.zooms[i])*.075,.52,1) : 1;
      for (let k=0;k<3;k++) data[j+8+k]=model[k]*intensity;
      data[j+11]=wet || valid ? 1 : 0;
      data[j+15]=wet && kind!=="sea" ? 1 : 0;
      if (x<cols-1 && y<rows-1) {
        indices[next++]=i;
        indices[next++]=i+cols;
        indices[next++]=i+cols+1;
        indices[next++]=i;
        indices[next++]=i+cols+1;
        indices[next++]=i+1;
      }
    }
    // Drape the gap indicator over nearby samples to avoid artificial cliffs. It has
    // no measured height, stays visibly marked and cannot contribute a picked value.
    for (let i=0;i<count;i++) {
      const x=i%cols, y=Math.floor(i/cols), j=i*stride;
      const left=x ? stride : 0, right=x<cols-1 ? stride : 0;
      const up=y ? stride*cols : 0, down=y<rows-1 ? stride*cols : 0;
      if (!data[j+11]) {
        let z=0, n=0;
        for (const k of [j-left,j+right,j-up,j+down]) {
          if (data[k+11]) { z+=data[k+2]; n++; }
        }
        data[j+2]=n ? z/n : 0;
      }
    }
    // Centered gradients smooth the lighting without changing the ground profile.
    // The third component estimates the horizon toward the northwestern light.
    const diagonal=Math.hypot(dx,dy);
    for (let i=0;i<count;i++) {
      const x=i%cols, y=Math.floor(i/cols), j=i*stride;
      const l=x>0, r=x<cols-1, u=y>0, d=y<rows-1;
      data[j+12]=(data[j+2+r*stride]-data[j+2-l*stride])/((l+r)*dx);
      data[j+13]=(data[j+2-u*cols*stride]-data[j+2+d*cols*stride])/((u+d)*dy);
      let horizon=0;
      for (let k=1;k<=Math.min(x,y,16);k*=2) {
        const other=j-k*(cols+1)*stride;
        if (data[other+11]) horizon=Math.max(horizon,(data[other+2]-data[j+2])/k);
      }
      data[j+14]=horizon/diagonal;
    }
    return {data, indices, cols, rows, lon, lat, mx, my, dx, dy, x0, y0};
  }

  function view(m,camera,width,height,exaggeration=1) {
    const {lon,lat,mx,my,x0,y0,dx,dy} = m;
    const a=camera.yaw*rad, p=camera.pitch*rad;
    const ca=Math.cos(a), sa=Math.sin(a), cp=Math.cos(p), sp=Math.sin(p);
    const right=[ca,-sa,0], up=[-sa*sp,-ca*sp,cp], front=[sa*cp,ca*cp,sp];
    const eye=[(camera.lon-lon)*mx,(camera.lat-lat)*my,camera.alt];
    const aspect=width/height;
    const near=clamp(Math.min(dx,dy)*.01,.05,20);
    const far=Math.hypot(eye[0],eye[1],eye[2])+Math.hypot(x0,y0)+100000;
    const project = (lng,latitude,z=0) => {
      const v = [(lng-lon)*mx-eye[0],(latitude-lat)*my-eye[1],z*exaggeration-eye[2]];
      const depth=dot(front,v);
      if (depth<near || depth>far) return null;
      const x=(1+dot(right,v)/(depth*tan*aspect))*width/2;
      const y=(1-dot(up,v)/(depth*tan))*height/2;
      return x>=0 && x<=width && y>=0 && y<=height ? {x,y,depth} : null;
    };
    function pick(x,y) {
      if (x<0 || y<0 || x>width || y>height || !Number.isFinite(x+y)) return null;
      const sx=(2*x/width-1)*tan*aspect, sy=(1-2*y/height)*tan;
      const ray=front.map((v,i)=>v+right[i]*sx+up[i]*sy);
      return intersect(m, eye, ray, near, far, exaggeration);
    }
    return {right,up,front,eye,near,far,aspect,project,pick};
  }

  // Walk grid cells front to back. In each cell solve the ray against both triangle
  // planes and use barycentric coordinates to retain only hits inside the face.
  function intersect(m, eye, ray, near, far, exaggeration) {
    const {data,cols,rows,dx,dy,x0,y0,lon,lat,mx,my} = m;
    const u0=(eye[0]-x0)/dx, v0=(y0-eye[1])/dy;
    const du=ray[0]/dx, dv=-ray[1]/dy, dz=ray[2]/exaggeration;
    for (const [s,ds,last] of [[u0,du,cols-1],[v0,dv,rows-1]]) {
      if (Math.abs(ds)<1e-15) {
        if (s<0 || s>last) return null;
      } else {
        const a=-s/ds,b=(last-s)/ds;
        near=Math.max(near,Math.min(a,b));
        far=Math.min(far,Math.max(a,b));
      }
    }
    if (near>far) return null;
    let x=clamp(Math.floor(u0+du*near),0,cols-2), y=clamp(Math.floor(v0+dv*near),0,rows-2);
    const stepX=Math.sign(du), stepY=Math.sign(dv);
    const z0=eye[2]/exaggeration;
    while (x>=0 && x<cols-1 && y>=0 && y<rows-1 && near<=far) {
      const nextX=du ? (x+(du>0 ? 1 : 0)-u0)/du : Infinity;
      const nextY=dv ? (y+(dv>0 ? 1 : 0)-v0)/dv : Infinity;
      const end=Math.min(far,nextX,nextY);
      const i=y*cols+x, nw=i*stride, se=(i+cols+1)*stride;
      const z=data[nw+2];
      let hit=Infinity, supported=false;
      for (const top of [true,false]) {
        const side=nw+stride*(top ? 1 : cols);
        const a=top ? data[side+2]-z : data[se+2]-data[side+2];
        const b=data[se+2]-z-a;
        const t=(z+a*(u0-x)+b*(v0-y)-z0)/(dz-a*du-b*dv);
        if (!(t>=near-1e-6 && t<=end+1e-6 && t<hit)) continue;
        const u=u0+du*t-x,v=v0+dv*t-y;
        if (top ? u<v-1e-8 : v<u-1e-8) continue;
        hit=t;
        const weight=data[nw+11]*(1-Math.max(u,v))+data[side+11]*Math.abs(u-v)+data[se+11]*Math.min(u,v);
        supported=weight>1-1e-7;
      }
      if (Number.isFinite(hit)) {
        const col=clamp(Math.round(u0+hit*du),0,cols-1), row=clamp(Math.round(v0+hit*dv),0,rows-1);
        return {lon:lon+(eye[0]+ray[0]*hit)/mx, lat:lat+(eye[1]+ray[1]*hit)/my,
          height:supported ? z0+dz*hit : null, index:row*cols+col};
      }
      if (end===far) break;
      if (nextX<=nextY) x+=stepX;
      if (nextY<=nextX) y+=stepY;
      near=end;
    }
    return null;
  }

  const skyVertex = `#version 300 es
  uniform mat3 basis;
  uniform vec2 lens;
  out vec3 direction;
  void main(){
    vec2 p=vec2(gl_VertexID==1 ? 3. : -1., gl_VertexID==2 ? 3. : -1.);
    direction=basis*vec3(p*lens,1.);
    gl_Position=vec4(p,1.,1.);
  }`;

  const lighting = `
  // Northwest morning light, warm haze at the horizon and cool light from above.
  const vec3 sun=vec3(-.643,.553,.529);
  vec3 horizon(vec3 ray){
    return vec3(.785,.865,.91)+vec3(.24,.12,.035)*pow(max(0.,dot(ray,sun)),6.);
  }`;

  const skyFragment = `#version 300 es
  precision highp float;
  in vec3 direction;
  out vec4 color;
  ${lighting}
  void main(){
    vec3 ray=normalize(direction);
    float facing=max(0.,dot(ray,sun));
    vec3 sky=mix(horizon(ray),vec3(.265,.519,.778),smoothstep(-.15,.68,ray.z));
    sky += vec3(.95,.79,.51)*(.32*pow(facing,90.)+.65*smoothstep(.9998,.99997,facing));
    color=vec4(sky,1.);
  }`;

  const groundVertex = `#version 300 es
  layout(location=0) in vec4 position;
  layout(location=1) in vec4 land;
  layout(location=2) in vec4 model;
  layout(location=3) in vec4 slope;
  uniform mat3 basis;
  uniform vec2 lens,clip;
  uniform vec3 eye;
  uniform float stretch;
  out vec4 terrain,cover,source,normalData;
  out vec3 direction;
  void main(){
    terrain=position;
    direction=position.xyz*vec3(1.,1.,stretch)-eye;
    vec3 v=direction*basis;
    gl_Position=vec4(v.xy/lens,clip.x*v.z+clip.y,v.z);
    cover=land;
    source=model;
    normalData=slope;
  }`;

  const groundFragment = `#version 300 es
  precision highp float;
  in vec4 terrain,cover,source,normalData;
  in vec3 direction;
  uniform int mode;
  uniform vec4 selection;
  uniform vec2 domain;
  uniform vec3 anchor;
  uniform float stretch;
  out vec4 color;
  ${lighting}
  float hash(vec2 x){
    vec3 p=fract(vec3(x.xyx)*vec3(.1031,.103,.0973));
    p+=dot(p,p.yzx+33.33);
    return fract((p.x+p.y)*p.z);
  }
  float textureNoise(vec2 x){
    vec2 i=floor(x),w=fract(x);
    w=w*w*(3.-2.*w);
    float a=mix(hash(i),hash(i+vec2(1,0)),w.x);
    float b=mix(hash(i+vec2(0,1)),hash(i+1.),w.x);
    return (mix(a,b,w.y)-.5)*(1.-smoothstep(.28,1.2,length(fwidth(x))));
  }
  void main(){
    // Anchor the texture in geographic coordinates across sliding grid changes.
    vec2 p=terrain.xy, world=anchor.xy+vec2(p.x*anchor.z,p.y);
    vec3 ray=normalize(direction);
    vec3 face=normalize(cross(dFdx(direction),dFdy(direction)));
    if(face.z<0.) face=-face;
    vec3 smoothNormal=normalize(vec3(-normalData.xy*stretch,1.));
    vec3 normal=normalize(mix(smoothNormal,face,.33));
    float shadow=smoothstep(.4,.95,normalData.z*stretch);
    float light=max(dot(normal,sun),0.)*(1.-.67*shadow);
    float h=terrain.z;
    float grain=textureNoise(world*.002)+.56*textureNoise(world*.013)+.27*textureNoise(world*.053);
    float broad=textureNoise(world*.00026);
    float cliff=smoothstep(.22,.58,length(normalData.xy));
    vec3 lowland=mix(vec3(.62,.705,.445),vec3(.32,.54,.375),smoothstep(10.,475.,h));
    vec3 trees=mix(lowland,vec3(.24,.435,.359),smoothstep(420.,1600.,h));
    vec3 base=mix(trees,cover.rgb,mix(.32,.9,smoothstep(.50,.72,cover.r))*cover.a);
    vec3 stone=mix(vec3(.56,.507,.452),vec3(.685,.645,.573),smoothstep(1500.,3100.,h));
    float bare=max(cliff*.65,smoothstep(1700.,2500.,h+185.*broad));
    base=mix(base,stone,bare);
    float snow=smoothstep(2680.,3250.,h+206.*broad+110.*grain-280.*cliff);
    base=mix(base,vec3(.941,.958,.96),snow);
    base+=.105*grain+.095*broad;
    vec3 tint=vec3(.56,.66,.78)+vec3(.80,.62,.41)*light;
    base=base*tint+vec3(.016,.023,.037);
    if(mode==1) base=source.rgb*(.78+.4*light);
    if(mode==2) base=cover.rgb*(.72+.5*light);
    // Shoreline tint follows the classified water footprint. No elevation threshold
    // is used here: dry ground can lie below sea level.
    float water=smoothstep(.45,.55,terrain.w);
    float inland=normalData.w;
    float glint=pow(max(0.,dot(reflect(ray,vec3(0,0,1)),sun)),34.);
    float skim=pow(1.-min(abs(ray.z),1.),4.);
    float wave=textureNoise(world*vec2(.006,.045));
    vec3 blue=mix(vec3(.115,.337,.503),vec3(.175,.514,.562),inland);
    blue+=vec3(.042,.075,.06)*(2.*broad+grain*.5);
    blue=mix(blue,horizon(ray),.6*skim);
    blue+=vec3(1.,.93,.75)*glint*(.46+.34*wave)+.032*wave;
    blue=mix(blue,vec3(.37,.768,.755),.68*(1.-smoothstep(.49,.98,terrain.w)));
    if(mode==1) blue=vec3(.188,.494,.608);
    base=mix(base,blue,water);
    float hatch=step(.5,fract((gl_FragCoord.x+gl_FragCoord.y)/12.));
    vec3 missing=vec3(.506,.353,.525)*(.83+.17*hatch);
    base=mix(missing,base,smoothstep(.48,.52,source.w));
    vec2 edge=abs(p)/domain;
    float mist=(1.-exp(-length(direction.xy)/(50000.+.32*length(domain))))*(1.-smoothstep(.48,.92,-ray.z));
    float cut=smoothstep(.82,1.,max(edge.x,edge.y))*(1.-smoothstep(.15,.65,-ray.z));
    float fog=mode==0 ? min(.59,mist*.74) : min(.16,mist*.17);
    base=mix(base,horizon(ray),mix(fog,1.,cut));
    vec2 inset=min(p-selection.xy,selection.zw-p)/max(fwidth(p),vec2(.001));
    float border=min(inset.x,inset.y);
    if(selection.z>selection.x){
      base=mix(base,vec3(1.,.86,.4),.14*smoothstep(-1.,1.,border));
      base=mix(base,vec3(1.,.925,.595),1.-smoothstep(1.,2.,abs(border)));
    }
    color=vec4(base,1.);
  }`;

  function program(gl,vertex,fragment) {
    const p=gl.createProgram();
    try {
      for (const [type,src] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]]) {
        const shader=gl.createShader(type);
        gl.shaderSource(shader,src);
        gl.compileShader(shader);
        try {
          if (!gl.getShaderParameter(shader,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
          gl.attachShader(p,shader);
        } finally {
          gl.deleteShader(shader);
        }
      }
      gl.linkProgram(p);
      if (!gl.getProgramParameter(p,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(p));
      return p;
    } catch (error) {
      gl.deleteProgram(p);
      throw error;
    }
  }

  function create(canvas) {
    const gl=canvas.getContext("webgl2",{alpha:false,antialias:true});
    if (!gl) throw Error("Terrain flight needs WebGL 2. Enable hardware acceleration in your browser.");
    let grid=null, surface=null, frame=null, lastEdits, lastWater, lastRelief, closed=false;
    let sky, ground, attributes, triangles, layout;
    function initialize(){
      sky=program(gl,skyVertex,skyFragment);
      ground=program(gl,groundVertex,groundFragment);
      attributes=gl.createBuffer();
      triangles=gl.createBuffer();
      layout=gl.createVertexArray();
      gl.bindVertexArray(layout);
      gl.bindBuffer(gl.ARRAY_BUFFER,attributes);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,triangles);
      for (let i=0;i<4;i++) {
        gl.enableVertexAttribArray(i);
        gl.vertexAttribPointer(i,4,gl.FLOAT,false,stride*4,16*i);
      }
      gl.bindVertexArray(null);
      surface=frame=null;
    }
    initialize();
    const onLoss=event=>event.preventDefault();
    canvas.addEventListener("webglcontextlost",onLoss);
    canvas.addEventListener("webglcontextrestored",initialize);
    function draw(camera,opts={}) {
      if (closed || !grid || gl.isContextLost()) return;
      const width=canvas.clientWidth, height=canvas.clientHeight;
      if (!width || !height) return;
      const edits=opts.edits!==false, water=opts.water!==false;
      const stretch=clamp(opts.exaggeration??1,1,8);
      const relief=opts.mode==="relief";
      if (!surface || edits!==lastEdits || water!==lastWater || relief!==lastRelief) {
        const next=mesh(grid,edits,water);
        if (relief) tint(next.data,next.cols,next.rows,next.dx,next.dy);
        gl.bindVertexArray(layout);
        gl.bindBuffer(gl.ARRAY_BUFFER,attributes);
        gl.bufferData(gl.ARRAY_BUFFER,next.data,gl.STATIC_DRAW);
        gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,next.indices,gl.STATIC_DRAW);
        gl.bindVertexArray(null);
        surface=next;
        lastEdits=edits;
        lastWater=water;
        lastRelief=relief;
      }
      const ratio=Math.min(2,globalThis.devicePixelRatio||1);
      const w=Math.round(width*ratio), h=Math.round(height*ratio);
      if (canvas.width!==w) canvas.width=w;
      if (canvas.height!==h) canvas.height=h;
      gl.viewport(0,0,w,h);
      frame=view(surface,camera,width,height,stretch);
      const {right,up,front,eye,near,far,aspect}=frame;
      const {x0,y0,lon,lat,mx,my}=surface;
      function activate(p) {
        gl.useProgram(p);
        gl.uniformMatrix3fv(gl.getUniformLocation(p,"basis"),false,[...right,...up,...front]);
        gl.uniform2f(gl.getUniformLocation(p,"lens"),tan*aspect,tan);
      }
      gl.disable(gl.DEPTH_TEST);
      gl.clear(gl.DEPTH_BUFFER_BIT);
      activate(sky);
      gl.drawArrays(gl.TRIANGLES,0,3);
      gl.enable(gl.DEPTH_TEST);
      gl.bindVertexArray(layout);
      activate(ground);
      const uniform=key=>gl.getUniformLocation(ground,key);
      gl.uniform1i(uniform("mode"),opts.mode==="coverage" ? 1 : opts.mode==="land" ? 2 : 0);
      gl.uniform3fv(uniform("eye"),eye);
      gl.uniform2f(uniform("clip"),(far+near)/(far-near),-2*far*near/(far-near));
      gl.uniform1f(uniform("stretch"),stretch);
      gl.uniform2f(uniform("domain"),-x0,y0);
      gl.uniform3f(uniform("anchor"),(lon-138)*90000,(lat-36)*my,90000/mx);
      const box=opts.selection;
      gl.uniform4fv(uniform("selection"),box ? [(box[0]-lon)*mx,(box[1]-lat)*my,
        (box[2]-lon)*mx,(box[3]-lat)*my] : [0,0,0,0]);
      gl.drawElements(gl.TRIANGLES,surface.indices.length,gl.UNSIGNED_INT,0);
      gl.bindVertexArray(null);
    }
    function dispose() {
      if (closed) return;
      closed=true;
      canvas.removeEventListener("webglcontextlost",onLoss);
      canvas.removeEventListener("webglcontextrestored",initialize);
      gl.deleteVertexArray(layout);
      gl.deleteBuffer(attributes);
      gl.deleteBuffer(triangles);
      gl.deleteProgram(ground);
      gl.deleteProgram(sky);
      grid=surface=frame=null;
    }
    return {setGrid(value){grid=value; surface=frame=null;},draw,dispose,
      pick:(x,y)=>frame?.pick(x,y)??null,
      project:(lng,lat,z)=>frame?.project(lng,lat,z)??null};
  }
  return {create,mesh,view,coverColors,modelColors,waterColor};
})();

if (typeof module!=="undefined") module.exports=IslandRender;
if (typeof window!=="undefined") window.IslandRender=IslandRender;
