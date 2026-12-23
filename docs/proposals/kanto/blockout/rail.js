// SPDX-License-Identifier: GPL-3.0-only
// East, north, up. The station and market face south across the walking route.
function transit(plan) {
  const sites = Object.fromEntries(plan.buildings.map(b => [b.id, b]));
  const steel = '#435966', concrete = '#afb8b6', cream = '#f8ecd2', glass = '#325060';
  function panel(x, y, u, v, low, high, color) {
    quad([x,y,low], [u,v,low], [u,v,high], [x,y,high], color);
  }

  // A single roof shelters a succession of shallow stalls with narrow counters.
  const market = sites.radio_center;
  shell(market, '#243841');
  const [[mx, my], [end]] = market.footprint;
  const blinds = ['#be4634', '#167469', '#b99a49', '#336094', '#904141'];
  const parts = ['AUDIO', 'LED', 'CABLE', 'TOOLS', 'PARTS'];
  const pitch = (end - mx) / 12;
  for (let i = 0; i < 12; ++i) {
    const x = mx + i*pitch, u = x + pitch, color = blinds[i%5];
    panel(x+.16, my-.06, u-.16, my-.06, .4, 2.65, '#101e29');
    box(x, my-.42, .12, x+.13, my, 3.4, '#737f7c');
    box(x+.22, my-.83, .1, u-.22, my, .94, '#576c70');
    for (let j = 0; j < 4; j++) {
      const a = x + .28 + j*.81;
      panel(a, my-.84, a+.72, my-.84, .19, .82, (i+j)%3 ? '#87a1a3' : '#e5ad68');
      panel(a, my-.17, a+.63, my-.17, 1.12, 1.79 + (i+j)%3*.19, j%2 ? '#8d7660' : '#445965');
    }
    panel(x+.15, my-.21, u-.15, my-.21, 2.39, 2.53, '#fff6bb');
    quad([x,my,3.51], [x,my-1.43,3.04], [u,my-1.43,3.04], [u,my,3.51], color);
    sign([x,my-1.43], [u,my-1.43], 2.55, 3.04, parts[i%5], cream, color);
  }
  sign([mx+1,my-.12], [mx+15,my-.12], 3.57, 4.84, 'RADIO CENTER', cream, '#204a47');
  for (let i=0;i<12;i++) {
    const a=mx+i*pitch+.11, b=a+pitch-.22;
    panel(a,my-.08,b,my-.08,5.18,8.12,glass);
    panel(a,my-.08,b,my-.08,8.3,market.height-.5,steel);
  }
  // The west gate presents a second, short face to the avenue.
  for (let i = 0; i < 4; ++i) {
    const y = my + i*6;
    panel(mx-.08,y+.25,mx-.08,y+5.72,5.1,8.1,glass);
    panel(mx-.08,y+.25,mx-.08,y+5.72,8.3,market.height-.5,steel);
    panel(mx-.08, y+.25, mx-.08, y+5.72, .25, 2.87, '#102836');
    box(mx-1.4,y,2.88, mx,y+5.94,3.31, blinds[i]);
    panel(mx-.14, y+.24, mx-.14, y+5.73, 2.54, 2.7, '#ffebb7');
  }
  sign([mx-.18,my+15], [mx-.18,my+.16], 3.47, 4.85, 'ラジオセンター', cream, '#b93f32');

  for (const b of [sites.atre, sites.station]) {
    const [[x,y],[u]] = b.footprint;
    const jr = b.id === 'station', width = (u-x)/8;
    shell(b, jr ? '#c1c9c6' : '#b6967c');
    for (let i = 0; i < 8; i++) {
      const a = x + width*i;
      panel(a+.12,y-.09,a+width-.12,y-.09, .12,3.64, jr ? '#142c37' : glass);
      panel(a+.21,y-.13,a+width-.21,y-.13, .7,2.96, jr ? '#28414a' : '#a98059');
      panel(a+.12,y-.09,a+width-.12,y-.09, 5.76,b.height-.72, i%3 ? glass : '#57808a');
      box(a,y-.47,0, a+.2,y, b.height-.28, jr ? concrete : cream);
    }
    box(x,y-1.2,3.71, u,y,4.12, jr ? '#338963' : '#6b4941');
    sign([x+.8,y-.19],[u-.8,y-.19],4.21,5.55, jr ? 'JR   AKIHABARA    秋葉原駅' : 'a t r é     •     AKIHABARA', cream, jr ? '#215746' : '#704d47');
  }

  // The access lane faces a continuous run of occupied bays. Keep the
  // opaque shells behind the glazing, including at the end of the lane.
  const stalls = plan.buildings.filter(b => b.id.startsWith('under_rail_') || b.id.startsWith('station_bays_'));
  const cafes = [
    ['#554339', 'ROASTERY'], ['#30534c', '茶房'], ['#735647', 'BAKERY'],
    ['#354854', 'KISSA'], ['#544238', '珈琲店'], ['#2c514c', 'COFFEE']
  ];
  for (const [i,b] of stalls.entries()) {
    const [[x,y],,[u,v]] = b.footprint;
    const roof = b.base + b.height;
    shell(b, '#71685e');
    const [tone, name] = cafes[i % cafes.length];
    // The east shutters also face away from the forecourt.
    panel(u+.05,y,u+.05,v,.22,roof-.45,'#596872');
    for (let t=y+.35;t<v;t+=3.5)
      box(u,t,0,u+.2,t+.18,roof-.15,concrete);

    const count = Math.round((v-y)/3.2), width = (v-y)/count;
    panel(x-.05,y,x-.05,v,.06,roof-.2,'#203038');
    box(x-.22,y,.1,x,v,.38,'#594c43');
    for (let j=0; j<count; j++) {
      const lo = y+width*j, hi = lo+width, mid = (lo+hi)/2;
      const warm = (j+i)%3 !== 1;
      // Dark mullions, sky reflections and warm pendant lights behind glass.
      box(x-.21,lo,0,x,lo+.12,roof-.25,'#374246');
      panel(x-.09,lo+.12,x-.09,hi,.38,3.1,warm ? '#745844' : '#446069');
      panel(x-.13,lo+.12,x-.13,hi,.47,1.05,warm ? '#af8056' : '#617579');
      panel(x-.16,lo+.12,x-.16,hi,1,1.08,'#342e2b');
      if (warm) {
        const lamp = hi-.58;
        panel(x-.14,lamp-.025,x-.14,lamp+.025,2.36,3.07,'#332f2c');
        quad([x-.15,lamp-.26,2.22],[x-.15,lamp+.26,2.22],
             [x-.15,lamp+.09,2.46],[x-.15,lamp-.09,2.46],'#ffdd99');
        panel(x-.14,lo+.27,x-.14,lo+.61,1.13,1.59,'#e3cc9f');
      }
      quad([x-.17,lo+.12,2.48],[x-.17,hi,1.63],
           [x-.17,hi,1.93],[x-.17,lo+.12,2.78],warm ? '#866e59' : '#617f86');
      panel(x-.19,mid-.035,x-.19,mid+.035,.39,3.11,'#28373c');
    }
    box(x-.94,y,3.11,x,v,3.64,tone);
    panel(x-.98,y,x-.98,v,3.12,3.18,'#e9c591');
    const center = (y+v)/2;
    sign([x-.99,center+1.83],[x-.99,center-1.83],3.2,3.6,name,cream,tone);
    for (let t=y+.21;t<v-.2;t+=.39)
      panel(x-.14,t,x-.14,t+.12,3.71,roof-.28,'#847f73');
    box(x-.34,y,roof-.24,x,v,roof,steel);
  }

  // The burgundy end wall is visible above JR from the southern crossing.
  const upper = Object.fromEntries(plan.upper.map(b => [b.id,b]));
  for (const wing of [upper.atre_south, upper.atre_north]) {
    const [[w,s],,[e,n]] = wing.footprint;
    shell(wing, '#9a6049');
    for (let z=wing.base+.5;z+2.4<wing.base+wing.height;z+=3.8) {
      for (let x=w+.28;x<e-3;x+=4) {
        panel(x,s-.07,x+3.44,s-.07,z,z+2.4,glass);
        panel(x,n+.07,x+3.44,n+.07,z,z+2.4,glass);
      }
      for (let y=s+.25;y<n-3;y+=4)
        panel(w-.07,y,w-.07,y+3.44,z,z+2.4,glass);
    }
  }
  const atrium = upper.atre_upper, hotel = upper.hotel_upper;
  const [[,ay],[au]] = atrium.footprint;
  const cap = atrium.base + atrium.height, wine = '#723c40';
  shell(atrium, '#e3ded1');
  panel(au-9.1,ay-.06,au,ay-.06,atrium.base,cap,wine);
  for (let z=atrium.base+1; z+2<cap; z+=3.6) {
    for (const a of [au-4.85,au-2.65])
      panel(a,ay-.13,a+1.65,ay-.13,z,z+2.1,'#d3dedd');
  }
  sign([au-8.95,ay-.14],[au-5.1,ay-.14],cap-4.3,cap-1.7,'atré',cream,wine);

  // Keep the piers on the strips between the deck parapets and the track beds.
  const deck = plan.rail.find(r=>r.id==='yamanote');
  const [[hx,hy],,[hu,hv]] = hotel.footprint;
  shell(hotel, '#b6afa3');
  for (let t=hy+2;t<hv-1;t+=12) {
    for (const a of [hx+.75,hu-1.45])
      box(a,t,deck.base+deck.height,a+.7,t+.86,hotel.base,steel);
    for (let z=hotel.base+1.1;z+2.9<hotel.base+hotel.height;z+=4.1) {
      for (let j=0;j<3;j++) {
        const y=t+j*2.65;
        panel(hx-.06,y,hx-.06,y+1.85,z,z+2.9,'#374957');
      }
    }
  }

  // One double-sided blade above the west sidewalk, south of the arcade.
  const shop = plan.buildings.filter(b=>b.id.startsWith('shop_') &&
    b.footprint[1][0]===sites.namco.footprint[1][0] && b.footprint[0][1]>0 &&
    b.footprint[2][1]<sites.namco.footprint[0][1])
    .sort((a,b)=>b.footprint[0][1]-a.footprint[0][1])[0];
  const [sx0,sy0] = shop.footprint[1], bladeY = sy0+5;
  const yellow = '#ffce32';
  box(sx0,bladeY-.14,3.9,sx0+1.28,bladeY+.14,12.5,yellow);
  for (const [i,letter] of [...'SOUVENIR'].entries()) {
    const z = 12.4-i*1.04;
    for (const side of [-1,1]) {
      const y = bladeY+side*.16;
      sign([sx0+.64+side*.56,y],[sx0+.64-side*.56,y],z-1.04,z,letter,'#202932',yellow);
    }
  }

  for (const b of plan.buildings.filter(b=>b.id.startsWith('walk_'))) shell(b,concrete);
  for (const b of plan.walkDecks) shell(b,cream);

  const island=sites.terminal_island;
  shell(island,'#e1cd9e');
  for (const y of [178,199]) {
    box(209,y,3.66,216.3,y+14,3.98,'#296363');
    for (const n of [y+.45,y+7,y+13.55])
      box(212.3,n-.13,island.height,212.65,n+.13,3.68,steel);
    sign([209,y+13],[209,y+1],2.61,3.65,'BUS',cream,'#276453');
  }

  // Offset signs along each wall, including both diagonal street corners.
  for (const site of plan.buildings.filter(b=>b.id==='yodobashi' || b.id.startsWith('sobu_shops_'))) {
    const big = site===sites.yodobashi, ring = site.footprint;
    shell(site,big?'#958a7d':'#625b55');
    ring.forEach(([x,y],i)=>{
      const [u,v] = ring[(i+1)%ring.length], len = Math.hypot(u-x,v-y);
      const dx=(u-x)/len, dy=(v-y)/len;
      const at=(s,d)=>[x+s*dx+d*dy,y+s*dy-d*dx];
      const strip=(lo,hi,ink,d=.08)=>panel(...at(0,d),...at(len,d),lo,hi,ink);
      const label=(lo,hi,text,fg,bg)=>sign(at(.45,.26),at(len-.45,.26),lo,hi,text,fg,bg);
      strip(.1,4.2,'#243642');
      const count=Math.ceil(len/3.7), bay=len/count;
      for (let j=0;j<count;j++) {
        const a=j*bay+.15, b=(j+1)*bay-.15;
        panel(...at(a,.14),...at(b,.14),.32,3.52,j%3?glass:'#816b54');
        panel(...at(a,.16),...at(b,.16),3.24,3.38,'#ffe6ac');
      }
      if (!big) {
        const tone=blinds[Number(site.id.slice(-1))];
        strip(3.7,4.8,tone);
        if (i===1 || i===3) label(3.8,4.7,'SOBU SHOPS',cream,tone);
        strip(5,5.9,steel);
        strip(6.2,8.8,glass);
        strip(9.2,site.height-.42,steel);
        return;
      }
      strip(4.2,5.8,'#a63b33');
      strip(7.8,8.1,steel);
      strip(34,36,steel);
      if (i===2 || i===4) {
        const tone=i===2?'#25588b':'#bf4232';
        strip(7,34,tone,.16);
        label(8,10,i===2?'AUDIO':'PHOTO',cream,tone);
      } else if (i>=6) {
        strip(5,12,glass);
        strip(13,28,i%2?'#8d3731':'#19524d');
      } else if (i===1) {
        strip(1,4.3,'#636866',.18);
        for (let z=1.3;z<4.3;z+=.34) strip(z,z+.07,steel,.21);
      } else {
        label(38,43,'YODOBASHI AKIBA','#e6352c','#fff8ed');
        label(4.3,5.7,'CAMERA   •   AUDIO',cream,'#a63b33');
      }
    });
  }

  // Showa crosses the railway on its own raised deck.
  const highway = upper.showa_upper;
  const [[left,start],,[right,finish]]=highway.footprint;
  const roadTop=highway.base+highway.height;
  shell(highway,steel);
  for (const x of [left,right-.34])
    box(x,start,roadTop,x+.34,finish,roadTop+1.1,concrete);
  for (const [x,y] of plan.piers) {
    const span=plan.rail.find(r=>{
      const [[a,b],,[c,d]]=r.footprint;
      return a<=x && x<=c && b<=y && y<=d;
    });
    const top=span?span.base:highway.base;
    const foot=grade(y+.88);
    box(x-.88,y-.88,foot,x+.88,y+.88,foot+.7,'#697f86');
    box(x-.68,y-.68,foot+.7,x+.68,y+.68,top-.8,concrete);
    box(x-1,y-1,top-.8,x+1,y+1,top,'#85999b');
    if (!span && x<left)
      box(x-.9,y-.92,top-2.1,left+right-x+.9,y+.92,top,'#6a7d82');
  }

  for (const span of plan.rail) {
    const alongX = span.id === 'sobu';
    const [[x,y],,[u,v]] = span.footprint;
    const [a,b,c,d] = alongX ? [x,u,y,v] : [y,v,x,u];
    const top = span.base + span.height;
    shell(span, steel);
    function beam(p,q,r,s,z,h,color) {
      if (alongX) box(p,r,z, q,s,h,color);
      else box(r,p,z, s,q,h,color);
    }
    for (const t of [c+.03,d-.4]) {
      beam(a,b,t,t+.37,top-.05,top+1.02,concrete);
      beam(a,b,t-.09,t+.46,top+.96,top+1.12,steel);
      for (let i = a+1; i < b; i += 7.5)
        beam(i,i+.22,t-.11,t+.49,span.base+.09,top+.94,'#799398');
    }
    for (const f of (alongX?[.3,.7]:[.14,.34,.66,.86])) {
      const t=c+(d-c)*f;
      beam(a,b,t-1.8,t+1.8,top,top+.15,'#666961');
      for (const rail of [t-.62,t+.62])
        beam(a,b,rail-.09,rail+.09,top+.15,top+.36,'#d8d9c9');
    }

    if (alongX) {
      for (const edge of [c-.08,d+.08])
        beam(a,86,edge-.12,edge+.12,span.base-.21,top+.09,'#357565');
      for (const site of [market,sites.atre,sites.station]) {
        const [[west], [east]] = site.footprint;
        for (let i = west+3; i < east; i += 13)
          box(i,y+2,site.height, i+1,y+10,span.base,concrete);
      }
    }
  }
}
