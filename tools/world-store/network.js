// SPDX-License-Identifier: GPL-3.0-only
"use strict";

const $ = id => document.getElementById(id);
const canvas = $("map");
const display = text => {
    $("notice").textContent = text;
    $("notice").hidden = !text;
};
const human = value => String(value).replaceAll("_", " ");
const metres = z => z == null ? "unknown" : z.toFixed(2) + " m";
const mid = edge => edge.samples[Math.floor(edge.samples.length / 2)];
const color = {road: "#89bce8", rail: "#5ce0bd", focus: "#ffd67b", warn: "#ff8669"};
let data, index, focus, tasks, task, selection = 0, runs, pending, drag;
let w, h, zoom, cx, cy, cz, tilt = false, segments = [];
let ticket = 0;

function context(element) {
    const scale = Math.min(devicePixelRatio || 1, 2);
    const x = element.clientWidth, y = element.clientHeight;
    element.width = Math.round(x * scale);
    element.height = Math.round(y * scale);
    const g = element.getContext("2d");
    g.scale(scale, scale);
    g.lineJoin = "round";
    return [g, x, y];
}

function home() {
    if (!data) return;
    const ext = (op, col) => op(...data.boxes.map(box => box[col]));
    const left = ext(Math.min, 0), bottom = ext(Math.min, 1);
    const right = ext(Math.max, 2), top = ext(Math.max, 3);
    cx = (left + right) / 2;
    cy = (top + bottom) / 2;
    cz = 0;
    zoom = Math.min(canvas.clientWidth / (right-left), canvas.clientHeight / (top-bottom)) * .84;
    draw();
}

function project([x, y, z]) {
    return [w / 2 + (x-cx)*zoom, h / 2 - ((y-cy)*(tilt ? .56 : 1) +
        (tilt ? 3*((z ?? cz)-cz) : 0))*zoom];
}

function redraw() {
    if (!pending) pending = requestAnimationFrame(draw);
}

function draw() {
    pending = null;
    if (!data) return;
    let g;
    [g, w, h] = context(canvas);
    const layer = $("layer").value;
    const studio = layer === "studio", observed = layer === "observed", review = layer === "review";
    const visible = e => $(e.network).checked;
    segments = [];
    const step = 10 ** Math.floor(Math.log10(130 / zoom));
    const unit = [5, 2, 1].find(k => k * step * zoom <= 130) * step;
    const pitch = unit * zoom;
    const [ox, oy] = project([0, 0, cz]);
    g.fillStyle = "#294353";
    for (let x = ox % pitch; x < w; x += pitch) {
        const rise = pitch * (tilt ? .56 : 1);
        for (let y = oy % rise; y < h; y += rise) g.fillRect(x, y, 1.6, 1.6);
    }
    g.strokeStyle = "#43606e";
    g.setLineDash([4, 6]);
    for (const [x, y, right, top] of data.boxes) {
        const [a,b] = project([x,y,cz]), [c,d] = project([right,top,cz]);
        g.strokeRect(a,b,c-a,d-b);
    }
    const active = new Set(task?.edges || []);
    const stroke = (e, points, highlight) => {
        if (!visible(e)) return;
        const warn = review && e.problem;
        g.strokeStyle = highlight ? (e === focus ? color.focus : color.warn) :
            warn ? color.warn : color[e.network];
        g.fillStyle = g.strokeStyle;
        g.globalAlpha = highlight || observed || warn ? 1 : review ? .17 : e.core_m ? .8 : .26;
        g.lineWidth = Math.max(highlight ? 3 : 1, (studio ? points[0][3] : Math.min(8,e.width_m)*.48) * zoom);
        g.setLineDash(e.structure === "tunnel" ? [6, 4] : []);
        g.beginPath();
        let previous;
        for (let i=0; i<points.length; i++) {
            const p = points[i];
            if (observed && e.basis[i] !== "observed") {
                previous = null;
                continue;
            }
            const q = project(p);
            if (observed) g.fillRect(q[0]-1.5,q[1]-1.5,3,3);
            if (previous) {
                g.lineTo(...q);
                if (!highlight && Math.max(previous[0],q[0]) >= 0 && Math.min(previous[0],q[0]) <= w &&
                    Math.max(previous[1],q[1]) >= 0 && Math.min(previous[1],q[1]) <= h)
                    segments.push([previous, q, e]);
            } else {
                g.moveTo(...q);
                if (observed) segments.push([q,q,e]);
            }
            previous = q;
        }
        g.stroke();
    };
    if (studio) {
        for (const r of data.runs) stroke(index.get(r.edge), r.samples, false);
        if ($("road").checked) {
            g.globalAlpha = .96;
            g.fillStyle = "#e0ac76";
            for (const patch of data.patches) {
                const pts = patch.vertices_m.map(project);
                g.beginPath();
                for (const [a,b,c] of patch.triangles) {
                    g.moveTo(...pts[a]); g.lineTo(...pts[b]); g.lineTo(...pts[c]); g.closePath();
                }
                g.fill();
            }
        }
    } else {
        for (const e of data.edges) stroke(e,e.samples,false);
        for (const id of active) if (index.has(id)) stroke(index.get(id),index.get(id).samples,true);
        if (focus) stroke(focus,focus.samples,true);
    }
    g.globalAlpha = 1;
    g.setLineDash([]);
    if (!observed && $("piers").checked) {
        g.fillStyle = "#f2c691";
        for (const pier of data.supports) {
            if (!visible(index.get(pier.edge))) continue;
            g.fillStyle = pier.method ? "#5ce0bd" : "#f2c691";
            const [x,y] = project([pier.x,pier.y,pier.top_m]);
            const foot = project([pier.x,pier.y,pier.foot_m])[1];
            g.fillRect(x-1.6,y-1.6,3.2,Math.max(3.2,foot-y));
        }
    }
    if (!observed && task) {
        g.strokeStyle = task.fixed ? color.rail : color.warn; g.lineWidth = 2;
        g.beginPath(); g.arc(...project(task.point),12,0,Math.PI*2); g.stroke();
    }
    g.fillStyle = "#e6f1f5";
    g.font = "12px system-ui";
    g.fillRect(w-pitch-19,h-37,pitch,2);
    g.textAlign = "right";
    g.fillText(unit + " m  ·  E", w-20, h-43);
    const empty = observed && !data.record.stats.heights.observed;
    display(empty ? "No measured heights here. Switch to Fitted network to see estimates." : "");
}

