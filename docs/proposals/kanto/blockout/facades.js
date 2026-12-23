// SPDX-License-Identifier: GPL-3.0-only
// Across the plaza, increasing u moves right (west). Depth projects north.
// Keep the supplied shell intact. The arcade bevel belongs to its display.
function landmark(b) {
  const [[west, south], [east], [, north]] = b.footprint;
  const w = east - west, h = b.height;
  const cream = "#fff8e7", ink = "#142536", glass = "#33627a", gold = "#ffcc31";
  const p = (u, z, d) => [east - u, north + d, b.base + z];
  function panel(u, z, v, top, depth, color) {
    quad(p(u,z,depth), p(v,z,depth), p(v,top,depth), p(u,top,depth), color);
  }
  function trim(u, z, v, top, depth, color) {
    box(...p(v,z,0), ...p(u,top,depth), color);
  }
  function label(u, z, v, top, d, text, fg, bg) {
    sign([east-u,north+d], [east-v,north+d], b.base+z, b.base+top, text, fg, bg);
  }
  function stripe(u, z, v, end, height, d, color) {
    quad(p(u,z,d), p(v,end,d), p(v,end+height,d), p(u,z+height,d), color);
  }
  function disk(x, z, r, d, color) {
    for (let i = -10; i < 10; i++) {
      const edge = j => r * Math.sqrt(1 - (j/10)**2);
      const a = x + r*i/10, c = x + r*(i+1)/10;
      quad(p(a,z-edge(i),d), p(c,z-edge(i+1),d),
           p(c,z+edge(i+1),d), p(a,z+edge(i),d), color);
    }
  }

  const radio = b.id === "radio_kaikan";
  shell(b, radio ? "#b8b4ac" : "#eae8df");
  const front = east - b.footprint[3][0];
  // Window bays, lit display cases and dark entrance thresholds.
  panel(0, 0, front, 4.4, .05, ink);
  const bays = Math.floor(front / 2.6), span = front / bays;
  for (let i = 0; i < bays; i++) {
    const x = i * span, door = i === 2 || i === 3;
    panel(x+.15, .16, x+span-.15, 3.45, .1, door ? "#1f3443" : glass);
    panel(x+.24, 3.02, x+span-.24, 3.22, .16, "#fff2bd");
    if (!door) {
      panel(x+.3, .48, x+span-.3, 1.25, .16, "#b5c1bc");
      panel(x+.5, 1.36, x+span-.6, 2.35, .16, i%2 ? "#f19151" : "#75c7c5");
    }
    trim(x, .02, x+.11, 3.94, .23, "#84949b");
  }

  if (b.id === "namco") {
    const end = w - 3.5;
    trim(.3, 7.5, end, h-1, .88, ink);
    panel(.8, 8.1, end-.5, h-1.6, .94, "#ea4941");
    stripe(.8, 9, end-.5, 17, 4.2, 1, "#98345b");
    stripe(.8, 17, end-.5, 25, 2.9, 1, "#98345b");
    const x = end / 2;
    disk(x, 19, 5.25, 1.06, "#ffb548");
    stripe(x-3.8, 17.4, x+.9, 24.3, 1.6, 1.12, cream);
    stripe(x-3.8, 17.4, x+4, 19.1, 1.6, 1.12, cream);
    stripe(x-1.7, 12.4, x+4, 19.1, 1.6, 1.12, cream);
    label(x-3, 8.8, x+3, 11.3, 1.08, "ゲーム", cream, "#ea4941");
    // Chamfer faces the station exit to the west of the display center.
    function bevel(a, z, c, top, offset, color) {
      const at = (t, y) => p(end + t*3.5, y, .88 - .87*t + offset);
      quad(at(a,z), at(c,z), at(c,top), at(a,top), color);
    }
    bevel(0,7.5,1,h-1,0,"#fffdf2");
    bevel(.13,9,.86,h-3,.06,"#d64a36");
    for (let z = 10; z < h-4; z += 3) bevel(.26,z,.73,z+1.6,.12,"#ffedaa");
    trim(0,3.7,w,7.55,.94,cream);
    label(3,3.85,w-2,7.4,1,"namco","#db332d",cream);
  } else if (b.id === "sofmap") {
    trim(.25,3.65,w-.25,6.6,.77,"#184999");
    label(1,3.75,w-1,6.5,.85,"Sofmap",cream,"#184999");
    panel(1,6.6,w-.6,h-2.4,.05,glass);
    for (let i = 0; i < 4; i++) {
      const z = 7.4 + i*3.8;
      const left = i%2 ? 13.3 : 3.5, right = 16.8-left;
      trim(1,z-.61,w-.6,z+.3,.18,cream);
      label(15.3,z+.3,17.4,z+3.2,.33,(i+2)+"F",cream,"#145298");
      // Keep a shadow, polished sill and handrail on each glass flight.
      const band = (y, size, depth, color) => {
        stripe(left,z+y,right,z+y+3.8,size,depth,color);
        stripe(left,z+y,left+(i%2 ? 1.4 : -1.4),z+y,size,depth,color);
      };
      band(-.89,1.74,.38,ink);
      band(-.65,1.5,.44,"#dce9e8");
      band(-.46,1.12,.5,"#497792");
      band(.37,.13,.56,"#a4d1da");
      for (let j = 0; j < 6; j++) {
        const u = left + (right-left)*j/6, y = z + 3.8*j/6;
        panel(u-.055,y-.5,u+.055,y+.62,.62,"#d6dfdf");
      }
    }
    trim(1,22.25,15,22.8,.19,cream);
    label(4,23.8,14,h-.18,.1,"ソフマップ","#154487","#f7f4e9");
  } else if (radio) {
    const split = w * .6;
    panel(0,8,front,h-8,.05,"#223849");
    for (let u = .6; u < front-1.6; u += 2) {
      panel(u,h-7.7,u+1.68,h-4.6,.06,glass);
      panel(u,h-4.2,u+1.68,h-1,.06,"#446f85");
    }
    // Small tenant plaques and a single large landscape print.
    trim(.6,9,8.2,h-9,.27,cream);
    const tenants = [["工具店","#226c72"],["模型","#ce6739"],["BOOKS","#315880"],
                     ["トレカ市","#ce3d34"],["模型店","#43746c"],["ホビー館","#704593"]];
    tenants.forEach(([name,bg], i) => label(1,9.5+i*4,7.8,13+i*4,.33,name,cream,bg));
    trim(8.7,9,28.6,h-9,.28,cream);
    panel(9.1,9.4,28.2,h-9.4,.35,"#137e9c");
    disk(20.7,21.5,6.4,.41,"#ff8a56");
    disk(20.7,21.5,5.1,.47,"#ffcd64");
    quad(p(9.1,9.4,.53),p(28.2,9.4,.53),p(18.4,22,.53),p(13,15,.53),cream);
    quad(p(9.1,9.4,.59),p(26.4,9.4,.59),p(18.4,18,.59),p(15,13,.59),"#194572");
    for (let u = 29; u < front; u += .43) trim(u,.15,u+.19,h-.4,.52,"#59616a");

    trim(0,3.85,front,8.6,.91,"#1f242a");
    trim(0,3.95,split,8.64,1.14,gold);
    for (let u = 0; u < split; u += .52) trim(u,4,u+.12,8.6,1.19,"#d79922");
    label(.5,4.5,split-.5,8.1,1.26,"ラジオ会館  秋葉原","#c72c26",gold);
    label(split+.22,4.7,28.9,7.85,.99,"THE AKIBA",cream,"#1f242a");
    trim(0,3.7,split,4.13,1.24,"#af332a");
    for (const x of [.3,split-.85]) trim(x,0,x+.55,3.7,.94,"#965a41");

    // The right turn exposes a quieter side and the cut corner beside the fins.
    const run = b.footprint[4][1] - south;
    for (let t=1; t<run-4; t+=4.5) {
      const y=south+t;
      box(west-.13,y,.12,west,y+4.2,3.6,ink);
      box(west-.18,y+.15,.45,west,y+3.95,2.64,glass);
      box(west-.21,y+.25,2.41,west,y+3.85,2.55,cream);
      box(west-.46,y,2.81,west,y+4.2,3.36,"#34526c");
    }
    for (let z = 5; z < h-3; z += 4) {
      for (let t = 2; t < run-4; t += 5) {
        box(west-.12,south+t,z,west,south+t+3.8,z+2.28,glass);
      }
    }
    box(west-.36,north-6,4,west,north-3,23,ink);
    for (const [i, glyph] of [..."カード館"].entries()) {
      sign([west-.42,north-3.1],[west-.42,north-5.9],18-i*4.4,22-i*4.4,glyph,cream,"#175390");
    }
  }
}
