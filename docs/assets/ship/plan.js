// Deck plan as pure maths: where each folder of a Bridge lies on board, the outline of the hull, where the cargo stands.
// No graphics, so a test can check that every folder has a room, that rooms do not overlap and that they fit the hull.
// Seen from above: bow to the right (+x), port up (-z). Angles count from the bow over port.
export const H = 2.5, RAD = Math.PI / 180;
const ring = (id, area, r0, r1, a, b, door = 'in') => ({ id, area, r0, r1, a0: Math.min(a, b) * RAD, a1: Math.max(a, b) * RAD, door });
const box = (id, area, x0, x1, z0, z1) => ({ id, area, x0, x1, z0, z1 });
const row = (area, ids, r0, r1, from, to, door) => {
  const w = (to - from) / ids.length;
  return ids.map((id, i) => ring(id, area, r0, r1, from + i * w, from + (i + 1) * w, door));
};
const I = (n) => `identity/${n}/`, F = (n) => `infra/${n}/`, K = (n) => `workflow/${n}/`;
export const ROOMS = [
  { id: 'bridge', area: 'bridge', r0: 0, r1: 7, a0: -Math.PI, a1: Math.PI },
  ring('identity/agent/', 'bridge', 9, 15, -35, 35),
  ring('rules/', 'orders', 9, 15, 38, 121),
  ring('kernel/', 'orders', 9, 15, 124, 166),
  ring('protocols/standing-orders/', 'orders', 9, 15, -38, -121),
  ring('.claude/agents/', 'orders', 9, 15, -124, -166),
  ...row('identity', [I('mandants'), I('personas'), I('accounts')], 17, 22.6, -35, 35, 'in'),
  ...row('identity', [I('contracts'), I('mail-footers'), I('designs'), I('vehicles')], 24.2, 30.2, -35, 35, 'in'),
  ...row('infra', [F('secret-stores'), F('remotes'), F('channels'), F('a2a-peers'), F('a2a-brokers')], 17, 22.6, 38.5, 141, 'in'),
  ...row('infra', [F('instances'), F('backups'), F('object-stores'), F('data-rooms'), F('transcriptions'), F('utilities')], 24.2, 30.2, 38.5, 141, 'in'),
  ...row('workflow', [K('mail-profiles'), K('contexts'), K('projects'), K('briefings'), K('workloads')].reverse(), 17, 22.6, -141, -38.5, 'in'),
  ...row('workflow', [K('calendars'), K('meetings'), K('workspaces'), K('ai-services'), K('cost-centers'), K('cockpit-presets')].reverse(), 24.2, 30.2, -141, -38.5, 'in'),
  ring('trackers/', 'tech', 17, 22.6, 144.5, 165), ring('themes/', 'tech', 17, 22.6, -144.5, -165),
  ring('docs/', 'tech', 24.2, 30.2, 144.5, 169), ring('scripts/', 'tech', 24.2, 30.2, -144.5, -169),
  box('mods/', 'tech', -41, -33.4, -9.4, -1.8), box('examples/', 'tech', -41, -33.4, 1.8, 9.4),
  box('skills/', 'skills', -57.5, -42.4, -13.4, 13.4),
  box('work/tasks/', 'work', -69.6, -59, -13.4, -1.8), box('work/streams/', 'work', -76.4, -70, -13.4, -1.8), box('work/done/', 'work', -83.6, -76.8, -12.6, -1.8),
  box('work/inbox/', 'work', -66, -59, 1.8, 13.4), box('work/log', 'work', -74, -66.4, 1.8, 13.4), box('work/memory/', 'work', -83.6, -74.4, 1.8, 12.6),
  box('agents/', 'dock', 33.4, 45, -4.4, 4.4),
  box('upstream', 'engines', -108, -59, -36.8, -31.2), box('origin', 'engines', -108, -59, 31.2, 36.8),
];
export const AREAS = ['bridge', 'orders', 'identity', 'infra', 'workflow', 'skills', 'work', 'dock', 'tech', 'engines'];
export const roomById = new Map(ROOMS.map((r) => [r.id, r]));
const pol = (r, a) => [r * Math.cos(a), -r * Math.sin(a)];
export const size = (r) => (r.r1 ? { w: r.r0 ? (r.a1 - r.a0) * ((r.r0 + r.r1) / 2) : r.r1 * 1.5, d: r.r0 ? r.r1 - r.r0 : r.r1 * 1.5 } : { w: r.x1 - r.x0, d: r.z1 - r.z0 });
// Spot in a room: s along the wall, t from the door to the back wall. ry turns a part so that its z axis points at the back wall.
export function spot(r, s, t) {
  if (r.id === 'bridge') return { x: s, z: t - r.r1 * 0.75, ry: 0 };
  if (r.r1) {
    const rr = r.r0 + t, m = (r.r0 + r.r1) / 2, a = (r.a0 + r.a1) / 2 - s / m, [x, z] = pol(rr, a);
    return { x, z, ry: a + Math.PI / 2 };
  }
  const x = (r.x0 + r.x1) / 2 + s;
  return r.z1 <= 0 ? { x, z: r.z1 - t, ry: Math.PI } : { x, z: r.z0 + t, ry: 0 };
}
export const centre = (r) => { const q = spot(r, 0, size(r).d / 2); return [q.x, q.z]; };
export function contains(r, x, z, slack = 0) {
  if (r.r1) {
    const q = Math.hypot(x, z), a = Math.atan2(-z, x);
    if (q < r.r0 - slack || q > r.r1 + slack) return false;
    return !r.r0 || [a, a + 2 * Math.PI, a - 2 * Math.PI].some((b) => b >= r.a0 - slack / q && b <= r.a1 + slack / q);
  }
  return x >= r.x0 - slack && x <= r.x1 + slack && z >= r.z0 - slack && z <= r.z1 + slack;
}
export const roomAt = (x, z) => ROOMS.find((r) => contains(r, x, z)) || null;