function profile() {
    const [g,x,y] = context($("plot"));
    if (!focus) return;
    const e = focus;
    $("label").textContent = e.label;
    $("info").textContent = [e.network, e.structure, "layer " + e.layer,
        e.network === "rail" ? "separate" : e.lanes + " lane" + (e.lanes === 1 ? "" : "s"),
        metres(e.width_m)].join(" · ");
    const values = e.samples.map(p => p[2]).filter(Number.isFinite);
    const count = e.basis.filter(b => b === "observed").length;
    const flags = [...new Set([...e.issues,...e.warnings])].map(human);
    $("detail").textContent = count + " of " + e.samples.length + " stations measured. " +
        (e.network === "rail" ? "" : e.material + " (" + human(e.material_basis) + ") · " +
         e.direction + " · access " + e.access + ". ") + flags.join(", ");
    $("source").textContent = e.source + " · " + e.id;
    if (!values.length) return;
    let lo = Math.floor(Math.min(...values)), hi = Math.ceil(Math.max(...values));
    if (hi === lo) { lo--; hi++; }
    const total = e.s_m.at(-1);
    const pt = i => [42 + (x-56)*e.s_m[i]/total, 15 + (hi-e.samples[i][2])*(y-40)/(hi-lo)];
    g.fillStyle = "#b3c5cf";
    g.font = "11px system-ui";
    g.fillText(hi+" m",4,18); g.fillText(lo+" m",4,y-23);
    g.fillText("0",40,y-6); g.textAlign = "right"; g.fillText(total.toFixed(1)+" m",x-9,y-6);
    for (const pos of [15,y-25]) g.fillRect(42,pos,x-56,.4);
    if ($("layer").value !== "observed") {
        g.lineWidth = 2; g.strokeStyle = color.focus; g.beginPath();
        let start = true;
        e.samples.forEach((p,i) => {
            if (p[2] == null) { start = true; return; }
            if (start) g.moveTo(...pt(i)); else g.lineTo(...pt(i));
            start = false;
        });
        g.stroke();
    }
    e.basis.forEach((b,i) => {
        if (b === "observed") {
            g.beginPath(); g.fillStyle=color.rail; g.arc(...pt(i),2.4,0,2*Math.PI); g.fill();
        } else if (b === "authored" && $("layer").value !== "observed") {
            g.fillStyle="#e4a9ff"; g.save(); g.translate(...pt(i)); g.rotate(Math.PI/4);
            g.fillRect(-3,-3,6,6); g.restore();
        }
    });
}

