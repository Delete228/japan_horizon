// SPDX-License-Identifier: GPL-3.0-only
const el = id=>document.getElementById(id);
const scene = el('scene'), route = el('route');
const drive = plan.drive;
const stops = [0];
for (let i=1;i<drive.length;i++) {
  const p=drive[i-1], q=drive[i];
  stops.push(stops[i-1]+Math.hypot(q[0]-p[0],q[1]-p[1]));
}
const total = stops.at(-1);
route.max = Math.ceil(total*10)/10;
function sample(m) {
  if (m<=0) return drive[0];
  if (m>=total) return drive.at(-1);
  const i = stops.findIndex(s=>s>=m), t = (m-stops[i-1])/(stops[i]-stops[i-1]);
  return drive[i].map((x,k)=>drive[i-1][k]*(1-t)+x*t);
}
function driver(m) {
  const p = sample(m), a = sample(m-1), b = sample(m+1);
  const dx=b[0]-a[0], dy=b[1]-a[1];
  return {eye:[p[0],p[1],p[2]+1.2],yaw:Math.atan2(dx,dy)*180/Math.PI,
          pitch:Math.atan2(b[2]-a[2],Math.hypot(dx,dy))*180/Math.PI+1.5,fov:90,driver:true};
}
const views = [
  ['JR South','Electric Town South','Look right from the arcade, past the glass escalators. Can you find the entrance with the lettering off?', [135,117,1.65],199,21,111],
  ['Driver','Left lane','Follow the bridge, pass beneath the tracks and take three lefts. Turn right at the paved frontage.'],
  ['Market','Radio Center','Small electronics stalls sit across the pedestrian aisle from the station shops.',[91,115,1.65],295,5,86],
  ['Card lane','Behind Radio Kaikan','A narrow pedestrian connection behind the shops. Look back toward the avenue.',[113,51,1.65],287,5,90],
  ['East side','Across the tracks','Compare the height of Yodobashi with the smaller market stalls on the station side.',[186,160,1.65],78,30,105],
  ['Overview','The station district','North is up. Follow the paved frontage past Radio Kaikan and turn south beside namco.',[86,-185,353],0,-53,74],
  ['Beside namco','South along the tracks','The arcade stands on the right. Follow the pavers between the shops and the café to the crossing.',[laneX-1.65,107,1.65],174,2,88],
  ['Chuo','Past the station turn','The shopping avenue opens beyond the last bridge supports. Keep going to the crossroads and return on the west street.',[-6.5,268,1.7],1,7,83],
  ['Showa','Under the expressway','The eastern corner has a high overhead road and service shutters. The lower span ahead carries Sobu.',[307,232,1.7],200,10,95],
  ['Toward JR','North from the crossing','The café is on your right. Turn left at the top for Radio Kaikan. JR stays pedestrian. Drag to look back at the signal.',[laneX+.24,10,1.65],359,2,85]
];
const jumps = [['Bridge',0],['Rail',188],['Approach',465],['Before',480],['Turning',486],['After',499],['Return',620],['End',total]];
let mode=0, pan=0, tilt=0, frame=0, settle=0;
function camera() {
  const [, , ,eye,yaw,pitch,fov] = views[mode];
  const cam = mode===1 ? driver(+route.value) : {eye,yaw,pitch,fov};
  cam.yaw += pan;
  cam.pitch = Math.max(-89,Math.min(85,cam.pitch+tilt));
  return cam;
}
function map(cam) {
  const g=el('map').getContext('2d');
  g.setTransform(1,0,0,-1,-west,north);
  g.fillStyle='#f4efe3';
  g.fillRect(west,south,east-west,north-south);
  g.fillStyle='#98cbd1';
  path(riverRing);
  g.fill();
  function path(points) {
    g.beginPath();
    for (const [x,y] of points) g.lineTo(x,y);
  }
  for (const b of plan.buildings) {
    path(b.footprint);
    g.fillStyle = b.id==='radio_kaikan'?'#f2c450':'#c7c6b9';
    g.fill();
  }
  for (const r of plan.roads) {
    path(r.points);
    g.lineWidth=r.width;
    g.strokeStyle=r.kind==='access'?'#a8957c':'#81949a';
    g.stroke();
  }
  path(plan.loadingBay);
  g.fillStyle='#a8957c';
  g.fill();
  g.fillStyle='#253b5077';
  for (const r of [...plan.rail,showa]) {path(r.footprint);g.fill();}
  path(drive);
  g.lineWidth=5;
  g.strokeStyle='#1359a6';
  g.stroke();
  if (mode===5) return;
  const [x,y] = cam.eye;
  g.save();
  g.translate(x,y);
  g.rotate(-cam.yaw*Math.PI/180);
  path([[0,24],[-12,-12],[0,-7],[12,-12],[0,24]]);
  g.strokeStyle='#fff';
  g.stroke();
  g.fillStyle='#d83b23';
  g.fill();
  g.restore();
}
function draw(fast) {
  const cam=camera();
  const ratio=scene.clientWidth/scene.clientHeight;
  const width=Math.round(Math.min(fast?810:2200,scene.clientWidth*(fast?1:1.65)));
  render(scene,cam,el('letters').checked,width,Math.round(width/ratio));
  map(cam);
}
function refresh(fast=false) {
  cancelAnimationFrame(frame);
  clearTimeout(settle);
  frame=requestAnimationFrame(()=>draw(fast));
  if (fast) settle=setTimeout(()=>refresh(),130);
}
function choose(index,m,fast=false) {
  mode=index;
  pan=tilt=0;
  if (m!==undefined) route.value=m>=total ? route.max : m;
  const at = Math.min(total,+route.value);
  el('caption').textContent=views[mode][1];
  el('prompt').textContent=views[mode][2];
  el('distance').textContent=mode===1 ? at.toFixed(1)+' / '+total.toFixed(1)+' m' : 'Driver route · '+Math.round(total)+' m';
  Array.from(el('views').children).forEach((b,i)=>b.setAttribute('aria-pressed',i===mode));
  Array.from(el('jumps').children).forEach((b,i)=>b.setAttribute('aria-pressed',mode===1 && Math.abs(at-jumps[i][1])<.1));
  refresh(fast);
}
function button(id,label,action) {
  const b=document.createElement('button');
  b.textContent=label;
  b.onclick=action;
  el(id).append(b);
}
views.forEach(([name],i)=>button('views',name,()=>choose(i)));
jumps.forEach(([name,m])=>button('jumps',name+' · '+Math.round(m)+' m',()=>choose(1,m)));
el('reset').onclick=()=>choose(mode);
el('letters').onchange=()=>refresh();
route.oninput=()=>choose(1,+route.value,true);
window.addEventListener('keydown',e=>{
  if (e.altKey || e.ctrlKey || e.metaKey || !['ArrowLeft','ArrowRight'].includes(e.key)) return;
  e.preventDefault();
  choose(1, +route.value + (e.key==='ArrowRight'?1:-1)*(e.shiftKey?10:1),true);
});
let drag;
scene.onpointerdown=e=>{
  scene.setPointerCapture(e.pointerId);
  drag=[e.clientX,e.clientY,pan,tilt];
};
scene.onpointermove=e=>{
  if (!drag) return;
  pan=drag[2]-(e.clientX-drag[0])*115/scene.clientWidth;
  tilt=drag[3]+(e.clientY-drag[1])*90/scene.clientHeight;
  refresh(true);
};
scene.onlostpointercapture=()=>{drag=null;refresh();};
window.addEventListener('resize',()=>refresh(true));
choose(0);
