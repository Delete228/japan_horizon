// SPDX-License-Identifier: GPL-3.0-only
// Small software renderer for immutable convex faces. One shared inverse-depth
// buffer handles crossing decks and signs, including on browsers without WebGL.
const faces = [];
function color(hex, gain = 1) {
  const c = parseInt(hex.slice(1), 16);
  const channel = shift => Math.min(255, Math.round(((c >> shift) & 255) * gain));
  return 0xff000000 | channel(0) << 16 | channel(8) << 8 | channel(16);
}

function surface(points, ink, texture = null, uv = null) {
  faces.push({points, ink, texture, uv});
}
function quad(a,b,c,d,hex) {
  surface([a,b,c,d], color(hex));
}
function solid(ring, bottom, top, hex) {
  surface(ring.map(([x,y]) => [x,y,top]), color(hex,1.06));
  surface(ring.map(([x,y]) => [x,y,bottom]), color(hex,.55));
  ring.forEach(([x,y],i) => {
    const [u,v] = ring[(i+1)%ring.length];
    const light = .83 + .14 * (x-u + v-y) / (Math.hypot(x-u,v-y) || 1);
    surface([[x,y,bottom],[u,v,bottom],[u,v,top],[x,y,top]],color(hex,light));
  });
}
function shell(b,hex) {
  solid(b.footprint,b.base,b.base+b.height,hex);
}
function box(x,y,z,u,v,w,hex) {
  solid([[x,y],[u,y],[u,v],[x,v]],z,w,hex);
}
function paint(width,height,draw) {
  const sheet = document.createElement('canvas');
  sheet.width = width;
  sheet.height = height;
  const ctx = sheet.getContext('2d');
  draw(ctx);
  return {width, height, pixels:new Uint32Array(ctx.getImageData(0,0,width,height).data.buffer)};
}
const lettering = new Map();
function sign(a,b,z0,z1,text,fg,bg) {
  const ratio = Math.hypot(a[0]-b[0],a[1]-b[1])/(z1-z0);
  const w = Math.max(24, Math.min(512,Math.round(80*ratio)));
  const key = [text,fg,bg,w].join('|');
  if (!lettering.has(key)) {
    lettering.set(key,paint(w,80,ctx => {
      ctx.fillStyle = bg;
      ctx.fillRect(0,0,w,80);
      ctx.fillStyle = fg;
      ctx.font = 'bold 56px Arial, "Hiragino Kaku Gothic ProN", sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(text,w/2,43,w*.92);
    }));
  }
  surface([[...a,z1],[...b,z1],[...b,z0],[...a,z0]],color(bg),lettering.get(key),
          [[0,0],[w-1,0],[w-1,79],[0,79]]);
}

