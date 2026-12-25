// The page: panel, labels, pointer, keyboard, and the stories that run through the ship. The stage draws, this file decides.
import data from './data.js';
import { ROOMS, AREAS, H, cargo, centre, roomById, roomAt, spot, size } from './plan.js';
import { ROOM, AREA, SHIP, CHAIN, LEARN, LEAVE, GATES, ASK, UI } from './texts.js';
import { NOTE } from './notes.js';
import { KIND, PART, FIELD, FILE, VALUE } from './explain.js';
import { blocks, cut } from './read.js';
import { OWN, FOLDER } from './links.js';
import * as host from './host.js';
import { startStage } from './stage.js';
import { PALETTE } from './palette.js';
import { FLEET, MINE } from './fleet.js';
import { SCREEN, FLEET_FROM, approach } from './flight.js';

const $ = (q) => document.querySelector(q), items = cargo(data), small = () => innerWidth < 900;
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
const S = { lang: host.lang(), view: 'areas', area: null, room: null, file: null, raw: false, ship: null, fleet: false, decks: 'together', update: null, updated: false, leave: null, chain: null, step: 0, playing: false, links: 'refs', reader: 'session', learn: null, ask: null, supply: null, hover: null };
let stage = null, started = false;
const L = (pair, i = 0) => pair[i + (S.lang === 'en' ? 1 : 0)], u = (key, fill = {}) => L(UI[key]).replace(/\{(\w+)\}/g, (_, k) => fill[k]);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);

/* What belongs together */
const fileOf = new Map(data.files.map((f) => [f.path, f])), itemOf = new Map(); for (const c of items) if (!c.quiet && !itemOf.has(c.path)) itemOf.set(c.path, c);
const family = new Map(data.families.map((f) => [f.path, f])), known = (p) => roomById.has(p);
const edges = data.edges.filter((e) => known(e.from) && known(e.to) && e.from !== e.to), pairs = [...new Map(edges.map((e) => [`${e.from}>${e.to}`, e])).values()];
const out = (r) => pairs.filter((e) => e.from === r), into = (r) => pairs.filter((e) => e.to === r);
const count = (t) => items.filter((c) => c.tier === t && c.name).length;
const OPENS = [[/^(AGENTS|bridge-config|ecosystem)|bridge-config/, 'bridge'], [/families/, 'kernel/'], [/identity\/agent/, 'identity/agent/'], [/listing:skills/, 'skills/'], [/listing:agents/, '.claude/agents/'], [/memory/, 'work/memory/'], [/instances/, 'infra/instances/'], [/standing-orders/, 'protocols/standing-orders/'], [/worklog|board/, 'work/log']];
const readers = { session: new Set(), subagent: new Set() }; for (const s of data.start) for (const [re, r] of OPENS) if (re.test(s.what)) { for (const who of s.reaches) readers[who].add(r); break; }
const roomOfFile = (p) => itemOf.get(p)?.room || ROOMS.filter((r) => p.startsWith(r.id)).sort((a, b) => b.id.length - a.id.length)[0]?.id || 'bridge';
const kindOf = (p) => (KIND[p] ? p : p.includes('/') ? Object.keys(KIND).filter((k) => k && p.startsWith(k)).sort((a, b) => b.length - a.length)[0] : '');
const openAs = (p) => items.find((c) => c.file === p)?.path || p, short = (p, list = []) => { const q = p.split('/'), n = q.at(-1); return /^(STATUS\.md|SKILL\.md|item\.yaml)$/.test(n) ? `${q.at(-2)}/` : list.filter((o) => o.endsWith(`/${n}`)).length > 1 ? q.slice(-2).join('/') : n; };
const noteOf = (p) => NOTE[p.replace(/\/$/, '').replace(/\.md$/, '')];

const TOP5 = [...new Set(pairs.map((e) => e.to))].sort((a, b) => into(b).length - into(a).length).slice(0, 5);

/* Where a file lives on GitHub */
const repoPath = (p) => fileOf.get(itemOf.get(p)?.file || p)?.src || OWN[p] || p;
const hub = (p) => (p ? `${host.REPO}/${/\.\w+$/.test(p) ? 'blob' : 'tree'}/${host.REF}/${p.replace(/\/$/, '')}` : host.REPO);
const ext = (p, text, cls = 'plain') => `<a class="${cls}" href="${esc(hub(p))}" target="_blank" rel="noopener">${esc(text)}</a>`;

/* Flights */
const ring = (r) => { const { w, d } = size(r); return r.id === 'bridge' ? [[-7, 0], [7, 0], [0, -7], [0, 7]] : [-0.5, -0.25, 0, 0.25, 0.5].flatMap((s) => [spot(r, s * w, 0), spot(r, s * w, d)].map((q) => [q.x, q.z])); };
const LIFT = 104, SHIPBOX = [[-114, -37], [-114, 37], [47, -6], [47, 6], [0, -34], [0, 34]], fleetBox = Object.values(FLEET).flatMap((f) => [[f.x - f.r, f.z - f.r * 0.6], [f.x + f.r, f.z + f.r * 0.6]]);
const go = {
  fleet: (now) => stage?.fly(stage.fit(fleetBox, 1.1), now), ship: (now) => { if (!stage) return; const apart = S.view === 'tiers' && S.decks === 'apart', v = stage.fit(apart ? [...SHIPBOX, ...SHIPBOX.map(([x, z]) => [x, z - LIFT * 0.62])] : SHIPBOX, apart ? 1.04 : 1.08); stage.fly({ ...v, vh: Math.min(v.vh, 200 * SCREEN.q) }, now); },
  area: (a) => stage?.fly(stage.fit(ROOMS.filter((r) => r.area === a).flatMap(ring), 1.18)),
  room: (id, pad = 1.45) => { if (!stage) return; const v = stage.fit(ring(roomById.get(id)), pad); stage.fly({ ...v, vh: Math.max(v.vh, 13) }); },
  item: (c) => stage?.fly({ x: c.x, z: c.z, vh: 11 }),
  other: (id) => { const f = FLEET[id], v = stage?.fit([[f.x - f.r, f.z - f.r], [f.x + f.r, f.z + f.r]], 1.5); if (v) stage.fly({ ...v, vh: Math.max(v.vh, (FLEET_FROM + 72) * SCREEN.q) }); },
};
function openRoom(id, fly = true) { Object.assign(S, { room: id, file: null, area: roomById.get(id).area, ship: null }); if (fly) go.room(id); render(true); }
function openFile(path) { S.raw = false; const c = itemOf.get(path), r = roomOfFile(path); Object.assign(S, { room: r, file: path, area: roomById.get(r).area, ship: null }); if (c) go.item(c); else go.room(r); render(true); }
function setView(v) { Object.assign(S, { view: v, room: null, file: null, area: null, ship: null, playing: false, chain: null, step: 0, learn: null }); if (v !== 'tiers') S.decks = 'together'; go.ship(); render(true); }
function up() {
  if (S.file) { const r = S.room; S.file = null; go.room(r); } else if (S.room) { S.room = null; if (S.view === 'chain' && S.chain) showStep(S.step); else if (S.view === 'areas' && S.area && ROOMS.filter((r) => r.area === S.area).length > 1) go.area(S.area); else { S.area = null; go.ship(); } }
  else if (S.ship) { S.ship = null; go.fleet(); } else if (S.chain) { S.chain = null; S.playing = false; go.ship(); } else if (S.area) { S.area = null; go.ship(); } else go.fleet();
  render(true);
}

