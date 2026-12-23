// SPDX-License-Identifier: GPL-3.0-only
// Bake the pavement in plan space. Each metre strip then follows the grade.
const [west,south,east,north] = plan.extent;
function grade(y) {
  const t = Math.min(north,Math.max(south,y))-south, i = Math.floor(t);
  return plan.profile[i][1] + (t-i)*((plan.profile[i+1] || plan.profile[i])[1]-plan.profile[i][1]);
}
const riverRing = [[west,-42],...plan.northBank,[east,-42]];
const lane = plan.roads.find(r=>r.id==='station_lane');
const [[laneX, junctionY], [, plazaY]] = lane.points;
const frontage = plan.roads.find(r=>r.id==='frontage');
const [[frontX,frontY]] = frontage.points;
const turn = plan.junctions.find(j=>j.streets.includes(lane.id) && j.streets.includes(frontage.id));
const showa = plan.upper.find(b=>b.id==='showa_upper');
const halfLane = lane.width/2;
const laneStart = junctionY + plan.roads.find(r=>r.id==='return').width/2;
const facingShop = plan.buildings.filter(b=>{
  const [[x],[u],[,v]] = b.footprint;
  return x<laneX && laneX<u && v<junctionY;
}).sort((a,b)=>b.footprint[2][1]-a.footprint[2][1])[0];
const arcade = plan.buildings.find(b=>b.id==='namco');
const cafeX = plan.rail.find(b=>b.id==='yamanote').footprint[0][0];

