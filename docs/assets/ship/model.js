// The ship as geometry: hull, roof, rooms, cargo, engines, dock. Knows places and colour roles, no words and no light.
import * as T from './three.js';
import { H, ROOMS, roomById, size, spot, hull, engine, slope, outline, shift, centre, ENGINE } from './plan.js';
const TAU = Math.PI * 2, clamp = (x, a, b) => Math.max(a, Math.min(b, x));

/* Collects parts with a colour role and a room number, merges them into one mesh */
export function collector() {
  const parts = [], o = new T.Object3D(), stack = [new T.Matrix4()];
  const k = { room: 0,
    add(geo, role, x = 0, y = 0, z = 0, ry = 0, rx = 0, rz = 0) {
      const g = geo.index ? geo.toNonIndexed() : geo; g.deleteAttribute('uv');
      o.position.set(x, y, z); o.rotation.set(rx, ry, rz); o.scale.setScalar(1); o.updateMatrix();
      g.applyMatrix4(new T.Matrix4().multiplyMatrices(stack.at(-1), o.matrix)); parts.push({ g, role, room: k.room });
    },
    at(x, y, z, ry, s, f) { o.position.set(x, y, z); o.rotation.set(0, ry, 0); o.scale.setScalar(s); o.updateMatrix(); stack.push(new T.Matrix4().multiplyMatrices(stack.at(-1), o.matrix)); f(); stack.pop(); },
    box: (r, w, h, d, x, y, z, ry, rx, rz) => k.add(new T.BoxGeometry(w, h, d), r, x, y + h / 2, z, ry, rx, rz),
    tube: (r, rad, h, x, y, z, seg = 18, top = rad) => k.add(new T.CylinderGeometry(top, rad, h, seg), r, x, y + h / 2, z),
    lying: (r, rad, l, x, y, z, axis = 'x', seg = 16) => k.add(new T.CylinderGeometry(rad, rad, l, seg), r, x, y, z, 0, axis === 'z' ? Math.PI / 2 : 0, axis === 'x' ? Math.PI / 2 : 0),
    ball: (r, rad, x, y, z, det = 2) => k.add(new T.IcosahedronGeometry(rad, det), r, x, y, z),
    human: (x, y, z, r = 'figure', g = 1) => { k.tube(r, 0.17 * g, 0.66 * g, x, y, z, 14, 0.11 * g); k.ball(r, 0.15 * g, x, y + 0.82 * g, z); },
    // Flat plate from a closed outline in the deck plane
    plate(role, pts, y, h, holes = []) {
      const s = new T.Shape(pts.map(([x, z]) => new T.Vector2(x, -z))); s.holes = holes.map((q) => new T.Path(q.map(([x, z]) => new T.Vector2(x, -z))));
      k.add(new T.ExtrudeGeometry(s, { depth: h, bevelEnabled: false }), role, 0, y, 0, 0, -Math.PI / 2);
    },
    finished() {
      for (const { g, room } of parts) { const n = g.attributes.position.count; g.setAttribute('color', new T.BufferAttribute(new Float32Array(n * 3), 3)); g.setAttribute('room', new T.BufferAttribute(new Float32Array(n).fill(room), 1)); g.setAttribute('glow', new T.BufferAttribute(new Float32Array(n), 1)); }
      const mesh = joined(parts.map((p) => p.g)); let at = 0;
      mesh.userData.ranges = parts.map(({ g, role }) => { const n = g.attributes.position.count, r = [at, n, role]; at += n; if (GLOW[role]) mesh.attributes.glow.array.fill(GLOW[role], r[0], r[0] + n); return r; });
      return mesh;
    } };
  return k;
}
function joined(list) { // one geometry out of many, all of them without an index and with the same attributes
  const g = new T.BufferGeometry();
  for (const name of ['position', 'normal', 'color', 'room', 'glow']) { const all = list.map((q) => q.attributes[name].array), a = new Float32Array(all.reduce((n, q) => n + q.length, 0)); let at = 0; for (const q of all) { a.set(q, at); at += q.length; } g.setAttribute(name, new T.BufferAttribute(a, list[0].attributes[name].itemSize)); }
  return g;
}
const GLOW = { light: 1, stripe: 0.12, capCore: 0.75, capUser: 0.75 };
export function tint(mesh, paints) {
  const a = mesh.attributes.color, f = new T.Color();
  for (const [at, n, role] of mesh.userData.ranges) { f.set(paints[role] || '#ff00ff'); for (let i = at; i < at + n; i++) a.setXYZ(i, f.r, f.g, f.b); }
  a.needsUpdate = true;
}
const sheet = (rows, flip) => { // surface through rows of points
  const pos = rows.flat(2), idx = [], m = rows[0].length;
  for (let i = 0; i < rows.length - 1; i++) for (let j = 0; j < m - 1; j++) { const a = i * m + j, b = a + m; idx.push(...(flip ? [a, a + 1, b + 1, a, b + 1, b] : [a, b + 1, a + 1, a, b, b + 1])); }
  const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals(); return g;
};

