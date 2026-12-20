// Japan Horizon | standalone street studies. SPDX-License-Identifier: GPL-3.0-only
"use strict";
const $ = selector => document.querySelector(selector);
const canvas = $("canvas");
const { pages, images } = JSON.parse($("#data").textContent);
const gl = canvas.getContext("webgl2", { antialias: false, alpha: false });
const message = $("#message");
const width = () => window.innerWidth;
const height = () => window.innerHeight;
const pad = n => String(n).padStart(2,"0");
const clamp = (n,lo,hi) => Math.min(Math.max(n,lo),hi);

const screen = `#version 300 es
out vec2 uv;
void main(){
  uv = vec2((gl_VertexID<<1)&2, gl_VertexID&2);
  gl_Position=vec4(uv*2.-1.,0.,1.);
}`;
const camera = `
uniform vec3 eye, forward, rightDir, up;
uniform vec2 scale;
uniform float night;
`;
const light = `
const vec3 sun=vec3(-.61,.69,.39);
uniform vec3 focus;
uniform float reach;
vec3 lightSpace(vec3 pos){
  vec3 p=pos-focus;
  vec3 r=normalize(cross(sun,vec3(0.,1.,0.)));
  return vec3(dot(p,r)/reach,dot(p,cross(r,sun))/reach,-dot(p,sun)/270.);
}`;
const depthVertex = `#version 300 es
layout(location=0) in vec3 point;
`+light+`
void main(){ gl_Position=vec4(lightSpace(point),1.); }`;
const vertex = `#version 300 es
layout(location=0) in vec3 point;
layout(location=1) in vec2 coord;
layout(location=2) in vec3 tint;
out vec3 vColor, world, lightPos;
out vec2 uv;
`+camera+light+`
void main(){
  vec3 rel=point-eye;
  float z=dot(rel,forward);
  gl_Position=vec4(scale*vec2(dot(rel,rightDir),dot(rel,up)),1.00032*z-.16,z);
  vColor=tint;
  world=point;
  lightPos=lightSpace(point)*.5+.5;
  uv=coord;
}`;
const noise = `
float hash(vec2 p){
  vec3 a=fract(vec3(p.xyx)*.1031);
  a+=dot(a,a.yzx+33.33);
  return fract((a.x+a.y)*a.z);
}
float noise(vec2 p){
  vec2 a=floor(p), b=fract(p); b=b*b*(3.-2.*b);
  return mix(mix(hash(a),hash(a+vec2(1,0)),b.x),mix(hash(a+vec2(0,1)),hash(a+vec2(1)),b.x),b.y);
}
vec3 horizon(){
  return mix(mix(vec3(1.,.937,.795),vec3(1.,.62,.47),smoothstep(.12,.52,night)),
             vec3(.21,.24,.45),smoothstep(.48,.96,night));
}
`;
const sky = `#version 300 es
precision highp float;
in vec2 uv;
out vec4 color;
`+camera+noise+`
void main(){
  vec3 ray=normalize(forward+rightDir*(uv.x*2.-1.)/scale.x+up*(uv.y*2.-1.)/scale.y);
  vec3 top=mix(vec3(.18,.56,.85),vec3(.27,.36,.63),smoothstep(.06,.5,night));
  top=mix(top,vec3(.022,.032,.112),smoothstep(.43,1.,night));
  float h=max(0.,ray.y);
  vec3 c=mix(horizon(),top,1.-exp(-4.6*h));
  vec2 p=ray.xz/(.07+h)*vec2(1.8,4.3);
  float field=noise(p)*.52+noise(2.1*p)*.26+noise(4.1*p)*.14+noise(p*9.)*.08;
  float clouds=smoothstep(.49,.76,field)*smoothstep(.025,.17,h);
  c=mix(c,mix(vec3(1.,.97,.88),horizon(),night),clouds*(.77-night*.55));
  color=vec4(c,0.);
}`;
const fragment = `#version 300 es
precision highp float;
precision highp sampler2DShadow;
uniform sampler2D albedo, reflection;
uniform sampler2DShadow shadows;
uniform int kind;
uniform float market, downtown, plaza;
uniform vec2 resolution;
in vec2 uv;
in vec3 vColor, world, lightPos;
out vec4 color;
`+camera+noise+`
float shade(float nd){
  vec3 p=lightPos;
  if(max(abs(p.x-.5),abs(p.y-.5))>.498) return 1.;
  p.z-=.000055+.00024*(1.-nd);
  float value=0.;
  for(int i=-1;i<=1;i++)for(int j=-1;j<=1;j++)
    value+=texture(shadows,p+vec3(vec2(i,j)/2048.,0.));
  return value/9.;
}
void main(){
  vec3 n=normalize(cross(dFdx(world),dFdy(world)));
  float distanceToEye=length(world-eye);
  float nd=max(0.,dot(n,vec3(-.61,.69,.39)));
  float direct=nd*shade(nd);
  vec3 texel=texture(albedo,uv).rgb;
  vec3 base=vColor*texel;
  if(kind==1){
    vec2 p=world.xz*vec2(1.25,2.5);
    p.x+=.5*mod(floor(p.y),2.);
    vec2 seam=min(fract(p),1.-fract(p))/max(fwidth(p),vec2(.002));
    base*=.94+.09*hash(floor(p))-.13*(1.-smoothstep(.0,.8,min(seam.x,seam.y)));
  }
  float grit=hash(floor(gl_FragCoord.xy));
  if(kind==2) base*=.82+.16*grit+.14*noise(world.xz*2.);
  float ao=mix(.73,1.,smoothstep(0.,2.3,world.y))+.14*abs(n.y);
  vec3 lights=mix(vec3(.635,.716,.82),vec3(.19,.228,.38),night);
  lights+=mix(vec3(.6,.53,.4),vec3(.105,.11,.185),night)*direct;
  lights+=.055*n.y;
  // Local spill from the lanterns, tenant displays and the station uplights.
  float stall=market*exp(-.18*(world.y-1.8)*(world.y-1.8))*(.55+.45*abs(cos(world.z*.83)));
  float electric=downtown*exp(-.041*(world.y-2.6)*(world.y-2.6));
  float brick=plaza*exp(-abs(world.z)*.032)*exp(-.04*max(0.,world.y-5.));
  lights+=vec3(1.,.57,.29)*stall+vec3(.89,.49,.21)*brick;
  lights+=mix(vec3(.45,.1,.18),vec3(.12,.26,.49),.5+.5*sin(world.z*.52+world.x*.33))*electric;
  vec3 c=base*lights*ao;
  c+=.037*vec3(1.,.54,.22)*stall+.016*vec3(.96,.65,1.)*electric;
  float glow=0.;
  if(kind>=4){
    float power=kind==4?1.:kind==5?.93:kind==6?.87:.67;
    c=mix(c,base*(kind==4?1.09:1.02),power*(.57+.43*night));
    glow=power*smoothstep(.26,.96,max(max(base.r,base.g),base.b))*(.3+.7*night);
    if(kind==4)glow*=1.25;
  }
  if(kind==3 || ((kind==1 || kind==2)&&night>.42 && abs(n.y)>.95)){
    float water=kind==3?1.:0.;
    vec2 st=gl_FragCoord.xy/resolution;
    st.y=1.-st.y;
    float streak=noise(world.xz*vec2(2.4,20.))-.5;
    st+=vec2(streak*.013,(grit-.5)*.024+streak*(.056+.06*water));
    float strength=water>.5?.75:night*(kind==2?.42:.25);
    vec3 mirror=texture(reflection,st).rgb;
    c=mix(c,mirror*vec3(.82,.93,1.),strength);
    c+=streak*.04+vec3(.01,.015,.04)*water;
  }
  float fog=1.-exp(-.0034*max(distanceToEye-10.,0.));
  c=mix(c,mix(horizon(),vec3(.235,.32,.49),night*.72),fog);
  color=vec4(c,glow*(1.-fog));
}`;
const finish = `#version 300 es
precision highp float;
in vec2 uv;
out vec4 color;
uniform sampler2D frame;
uniform vec2 pixel;
uniform float night;
void main(){
  vec3 c=textureLod(frame,uv,0.).rgb;
  vec3 bloom=vec3(0.);
  for(int i=1;i<6;i++){
    vec4 sampleColor=textureLod(frame,uv,float(i));
    bloom+=sampleColor.rgb*sampleColor.a;
  }
  c+=bloom*(.034+.109*night);
  vec3 average=(texture(frame,uv+vec2(pixel.x,0)).rgb+texture(frame,uv-vec2(pixel.x,0)).rgb+
    texture(frame,uv+vec2(0,pixel.y)).rgb+texture(frame,uv-vec2(0,pixel.y)).rgb)*.25;
  c=mix(c,average,.13);
  c=mix(vec3(dot(c,vec3(.213,.715,.072))),c,1.13);
  c=(c-.42)*1.06+.42;
  c*=1.-.29*dot(uv-.5,uv-.5);
  color=vec4(c,1.);
}`;