/* Stories: the chain of command, questions between Bridges, an update */
let clock = 0, due = 0; const flights = [];
const mid = (id, y = 1.6) => { const [x, z] = centre(roomById.get(id)); return [x, y, z]; };
const spotOf = (st) => { const c = st.file && itemOf.get(st.file); return c ? [c.x, 1.6, c.z] : st.room === 'bridge' ? (st.who === 'you' ? [-1.4, 2, -0.3] : [-1.3, 2, 1.5]) : mid(st.room); };
const send = (from, to, paint, takes, more = {}) => flights.push({ from, to, paint, t0: clock, takes: calm ? 0.01 : takes, ...more });
function showStep(i, from = null) {
  const c = CHAIN.find((q) => q.id === S.chain); S.step = Math.max(0, Math.min(c.steps.length - 1, i)); S.room = S.file = null; const st = c.steps[S.step], a = from === null ? null : spotOf(c.steps[from]);
  if (a && from !== S.step) send(a, spotOf(st), st.stop ? 'refusal' : { you: 'human', agent: 'answer', rule: 'supply', file: 'supply' }[st.who], 1);
  const pts = [...ring(roomById.get(st.room)), ...(from === null ? [] : ring(roomById.get(c.steps[from].room))), [-9, 0], [9, 0]]; const v = stage?.fit(pts, 1.5); if (v) stage.fly({ ...v, vh: Math.max(v.vh, 46) });
  due = clock + 1.4 + L(st.x).length * 0.047; render(); $('#panel .card')?.scrollIntoView({ block: 'nearest' });
}
const AT = { mine: [44, 3, 0], jordan: null, priya: null, relay: null, stranger: null, yard: null, depot: null, sealed: null };
for (const [id, f] of Object.entries(FLEET)) { const d = { jordan: 77, priya: 77, sealed: 77, stranger: 40, relay: 0, yard: 0, depot: 0 }[id] * f.s; AT[id] = [f.x + Math.cos(f.ry) * d, 4, f.z - Math.sin(f.ry) * d]; }
const way = (from, to) => (from === 'priya' || to === 'priya' ? [[AT[from], AT.relay], [AT.relay, AT[to]]] : [[AT[from], AT[to]]]);
function ask(id) { const q = ASK.find((a) => a.id === id), to = q.to || 'mine', legs = way(q.from, to); S.ask = { id, phase: 'out', gate: -1, next: 0 }; S.supply = S.ship = null; flights.length = 0; legs.forEach((l, i) => send(l[0], l[1], 'question', 1.5, { t0: clock + i * 1.5, size: 1.6 })); S.ask.next = clock + (calm ? 0.02 : legs.length * 1.5); if (stage && stage.goal.vh / SCREEN.q < FLEET_FROM) go.fleet(); render(); }
function askOn() { // one station after the other, then the answer flies back
  const a = S.ask, q = ASK.find((x) => x.id === a.id); if (a.phase === 'done' || clock < a.next) return;
  if (a.phase === 'out') a.phase = 'gates';
  if (a.phase === 'gates') { a.gate++; const g = q.gates[a.gate], end = a.gate === q.gates.length - 1; a.next = clock + (calm ? 0.02 : /skip|never/.test(g) ? 0.35 : 0.85);
    if (end) { const no = q.gates[0] === 'stop' || q.gates[1] === 'none', late = q.gates.includes('wait'); if (late) a.phase = 'done'; else { a.phase = 'back'; const legs = way(q.to || 'mine', q.from); legs.forEach((l, i) => send(l[0], l[1], no ? 'refusal' : 'answer', 1.5, { t0: clock + i * 1.5, size: 1.6 })); a.next = clock + (calm ? 0.02 : legs.length * 1.5); } } }
  else if (a.phase === 'back') a.phase = 'done';
  render(); if (a.phase === 'done') $('#panel [aria-live]')?.scrollIntoView({ block: 'nearest', behavior: calm ? 'auto' : 'smooth' });
}
function supply(kind) { S.supply = kind; S.ask = S.ship = null; flights.length = 0; const from = kind === 'core' ? 'yard' : 'depot', to = kind === 'core' ? ['mine', 'jordan', 'priya', 'sealed', 'depot'].filter((x) => x !== 'depot') : ['mine', 'jordan', 'priya']; for (const t of to) for (let i = 0; i < 4; i++) send(AT[from], t === 'mine' ? [MINE.x, 6, 0] : [FLEET[t].x, 5, FLEET[t].z], kind === 'core' ? 'supply' : 'coral', 2.1, { t0: clock + i * 0.42, size: 1.7 }); if (stage && stage.goal.vh / SCREEN.q < FLEET_FROM) go.fleet(); render(); }
const WAVE = 4.2, reached = (id) => { const [x, z] = centre(roomById.get(id)); return Math.hypot(x + 82, z + 34) / 138; };
const active = () => { // rooms that matter right now, null when all of them do
  if (S.room) return new Set([S.room]);
  if (S.view === 'areas') return S.area ? new Set(ROOMS.filter((r) => r.area === S.area).map((r) => r.id)) : null;
  if (S.view === 'chain' && S.chain) { const c = CHAIN.find((q) => q.id === S.chain); return new Set([c.steps[S.step].room]); }
  if (S.view === 'links') { if (S.links === 'start') return readers[S.reader]; if (S.links === 'learn') return S.learn === null ? null : new Set([LEARN[S.learn].room]); const f = focus(); return f ? new Set([f, ...out(f).map((e) => e.to), ...into(f).map((e) => e.from)]) : null; }
  return null;
};
const focus = () => (S.view === 'links' && S.links === 'refs' ? S.room || S.hover?.room || S.pin : null);

