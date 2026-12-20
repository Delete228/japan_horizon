// Small, dependency-free preview of the triangles that the Python builder emits.
// Coordinates follow the GLB convention. The front of a default lot faces +Z.
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const dot = (a, b) => a[0]*b[0] + a[1]*b[1] + a[2]*b[2];
const sub = (a, b) => a.map((x, i) => x - b[i]);
const sign = id => /^(sign_|plaque_|ad_)/.test(id);
const panel = id => /^(ad_|.*_\d\d$)/.test(id);

function basis(yaw, pitch) {
  const c = Math.cos(yaw), s = Math.sin(yaw), a = Math.cos(pitch), b = Math.sin(pitch);
  return [[c, 0, -s], [-s*b, a, -c*b], [s*a, b, c*a]];
}

// Fit once when switching examples. Keep the same camera when comparing LODs.
export function frame(bounds, state, width, height) {
  const [lo, hi] = bounds, dims = sub(hi, lo);
  const center = dims.map((v, i) => lo[i] + .5*v);
  const radius = Math.max(.01, Math.hypot(...dims)/2);
  const chase = state.camera === "chase";
  const view = chase || state.camera === "street";
  // Reference the stationary chase boom and lens in presentation/src/camera.rs.
  const eyeHeight = chase ? 2.65 : 1.7;
  const fixed = view && state.meters > 0;
  const autoDistance = Math.max(radius*1.7, dims[2]*.5 + dims[0]*.63);
  const reach = Math.abs(Math.sin(state.yaw))*dims[0] + Math.abs(Math.cos(state.yaw))*dims[2];
  const meters = fixed ? state.meters + reach/2 : autoDistance;
  const aim = Math.atan2(eyeHeight - dims[1]/2, meters);
  const pitch = state.pitch + (chase ? Math.atan(.14)
    : view ? (fixed && state.meters < 1200 ? -.12 : aim) : 0);
  const [right, up, eye] = basis(state.yaw, pitch);
  const extent = axis => dot(axis.map(Math.abs), dims);
  const mobile = width < 465 || height < 410;
  const margin = mobile ? 96 : 176;
  const room = Math.max(height - margin, height*.5);
  const scale = Math.min(width*.85 / extent(right), room*.93 / extent(up));
  const distance = view ? meters/Math.cos(pitch) : 0;
  const focal = chase ? height/(2*Math.tan(.48)) : height;
  const pixels = (fixed || chase ? focal/distance : (state.fit ?? scale)*(view ? .82 : 1))*state.zoom;
  if (view) center[1] = lo[1] + eyeHeight - eye[1]*distance;
  const offset = [2*state.pan[0] / width, -2*(state.pan[1] - (mobile ? 0 : 8))/height];
  return {
    center, right, up, eye, scale, pixels, distance, radius, offset, width, height, lo, hi,
    grid: Math.pow(10, Math.round(Math.log10(20 / pixels)))
  };
}

const vertex = `#version 300 es
layout(location=0) in vec3 position;
layout(location=1) in vec2 uv;
uniform vec3 center, lightCenter, right, up, eye;
uniform vec2 size, pan;
uniform float radius, distanceToEye;
uniform mat3 sun;
uniform bool floorPass, depthPass;
out vec3 localPos, lightPos;
out vec2 st;
void main() {
  vec3 p = position-center;
  localPos = p;
  lightPos = sun * (position-lightCenter);
  st = uv;
  if (depthPass) {
    gl_Position = vec4(lightPos, 1.);
    return;
  }
  float depth = dot(p, eye);
  vec2 xy = vec2(dot(p,right), dot(p,up)) * size;
  float w = 1.;
  float z = -depth / (radius*1.1);
  if (distanceToEye > 0.) {
    w = 1. - depth/distanceToEye;
    z = w*1.001 - .004;
  }
  gl_Position = vec4(xy + pan*w, floorPass ? 0. : z, w);
}`;