function program(v,f){
  const p=gl.createProgram();
  for(const [type,code] of [[gl.VERTEX_SHADER,v],[gl.FRAGMENT_SHADER,f]]){
    const shader=gl.createShader(type);
    gl.shaderSource(shader,code);
    gl.compileShader(shader);
    if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
    gl.attachShader(p,shader);
    gl.deleteShader(shader);
  }
  gl.linkProgram(p);
  if(!gl.getProgramParameter(p,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(p));
  const loc={};
  for(let i=0;i<gl.getProgramParameter(p,gl.ACTIVE_UNIFORMS);i++){
    const id=gl.getActiveUniform(p,i).name;
    loc[id]=gl.getUniformLocation(p,id);
  }
  return Object.assign(loc,{p});
}

function texture(unit,tex){
  gl.activeTexture(gl.TEXTURE0+unit);
  gl.bindTexture(gl.TEXTURE_2D,tex);
}
function makeTexture(){
  const tex=gl.createTexture();
  texture(0,tex);
  return tex;
}
const maps = new Map();
async function loadImage([id,src]){
  const img=new Image();
  img.src=src;
  await img.decode();
  const tex=makeTexture();
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,img);
  gl.generateMipmap(gl.TEXTURE_2D);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
  if(/^(ad_|lit_|portal)|_\d+$/.test(id)){
    for(const dir of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D,dir,gl.CLAMP_TO_EDGE);
  }
  maps.set(id,tex);
}