// Clip before dividing by depth. Projected vertices store 1/z, u/z and v/z.
function render(canvas, camera, showText, width, height) {
  const {eye,yaw,pitch,fov} = camera;
  const rad = Math.PI/180;
  const s = Math.sin(yaw*rad), c = Math.cos(yaw*rad);
  const cp = Math.cos(pitch*rad), sp = Math.sin(pitch*rad);
  const focal = (camera.driver ? width : Math.min(width,height*1.9))/(2*Math.tan(fov*rad/2));
  const ctx = canvas.getContext('2d',{alpha:false});
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
  }
  const layer = ctx.createImageData(width,height);
  const pixels = new Uint32Array(layer.data.buffer);
  const depth = new Float32Array(width*height);
  for (let row=0;row<height;row++) {
    const sky = Math.min(1,Math.max(0,(.5*height-row)/focal+sp));
    const tone = 0xff000000 | (229-10*sky)<<16 | (228-49*sky)<<8 | (223-119*sky);
    pixels.fill(tone,row*width,(row+1)*width);
  }

  // Scan each convex polygon once. Span attributes are linear in screen space.
  const left = new Float64Array(4*height), right = new Float64Array(4*height);
  function raster(poly,ink,tex) {
    let start = height, end = 0;
    for (let j=0;j<poly.length;j++) {
      const p = poly[j], d = 1/p[2];
      p[0] = width/2 + p[0]*focal*d;
      p[1] = height/2 - p[1]*focal*d;
      p[2] = d;
      p[3] *= d;
      p[4] *= d;
      start = Math.min(start,Math.ceil(p[1]-.5));
      end = Math.max(end,Math.ceil(p[1]-.5));
    }
    start = Math.max(0,start);
    end = Math.min(height,end);
    if (start>=end) return;
    for (let y=start;y<end;y++) {
      left[4*y] = Infinity;
      right[4*y] = -Infinity;
    }
    for (let j=0;j<poly.length;j++) {
      let a = poly[j], b = poly[(j+1)%poly.length];
      if (a[1]>b[1]) [a,b] = [b,a];
      const bottom = Math.min(end,Math.ceil(b[1]-.5));
      for (let y=Math.max(start,Math.ceil(a[1]-.5));y<bottom;y++) {
        const t = (y+.5-a[1])/(b[1]-a[1]);
        const x = a[0] + (b[0]-a[0])*t;
        const k = y*4;
        // The first edge sets both bounds.
        if (x<left[k]) {
          left[k] = x;
          for (let i=1;i<4;i++) left[k+i] = a[i+1]+(b[i+1]-a[i+1])*t;
        }
        if (x>right[k]) {
          right[k] = x;
          for (let i=1;i<4;i++) right[k+i] = a[i+1]+(b[i+1]-a[i+1])*t;
        }
      }
    }
    for (let y=start;y<end;y++) {
      const k = y*4;
      const x0 = Math.max(0,Math.ceil(left[k]-.5)), x1 = Math.min(width,Math.ceil(right[k]-.5));
      if (x0>=x1) continue;
      const span = right[k]-left[k], off = x0+.5-left[k];
      const dd = (right[k+1]-left[k+1])/span;
      const du = (right[k+2]-left[k+2])/span, dv = (right[k+3]-left[k+3])/span;
      let d = left[k+1]+off*dd, u = left[k+2]+off*du, v = left[k+3]+off*dv;
      for (let i=y*width+x0, stop=y*width+x1;i<stop;i++,d+=dd,u+=du,v+=dv) {
        if (depth[i]>=d) continue;
        depth[i] = d;
        pixels[i] = tex ? tex.pixels[Math.round(v/d)*tex.width+Math.round(u/d)] : ink;
      }
    }
  }
  for (const face of faces) {
    const poly = [];
    let mask = 31, clip = false;
    for (let i=0;i<face.points.length;i++) {
      const p = face.points[i];
      const x = p[0]-eye[0], y = p[1]-eye[1], z = p[2]-eye[2];
      const forward = x*s+y*c, dx = x*c-y*s;
      const dy = z*cp-forward*sp, d = forward*cp+z*sp;
      const w = d*width/(2*focal), h = d*height/(2*focal);
      mask &= (d<.12?1:0)|(dx < -w?2:0)|(dx>w?4:0)|(dy < -h?8:0)|(dy>h?16:0);
      clip ||= d<.12;
      poly.push([dx,dy,d,face.uv ? face.uv[i][0]:0,face.uv ? face.uv[i][1]:0]);
    }
    if (mask) continue;
    const tex = showText || face.ground ? face.texture : null;
    if (!clip) {
      raster(poly,face.ink,tex);
      continue;
    }
    const clipped = [];
    let prev = poly[poly.length-1];
    for (const p of poly) {
      if ((p[2]<.12)!==(prev[2]<.12)) {
        const t = (.12-prev[2])/(p[2]-prev[2]);
        clipped.push(p.map((v,i) => prev[i]+(v-prev[i])*t));
      }
      if (p[2]>=.12) clipped.push(p);
      prev = p;
    }
    raster(clipped,face.ink,tex);
  }
  // A little aerial perspective keeps distant blocks quiet.
  for (let i=0;i<depth.length;i++) {
    if (!depth[i] || depth[i]>.045) continue;
    const fog = Math.min(.65, (1/depth[i]-22)/(eye[2]>60 ? 2000 : 410));
    const val = pixels[i], t = 1-fog;
    pixels[i] = 0xff000000 | (((val>>16)&255)*t+229*fog)<<16 |
                (((val>>8)&255)*t+222*fog)<<8 | ((val&255)*t+197*fog);
  }
  ctx.putImageData(layer,0,0);
}