/* A vessel: outline, walls, sloping rim; and its roof as a second part that the cut takes away */
const RIM = [[0.45, H], [1.0, H - 0.3], [1.25, H - 0.45], [2.05, H - 1.02], [2.3, H - 1.24], [3.2, H - 2.3], [3.75, H - 3.5], [3.8, H - 4.3], [3.2, H - 5.2], [1.2, H - 6.4], [-2, H - 7.4], [-8, H - 8]];
const PAINT = ['hull', 'hull', 'stripe', 'hull', 'hull', 'hull', 'hull', 'under', 'under', 'under', 'under'];
function vessel(k, roof, f, start, { width = 1, spine, rise, bands = [], k0 = 'hull' }) {
  const edge = outline(f, start), ring = [...edge, edge[0]], at = (d) => ring.map((p) => shift(f, p, d));
  const lines = RIM.map(([d, y]) => at(d * width).map(([x, z]) => [x, y, z]));
  PAINT.forEach((role, i) => k.add(sheet([lines[i], lines[i + 1]]), role === 'hull' ? k0 : role));
  const inner = at(0).map(([x, z]) => [x, H, z]); k.add(sheet([inner, lines[0]]), 'section'); k.add(sheet([at(0).map(([x, z]) => [x, 0, z]), inner]), 'wall');
  k.plate('slab', edge, -0.5, 0.5);
  // Roof: from the rim up to the spine
  const height = (x, z) => H + rise * (1 - (1 - clamp(-(f(x, z) - 0.45 * width) / spine.deep, 0, 1)) ** 2.1), rows = 34, top = [];
  for (let i = 0; i <= rows; i++) { const u = (i / rows) ** 1.25; top.push(lines[0].map(([x, , z]) => { const s = spine.at(x), px = x + (s - x) * u, pz = z + ((spine.z || 0) - z) * u; return [px, i ? height(px, pz) : H, pz]; })); }
  for (let i = 0; i < rows; i++) roof.add(sheet([top[i + 1], top[i]]), bands.some(([a, b]) => i >= a && i < b) ? 'stripe' : k0);
  return { edge, height };
}
const arc = (r0, r1, a0, a1, n = Math.max(4, Math.ceil(((a1 - a0) * r1) / 0.7))) => [...Array.from({ length: n + 1 }, (_, i) => [r1, a0 + ((a1 - a0) * i) / n]), ...Array.from({ length: n + 1 }, (_, i) => [r0, a1 - ((a1 - a0) * i) / n])].map(([r, a]) => [r * Math.cos(a), -r * Math.sin(a)]);
const wall = (k, pts) => { k.plate('wall', pts, 0, H - 0.02); k.plate('section', pts, H - 0.02, 0.05); };
function room(k, r) {
  const T2 = 0.13, floor = `a-${r.area}`;
  if (r.id === 'bridge') { k.plate(floor, arc(0.01, 6.85, 0, TAU - 1e-4), 0, 0.05); for (let i = 0; i < 4; i++) { const g = 0.12, a = Math.PI / 4 + (i * Math.PI) / 2; wall(k, arc(6.86, 7.12, a - Math.PI / 4 + g, a + Math.PI / 4 - g)); } return; }
  if (r.r1) {
    k.plate(floor, arc(r.r0 + T2, r.r1 - T2, r.a0 + T2 / r.r0, r.a1 - T2 / r.r0), 0, 0.05);
    for (const a of [r.a0, r.a1]) { const c = Math.cos(a), s = Math.sin(a), q = (rr, side) => [rr * c - side * s * T2, -rr * s - side * c * T2]; wall(k, [q(r.r0, -1), q(r.r1, -1), q(r.r1, 1), q(r.r0, 1)]); }
    const mid = (r.a0 + r.a1) / 2, doors = (r.a1 - r.a0) * r.r0 > 16 ? [r.a0 + (r.a1 - r.a0) * 0.22, r.a0 + (r.a1 - r.a0) * 0.78] : [mid], half = 0.75 / r.r0;
    let from = r.a0; for (const d of [...doors, null]) { const to = d === null ? r.a1 : d - half; if (to > from) wall(k, arc(r.r0 - T2, r.r0 + T2, from, to)); from = d + half; }
    if (r.r1 < 30) wall(k, arc(r.r1 - T2, r.r1 + T2, r.a0, r.a1)); return;
  }
  const rect = (x0, x1, z0, z1) => [[x0, z0], [x1, z0], [x1, z1], [x0, z1]];
  k.plate(floor, rect(r.x0 + T2, r.x1 - T2, r.z0 + T2, r.z1 - T2), 0, 0.05);
  if (r.area === 'engines' || r.id === 'agents/') return;
  const open = r.id === 'skills/', near = r.z1 <= 0 ? r.z1 : r.z0;
  for (const x of [r.x0, r.x1]) for (const [a, b] of open ? [[r.z0, -1.8], [1.8, r.z1]] : [[r.z0, r.z1]]) wall(k, rect(x - T2, x + T2, a, b));
  if (!open) { const m = (r.x0 + r.x1) / 2; wall(k, rect(r.x0, m - 0.85, near - T2, near + T2)); wall(k, rect(m + 0.85, r.x1, near - T2, near + T2)); const far = r.z1 <= 0 ? r.z0 : r.z1; wall(k, rect(r.x0, r.x1, far - T2, far + T2)); }
}