function target(shadow=false){
  const fbo=gl.createFramebuffer();
  const tex=makeTexture();
  const depth=shadow?null:gl.createRenderbuffer();
  for(const dir of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D,dir,gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
  let w=0,h=0;
  function bind(x,y){
    gl.bindFramebuffer(gl.FRAMEBUFFER,fbo);
    gl.viewport(0,0,x,y);
    if(x===w&&y===h)return;
    w=x; h=y;
    texture(0,tex);
    if(shadow){
      gl.texImage2D(gl.TEXTURE_2D,0,gl.DEPTH_COMPONENT24,w,h,0,gl.DEPTH_COMPONENT,gl.UNSIGNED_INT,null);
      gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_COMPARE_MODE,gl.COMPARE_REF_TO_TEXTURE);
      gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,tex,0);
      gl.drawBuffers([gl.NONE]);
      gl.readBuffer(gl.NONE);
    }else{
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,w,h,0,gl.RGBA,gl.UNSIGNED_BYTE,null);
      gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,tex,0);
      gl.bindRenderbuffer(gl.RENDERBUFFER,depth);
      gl.renderbufferStorage(gl.RENDERBUFFER,gl.DEPTH_COMPONENT24,w,h);
      gl.framebufferRenderbuffer(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.RENDERBUFFER,depth);
    }
    if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE) throw Error("Incomplete render target");
  }
  return {bind,tex};
}