function review(step = 0) {
    const type = $("type").value;
    const list = tasks[type];
    selection = !step || !list.length ? -1 : selection < 0 ?
        (step > 0 ? 0 : list.length-1) : (selection + step + list.length) % list.length;
    task = list[selection];
    $("prev").disabled = $("next").disabled = !list.length;
    $("reason").classList.toggle("resolved",type === "changes");
    $("reason").textContent = task ? (selection+1) + " / " + list.length + " · " + task.label :
        list.length + (type === "changes" ? " improved · " : " open · ") + (list.length ? "Use the arrows to inspect" : "No cases in this group");
    if (task) {
        $("layer").value = task.fixed ? "studio" : "review";
        if (type === "support" || task.support) $("piers").checked = true;
        for (const id of task.edges) if (index.has(id)) $(index.get(id).network).checked = true;
        focus = index.get(task.edges[0]);
        [cx,cy,cz] = task.point;
        zoom = Math.max(1, Math.min(canvas.clientWidth,canvas.clientHeight)/125);
        profile();
    }
    redraw();
}

function comparison() {
    const entry = data.record, fix = entry.repair;
    $("repairs").hidden = !fix;
    $("changed").hidden = !fix;
    if (!fix && $("type").value === "changes") $("type").value = "missing";
    const other = runs.findIndex(row => fix ? row.result === fix.parent : row.repair?.parent === entry.result);
    $("swap").hidden = other < 0;
    $("swap").textContent = fix ? "View original here" : "View repairs here";
    $("swap").onclick = () => {
        if (!data || other < 0) return;
        $("run").selectedIndex = other;
        load({cx,cy,cz,zoom,id:focus?.id});
    };
    if (!fix) return;
    const {before,after} = fix;
    $("delta").textContent = (before.total-after.total) + " cleared · " + after.total + " open";
    $("breakdown").replaceChildren();
    for (const [key,label] of [["turn","Turns"],["conflict","Clearances"],
                               ["unresolved","Missing evidence"],["support","Support gaps"]]) {
        const group = document.createElement("span"), values = document.createElement("b");
        values.textContent = before[key] + " → " + after[key];
        group.append(label,values);
        $("breakdown").append(group);
    }
    $("effort").textContent = after.groups + " open cases · " + entry.seconds.toFixed(1) +
        " s · " + entry.review.calls + " live calls · " + entry.review.cached + " cached · " +
        entry.review.rules + " by rule. Provisional geometry.";
}

function populate(camera) {
    const s = data.record.stats;
    const summary = $("summary");
    summary.replaceChildren();
    for (const [count,label] of [[s.road_km,"Road km"],[s.rail_km,"Rail km"],[s.area_km2,"Area km²"]]) {
        const div = document.createElement("div"), n = document.createElement("b");
        n.textContent = count.toFixed(2);
        div.append(n,label); summary.append(div);
    }
    $("states").textContent = s.compiled.toLocaleString() + " / " + s.movements.toLocaleString() +
        " turns built · " + s.blocked + " blocked · " + s.unresolved_turns + " unresolved rules" +
        (s.missing_turn_windows ? " · incomplete survey" : "") + (s.scene ? "" : " · no validated scene");
    data.edges.sort((a,b) => a.layer-b.layer || a.id.localeCompare(b.id));
    index = new Map(data.edges.map(e => [e.id,e]));
    comparison();
    tasks = {missing:[], clearance:[], support:[], profile:[]};
    for (const [node,from,to] of data.missing) {
        const a = index.get(from), b = index.get(to);
        const reasons = data.issues.filter(i =>
            (i.node === node && (!i.edge || (i.edge === from && (!i.target || i.target === to)))) ||
            (!i.node && [from,to].includes(i.edge) &&
             !["shared_lane","simplified_run","open_ramp"].includes(i.code)));
        const why = [...new Set(reasons.map(i => human(i.code)))].join(", ");
        tasks.missing.push({point:a.samples.at(a.a === node ? 0 : -1), edges:[from,to],
            label:a.label + " → " + b.label + (why ? " · " + why : "")});
    }
    for (const c of data.crossings) {
        if (!["unresolved","conflict"].includes(c.status)) continue;
        const ids = [c.a,c.b].filter(id => index.has(id));
        if (ids.length) tasks.clearance.push({point:[c.x,c.y,c.z_a_m ?? c.z_b_m ?? 0],edges:ids,
            label:human(c.kind) + " · " + human(c.reason || c.status) + " · " + metres(c.clearance_m)});
    }
    for (const p of data.support_issues) {
        const edge = index.get(p.edge);
        const nearest = edge.samples.reduce((a,b) => Math.hypot(a[0]-p.x,a[1]-p.y) <
            Math.hypot(b[0]-p.x,b[1]-p.y) ? a : b);
        tasks.support.push({point:[p.x,p.y,nearest[2]], edges:[p.edge], label:"Check support · " + edge.label});
    }
    for (const e of data.edges) {
        if (e.issues.length) tasks.profile.push({point:mid(e),edges:[e.id],label:e.issues.map(human).join(", ")});
    }
    for (const group of Object.values(tasks))
        for (const t of group) for (const id of t.edges) index.get(id).problem = true;
    tasks.changes = (data.changes || []).map(change => {
        const [x,y] = change.point;
        const edge = index.get(change.edges[0]);
        const nearest = edge.samples.reduce((a,b) =>
            Math.hypot(a[0]-x,a[1]-y) < Math.hypot(b[0]-x,b[1]-y) ? a : b);
        return {point:[x,y,nearest[2]], edges:change.edges, fixed:true, support:change.kind==="support",
            label:change.count + " cleared · " + change.methods.map(human).join(", ")};
    });
    focus = data.edges.filter(e => e.core_m && $(e.network).checked).sort((a,b) =>
        (b.basis.includes("observed") - a.basis.includes("observed")) || b.core_m-a.core_m)[0] || data.edges[0];
    review();
    if (camera) {
        ({cx,cy,cz,zoom} = camera);
        focus = index.get(camera.id) || focus;
        draw();
    } else home();
    profile();
}

