// The ship page (docs/ship.html): plan, words, explanations and links hold together. Run: node --test scripts/tests/ship_page.test.mjs
// Missing words never fail here, the page just stays silent about them: scripts/build-ship-data.py --write names them.
import { test } from 'node:test'; import assert from 'node:assert/strict'; import { existsSync, readFileSync } from 'node:fs';
const REPO = new URL('../../', import.meta.url), at = (p) => new URL(p, REPO), ship = (n) => import(at(`docs/assets/ship/${n}.js`)), read = (p) => readFileSync(at(p), 'utf8');
const [data, plan, X, { NOTE }, E, { FLEET }, { OWN, FOLDER }, { blocks, cut }, { pageCss }] = await Promise.all(['data', 'plan', 'texts', 'notes', 'explain', 'fleet', 'links', 'read', 'palette'].map(ship)).then(([d, ...rest]) => [d.default, ...rest]);
const { ROOMS, AREAS, roomById, contains, size, spot, hull, engine, cargo } = plan, items = cargo(data), paths = new Set(items.map((c) => c.path));
const samples = (r) => { const { w, d } = size(r), out = []; for (let i = 0; i <= 12; i++) for (let j = 0; j <= 12; j++) { const q = spot(r, (i / 12 - 0.5) * w * 0.98, (j / 12) * d); out.push([q.x, q.z]); } return out; };
const words = (o, where = '') => (typeof o === 'string' ? [[where, o]] : o && typeof o === 'object' ? Object.entries(o).flatMap(([k, v]) => words(v, `${where}/${k}`)) : []);

test('rooms do not overlap', () => { for (const r of ROOMS) for (const [x, z] of samples(r)) for (const o of ROOMS) if (o !== r) assert.ok(!contains(o, x, z, -0.05), `${r.id} in ${o.id} at ${x.toFixed(1)},${z.toFixed(1)}`); });
test('rooms lie inside the hull', () => { for (const r of ROOMS) { const f = r.id === 'upstream' ? engine(-1) : r.id === 'origin' ? engine(1) : hull; for (const [x, z] of samples(r)) assert.ok(f(x, z) < 0.35, `${r.id} sticks out at ${x.toFixed(1)},${z.toFixed(1)}`); } });
test('every part stands in its room and on no other part', () => {
  assert.ok(items.length > 150); for (const c of items) assert.ok(contains(roomById.get(c.room), c.x, c.z), `${c.path} outside ${c.room}`);
  for (const [i, a] of items.entries()) for (const b of items.slice(i + 1)) assert.ok(Math.hypot(a.x - b.x, a.z - b.z) > 0.55, `${a.path} on ${b.path}`);
});
test('every reference inside an example file leads to a file the page shows', () => { const known = new Set(data.files.map((f) => f.path)); for (const f of data.files) for (const l of f.links) assert.ok(known.has(l.to) && f.text.split('\n')[l.line].includes(l.word), `${f.path}:${l.line}`); });

test('every room, area and ship has words in both languages', () => { for (const r of ROOMS) assert.equal(X.ROOM[r.id]?.length, 4, r.id); for (const a of AREAS) assert.equal(X.AREA[a]?.length, 4, a); for (const s of [...Object.keys(FLEET), 'mine']) assert.equal(X.SHIP[s]?.length, 6, s); });
test('German and English come in pairs', () => {
  const pair = (o, n, where) => { for (const [k, v] of Object.entries(o)) if (Array.isArray(v)) assert.ok(v.length === n && v.every(Boolean), `${where} ${k}`); };
  pair(X.UI, 2, 'UI'); pair(NOTE, 2, 'NOTE'); pair(E.KIND, 4, 'KIND'); pair(E.PART, 2, 'PART'); pair(E.VALUE, 2, 'VALUE'); pair(E.FILE, 2, 'FILE'); for (const [f, o] of Object.entries(E.FIELD)) pair(o, 2, `FIELD ${f}`);
});
test('no dash is used as punctuation', () => { for (const [where, s] of words({ ...X, NOTE, ...E })) assert.ok(!/[—–]|\s-{1,2}\s/.test(s), `${where}: ${s}`); });
test('every step of a story leads to a room and to a file on board', () => { for (const c of X.CHAIN) for (const s of c.steps) { assert.ok(roomById.has(s.room), s.room); if (s.file) assert.ok(paths.has(s.file), s.file); } for (const l of X.LEARN) { assert.ok(roomById.has(l.room)); if (l.file) assert.ok(paths.has(l.file), l.file); } });
test('every question names ships that exist and passes five gates', () => { for (const a of X.ASK) { assert.ok(a.from === 'mine' || FLEET[a.from]); assert.equal(a.gates.length, X.GATES.length); } });

test('nearly every key of the files shown is explained', () => {
  let all = 0, said = 0; for (const f of data.files) for (const b of blocks(f.text, f.path.endsWith('.md')).list) { all++; if (E.FIELD[f.family]?.[b.key] || E.FIELD['*'][b.key]) said++; }
  assert.ok(all > 500 && said / all > 0.9, `${said} of ${all}`);
});
test('the explained view leaves out comments and blank lines, nothing else', () => {
  for (const f of data.files) {
    const md = f.path.endsWith('.md'), { list, body } = blocks(f.text, md), shown = new Set([...list.flatMap((b) => b.lines), ...body].map(([n]) => n));
    for (const [n, t] of f.text.split('\n').entries()) if (!shown.has(n)) assert.match(t, /^\s*(#.*)?$|^---$/, `${f.path}:${n + 1} ${t}`);
  }
});
test('a # is a comment only where YAML says so', () => {
  assert.deepEqual(cut('a: b  # note'), ['a: b', '# note']); assert.deepEqual(cut('a: "x # y"'), ['a: "x # y"', '']); assert.deepEqual(cut("a: it's # note"), ["a: it's", '# note']); assert.deepEqual(cut('url: x#y'), ['url: x#y', '']);
  const { list } = blocks('a: |\n  # heading\n\n  text\n# gone\nb: 1\n'); assert.deepEqual(list, [{ key: 'a', lines: [[0, 'a: |'], [1, '  # heading'], [3, '  text']] }, { key: 'b', lines: [[5, 'b: 1']] }]);
});
test('front matter is cut off from the text of a Markdown file', () => { const { list, body } = blocks('---\nname: x\n---\n# Title', true); assert.deepEqual([list.map((b) => b.key), body], [['name'], [[3, '# Title']]]); assert.deepEqual(blocks('# Title\nname: x', true).list, []); });

test('links that no file list gives lead to something in this repo', () => { for (const p of [...Object.values(OWN), ...Object.values(FOLDER), ...ROOMS.filter((r) => !(r.id in FOLDER)).map((r) => r.id)]) if (p) assert.ok(existsSync(at(p)), p); });
test('the page wears the colours of palette.js', () => assert.ok(read('docs/assets/ship/ship.css').includes(pageCss())));
test('without script the page says the same as with it', () => { const html = read('docs/ship.html').replaceAll('&amp;', '&'); for (const s of [...X.UI.shipH, ...X.UI.shipP, ...AREAS.flatMap((a) => [`${X.AREA[a][0]}: ${X.AREA[a][2]}`, `${X.AREA[a][1]}: ${X.AREA[a][3]}`])]) assert.ok(html.includes(`>${s}<`), s); });