function kind(id){
  if(id.startsWith("ad_")||id==="portal") return 5;
  if(id.startsWith("lit_"))return 6;
  if(id.startsWith("shop_"))return 7;
  return ({paving:1,asphalt:2,water:3,glow:4})[id]||0;
}


function renderer(){
  const shadows=target(true), mirror=target(), color=target();
  const depth=program(depthVertex,"#version 300 es\nprecision highp float; void main(){}");
  const geometry=program(vertex,fragment), atmosphere=program(screen,sky), post=program(screen,finish);
  const buffer=gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
  for(const [i,n,offset] of [[0,3,0],[1,2,12],[2,3,20]]){
    gl.enableVertexAttribArray(i);
    gl.vertexAttribPointer(i,n,i===2?gl.UNSIGNED_BYTE:gl.FLOAT,i===2,24,offset);
  }
  let loaded, focus, reach, groups;
  function lighting(p){
    gl.uniform3fv(p.focus,focus);
    gl.uniform1f(p.reach,reach);
  }
  function upload(page,data){
    if(loaded===page)return;
    loaded=page;
    groups=page.batches.map(([id,start,count])=>({id,start,count,kind:kind(id)}));
    gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
    gl.bufferData(gl.ARRAY_BUFFER,data,gl.STATIC_DRAW);
    focus=page.views[0].slice(3,6);
    reach=page.key==="marunouchi"||page.key==="toyosu"?140:page.key==="omoide"?22:54;
    shadows.bind(2048,2048);
    gl.enable(gl.DEPTH_TEST);
    gl.clear(gl.DEPTH_BUFFER_BIT);
    gl.useProgram(depth.p);
    lighting(depth);
    gl.drawArrays(gl.TRIANGLES,0,data.byteLength/24);
  }
  function draw(page,view,yaw,pitch,zoom,w,h){
    if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
    const [x,y,z,tx,ty,tz,angle]=page.views[view];
    const a=Math.atan2(tx-x,z-tz)+yaw;
    const e=clamp(Math.atan2(ty-y,Math.hypot(tx-x,tz-z))+pitch,-1.43,1.45);
    const f=zoom/Math.tan(angle*Math.PI/360)*Math.min(1,Math.sqrt(w/h));
    const wet=page.night>.42||page.key==="harbor";
    const plane=page.key==="toyosu"?-1.16:page.key==="harbor"?-.95:0;
    function pass(reflect,rw,rh){
      const b=reflect?-e:e;
      function cameraSettings(p){
        gl.useProgram(p.p);
        gl.uniform1f(p.night,page.night);
        gl.uniform2f(p.scale,f*rh/rw,f);
        if(p.eye) gl.uniform3f(p.eye,x,reflect?2*plane-y:y,z);
        gl.uniform3f(p.forward,Math.sin(a)*Math.cos(b),Math.sin(b),-Math.cos(a)*Math.cos(b));
        gl.uniform3f(p.rightDir,Math.cos(a),0,Math.sin(a));
        gl.uniform3f(p.up,-Math.sin(a)*Math.sin(b),Math.cos(b),Math.cos(a)*Math.sin(b));
      }
      (reflect?mirror:color).bind(rw,rh);
      gl.disable(gl.DEPTH_TEST);
      cameraSettings(atmosphere);
      gl.drawArrays(gl.TRIANGLES,0,3);
      gl.enable(gl.DEPTH_TEST);
      gl.clear(gl.DEPTH_BUFFER_BIT);
      cameraSettings(geometry);
      lighting(geometry);
      gl.uniform2f(geometry.resolution,rw,rh);
      gl.uniform1f(geometry.market,page.key==="omoide"?1:0);
      gl.uniform1f(geometry.plaza,page.key==="marunouchi"?1:0);
      gl.uniform1f(geometry.downtown,page.key==="kabukicho"?1:page.key==="akihabara" ? .55 : 0);
      gl.uniform1i(geometry.shadows,1);
      gl.uniform1i(geometry.reflection,2);
      texture(1,shadows.tex);
      texture(2,reflect||!wet?maps.get("glow"):mirror.tex);
      for(const group of groups){
        if(reflect&&(group.id==="ground"||(group.kind>0&&group.kind<=3)))continue;
        gl.uniform1i(geometry.kind,group.kind);
        texture(0,maps.get(group.id)||maps.get("glow"));
        gl.drawArrays(gl.TRIANGLES,group.start,group.count);
      }
    }
    if(wet)pass(true,Math.max(1,w>>1),Math.max(1,h>>1));
    pass(false,w,h);
    gl.bindFramebuffer(gl.FRAMEBUFFER,null);
    gl.viewport(0,0,w,h);
    gl.disable(gl.DEPTH_TEST);
    gl.useProgram(post.p);
    texture(0,color.tex);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
    gl.uniform1f(post.night,page.night);
    gl.uniform2f(post.pixel,1/w,1/h);
    gl.drawArrays(gl.TRIANGLES,0,3);
    const error=gl.getError();
    if(error!==gl.NO_ERROR)throw Error("WebGL error "+error);
  }
  return {upload,draw};
}