function pavement() {
  // Keep the larger sheet within the original texture budget.
  const density = 6;
  const w = (east-west)*density, h = (north-south)*density;
  const ground = paint(w,h,g => {
    g.scale(density,density);
    g.translate(-west,-south);
    function slab(x,y,a,b,fill) {
      g.fillStyle = fill;
      g.fillRect(x,y,a,b);
    }
    function line(points,size,stroke,dash=[]) {
      g.beginPath();
      for (const [x,y] of points) g.lineTo(x,y);
      g.lineWidth = size;
      g.strokeStyle = stroke;
      g.setLineDash(dash);
      g.stroke();
    }
    slab(west,south,east-west,north-south,'#b4b0a5');
    g.beginPath();
    for (const [x,y] of riverRing) g.lineTo(x,y);
    g.fillStyle='#5794a2';
    g.fill();
    const foot = plan.buildings.find(b=>b.id==='station').footprint[0];
    const [limit] = plan.bollards[0];
    slab(limit,95,cafeX-limit,23,'#d9d1be');
    slab(62,55,63,6,'#ccbfab');
    slab(12,118,51,6,'#cec7b6');
    for (let i=limit;i<cafeX;i+=1.6) slab(i,95,.055,23,'#9e988c');
    for (let i=95;i<118;i+=1.6) slab(limit,i,cafeX-limit,.055,'#9e988c');
    line([[foot[0]+11,foot[1]],[foot[0]+11,114],[60,114],[60,121],[16,121]],.42,'#e7a93a');
    line([[limit,97],[125,97]],.42,'#e7a93a');
    const paintRoads = (extra,ink) => {
      for (const j of plan.junctions) {
        if (j===turn) continue;
        g.beginPath();
        g.arc(...j.center.slice(0,2),j.radius+extra,0,Math.PI*2);
        g.fillStyle = ink;
        g.fill();
      }
      for (const r of plan.roads) {
        if (r.kind!=='access') line(r.points,r.width+extra*2,ink);
      }
    };
    paintRoads(1.8,'#cfcbc0');
    paintRoads(.22,'#f8efe0');
    paintRoads(0,'#505966');
    for (const r of plan.roads) {
      if (r.id==='return') {
        line(r.points,.17,'#d6d4c8',[2,3]);
        continue;
      }
      const a = r.points[0], b = r.points.at(-1);
      const axis = a[0]===b[0]?1:0;
      const bypass = plan.junctions.filter(j=>j.streets.includes(r.id));
      const segment = (from,to,offset=0) => [from,to].map(t => {
        const p = a.slice(0,2);
        p[axis] = t;
        p[1-axis] += offset;
        return p;
      });
      if (r.kind==='service' || r.kind==='access') continue;
      let start = a[axis];
      for (const j of bypass.sort((i,j)=>i.center[axis]-j.center[axis]).concat({center:b,radius:0})) {
        const end = j.center[axis]-j.radius-1;
        if (end>start+2) {
          const wide = r.kind==='arterial';
          line(segment(start,end),.17,wide?'#edaf50':'#d6d4c8',wide?[]:[2,3]);
          for (const side of [-1,1]) {
            line(segment(start,end,side*(r.width/2-.35)),.13,'#dedbd0');
            if (wide) line(segment(start,end,side*r.width/4),.18,'#faf7df',[3,3]);
          }
          if (wide && j.radius && end-start>12) {
            const edge=r.width/2-.55;
            for (let x=-edge;x<edge;x+=.96) line(segment(end-3,end,x),.45,'#e2e1d9');
            const stop=axis ? -edge : edge;
            line([segment(end-4,end,stop)[0],segment(end-4,end,0)[0]],.4,'#f6f6ee');
          }
        }
        start = j.center[axis]+j.radius+1;
      }
    }
    // The shop frontage and station lane share one unmarked paved turn.
    const wall = arcade.footprint[1][0], curb = laneX-halfLane;
    const edgeY = frontY-frontage.width/2, run = edgeY-laneStart;
    slab(wall,laneStart,cafeX-wall,run,'#cdcac1');
    for (let y=laneStart;y<edgeY;y+=.7) slab(wall,y,cafeX-wall,.06,'#aaa8a2');
    for (const side of [-1,1]) {
      const edge = laneX+side*halfLane;
      slab(edge-.1,laneStart,.2,run,'#686d70');
      slab(edge+side*.17-.07,laneStart,.14,run,'#e2dfd6');
      for (let i=0;i<3;i++) slab(edge+side*(.6+i*.6),laneStart,.05,run,'#aaa8a2');
    }
    g.save();
    g.beginPath();
    g.rect(curb,laneStart,lane.width,run);
    g.rect(frontX,edgeY,laneX+halfLane-frontX,frontage.width);
    g.moveTo(laneX+turn.radius,frontY);
    g.arc(laneX,frontY,turn.radius,0,Math.PI*2);
    g.moveTo(...plan.loadingBay[0]);
    for (const [x,y] of plan.loadingBay.slice(1)) g.lineTo(x,y);
    g.clip();
    const greys = ['#929593','#9d9d99','#989996','#969694','#a1a19d'];
    function pavers(x,y,w,h) {
      slab(x,y,w,h,'#747776');
      for (let row=0;row<h*5;row++) {
        for (let i=0;i<=w/.4+1;i++) {
          slab(x+i*.4-(row%2)*.2,y+row*.2,.37,.17,greys[(i*17+row*7+i*row)%greys.length]);
        }
      }
    }
    pavers(curb,laneStart,lane.width,run);
    const bayY = Math.min(...plan.loadingBay.map(p=>p[1]));
    pavers(frontX,bayY,laneX+turn.radius-frontX,frontY+turn.radius-bayY);
    g.restore();
    line(plan.loadingBay,.16,'#fff0cd');
    line([[laneX,laneStart],[laneX,2*junctionY-laneStart]],lane.width+.2,'#f9f7e9',[.9,.7]);
    // Soft daylight from the southeast. Shadows are illustrative ground decals.
    for (const b of [...plan.buildings,...plan.rail]) {
      const ring = b.footprint;
      const dx = -.28*b.height, dy = .37*b.height;
      g.beginPath();
      ring.forEach(([x,y],i)=>{
        const [u,v] = ring[(i+1)%ring.length];
        if ((u-x)*dy-(v-y)*dx>=0) return;
        g.moveTo(x,y);
        g.lineTo(u,v);
        g.lineTo(u+dx,v+dy);
        g.lineTo(x+dx,y+dy);
        g.closePath();
      });
      g.fillStyle = '#17283c40';
      g.fill();
    }
    for (const r of [...plan.rail,showa]) {
      const [[x,y],,[u,v]] = r.footprint;
      slab(x,y,u-x,v-y,'#13213973');
    }
    slab(63,114,cafeX-63,4,'#23345444');
    const [[mx,my],[end]] = plan.buildings.find(b=>b.id==='radio_center').footprint;
    slab(mx,my-1.95,end-mx,1.95,'#16283f35');
    slab(mx,my-1.43,end-mx,1.43,'#101f34a0');
  });
  for (let y=south;y<north;y++) {
    const strip = [[west,y],[east,y],[east,y+1],[west,y+1]];
    surface(strip.map(([x,t])=>[x,t,grade(t)]),0,ground,
            strip.map(([x,t])=>[(x-west)*(w-1)/(east-west),(t-south)*(h-1)/(north-south)]));
    faces.at(-1).ground = true;
  }
  for (const [x,y,z] of plan.bollards) {
    box(x-.09,y-.09,z,x+.09,y+.09,z+1,'#344351');
    box(x-.1,y-.1,z+.72,x+.1,y+.1,z+.86,'#ffcd50');
  }
  for (const [x,y,u,v] of plan.barriers) {
    if (Math.min(y,v)<=0 || Math.max(y,v)>=north) continue;
    const n = Math.ceil(Math.hypot(u-x,v-y)/2.4);
    for (let i=0;i<=n;i++) {
      const a=x+(u-x)*i/n, b=y+(v-y)*i/n;
      box(a-.05,b-.05,0,a+.05,b+.05,.81,'#65747c');
    }
    for (const z of [.23,.72])
      quad([x,y,z],[u,v,z],[u,v,z+.08],[x,y,z+.08],'#606e79');
  }
  for (const side of [-1,1]) {
    const x = side*8.56;
    for (let y=-42;y<=-10;y+=2) {
      const z = grade(y);
      box(x-.15,y-.15,z,x+.15,y+.15,z+1.13,'#783e3e');
      if (y===-10) break;
      for (const a of [.16,.87]) {
        const p = (n,h) => [x,n,grade(n)+a+h];
        quad(p(y,0),p(y+2,0),p(y+2,.2),p(y,.2),'#a44f43');
      }
    }
  }
}