const fragment = `#version 300 es
precision highp float;
precision highp sampler2DShadow;
uniform sampler2D image;
uniform sampler2DShadow sunDepth;
uniform vec3 color, center;
uniform bool floorPass, labelsOff, gridOn, shadowOn, luminous;
uniform float radius, pitch, groundY;
in vec3 localPos, lightPos;
in vec2 st;
out vec4 outColor;

float grid(float stepSize) {
  vec2 q = (localPos.xz + center.xz) / stepSize;
  vec2 width = max(fwidth(q), vec2(.00001));
  vec2 d = abs(fract(q-.5) - .5) / width;
  vec2 c = (1. - smoothstep(vec2(.15), vec2(1.1), d)) * (1. - smoothstep(vec2(.15), vec2(.7), width));
  return max(c.x,c.y);
}

float shade(float bias) {
  vec3 uv = lightPos*.5 + .5;
  if (!shadowOn || any(lessThan(uv, vec3(0.))) || any(greaterThan(uv, vec3(1.)))) return 0.;
  uv.z -= bias;
  float obscured = 0.;
  float delta = (floorPass ? 2.0 : .6) / float(textureSize(sunDepth,0).x);
  for (int i=-1;i<=1;i++) for (int j=-1;j<=1;j++) {
    obscured += 1. - texture(sunDepth,uv+vec3(float(i)*delta,float(j)*delta,0.));
  }
  return obscured / 9.;
}

void main() {
  if (floorPass) {
    float fade = 1. - smoothstep(.6, 3.5, length(localPos.xz) / radius);
    float lines = grid(pitch)*.13 + grid(5.*pitch)*.09;
    float a = shade(.002)*.21 + (gridOn ? lines * fade : 0.);
    outColor = vec4(.25,.34,.41,a);
  } else {
    vec3 normal = normalize(cross(dFdx(localPos),dFdy(localPos)));
    float diffuse = max(0.,dot(normal,normalize(vec3(-.44,1.,.82))));
    float sun = shade(.0003 + .0015*(1.-diffuse));
    vec3 light = mix(vec3(.72,.77,.84),vec3(1.08,1.065,1.04),diffuse*(1.-.73*sun));
    light += .09*normal.y;
    light *= .92 + .08*smoothstep(0.,1.8,localPos.y+center.y-groundY);
    vec3 texel = texture(image,st).rgb;
    outColor = vec4((luminous ? vec3(1.) : light) * color * (labelsOff ? vec3(.9) : texel),1.);
  }
}`;