/* Lines and lights for the stage */
const shown = new Map(); let set = null, lines = [];
function tick(dt, now) {
  clock = now; for (let i = flights.length - 1; i >= 0; i--) if (clock > flights[i].t0 + flights[i].takes) flights.splice(i, 1);
  if (S.ask) askOn();
  if (S.playing && clock > due && !S.room) { const c = CHAIN.find((q) => q.id === S.chain); if (S.step < c.steps.length - 1) showStep(S.step + 1, S.step); else { S.playing = false; render(); } }
  if (S.update !== null) { S.update += dt / WAVE; if (S.update >= 1.12 || calm) { S.update = null; S.updated = true; render(); } }
  set = active(); const want = new Map(), f = focus();
  if (!S.fleet && S.view === 'links' && S.links === 'refs') for (const e of pairs) want.set(`${e.from}>${e.to}`, { from: mid(e.from, H), to: mid(e.to, H), goal: !f ? 0.62 : e.from === f || e.to === f ? 1 : 0, paint: !f ? 'link' : e.from === f ? 'link' : 'supply', size: f ? 2.6 : 1.3, gap: f ? 9 : 4, rise: 0.3 });
  if (!S.fleet && S.view === 'chain' && S.chain && !S.room) { const c = CHAIN.find((q) => q.id === S.chain); for (let i = 1; i <= S.step; i++) if (c.steps[i].room !== c.steps[i - 1].room) want.set(`${S.chain}${i}`, { from: spotOf(c.steps[i - 1]), to: spotOf(c.steps[i]), goal: i === S.step ? 1 : 0.35, paint: 'link', size: 2.4, rise: 0.25 }); }
  if (!S.fleet && S.view === 'areas' && S.room && !S.file) for (const e of [...out(S.room), ...into(S.room)]) want.set(`r${e.from}>${e.to}`, { from: mid(e.from, H), to: mid(e.to, H), goal: 0.9, paint: e.from === S.room ? 'link' : 'supply', size: 2, rise: 0.3 });
  if (S.fleet) for (const [a, b] of [['mine', 'jordan'], ['mine', 'relay'], ['relay', 'priya']]) want.set(a + b, { from: AT[a], to: AT[b], goal: 0.8, paint: 'stroke', size: 1.5, rise: 0.22 });
  if (hooks.open() && stage?.tierY('user') > LIFT * 0.9) for (const [i, [x, z]] of [[-85, -13], [-85, 13], [0, 31], [31, 0], [0, -31]].entries()) want.set(`up${i}`, { from: [x, H, z], to: [x, LIFT, z], goal: 0.7, paint: 'stroke', size: 1.4, rise: 0 });
  for (const [k, w] of want) shown.set(k, { ...w, show: shown.get(k)?.show ?? 0 });
  for (const [k, l] of shown) { const goal = want.has(k) ? l.goal : 0; l.show = calm ? goal : approach(l.show, goal, dt, 6); if (!goal && l.show < 0.02) shown.delete(k); }
  lines = [...shown.values()];
}
const hooks = {
  tick, lines: () => lines, arrived: () => settle(false),
  signals: (now) => flights.filter((f) => now >= f.t0).map((f) => ({ ...f, u: (now - f.t0) / f.takes })),
  room(id) {
    if (S.fleet) return [1, 0]; const wave = S.update === null || id === 'origin' ? 0 : Math.max(0, 1 - Math.abs(S.update - reached(id)) * 7);
    const hot = S.hover?.room === id && !S.room ? 0.35 : 0; if (!set) return [S.view === 'links' && S.links === 'refs' ? 0.62 : 1, hot, wave];
    if (!set.has(id)) return [S.room ? 0.72 : 0.38, hot]; return [1, S.view === 'chain' && !S.room ? 0.55 : S.view === 'links' ? 0.25 : 0];
  },
  tier: (t) => ({ y: S.view !== 'tiers' || S.fleet || S.room ? 0 : S.decks === 'apart' ? (t === 'core' ? 0 : LIFT) : S.decks === 'fresh' && t !== 'core' ? -3 : 0, pale: 0 }),
  ship: (id) => { if (!S.fleet) return 0; const busy = S.ask ? [ASK.find((a) => a.id === S.ask.id).from, ASK.find((a) => a.id === S.ask.id).to, 'relay'] : S.supply === 'core' ? ['yard', 'jordan', 'priya', 'sealed'] : S.supply === 'org' ? ['depot', 'jordan', 'priya'] : S.ship ? [S.ship] : null; return !busy || busy.includes(id) ? 0 : 0.6; },
  open: () => S.view === 'tiers' && S.decks === 'apart' && !S.fleet,
  halo: () => { const c = S.file && itemOf.get(S.file); return c && !S.fleet ? { x: c.x, z: c.z, r: 1.05, y: 0.12 } : null; },
  frame(w, h) { const f = small() ? { x: 0, y: 56, w, h: h * 0.54 - 56 } : { x: 8, y: 56, w: w - 32 - (S.file ? Math.min(500, w * 0.42) : 384), h: h - 64 }; SCREEN.q = Math.max(1, (h / f.w) / 0.95); return f; },
  drawn,
};

