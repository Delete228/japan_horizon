import {
  area, extent, flattenIrregular, footprintArea, movePoint, rectangular, removePoint,
  replaceFootprint, round, scalePlan, setRole, splitEdge, template
} from "./model.js";

const number = n => Number(n).toLocaleString("en-US",{ maximumFractionDigits:3 });
const midpoint = (a,b) => a.map((v,i) => round((v + b[i])/2));
const edgeName = (i,ring) => `${i+1} → ${(i+1)%ring.length + 1}`;
const options = (items,value) => items.map(([id,text]) =>
  `<option value="${id}" ${id === value ? "selected" : ""}>${text}</option>`).join("");

export function passageGap(arch) {
  const west = extent(arch.left.outer_m), east = extent(arch.right.outer_m);
  const width = round(east.left - west.left - west.w);
  return {width, center: east.left - width / 2};
}

export function footprint(root, app) {
  const el = id => root.querySelector("#" + id);
  const observer = new ResizeObserver(paint);
  let part, ring, style, generator, locked, drawing, hover, view, drag, arch;
  let ringIndex = 0, selected = 0, snap = .5, scale = 1;

  function change(fn) {
    app.change(() => {
      fn();
      if (generator === "facade_v1") flattenIrregular(part, style);
    });
  }
  function issue(message) {
    el("hint").textContent = message;
  }
  function select(i) {
    selected = i;
    paint();
    root.querySelectorAll(".index").forEach((button,j) => button.setAttribute("aria-pressed",i === j));
    if (el("edge")) el("edge").value = i;
    edgeEditor();
  }
  function edgeEditor() {
    if (!el("role")) return;
    const f = part.faces?.find(f => f.edge === selected);
    const role = f?.role ?? "blank";
    el("role").value = role;
    el("clearance").disabled = ["party","blank"].includes(role);
    el("clearance").value = f?.clear_m ?? 0;
  }
  function split(i, p) {
    change(() => {
      selected = i+1;
      if (ringIndex === 0) splitEdge(part,i,p);
      else ring.splice(i+1,0,p);
    });
  }
  function remove(i) {
    if (ring.length < 4) return;
    change(() => {
      if (ringIndex === 0) removePoint(part,i);
      else ring.splice(i,1);
      selected = Math.min(i,ring.length-1);
    });
  }
  function finish() {
    if (!drawing || drawing.length < 3) return;
    const points = drawing;
    change(() => {
      if (ringIndex === 0) replaceFootprint(part, points, generator);
      else part.holes_m[ringIndex-1] = area(points) < 0 ? points : points.reverse();
      selected = 0;
    });
  }
  function refreshDraft() {
    el("finish").disabled = drawing.length < 3;
    el("back").disabled = !drawing.length;
    issue(drawing.length < 3
      ? "Click to place at least three points. The first edge faces the street."
      : "Click the first point or choose Finish to close the shape.");
    paint();
  }

  function paint() {
    const canvas = el("plan");
    if (!canvas?.clientWidth) return;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    const dpi = Math.min(3,devicePixelRatio);
    canvas.width = Math.round(dpi*w);
    canvas.height = Math.round(dpi*h);
    const ctx = canvas.getContext("2d");
    ctx.scale(dpi,dpi);
    const box = extent((arch?.lintel ?? part).outer_m);
    if (!drag) {
      const s = scale*Math.min((w - 74)/Math.max(.5,box.w),(h - 65)/Math.max(.5,box.h));
      view = {
        s, toPixel:([x,y]) => [(x - box.x)*s + w/2, (box.y-y)*s + h/2],
        toPlan:([u,v]) => [(u-w/2)/s + box.x, (h/2-v)/s + box.y]
      };
    }
    const { s,toPixel } = view;
    const pitch = Math.pow(10,Math.round(Math.log10(14/s)));
    const [ox,oy] = toPixel([0,0]);
    const step = pitch*s;
    function line(a,b,color,width) {
      ctx.beginPath(); ctx.moveTo(...a); ctx.lineTo(...b);
      ctx.strokeStyle = color; ctx.lineWidth = width; ctx.stroke();
    }
    ctx.lineJoin = "round";
    for (let i = Math.floor(-ox/step); ox+i*step < w; i++) {
      const x = ox+i*step;
      line([x,0],[x,h], i%5 ? "#e7ebef" : "#d9dfe5",1);
    }
    for (let i = Math.floor(-oy/step); oy+i*step < h; i++) {
      const y = oy+i*step;
      line([0,y],[w,y], i%5 ? "#e7ebef" : "#d9dfe5",1);
    }
    if (arch) {
      for (const side of [arch.left, arch.right]) {
        const bounds = extent(side.outer_m);
        const [x,y] = toPixel([bounds.left,bounds.top]);
        ctx.fillStyle = "#dce3ea";
        ctx.fillRect(x,y,bounds.w*s,bounds.h*s);
      }
      const {width:gap,center} = passageGap(arch);
      const [x,y] = toPixel([center,box.y]);
      ctx.textBaseline = "middle"; ctx.textAlign = "center";
      ctx.font = "bold 11px system-ui"; ctx.fillStyle = "#435166";
      if (gap*s > 44) ctx.fillText(number(gap)+" m",x,y);
    }
    const active = drawing || ring;
    const points = active.map(toPixel);
    ctx.beginPath();
    for (const r of [part.outer_m,...(part.holes_m ?? [])]) {
      r.forEach((p,i) => i ? ctx.lineTo(...toPixel(p)) : ctx.moveTo(...toPixel(p)));
      ctx.closePath();
    }
    ctx.fillStyle = drawing ? "#99aabc14" : "#e74b3114";
    ctx.fill("evenodd");
    ctx.strokeStyle = drawing ? "#acb9c8" : "#995549"; ctx.lineWidth = 1.4;
    if (drawing) ctx.setLineDash([4,4]);
    ctx.stroke(); ctx.setLineDash([]);
    if (drawing) {
      ctx.beginPath();
      points.forEach((p,i) => i ? ctx.lineTo(...p) : ctx.moveTo(...p));
      if (points.length && hover) ctx.lineTo(...toPixel(hover));
      ctx.lineWidth=2.5; ctx.strokeStyle="#de482b"; ctx.stroke();
    }
    const index = part.faces?.find(f => f.role === "front")?.edge;
    if (!drawing && index !== undefined) {
      const [x,y] = toPixel(part.outer_m[index]);
      const [u,v] = toPixel(part.outer_m[(index+1)%part.outer_m.length]);
      const length = Math.hypot(x-u,y-v);
      line([x,y],[u,v],"#df482b",3.5);
      if (length > 55) {
        ctx.save(); ctx.translate((x+u)/2,(y+v)/2); ctx.rotate(Math.atan2(v-y,u-x));
        ctx.translate(0,17);
        if (u < x) ctx.rotate(Math.PI);
        ctx.fillStyle="#b93318"; ctx.font="bold 10px system-ui"; ctx.textAlign="center"; ctx.textBaseline="middle";
        ctx.fillText("FRONT",0,0); ctx.restore();
      }
    }
    function node(x,y,color,stroke,text,radius) {
      ctx.beginPath(); ctx.arc(x,y,radius,0,2*Math.PI);
      ctx.fillStyle=color; ctx.fill();
      ctx.strokeStyle=stroke; ctx.lineWidth=1.4; ctx.stroke();
      ctx.fillStyle = color === "#fff" ? stroke : "#fff";
      ctx.textAlign="center"; ctx.textBaseline="middle"; ctx.font="bold 10px system-ui";
      ctx.fillText(text,x,y+.6);
    }
    if (!drawing && !locked && generator === "facade_v1") {
      points.forEach(([a,b],i) => {
        const [x,y]=points[(i+1)%points.length];
        if (Math.hypot(a-x,b-y) > 49) node((x+a)/2,(y+b)/2,"#fff","#b7523f","+",6.5);
      });
    }
    if (!locked) points.forEach(([x,y],i) => {
      const highlight = i === (drawing ? 0 : selected);
      node(x,y,highlight ? "#de482b" : "#fff",highlight ? "#de482b" : "#793d2e",i+1,9);
    });
    ctx.font="10px ui-monospace,monospace"; ctx.textAlign="left"; ctx.textBaseline="top";
    ctx.fillStyle="#667685"; ctx.fillText(number(pitch)+" m grid",8,7);
    if (hover || drag) {
      const p = drag ? ring[drag.index] : hover;
      ctx.textAlign="right"; ctx.fillText(p.join(", "),w-8,7);
    }
    el("area").textContent = number(round(footprintArea(part))) + " m²";
  }

  function bindMap() {
    const canvas = el("plan");
    const local = e => {
      const rect = canvas.getBoundingClientRect();
      return [e.clientX - rect.left - canvas.clientLeft, e.clientY - rect.top - canvas.clientTop];
    };
    function snapped(e) {
      const grid = e.altKey ? 0 : snap;
      return view.toPlan(local(e)).map(v => round(grid ? Math.round(v/grid)*grid : v));
    }
    function nearest(e, ring, limit = 13) {
      const [x,y] = local(e);
      let result = -1;
      ring.forEach((p,i) => {
        const [u,v] = view.toPixel(p);
        const d = Math.hypot(x-u,y-v);
        if (d < limit) { result = i; limit = d; }
      });
      return result;
    }
    canvas.onpointerdown = e => {
      if (locked || !view || drag || e.button !== 0) return;
      if (drawing) {
        if (drawing.length >= 3 && nearest(e,[drawing[0]]) === 0) return finish();
        if (drawing.length < 96 && nearest(e,drawing,4) < 0) drawing.push(snapped(e));
        refreshDraft(); return;
      }
      const i = nearest(e,ring);
      if (i >= 0) {
        select(i);
        drag = { pointer:e.pointerId, index:i, changed:false, stop:e.clientX, top:e.clientY };
        canvas.setPointerCapture(e.pointerId);
        return;
      }
      const centers = ring.map((p,j) => midpoint(p,ring[(j+1)%ring.length]));
      const edge = nearest(e,centers,11);
      if (edge >= 0 && generator === "facade_v1") split(edge,centers[edge]);
    };
    canvas.onpointermove = e => {
      if (locked || !view) return;
      if (drawing) { hover=snapped(e); paint(); return; }
      canvas.style.cursor = drag ? "grabbing" : nearest(e,ring) >= 0 ? "grab" : "default";
      if (!drag || e.pointerId !== drag.pointer) return;
      if (!drag.changed) {
        if (Math.hypot(e.clientX-drag.stop,e.clientY-drag.top) < 2) return;
        app.before();
        drag.changed = true;
      }
      movePoint(ring,drag.index,snapped(e),generator !== "facade_v1");
      if (generator === "facade_v1") flattenIrregular(part,style);
      root.querySelectorAll(".coord").forEach((input,j) => input.value = ring[j >> 1][j%2]);
      const {w,h} = extent(part.outer_m);
      el("width").value = w;
      el("depth").value = h;
      paint();
      app.live();
    };
    canvas.onpointerleave = () => { hover = null; paint(); };
    canvas.onlostpointercapture = e => {
      if (!drag || e.pointerId !== drag.pointer) return;
      const changed = drag.changed;
      drag = null;
      if (changed) app.commit();
      else paint();
    };
  }

  function show({ record, partIndex, activeStyle, reset = false }) {
    part = record.parts?.[partIndex];
    style = activeStyle;
    generator = style?.generator;
    arch = generator === "arch_passage_v1" ? Object.fromEntries(record.parts.map(p => [p.id,p])) : null;
    locked = record.build?.mode !== "generator" || !!arch;
    drawing = drag = hover = null;
    observer.disconnect();
    if (reset) { scale = 1; ringIndex = selected = 0; }
    if (!part) {
      root.innerHTML = `<section><h2>Street study</h2>
        <p>Compare the rooflines and storefronts in this synthetic block. Switch off lettering to check which silhouettes still stand out.</p>
        <p>Choose a building in the library to edit its footprint.</p></section>`;
      return;
    }
    const rings = [part.outer_m,...(part.holes_m??[])];
    if (ringIndex >= rings.length) ringIndex = 0;
    ring = rings[ringIndex]; selected = Math.min(selected,ring.length-1);
    const { w,h } = extent(part.outer_m);
    const poly = generator === "facade_v1";
    const active = !locked && poly;
    const field = (label,id,value) => `<label>${label}<div class="input"><input type="number" min="0.1" step="any" id="${id}" value="${value}" ${locked ? "disabled" : ""}><span>m</span></div></label>`;
    root.innerHTML = `<section class="map">
      <div class="tools"><h2>Footprint</h2><div class="spacer"></div><small id="area"></small>
        ${app.iconButton("plan-out","minus","Zoom out of plan")}
        ${app.iconButton("plan-in","plus","Zoom into plan")}
        ${app.iconButton("plan-fit","fit","Fit footprint")}
      </div>
      ${active ? `<div class="group" id="plan-options" aria-label="Replace footprint">
        <button data-shape="box" aria-pressed="${rectangular(part.outer_m) && rings.length === 1}" title="Replace with a rectangle">Box</button>
        <button data-shape="wing" aria-pressed="${part.outer_m.length === 6 && rings.length === 1}" title="Replace with an L shape">L shape</button>
        <button data-shape="court" aria-pressed="${rings.length > 1}" title="Add a rectangular courtyard">Court</button>
        <button id="draw" aria-pressed="false" title="Draw a new outline">${app.icon("draw")}Draw</button>
      </div>` : ""}
      <canvas id="plan" aria-label="Footprint plan in meters${locked ? "" : ". Edit each point in the coordinate table below."}"></canvas>
      ${!locked ? `<div id="plan-tools" class="tools">
        <label for="snap">Snap</label><select id="snap">${options([[0,"Off"],[.1,"0.1 m"],[.25,"0.25 m"],[.5,"0.5 m"],[1,"1 m"],[2,"2 m"]],snap)}</select>
        <div class="spacer"></div>
        <button class="outline" id="reset-plan" title="Restore original footprint">${app.icon("reset")}Reset</button>
      </div>
      <div id="draft" class="row" hidden>
        ${app.iconButton("back","undo","Remove last point")}
        <button class="outline" id="cancel">Cancel</button>
        <button class="primary" id="finish">Finish</button>
      </div>
      <p id="hint">${poly ? "Drag points or click + to split an edge. Irregular outlines use a flat roof." : "Drag a corner to resize the rectangle. This generator needs four right angles."}</p>` : arch ? `<p>The highlighted part shares its outline with the arch assembly. Adjust Spring height in Shape to move the lintel.</p>` : `<p>This model has a fixed footprint. Choose a generated style to edit individual points.</p>`}
      <div class="row">${field("Width","width",w)}${field("Depth","depth",h)}</div>
    </section>`;
    if (!locked) {
      root.insertAdjacentHTML("beforeend", `<section id="edit-points">
        ${rings.length > 1 ? `<label>Outline<select id="ring">${options(rings.map((_,i) => [i,i ? "Courtyard "+i : "Exterior"]),ringIndex)}</select></label>` : ""}
        ${!ringIndex ? `<div class="row"><label>Front edge<select id="front">${options(
          [[-1,"None"], ...ring.map((_,i) => [i,edgeName(i,ring)])],
          part.faces?.find(f => f.role === "front")?.edge ?? -1
        )}</select></label><label>Edit edge<select id="edge">${options(ring.map((_,i) => [i,edgeName(i,ring)]),selected)}</select></label></div>
        <div class="row"><label>Role<select id="role">${options([["front","Front"],["side","Side"],["party","Party wall"],["rear","Rear"],["alley","Alley"],["blank","Blank"]])}</select></label>
        ${field("Clearance","clearance",0)}</div>` : ""}
        <div id="vertex-head"><h3>Points</h3>${poly ? `<button id="insert" class="outline" title="Split the selected edge">${app.icon("plus")}Add point</button>` : ""}</div>
        <div id="point-list">
          <div class="coords"><span>#</span><span>Right (m)</span><span>Depth (m)</span></div>
          ${ring.map((p,i) => `<div class="coords">
            <button class="index" title="Select point ${i+1}" aria-pressed="${i === selected}">${i+1}</button>
            ${p.map((v,j) => `<input class="coord" type="number" aria-label="Point ${i+1} ${j ? "depth" : "right"} in meters" step="any" value="${v}">`).join("")}
            ${poly ? `<button class="mini icon remove" ${ring.length <= 3 ? "disabled" : ""} title="Delete point ${i+1}" aria-label="Delete point ${i+1}">${app.icon("close")}</button>` : ""}
          </div>`).join("")}
        </div>
      </section>`);
      bindControls();
    }
    el("plan-out").onclick = () => { scale=Math.max(.1,scale/1.35); paint(); };
    el("plan-in").onclick = () => { scale=Math.min(4,scale*1.35); paint(); };
    el("plan-fit").onclick = () => { scale=1; paint(); };
    bindMap();
    observer.observe(el("plan"));
    paint();
  }

  function updatePoints(edit) {
    app.before();
    edit();
    if (generator === "facade_v1") flattenIrregular(part,style);
    const size = extent(part.outer_m);
    el("width").value = size.w;
    el("depth").value = size.h;
    root.querySelectorAll(".coord").forEach((input,j) => input.value = ring[j >> 1][j%2]);
    if (el("plan-options")) {
      root.querySelector('[data-shape="box"]').setAttribute("aria-pressed",rectangular(part.outer_m) && !part.holes_m?.length);
    }
    paint();
    app.planChanged();
  }

  function bindControls() {
    el("snap").onchange = e => { snap = +e.target.value; };
    el("reset-plan").onclick = () => { scale=1; selected=ringIndex=0; app.resetPlan(); };
    for (const [i,key] of ["width","depth"].entries()) {
      el(key).onchange = e => updatePoints(() => {
        const size = +e.target.value;
        if (size > 0 && size <= 20000) scalePlan(part,i,size);
      });
    }
    root.querySelectorAll("[data-shape]").forEach(button => button.onclick = () => change(() => {
      selected=ringIndex=0; scale=1;
      template(part,button.dataset.shape,generator);
    }));
    if (el("ring")) el("ring").onchange = e => { ringIndex = +e.target.value; selected=0; app.render(); };
    if (el("edge")) {
      edgeEditor();
      el("front").onchange = e => change(() => {
        const index = +e.target.value;
        if (index >= 0) setRole(part,selected=index,"front",generator);
        else setRole(part,part.faces.find(f => f.role === "front").edge,"side",generator);
      });
      el("edge").onchange = e => select(+e.target.value);
      el("role").onchange = e => change(() => setRole(part,selected,e.target.value,generator));
      el("clearance").onchange = e => change(() => {
        part.faces.find(f => f.edge === selected).clear_m = round(+e.target.value);
      });
    }
    root.querySelectorAll(".index").forEach((button,i) => button.onclick = () => select(i));
    root.querySelectorAll(".remove").forEach((button,i) => button.onclick = () => remove(i));
    root.querySelectorAll(".coord").forEach((input,j) => {
      input.onfocus = () => select(j >> 1);
      input.onchange = () => updatePoints(() => {
        const p = [...ring[j >> 1]];
        if (input.value !== "" && Math.abs(+input.value) <= 10000) p[j%2] = round(+input.value);
        movePoint(ring,j >> 1,p,generator !== "facade_v1");
      });
    });
    if (el("insert")) {
      el("insert").onclick = () => split(selected,midpoint(ring[selected],ring[(selected+1)%ring.length]));
      el("draw").onclick = () => {
        if (drawing) return app.render();
        drawing = [];
        el("draw").setAttribute("aria-pressed","true");
        el("draft").hidden = false;
        el("edit-points").hidden = true;
        el("width").disabled = el("depth").disabled = true;
        refreshDraft();
      };
      el("finish").onclick = finish;
      el("back").onclick = () => { drawing.pop(); refreshDraft(); };
      el("cancel").onclick = app.render;
    }
  }
  return { show };
}
