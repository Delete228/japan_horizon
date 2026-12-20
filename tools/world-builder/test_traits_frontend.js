// Run with node --test tools/world-builder/test_traits_frontend.js (Node 22+).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  editAppearance, editTrait, keepEdits, material, origin, readImport, traitGroups, useSiteValues
} from "./test/traits.js";

const read = path => JSON.parse(readFileSync(new URL(path,import.meta.url),"utf8"));
const site = () => read("../../docs/art/examples/shop_front.site.json");
const companion = () => read("../../docs/art/examples/shop_front.traits.json");

test("the inspector covers every dotted field in the supplied shop pair", () => {
  const groups = traitGroups(read("../world-store/building_traits.json").fields);
  assert.equal(groups.size,10);
  const keys = [...groups.values()].flat();
  assert.equal(keys.length,85);
  assert.deepEqual(keys.sort(),Object.keys(companion().values).sort());
});

test("an authored tint preserves the site, unused traits and opaque profile evidence", () => {
  const record = site(), traits = companion();
  traits.profile = "other_profile";
  traits.references = ["photo_7","photo_8"];
  traits.origins.profile.push("windows.tint");
  assert.equal(origin(traits,"windows.tint"),"profile");
  const expected = structuredClone(traits);
  expected.values["windows.tint"] = "smoke";
  expected.origins.authored.push("windows.tint");
  editTrait(record,traits,"windows.tint","clear");
  editTrait(record,traits,"windows.tint","smoke");
  assert.equal(origin(traits,"windows.tint"),"authored");
  assert.deepEqual(record,site());
  assert.deepEqual(traits,expected);
});

test("window modules stay implicit until explicitly required on the site", () => {
  const record = site(), traits = companion();
  editTrait(record,traits,"windows.module","window_03");
  assert.equal(record.appearance.window,undefined);
  assert.equal(material(record,traits,"window"),"window_03");
  editAppearance(record,traits,"window","window_02");
  assert.equal(traits.values["windows.module"],"window_02");
  editTrait(record,traits,"windows.module","window_01");
  assert.equal(record.appearance.window,"window_01");
  editAppearance(record,traits,"window",undefined);
  assert.equal(record.appearance.window,undefined);
  assert.equal(material(record,traits,"window"),"window_01");
});

test("synchronizing a mismatched pair updates only the supplied values and context", () => {
  const record = site(), traits = companion();
  traits.values["facade.wall"] = "WOOD";
  traits.context.front_m = 11;
  assert.equal(material(record,traits,"wall"),record.appearance.wall);
  useSiteValues(traits,{"values.facade.wall":"tile","context.front_m":10});
  const expected = companion();
  expected.origins.authored.push("facade.wall");
  assert.deepEqual(traits,expected);
  useSiteValues(traits,{"context.front_m":null});
  assert.equal(traits.context.front_m,null);
});

test("a new profile preserves authored values while explicit site finishes take priority", () => {
  const record = site(), old = companion(), fresh = companion();
  editTrait(record,old,"signs.panel_count",4);
  editTrait(record,old,"facade.accent","#111111");
  record.appearance.accent = "#444444";
  fresh.profile = "new_profile";
  fresh.references = ["study"];
  fresh.values["windows.layout"] = "paired";
  const before = structuredClone(old);
  const result = keepEdits(record,old,fresh);
  assert.deepEqual(old,before);
  assert.equal(result.values["signs.panel_count"],4);
  assert.equal(result.values["facade.accent"],"#444444");
  assert.equal(result.values["windows.layout"],"paired");
  assert.deepEqual(result.references,["study"]);
  assert.equal(origin(result,"signs.panel_count"),"authored");
});

test("plain records and fixed models need no appearance companion or injected slots", () => {
  const plain = site();
  editAppearance(plain,undefined,"wall_color","#111111");
  assert.equal(plain.appearance.wall_color,"#111111");
  assert.equal(plain.traits,undefined);
  const fixed = read("./fixtures/buildings/b_fixed.json");
  const original = structuredClone(fixed);
  editTrait(fixed,companion(),"facade.wall","WOOD");
  assert.deepEqual(fixed,original);
});

test("file input keeps both orders and duplicate properties for server validation", async () => {
  const a = JSON.stringify(site());
  const b = JSON.stringify(companion());
  const duplicate = b.replace('"windows.tint":','"windows.tint":"clear","windows.tint":');
  for (const pair of [[a,b],[b,a],[duplicate]]) {
    assert.deepEqual(await readImport(pair.map(data => new Blob([data]))),pair);
  }
  await assert.rejects(readImport([new Blob([new Uint8Array([0xff])])]),TypeError);
  await assert.rejects(readImport([new Blob([new Uint8Array(128*1024+1)])]),/128 KiB/);
  await assert.rejects(readImport([a,b,b].map(data => new Blob([data]))),/both files/);
});
