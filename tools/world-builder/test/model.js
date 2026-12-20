// Building records stay in the generator's local (right, depth) coordinates, in meters.
export const round = n => Math.round(n * 1000) / 1000;
export const rises = { flat: .4, mono: 1, gable: 1.8, hip: 1.8, irimoya: 2.4, sawtooth: 1.2 };
export const roofTypes = {
  facade_v1: ["flat", "mono", "gable", "hip"],
  arch_passage_v1: ["flat"],
  hall_v1: ["irimoya", "gable", "hip"],
  span_v1: ["gable", "mono", "sawtooth"]
};

export function extent(points) {
  const x = points.map(p => p[0]), y = points.map(p => p[1]);
  const left = Math.min(...x), top = Math.max(...y);
  const w = round(Math.max(...x) - left), h = round(top - Math.min(...y));
  return { left, top, w, h, x: left + w / 2, y: top - h / 2 };
}

export function area(points) {
  return points.reduce((a, [x, y], i) => {
    const next = points[(i + 1) % points.length];
    return a + x * next[1] - y * next[0];
  }, 0) / 2;
}

export function footprintArea(part) {
  return area(part.outer_m) + (part.holes_m ?? []).reduce((sum, ring) => sum + area(ring), 0);
}

export function rectangular(points) {
  return points.length === 4 && points.every(([x, y], i) => {
    const [a, b] = points[(i + 1) % 4], [c, d] = points[(i + 3) % 4];
    return Math.abs((x - a) * (x - c) + (y - b) * (y - d)) < 1e-7;
  });
}

// Changing a dimension on an imported record explicitly releases its total height.
export function floorCount(part, style) {
  if (part.floors) return part.floors;
  if (part.floor_heights_m) return part.floor_heights_m.length;
  if (part.height_m == null || !["facade_v1", "arch_passage_v1"].includes(style.generator)) return style.floors;
  return Math.max(1, Math.round((part.height_m - (part.rise_m ?? rises[part.roof ?? style.roof])) / style.floor_m));
}

// A spring edit moves both jamb tops and the lintel together. Keep the lower
// story heights and the surveyed footprint when a side has explicit floors.
export function setSpring(record, value) {
  if (record.build?.mode !== "generator" || record.build.id !== "arch_passage_v1") return false;
  const params = record.build.params;
  const {left, right, lintel} = Object.fromEntries(record.parts.map(part => [part.id,part]));
  if (!left || !right || !lintel || !Number.isFinite(value) || value <= 0 || round(value) !== value) return false;
  const height = round(lintel.base_m - params.spring_m + value);
  if (!Number.isFinite(height) || height > 10000) return false;
  const sides = [left,right];
  const lastHeights = sides.map(part => {
    const floors = part.floor_heights_m;
    if (!floors) return height / (part.floors ?? 1);
    return round(height - floors.slice(0,-1).reduce((sum,h) => sum + h,0));
  });
  if (lastHeights.some(h => h < 2)) return false;
  sides.forEach((part,i) => {
    if (part.floor_heights_m) part.floor_heights_m[part.floor_heights_m.length-1] = lastHeights[i];
    part.height_m = height;
  });
  lintel.base_m = height;
  params.spring_m = value;
  return true;
}

export function resizeFloors(part, count, style) {
  const before = floorCount(part, style);
  delete part.height_m;
  part.floors = count;
  if (part.floor_heights_m) {
    part.floor_heights_m = Array.from({ length: count }, (_, i) => part.floor_heights_m[i] ?? style.floor_m);
  }
  if (part.occupancy) {
    part.occupancy = part.occupancy.filter(o => o.from <= count).map(o => ({
      ...o, to: o.from > 1 && o.to === before ? count : Math.min(o.to, count)
    }));
  }
}

export function setGround(record, part, use) {
  const keep = [];
  for (const o of part.occupancy ?? []) {
    if (o.from !== 1) keep.push(o);
    else if (o.to > 1) keep.push({ ...o, from: 2 });
  }
  if (use === "konbini") {
    keep.unshift({ from: 1, to: 1, use: "retail", tenant: "konbini", accent: "#168978" });
  } else if (use !== "inherit") keep.unshift({ from: 1, to: 1, use });
  part.occupancy = keep;
  // An explicit display choice can require a shop even after its tenant leaves.
  for (const key of ["shop", "awning", "sign"]) {
    if (record.appearance?.[key] !== "none") delete record.appearance?.[key];
  }
}