/* Hull: distance to the outline, negative inside. A disc, a tail behind it, a dock at the bow, blended into one form. */
const rbox = (x, z, cx, cz, hx, hz, r) => { const a = Math.abs(x - cx) - hx + r, b = Math.abs(z - cz) - hz + r; return Math.hypot(Math.max(a, 0), Math.max(b, 0)) + Math.min(Math.max(a, b), 0) - r; };
const blend = (a, b, k) => { const h = Math.max(k - Math.abs(a - b), 0) / k; return Math.min(a, b) - (h * h * k) / 4; };
export const hull = (x, z) => blend(blend(blend(Math.hypot(x, z) - 31, rbox(x, z, -36, 0, 12, 10.2, 2), 7), rbox(x, z, -63.4, 0, 23.4, 14.5, 7), 8), rbox(x, z, 36, 0, 10, 5.2, 3), 4);
export const ENGINE = 34; // how far out the two engines lie
export const engine = (side) => (x, z) => rbox(x, z, -82.5, side * ENGINE, 30, 3.6, 3.5);
export const slope = (f, x, z) => { const e = 1e-3, gx = f(x + e, z) - f(x - e, z), gz = f(x, z + e) - f(x, z - e), l = Math.hypot(gx, gz) || 1; return [gx / l, gz / l]; };
// Closed outline at distance 0, walked along the edge in equal steps
export function outline(f, start, step = 0.45) {
  const pts = []; let [x, z] = start;
  const settle = () => { for (let i = 0; i < 4; i++) { const d = f(x, z), [gx, gz] = slope(f, x, z); x -= gx * d; z -= gz * d; } };
  settle();
  for (let i = 0; i < 4000; i++) {
    pts.push([x, z]);
    const [gx, gz] = slope(f, x, z); x += gz * step; z -= gx * step; settle();
    if (i > 20 && Math.hypot(x - pts[0][0], z - pts[0][1]) < step * 0.75) break;
  }
  return pts;
}
// The same point moved outwards (or inwards) to another distance, straight down the slope so that lines never cross
export function shift(f, [x, z], to) {
  const n = 12, from = f(x, z);
  for (let i = 0; i < n; i++) { const [gx, gz] = slope(f, x, z), d = (to - from) / n; x += gx * d; z += gz * d; }
  return [x, z];
}

