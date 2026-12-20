// Keep input bytes separate from editable intent. SPDX-License-Identifier: GPL-3.0-only
export async function sha256(text) {
  const bytes = await crypto.subtle.digest("SHA-256",new TextEncoder().encode(text));
  return Array.from(new Uint8Array(bytes), x=>x.toString(16).padStart(2,"0")).join("");
}

export function editList(project) {
  const rows=[];
  for (const family of ["buildings","scenes"]) {
    for (const [id,entry] of Object.entries(project[family])) {
      if (entry.edit_sha256) rows.push({path:family+"/v1/edits/"+id+".json",entry,key:"edit_sha256"});
      if (entry.replacement_traits_sha256) rows.push({path:family+"/v1/traits/"+id+".json",entry,key:"replacement_traits_sha256"});
    }
  }
  return rows;
}

export async function revise(source,drafts) {
  const next=structuredClone(source);
  const p=JSON.parse(next.project["project.json"]);
  for (const {path,entry,key} of editList(p)) {
    if (!Object.hasOwn(drafts,path)) continue;
    next.project[path]=drafts[path];
    entry[key]=await sha256(drafts[path]);
  }
  next.project["project.json"]=JSON.stringify(p,null,2)+"\n";
  return next;
}

export function folders(files) {
  return new Map(Array.from(files,f=>[f.webkitRelativePath.split("/").slice(1).join("/"),f]));
}

export async function selected(project,base) {
  const inputs={project:{},export:{}};
  const take=async (family,key) => {
    const file=(family==="project"?project:base).get(key);
    if (!file) throw Error("Missing "+key);
    const text=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await file.arrayBuffer());
    inputs[family][key]=text;
    return text;
  };
  const p=JSON.parse(await take("project","project.json"));
  for (const key of project.keys()) {
    if (/^(buildings|scenes)\/v1\/(traits|edits)\//.test(key) || key==="camera.json") await take("project",key);
  }
  await take("export","buildings/v1/grid.json");
  if (base.has("frames.json")) await take("export","frames.json");
  if (Object.keys(p.buildings).length) await take("export","buildings/v1/catalog.json");
  for (const id of Object.keys(p.buildings)) {
    for (const dir of ["sites","traits","evidence"]) await take("export",`buildings/v1/${dir}/${id}.json`);
  }
  for (const id of Object.keys(p.scenes)) await take("export",`scenes/v1/sites/${id}.json`);
  return inputs;
}
