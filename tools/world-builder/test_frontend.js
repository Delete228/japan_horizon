// Run with node --test tools/world-builder/test_frontend.js (Node 22+).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  area, extent, flattenIrregular, floorCount, footprintArea, movePoint, rectangular,
  removePoint, replaceFootprint, resizeFloors, scalePlan, setGround, setRole, splitEdge, template
} from "./test/model.js";

function fixture(id) {
  const source = new URL("./fixtures/buildings/"+id+".json",import.meta.url);
  return JSON.parse(readFileSync(source,"utf8"));
}

function checkRoles(part) {
  const faces = part.faces;
  assert.equal(faces.filter(f => f.role === "front").length,1);
  assert.equal(faces.length,new Set(faces.map(f => f.id)).size);
  assert.equal(faces.length,new Set(faces.map(f => f.edge)).size);
  assert(faces.every(f => f.edge >= 0 && f.edge < part.outer_m.length));
  assert(faces.every(f => f.role !== "party" || !f.clear_m));
}

test("a wide frontage and a new vertex keep one principal front", () => {
  const [part] = fixture("shop_stack").parts;
  scalePlan(part,0,54);
  assert.equal(extent(part.outer_m).w,54);
  checkRoles(part);
  splitEdge(part,0,[5.7,0]);
  assert.equal(part.outer_m.length,5);
  checkRoles(part);
  setRole(part,1,"front","facade_v1");
  checkRoles(part);
  removePoint(part,1);
  assert(rectangular(part.outer_m));
  checkRoles(part);
  for (let i=0;i<4;i++) {
    const p = structuredClone(part);
    setRole(p,i,"front","facade_v1");
    removePoint(p,i);
    assert.equal(p.outer_m.length,3);
    checkRoles(p);
  }
});

test("clockwise drawing preserves the first street edge", () => {
  const part = {};
  replaceFootprint(part, [[0,0],[0,4],[7,4],[7,0]], "facade_v1");
  assert.equal(area(part.outer_m),28);
  assert.equal(part.faces.find(f => f.role === "front").edge,3);
  setRole(part,0,"party","facade_v1");
  setRole(part,0,"front","facade_v1");
  checkRoles(part);
});

test("specialist corners stay rectangular in every quadrant", () => {
  for (const [i,p] of [[0,[-9,-4]],[1,[10,-1]],[2,[9,21]],[3,[-10,24]]]) {
    const ring = fixture("b_loading").parts[0].outer_m;
    const opposite = [...ring[(i+2)%4]];
    movePoint(ring,i,p,true);
    assert(rectangular(ring));
    assert.deepEqual(ring[i],p);
    assert.deepEqual(ring[(i+2)%4],opposite);
    assert(area(ring) > 0);
  }
});

test("a courtyard remains a hole through a plan scale change", () => {
  const [part] = fixture("tile_house").parts;
  template(part,"court","facade_v1");
  flattenIrregular(part,{roof:"hip"});
  assert.equal(part.roof,"flat");
  assert(area(part.holes_m[0]) < 0);
  scalePlan(part,0,20);
  scalePlan(part,1,30);
  assert(Math.abs(footprintArea(part)-504) < .01);
  template(part,"wing","facade_v1");
  assert.equal(part.holes_m.length,0);
  assert.equal(part.outer_m.length,6);
  checkRoles(part);
});

test("ground floor changes keep the upper tenants and allow a short building", () => {
  const r = fixture("b_shop"), p = r.parts[0];
  const style = {floor_m:3.3, generator:"facade_v1", roof:"flat", floors:6};
  assert.equal(floorCount(p,style),7);
  const upper = structuredClone(p.occupancy.slice(1));
  setGround(r,p,"konbini");
  assert.equal(p.occupancy[0].tenant,"konbini");
  assert.deepEqual(p.occupancy.slice(1),upper);
  setGround(r,p,"home");
  assert.equal(p.occupancy[0].use,"home");
  assert(!r.appearance.shop);
  resizeFloors(p,1,style);
  assert.equal(p.occupancy.length,1);
  assert(!("height_m" in p));
  assert.equal(p.floor_heights_m.length,1);
  resizeFloors(p,8,style);
  assert.equal(p.floor_heights_m.length,8);
  assert.equal(p.occupancy[0].to,1);
});

test("chase sightline holds the car at a fixed scale and the skyline fits the tower", async () => {
  const { frame, carRect } = await import("./test/viewer.js");
  const state = {camera:"chase", yaw:0, pitch:0, zoom:1, pan:[0,0]};
  const bounds = [[-6,0,-10],[6,20,0]];
  const a = frame(bounds, {...state, meters:30}, 960,600);
  const b = frame(bounds, {...state, meters:230}, 960,600);
  assert(a.pixels > b.pixels*6);
  assert(Math.abs(a.center[1]+a.eye[1]*a.distance-2.65) < 1e-6);
  assert(carRect(a).every((x,i) => Math.abs(x-carRect(b)[i]) < 1e-6));
  assert(carRect(a)[1] > 300 && carRect(a)[1]+carRect(a)[3] < 570);
  const skyline = frame([[-50,0,-100],[50,634,0]], {...state,camera:"street",meters:1200},960,600);
  assert(Math.abs(skyline.center[1]-317) < 1e-6);
  assert(skyline.pixels*634 < 420);
});