// Keep the opposite corner fixed and project both neighbors onto the original axes.
export function movePoint(ring, index, point, keepRectangle) {
  if (keepRectangle && rectangular(ring)) {
    const [x, y] = ring[(index + 2) % 4];
    const neighbors = [(index + 1) % 4, (index + 3) % 4];
    const axes = neighbors.map(i => ring[i].map((v, j) => v - [x, y][j]));
    const [a, b] = axes.map(([dx, dy]) => {
      const scale = ((point[0] - x) * dx + (point[1] - y) * dy) / (dx * dx + dy * dy);
      return scale > 0 ? [round(x + dx * scale), round(y + dy * scale)] : null;
    });
    if (!a || !b) return;
    ring[neighbors[0]] = a;
    ring[neighbors[1]] = b;
  }
  ring[index] = point;
}

export function scalePlan(part, axis, size) {
  const box = extent(part.outer_m);
  const origin = axis ? box.top - box.h : box.left;
  const factor = size / (axis ? box.h : box.w);
  if (factor > 0 && isFinite(factor)) {
    for (const ring of [part.outer_m, ...(part.holes_m ?? [])]) {
      for (const p of ring) p[axis] = round(origin + (p[axis] - origin) * factor);
    }
  }
}

const defaultClearance = (generator, role) => {
  if (role === "party") return 0;
  return generator === "hall_v1" ? 2 : 1.2;
};

function newFace(faces, edge, role, generator) {
  let n = edge;
  while (faces.some(f => f.id === "edge_" + n)) n++;
  return { id: "edge_" + n, edge, role, clear_m: defaultClearance(generator, role) };
}

export function setRole(part, edge, role, generator) {
  const faces = part.faces ??= [];
  const front = faces.find(f => f.role === "front");
  const own = faces.find(f => f.edge === edge);
  if (own?.role === role) return;
  if (role === "front" && front) {
    front.role = own?.role ?? "side";
    front.clear_m = own?.clear_m ?? defaultClearance(generator, front.role);
  }
  if (role === "blank") {
    part.faces = faces.filter(f => f.edge !== edge);
  } else if (own) {
    Object.assign(own, { role, clear_m: defaultClearance(generator, role) });
  } else faces.push(newFace(faces, edge, role, generator));
}

export function splitEdge(part, i, point) {
  const faces = part.faces ??= [];
  for (const f of faces) if (f.edge > i) f.edge++;
  const source = faces.find(f => f.edge === i);
  if (source) {
    const role = source.role === "front" ? "side" : source.role;
    faces.push({ ...newFace(faces, i + 1, role, "facade_v1"), clear_m: source.clear_m ?? 0 });
  }
  part.outer_m.splice(i + 1, 0, point);
}

export function removePoint(part, index) {
  const ring = part.outer_m;
  if (ring.length <= 3) return;
  const faces = part.faces ??= [];
  const removed = faces.find(f => f.edge === index);
  const before = (index + ring.length - 1) % ring.length;
  // Preserve one entrance even if its starting point was removed.
  if (removed?.role === "front") {
    const neighbor = faces.find(f => f.edge === before);
    if (neighbor) neighbor.edge = index;
    removed.edge = before;
  }
  ring.splice(index, 1);
  part.faces = faces.filter(f => f.edge !== index);
  for (const f of part.faces) if (f.edge > index) f.edge--;
}

export function replaceFootprint(part, points, generator, holes = []) {
  let ring = points;
  let front = 0;
  if (area(points) < 0) {
    ring = [points[0], ...points.slice(1).reverse()];
    front = ring.length - 1;
  }
  part.outer_m = ring;
  part.holes_m = holes;
  const faces = part.faces = [];
  ring.forEach((_, i) => {
    const role = i === front ? "front" : i === (front + 2) % ring.length ? "rear" : "side";
    faces.push(newFace(faces, i, role, generator));
  });
}

export function template(part, kind, generator) {
  const box = extent(part.outer_m);
  const make = (x, y) => [round(box.left + box.w * x), round(box.top + box.h * (y - 1))];
  const outer = [make(0, 0), make(1, 0), make(1, 1), make(0, 1)];
  const inner = [];
  if (kind === "court") inner.push([make(.3, .3), make(.3, .7), make(.7, .7), make(.7, .3)]);
  if (kind === "wing") outer.splice(2, 1, make(1, .5), make(.55, .5), make(.55, 1));
  replaceFootprint(part, outer, generator, inner);
}

export function flattenIrregular(part, style) {
  if (!rectangular(part.outer_m) || part.holes_m?.length) {
    if ((part.roof ?? style.roof) !== "flat") {
      part.roof = "flat";
      delete part.height_m;
      delete part.rise_m;
    }
  }
}
