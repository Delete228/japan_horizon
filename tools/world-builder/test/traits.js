// The map sends resolved values. Keep the companion separate from the closed site record.
const slots = {
  wall:"facade.wall", wall_color:"facade.wall_color", accent:"facade.accent",
  roof_material:"roof.material", window:"windows.module"
};

export async function readImport(files) {
  if (files.length > 2) throw Error("Choose a site, its traits, or both files together.");
  if (files.some(f => f.size > 128*1024)) throw Error("Each file must be at most 128 KiB.");
  // Keep duplicate properties visible to the server's strict decoder.
  return Promise.all(files.map(async f => new TextDecoder("utf-8",{fatal:true}).decode(await f.arrayBuffer())));
}

export function traitGroups(fields) {
  const groups = new Map();
  for (const key of Object.keys(fields)) {
    const group = key.split(".")[0];
    if (!groups.has(group)) groups.set(group,[]);
    groups.get(group).push(key);
  }
  return groups;
}

export function origin({origins}, key) {
  if (origins.authored.includes(key)) return "authored";
  return origins.profile.includes(key) ? "profile" : origins.default;
}

function author(traits, key, value) {
  traits.values[key] = value;
  const {origins} = traits;
  if (!origins.authored.includes(key)) origins.authored.push(key);
}

export function editTrait(site, traits, key, value) {
  author(traits,key,value);
  // In particular, adding a window override would make an optional module mandatory.
  for (const [slot,field] of Object.entries(slots)) {
    if (field === key && site.appearance?.[slot] !== undefined) site.appearance[slot] = value;
  }
}

export function material(site, traits, slot) {
  return site.appearance?.[slot] ?? traits?.values[slots[slot]];
}

export function editAppearance(site, traits, slot, value) {
  if (value === undefined) {
    delete site.appearance?.[slot];
    return;
  }
  (site.appearance ??= {})[slot] = value;
  if (traits && slots[slot]) author(traits,slots[slot],value);
}

export function useSiteValues(traits, conflicts) {
  for (const [key,value] of Object.entries(conflicts)) {
    if (key.startsWith("context.")) traits.context[key.slice("context.".length)] = value;
    else author(traits,key.slice("values.".length),value);
  }
}

// Only invoked for an explicit profile change, never on import, preview or export.
export function keepEdits(site, previous, fresh) {
  for (const key of previous?.origins.authored ?? []) author(fresh,key,previous.values[key]);
  for (const [slot,key] of Object.entries(slots)) {
    const value = site.appearance?.[slot];
    if (value !== undefined && value !== fresh.values[key]) author(fresh,key,value);
  }
  return fresh;
}