const cache = new Map();
async function unpack(page){
  if(cache.has(page))return cache.get(page);
  const compressed=Uint8Array.from(atob(page.data),v=>v.charCodeAt(0));
  const stream=new Blob([compressed]).stream().pipeThrough(new DecompressionStream("deflate"));
  const data=await new Response(stream).arrayBuffer();
  cache.set(page,data);
  if(cache.size>3)cache.delete(cache.keys().next().value);
  return data;
}
let sheetView=0, index=0, view=0, yaw=0, pitch=0, zoom=1, request=0, engine, active, pending=0;
const grid=$("#grid"), strip=$("#strip"), panel=$("#panel");
function repaint(){
  if(!active||!panel.hidden||pending)return;
  pending=requestAnimationFrame(()=>{
    pending=0;
    if(!panel.hidden||!active)return;
    const factor=Math.min(2,devicePixelRatio*1.25,2850/width(),1950/height());
    engine.draw(active,view,yaw,pitch,zoom,Math.round(width()*factor),Math.round(height()*factor));
  });
}
function reset(v){
  view=v;yaw=0;pitch=0;zoom=1;
  $("#lens").textContent="View "+(v+1)+" / 2";
  repaint();
}
async function go(i,v=0){
  const id=++request;
  panel.hidden=true;
  for(const element of document.querySelectorAll("header,footer,#strip"))element.inert=false;
  active=null;
  index=(i+pages.length)%pages.length;
  const page=pages[index];
  const data=await unpack(page);
  if(id!==request)return;
  engine.upload(page,data);
  active=page;
  $("h1").textContent=page.name;
  $("#jp").textContent=page.japanese;
  $("time").textContent=page.time;
  $("#count").innerHTML=pad(index+1)+" <span>/ "+pages.length+"</span>";
  document.title=page.name+" · Japan Horizon";
  for(let j=0;j<pages.length;j++){
    for(const group of [grid,strip])group.children[j].setAttribute("aria-current",j===index);
  }
  message.textContent="";
  reset(v);
}
async function overview(){
  if(!panel.hidden)return go(index,view);
  panel.hidden=false;
  for(const element of document.querySelectorAll("header,footer,#strip"))element.inert=true;
  $("#back").focus();
  return thumbnails(view);
}
async function thumbnails(camera){
  const id=++request;
  sheetView=camera;
  $("#other").textContent="View "+(camera+1)+" / 2";
  $("#save").disabled=true;
  for(const img of grid.querySelectorAll("img"))img.removeAttribute("src");
  for(let i=0;i<pages.length;i++){
    const img=grid.children[i].querySelector("img");

    if(id!==request)return;
    const data=await unpack(pages[i]);
    if(id!==request)return;
    engine.upload(pages[i],data);
    engine.draw(pages[i],camera,0,0,1,640,388);
    img.src=canvas.toDataURL("image/jpeg",.91);
    await img.decode().catch(()=>{});
    if(id!==request)return;
    await new Promise(requestAnimationFrame);
  }
  if(id===request)$("#save").disabled=false;
}