function program(gl, fs) {
  const program = gl.createProgram();
  for (const [source, type] of [[vertex, gl.VERTEX_SHADER], [fs, gl.FRAGMENT_SHADER]]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
    gl.attachShader(program, shader);
    gl.deleteShader(shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
  return program;
}

function renderer(gl) {
  const model = program(gl, fragment);
  const depth = program(gl, "#version 300 es\nprecision highp float; void main(){}");
  const loc = (id, key) => gl.getUniformLocation(id, key);
  const textures = new Map();
  const buffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
  gl.enableVertexAttribArray(0);
  gl.enableVertexAttribArray(1);
  gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 20, 0);
  gl.vertexAttribPointer(1, 2, gl.FLOAT, false, 20, 12);

  // One static light view per edit. Only the camera moves while orbiting.
  const size = 1536;
  const shadow = gl.createTexture();
  const fb = gl.createFramebuffer();
  gl.activeTexture(gl.TEXTURE1);
  gl.bindTexture(gl.TEXTURE_2D, shadow);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.DEPTH_COMPONENT24, size, size, 0, gl.DEPTH_COMPONENT, gl.UNSIGNED_INT, null);
  const param = (key, value) => gl.texParameteri(gl.TEXTURE_2D, key, value);
  param(gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  param(gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  param(gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE);
  param(gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  param(gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, shadow, 0);
  gl.drawBuffers([gl.NONE]);
  gl.readBuffer(gl.NONE);
  const ready = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE;
  gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  gl.activeTexture(gl.TEXTURE0);
  gl.useProgram(model);
  gl.uniform1i(loc(model, "image"), 0);
  gl.uniform1i(loc(model, "sunDepth"), 1);
  gl.uniform1i(loc(model, "shadowOn"), ready);
  gl.clearColor(0,0,0,0);
  gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  gl.enable(gl.DEPTH_TEST);

  function texture(id, image) {
    const t = gl.createTexture();
    textures.set(id,t);
    gl.bindTexture(gl.TEXTURE_2D,t);
    if (image) gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
    else gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array([255,255,255,255]));
    gl.generateMipmap(gl.TEXTURE_2D);
    param(gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    param(gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    if (panel(id)) {
      param(gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      param(gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    }
  }
  texture("SOLID");
  let batches = [];
  function upload(data, view) {
    const {center, radius, lo} = view;
    const distance = radius * 50, [x,,z] = center, y = lo[1] - .01;
    const points = [-1,-1,1,-1,1,1,-1,-1,1,1,-1,1];
    const packed = new Float32Array(data.mesh.reduce((n,g) => n + g.vertices.length, 30));
    for (let i=0; i<6; i++) {
      packed.set([x + distance*points[i*2], y, z + distance*points[i*2+1],0,0],i*5);
    }
    let offset = 30;
    batches = data.mesh.map(g => {
      const first = offset / 5;
      packed.set(g.vertices, offset);
      offset += g.vertices.length;
      const color = g.color.slice(1).match(/../g).map(c => parseInt(c,16)/255);
      return { color, first, id:g.material, count:g.vertices.length/5 };
    });
    gl.bufferData(gl.ARRAY_BUFFER, packed, gl.STATIC_DRAW);
    const [u,v,w] = basis(-.49, .82);
    const sun = [0,1,2].flatMap(i => [u[i]/(radius*1.07),v[i]/(radius*1.07),-w[i]/(radius*2)]);
    if (ready) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
      gl.useProgram(depth);
      gl.uniform1i(loc(depth,"depthPass"),1);
      gl.uniform3fv(loc(depth,"lightCenter"),center);
      gl.uniformMatrix3fv(loc(depth,"sun"),false,sun);
      gl.viewport(0,0,size,size);
      gl.clear(gl.DEPTH_BUFFER_BIT);
      gl.drawArrays(gl.TRIANGLES,6,packed.length/5-6);
      gl.bindFramebuffer(gl.FRAMEBUFFER,null);
    }
    gl.useProgram(model);
    gl.uniform3fv(loc(model,"lightCenter"),center);
    gl.uniformMatrix3fv(loc(model,"sun"),false,sun);
  }

  function draw(v, state, width, height) {
    gl.viewport(0,0,width,height);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    const L = key => loc(model,key);
    for (const key of ["center","right","up","eye"]) gl.uniform3fv(L(key), v[key]);
    gl.uniform1f(L("distanceToEye"), v.distance);
    gl.uniform1f(L("radius"), v.radius);
    gl.uniform1f(L("pitch"), v.grid);
    gl.uniform1f(L("groundY"), v.lo[1]);
    gl.uniform2f(L("size"), 2*v.pixels/v.width, 2*v.pixels/v.height);
    gl.uniform2fv(L("pan"), v.offset);
    gl.uniform1i(L("gridOn"), state.grid);
    gl.uniform1i(L("floorPass"),1);
    gl.disable(gl.DEPTH_TEST);
    gl.enable(gl.BLEND);
    gl.bindTexture(gl.TEXTURE_2D,textures.get("SOLID"));
    gl.drawArrays(gl.TRIANGLES,0,6);
    gl.disable(gl.BLEND);
    gl.enable(gl.DEPTH_TEST);
    gl.uniform1i(L("floorPass"),0);
    for (const b of batches) {
      gl.bindTexture(gl.TEXTURE_2D,textures.get(b.id) ?? textures.get("SOLID"));
      gl.uniform1i(L("luminous"), /^(lit_|ad_|glow$)/.test(b.id));
      gl.uniform1i(L("labelsOff"), !state.labels && sign(b.id));
      gl.uniform3fv(L("color"), b.color);
      gl.drawArrays(gl.TRIANGLES,b.first,b.count);
    }
  }
  return { texture, upload, draw };
}

// The software fallback keeps a depth buffer for the small, overlapping facade panels.
function fallback(ctx) {
  const maps = new Map();
  let groups;
  function texture(id, image) {
    const canvas = document.createElement("canvas");
    const w = canvas.width = image.width, h = canvas.height = image.height;
    const c = canvas.getContext("2d");
    c.drawImage(image,0,0);
    maps.set(id,{ w, h, data:c.getImageData(0,0,w,h).data });
  }
  function upload(data) { groups = data.mesh; }
  function draw(v,state,W,H) {
    const {eye, right, up, center, distance, radius} = v;
    const scale = v.pixels*W/v.width, cx = (v.offset[0]+1)*W/2, cy = (1-v.offset[1])*H/2;
    function project(x,y,z,u=0,t=0) {
      const p = [x-center[0],y-center[1],z-center[2]], d = dot(p,eye);
      const w = distance ? 1 - d/distance : 1;
      return [cx + dot(p,right)*scale/w,cy - dot(p,up)*scale/w,d/w,1/w,u/w,t/w];
    }
    const img = ctx.createImageData(W,H), pix = img.data;
    const zbuf = new Float32Array(W*H).fill(-Infinity);
    ctx.clearRect(0,0,W,H);
    if (state.grid && !distance && v.eye[1] > .001) {
      ctx.strokeStyle = "#455e7023";
      ctx.beginPath();
      const range = Math.min(200*v.grid, radius*4);
      for (let t = -range; t <= range; t+=v.grid) {
        for (const flip of [false,true]) {
          for (const side of [-1,1]) {
            const p = project(center[0]+(flip?t:side*range), v.lo[1], center[2]+(flip?side*range:t));
            if (side < 0) ctx.moveTo(p[0],p[1]); else ctx.lineTo(p[0],p[1]);
          }
        }
      }
      ctx.stroke();
    }
    for (const g of groups) {
      const map = !state.labels && sign(g.material) ? null : maps.get(g.material);
      const color = g.color.slice(1).match(/../g).map(c => parseInt(c,16));
      const p = g.vertices;
      for (let i = 0; i < p.length; i += 15) {
        const a = project(...p.slice(i,i+5)), b = project(...p.slice(i+5,i+10)), c = project(...p.slice(i+10,i+15));
        const du = sub(b,a), dv = sub(c,a);
        const det = du[0]*dv[1]-du[1]*dv[0];
        if (!det || Math.min(a[3],b[3],c[3]) < 0) continue;
        const ex = [p[i+5]-p[i],p[i+6]-p[i+1],p[i+7]-p[i+2]];
        const ey = [p[i+10]-p[i],p[i+11]-p[i+1],p[i+12]-p[i+2]];
        const n = [ex[1]*ey[2]-ex[2]*ey[1],ex[2]*ey[0]-ex[0]*ey[2],ex[0]*ey[1]-ex[1]*ey[0]];
        const sun = .77 + .34*Math.max(0,dot(n,[-.36,.76,.62]) * -Math.sign(det)/Math.hypot(...n));
        const left = Math.max(0,Math.floor(Math.min(a[0],b[0],c[0]))), right = Math.min(W,Math.ceil(Math.max(a[0],b[0],c[0])));
        const top = Math.max(0,Math.floor(Math.min(a[1],b[1],c[1]))), bottom = Math.min(H,Math.ceil(Math.max(a[1],b[1],c[1])));
        for (let y = top; y < bottom; y++) for (let x = left; x < right; x++) {
          const j = ((x-a[0])*dv[1]-(y-a[1])*dv[0])/det;
          const k = ((y-a[1])*du[0]-(x-a[0])*du[1])/det;
          if (j < -1e-6 || k < -1e-6 || j+k > 1.000001) continue;
          const h = 1-j-k, z = h*a[2]+j*b[2]+k*c[2], off = y*W+x;
          if (z <= zbuf[off]) continue;
          zbuf[off] = z;
          let idx = 0;
          if (map) {
            const w = h*a[3]+j*b[3]+k*c[3];
            const u = (h*a[4]+j*b[4]+k*c[4])/w, t = (h*a[5]+j*b[5]+k*c[5])/w;
            idx = 4*(Math.floor((u-Math.floor(u))*map.w) + map.w*Math.floor((t-Math.floor(t))*map.h));
          }
          for (let q=0; q<3; q++) pix[off*4+q] = color[q]*sun*(map?map.data[idx+q]/255:1);
          pix[off*4+3] = 255;
        }
      }
    }
    const layer = document.createElement("canvas");
    layer.width = W; layer.height = H;
    layer.getContext("2d").putImageData(img,0,0);
    ctx.shadowBlur = 9;
    ctx.shadowColor = "#28304728";
    ctx.shadowOffsetY = 4;
    ctx.drawImage(layer,0,0);
  }
  return { texture, upload, draw };
}

// Original rear silhouette for visual scale only. Excluded from exported geometry.
function carGuide(canvas) {
  const ctx = canvas.getContext("2d");
  ctx.scale(2,2);
  function shape(color,d) {
    ctx.fillStyle = color;
    ctx.fill(new Path2D(d));
  }
  shape("#14212e38","M0 128L27 105H173L200 128L175 147H25Z");
  shape("#17202a","M10 80H36V137H10ZM164 80H190V137H164Z");
  shape("#273443","M5 91L10 65L22 54L41 17L57 10H143L159 17L178 54L190 65L195 91L191 119L172 130H28L9 119Z");
  shape("#4e6473","M40 24L58 14H142L160 24L175 55H25Z");
  shape("#1c2936","M46 26H154L168 56H32Z");
  shape("#3d5362","M51 29H149L154 40H46Z");
  shape("#435769","M11 68L31 56H169L189 68L168 73H32Z");
  shape("#131f2b","M13 106L35 114H165L187 106L172 126H28Z");
  shape("#ff6046","M12 78L70 82L60 90L14 87ZM188 78L130 82L140 90L186 87Z");
  shape("#c1cbd0","M82 88H118V104H82Z");
}

// Project the base of a 1.8 m wide car with its center 6.95 m ahead.
export function carRect(view) {
  const {width, height, offset, eye, distance, pixels} = view;
  const depth = 4.9*eye[2]+2.65*eye[1];
  const scale = pixels*distance/depth;
  const w = 2*scale, h = w*.75;
  const bottom = height*(1-offset[1])/2 + scale*(2.65*eye[2]-4.9*eye[1]);
  return [width*(1+offset[0])/2 - w/2, bottom - .91*h, w, h];
}

export function createViewer(input, changed) {
  const guide = document.getElementById("car-guide");
  carGuide(guide);
  let guideRect;
  let canvas = input, gpu;
  const context = canvas.getContext("webgl2", { alpha:true, antialias:true });
  if (context) {
    try { gpu = renderer(context); }
    catch (e) {
      console.warn(e);
      const replacement = input.cloneNode();
      input.replaceWith(replacement);
      canvas = replacement;
    }
  }
  const engine = gpu ?? fallback(canvas.getContext("2d"));
  const state = { grid:true, labels:true, spin:false };
  const pending = new Map();
  let scene, frameId, lastTime, bounds, uploadPending, bookmark;
  let streetAngle = 0;
  function draw(time=performance.now()) {
    frameId = 0;
    if (!scene || !canvas.clientWidth || !canvas.clientHeight) return;
    if (state.spin) {
      state.yaw += Math.min(.08, (time - (lastTime ?? time))/1000)*.44;
      lastTime = time;
      refresh();
    }
    if (state.speed) {
      state.meters = Math.max(30,230 - state.speed*(time - state.started)/3600);
      if (state.meters === 30) state.speed = 0;
      else refresh();
      changed(state);
    }
    const w = canvas.clientWidth, h = canvas.clientHeight;
    const ratio = gpu ? Math.min(2,devicePixelRatio,2800/Math.max(w,h)) : Math.min(1,1000/Math.max(w,h));
    const px = Math.round(w*ratio), py = Math.round(h*ratio);
    if (canvas.width !== px || canvas.height !== py) {
      canvas.width = px;
      canvas.height = py;
      state.fit = null;
    }
    const view = frame(bounds,state,w,h);
    state.fit ??= view.scale;
    if (uploadPending) {
      // Shadow coordinates always refer to the original center, including street view.
      const base = frame(bounds,{ ...state, camera:"orbit" }, w,h);
      engine.upload(scene, base);
      uploadPending = false;
    }
    engine.draw(view,state,px,py);
    guide.hidden = state.camera !== "chase";
    if (!guide.hidden) {
      guideRect = carRect(view);
      const [x,y,gw,gh] = guideRect;
      Object.assign(guide.style, {left:x+"px",top:y+"px",width:gw+"px",height:gh+"px"});
    }
  }
  function refresh() {
    if (!frameId) frameId = requestAnimationFrame(draw);
  }
  function setCamera(name) {
    state.camera = name;
    state.spin = false;
    state.yaw = name === "orbit" ? .57 : name === "top" ? 0 : streetAngle;
    state.pitch = { orbit:.34, front:0, street:0, chase:0, top:Math.PI/2 }[name];
    fit();
  }
  function fit() {
    Object.assign(state, { pan:[0,0], zoom:1, fit:null, speed:0, meters:state.camera === "chase" ? 30 : 0 });
    changed(state);
    refresh();
  }
  function zoom(delta) {
    state.zoom = clamp(state.zoom*delta,.16,32);
    refresh();
  }
  function orbit(dx,dy) {
    state.yaw -= dx*.009;
    const street = ["street","chase"].includes(state.camera);
    state.pitch = clamp(state.pitch + dy*.008,street ? -.79 : 0, street ? .24 : Math.PI/2);
    if (!street) state.camera = "orbit";
    state.spin = false;
    state.speed = 0;
    changed(state);
    refresh();
  }
  const pointers = new Map();
  canvas.addEventListener("pointerdown", e => {
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId,[e.clientX,e.clientY]);
  });
  canvas.addEventListener("lostpointercapture", e => pointers.delete(e.pointerId));
  canvas.addEventListener("contextmenu", e => e.preventDefault());
  canvas.addEventListener("pointermove", e => {
    const prev = pointers.get(e.pointerId);
    if (!prev) return;
    const dx = e.clientX-prev[0], dy = e.clientY-prev[1];
    pointers.set(e.pointerId,[e.clientX,e.clientY]);
    if (pointers.size === 2) {
      const [x,y] = Array.from(pointers.entries()).find(([id]) => id !== e.pointerId)[1];
      zoom(Math.hypot(x-e.clientX,y-e.clientY)/Math.max(1,Math.hypot(x-prev[0],y-prev[1])));
    } else if (e.shiftKey || (e.buttons & 6)) {
      state.pan[0] += dx; state.pan[1] += dy;
      refresh();
    } else orbit(dx,dy);
  });
  canvas.addEventListener("wheel", e => {
    e.preventDefault();
    zoom(Math.exp(-e.deltaY*(e.deltaMode ? .05 : .0016)));
  },{passive:false});
  canvas.addEventListener("keydown", e => {
    const delta = { ArrowUp:[0,9], ArrowDown:[0,-9], ArrowLeft:[-9,0], ArrowRight:[9,0] }[e.key];
    if (delta) orbit(...delta);
    else if (e.key === "f") fit();
    else if (["-","=","+"].includes(e.key)) zoom(e.key === "-" ? .85 : 1.18);
    else return;
    e.preventDefault();
  });
  new ResizeObserver(refresh).observe(canvas);
  setCamera("orbit");
  return {
    gpu:!!gpu,
    setCamera, fit, zoom,
    setApproach(angle) { streetAngle=angle; },
    view() {
      const { camera, yaw, pitch, zoom, meters, pan } = state;
      return {camera,yaw,pitch,zoom,meters,pan:[...pan]};
    },
    restore(v) {
      if (!v || !["orbit","front","top","chase","street"].includes(v.camera) ||
          !Array.isArray(v.pan) || v.pan.length !== 2 || v.zoom <= 0 ||
          ![v.yaw,v.pitch,v.zoom,v.meters,...v.pan].every(n=>Number.isFinite(n) && Math.abs(n)<1e6)) return;
      Object.assign(state,{camera:v.camera,yaw:v.yaw,pitch:v.pitch,zoom:v.zoom,meters:v.meters,
        pan:[...v.pan],fit:null,speed:0,spin:false});
      changed(state);
      refresh();
    },
    setFront(part) {
      const i = part?.faces?.find(f => f.role === "front")?.edge;
      let angle = 0;
      if (i !== undefined) {
        const [x,y] = part.outer_m[i], [a,b] = part.outer_m[(i+1)%part.outer_m.length];
        angle = Math.atan2(b-y,a-x);
      }
      if (["street","chase","front"].includes(state.camera) && streetAngle !== angle) {
        state.yaw = angle;
        state.fit = null;
        refresh();
      }
      streetAngle = angle;
    },
    remember() {
      if (!bookmark) {
        const { yaw, pitch, meters, zoom, pan, camera } = state;
        bookmark = { yaw, pitch, meters, zoom, pan:[...pan], camera };
      } else {
        Object.assign(state,bookmark,{ fit:null, speed:0, spin:false });
        bookmark = null;
        changed(state);
        refresh();
      }
      return !!bookmark;
    },
    approach(meters, speed) {
      setCamera(state.camera === "chase" && meters !== 0 ? "chase" : "street");
      state.started = performance.now();
      state.meters = meters;
      state.speed = speed;
      changed(state);
    },
    stop() {
      state.speed = 0;
      changed(state);
    },
    toggle(key) {
      if (key === "spin" && state.camera !== "orbit") setCamera("orbit");
      state[key] = !state[key];
      lastTime = null;
      changed(state);
      refresh();
    },
    snapshot(callback) {
      if (frameId) cancelAnimationFrame(frameId);
      draw();
      const pic = document.createElement("canvas");
      pic.width = canvas.width; pic.height = canvas.height;
      const ctx = pic.getContext("2d");
      ctx.fillStyle = "#e8edf0";
      ctx.fillRect(0,0,pic.width,pic.height);
      ctx.drawImage(canvas,0,0);
      if (!guide.hidden) ctx.drawImage(guide,...guideRect.map(v => v*pic.width/canvas.clientWidth));
      pic.toBlob(callback);
    },
    load(data, urls, refit) {
      for (const g of data.mesh) {
        const id = g.material;
        if (!urls[id] || pending.has(id)) continue;
        const image = new Image();
        pending.set(id,image);
        image.onload = () => { engine.texture(id,image); refresh(); };
        image.onerror = () => { pending.delete(id); console.warn("Missing texture",id); };
        image.src = urls[id];
      }
      scene = data;
      if (refit || !bounds) { bounds = data.bounds; state.fit = null; }
      uploadPending = true;
      refresh();
    }
  };
}