/* One part of the cargo, built around its own spot, its front towards the door (-z) */
const TRIM = { core: 'coreTrim', org: 'orgTrim', user: 'userTrim' };
export const PART = {
  cabinet(k, c) { const r = c.tier, h = c.more ? 1.5 : 1.25; k.box(r, 1, h, 0.5, 0, 0, 0); k.box(TRIM[r], 0.72, 0.3, 0.03, 0, h * 0.62, -0.26); for (const y of [0.16, 0.4]) k.box(TRIM[r], 0.72, 0.05, 0.03, 0, y, -0.26); },
  crate(k, c) { const r = c.tier; k.box(r, 1.02, 0.62, 0.8, 0, 0, 0); k.box(TRIM[r], 1.06, 0.07, 0.84, 0, 0.44, 0); k.box('bright', 0.62, 0.02, 0.44, 0, 0.62, 0); for (const y of [-0.1, 0.02]) k.box(TRIM[r], 0.42, 0.012, 0.04, 0, 0.64, y); },
  gate(k, c) { const r = c.tier; for (const x of [-0.42, 0.42]) k.box(r, 0.2, 0.95, 0.3, x, 0, 0); k.box(r, 1.04, 0.24, 0.3, 0, 0.92, 0); k.box('light', 0.6, 0.04, 0.32, 0, 0.88, 0); k.box(TRIM[r], 1.06, 0.05, 0.32, 0, 1.12, 0); },
  desk(k, c) { const r = c.tier; k.box(r, 0.2, 0.8, 0.2, 0, 0, 0.05); k.box(r, 0.5, 0.06, 0.5, 0, 0, 0.05); k.box(r, 0.86, 0.08, 0.62, 0, 0.82, 0, 0, -0.45); k.box('bright', 0.66, 0.03, 0.46, 0, 0.9, -0.02, 0, -0.45); if (c.eager) { k.tube('dark', 0.03, 0.5, 0.36, 0.86, 0.24, 8); k.ball('light', 0.17, 0.36, 1.46, 0.24); } },
  bot(k, c) { const org = c.tier === 'org'; k.tube(org ? 'org' : c.tier === 'user' ? 'userTrim' : 'core', 0.44, 0.1, 0, 0, 0, 24); k.tube('ai', 0.31, 0.5, 0, 0.1, 0, 24, 0.24); k.box('ai', 0.52, 0.4, 0.42, 0, 0.66, 0); k.box('dark', 0.42, 0.24, 0.03, 0, 0.74, -0.215); for (const x of [-0.1, 0.1]) k.box('light', 0.09, 0.11, 0.02, x, 0.8, -0.235); k.tube('dark', 0.02, 0.16, 0, 1.06, 0, 6); k.ball('warn', 0.065, 0, 1.26, 0); for (const x of [-1, 1]) k.box('ai', 0.1, 0.1, 0.4, x * 0.36, 0.42, -0.16); },
  console(k, c) { const r = c.tier; k.box(r, 1.2, 0.7, 0.6, 0, 0, 0); k.box('dark', 1.08, 0.05, 0.5, 0, 0.72, -0.02, 0, -0.22); k.box('light', 0.8, 0.03, 0.08, 0, 0.8, -0.1, 0, -0.22); },
  shelf(k) { k.box('wood', 1.5, 1.5, 0.45, 0, 0, 0); for (const y of [0.2, 0.62, 1.04]) for (let i = 0; i < 8; i++) k.box(['core', 'bright', 'coral', 'metal'][(i * 3 + Math.round(y * 10)) % 4], 0.13, 0.26 + ((i * 5) % 3) * 0.04, 0.1, -0.6 + i * 0.17, y, -0.24); for (let i = 0; i < 7; i++) k.box(['core', 'bright', 'coral', 'metal'][(i * 5) % 4], 0.14, 0.2, 0.3, -0.55 + i * 0.18, 1.5, 0); },
  machine(k) { k.box('machine', 1.5, 1.1, 0.9, 0, 0, 0); for (let i = 0; i < 4; i++) k.box('dark', 1.0, 0.1, 0.03, -0.14, 0.18 + i * 0.22, -0.46); for (let i = 0; i < 4; i++) k.box(i % 2 ? 'light' : 'core', 0.12, 0.08, 0.03, 0.56, 0.2 + i * 0.22, -0.46); k.add(new T.TorusGeometry(0.3, 0.09, 10, 24), 'core', -0.3, 1.14, 0, 0, Math.PI / 2); k.tube('metal', 0.1, 0.5, 0.42, 1.1, 0, 14); },
  model(k) { k.box('wood', 1.7, 0.5, 1.2, 0, 0, 0); k.tube('coral', 0.46, 0.14, 0.3, 0.62, 0, 28, 0.34); k.tube('bright', 0.16, 0.12, 0.3, 0.74, 0, 16, 0.05); k.box('coral', 0.8, 0.12, 0.34, -0.4, 0.62, 0); for (const z of [-0.42, 0.42]) k.lying('coral', 0.08, 0.8, -0.4, 0.68, z); },
  card(k) { k.box('user', 0.5, 0.36, 0.07, 0, 0.34, 0, 0, -0.3); k.box('userTrim', 0.07, 0.36, 0.07, 0, 0, 0.04); },
};
const furnish = {
  bridge(k) { // you in the chair, the agent beside you, the table in the middle
    k.tube('slab', 3, 0.16, 0, 0.05, 0.4, 48); k.tube('core', 1.15, 0.12, 0.9, 0.21, 0.4, 40); k.tube('dark', 0.95, 0.5, 0.9, 0.3, 0.4, 40, 0.6); k.tube('light', 0.8, 0.05, 0.9, 0.82, 0.4, 40);
    k.tube('dark', 0.5, 0.12, -1.5, 0.21, -0.35, 24); k.box('coral', 0.9, 0.34, 0.9, -1.5, 0.33, -0.35); k.box('coral', 0.2, 1.0, 0.9, -1.98, 0.5, -0.35); for (const z of [-0.82, 0.12]) k.box('dark', 0.7, 0.12, 0.14, -1.45, 0.84, z); k.human(-1.42, 0.62, -0.35, 'human', 1.25);
    k.at(-1.35, 0.21, 1.55, Math.PI * 1.5, 1.25, () => PART.bot(k, { tier: 'core' }));
  },
  'work/log'(k, u) { k.lying('bright', 0.42, 3.4, -70.2, 0.6, 12.3); k.box('bright', 3.4, 0.03, 2.4, -70.2, 0.12, 10.9); for (let i = 0; i < 7; i++) k.box('metal', 2.4 + ((i * 7) % 4) * 0.2, 0.012, 0.08, -70.1, 0.16, 9.95 + i * 0.29); k.box('wood', 3.9, 1.8, 0.12, -70.2, 0.3, 2.6, Math.PI); for (let c = 0; c < 4; c++) for (let i = 0; i < 4 - c; i++) u.box(['user', 'coral', 'core', 'bright'][c], 0.66, 0.26, 0.05, -71.5 + c * 0.9, 1.7 - i * 0.36, 2.72); },
  'work/inbox/'(k, u) { for (let i = 0; i < 15; i++) k.lying('metal', 0.09, 1.5, -65 + i * 0.38, 0.5, 11.9, 'z'); for (const z of [11.1, 12.7]) k.box('dark', 5.9, 0.46, 0.1, -62.4, 0.1, z); u.box('user', 0.7, 0.4, 0.6, -63.6, 0.6, 11.9, 0.2); u.box('user', 0.7, 0.4, 0.6, -61.8, 0.6, 11.9, -0.1); k.tube('dark', 0.3, 0.6, -60.2, 0, 3.3, 20); k.tube('warn', 0.22, 0.14, -60.2, 0.6, 3.3, 20); k.human(-61.4, 0.05, 3.4, 'human', 1.15); },
  'work/streams/'(k) { k.add(new T.TorusGeometry(1.1, 0.16, 12, 40), 'metal', -73.2, 0.3, -11.6, 0, Math.PI / 2); k.add(new T.TorusGeometry(1.1, 0.05, 12, 40), 'light', -73.2, 0.48, -11.6, 0, Math.PI / 2); },
  'work/done/'(k, u) { for (let i = 0; i < 9; i++) u.box(i % 2 ? 'wood' : 'bright', 0.85, 0.5, 0.7, -82.4 + (i % 3) * 0.95, Math.floor(i / 3) * 0.52, -11.5); },
  'work/memory/'(k, u) { k.box('wood', 6.6, 0.08, 0.6, -79, 0.9, 12); for (let i = 0; i < 18; i++) u.box(i % 3 ? 'user' : 'bright', 0.24, 0.3 + ((i * 7) % 3) * 0.08, 0.4, -82 + i * 0.35, 0.98, 12); },
  'agents/'(k, u) { // the airlock: two gates one after the other, landing lights, dish
    for (const x of [33.2, 44.7]) for (const s of [-1, 1]) { k.box('core', 0.5, 2.35, 2.5, x, 0.05, s * 2.75); k.box('coreTrim', 0.54, 0.16, 2.5, x, 1.5, s * 2.75); k.box('light', 0.56, 1.5, 0.12, x, 0.3, s * 1.52); } for (let i = 0; i < 6; i++) for (const z of [-3.9, 3.9]) k.tube('light', 0.13, 0.08, 34.4 + i * 1.9, 0.05, z, 14);
    k.tube('dark', 0.1, 1.5, 43.6, 0, -3.2, 12); k.add(new T.SphereGeometry(0.95, 28, 10, 0, TAU, 0, 1.1), 'machine', 43.9, 2.4, -3.2, 0, 0, 1.9); k.human(36.2, 0.05, 2.9, 'human', 1.15); u.at(38, 0.05, 3, 0, 1.1, () => PART.bot(u, { tier: 'user' })); },
};
function drive(k, side) { // the two engines are the two git remotes
  const r = side < 0 ? 'core' : 'user', z = side * ENGINE;
  for (let i = 0; i < 17; i++) k.add(new T.TorusGeometry(1.85, 0.17, 10, 30, Math.PI), i % 3 ? r : 'bright', -63 - i * 2.6, 0.05, z, Math.PI / 2);
  k.add(new T.SphereGeometry(3.3, 36, 18).scale(1.05, 0.86, 1), side < 0 ? 'capCore' : 'capUser', -55.6, 0.9, z); // the bow cap glows in the colour of what this engine carries
  k.lying('light', 0.42, 45, -84, 0.62, z); k.box('dark', 47, 0.24, 1.6, -84, 0.05, z); for (let i = 0; i < 14; i++) for (const s of [-1, 1]) k.box('machine', 1.1, 0.5, 0.5, -64 - i * 3, 0.05, z + s * 2.35);
}
function dome(k, x, y, z, rx, ry, rz) {
  const line = (pts, r) => k.add(new T.TubeGeometry(new T.CatmullRomCurve3(pts.map((p) => new T.Vector3(...p))), 40, r, 8), 'rib'), p = (a, b) => [x + Math.cos(a) * Math.cos(b) * rx, y + Math.sin(b) * ry, z + Math.sin(a) * Math.cos(b) * rz], seq = (n, f) => Array.from({ length: n + 1 }, (_, i) => f(i / n));
  k.add(new T.CylinderGeometry(rx * 1.12, rx * 1.26, 0.7, 72), 'stripe', x, y - 0.25, z); k.add(new T.SphereGeometry(rx * 0.97, 48, 20, 0, TAU, 0, Math.PI / 2).scale(1, ry / rx, rz / rx), 'glass', x, y, z);
  for (let i = 0; i < 7; i++) line(seq(18, (t) => p((i / 7) * Math.PI, t * Math.PI)), 0.1); for (const b of [0.4, 0.85]) line(seq(40, (t) => p(t * TAU, b)), 0.1);
}