// Ordinary shops. Use shallow bays on exposed sides and avoid the rail reserve.
function shop(b,index) {
  const tones = ['#c6b9a7','#b8c2c4','#dfddcb','#c1afa0','#9ba9ad','#d0cabc','#ac8172'];
  const awnings = ['#b0473b','#23526a','#658480','#bf8542','#8d4c54','#363d49'];
  const ring = b.footprint;
  const [[x,y],[u],[,v]] = ring;
  const busy = x>=-42 && x<=80 && y>=0;
  shell(b,tones[(index*3+Math.round(b.height*2))%tones.length]);
  // A broad panel marks the shop directly across the southern zebra.
  if (b===facingShop) {
    box(x+.17,v,b.base+5.72,u-.17,v+.34,b.base+10.66,'#233443');
    sign([u-.34,v+.38],[x+.34,v+.38],b.base+5.9,b.base+8,
         'NEW AKIHABARA CENTER','#faf7de','#9d3932');
    sign([u-.34,v+.38],[x+.34,v+.38],b.base+8.11,b.base+10.48,
         'ニュー秋葉原センター','#9d3932','#faf7de');
  }
  for (let i=0;i<ring.length;i++) {
    const [a,c] = ring[i], [d,e] = ring[(i+1)%ring.length];
    const len = Math.hypot(d-a,e-c);
    if (len<3) continue;
    const dx=(d-a)/len, dy=(e-c)/len;
    const p=(t,z,r=.06)=>[a+dx*t+dy*r,c+dy*t-dx*r,b.base+z];
    function panel(l,r,z,h,ink,offset=.06) {
      quad(p(l,z,offset),p(r,z,offset),p(r,h,offset),p(l,h,offset),ink);
    }
    const tone = awnings[(index+i)%awnings.length];
    panel(.18,len-.18,.12,3.48,'#263b49');
    for (let l=.4;l<len-1.6;l+=2.6) {
      panel(l,Math.min(l+2.24,len-.28),.43,2.6,'#627d88',.11);
      panel(l,Math.min(l+2.24,len-.28),2.47,2.6,'#ffeab4',.15);
    }
    panel(.08,len-.08,2.9,3.86,tone,.25);
    quad(p(.08,3.86,.25),p(len-.08,3.86,.25),p(len-.08,4,.01),p(.08,4,.01),'#b4b5ac');
    if (busy && (i===2 || i===3 || i===1) && index%3!==0) {
      const word = ['喫茶店','BOOKS','カメラ','中古','ホビー','AUDIO','カード'][index%7];
      sign(p(.5,0,.3).slice(0,2),p(len-.5,0,.3).slice(0,2),b.base+2.96,b.base+3.8,word,'#fffbda',tone);
    }
    for (let z=4.6;z<b.height-2.3;z+=3.55) {
      const columns = Math.ceil(len/3.6);
      for (let k=0;k<columns;k++) {
        panel(k*len/columns+.22,(k+1)*len/columns-.22,z,z+2.02,
          (k+index)%4?'#405c70':'#668696');
      }
    }
    if (busy && i===2 && index%3===0 && b.height>10) {
      panel(.32,2.2,4.1,Math.min(15,b.height-.8),tone,.3);
      for (let z=5;z<Math.min(14,b.height-2);z+=2) panel(.66,1.88,z,z+1.29,'#f9d48b',.35);
    }
  }
}

