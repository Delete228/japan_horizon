import { editAppearance, editTrait, keepEdits, material, origin, readImport, traitGroups, useSiteValues } from "./traits.js";
import { footprint } from "./plan.js";
import { createViewer } from "./viewer.js";
import { setSpring, floorCount, rectangular, resizeFloors, rises, roofTypes, round, setGround } from "./model.js";

const $ = id => document.getElementById(id);
const all = s => document.querySelectorAll(s);
const clone = v => structuredClone(v);
const paths = {
  undo:"M9 5 3 11l6 6M4 11h10c4 0 6 3 6 7",
  redo:"m15 5 6 6-6 6m5-6H10c-4 0-6 3-6 7",
  reset:"M3 4v6h6M4 10a8.5 8.5 0 1 1 1.5 8.5",
  upload:"M4 15v5h16v-5M12 3v12m-5-7 5-5 5 5",
  download:"M4 15v5h16v-5M12 3v12m-5-5 5 5 5-5",
  file:"M5 3h10l4 4v14H5ZM14 3v6h5m-9 3-2 2 2 2m4-4 2 2-2 2",
  plus:"M5 12h14M12 5v14", minus:"M5 12h14", close:"M5 5l14 14M19 5 5 19",
  left:"m15 5-7 7 7 7",right:"m9 5 7 7-7 7",down:"m5 9 7 7 7-7",
  layers:"m2 8 10-5 10 5-10 5ZM2 12l10 5 10-5M2 16l10 5 10-5",
  grid:"M3 3h18v18H3ZM9 3v18m6-18v18M3 9h18M3 15h18",
  type:"M4 8V5h16v3M12 5v14M8 19h8",
  bookmark:"M6 4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v17l-6-4-6 4Z",
  camera:"M2 7h5l2-3h6l2 3h5v13H2ZM16 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0",
  fit:"M4 9V4h5m6 0h5v5M4 15v5h5m6 0h5v-5M8 8h8v8H8Z",
  cube:"m12 2 9 5v10l-9 5-9-5V7Zm0 10 9-5m-9 15V12L3 7",
  front:"M5 21V3h14v18M2 21h20m-13 0v-6h6v6M9 7h1m4 0h1m-6 4h1m4 0h1",
  top:"M4 4h16v16H4Zm0 0 5 5h6l5-5M4 20l5-5h6l5 5M9 9v6m6-6v6",
  car:"M3 18V9l3-5h12l3 5v9H3ZM3 10h18M6 14h2m8 0h2M5 18v2m14-2v2",
  road:"M3 21 8 3m8 0 5 18M12 3v2m0 4v3m0 4v5",
  spin:"M8 7c-8 1-9 9 4 10 12 0 14-8 4-10M8 13l4 4-4 4",
  draw:"m4 16-1 5 5-1L21 7l-4-4ZM14 6l4 4",
  settings:"M4 6h10m4 0h2M4 17h3m4 0h9M14 4h4v4h-4zM7 15h4v4H7z",
  shape:"M3 3h4v4H3Zm11 1h4v4h-4ZM3 16h4v4H3Zm14-1h4v4h-4ZM7 5l7 1m2 2 3 7m-2 2L7 18M5 7v9",
  search:"M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0m-2 5 6 6",
  dice:"M4 3h16a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1M7 7h.5M16 7h.5M7 17h.5m8.5 0h.5M12 12h.5",
  shop:"M5 21v-9m14 0v9M3 21h18M6 5h12l3 5H3Zm-3 5q2 4 5 0 2 4 4 0 2 4 4 0 3 4 5 0M8 21v-6h4v6m3-6h1v2h-1",
  home:"M2 11 12 3l10 8M5 9v12h14V9m-9 12v-7h4v7",
  stack:"M4 21h16M6 4h12v17H6zM5 12h14m-14 4h14M9 8h1m4 0h1m-3 9v4",
  hall:"M4 21h16M6 18h12M7 18v-6m10 6v-6m-7 6v-4h4v4M2 10l10-6 10 6H2Zm3 2h14M12 4V1",
  span:"M2 21h20M4 21V9l8-5 8 5v12M9 21v-9h7v9m-7-6h7m-7 3h7",
  tower:"M3 21h18M5 21 10 12V8h4v4l5 9M8 12h8M9 7h6v2H9zM12 7V1m-4 16h8"
};
const icon = name => `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
const iconButton = (id,key,title) => `<button class="icon mini" id="${id}" title="${title}" aria-label="${title}">${icon(key)}</button>`;
all("[data-icon]").forEach(el => el.insertAdjacentHTML("afterbegin",icon(el.dataset.icon)));

const titles = {
  b_arch_passage:"Arched passage", b_passage:"Straight passage", b_courtyards:"Twin courts",
  b_0001:"Temple pool", b_fixed:"Fixed temple", b_shop:"Corner shop", b_courtyard:"Courtyard",
  b_hall:"Timber hall", b_tower:"Harbor observatory", b_setback:"Setback", b_loading:"Loading bays",
  tokyo_tower:"Tokyo Tower", tokyo_skytree:"Tokyo Skytree", tokyo_station_marunouchi:"Tokyo Station",
  kaminarimon:"Kaminari-mon", old_town:"Old Town", shop_stack:"Shop stack", ac_01:"Air conditioner",
  vent_01:"Vent", tank_01:"Roof tank", stair_01:"Exterior stairs",
  window_01:"Sliding window",window_02:"Office window",window_03:"Tall glass",window_04:"Timber lattice",
  shop_01:"Glazed display",shop_02:"Timber display",awning_01:"Fabric",awning_02:"Rigid",
  balcony_01:"Solid front",balcony_02:"Open rails",sign_01:"Fascia",sign_02:"Vertical",
  column_01:"Square",column_02:"Octagonal", konbini:"Konbini", inherit:"Building use",
  GLASS:"Glass", CONCRETE:"Concrete", SOLID:"Solid", WOOD:"Wood", METAL:"Metal", ROOF:"Flat roof",
  landmark:"Landmark", pool:"Model pool", fixed:"Fixed model",irimoya:"Hip and gable"
};
const label = key => Object.hasOwn(titles,key) ? titles[key] : (String(key).replace(/_/g," ").replace(/^./,c => c.toUpperCase()));
const viewer = createViewer($("scene"), state => {
  $("approach").hidden = !["street","chase"].includes(state.camera);
  $("skyline").hidden = state.camera !== "street";
  $("approach").querySelector('[data-distance="0"]').hidden = state.camera === "chase";
  $("play").textContent = state.speed ? "Stop" : "Play";
  all("[data-distance]").forEach(b => b.setAttribute("aria-pressed",+b.dataset.distance === state.meters));
  all("[data-camera]").forEach(b => b.setAttribute("aria-pressed",b.dataset.camera === state.camera));
  for (const key of ["grid","spin","labels"]) $(key).setAttribute("aria-pressed",state[key]);
});
if (!viewer.gpu) $("renderer").textContent = "Software preview";

let catalog, records, original, current, key, tab, category, lod = "near", partIndex = 0;
let traits, originalTraits, traitGroup = "facade", traitStatus, inputSequence = 0;
let request, timer, sequence = 0, refit = true, notes = [], lastResult;
const past = [], future = [];
const styleOf = r => {
  const style = catalog.styles.find(s => s.id === r.style);
  return r.build?.mode === "generator" && r.build.id !== "default" ?
    { ...style, generator:r.build.id } : style;
};
const family = record => {
  if (record.street) return "Street study";
  if (record.build.mode !== "generator") return label(record.build.mode);
  return {arch_passage_v1:"Arch passage",facade_v1:"Facade",span_v1:"Industrial",hall_v1:"Hall"}[styleOf(record).generator];
};
const subject = r => {
  if (r.street) return "road";
  if (r.build.mode === "landmark") return r.build.id === "kaminarimon" ? "hall" : r.build.id === "tokyo_station_marunouchi" ? "front" : "tower";
  if (r.build.mode !== "generator" || styleOf(r).generator === "hall_v1") return "hall";
  if (styleOf(r).generator === "span_v1") return "span";
  if (["tile_house","siding_house","compact_house","farmhouse","row_house"].includes(r.style)) return "home";
  if (["corner_store","timber_shop","retail_box"].includes(r.style)) return "shop";
  return ["shop_stack","balcony_slab","gallery_block"].includes(r.style) ? "stack" : "front";
};
const editor = footprint($("foundation"),{
  icon, iconButton, change, before, commit, live:() => generate(110), render,
  planChanged() {
    // Keep coordinate inputs in place so Tab and a second click reach the next point.
    $("parameters").replaceChildren();
    settingsPanel();
    refit = true;
    generate();
  },
  resetPlan:() => change(() => {
    const p = current.parts[partIndex], src = original.parts[partIndex];
    for (const prop of ["outer_m","holes_m","faces"]) p[prop] = clone(src[prop] ?? []);
    if (src.roof !== undefined) p.roof = src.roof;
    else delete p.roof;
  })
});

function status(state, text) {
  $("status").dataset.state = state;
  $("status").textContent = text;
}

function message(text="") {
  $("alert").hidden = !text;
  $("alert").textContent = text;
}

function diagnostics(items) {
  notes = items ?? [];
  $("notes").hidden = !notes.length;
  $("notes").textContent = notes.length + (notes.length === 1 ? " note" : " notes");
}

function post(path, body, signal) {
  return fetch("/api/" + path,{
    method:"POST", headers:{ "Content-Type":"application/json" },
    body:JSON.stringify(body), signal
  });
}

async function responseData(response) {
  const body = await response.json();
  if (!response.ok || body.error) {
    const e = new Error(body.error || body.diagnostics?.[0]?.reason || response.statusText);
    e.notes = body.diagnostics;
    throw e;
  }
  return body;
}

// A slow generation must never replace a newer edit, even after the newest edit fails.
function generate(delay = 0) {
  request?.abort();
  clearTimeout(timer);
  const n = ++sequence;
  traitStatus = undefined;
  showTraitStatus();
  $("conflicts").hidden = true;
  $("save").disabled = $("save-traits").disabled = $("export").disabled = true;
  $("busy").hidden = true;
  diagnostics([]);
  message();
  status("busy","Generating");
  timer = setTimeout(async () => {
    request = new AbortController();
    const busy = setTimeout(() => { if (n === sequence) $("busy").hidden = false; },220);
    try {
      const data = await responseData(await post("generate",{record:current,traits,lod},request.signal));
      if (n !== sequence) return;
      viewer.setFront(data.parts[partIndex]);
      viewer.load(data,catalog.materials,refit);
      refit = false;
      lastResult = data;
      if (current.build && current.build.mode !== "generator") {
        editor.show({record:{ ...current, parts:data.parts }, partIndex, activeStyle:styleOf(current)});
      }
      const conflicts = data.trait_conflicts ?? {};
      const blocked = Object.keys(conflicts).length > 0;
      if (blocked) {
        const fields = Object.entries(conflicts).map(([key,value]) => key+" → "+(value ?? "none"));
        $("differences").textContent = "Sync traits before saving. " + fields.join(", ");
        $("sync").onclick = () => change(() => useSiteValues(traits,conflicts));
        $("conflicts").hidden = false;
      }
      status(blocked ? "error" : "ok",blocked ? "Sync traits" : "Ready");
      traitStatus = data.trait_status;
      showTraitStatus();
      diagnostics(data.diagnostics);
      const [lo,hi] = data.bounds;
      const dimensions = [0,2,1].map(i => round(hi[i]-lo[i]));
      $("info").textContent = dimensions.join(" × ") + " m";
      $("info").title = "Mesh width × depth × height";
      $("count").textContent = data.triangles.toLocaleString("en-US") + " triangles";
      $("save").disabled = $("save-traits").disabled = $("export").disabled = blocked;
      if ($("chosen")) $("chosen").textContent = data.choices?.prefab ?? data.producer.id;
      if ($("height-note")) $("height-note").textContent = round(data.parts[partIndex]?.height_m ?? dimensions[2])+" m";
    } catch(e) {
      if (n !== sequence || e.name === "AbortError") return;
      diagnostics(e.notes);
      status("error","Check inputs");
      message(e.message + (lastResult ? "\nShowing the last valid model." : ""));
      $("info").textContent = $("count").textContent = "";
      if ($("height-note")) $("height-note").textContent = "—";
    } finally {
      clearTimeout(busy);
      if (n === sequence) $("busy").hidden = true;
    }
  },delay);
}

function controls() {
  $("undo").disabled = !past.length;
  $("redo").disabled = !future.length;
}
const snapshot = () => ({ key, original, originalTraits, record:clone(current), traits:clone(traits), partIndex });
function before() {
  past.push(snapshot());
  if (past.length > 80) past.shift();
  future.length = 0;
  controls();
}

function commit() {
  refit = true;
  render();
  generate();
}

function change(fn) {
  before();
  fn();
  commit();
}

function restore(stack, target) {
  if (!stack.length) return;
  target.push(snapshot());
  const item = stack.pop();
  const reset = item.original !== original || item.partIndex !== partIndex;
  ({key,original,originalTraits,record:current,traits,partIndex} = item);
  if (reset) tab = null;
  refit = true;
  render(reset);
  controls();
  generate();
}

function load(example, data = records[example], companion = catalog.traitExamples[example]) {
  if (current) before();
  key = example;
  original = data;
  originalTraits = companion;
  current = clone(data);
  traits = clone(companion);
  partIndex = 0;
  tab = null;
  refit = true;
  viewer.setCamera("orbit");
  render(true);
  generate();
}

function render(reset = false) {
  $("subject").innerHTML = icon(subject(current));
  $("name").textContent = key ? label(key) : current.id;
  $("family").textContent = family(current) + (current.build?.mode === "generator" ? " generator" : "");
  $("browse").disabled = false;
  $("save-traits").hidden = !traits;
  $("save").querySelector("span").textContent = traits ? "Save site" : "Save JSON";
  const settings = $("settings"), plan = $("foundation");
  const scroll = reset ? [0,0] : [settings.scrollTop,plan.scrollTop];
  const generated = current.build?.mode === "generator";
  const tabs = generated ? ["Shape",...(styleOf(current).generator === "facade_v1" ? ["Facade"] : []),"Materials"] : [];
  if (!current.street) {
    if (!generated) tabs.push("Model");
    tabs.push("Traits");
  }
  if (!tabs.includes(tab)) tab = tabs[0];
  $("tabs").innerHTML = tabs.map(t => `<button aria-pressed="${tab === t}">${t}</button>`).join("");
  for (const b of $("tabs").children) b.onclick = () => { tab=b.textContent; render(); settings.scrollTop=0; };
  const root = $("parameters");
  root.replaceChildren();
  if (generated || tab === "Traits") settingsPanel();
  else wholeModel();
  editor.show({ record:current, partIndex, activeStyle:styleOf(current), reset });
  settings.scrollTop = scroll[0]; plan.scrollTop = scroll[1];
}

// Field helpers keep parameters in the JSON record. Preview geometry is never edited here.
function node(parent, tag, className="", text="") {
  const n = document.createElement(tag);
  n.className = className;
  n.textContent = text;
  parent.appendChild(n);
  return n;
}

function section(title, parent=$("parameters")) {
  const group = node(parent,"section");
  if (title) node(group,"h3","subhead",title);
  return group;
}

function choose(parent, title, value, options, set, texture=false) {
  const labelNode = node(parent,"label","",title);
  const row = texture ? node(labelNode,"div","pick") : labelNode;
  if (texture) {
    const tile = node(row,"i");
    const src = catalog.materials[value];
    if (src) tile.style.backgroundImage = `url("${src}")`;
  }
  const select = node(row,"select");
  select.setAttribute("aria-label",title);
  for (const op of options) {
    const [v,name] = Array.isArray(op) ? op : [op,label(op)];
    select.add(new Option(name,v,false, v === value));
  }
  select.onchange = () => change(() => set(select.value));
  return select;
}

function numeric(parent,title,value,min,max,step,set,style="unit",unit="m",normalize=round) {
  const group = node(parent,"div","label",title);
  const holder = style === "range" ? node(group,"div","range") : group;
  let slider, active = false;
  if (style === "range") {
    slider = node(holder,"input");
    slider.type = "range";
    Object.assign(slider,{min,max,step,value});
    slider.setAttribute("aria-label", title+" slider");
    slider.oninput = () => {
      if (!active) { before(); active = true; }
      field.value = slider.value;
      set(+slider.value);
      refit = true;
      generate(100);
    };
    slider.onchange = () => { active = false; commit(); };
  }
  const row = node(holder,"div",style === "stepper" ? "stepper" : "input");
  const input = () => {
    const f = node(row,"input");
    f.type = "number";
    f.setAttribute("aria-label",title);
    Object.assign(f,{min,max,step,value});
    f.onchange = () => {
      if (!f.value || !f.checkValidity()) { f.value = value; return; }
      change(() => set(normalize(+f.value)));
    };
    return f;
  };
  function stepButton(sign) {
    const b = node(row,"button","mini icon");
    b.setAttribute("aria-label", (sign < 0 ? "Decrease " : "Increase ") + title);
    b.innerHTML = icon(sign < 0 ? "minus" : "plus");
    b.disabled = sign < 0 ? value <= min : value >= max;
    b.onclick = () => change(() => set(value + step * sign));
  }
  if (style === "stepper") stepButton(-1);
  const field = input();
  if (style === "stepper") stepButton(1);
  else node(row,"span","",unit);
}

function variation(parent) {
  const form = node(parent,"div","label","Variation key");
  const row = node(form,"div","row");
  const key = node(row,"input");
  key.type = "text";
  key.setAttribute("aria-label","Variation key");
  key.value = current.generation_key ?? "0";
  key.maxLength = 64;
  key.pattern = "[a-z0-9_]{1,64}";
  key.title = "Use lowercase letters, digits and underscores";
  key.onchange = () => {
    if (key.reportValidity()) change(() => { current.generation_key = key.value || "0"; });
  };
  const button = node(row,"button","icon");
  button.title = "New variation";
  button.setAttribute("aria-label",button.title);
  button.innerHTML = icon("dice");
  button.onclick = () => change(() => { current.generation_key = String(Math.floor(Math.random()*1e8)); });
}

function colorField(parent,title,value,set,canReset=true) {
  const group = node(parent,"div","label",title);
  const row = node(group,"div","input");
  const input = node(row,"input");
  input.type="color";
  input.setAttribute("aria-label",title);
  input.value = value ?? "#9FA8B0";
  const output = node(row,"output","",value ?? "From palette");
  let changing = false;
  input.oninput = () => {
    if (!changing) { before(); changing=true; }
    output.textContent = input.value.toUpperCase();
    set(output.textContent);
    generate(110);
  };
  input.onchange = () => { set(input.value.toUpperCase()); commit(); };
  if (!canReset) return;
  const reset = node(row,"button","icon mini");
  reset.innerHTML = icon("reset");
  reset.title = "Use palette color";
  reset.setAttribute("aria-label","Reset "+title);
  reset.disabled = !value;
  reset.onclick = () => change(() => set(undefined));
}

async function applyProfile(profile) {
  const start = sequence, token = ++inputSequence;
  try {
    const fresh = await responseData(await post("traits",{record:current,profile}));
    if (start === sequence && token === inputSequence) {
      change(() => { traits = keepEdits(current,traits,fresh); });
    }
  } catch(error) {
    if (start === sequence && token === inputSequence) message("Profile failed. " + error.message);
  }
}

function showTraitStatus() {
  const summary = $("trait-summary");
  if (!summary || !traits) return;
  const counts = {};
  for (const {status} of Object.values(traitStatus ?? {})) counts[status] = (counts[status] ?? 0)+1;
  const text = Object.entries(counts).map(([state,n]) => n+" "+state).join(" · ");
  summary.textContent = text ? "Near view · "+text : "Waiting for a valid preview";
  for (const row of all("[data-trait]")) {
    const key = row.dataset.trait;
    const result = traitStatus?.[key];
    const state = result?.status;
    const info = row.querySelector("details");
    info.dataset.state = state ?? "";
    info.firstChild.textContent = [label(origin(traits,key)),state && label(state)].filter(Boolean).join(" · ");
    info.lastChild.textContent = [key,result?.reason].filter(Boolean).join(" — ");
  }
}

function traitsPanel() {
  const group = section();
  const picker = node(node(group,"label","","Appearance profile"),"select");
  picker.setAttribute("aria-label","Appearance profile");
  if (!traits || (traits.profile && !catalog.traitProfiles.includes(traits.profile))) {
    const placeholder = new Option(traits?.profile ?? "Add traits…","-",false,true);
    placeholder.disabled = true;
    picker.add(placeholder);
  }
  picker.add(new Option("Generated","",false,traits?.profile === null));
  for (const id of catalog.traitProfiles) picker.add(new Option(label(id),id,false,id === traits?.profile));
  const selected = picker.value;
  picker.onchange = () => {
    const profile = picker.value || null;
    picker.value = selected;
    applyProfile(profile);
  };
  if (!traits) {
    node(group,"small","","Use a profile to add traits, or import a companion for this site. The current preview uses the site alone.");
    return;
  }
  const source = node(group,"details","trait-source");
  const {front_m,ground_use,top_use} = traits.context;
  node(source,"summary","",(front_m === null ? "No front" : round(front_m)+" m front")+" · "+label(ground_use)+" / "+label(top_use));
  node(source,"small","","Ground floor · "+label(ground_use));
  node(source,"small","","Top floor · "+label(top_use));
  node(source,"small","","Profile ID · "+(traits.profile ?? "Unassigned"));
  node(source,"small","","Reference IDs · "+(traits.references.join(", ") || "None"));
  node(source,"small","","Changing profile keeps authored values and explicit site materials.");
  node(source,"button","outline","Detach traits").onclick = () => change(() => { traits = undefined; });

  const groups = traitGroups(catalog.traitFields);
  const fields = section();
  const menu = choose(fields,"Trait group",traitGroup,
    [...groups].map(([name,keys]) => [name,label(name)+" · "+keys.length]),()=>{});
  menu.onchange = () => {
    traitGroup = menu.value;
    $("parameters").replaceChildren();
    traitsPanel();
  };
  node(fields,"small").id = "trait-summary";
  for (const key of groups.get(traitGroup)) {
    const row = node(fields,"div","trait");
    row.dataset.trait = key;
    const title = label(key.split(".")[1].replace(/_m$/,""));
    const {type,values,min,max} = catalog.traitFields[key];
    const value = traits.values[key];
    const set = v => editTrait(current,traits,key,v);
    if (type === "enum") choose(row,title,value,values,set);
    else if (type === "rgb") colorField(row,title,value,set,false);
    else if (type === "boolean") {
      const check = node(row,"label","check");
      const field = node(check,"input");
      field.type = "checkbox";
      field.checked = value;
      check.append(title);
      field.onchange = () => change(() => set(field.checked));
    } else {
      const unit = key.endsWith("_m") ? "m" : key === "lighting.kelvin" ? "K" : "";
      const step = type === "integer" ? 1 : .01;
      numeric(row,title,value,min,max,step,set,"range",unit,Number);
      const field = row.querySelector("input[type=number]");
      if (type === "number") field.step = "any";
      field.title = min+" – "+max+" "+unit;
    }
    const details = node(row,"details");
    node(details,"summary");
    node(details,"small");
  }
  showTraitStatus();
}

function settingsPanel() {
  if (tab === "Traits") return traitsPanel();
  const style = styleOf(current);
  const part = current.parts[partIndex], appearance = current.appearance ?? {};
  const build = current.build, cfg = build.params ?? {};
  const param = (k,v) => { (build.params ??= {})[k] = v; };
  const look = (k,v) => editAppearance(current,traits,k,v);
  const generator = style.generator, facade = generator === "facade_v1";
  const roof = part.roof ?? style.roof;
  const floor = part.occupancy?.find(t => t.from === 1);
  const count = floorCount(part, style);
  if (current.parts.length > 1) {
    const picker = choose(section(),"Building part",part.id,current.parts.map(p => p.id),()=>{});
    picker.onchange = () => { partIndex=picker.selectedIndex; viewer.setFront(current.parts[partIndex]); render(true); };
  }
  if (tab === "Shape") {
    const form = section();
    const title = node(form,"div","tools");
    node(title,"h3","","Structure");
    node(title,"div","spacer");
    node(title,"small","","—").id = "height-note";
    if (lastResult && lastResult.id === current.id && lastResult.parts?.[partIndex]) {
      $("height-note").textContent = lastResult.parts[partIndex].height_m+" m";
    }
    if (generator === "arch_passage_v1") {
      numeric(form,"Spring height",cfg.spring_m,.001,100,"any",v=>setSpring(current,v));
      node(form,"small","","The spring sets the start of the curve. Moving it also moves the lintel. All three parts share a fixed opening.");
      return;
    }
    if (facade) {
      numeric(form,"Floors",count,1,200,1,v => resizeFloors(part,v,style),"stepper");
      const ground = floor?.tenant === "konbini" ? "konbini" : floor?.use ?? "inherit";
      const uses = ["konbini","inherit","retail","food","office","service","apartments","home","vacant"];
      choose(form,"Ground floor",ground,[...new Set([...uses,ground])],v => setGround(current,part,v));
    }
    const possible = rectangular(part.outer_m) && !part.holes_m?.length ? roofTypes[generator] : ["flat"];
    const select = choose(form,"Roof shape",roof,possible,v => {
      part.roof = v;
      delete part.rise_m;
      delete part.height_m;
    });
    select.disabled = possible.length < 2;
    const row = node(form,"div","row");
    const floorHeight = part.floor_heights_m?.at(-1) ??
      (part.height_m != null ? round((part.height_m - (part.rise_m ?? rises[roof]))/count) : style.floor_m);
    numeric(row,facade ? "Floor height" : "Eave height",floorHeight,2,100,"any",v => {
      delete part.height_m; part.floor_heights_m = Array(count).fill(v);
    });
    numeric(row,"Roof rise",part.rise_m ?? rises[roof],roof === "flat" ? 0 : .001,100,"any",v => {
      part.rise_m = v; delete part.height_m;
    });
    if (facade) {
      numeric(form,"Bay width",cfg.bay_m ?? style.bay_m,1,6,.1,v => param("bay_m",v),"range");
      if (count > 1) numeric(form,"Ground floor height",part.floor_heights_m?.[0] ?? floorHeight,2,100,"any",v => {
        delete part.height_m;
        (part.floor_heights_m ??= Array(count).fill(floorHeight))[0] = v;
      });
    } else if (generator === "hall_v1") {
      const hall = section("Post grid");
      const row = node(hall,"div","row");
      numeric(row,"Front bays",cfg.bays_x ?? 5,1,11,2,v=>param("bays_x",v),"stepper");
      numeric(row,"Depth bays",cfg.bays_d ?? 3,1,9,1,v=>param("bays_d",v),"stepper");
      choose(hall,"Column",cfg.column ?? "column_01",["column_01","column_02"],v=>param("column",v));
      numeric(hall,"Post width",cfg.post_m ?? .3,.12,.8,.01,v=>param("post_m",v),"range");
      numeric(hall,"Eave projection",cfg.eave_m ?? 1.2,0,3,.05,v=>param("eave_m",v),"range");
      numeric(hall,"Platform height",cfg.platform_m ?? .45,0,1.5,.05,v=>param("platform_m",v),"range");
    } else {
      const bays = section("Loading doors");
      const n = cfg.spans ?? 3, doors = cfg.door_spans ?? [0];
      numeric(bays,"Spans",n,1,24,1,v => {
        param("spans",v);
        param("door_spans",doors.filter(i => i < v));
      },"stepper");
      node(bays,"span","label","Door locations");
      const chips = node(bays,"div","chips");
      for (let i=0;i<n;i++) {
        const b = node(chips,"button","",i+1);
        b.setAttribute("aria-pressed",doors.includes(i));
        b.onclick = () => change(() => param("door_spans",doors.includes(i) ?
          doors.filter(d => d !== i) : [...doors,i].sort((a,b) => a-b)));
      }
      const row = node(bays,"div","row");
      const [w,h] = cfg.door_m ?? [2.4,2.6];
      numeric(row,"Door width",w,1,8,"any",v => param("door_m",[v,h]));
      numeric(row,"Door height",h,1,8,"any",v => param("door_m",[w,v]));
    }
    const city = section("Variation");
    choose(city,"District",current.district ?? style.district,["electric","old_town","rural"],v => { current.district=v; });
    variation(city);
  } else if (tab === "Facade") {
    const front = section("Street level");
    choose(front,"Building use",current.use,
      ["home","apartments","office","retail","food","service","lodging","entertainment","education","health",
        "civic","religious","transport","parking","industrial","storage","agriculture","vacant","mixed","unknown"],
      v => { current.use = v; });
    const i = part.faces?.find(f => f.role === "front")?.edge;
    if (i !== undefined) {
      const a = part.outer_m[i], b = part.outer_m[(i+1)%part.outer_m.length];
      const length = Math.hypot(a[0]-b[0],a[1]-b[1]);
      const count = Math.min(5000,Math.max(1,Math.floor((length-2*(cfg.margin_m ?? .3))/(cfg.bay_m ?? style.bay_m))));
      const options = ["center",...Array.from({length:count},(_,j) => [String(j),"Bay "+(j+1)])];
      if (cfg.entrance_bay >= count) options.push([String(cfg.entrance_bay),"Missing bay "+(cfg.entrance_bay+1)]);
      choose(front,"Entrance bay",String(cfg.entrance_bay ?? "center"),options,v => param("entrance_bay",v === "center" ? v : +v));
    }
    numeric(front,"Side margin",cfg.margin_m ?? .3,0,2,.05,v => param("margin_m",v),"range");
    const detail = section("Modules");
    for (const [item,title] of [["shop","Shopfront"],["sign","Sign"],["awning","Awning"],["balcony","Balcony"]]) {
      choose(detail,title,appearance[item] ?? "auto",["auto","none",item+"_01",item+"_02"],v => look(item,v));
    }
    const extras = section("Details");
    for (const key of ["stair_01","ac_01","tank_01","vent_01"]) {
      const row = node(extras,"label","check");
      const input = node(row,"input");
      input.type = "checkbox"; input.checked = appearance.details?.includes(key) ?? false;
      row.append(label(key));
      input.onchange = () => change(() => {
        const extras = appearance.details ?? [];
        look("details",input.checked ? [...extras,key] : extras.filter(k => k!==key));
      });
    }
  } else {
    if (!traits) {
      const street = section("Streetscape");
      const settings = appearance.streetscape;
      const profiles = catalog.profiles;
      choose(street, "Profile", settings?.profile ?? "off", ["off", ...Object.keys(profiles)],
        profile => look("streetscape", profile === "off" ? undefined : {profile}));
      if (settings) {
        const defaults = profiles[settings.profile];
        for (const [key, title] of Object.entries({windows:"Window variety", lights:"Lit windows",
          balconies:"Balcony details", signs:"Sign density", neon:"Neon"})) {
          if (!facade && !["windows", "lights"].includes(key)) continue;
          numeric(street,title,settings[key] ?? defaults[key],0,100,1,
            v => { settings[key] = v; },"range","%");
        }
      }
    }
    const surfaces = section("Surfaces");
    const options = ["plaster","tile","siding","brick","slat","clad","ceramic","sheet","CONCRETE","METAL","GLASS","WOOD","ROOF","SOLID"];
    const cover = roof === "flat" ? "ROOF" : ["mono","sawtooth"].includes(roof) ? "sheet" : "ceramic";
    choose(surfaces,"Wall",material(current,traits,"wall") ?? style.wall,options,v => look("wall",v),true);
    choose(surfaces,"Roof",material(current,traits,"roof_material") ?? cover,options,v => look("roof_material",v),true);
    choose(surfaces,"Window",material(current,traits,"window") ?? style.window,["window_01","window_02","window_03","window_04"],v => look("window",v),true);
    const colors = section("Color");
    for (const [slot,title] of [["wall_color","Wall tint"],["accent","Accent"]]) {
      colorField(colors,title,material(current,traits,slot),v=>look(slot,v),!traits);
    }
    if (floor?.tenant || floor?.accent) {
      colorField(colors,"Ground floor accent",floor.accent,v => {
        for(const p of current.parts) for(const o of p.occupancy ?? []) {
          if (floor === o || (floor.tenant && floor.tenant === o.tenant)) {
            if (v) o.accent=v; else delete o.accent;
          }
        }
      });
    }
    const overrides = ["wall","roof_material","window","wall_color","accent"];
    const reset = node(colors,"button","outline",traits ? "Remove site overrides" : "Reset materials");
    if (traits) {
      reset.disabled = !overrides.some(k => k in appearance);
      node(colors,"small","","Site overrides take priority. Removing them keeps the current trait values.");
    }
    reset.onclick = () => change(() => {
      for (const k of overrides) look(k,undefined);
    });
  }
}

function wholeModel() {
  const group = section();
  if (current.street) {
    node(group,"h3","","Street study");
    node(group,"small","","This local example combines several generated buildings at the same scale.");
    for (const id of catalog.groups.Streets) {
      const b = node(group,"button","outline",label(id));
      b.disabled = current.street === id;
      b.onclick = () => load(id);
    }
    return;
  }
  const mode = current.build.mode;
  if (mode === "landmark") {
    node(group,"h3","","Landmarks");
    for (const id of catalog.groups.Landmarks) {
      const button = node(group,"button","outline",label(id));
      button.disabled = id === key;
      button.onclick = () => load(id);
    }
    node(group,"small","","Each landmark keeps its original shape and scale at all three levels of detail.");
  } else {
    if (mode === "pool") variation(group);
    node(group,"h3","","Model");
    const chosen = node(group,"code","",current.build.id);
    chosen.id = "chosen";
    if (current.build.fit === "inside") {
      const names = Array.from({length:50},(_,i) => "temple_"+String(i+1).padStart(2,"0"));
      choose(group,"Selection",mode === "pool" ? "pool" : current.build.id,[["pool","From variation key"],...names],id => {
        current.build = id === "pool" ? {mode:"pool",id:"temple_fifty",fit:"inside"} : {mode:"fixed",id,fit:"inside"};
      });
    }
  }
}

function showLibrary() {
  const q = $("filter").value.trim().toLowerCase();
  const groups = Object.keys(catalog.groups);
  const categories = $("categories");
  categories.replaceChildren();
  for (const name of groups) {
    const b = node(categories,"button","",name + " · " + catalog.groups[name].length);
    b.setAttribute("aria-pressed",!q && category === name);
    b.onclick = () => {
      category=name;
      $("filter").value="";
      showLibrary();
    };
  }
  const results = $("results");
  results.replaceChildren();
  const ids = q ? groups.flatMap(g => catalog.groups[g]) : catalog.groups[category];
  for (const id of ids) {
    const record = records[id], detail = family(record);
    if (!`${id} ${label(id)} ${detail}`.toLowerCase().includes(q)) continue;
    const b = node(results,"button");
    b.setAttribute("aria-pressed",id === key);
    node(b,"span","badge").innerHTML = icon(subject(record));
    const name = node(b,"span","",label(id));
    node(name,"small","",detail);
    b.onclick = () => {
      load(id);
      $("library").close();
    };
  }
  if (!results.childElementCount) node(results,"p","note","No matches");
  results.scrollTop=0;
}

function download(blob, name) {
  if (!blob) return message("Could not create this file.");
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url; link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url),60000);
}

function cycle(delta) {
  const examples = Object.values(catalog.groups).flat();
  const pos = examples.indexOf(key);
  load(examples[(pos+delta+examples.length)%examples.length]);
}
for (const d of all("dialog")) {
  d.querySelector(".close").onclick = () => d.close();
  d.onclick = e => {
    if (e.target !== d) return;
    const box = d.getBoundingClientRect();
    if (e.clientX < box.left || e.clientX > box.right || e.clientY < box.top || e.clientY > box.bottom) d.close();
  };
}
$("prev").onclick = () => cycle(-1);
$("next").onclick = () => cycle(1);
$("browse").onclick = () => {
  category = Object.keys(catalog.groups).find(g => catalog.groups[g].includes(key)) ?? "Styles";
  $("filter").value="";
  showLibrary();
  $("library").showModal();
  $("filter").focus();
};
$("filter").oninput = showLibrary;
$("notes").onclick = () => {
  const list = $("diagnostics");
  list.replaceChildren();
  for (const item of notes) {
    const p = node(list,"p");
    node(p,"code","",item.object_id + " · " + item.path);
    p.append(item.reason);
  }
  $("messages").showModal();
};

$("reset").onclick = () => load(key,original,originalTraits);
$("undo").onclick = () => restore(past,future);
$("redo").onclick = () => restore(future,past);
document.addEventListener("keydown",e => {
  if (document.querySelector("dialog[open]") || e.target.closest("input,select")) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
    e.preventDefault();
    $(e.shiftKey ? "redo" : "undo").click();
  } else if (!e.ctrlKey && !e.metaKey && e.key === "f") viewer.fit();
});

all("[data-panel]").forEach(b => b.onclick = () => {
  document.body.classList.toggle("plan-open",b.dataset.panel === "foundation");
  all("[data-panel]").forEach(item => item.setAttribute("aria-pressed",item === b));
});
all("[data-camera]").forEach(b => b.onclick = () => viewer.setCamera(b.dataset.camera));
all("[data-distance]").forEach(b => b.onclick = () => viewer.approach(+b.dataset.distance, 0));
$("play").onclick = () => {
  if ($("play").textContent === "Stop") viewer.stop();
  else viewer.approach(230,+$("speed").value);
};
all("[data-lod]").forEach(b => b.onclick = () => {
  all("[data-lod]").forEach(item => item.setAttribute("aria-pressed",item === b));
  lod = b.dataset.lod;
  generate();
});
for (const id of ["labels","spin","grid"]) $(id).onclick = () => viewer.toggle(id);
$("in").onclick = () => viewer.zoom(1.22);
$("out").onclick = () => viewer.zoom(1/1.22);
$("fit").onclick = viewer.fit;
$("remember").onclick = () => {
  const saved = viewer.remember();
  const button = $("remember");
  button.setAttribute("aria-pressed",saved);
  button.title = saved ? "Return to the saved camera" : "Remember camera";
  button.setAttribute("aria-label",button.title);
};
$("snapshot").onclick = () => lastResult && viewer.snapshot(blob => download(blob,lastResult.id+"-"+lod+".png"));

function saveJson(data, filename) {
  const payload = JSON.stringify(data,null,2)+"\n";
  download(new Blob([payload],{type:"application/json"}),filename);
}
$("save").onclick = () => saveJson(current,(current.id ?? current.street)+(traits ? ".site.json" : ".json"));
$("save-traits").onclick = () => saveJson(traits,traits.id+".traits.json");
$("import").onclick = () => $("import-file").click();
$("import-file").onchange = async e => {
  const files = [...e.target.files];
  e.target.value = "";
  if (!files.length) return;
  const start = sequence, token = ++inputSequence;
  try {
    const raw = await readImport(files);
    const data = await responseData(await post("import",{files:raw,record:current}));
    if (start === sequence && token === inputSequence) load(null,data.record,data.traits);
  } catch(error) {
    if (start === sequence && token === inputSequence) message("Import failed. " + error.message);
  }
};
$("export").onclick = async () => {
  const name = lastResult.id+"-"+lod+".glb";
  const start = sequence;
  $("export").disabled = true;
  try {
    const reply = await post("glb",{record:current,traits,lod});
    if (!reply.ok) await responseData(reply);
    const blob = await reply.blob();
    if (sequence === start) download(blob,name);
  } catch(error) { if (sequence === start) message(error.message); }
  finally { if (sequence === start) $("export").disabled = false; }
};

async function start() {
  const ids = ["reset","import","next","prev","snapshot"];
  ids.forEach(id => $(id).disabled = true);
  try {
    catalog = await responseData(await fetch("/api/catalog"));
    records = catalog.examples;
    load("shop_stack");
    ids.forEach(id => $(id).disabled = false);
  } catch(error) {
    status("error","Studio unavailable");
    message(error.message + "\nCheck the local server and reload the page.");
  }
}
start();