/* Labels lie over the picture; the panel offers the same ways, so they stay out of the tab order */
const box = $('#labels'), tags = [];
function buildLabels() {
  box.replaceChildren(); tags.length = 0;
  const tag = (kind, act, key, html, at, extra = {}) => { const el = document.createElement('button'); el.tabIndex = -1; el.className = kind; el.dataset.act = act; el.dataset.key = key; el.innerHTML = html; box.append(el); tags.push({ kind, key, el, at, on: false, w: 0, h: 0, ...extra }); };
  for (const [id, t] of Object.entries(SHIP)) { const f = id === 'mine' ? { ...MINE, r: 40 } : FLEET[id]; tag('ship', id === 'mine' ? 'home' : 'other', id, `${esc(L(t))}<small>${esc(L(t, 2))}</small>`, [f.x, 0, f.z + (id === 'mine' ? 41 : id === 'yard' ? 40 : id === 'relay' ? 14 : id === 'depot' ? 36 : id === 'stranger' ? 20 : 25)]); }
  tag('area', 'decks', 'together', esc(u('deckCore')), [-4, H, 41], { deck: 0 }); tag('area', 'decks', 'together', esc(u('deckUser')), [-62, LIFT, -30], { deck: 1 });
  for (const s of ['upstream', 'origin']) { const [x, z] = centre(roomById.get(s)); tag('area', 'room', s, s, [x, H, z]); }
  for (const a of AREAS) { if (a === 'engines') continue; const rs = ROOMS.filter((r) => r.area === a), P = { bridge: [0, -4.2], orders: [-1, 12.4], identity: [24, 0], infra: [0, -23.6], workflow: [0, 23.6], skills: [-50, 0], work: [-71, 0], dock: [39.5, -1], tech: [-27, 0] }[a]; if (rs.length) tag('area', 'area', a, esc(L(AREA[a])), [P[0], H, P[1]]); }
  for (const r of ROOMS) { const q = spot(r, 0, r.id === 'bridge' ? 0.4 : r.r1 ? size(r).d - 0.4 : size(r).d / 2); tag('room', 'room', r.id, esc(L(ROOM[r.id])), [q.x, H, q.z], { room: r.id }); }
  for (const c of items) if (c.name) tag(`file ${c.tier}`, c.more ? 'room' : 'file', c.more ? c.room : c.path, esc(S.lang === 'en' ? c.name.replace('Dateien', 'files') : c.name), [c.x, 0, c.z], { item: c, room: c.room });
  for (const t of tags) { t.w = t.el.offsetWidth; t.h = t.el.offsetHeight; }
}
function drawn({ project, k, at }) {
  const v = at.vh / SCREEN.q, fleet = v > FLEET_FROM; if (fleet !== S.fleet) { S.fleet = fleet; if (fleet) Object.assign(S, { room: null, file: null, area: null, playing: false }); render(true); }
  const W = innerWidth, F = hooks.frame(W, innerHeight), bottom = F.y + F.h + 6, right = F.x + F.w + 4, chain = S.view === 'chain' && S.chain ? CHAIN.find((c) => c.id === S.chain) : null, cur = chain?.steps[S.step], hot = S.hover?.item, taken = [$('#crumbs'), $('#zoom')].filter(Boolean).map((e) => { const q = e.getBoundingClientRect(); return [q.left, q.top, q.right, q.bottom]; }), list = [];
  const apart = hooks.open(), refs = S.view === 'links' && S.links === 'refs' && !S.room, story = set && (S.view === 'chain' || S.view === 'links') && !S.room;
  for (const t of tags) {
    let rank = 0; const is = t.kind;
    if (is === 'ship') rank = fleet ? 5 : 0;
    else if (fleet) rank = 0;
    else if (t.deck !== undefined) rank = apart ? 9 : 0;
    else if (is === 'area') rank = !story && !apart && !refs && k < 11.5 && !S.room ? 5 : 0;
    else if (is === 'room') rank = refs && !set ? (TOP5.includes(t.key) ? 7 : 0) : story ? (set.has(t.key) ? 9 : S.hover?.room === t.key ? 4 : 0) : S.room === t.key && k < 40 ? 8 : S.hover?.room === t.key && !hot && k < 34 ? 6 : k >= 11.5 && k < 44 ? 3 : 0;
    else { const c = t.item; rank = S.file === c.path ? 10 : hot === c ? 8 : cur?.file === c.path && !S.room ? 7 : k >= 25 && !(S.view === 'tiers' && S.decks === 'fresh' && c.tier !== 'core') && (!S.room || c.room === S.room) ? 2 + (c.tier === 'core' ? 0 : 0.5) : 0; }
    if (rank) list.push([rank + (t.on ? 0.3 : 0), t]); else if (t.on) { t.on = false; t.el.classList.remove('on'); }
  }
  list.sort((a, b) => b[0] - a[0]);
  for (const [rank, t] of list) {
    const y = t.item ? 0 + (S.view === 'tiers' && stage ? stage.tierY(t.item.tier) : 0) : t.at[1]; let [x, py] = project(t.at[0], y, t.at[2]); if (t.item) py += k * 0.62 * t.item.s + t.h / 2; else if (t.kind === 'ship' || t.deck !== undefined) py += t.h / 2; const inView = x > -20 && x < right + 20 && py > F.y - 20 && py < bottom + 20;
    if (inView && rank >= 7) { x = Math.max(F.x + t.w / 2 + 4, Math.min(right - t.w / 2, x)); py = Math.max(F.y + t.h / 2, Math.min(bottom - t.h / 2, py)); }
    const r = [x - t.w / 2 - 2, py - t.h / 2 - 2, x + t.w / 2 + 2, py + t.h / 2 + 2], ok = inView && r[0] > 0 && r[2] < Math.min(W - 2, right + 6) && r[1] > F.y - 4 && r[3] < bottom + 4 && !taken.some((q) => r[0] < q[2] && r[2] > q[0] && r[1] < q[3] && r[3] > q[1]);
    if (ok) { taken.push(r); t.el.style.transform = `translate(${Math.round(x - t.w / 2)}px,${Math.round(py - t.h / 2)}px)`; const isHot = (cur && !S.room && (t.kind === 'room' ? t.key === cur.room : t.item?.path === cur.file)) || (t.item && S.file === t.item.path); t.el.classList.toggle('hot', !!isHot); t.el.classList.toggle('stop', !!(isHot && cur?.stop && !S.room)); }
    if (ok !== t.on) { t.on = ok; t.el.classList.toggle('on', ok); }
  }
}
// After free zooming: whoever stands in a room, sees its panel
let timer = 0; const settle = (soon = true) => { clearTimeout(timer); timer = setTimeout(() => {
  if (!stage || S.fleet || S.view !== 'areas') return; const { x, z, vh } = stage.at, r = roomAt(x, z), v = vh / SCREEN.q;
  if (v < 34 && r && r.id !== S.room) { Object.assign(S, { room: r.id, file: null, area: r.area }); render(true); } else if (v > 64 && S.room) { S.room = S.file = null; render(true); }
}, soon ? 160 : 0); };

