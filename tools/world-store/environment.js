// SPDX-License-Identifier: GPL-3.0-only
// The map draws proxies. Exact asset fit and the final mesh belong to Building Studio.
"use strict";
const Scenery=(()=>{
  const layers={
    landscape:["water","shore","lot","field","crop_row","vegetation"],
    planting:["tree","shrub"], streetscape:["sidewalk","curb","guardrail","marking","crosswalk"],
    props:["lamp","signal","pole","wire","vending","sign","bus_stop"]
  };
  const layerOf=item=>Object.keys(layers).find(key=>layers[key].includes(item.kind));
  const colors={water:"#79b6c6",shore:"#6d9c95",lot:"#c9c6b6",field:"#d6c181",crop_row:"#8e9a58",
    vegetation:"#9fb780",shrub:"#628b53",tree:"#56855a",sidewalk:"#c6c5bc",curb:"#e0d9c6",
    guardrail:"#d9dedb",marking:"#fff6d8",crosswalk:"#fffef3",lamp:"#535a57",signal:"#294746",
    wire:"#414645",pole:"#686053",vending:"#cc5044",sign:"#365d87",bus_stop:"#348b72"};
  const landColors={paddy:"#83b698",orchard:"#a2ac65",parking:"#bdbdb5",industrial:"#c6b6a5",
    yard:"#cbd4a4",grass:"#abc584",evergreen_conifer:"#376f57",deciduous_broadleaf:"#7a9b50",
    deciduous_conifer:"#68844b",evergreen_broadleaf:"#498263",bamboo:"#78a358"};
  function ink(o) {
    return o.kind==="crop_row" ? colors.crop_row : landColors[o.params.kind] || colors[o.kind];
  }
  function ring(r,points=r.parts[0].outer_m) {
    const a=r.yaw_deg*Math.PI/180, c=Math.cos(a),s=Math.sin(a), [x,y]=r.anchor_m;
    return points.map(([u,v])=>[x+c*u+s*v,y-s*u+c*v]);
  }
  const holes=r=>(r.parts[0].holes_m || []).map(points=>ring(r,points));
  function mesh(world,paint,triangulate) {
    const groups=new Map(), result=[];
    let buffer, index;
    function begin(key,id) {
      if (!groups.has(key)) groups.set(key,[]);
      buffer=groups.get(key);index=id;
    }
    function tri(a,b,c,ink) {
      for (const p of [a,b,c]) buffer.push(p[0],p[1],p[2],...ink,index);
    }
    function quad(a,b,c,d,ink) {
      tri(a,b,c,ink);tri(a,c,d,ink);
    }
    const lift=([x,y,z],h)=>[x,y,z+h];
    function ribbon(a,b,width,color,depth=0) {
      const dx=b[0]-a[0],dy=b[1]-a[1],k=.5*width/(Math.hypot(dx,dy)||1);
      const offset=(p,t)=>[p[0]-dy*t,p[1]+dx*t,p[2]];
      const l=offset(a,k),r=offset(a,-k),u=offset(b,k),v=offset(b,-k);
      quad(l,r,v,u,paint(color));
      if (depth>0) for (const [p,q] of [[l,u],[r,v]])
        quad(p,q,lift(q,-depth),lift(p,-depth),paint(color,.68));
    }
    function box(p,w,d,h,color,yaw=0) {
      const a=yaw*Math.PI/180;
      const corners=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([x,y])=>[
        p[0]+(x*w*Math.cos(a)+y*d*Math.sin(a))*.5,
        p[1]+(y*d*Math.cos(a)-x*w*Math.sin(a))*.5,p[2]+h]);
      quad(...corners,paint(color,1.1));
      corners.forEach((v,i)=>{
        const u=corners[(i+1)%4];
        quad(v,u,lift(u,-h),lift(v,-h),paint(color,[.94,.71,.83,.65][i]));
      });
    }
    function plant(p,o) {
      const h=o.params.height_m, r=o.params.crown_m*.5, conifer=o.params.kind?.endsWith("conifer");
      const t=o.kind==="tree" ? .35 : 0;
      if (t) box(p,.24,.24,h*.55,"#705944");
      const at=(i,z,radius)=>[p[0]+radius*Math.cos(i*Math.PI/3),p[1]+radius*Math.sin(i*Math.PI/3),p[2]+h*z];
      for (let i=0;i<6;i++) {
        const a=at(i,conifer?t:.58,r), b=at(i+1,conifer?t:.58,r);
        tri(a,b,lift(p,h),paint(ink(o),.96+.17*Math.cos(i)));
        if (!conifer) tri(a,b,lift(p,h*t),paint(ink(o),.66+.09*Math.cos(i)));
      }
    }
    function furniture(o,p) {
      const {height_m:h,width_m:w,yaw_deg:y}=o.params;
      if (o.kind==="vending") {
        box(p,w,.7,h,ink(o),y);box(lift(p,h*.53),w*.84,.715,h*.34,"#f8edd8",y);
      } else {
        const pole=o.kind==="pole";
        box(p,pole?w:.14,pole?w:.14,h, pole?ink(o):"#6d7472");
        if (!pole) {
          const lamp=o.kind==="lamp";
          box(lift(p,h-(lamp?.16:.55)),Math.max(w,.6),lamp?.4:.19,lamp?.16:.55,
            lamp?"#fff3bf":ink(o),y);
        }
      }
    }
    function line(o,a,b) {
      const w=o.params.width_m, h=o.params.height_m || 0;
      const top=o.kind==="wire" ? 0 : o.kind==="shore" ? .095 : h;
      const p=lift(a,top), q=lift(b,top);
      if (o.kind==="crosswalk") {
        const count=Math.max(1,Math.round(Math.hypot(a[0]-b[0],a[1]-b[1])/.84));
        const at=i=>p.map((x,k)=>x+(q[k]-x)*i/count);
        for (let j=0;j<count;j++) ribbon(at(j+.16),at(j+.76),w,ink(o));
      } else {
        const depth=o.kind==="guardrail" ? .24 : ["curb","sidewalk"].includes(o.kind) ? h : 0;
        ribbon(p,q,w,ink(o),depth);
      }
    }
    for (const o of world.environment.objects) {
      const layer=layerOf(o);
      if (!layer || (o.kind==="lot" && o.params.kind==="unknown")) continue;
      begin(layer,o.feature);
      const points=o.points_m.map(([x,y,z])=>[x,y,z-world.base]);
      if (o.shape==="point") {
        if (layer==="planting") plant(points[0],o);
        else furniture(o,points[0]);
      } else if (o.shape==="line") {
        for (let i=1;i<points.length;i++) line(o,points[i-1],points[i]);
      } else {
        const offset=o.kind==="lot"?.025:.055;
        triangulate(points.map(p=>lift(p,offset)),(a,b,c)=>tri(a,b,c,paint(ink(o))));
      }
    }

    // Validated rings cannot cross within an open strip. Pair the edges in
    // order, leaving the gaps between pairs open for light and picking.
    function courtRoof(rings,z,color) {
      const heights=[...new Set(rings.flat().map(p=>p[1]))].sort((a,b)=>a-b);
      const edges=rings.flatMap(r=>r.map((p,i)=>[p,r[(i+1)%r.length]]));
      for (let i=1;i<heights.length;i++) {
        const low=heights[i-1], high=heights[i], mid=(low+high)/2;
        if (high-low<1e-8) continue;
        const spans=[];
        for (const [[x,y],[u,v]] of edges) {
          if ((y>mid)===(v>mid)) continue;
          const at=h=>[x+(u-x)*(h-y)/(v-y),h,z];
          spans.push([at(mid)[0],at(low),at(high)]);
        }
        spans.sort((a,b)=>a[0]-b[0]);
        for (let j=1;j<spans.length;j+=2) {
          const [,a,d]=spans[j-1], [,b,c]=spans[j];
          if (b[0]-a[0]>1e-8) tri(a,b,c,color);
          if (c[0]-d[0]>1e-8) tri(a,c,d,color);
        }
      }
    }
    function roof(points,part,z,values) {
      const color=values["roof.color"], rise=part.rise_m;
      if (part.roof==="flat" || points.length!==4) {
        triangulate(points.map(([x,y])=>[x,y,z+rise]),(a,b,c)=>tri(a,b,c,paint(color,1.15)));
        return;
      }
      const corners=points.map(([x,y])=>[x,y,z]);
      const [a,b,c,d]=corners;
      const high=(a,b,t)=>lift(a.map((v,i)=>v*(1-t)+b[i]*t),rise);
      if (part.roof==="mono") {
        quad(a,b,lift(c,rise),lift(d,rise),paint(color));
        quad(c,d,lift(d,rise),lift(c,rise),paint(color,.75));
        tri(a,d,lift(d,rise),paint(color,.7)); tri(b,c,lift(c,rise),paint(color,.7));
        return;
      }
      const left=high(a,d,.5),right=high(b,c,.5);
      const t=["hip","irimoya"].includes(part.roof)?.21:0;
      const u=high(lift(left,-rise),lift(right,-rise),t),v=high(lift(right,-rise),lift(left,-rise),t);
      quad(a,b,v,u,paint(color,1.15));quad(c,d,u,v,paint(color,.91));
      tri(a,d,u,paint(color,.7));tri(b,c,v,paint(color,.82));
    }
    function building(row) {
      const r=row.record, part=r.parts[0], v=row.traits.values, points=ring(r);
      const z=r.anchor_m[2]-world.base+(part.base_m||0);
      const high=part.height_m-part.rise_m, level=high/part.floors;
      begin("architecture",row.feature);
      const courts=holes(r), walls=v["facade.wall_color"], accent=v["facade.accent"];
      if (courts.length) {
        courtRoof([points,...courts],z+part.height_m,paint(v["roof.color"],1.15));
        for (const court of courts) court.forEach(([x,y],i)=>{
          const a=[x,y,z], b=[...court[(i+1)%court.length],z];
          quad(a,b,lift(b,part.height_m),lift(a,part.height_m),paint(walls,.68));
        });
      } else roof(points,part,z+high,v);
      const glass={clear:"#637d82",smoke:"#43515b",blue:"#43718c",mirror:"#84a9ba",green:"#446e68"}[v["windows.tint"]];
      points.forEach((a,i)=>{
        const b=points[(i+1)%points.length], dx=b[0]-a[0],dy=b[1]-a[1], length=Math.hypot(dx,dy);
        if (length<.001) return;
        const light=.82+.15*(dx+dy*.4)/length;
        const xy=(u,h,t)=>[a[0]+(dx*u+dy*t)/length,a[1]+(dy*u-dx*t)/length,z+h];
        const panel=(l,r,bottom,top,t,ink)=>{
          if (l<r && bottom<top)
            quad(xy(l,bottom,t),xy(r,bottom,t),xy(r,top,t),xy(l,top,t),paint(ink,light));
        };
        panel(0,length,0,part.roof==="flat"?part.height_m:high,0,walls);
        const face=part.faces.find(face=>face.edge===i);
        if (!face || !["front","side"].includes(face.role) || length<1.2) return;
        const front=face.role==="front", shop=v["storefront.type"]!=="none";
        const count=Math.min(28,Math.max(1,Math.floor((length-.6)/(r.build.params?.bay_m || 2.4))));
        const step=length/count, margin=(1-v["windows.width_ratio"])*step*.5;
        const n=Math.min(part.floors,32), pitch=high/n;
        let door=null;
        if (front && row.approach) {
          const [x,y]=row.approach.entrance_m;
          const u=((x-a[0])*dx+(y-a[1])*dy)/length, half=Math.min(v["entry.width_m"]/2,length/3);
          door=[Math.max(.03,u-half),Math.min(length-.03,u+half)];
        }
        for (let floor=0;floor<n;floor++) {
          const y=floor*pitch;
          if (shop && floor===0) {
            const band=Math.min(v["signs.fascia_height_m"],level*.3);
            panel(.1,length-.1,0,level-band,.03,glass);
            for (let j=1;j<count;j++) panel(step*j-.055,step*j+.055,0,level-band,.045,walls);
            if (v["signs.format"]!=="none") panel(.07,length-.07,level-band,level,.055,accent);
            continue;
          }
          const h=pitch*v["windows.height_ratio"];
          const sill=Math.min(v["windows.sill_m"],pitch-h);
          for (let j=0;j<count;j++) {
            const l=j*step+margin, end=(j+1)*step-margin;
            if (!floor && door && end>door[0] && l<door[1]) continue;
            panel(l,end,y+sill,y+sill+h,.023,glass);
          }
          if (floor && v["balcony.type"]!=="none")
            panel(.06,length-.06,y-.06,y+Math.min(.8,pitch*.33),.07,"#c0c6c1");
        }
        if (door) {
          const top=Math.min(2.1,level-.12);
          panel(door[0],door[1],0,top,.075,"#283e45");
          panel(door[0]+.09,door[1]-.09,.35,top-.1,.083,glass);
        }
        if (front && ["both","stack","blade"].includes(v["signs.format"])) {
          const w=Math.min(length*.26,v["signs.blade_width_m"]);
          const panels=Math.min(n-1,v["signs.panel_count"]);
          for (let j=0;j<panels;j++)
            panel(.04,w+.04,(j+1)*pitch+.12,(j+2)*pitch-.08,.11,j%2?"#eee5c6":accent);
        }
      });
    }
    for (const row of world.environment.buildings) {
      if (row.record && !world.studioIds?.has(row.feature)) building(row);
    }
    for (const [layer,values] of groups) result.push({layer,vertices:new Float32Array(values)});
    return result;
  }
  return {mesh,ring,holes,ink,layerOf,layers};
})();
if (typeof module!=="undefined") module.exports=Scenery;