// Thin projecting signs face both approaches. Keep them over the sidewalk.
function blade(x,y,text,tone) {
  const top=4.05+text.length*1.18;
  box(x,y-.13,3.94,x+1.12,y+.13,top,'#273940');
  [...text].forEach((glyph,i)=>{
    const z=top-.1-1.18*i;
    for (const side of [-1,1]) {
      const face=y+side*.15;
      sign([x+.56+side*.49,face],[x+.56-side*.49,face],z-1.1,z,glyph,'#fff1d7',tone);
    }
  });
}

function laneFurniture() {
  const [[,start],[x],[,end]] = arcade.footprint;
  // Carry the arcade display around the east corner, leaving the south view intact.
  const width=(end-start)/9;
  for (let i=0;i<9;i++) {
    const y=start+i*width, u=y+width;
    box(x,y,.1,x+.12,u,3.76,'#273644');
    box(x,y+.15,.47,x+.18,u-.15,3.13,'#496274');
    box(x,y+.18,2.72,x+.22,u-.18,2.86,'#fff3bf');
    for (let k=0;k<3;k++) {
      const a=y+.29+k*1.19;
      box(x+.18,a,.77,x+.23,a+1.05,2.12,k===1?'#e07c53':'#97b5c7');
    }
    box(x,y,3.22,x+.42,u,3.61,'#cf432d');
    for (let z=7.1;z<arcade.height-2;z+=4.4)
      box(x,y+.09,z,x+.06,u-.09,z+2.76,'#617686');
    if (i%3===1) sign([x+.1,y-width],[x+.1,u+width],3.9,5.83,'namco','#d5342b','#faf4e7');
  }
  blade(x,end-2,'ゲーム','#bf4131');
  blade(x,start+4,'ホビー','#1c5187');
  for (const b of plan.buildings) {
    if (!b.id.startsWith('shop_')) continue;
    const [[,a],[edge],[,u]]=b.footprint;
    if (edge!==x || a<laneStart || u>=start) continue;
    blade(edge,u-1,a<25?'中古':'カード',a<25?'#2f6b66':'#9d3341');
  }

  // Posts follow the curbs and leave the northern turn open.
  function post(x,y) {
    box(x-.072,y-.072,0,x+.072,y+.072,.76,'#697980');
    box(x-.082,y-.082,.69,x+.082,y+.082,.77,'#d3d8d8');
    box(x-.082,y-.082,.53,x+.082,y+.082,.6,'#cdd4d0');
  }
  for (const side of [-1,1]) {
    const x = laneX+side*(halfLane+.25);
    for (let y=plazaY;y>laneStart+4;y-=3) post(x,y);
  }
  const pole = laneX+halfLane+.52;
  for (let y=laneStart+12;y<plazaY+9;y+=17) {
    box(pole-.065,y-.065,0,pole+.065,y+.065,4.15,'#38494e');
    box(pole-.77,y-.14,4.08,pole+.12,y+.14,4.26,'#304449');
    box(pole-.68,y-.13,4.01,pole-.15,y+.13,4.08,'#fff0bb');
  }
  for (const y of [laneStart+8.5,plazaY-1.5]) {
    const x=laneX+halfLane+.46;
    box(x-.33,y-.74,0,x+.33,y+.74,.44,'#765749');
    for (let i=0;i<3;i++) {
      const a=y-.66+i*.43;
      const cap = i===1 ? 1.24 : .97;
      const crown = (radius,z,h,ink)=>solid(Array.from({length:8},(_,k)=>{
        const angle=Math.PI*k/4+i;
        return [x+radius*Math.cos(angle),a+.23+radius*Math.sin(angle)];
      }),z,h,ink);
      crown(.32,.44,cap,['#546f43','#66874b','#486747'][i]);
      crown(.23,cap,cap+.13,'#839f5a');
    }
  }
  // A static signal marks the crossing at the T.
  const cross = 2*junctionY-laneStart-1;
  box(pole-.09,cross-.09,0,pole+.09,cross+.09,4.6,'#485353');
  box(pole-2,cross-.1,4.44,pole,cross+.1,4.6,'#66706d');
  box(pole-2.58,cross-.18,4.19,pole-1.23,cross+.18,4.76,'#242f36');
  for (let i=0;i<3;i++) {
    const x=pole-2.23+i*.39;
    box(x-.13,cross+.18,4.34,x+.13,cross+.22,4.6,i===0?'#fe523c':'#455357');
  }
}