export function buildShip(cargo) {
  const lower = collector(), roof = collector(), tiers = { core: collector(), org: collector(), user: collector() };
  const nr = (id) => ROOMS.findIndex((r) => r.id === id) + 1;
  const main = vessel(lower, roof, hull, [46, 0], { rise: 4.6, spine: { deep: 22, at: (x) => (x > -14 ? 0 : x < -44 ? Math.max(x, -74) : -44 * ((-14 - x) / 30)) }, bands: [[3, 5], [13, 14]] });
  for (const s of [-1, 1]) {
    vessel(lower, roof, engine(s), [-52.6, s * ENGINE], { width: 0.62, rise: 2.1, spine: { deep: 3.6, z: s * ENGINE, at: (x) => clamp(x, -109, -56) }, bands: [[4, 7]] });
    const y = 0.5, h = 0.9, a = [[-58, 14.6], [-72, 14.6], [-90, 31.6], [-79, 31.6]].map(([x, z]) => [x, s * z]), b = [[-61, 14.6], [-63.4, 14.6], [-83.4, 31.6], [-81.4, 31.6]].map(([x, z]) => [x, s * z]);
    lower.plate('hull', s > 0 ? a : [...a].reverse(), y, h); lower.plate('stripe', s > 0 ? b : [...b].reverse(), y + h, 0.04);
  }
  for (const r of ROOMS) { lower.room = nr(r.id); room(lower, r); tiers.user.room = nr(r.id); furnish[r.id]?.(lower, tiers.user); if (r.area === 'engines') drive(lower, r.id === 'upstream' ? -1 : 1); }
  lower.room = 0;
  for (let i = 0; i < 15; i++) lower.box('light', 0.9, 0.03, 0.12, -32 - i * 3.4, 0.01, 0); // guiding lights along the spine
  for (const [r, n] of [[8.05, 28], [16, 52], [23.4, 72]]) for (let i = 0; i < n; i++) { const a = ((i + 0.5) / n) * TAU; if (r > 16 && Math.abs(a - Math.PI) < 0.1) continue; lower.box('metal', 0.5, 0.02, 0.07, r * Math.cos(a), 0.005, -r * Math.sin(a), a + Math.PI / 2); }
  for (const c of cargo) { const k = tiers[c.tier]; k.room = nr(c.room); k.at(c.x, 0.05, c.z, c.ry, c.s * (c.kind === 'crate' ? 1.12 : 1), () => PART[c.kind](k, c)); }
  dome(roof, 0, main.height(0, 0) - 0.1, 0, 5.4, 2.7, 5.4);
  // windows in the roof, lying flat on it
  for (const [q, n] of [[13, 34], [22.5, 52], [27.4, 64]]) for (let i = 0; i < n; i++) { if ((i * 7 + n) % 9 < 2) continue; const a = ((i + 0.5) / n) * TAU, x = q * Math.cos(a), z = -q * Math.sin(a); if (x < -20 && Math.abs(z) < 14) continue; pane(roof, main.height, x, z, a + Math.PI / 2, i); }
  for (let i = 0; i < 16; i++) for (const z of [-9.4, 9.4]) if ((i * 5) % 7) pane(roof, main.height, -39 - i * 2.8, z, 0, i);
  return { lower, roof, tiers, height: main.height };
}
/* The cargo deck: the same rooms as thin floors, so that ORG and USER can be lifted off the hull */
export function buildDeck() {
  const k = collector(); k.plate('slab', outline(hull, [46, 0]), -0.4, 0.34);
  for (const r of ROOMS) { if (r.area === 'engines') continue; k.room = ROOMS.indexOf(r) + 1; const at = (s, t) => { const q = spot(r, s, t); return [q.x, q.z]; }, { w, d } = size(r); k.plate(`a-${r.area}`, r.id === 'bridge' ? arc(0.01, 6.85, 0, TAU - 1e-4) : r.r1 ? arc(r.r0 + 0.2, r.r1 - 0.2, r.a0 + 0.2 / r.r0, r.a1 - 0.2 / r.r0) : [at(-w / 2 + 0.2, 0.2), at(w / 2 - 0.2, 0.2), at(w / 2 - 0.2, d - 0.2), at(-w / 2 + 0.2, d - 0.2)], -0.06, 0.08); }
  return k;
}
function pane(k, height, x, z, ry, i) {
  const e = 0.05, n = new T.Vector3((height(x - e, z) - height(x + e, z)) / (2 * e), 1, (height(x, z - e) - height(x, z + e)) / (2 * e)).normalize(), t = new T.Vector3(Math.cos(ry), 0, -Math.sin(ry)); t.addScaledVector(n, -t.dot(n)).normalize();
  const m = new T.Matrix4().makeBasis(t, n, t.clone().cross(n)).setPosition(x, height(x, z), z);
  k.add(new T.BoxGeometry(1.24, 0.06, 0.52).applyMatrix4(m), 'glass'); k.add(new T.BoxGeometry(1.04, 0.1, 0.34).applyMatrix4(m), i % 4 ? 'light' : 'bright');
}
/* Things around the ship at the outermost level */
export function buildYard() { // open-bridge itself: a dry dock with the next hull in it, only CORE inside
  const k = collector(), roof = collector(); vessel(k, roof, (x, z) => hull(x * 1, z), [46, 0], { rise: 4.6, spine: { deep: 22, at: (x) => x }, k0: 'core' });
  for (const r of ROOMS) if (r.area !== 'engines') room(k, r);
  for (const x of [-70, -35, 0, 35]) { for (const z of [-44, 44]) k.box('machine', 2.4, 34, 2.4, x, -8, z); k.box('machine', 2.4, 2.4, 90.4, x, 26, 0); k.box('warn', 3.4, 3, 5, x, 21.5, x % 2 ? 14 : -12); k.tube('dark', 0.25, 14, x, 8, x % 2 ? 14 : -12, 8); }
  for (const z of [-44, 44]) { k.box('core', 116, 3, 5, -17.5, -11, z); for (let i = 0; i < 14; i++) k.box('light', 2, 0.6, 0.4, -72 + i * 8.4, -9.4, z + 2.6); }
  return k;
}
export function buildDepot() { // an organisation's overlay: containers on a platform
  const k = collector(); k.tube('machine', 34, 3, 0, -4, 0, 8); k.tube('stripe', 34.5, 1, 0, -2.4, 0, 8); k.tube('dark', 6, 16, 0, -20, 0, 8, 12);
  for (let x = 0; x < 5; x++) for (let z = 0; z < 4; z++) { const n = 1 + ((x * 3 + z * 5) % 3); for (let y = 0; y < n; y++) { k.box('org', 8.4, 5, 6, -20 + x * 10, -1 + y * 5.1, -14 + z * 9); k.box('orgTrim', 8.6, 0.5, 6.2, -20 + x * 10, 2 + y * 5.1, -14 + z * 9); } }
  k.box('machine', 2, 30, 2, 27, -1, -16); k.box('warn', 34, 2, 2, 14, 28, -16); return k;
}
export function buildRelay() { const k = collector(); k.tube('machine', 3, 9, 0, -4, 0, 24); k.add(new T.TorusGeometry(8, 0.7, 12, 60), 'core', 0, 1, 0, 0, Math.PI / 2); for (const a of [0, 2.1, 4.2]) k.lying('machine', 0.5, 8, Math.cos(a) * 4, 1, Math.sin(a) * 4, a ? 'z' : 'x'); k.add(new T.SphereGeometry(4, 30, 12, 0, TAU, 0, 1.1), 'bright', 0, 9, 0, 0, Math.PI); k.ball('warn', 0.8, 0, 9.5, 0); return k; }
export function buildStranger() { // a closed dark wedge, nobody to be seen
  const k = collector(), tri = (r, ...p) => { const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(p.flat(), 3)); g.computeVertexNormals(); k.add(g, r); }, a = [44, 0, 0], b = [-16, 15, 0], c = [-25, 1, 0], d = [-18, -5, 0];
  for (const v of [1, -1]) { const e = [-34, 1.4, v * 29], f = [2, 4.4, v * 8], t = (r, x, y, z) => (v > 0 ? tri(r, x, y, z) : tri(r, x, z, y)); t('wedgeEdge', a, b, f); t('wedge', f, b, e); t('wedge', a, f, e); t('wedgeEdge', e, b, c); t('wedgeEdge', a, e, d); t('wedgeEdge', e, c, d); }
  return k;
}
export { centre, spot, size, roomById, slope };
