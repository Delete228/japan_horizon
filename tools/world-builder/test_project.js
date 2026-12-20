// SPDX-License-Identifier: GPL-3.0-only
import assert from "node:assert/strict";
import {test} from "node:test";
import {readFileSync} from "node:fs";
import {editList,revise,selected,sha256} from "./test/project.js";

const text=path=>readFileSync(new URL("../../docs/art/authoring/examples/"+path,import.meta.url),"utf8");
test("changing a pier updates only its reviewed hash and preserves base bytes", async()=>{
  const project={"project.json":text("project.json")};
  const p=JSON.parse(project["project.json"]);
  const rows=editList(p);
  for(const row of rows) {
    project[row.path]=text(row.path);
    assert.equal(await sha256(project[row.path]),row.entry[row.key]);
  }
  const path=rows[1].path;
  const replacement=JSON.parse(project[path]);
  replacement.replacement.objects[2].build.params.piers[0][0]=11;
  const changed=JSON.stringify(replacement);
  const next=(await revise({project},{[path]:changed})).project;
  const result=JSON.parse(next["project.json"]);
  assert.equal(result.scenes.s_underpass.edit_sha256,await sha256(changed));
  assert.equal(result.scenes.s_underpass.site_sha256,p.scenes.s_underpass.site_sha256);
  assert.deepEqual(result.buildings,p.buildings);
  assert.equal(project[path],text(path));
});

test("folder import reads only pins, project edits and declared context",async()=>{
  const file=value=>({arrayBuffer:async()=>new TextEncoder().encode(value)});
  const project=new Map([["project.json",file(text("project.json"))],["brief.md",null]]);
  const base=new Map([["buildings/v1/sites/unrelated.json",null]]);
  for (const path of ["grid.json","catalog.json","sites/b_shop_demo.json","traits/b_shop_demo.json",
                      "evidence/b_shop_demo.json"]) base.set("buildings/v1/"+path,file("{}\r\n"));
  await assert.rejects(()=>selected(project,base),/s_underpass/);
  base.set("scenes/v1/sites/s_underpass.json",file("test"));
  const data=await selected(project,base);
  assert.equal(data.export["buildings/v1/grid.json"],"{}\r\n");
  assert.equal(Object.keys(data.export).length,6);
  assert.deepEqual(Object.keys(data.project),["project.json"]);
});