async function load(camera) {
    const token = ++ticket;
    const {name,result} = runs[$("run").selectedIndex];
    display("Loading " + human(name) + "…");
    data = focus = drag = null;
    segments = [];
    canvas.width = 1;
    $("plot").width = 1;
    for (const id of ["summary","states","reason","label","info","detail","source"]) $(id).replaceChildren();
    try {
        const response = await fetch("/api/network", {method:"POST",body:JSON.stringify({name,result}),
            headers:{"Content-Type":"application/json","X-World-Viewer":"1"}});
        const payload = await response.json();
        if (token !== ticket) return;
        if (!response.ok) throw Error(payload.error);
        data = payload;
        populate(camera);
        history.replaceState(null,"","#"+name);
    } catch (e) { if (token === ticket) display(e.message); }
}

$("run").onchange = () => load();
$("type").onchange = () => { if (data) review(); };
$("next").onclick = () => { if (data) review(1); };
$("prev").onclick = () => { if (data) review(-1); };
$("home").onclick = () => { if (data) { review(); home(); } };
$("tilt").onclick = () => { tilt = !tilt; $("tilt").setAttribute("aria-pressed",String(tilt)); redraw(); };
for (const name of ["road","rail","piers","layer"]) $(name).onchange = () => { profile(); redraw(); };
canvas.onpointerdown = e => {
    if (!data) return;
    canvas.setPointerCapture(e.pointerId);
    drag = {x:e.offsetX, y:e.offsetY, cx, cy};
};
canvas.onpointermove = e => {
    if (!drag || !data) return;
    cx = drag.cx-(e.offsetX-drag.x)/zoom;
    cy = drag.cy+(e.offsetY-drag.y)/zoom/(tilt ? .56 : 1);
    redraw();
};
canvas.onpointercancel = () => { drag = null; };
canvas.onpointerup = e => {
    if (!drag || !data) return;
    const x=e.offsetX, y=e.offsetY, click = Math.hypot(x-drag.x,y-drag.y) < 5;
    drag = null;
    if (!click) return;
    let best=13, target;
    for (const [[a,b],[u,v],edge] of segments) {
        const dx=u-a, dy=v-b;
        const t=Math.max(0,Math.min(1,((x-a)*dx+(y-b)*dy)/(dx*dx+dy*dy || 1)));
        const distance=Math.hypot(a+t*dx-x,b+t*dy-y);
        if (distance <= best) { best=distance; target=edge; }
    }
    if (target) { focus = target; profile(); redraw(); }
};
canvas.onwheel = e => {
    e.preventDefault();
    if (!data) return;
    const old=zoom;
    zoom=Math.max(.02,Math.min(20,zoom*Math.exp(-e.deltaY*.0015)));
    cx+=(e.offsetX-w/2)*(1/old-1/zoom);
    cy-=(e.offsetY-h/2)*(1/old-1/zoom)/(tilt ? .56 : 1);
    redraw();
};
new ResizeObserver(() => { if (data) { profile(); home(); } }).observe(canvas);
fetch("/api/networks").then(async response => {
    const payload = await response.json();
    if (!response.ok) throw Error(payload.error);
    runs = payload.runs;
    for (const {name} of runs) {
        const option = document.createElement("option");
        option.textContent = human(name).replace(/^\w/, ch => ch.toUpperCase()).replace("5x5","5 × 5");
        option.value = name; $("run").append(option);
    }
    const deepLink = runs.findIndex(row => row.name === location.hash.slice(1));
    if (deepLink >= 0) $("run").selectedIndex = deepLink;
    if (runs.length) await load(); else display("No saved networks. Run network.py pilots first.");
}).catch(err => display(err.message));