pavement();
laneFurniture();
plan.buildings.forEach((b,i)=>{
  if (b.id.startsWith('shop_')) shop(b,i);
  else if (['namco','sofmap','radio_kaikan'].includes(b.id)) landmark(b);
});
transit(plan);

// Card lane is the six-metre gap behind the plaza shops. These display
// cases face south. Their shallow canopies keep the walking strip clear.
function cardLane(b) {
  const [[x,y],[u]] = b.footprint;
  const span = (u-x)/5;
  for (let i=0;i<5;i++) {
    const a=x+i*span, end=a+span;
    const awning=['#1a5888','#1c776f','#963b36','#405885','#b94730'][i];
    box(a+.1,y-.32,0,end-.1,y,3.15,'#253646');
    box(a+.35,y-.35,.52,end-.35,y-.32,2.5,'#42647b');
    for (let row=0;row<3;row++) {
      for (let k=0;k<7;k++) {
        const left=a+.54+k*(span-1)/7, z=.66+.57*row;
        const col=['#d69247','#abcad4','#c1a48a','#a9b865'][(i+row*2+k)%4];
        quad([left,y-.38,z],[left+.54,y-.38,z],[left+.54,y-.38,z+.42],[left,y-.38,z+.42],col);
      }
    }
    box(a,y-.9,2.77,end,y,3.35,awning);
    sign([a+.2,y-.92],[end-.2,y-.92],2.8,3.32,['カード','BOOKS','トレカ','ホビー','中古'][i],'#fff6df',awning);
    box(a+.3,y-.76,2.68,end-.3,y-.66,2.76,'#ffefb6');
    for (let z=5;z<b.height-2.5;z+=4) {
      box(a+.3,y-.15,z,end-.3,y,z+2.1,'#47616d');
    }
  }
}
cardLane(plan.buildings.find(b=>b.id==='radio_kaikan'));