/* Cargo: one part per file, in the room of its folder */
export function grid(n, w, d, cell = 1.5) {
  if (!n) return [];
  let cols = Math.max(1, Math.min(n, Math.round(Math.sqrt((n * w) / d)))); while (Math.ceil(n / cols) * cell > d && (cols + 1) * cell * 0.75 <= w) cols++;
  const rows = Math.ceil(n / cols), dx = Math.min(w / cols, cell * 1.7), dz = Math.min(d / rows, cell * 1.5), s = Math.min(1, Math.min(dx, dz) / cell);
  return Array.from({ length: n }, (_, i) => { const y = Math.floor(i / cols), inRow = y === rows - 1 ? n - y * cols : cols; return [(i % cols - (inRow - 1) / 2) * dx, (y - (rows - 1) / 2) * dz, s]; });
}
const base = (p) => p.split('/').filter(Boolean).at(-1);
export function cargo(data) {
  const out = [], put = (room, list, w, t0, t1, cell) => {
    const r = roomById.get(room);
    grid(list.length, w, t1 - t0, cell).forEach(([s, t, scale], i) => out.push({ ...list[i], room, ...spot(r, s, (t0 + t1) / 2 + t), s: scale }));
  };
  const of = (fam, test = () => true) => data.files.filter((f) => f.family === fam && f.tier !== 'core' && test(f.path)).map((f) => ({ path: f.path, name: base(f.path), tier: f.tier, kind: 'crate' }));
  const plain = (folder, names, kind, suffix = '') => names.map((n) => ({ path: folder + n + suffix, name: n + suffix, tier: 'core', kind }));
  for (const f of data.families) {
    const r = roomById.get(f.path); if (!r || !f.core.length) continue;
    const { w, d } = size(r), heads = f.core.filter((p) => /^_(template|schema)|^_soul-deck/.test(base(p)) || base(p) === 'README.md').slice(0, 5), rest = f.core.length - heads.length;
    const list = heads.map((p) => ({ path: p, name: p.slice(f.path.length), tier: 'core', kind: 'cabinet' }));
    if (rest) list.push({ path: `${f.path}…`, name: `+${rest}`, tier: 'core', kind: 'cabinet', more: rest });
    put(f.path, list, w - 1, d - 1.05, d - 0.25, 1.25);
    const own = of(f.path); if (f.path === 'identity/agent/') for (const n of ['IDENTITY.md', 'SOUL.md', 'INSTANCE.md']) own.push({ path: f.path + n, name: n, tier: 'user', kind: 'crate' });
    put(f.path, own, w - 1.6, 1, d - 1.6, 1.6);
  }
  const full = (id, list, cell = 1.5, m = 0.7) => { const { w, d } = size(roomById.get(id)); put(id, list, w - 2 * m, m, d - m, cell); };
  put('bridge', [['AGENTS.md', 'core'], ['bridge-config.yaml', 'user'], ['ecosystem.yaml', 'user']].map(([n, tier]) => ({ path: n, name: n, tier, kind: 'console' })), 8.5, 1.2, 2.6, 1.6);
  full('rules/', [...plain('rules/', data.rules, 'gate', '.md'), ...of('rules/').map((f) => ({ ...f, kind: 'gate' }))], 1.45);
  full('protocols/standing-orders/', [...data.orders.map((o) => ({ path: `protocols/standing-orders/${o.name}.md`, name: `${o.name}.md`, tier: 'core', kind: 'desk', eager: o.load.startsWith('eager') })), ...of('protocols/standing-orders/').map((f) => ({ ...f, kind: 'desk', eager: true }))], 1.9);
  full('kernel/', plain('kernel/', ['families.yaml', 'manifest.yaml'], 'cabinet'), 1.9);
  full('.claude/agents/', [...plain('.claude/agents/', data.agents, 'bot', '.md'), ...of('.claude/agents/').map((f) => ({ ...f, kind: 'bot' }))], 1.9);
  full('trackers/', plain('trackers/', data.trackers, 'cabinet', '.md'), 1.5); full('themes/', plain('themes/', data.themes, 'cabinet', '.yaml'), 1.5);
  full('docs/', Array.from({ length: 8 }, (_, i) => ({ path: 'docs/', name: i ? '' : `${data.docs} Dateien`, tier: 'core', kind: 'shelf', quiet: true })), 1.7); full('scripts/', Array.from({ length: 6 }, (_, i) => ({ path: 'scripts/', name: i ? '' : `${data.scripts} Dateien`, tier: 'core', kind: 'machine', quiet: true })), 1.9);
  full('mods/', plain('mods/', data.mods, 'cabinet', '/'), 1.8); full('examples/', plain('examples/', data.examples, 'model', '/'), 2.2);
  const skills = [...plain('skills/', data.skills, 'bot', '/'), ...of('skills/').map((f) => ({ ...f, name: `${f.path.split('/')[1]}/`, path: `skills/${f.path.split('/')[1]}/`, file: f.path, kind: 'bot' }))], half = Math.ceil(skills.length / 2);
  const hall = roomById.get('skills/');
  for (const [side, list] of [[-1, skills.slice(0, half)], [1, skills.slice(half)]]) grid(list.length, 14, 10.6, 2.1).forEach(([s, t, scale], i) => out.push({ ...list[i], room: 'skills/', x: (hall.x0 + hall.x1) / 2 + s, z: side * 7.4 + t, ry: Math.PI, s: scale }));
  const status = (pre) => of('work/', (p) => p.startsWith(pre) && p.endsWith('STATUS.md')).map((f) => ({ ...f, name: `${f.path.split('/').at(-2)}/` }));
  full('work/tasks/', status('work/tasks/'), 2.6, 1.2); full('work/streams/', status('work/streams/'), 2.4, 1); full('work/done/', status('work/done/'), 2.2, 1);
  full('work/inbox/', of('work/', (p) => /work\/inbox\/.*item\.yaml/.test(p)).map((f) => ({ ...f, name: f.path.split('/')[2].replace(/^\d+-\d+-/, '').slice(0, 22) + '…' })), 2.4, 1.2);
  full('work/log', of('work/', (p) => ['work/log.md', 'work/board.md'].includes(p)), 2.6, 1.6);
  full('work/memory/', [{ path: 'work/memory/MEMORY.md', name: 'MEMORY.md', tier: 'user', kind: 'crate' }, ...Array.from({ length: 17 }, () => ({ path: 'work/memory/', name: '', tier: 'user', kind: 'card', quiet: true }))], 1.6, 0.9);
  full('agents/', [...plain('agents/', ['_runtime', '_template', '_gateway'], 'cabinet', '/'), { path: 'agents/<name>/', name: '<name>/', tier: 'user', kind: 'crate' }], 1.9, 0.9);
  return out;
}