/* Panel */
const btn = (act, key, html, cls = '', on = null) => `<button data-act="${act}" data-key="${esc(key)}" class="${cls}"${on === null ? '' : ` aria-pressed="${on}"`}>${html}</button>`;
const seg = (act, list, now) => `<div class="seg">${list.map(([k, t]) => btn(act, k, esc(t), '', k === now)).join('')}</div>`;
const line = (act, key, title, sub, tier, on = null) => btn(act, key, `<span class="${tier ? `dot ${tier}` : ''}"></span><span>${title}</span>${sub ? `<small>${esc(sub)}</small>` : ''}`, 'item', on);
const tabs = () => seg('view', ['areas', 'tiers', 'chain', 'links'].map((v) => [v, u(v)]), S.view), source = () => `<p class="src">${esc(u('source', { c: /^[0-9a-f]{40}$/.test(host.REF) ? host.REF.slice(0, 9) : data.commit, d: data.date }))}${host.links.length ? `<br>${host.links.map(([href, text]) => `<a href="${esc(href)}">${esc(text)}</a>`).join(' ')}` : ''}</p>`;
const TIER = { core: 'CORE', org: 'ORG', user: 'USER', unknown: 'USER' }, code = (s) => `<span class="code">${esc(s)}</span>`;
// The file itself: explained key by key, or untouched
function content(f) {
  const md = f.path.endsWith('.md'), { list, body } = blocks(f.text, md), raw = S.raw || (!list.length && !md), words = { ...FIELD['*'], ...FIELD[f.family] };
  const row = (n, t, cls = '') => { const [a, b] = md && !list.some((q) => q.lines.some(([m]) => m === n)) ? [t, ''] : cut(t); let h = esc(a); for (const l of f.links.filter((q) => q.line === n)) { const w = esc(l.word); h = h.replace(w, `<button data-act="file" data-key="${esc(openAs(l.to))}">${w}</button>`); } return `<span${cls}>${h}${b ? `<i>${a ? ' ' : ''}${esc(b)}</i>` : ''}</span>`; };
  const all = () => `<pre>${f.text.split('\n').map((t, n) => row(n, t)).join('')}</pre>`;
  const read = () => `${list.length ? `<dl class="fields">${list.map((q) => { const [[n, first], ...rest] = q.lines, w = words[q.key]; return `<div><dt>${row(n, first).replace(`${q.key}:`, `<b>${q.key}:</b>`)}</dt>${w ? `<dd>${esc(L(w))}</dd>` : ''}${rest.length ? `<dd><pre>${rest.map(([m, t]) => row(m, t)).join('')}</pre></dd>` : ''}</div>`; }).join('')}</dl>` : ''}${body.some(([, t]) => t.trim()) ? `${list.length ? `<h2>${esc(u('bodyH'))}</h2>` : ''}<pre>${body.map(([n, t]) => row(n, t)).join('')}</pre>` : ''}`;
  return `<section><h2>${esc(u('contentH'))}</h2>${list.length ? seg('read', [['explained', u('explained')], ['original', u('original')]], raw ? 'original' : 'explained') : ''}${f.links.length ? `<p class="muted">${esc(u('underlined'))}</p>` : ''}${raw ? all() : read()}</section>`;
}
const P = {
  areas() {
    return `<section><h1>${esc(u('shipH'))}</h1><p>${esc(u('shipP'))}</p></section>${tabs()}<ul class="list">${AREAS.map((a) => { const rs = ROOMS.filter((r) => r.area === a), on = S.area === a; return `<li>${line('area', a, esc(L(AREA[a])), L(AREA[a], 2), `" style="background:${PALETTE[host.dark() ? 'night' : 'day'].model[`a-${a}`]}`, on)}${on && rs.length > 1 ? `<div class="chips" style="padding:7px 0 7px 22px">${rs.map((r) => btn('room', r.id, esc(L(ROOM[r.id])))).join('')}</div>` : ''}</li>`; }).join('')}</ul>`;
  },
  tiers() {
    const q = S.leave === null ? null : data.tiers[S.leave], kind = q && (q.path.startsWith('notes/') ? 'unknown' : q.tier);
    return `<section><h1>${esc(u('whose'))}</h1></section>${tabs()}<section>${seg('decks', [['together', u('together')], ['apart', u('apart')], ['fresh', u('fresh')]], S.decks)}<ul class="list">${['core', 'org', 'user'].map((t) => `<li class="row" style="align-items:flex-start;flex-wrap:nowrap"><span class="tag ${t}">${TIER[t]}</span><span>${esc(u(`${t}X`))}</span></li>`).join('')}</ul></section>
<section><h2>${esc(u('updateH'))}</h2><p>${esc(S.update !== null ? u('updateRun') : S.updated ? u('updateDone') : u('updateX'))}</p><button data-act="update" data-key="u" class="go"${S.update !== null ? ' disabled' : ''}>${esc(u('updateB'))}</button></section>
<section><h2>${esc(u('leaveH'))}</h2><p>${esc(u('leaveX'))}</p><div class="chips">${data.tiers.map((t, i) => `<button data-act="leave" data-key="${i}" aria-pressed="${S.leave === i}" class="code"${S.leave === i ? ' style="background:var(--mark)"' : ''}>${esc(t.path)}</button>`).join('')}</div>${q ? `<div class="card${kind === 'core' ? '' : ' stop'}"><span><span class="tag ${q.tier}">${TIER[q.tier]}</span></span><p>${esc(L(LEAVE[kind]))}</p></div>` : ''}</section>`;
  },
  chain() {
    if (!S.chain) return `<section><h1>${esc(u('orderH'))}</h1></section>${tabs()}<ul class="list">${CHAIN.map((c) => `<li>${line('chain', c.id, esc(L(c.say)), '', '')}</li>`).join('')}</ul>`;
    const c = CHAIN.find((q) => q.id === S.chain), st = c.steps[S.step], n = c.steps.length;
    return `<section><h1>${esc(L(c.say))}</h1></section>${tabs()}<div class="steps">${c.steps.map((q, i) => `<button data-act="step" data-key="${i}" aria-label="${esc(`${u('step')} ${i + 1}: ${L(q.t)}`)}" class="${i <= S.step ? 'past' : ''}${q.stop ? ' stop' : ''}"${i === S.step ? ' aria-current="step"' : ''}></button>`).join('')}</div>
<div class="card${st.stop ? ' stop' : ''}" aria-live="polite"><p class="muted">${esc(L(UI.who[st.who]))} · ${esc(L(ROOM[st.room]))}</p><h2 style="font-size:19px">${esc(L(st.t))}</h2><p>${esc(L(st.x))}</p>${st.file && (itemOf.get(st.file) || fileOf.has(st.file)) ? `<div class="chips">${btn('file', st.file, esc(st.file), 'code')}</div>` : ''}</div>
<div class="row"><button data-act="step" data-key="${S.step - 1}" class="plain"${S.step ? '' : ' disabled'}>${esc(u('prev'))}</button><button data-act="step" data-key="${S.step + 1}" class="go"${S.step < n - 1 ? '' : ' disabled'}>${esc(u('next'))}</button>${btn('play', 'p', esc(u(S.playing ? 'pause' : 'play')), 'plain')}<span class="muted" style="margin-left:auto">${S.step + 1} ${esc(u('of'))} ${n}</span></div>
<section><h2>${esc(u('orderH'))}</h2><ul class="list">${CHAIN.filter((q) => q !== c).map((q) => `<li>${line('chain', q.id, esc(L(q.say)), '', '')}</li>`).join('')}</ul></section>`;
  },
  links() {
    const f = focus(), top = TOP5.map((r) => [r, into(r).length]), nRooms = new Set(pairs.flatMap((e) => [e.from, e.to])).size; let body;
    if (S.links === 'refs') body = `<section><p>${esc(u('refsX', { n: pairs.length, m: nRooms }))}</p>${f ? `<div class="card"><h2>${esc(L(ROOM[f]))}</h2><p>${esc(u('refsOf', { room: L(ROOM[f]), a: out(f).length, b: into(f).length }))}</p></div>` : ''}</section><section><h2>${esc(u('refsMost'))}</h2><ul class="list">${top.map(([r, n]) => `<li>${line('pin', r, `${esc(L(ROOM[r]))} <span class="muted">${n}</span>`, L(ROOM[r], 2), '', S.pin === r)}</li>`).join('')}</ul></section>`;
    else if (S.links === 'start') body = `<section>${seg('reader', [['session', u('session')], ['subagent', u('helper')]], S.reader)}<p>${esc(S.reader === 'session' ? u('startX', { n: readers.session.size }) : u('helperX'))}</p><ul class="list">${[...readers[S.reader]].map((r) => `<li>${line('room', r, esc(L(ROOM[r])), data.start.filter((s) => s.reaches.includes(S.reader) && OPENS.find(([re]) => re.test(s.what))?.[1] === r && !/GEMINI|copilot|\.local|personal/.test(s.what)).map((s) => s.what.replace(/^python3 scripts\//, '').replace('listing:', `${S.lang === 'en' ? 'list' : 'Liste'}: `).replace('harness:memory-index', 'MEMORY.md')).join(', '), '')}</li>`).join('')}</ul></section>`;
    else { const q = S.learn === null ? null : LEARN[S.learn]; body = `<section><p>${esc(u('learnX'))}</p><ul class="list">${LEARN.map((l, i) => `<li>${line('learn', i, esc(L(l.say)), '', '', S.learn === i)}${S.learn === i ? `<div class="card" style="margin-top:4px"><h2 class="code">${esc(q.file || L(ROOM[q.room]))}</h2><p>${esc(L(q.why))}</p></div>` : ''}</li>`).join('')}</ul></section>`; }
    return `<section><h1>${esc(u('links'))}</h1></section>${tabs()}${seg('links', [['refs', u('refs')], ['start', u('start')], ['learn', u('learn')]], S.links)}${body}`;
  },
  room() {
    const r = roomById.get(S.room), f = family.get(r.id), here = items.filter((c) => c.room === r.id && c.name), own = here.filter((c) => c.tier !== 'core'), core = here.filter((c) => c.tier === 'core' && !c.more), more = here.find((c) => c.more), start = readers.session.has(r.id), a = out(r.id), b = into(r.id);
    const li = (c) => `<li>${line('file', c.path, code(c.name), noteOf(c.path) ? L(noteOf(c.path)) : '', c.tier)}</li>`, refs = (list, end) => [...new Set(list.map((e) => e[end]))].map((q) => btn('room', q, esc(L(ROOM[q])))).join('');
    const empty = f && !own.length && /^(identity|infra|workflow)\//.test(r.id);
    return `<section><h1>${esc(L(ROOM[r.id]))}</h1><p>${esc(L(ROOM[r.id], 2))}</p></section><dl class="facts"><dt>${esc(u('readWhen'))}</dt><dd>${esc(u(start ? 'atStart' : 'onDemand'))}</dd>${KIND[r.id] ? `<dt>${esc(u('kept'))}</dt><dd>${esc(L(KIND[r.id], 2))}</dd>` : ''}${f?.skill ? `<dt>${esc(u('bySkill'))}</dt><dd>${data.skills.includes(f.skill) ? `<span class="chips">${btn('file', `skills/${f.skill}/`, esc(f.skill), 'code')}</span>` : code(f.skill)}</dd>` : ''}</dl>${FOLDER[r.id] === null ? '' : `<div class="row">${ext(FOLDER[r.id] ?? r.id, u(/\/$/.test(FOLDER[r.id] ?? r.id) ? 'githubFolder' : 'github'))}${(f?.guide || []).slice(0, 1).map((g) => ext(g, u('guide'))).join('')}</div>`}
${here.length || empty ? `<section><h2>${esc(u('inside'))}</h2>${empty ? `<p class="muted">${esc(u('empty'))}</p>` : ''}<ul class="list">${own.map(li).join('')}${core.map(li).join('')}</ul>${more ? `<p><a href="${esc(hub(r.id))}" target="_blank" rel="noopener">+${more.more} ${esc(u('more'))}</a></p>` : ''}</section>` : ''}
${a.length ? `<section><h2>${esc(u('pointsTo'))}</h2><div class="chips">${refs(a, 'to')}</div></section>` : ''}${b.length ? `<section><h2>${esc(u('pointedBy'))}</h2><div class="chips">${refs(b, 'from')}</div></section>` : ''}`;
  },
  file() {
    const c = itemOf.get(S.file), f = fileOf.get(c?.file || S.file), tier = c?.tier || f?.tier || 'core', skill = S.file.match(/^skills\/([^/]+)\//)?.[1], order = data.orders.find((o) => S.file.endsWith(`/${o.name}.md`) && S.file.startsWith('protocols/'));
    const name = S.file.split('/').at(-1), part = PART[name.startsWith('_template') ? 'template' : name.startsWith('_schema') ? 'schema' : name === 'README.md' ? 'readme' : ''], says = FILE[f?.path || S.file] || noteOf(S.file) || part, kind = KIND[kindOf(S.file)], fam = family.get(roomOfFile(S.file));
    const beside = [['template', '_template.'], ['schema', '_schema.']].flatMap(([k, pre]) => { const p = fam?.core.find((q) => q.startsWith(fam.path + pre)); return p && p !== S.file && itemOf.has(p) ? [btn('file', p, esc(u(k)), 'plain')] : []; }), guide = (fam?.guide || []).filter((g) => g !== S.file).slice(0, 1).map((g) => ext(g, u('guide')));
    const facts = [], words = skill && data.words[skill], rooms = skill ? data.families.filter((q) => q.skill === skill && known(q.path)) : [];
    if (words?.length) facts.push([u('trigger'), words.map((w) => esc(w)).join(', ')]);
    if (rooms.length) facts.push([u('serves'), `<span class="chips">${rooms.map((q) => btn('room', q.path, esc(L(ROOM[q.path])))).join('')}</span>`]);
    if (order) for (const [k, v] of [['loads', order.load], ['strict', order.enforcement]]) if (v) facts.push([u(k), `${code(v)}${VALUE[v] ? `<br>${esc(L(VALUE[v]))}` : ''}`]);
    const related = [], to = [...new Set((f?.links || []).map((l) => l.to))], from = data.files.filter((q) => q.path !== f?.path && q.links.some((l) => l.to === f?.path)).map((q) => q.path), chips = (list) => `<span class="chips">${list.map((p) => btn('file', openAs(p), esc(short(p, list)), 'code')).join('')}</span>`;
    if (to.length) related.push([u('pointsTo'), chips(to)]); if (from.length) related.push([u('pointedBy'), chips(from)]);
    return `<section><h1 class="code path">${esc(S.file).replace(/\//g, '/<wbr>')}</h1>${says ? `<p>${esc(L(says))}</p>` : ''}<p><span class="tag ${tier}">${TIER[tier]}</span> ${esc(L(LEAVE[tier]))}</p><div class="row">${ext(repoPath(S.file), u('github'), 'go')}${beside.join('')}${guide.join('')}</div></section>
${kind && says !== kind ? `<section class="card"><h2>${esc(u('kindH'))}</h2><p>${esc(L(kind))}</p><p class="muted">${esc(L(kind, 2))}</p></section>` : ''}${facts.length ? `<dl class="facts">${facts.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${v}</dd>`).join('')}</dl>` : ''}${f ? content(f) : `<p class="muted">${esc(u(OWN[S.file] ? 'instanceFile' : 'noText'))}</p>`}${related.map(([k, v]) => `<section><h2>${esc(k)}</h2>${v}</section>`).join('')}`;
  },
  fleet() {
    const a = S.ask, q = a && ASK.find((x) => x.id === a.id), res = !a ? u('askIdle') : a.phase === 'out' ? u('askRun') : a.phase === 'back' ? u('answerRun') : a.phase === 'done' ? L(q.end) : '';
    const head = S.ship ? `<section><h1>${esc(L(SHIP[S.ship]))}</h1><p>${esc(L(SHIP[S.ship], 4))}</p></section>` : `<section><h1>${esc(u('fleetH'))}</h1><p>${esc(u('fleetP'))}</p></section>`;
    return `${head}<section><h2>${esc(u('askH'))}</h2><ul class="list">${ASK.map((x) => `<li>${line('ask', x.id, esc(L(x.say)), '', '', a?.id === x.id)}</li>`).join('')}</ul></section>
<section><h2>${esc(u('gatesH'))}</h2><ol class="gates">${GATES.map((g, i) => { const s = a && i <= a.gate ? q.gates[i] : ''; return `<li class="${s}"><i></i><span>${esc(L(g))}</span><span>${s ? esc(u(s)) : ''}</span></li>`; }).join('')}</ol>${res ? `<p aria-live="polite">${esc(res)}</p>` : ''}</section>
<section><h2>${esc(u('supply'))}</h2><div class="row">${btn('supply', 'core', esc(u('supplyCore')), 'plain')}${btn('supply', 'org', esc(u('supplyOrg')), 'plain')}</div>${S.supply ? `<p>${esc(u(S.supply === 'core' ? 'supplyCoreX' : 'supplyOrgX'))}</p>` : ''}</section>`;
  },
};
let last = '', lastCrumbs = '', lastAddress = null;
// The address names what is open, so a link can lead into a room or a file: #identity/mandants/ or #work/log.md
const address = () => (S.fleet && !S.room ? 'fleet' : S.file || S.room || (S.view === 'areas' ? '' : S.view));
function visit(a) {
  if (a === 'fleet') act.fleet(); else if (['tiers', 'chain', 'links'].includes(a)) setView(a);
  else if (itemOf.has(a) || fileOf.has(a)) openFile(openAs(a)); else if (known(a)) openRoom(a); else return false;
  return true;
}
const hash = () => { try { return decodeURIComponent(location.hash.slice(1)); } catch { return ''; } };
function render(top = false) {
  const kind = S.fleet && !S.room ? 'fleet' : S.file ? 'file' : S.room ? 'room' : S.view, html = P[kind]() + (stage ? '' : `<p class="muted">${esc(u('noGpu'))}</p>`) + source(), el = $('#panel');
  if (html !== last) { const f = document.activeElement, hold = el.contains(f) ? [f.dataset.act, f.dataset.key] : null, y = el.scrollTop; el.innerHTML = last = html; el.scrollTop = top ? 0 : y; if (hold) (el.querySelector(`[data-act="${hold[0]}"][data-key="${CSS.escape(hold[1] || '')}"]:not(:disabled)`) || (el.tabIndex = -1, el)).focus({ preventScroll: true }); }
  $('#panel').classList.toggle('wide', kind === 'file');
  const now = address(); if (started && now !== lastAddress) { lastAddress = now; try { history.replaceState(null, '', now ? `#${encodeURI(now)}` : location.pathname + location.search); } catch { /* too many in a row */ } if (host.langHref) chrome(); }
  const parts = [['fleet', '', u('fleet')]]; if (!S.fleet || S.room) { parts.push(['home', '', u('ship')]); if (S.area && L(AREA[S.area]) !== L(ROOM[S.room] || ['', ''])) parts.push(['area', S.area, L(AREA[S.area])]); if (S.room) parts.push(['room', S.room, L(ROOM[S.room]).replace(/^.*\/(?=[^/]+\/$)/, '')]); if (S.file) parts.push(['', '', S.file.split('/').filter(Boolean).at(-1)]); }
  if (small()) parts.splice(0, parts.length - 2);
  const c = (small() && parts.length > 1 ? '' : `<a href="${esc(host.home.href)}">${esc(host.home.name)}</a><i></i>`) + parts.map(([a, k, t], i) => (i === parts.length - 1 ? `<b>${esc(t)}</b>` : `${btn(a, k, esc(t))}<i></i>`)).join(''); if (c !== lastCrumbs) $('#crumbs').innerHTML = lastCrumbs = c;
  stage?.wake();
}
const chrome = () => {
  document.title = u('title'); $('#crumbs').setAttribute('aria-label', u('path')); $('#space')?.setAttribute('aria-label', u('model')); $('#space')?.setAttribute('role', 'img'); if ($('#hint')) $('#hint').textContent = u('hint');
  const dark = host.dark();
  const other = S.lang === 'de' ? 'en' : 'de', name = small() ? other.toUpperCase() : { en: 'English', de: 'Deutsch' }[other];
  $('#tools').innerHTML = `${host.langHref ? `<a href="${esc(host.langHref + location.hash)}" lang="${other}" hreflang="${other}">${name}</a>` : `<button data-act="lang" data-key="l" lang="${other}" title="L">${name}</button>`}<button data-act="theme" data-key="t" title="T">${esc(u(dark ? 'lightOn' : 'lightOff'))}</button>`;
  if ($('#zoom')) $('#zoom').innerHTML = `<button data-act="nearer" data-key="n" aria-label="${esc(u('zoomIn'))}" title="${esc(u('zoomIn'))}">+</button><button data-act="further" data-key="f" aria-label="${esc(u('zoomOut'))}" title="${esc(u('zoomOut'))}">−</button>`;
};
const relight = () => { stage?.setTheme(host.dark() ? 'night' : 'day'); chrome(); render(); };
const zoomStep = (f) => { if (!stage) return; const g = stage.goal; stage.fly({ ...g, vh: g.vh * f }); settle(); };
const act = {
  fleet: () => { S.ship = null; go.fleet(); render(true); }, home: () => { Object.assign(S, { room: null, file: null, area: null, ship: null }); go.ship(); render(true); },
  view: setView, area: (a) => { const rs = ROOMS.filter((r) => r.area === a); if (rs.length === 1) return openRoom(rs[0].id); if (S.area === a && !S.room) { S.area = null; go.ship(); } else { Object.assign(S, { area: a, room: null, file: null }); go.area(a); } render(); },
  room: (r) => openRoom(r), file: openFile, other: (id) => { S.ship = id; go.other(id); render(true); },
  decks: (d) => { S.decks = d; go.ship(); render(); }, update: () => { S.update = 0; S.updated = false; if (S.decks === 'fresh') S.decks = 'together'; go.ship(); render(); }, leave: (i) => { S.leave = +i; render(); },
  chain: (id) => { S.chain = id; S.step = 0; S.playing = !calm; $('#panel').scrollTop = 0; showStep(0); }, step: (i) => { S.playing = false; showStep(+i, S.step); }, play: () => { const c = CHAIN.find((q) => q.id === S.chain); S.playing = !S.playing; if (S.playing) { if (S.step === c.steps.length - 1) showStep(0); else due = clock + 0.4; } render(); },
  links: (k) => { S.links = k; S.learn = null; S.pin = null; go.ship(); render(); }, reader: (k) => { S.reader = k; render(); }, learn: (i) => { S.learn = S.learn === +i ? null : +i; render(); }, pin: (r) => { S.pin = S.pin === r ? null : r; render(); },
  ask, supply, lang: () => { if (host.langHref) return location.assign(host.langHref + location.hash); S.lang = S.lang === 'de' ? 'en' : 'de'; host.setLang(S.lang); chrome(); buildLabels(); render(); }, theme: () => { host.setDark(!host.dark()); relight(); }, read: (k) => { S.raw = k === 'original'; render(); },
  nearer: () => zoomStep(0.6), further: () => zoomStep(1 / 0.6),
};
document.addEventListener('click', (e) => { const b = e.target.closest('[data-act]'); if (b && act[b.dataset.act]) { act[b.dataset.act](b.dataset.key); $('#hint')?.classList.add('gone'); } });
document.addEventListener('keydown', (e) => { if (e.metaKey || e.ctrlKey || e.altKey) return; const k = e.key; if (k === 't' || k === 'T') act.theme(); else if (k === 'l' || k === 'L') act.lang(); else if (k === 'Escape') up(); else if (k === '+' || k === '=') act.nearer(); else if (k === '-') act.further(); else if (S.chain && !S.room && !S.fleet && (k === 'ArrowRight' || k === 'ArrowLeft')) act.step(S.step + (k === 'ArrowRight' ? 1 : -1)); else if (e.target === $('#space') && k.startsWith('Arrow')) stage?.pan({ ArrowLeft: 60, ArrowRight: -60 }[k] || 0, { ArrowUp: 60, ArrowDown: -60 }[k] || 0), settle(); else return; e.preventDefault(); });

/* Pointer: wheel and pinch zoom around the pointer, dragging moves, a click enters */
const cv = $('#space'), fingers = new Map(); let held = null, gap = 0;
box.addEventListener('wheel', (e) => { e.preventDefault(); wheel(e); }, { passive: false }); cv.addEventListener('wheel', (e) => { e.preventDefault(); wheel(e); }, { passive: false });
function wheel(e) { if (!stage) return; const d = e.deltaY * (e.deltaMode ? 24 : 1); stage.zoomAt(e.clientX, e.clientY, Math.exp(Math.max(-90, Math.min(90, d)) * (e.ctrlKey ? 0.011 : 0.0024))); S.playing = false; $('#hint')?.classList.add('gone'); settle(); }
cv.addEventListener('pointerdown', (e) => { cv.setPointerCapture(e.pointerId); fingers.set(e.pointerId, [e.clientX, e.clientY]); held = { x: e.clientX, y: e.clientY, far: fingers.size > 1, vx: 0, vy: 0, t: e.timeStamp }; gap = 0; });
cv.addEventListener('pointermove', (e) => {
  if (!stage) return; const was = fingers.get(e.pointerId);
  if (!was) { if (e.pointerType === 'mouse') { const p = stage.pick(e.clientX, e.clientY); if (p?.room !== S.hover?.room || p?.item !== S.hover?.item || p?.ship !== S.hover?.ship) { S.hover = p; cv.classList.toggle('over', !!p); if (S.view === 'links' && !S.fleet) render(); stage.wake(); } } return; }
  const dx = e.clientX - was[0], dy = e.clientY - was[1]; fingers.set(e.pointerId, [e.clientX, e.clientY]);
  if (fingers.size === 2) { const [a, b] = [...fingers.values()], g = Math.hypot(a[0] - b[0], a[1] - b[1]); if (gap) stage.zoomAt((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, gap / g); gap = g; held.far = true; stage.pan(dx / 2, dy / 2); S.playing = false; return; }
  if (!held.far && Math.hypot(e.clientX - held.x, e.clientY - held.y) > 6) { held.far = true; cv.classList.add('held'); S.playing = false; }
  if (held.far) { const dt = Math.max(1, e.timeStamp - held.t) / 1000; held.vx = held.vx * 0.6 + (dx / dt) * 0.4; held.vy = held.vy * 0.6 + (dy / dt) * 0.4; held.t = e.timeStamp; stage.pan(dx, dy); }
});
const lift = (e) => {
  if (!fingers.delete(e.pointerId) || !held) return; gap = 0; cv.classList.remove('held'); if (fingers.size) return; const h = held; held = null; $('#hint')?.classList.add('gone');
  if (h.far) { if (e.timeStamp - h.t < 60 && Math.hypot(h.vx, h.vy) > 200) stage?.fling(h.vx, h.vy); settle(); return; }
  if (e.type === 'pointercancel' || !stage) return; const p = stage.pick(e.clientX, e.clientY); if (!p) return;
  if (p.ship) return p.ship === 'mine' ? act.home() : act.other(p.ship);
  const near = innerHeight / stage.at.vh; if (S.view === 'links' && S.links === 'refs' && !S.room && near < 25) return act.pin(p.room);
  if (p.item && !p.item.more && near > 22) return openFile(p.item.path); if (S.view === 'areas' && !S.room && !S.area && near < 11.5) { const a = roomById.get(p.room).area; return act.area(a); } openRoom(p.room);
};
cv.addEventListener('pointerup', lift); cv.addEventListener('pointercancel', lift); cv.addEventListener('pointerleave', () => { if (S.hover) { S.hover = null; stage?.wake(); } });

chrome(); buildLabels();
try { stage = startStage({ canvas: cv, cargo: items, calm, hooks, view: { x: -24, z: 0, vh: 520 } }); stage.setTheme(host.dark() ? 'night' : 'day'); go.fleet(true); S.fleet = true; } catch (e) { console.warn(e.message); cv.remove(); $('#zoom').remove(); $('#hint').remove(); }
document.fonts.ready.then(buildLabels); host.followSystem?.(relight); render(true);
addEventListener('hashchange', () => { if (hash() !== lastAddress) visit(hash()) || act.home(); });
// Opens with the way from the fleet into the ship, or straight to what the address names
const first = hash(); setTimeout(() => { started = true; if (first && visit(first)) return; if (stage && S.fleet && !S.ask && !S.ship) act.home(); }, calm || first ? 0 : 900);