function saveSheet(){
  const out=document.createElement("canvas");
  out.width=2100;out.height=948;
  const ctx=out.getContext("2d");
  ctx.fillStyle="#11151d";
  ctx.fillRect(0,0,out.width,out.height);
  ctx.fillStyle="#fa7957";
  ctx.font="bold 22px sans-serif";
  ctx.fillText("JAPAN HORIZON     /     STREET STUDIES     /     VIEW "+(sheetView+1),30,44);
  pages.forEach((page,i)=>{
    const x=30+(i%5)*410, y=76+Math.floor(i/5)*288;
    ctx.drawImage(grid.children[i].querySelector("img"),x,y,397,241);
    ctx.fillStyle="#ebedef";
    ctx.font="18px sans-serif";
    ctx.fillText(pad(i+1)+"    "+page.name+"     "+page.japanese,x,y+267);
  });
  const link=document.createElement("a");
  link.download="street-studies-"+(sheetView+1)+".jpg";
  out.toBlob(blob=>{
    if(!blob)return error(Error("Could not encode the overview."));
    link.href=URL.createObjectURL(blob);
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(()=>URL.revokeObjectURL(link.href),60000);
  },"image/jpeg",.92);
}
function error(e){
  message.textContent="Could not display the street.\n"+(e?.message||String(e));
}
async function start(){
  if(!gl||!window.DecompressionStream)throw Error("Use a current browser with WebGL 2 enabled.");
  engine=renderer();
  await Promise.all(Object.entries(images).map(loadImage));
  pages.forEach((page,i)=>{
    for(const group of [strip,grid]){
      const button=document.createElement("button");
      button.setAttribute("aria-label",pad(i+1)+" "+page.name);
      button.title=page.name;
      button.onclick=()=>go(i,group===grid?sheetView:0);
      if(group===grid)button.innerHTML='<img alt=""><span>'+pad(i+1)+'</span>'+page.name;
      group.append(button);
    }
  });
  $("#prev").onclick=()=>go(index-1);
  $("#next").onclick=()=>go(index+1);
  $("#view").onclick=()=>reset(1-view);
  $("#reset").onclick=()=>reset(view);
  $("#save").onclick=saveSheet;
  $("#other").onclick=()=>thumbnails(1-sheetView);
  $("#all").onclick=$("#back").onclick=overview;
  window.addEventListener("resize",repaint);
  window.addEventListener("keydown",e=>{
    if(e.altKey||e.metaKey||e.ctrlKey)return;
    if(e.key.toLowerCase()==="g"||(!panel.hidden&&e.key==="Escape"))return overview();
    if(!panel.hidden)return;
    if(e.key==="ArrowRight")go(index+1);
    if(e.key==="ArrowLeft")go(index-1);
    if(e.key===" " && e.target.tagName!=="BUTTON"){e.preventDefault();reset(1-view);}
    if(e.key.toLowerCase()==="r")reset(view);
  });
  let drag;
  canvas.onpointerdown=e=>{
    canvas.setPointerCapture(e.pointerId);
    drag=[e.clientX,e.clientY,yaw,pitch];
  };
  canvas.onpointermove=e=>{
    if(!drag)return;
    const rate=1.15/height()/zoom;
    yaw=clamp(drag[2]+(drag[0]-e.clientX)*rate,-.86,.86);
    pitch=clamp(drag[3]+(e.clientY-drag[1])*rate,-.66,.99);
    repaint();
  };
  canvas.onlostpointercapture=()=>{drag=null;};
  canvas.onwheel=e=>{
    e.preventDefault();
    zoom=clamp(zoom*Math.exp(-e.deltaY*.0013),.77,3.5);
    repaint();
  };
  await go(0);
}
window.addEventListener("unhandledrejection",e=>error(e.reason));
window.addEventListener("error",e=>error(e.error));
start().catch(error);
