// SPDX-License-Identifier: MIT
// Frontend tests of the cockpit (scripts/web/), no npm dependencies.
//
//   node scripts/tests/bridge_cockpit_frontend.test.mjs
//
// CONTRACT (work/tasks/tab-leitstand-verbessern/web-dashboard-contract.md, section 9.2):
// - text.js: de and en have the same keys, no empty value, no em or en dash, no emoji
// - logic.js: parseDate, nextMonday, duration, parseShortcut, markToken (plus the
//   shortcut plan the command box runs)
// - the vendored Preact+htm bundle is byte for byte the pinned file
// - index.html has no inline script body and no style attribute
// - no http:// or https:// URL in a served file except the vendor bundle
// - no innerHTML in authored JS
// - tokens.css and style.css hold no colour: the server renders colors.css from DESIGN.md
//
// Those are invariants of the source and stay patterns on it. What a view shows is better asserted by
// rendering it: bridge_cockpit_render.test.mjs does that for the return card, the tab controls, the
// session card and the header, against the states of mock.js.
//
// The page's .js files are ES modules without a package.json "type"; to run on every
// supported Node version they are copied to a temp directory as .mjs and imported there.
import { createHash } from 'node:crypto'
import { execFileSync } from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import test from 'node:test'
import assert from 'node:assert/strict'

const here = path.dirname(fileURLToPath(import.meta.url))
const ROOT = path.resolve(here, '..', '..')
const WEB = path.join(ROOT, 'scripts', 'web')
const VENDOR = path.join(WEB, 'vendor', 'htm-preact-3.1.1.module.js')
const VENDOR_SHA256 = '72284e8e9079c87817145df1110f74e8a2aa040b2fc384922e18dfcb46fc1fd7'
const VENDOR_BYTES = 13194
// the components: components.js holds the root and the page router, views/ the rest, one file per area
const VIEW_FILES = fs.existsSync(path.join(WEB, 'views'))
  ? fs.readdirSync(path.join(WEB, 'views')).filter(f => f.endsWith('.js')).sort().map(f => `views/${f}`) : []
const COMPONENT_FILES = ['components.js', ...VIEW_FILES]
const AUTHORED_JS = ['app.js', 'api.js', 'components.js', 'inner.js', 'logic.js', 'areas.js', 'files.js', 'flow.js', 'point.js', 'motion.js', 'text.js', 'text-areas.js', 'text-card.js', 'text-files.js', 'text-flow.js', 'text-chat.js', 'taskboard.js', 'buckets.js', 'text-taskboard.js', 'checkoff.js', 'text-checkoff.js', 'theme.js', 'mock.js', ...VIEW_FILES]
// the page's styles: style.css and the parts index.html loads right after it, in this order
const STYLE_FILES = ['style.css', 'areas.css', 'files.css', 'flow.css', 'taskboard.css', 'checkoff.css', 'a2a.css', 'bridges.css', 'data-rooms.css', 'term.css']
const SERVED_EXT = new Set(['.html', '.js', '.css', '.svg', '.woff2'])

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'bridge-cockpit-frontend-'))
for (const name of ['logic', 'areas', 'files', 'flow', 'point', 'text', 'text-areas', 'text-card', 'text-files', 'text-flow', 'text-chat', 'text-a2a', 'text-bridges', 'text-data-rooms', 'taskboard', 'buckets', 'text-taskboard', 'checkoff', 'text-checkoff', 'api', 'motion']) {   // relative imports point at the copies (logic.js reads text.js)
  const src = fs.readFileSync(path.join(WEB, `${name}.js`), 'utf8').replace(/(from\s+'\.\/[^']+)\.js'/g, "$1.mjs'")
  fs.writeFileSync(path.join(tmp, `${name}.mjs`), src)
}
const logic = await import(pathToFileURL(path.join(tmp, 'logic.mjs')).href)
const text = await import(pathToFileURL(path.join(tmp, 'text.mjs')).href)
const api = await import(pathToFileURL(path.join(tmp, 'api.mjs')).href)
const motion = await import(pathToFileURL(path.join(tmp, 'motion.mjs')).href)
process.on('exit', () => fs.rmSync(tmp, { recursive: true, force: true }))

const read = rel => fs.readFileSync(path.join(WEB, rel), 'utf8')
/** The source of every component file as one text, for the tests that look for a pattern wherever it stands */
const readComponents = () => COMPONENT_FILES.map(read).join('\n')

function servedFiles(dir = WEB, rel = '') {
  const out = []
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const r = rel ? `${rel}/${entry.name}` : entry.name
    if (entry.isDirectory()) out.push(...servedFiles(path.join(dir, entry.name), r))
    else if (SERVED_EXT.has(path.extname(entry.name))) out.push(r)
  }
  return out
}

/** All texts of a table as [path, text]; functions get one sample value per parameter */
function leaves(value, at = '') {
  if (typeof value === 'string') return [[at, value]]
  if (typeof value === 'function') return [[`${at}()`, value(...new Array(Math.max(1, value.length)).fill(2))]]
  if (Array.isArray(value)) return value.flatMap((v, i) => leaves(v, `${at}[${i}]`))
  return Object.entries(value).flatMap(([k, v]) => leaves(v, at ? `${at}.${k}` : k))
}

function shape(value) {
  if (typeof value === 'string' || typeof value === 'function') return typeof value
  if (Array.isArray(value)) return value.map(shape)
  return Object.fromEntries(Object.keys(value).sort().map(k => [k, shape(value[k])]))
}

// a fixed local "now": Friday, 9 October 2026, noon
const NOW = new Date(2026, 9, 9, 12, 0, 0).getTime()

// ---------------------------------------------------------------- text.js

test('text tables: de and en have the same keys and nothing is empty', () => {
  const { de, en } = text.TABLES
  assert.deepEqual(shape(de), shape(en))
  for (const [where, value] of [...leaves(de), ...leaves(en)]) {
    assert.equal(typeof value, 'string', where)
    assert.ok(value.trim().length > 0, `empty: ${where}`)
  }
})

test('text tables: no em or en dash, no dash as punctuation, no emoji, no umlaut in English', () => {
  for (const [where, value] of [...leaves(text.TABLES.de), ...leaves(text.TABLES.en)]) {
    assert.doesNotMatch(value, /[\u2014\u2013]| - |--/, where)
    assert.doesNotMatch(value, /\p{Extended_Pictographic}/u, where)
  }
  for (const [where, value] of leaves(text.TABLES.en)) assert.doesNotMatch(value, /[äöüÄÖÜß]/, where)
})

test('text tables: every row action id of the server has a label', () => {
  for (const id of ['restart', 'to_tab', 'approved', 'drop', 'follow_up', 'done', 'advise', 'do', 'ask']) {
    for (const t of Object.values(text.TABLES)) assert.ok(t.action[id], id)
  }
  // one verb for handing work to an agent, the same on every button (14.10.), naming the AI, not a model (17.10.)
  assert.equal(text.TABLES.en.action.do, 'Let AI do it')
  assert.equal(text.TABLES.de.action.do, 'AI machen lassen')
  assert.equal(text.TABLES.en.action.follow_up, 'Follow up')
  assert.equal(text.TABLES.de.action.to_tab, 'Zum Tab')
})

// One word per thing (17.10.): closing is "Close"/"Abhaken" everywhere, a section has one name wherever it
// stands, and the core, the return channel, the scan and the workers speak plain words. The old words are gone.
test('text tables: one word per thing, the retired words appear nowhere', () => {
  const { de, en } = text.TABLES
  assert.equal(de.action.done, 'Abhaken'); assert.equal(en.action.done, 'Close')
  // Close is the one verb; its menu holds the two outcomes, and Discard is only there
  assert.equal(de.settle, 'Abhaken'); assert.equal(en.settle, 'Close')
  assert.equal(de.settleDone, 'Erledigt'); assert.equal(en.settleDone, 'Done')
  assert.equal(de.settleNot, 'Verwerfen'); assert.equal(en.settleNot, 'Discard')
  assert.deepEqual(de.section, { now: 'Wartet auf dich', give: 'Kann die AI übernehmen', work: 'Aufgaben und Streams', track: 'Aus Boards und Trackern', later: 'Später' })
  assert.deepEqual(en.section, { now: 'Waiting for you', give: 'AI can take over', work: 'Tasks and streams', track: 'From boards and trackers', later: 'Later' })
  // the same sections on the start board (home.sit) and in the assessment Claude reads (logic.situation)
  for (const id of ['now', 'give', 'work', 'later']) {
    assert.equal(de.logic.situation[id], de.section[id], id); assert.equal(en.logic.situation[id], en.section[id], id)
  }
  for (const id of ['now', 'give', 'later']) { assert.equal(de.home.sit[id], de.section[id], id); assert.equal(en.home.sit[id], en.section[id], id) }
  assert.equal(de.home.returnsTitle, 'Bei der AI'); assert.equal(en.home.returnsTitle, 'With AI')
  assert.equal(de.settings.coreTitle, 'Beim Klick auf Bridge'); assert.equal(en.settings.coreTitle, 'On a click on Bridge')
  assert.equal(de.home.coreScan, 'Neu laden'); assert.equal(en.home.coreScan, 'Reload')
  assert.equal(de.home.briefTitle, 'Einschätzung'); assert.equal(en.home.briefTitle, 'Assessment')
  assert.equal(de.home.startTitle, 'Schnellzugriff'); assert.equal(en.home.startTitle, 'Quick access')
  assert.equal(de.workersTab, 'Hintergrundjobs'); assert.equal(en.workersTab, 'Background jobs')
  assert.equal(de.reviewTab, 'Aufgaben prüfen'); assert.equal(en.reviewTab, 'Check tasks')
  const flat = t => leaves(t).map(([, v]) => v).join('\n')
  for (const old of ['Erledigen lassen', 'Rückkanal', 'Kern-Klick', 'den Kern', 'Lagebild', 'Startpunkte', 'Arbeitsvorrat',
    'Kann ich abgeben', 'Wartet auf deine Freigabe', 'zum Tab', 'Worker']) assert.ok(!flat(de).includes(old), old)
  for (const old of ['Get it done', 'get it done', 'Return channel', 'Core click', 'the core', 'Picture of the day',
    'Starting points', 'To hand off', 'to hand off', 'Waits for your yes', 'To the tab', 'Workers', 'worker']) assert.ok(!flat(en).includes(old), old)
})

test('text tables: an error text for every error code of the API', () => {
  const codes = ['unauthorized', 'forbidden_origin', 'bad_host', 'bad_fetch_site', 'not_found', 'method_not_allowed',
    'unsupported_media_type', 'payload_too_large', 'unknown_verb', 'invalid_argument', 'invalid_json', 'stale_row',
    'stale_tab', 'not_applicable', 'relay_offline', 'cmux_unavailable', 'cli_unavailable', 'internal']
  for (const t of Object.values(text.TABLES)) for (const c of codes) assert.ok(t.errors[c], c)
})

test('text tables: the two refusals of a merge (round 4) worded in both languages, no dash', () => {
  for (const [lang, t] of Object.entries(text.TABLES)) {
    for (const code of ['merge_not_task', 'merge_changed']) {
      assert.ok(t.errors[code], `${lang} ${code}`)
      assert.doesNotMatch(t.errors[code], /[\u2013\u2014]|--/, `${lang} ${code}`)
      assert.equal(logic.errorText({ code, message: 'x' }, t), t.errors[code], `${lang} ${code}`)
    }
  }
  assert.match(text.TABLES.en.errors.merge_not_task, /no streams and no inbox items/)
  assert.match(text.TABLES.de.errors.merge_changed, /von Hand geändert/)
})

test('setControl: the control workspace name from the config fills every text, nothing hard-coded', () => {
  const all = () => [...leaves(text.T())].map(([, v]) => v).join('\n')
  for (const lang of ['de', 'en']) {
    text.setLanguage(lang)
    text.setControl(null)
    assert.doesNotMatch(all(), /\{ws\}|Leitstand/)
    text.setControl('Bridge')
    assert.match(text.T().askPlaceholder, /Bridge/)
    assert.match(text.T().relayReason.no_control, /Bridge/)
    assert.doesNotMatch(all(), /\{ws\}|Leitstand/)
  }
  text.setControl(null)
  text.setLanguage('en')
})

test('setLanguage: de... means German, everything else English', () => {
  text.setLanguage('de')
  assert.equal(text.T().action.do, text.TABLES.de.action.do)
  assert.equal(text.language(), 'de')
  text.setLanguage('fr')
  assert.equal(text.T().action.do, text.TABLES.en.action.do)
  text.setLanguage('DE-at')
  assert.equal(text.T().action.do, text.TABLES.de.action.do)
  text.setLanguage(undefined)
  assert.equal(text.T().action.do, text.TABLES.en.action.do)
})

// ---------------------------------------------------------------- logic.js

test('parseDate: ISO, day.month., day.month.year, invalid dates, rollover without a year', () => {
  assert.equal(logic.parseDate('2026-10-14', NOW), '2026-10-14')
  assert.equal(logic.parseDate(' 2026-10-14 ', NOW), '2026-10-14')
  assert.equal(logic.parseDate('2026-02-30', NOW), null)
  assert.equal(logic.parseDate('14.10.', NOW), '2026-10-14')
  assert.equal(logic.parseDate('14.10', NOW), '2026-10-14')
  assert.equal(logic.parseDate('14.10.2026', NOW), '2026-10-14')
  assert.equal(logic.parseDate('1.3.2027', NOW), '2027-03-01')
  assert.equal(logic.parseDate('31.02.', NOW), null)
  assert.equal(logic.parseDate('99.99.', NOW), null)
  // a date without a year that already passed this year means next year
  assert.equal(logic.parseDate('01.03.', NOW), '2027-03-01')
  // today itself is not in the past
  assert.equal(logic.parseDate('09.10.', NOW), '2026-10-09')
  // with an explicit year, the past stays the past
  assert.equal(logic.parseDate('01.03.2026', NOW), '2026-03-01')
  assert.equal(logic.parseDate('tomorrow', NOW), null)
  assert.equal(logic.parseDate('', NOW), null)
})

test('nextMonday: always the coming Monday, a week later on a Monday', () => {
  const day = (y, m, d) => new Date(y, m - 1, d, 12).getTime()
  assert.equal(logic.isoDate(logic.nextMonday(day(2026, 10, 9))), '2026-10-12')    // Friday
  assert.equal(logic.isoDate(logic.nextMonday(day(2026, 10, 11))), '2026-10-12')   // Sunday
  assert.equal(logic.isoDate(logic.nextMonday(day(2026, 10, 12))), '2026-10-19')   // Monday
  assert.equal(logic.isoDate(logic.nextMonday(day(2026, 10, 13))), '2026-10-19')   // Tuesday
})

test('isoDate and clockTime are local', () => {
  assert.equal(logic.isoDate(NOW), '2026-10-09')
  assert.equal(logic.clockTime(NOW), '12:00')
})

test('duration: minutes below an hour, h:mm from an hour on, never negative', () => {
  assert.equal(logic.duration(0), '0 min')
  assert.equal(logic.duration(59 * 60000 + 59000), '59 min')
  assert.equal(logic.duration(60 * 60000), '1:00 h')
  assert.equal(logic.duration(65 * 60000), '1:05 h')
  assert.equal(logic.duration(25 * 3600000 + 7 * 60000), '25:07 h')
  assert.equal(logic.duration(-5000), '0 min')
})

test('parseShortcut: the mod codes, nothing else', () => {
  assert.deepEqual(logic.parseShortcut('1a 3b'), [{ n: 1, letter: 'a' }, { n: 3, letter: 'b' }])
  assert.deepEqual(logic.parseShortcut('  12V  '), [{ n: 12, letter: 'v' }])
  assert.deepEqual(logic.parseShortcut('2c   4w'), [{ n: 2, letter: 'c' }, { n: 4, letter: 'w' }])
  for (const bad of ['', '1', 'a1', '1x', '1a,2b', '1a 2', 'hello', '1aa', '-1a']) {
    assert.equal(logic.parseShortcut(bad), null, bad)
  }
})

test('planShortcut: tab rows jump, a/w refused like the mod, letters grouped', () => {
  const r = (key, extra = {}) => ({ key, title: key, bucket: 'do', inbox_id: null, gate: null, inbox_state: null, tab: null, ...extra })
  const rows = new Map([
    [1, r('task:a')],
    [2, r('task:b', { tab: { ref: 'surface:1', state: 'working', live: true, waiting: false } })],
    [3, r('inbox:x', { inbox_id: 'x', gate: 'only-you' })],
    [4, r('inbox:y', { inbox_id: 'y', inbox_state: 'approved' })],
    [5, r('ref:o/r#1', { bucket: 'waiting' })],
    [6, r('task:c', { settle: ['done', 'not_doing'], closable: true })],
    [7, r('task:d', { tab: { ref: 'surface:2', state: 'shell', live: false, waiting: false } })],
  ])
  const plan = logic.planShortcut(logic.parseShortcut('1a 2a 3a 4w 5a 6w 9a 3v 1b 6c 7a 2b'), n => rows.get(n))
  assert.deepEqual(plan.missing, [9])
  assert.deepEqual(plan.jump.map(x => x.n), [2])                    // 2b is not a start: later, below
  assert.deepEqual(plan.refused.map(x => [x.n, x.reason]), [[3, 'only_you'], [4, 'approved'], [5, 'waiting']])
  assert.deepEqual(plan.do.map(x => x.n), [1, 7])                    // a dead shell tab does not jump
  assert.deepEqual(plan.ws.map(x => x.n), [6])
  assert.deepEqual(plan.advise.map(x => x.n), [3])                   // v is fine for only-you
  assert.deepEqual(plan.later.map(x => x.n), [1, 2])
  assert.deepEqual(plan.decline.map(x => x.n), [6])
})

test('letterShortcut: a v c b w act once per press, an auto-repeat keydown acts not at all', () => {
  for (const key of ['a', 'v', 'c', 'b', 'w']) assert.equal(logic.letterShortcut({ key, repeat: false }), key)
  assert.equal(logic.letterShortcut({ key: 'a' }), 'a')
  assert.equal(logic.letterShortcut({ key: 'a', repeat: true }), null)   // a held key sends no second action
  for (const key of ['x', 'j', 'Enter', 'ab', '']) assert.equal(logic.letterShortcut({ key }), null, key)
  // the keyboard handler goes through it, so the repeat check cannot be bypassed
  assert.match(read('app.js'), /letterShortcut\(e\)/)
})

test('createWithBusy: a row action already busy runs fn once, clears however fn ends, rows of a bulk count', async () => {
  let busy = {}
  const refused = []
  const withBusy = logic.createWithBusy(() => busy, f => { busy = f(busy) }, keys => refused.push(keys))
  const row = { refuse: true }
  let runs = 0
  let release
  const first = withBusy('task:a', 'do_it', () => { runs += 1; return new Promise(res => { release = res }) }, row)
  assert.deepEqual(busy, { 'task:a': 'do_it' })
  assert.equal(await withBusy('task:a', 'do_it', () => { runs += 1; return 'second' }, row), null)
  assert.equal(runs, 1)
  assert.deepEqual(refused, [['task:a']])   // the refusal is told, never silent
  release('first')
  assert.equal(await first, 'first')
  assert.deepEqual(busy, {})
  assert.equal(await withBusy('task:a', 'do_it', () => { runs += 1; return 'again' }, row), 'again')
  assert.equal(runs, 2)
  await assert.rejects(withBusy('task:a', 'do_it', () => { throw new Error('boom') }, row), /boom/)
  assert.deepEqual(busy, {})
  // a bulk marks each of its rows, so a single action on one of them waits its turn
  let releaseBulk
  const bulk = withBusy('task:a,task:b', 'do_it', () => new Promise(res => { releaseBulk = res }), { rows: ['task:a', 'task:b'], refuse: true })
  assert.deepEqual(busy, { 'task:a,task:b': 'do_it', 'task:a': 'do_it', 'task:b': 'do_it' })
  assert.equal(await withBusy('task:b', 'drop', () => 'ran', row), null)
  releaseBulk(true)
  await bulk
  assert.deepEqual(busy, {})
})

test('createWithBusy: a key that is not a row (a setting, a question) is never refused', async () => {
  let busy = {}
  const refused = []
  const withBusy = logic.createWithBusy(() => busy, f => { busy = f(busy) }, keys => refused.push(keys))
  let release
  const first = withBusy('home_tiles', 'home_tiles', () => new Promise(res => { release = res }))
  // a second tile flip or a question about another row while the first is pending still runs
  assert.equal(await withBusy('home_tiles', 'home_tiles', () => 'second'), 'second')
  assert.equal(await withBusy('ask:row', 'row', () => 'other row'), 'other row')
  assert.deepEqual(refused, [])
  release('first')
  assert.equal(await first, 'first')
  assert.deepEqual(busy, {})
})

test('planBusy: row actions refuse when busy, a bulk keeps its own key and names what it left out', () => {
  // settings and questions are no row: never refused
  assert.equal(logic.planBusy('home_tiles', { ids: ['a'] }, {}).refuse, false)
  assert.equal(logic.planBusy('home_tiles', { ids: ['a'] }, {}).key, 'home_tiles')
  assert.equal(logic.planBusy('launch_settings', { settings: {} }, {}).refuse, false)
  assert.equal(logic.planBusy('a2a_poll', { conv: 'c1' }, {}).key, 'quick:c1')
  // a pin is a toggle on the start page, not an action on the row: a quick second flip still goes
  assert.equal(logic.planBusy('pin', { key: 'task:a', on: true }, { 'task:a': 'pin' }).refuse, false)
  // one row
  const one = logic.planBusy('drop', { key: 'task:a' }, {})
  assert.deepEqual([one.key, one.refuse, one.refused, one.rows, one.skipped], ['task:a', true, false, [], []])
  assert.equal(logic.planBusy('tab_jump', { tab_ref: 't1' }, {}).refuse, true)
  // a bulk with one row in flight: that row left out, the key stays the whole list the buttons check
  const busy = { 'task:a': 'do_it' }
  const bulk = logic.planBusy('do_it', { keys: ['task:a', 'task:b', 'task:c'], target: 'workspace' }, busy)
  assert.equal(bulk.key, 'task:a,task:b,task:c')
  assert.deepEqual(bulk.rows, ['task:b', 'task:c'])
  assert.deepEqual(bulk.args, { keys: ['task:b', 'task:c'], target: 'workspace' })
  assert.deepEqual(bulk.skipped, ['task:a'])
  assert.equal(bulk.refused, false)
  assert.equal(bulk.refuse, true)
  // every row in flight: nothing is sent, and it says so
  const all = logic.planBusy('advise', { keys: ['task:a'] }, busy)
  assert.equal(all.refused, true)
  assert.deepEqual(all.skipped, ['task:a'])
})

test('act() wires planBusy into withBusy and tells what it left out', () => {
  const app = read('app.js')
  const body = app.match(/async function act\(verb, args = \{\}, opts = \{\}\) \{[\s\S]*?\n\}/)[0]
  assert.match(body, /planBusy\(verb, args, store\.get\(\)\.ui\.busy\)/)
  assert.match(body, /\.skipped\.length[\s\S]{0,120}busySkipped/)
  assert.match(body, /\.refused\)[\s\S]{0,80}return null/)
  assert.match(body, /withBusy\(p\.key, verb,/)
  assert.match(body, /withLaunch\(verb, p\.args,/)
  assert.match(body, /\{ rows: p\.rows, refuse: p\.refuse \}\)/)
  // a refusal inside withBusy shows a note too
  assert.match(app, /createWithBusy\([^\n]*busyAlready/)
})

test('planShortcut: c is the negative close: an inbox row asks why, a task or other row is declined, a stream refuses', () => {
  const rows = new Map([
    [1, { key: 'task:a', title: 'a', bucket: 'do', inbox_id: null, tab: null, settle: ['done', 'not_doing'], closable: true }],
    [2, { key: 'inbox:x', title: 'x', bucket: 'do', inbox_id: 'x', tab: null, settle: ['done', 'not_doing'] }],
    [3, { key: 'inbox:y', title: 'y', bucket: 'do', inbox_id: 'y', tab: null, settle: ['done', 'not_doing'] }],
    [4, { key: 'task:s', title: 's', bucket: 'do', inbox_id: null, tab: null, settle: [], closable: false }],
    [5, { key: 'ref:a/b#1', title: 'r', bucket: 'do', inbox_id: null, tab: null, settle: ['done', 'not_doing'] }],
  ])
  const plan = logic.planShortcut(logic.parseShortcut('1c 2c 3c 4c 5c'), n => rows.get(n))
  assert.deepEqual(plan.decline.map(x => x.n), [1, 5])
  assert.deepEqual(plan.askDrop.map(x => x.n), [2, 3])
  assert.deepEqual(plan.refused.map(x => [x.n, x.reason]), [[4, 'stream']])
  assert.equal(plan.drop, undefined)
  // the command box and the c key run the plan: inbox drops open the drop dialog, the rest closes as not doing
  const app = read('app.js')
  assert.match(app, /plan\.askDrop[\s\S]{0,200}ctl\.askDrop\(/)
  assert.match(app, /plan\.decline[\s\S]{0,120}act\('settle', \{[^}]*outcome: 'not_doing'/)
  assert.doesNotMatch(app, /plan\.drop\b/)
})

test('markToken: profile color names map to design tokens, unknown to muted', () => {
  assert.equal(logic.markToken('red'), 'danger')
  assert.equal(logic.markToken('Yellow'), 'warning')
  assert.equal(logic.markToken('orange'), 'warning')
  assert.equal(logic.markToken('green'), 'success')
  assert.equal(logic.markToken('blue'), 'info')
  assert.equal(logic.markToken('cyan'), 'info')
  assert.equal(logic.markToken('magenta'), 'secondary')
  assert.equal(logic.markToken('purple'), 'secondary')
  assert.equal(logic.markToken('#ff0000'), 'on-surface-muted')
  assert.equal(logic.markToken('url(x)'), 'on-surface-muted')
  assert.equal(logic.markToken(null), 'on-surface-muted')
})

test('model views: rows by key, compact or all per section, numbers, tab groups', () => {
  const row = key => ({ key })
  const model = {
    sections: [
      { id: 'now', total: 2, rows: [row('a'), row('b')], compact: ['a'] },
      { id: 'later', total: 1, rows: [row('c')], compact: [] },
    ],
    hidden: [row('h')],
    task_rows: [row('task:p'), row('a')],
    numbers: { a: 1, b: 2, c: 3 },
  }
  const byKey = logic.indexRows(model)
  // a task only a page shows (task_rows) resolves too; a card row keeps its own entry
  assert.deepEqual([...byKey.keys()], ['a', 'b', 'c', 'h', 'task:p'])
  assert.deepEqual(logic.displayedRows(model, {}, byKey).map(r => r.key), ['a'])
  assert.deepEqual(logic.displayedRows(model, { now: true, later: true }, byKey).map(r => r.key), ['a', 'b', 'c'])
  assert.equal(logic.rowByNumber(model, byKey).get(3).key, 'c')
  const tab = (ref, state, workspace, extra = {}) => ({ ref, name: ref, state, workspace, ...extra })
  const groups = logic.groupTabs([tab('s1', 'shell', 'B'), tab('s2', 'working', 'A'), tab('s3', 'needs-you', 'B'),
    tab('s4', 'waiting', 'C', { is_control: true })])
  assert.deepEqual(groups.map(g => [g.workspace, g.tabs.map(t => t.ref)]), [['B', ['s3', 's1']], ['A', ['s2']]])
  assert.deepEqual(logic.attentionTabs([tab('x', 'waiting', 'A', { waiting: true, is_control: true }),
    tab('y', 'working', 'A', { long: 'running' }), tab('z', 'needs-you', 'A', { waiting: true })]).map(t => t.ref), ['z', 'y'])
})

test('notes are deduplicated while their toast is up and capped', () => {
  let notes = []
  const up = [{ id: 1, text: 'x', tone: 'ok' }]
  notes = logic.addNote(notes, { text: 'x', tone: 'ok' }, 1000)
  notes = logic.addNote(notes, { text: 'x', tone: 'ok' }, 2000, up)
  assert.equal(notes.length, 1)
  notes = logic.addNote(notes, { text: 'x', tone: 'ok' }, 3000)
  assert.equal(notes.length, 2)
  for (let i = 0; i < 30; i++) notes = logic.addNote(notes, { text: `n${i}`, tone: 'info' }, 30000 + i)
  assert.equal(notes.length, 20)
})

test('startRefusal and errorText', () => {
  assert.equal(logic.startRefusal({ inbox_id: 'x', gate: 'only-you' }), 'only_you')
  assert.equal(logic.startRefusal({ inbox_id: 'x', gate: 'your-yes' }), null)
  assert.equal(logic.startRefusal({ bucket: 'waiting' }), 'waiting')
  text.setLanguage('en')
  const t = text.T()
  assert.equal(logic.errorText({ code: 'stale_row', message: 'x' }, t), t.errors.stale_row)
  assert.match(logic.errorText({ code: 'invalid_argument', message: 'x', field: 'until' }, t), /until/)
  assert.equal(logic.errorText({ code: 'something_new', message: 'raw' }, t), 'raw')
})

// ---------------------------------------------------------------- files

test('vendor bundle: pinned size and sha256, exports what the page imports', () => {
  const bytes = fs.readFileSync(VENDOR)
  assert.equal(bytes.length, VENDOR_BYTES)
  assert.equal(createHash('sha256').update(bytes).digest('hex'), VENDOR_SHA256)
  const exported = /export\{([^}]*)\}/.exec(bytes.toString('utf8'))[1].split(',').map(x => x.trim().split(/\s+as\s+/).pop())
  for (const file of ['app.js', ...COMPONENT_FILES]) {
    const m = /import \{([^}]*)\} from '(?:\.\.?\/)+vendor\/htm-preact-3\.1\.1\.module\.js'/.exec(read(file))
    if (file === 'app.js') assert.ok(m, file)
    if (!m) continue
    for (const name of m[1].split(',').map(x => x.trim()).filter(Boolean)) assert.ok(exported.includes(name), `${file}: ${name}`)
  }
})

test('every relative import names an export that exists', () => {
  // `export * from` passes on every name of that file (logic.js passes on areas.js and files.js)
  const exportsOf = file => {
    const src = read(file)
    return new Set([...[...src.matchAll(/export (?:async )?(?:function|const|let|class) ([A-Za-z_$][\w$]*)/g)].map(m => m[1]),
      ...[...src.matchAll(/^export \{([^}]*)\}/gm)].flatMap(m => m[1].split(',').map(x => x.trim().split(/\s+as\s+/).pop()).filter(Boolean)),
      ...[...src.matchAll(/^export \* from '(\.\.?\/[\w./-]+\.js)'/gm)].flatMap(m => [...exportsOf(path.posix.join(path.posix.dirname(file), m[1]))])])
  }
  for (const file of AUTHORED_JS) {
    for (const m of read(file).matchAll(/(?:import|export) \{([^}]*)\} from '(\.\.?\/[\w./-]+\.js)'/g)) {
      const target = path.posix.join(path.posix.dirname(file), m[2])
      if (target.startsWith('vendor/')) continue
      const names = m[1].split(',').map(x => x.trim().split(/\s+as\s+/)[0]).filter(Boolean)
      const have = exportsOf(target)
      for (const name of names) assert.ok(have.has(name), `${file} imports ${name} from ${target}`)
    }
  }
})

test('index.html: no inline script body, no style attribute or element, module entry and theme script', () => {
  const page = read('index.html')
  for (const m of page.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)) {
    assert.match(m[1], /\bsrc=/, 'every script has a src')
    assert.equal(m[2].trim(), '', 'no inline script body')
  }
  assert.doesNotMatch(page, /\sstyle\s*=/i)
  assert.doesNotMatch(page, /<style\b/i)
  assert.doesNotMatch(page, /\son[a-z]+\s*=/i, 'no inline event handler')
  assert.match(page, /<script src="theme\.js"><\/script>/)
  assert.match(page, /<script type="module" src="app\.js"><\/script>/)
  assert.match(page, /<meta charset="utf-8">/)
})

test('no http:// or https:// URL in a served file except the vendor bundle', () => {
  const files = servedFiles()
  assert.ok(files.includes('index.html') && files.includes('app.js'))
  for (const rel of files) {
    if (rel === 'vendor/htm-preact-3.1.1.module.js') continue
    const src = read(rel)
    if (rel === 'mock.js') {
      // The mock holds invented example links as row data (never loaded): only the reserved
      // example.org domain (RFC 2606) is allowed there.
      for (const m of src.matchAll(/https?:\/\/[^\s'"`)]+/g)) assert.match(m[0], /^https:\/\/example\.org\//, m[0])
      continue
    }
    assert.doesNotMatch(src, /https?:\/\//, rel)
  }
})

test('no innerHTML and no dangerouslySetInnerHTML in authored JS', () => {
  for (const file of AUTHORED_JS) {
    assert.doesNotMatch(read(file), /innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|new Function/, file)
  }
})

test('authored files carry the SPDX header and no em or en dash', () => {
  const header = {
    '.js': '// SPDX-License-Identifier: MIT', '.css': '/* SPDX-License-Identifier: MIT */',
    '.html': '<!-- SPDX-License-Identifier: MIT -->', '.md': '',
  }
  for (const rel of [...AUTHORED_JS, 'tokens.css', ...STYLE_FILES, 'index.html', 'vendor/README.md']) {
    const src = read(rel)
    const h = header[path.extname(rel)]
    if (h) assert.ok(src.split('\n').slice(0, 3).includes(h), `${rel}: SPDX header`)
    assert.doesNotMatch(src, /[\u2014\u2013]/, `${rel}: dash`)
  }
  assert.match(read('vendor/README.md'), /72284e8e9079c87817145df1110f74e8a2aa040b2fc384922e18dfcb46fc1fd7/)
})

test('tokens.css and the style files carry no colour of their own: colors.css comes from DESIGN.md (design.py)', () => {
  for (const rel of ['tokens.css', ...STYLE_FILES]) assert.doesNotMatch(read(rel), /#[0-9A-Fa-f]{3,8}\b/, rel)
  assert.match(read('index.html'), /<link rel="stylesheet" href="colors.css">/)
  // the parts follow style.css directly, so their rules stand in the cascade where they stood inside it
  assert.match(read('index.html'), new RegExp(STYLE_FILES.map(f => `<link rel="stylesheet" href="${f}">`).join('\\n')))
})

// ---------------------------------------------------------------- review findings

/** A stand-in EventSource: the test fires open and error with the readyState a browser would have */
class FakeEventSource {
  static CONNECTING = 0
  static OPEN = 1
  static CLOSED = 2
  static last = null
  constructor(url) {
    this.url = url
    this.readyState = FakeEventSource.CONNECTING
    this.listeners = {}
    FakeEventSource.last = this
  }
  addEventListener(name, fn) { this.listeners[name] = fn }
  close() { this.readyState = FakeEventSource.CLOSED }
}

test('FE-1: a refused connection (EventSource stays CONNECTING) reports the connection as down', () => {
  const saved = globalThis.EventSource
  globalThis.EventSource = FakeEventSource
  try {
    const seen = []
    const stream = api.createApi().events({}, conn => seen.push(conn))
    const es = FakeEventSource.last
    es.readyState = FakeEventSource.OPEN
    es.onopen()
    es.readyState = FakeEventSource.CONNECTING   // the server went away; the browser retries by itself
    es.onerror()
    assert.equal(seen.at(-1), 'down')
    es.readyState = FakeEventSource.OPEN
    es.onopen()
    assert.equal(seen.at(-1), 'open')
    stream.close()
  } finally {
    globalThis.EventSource = saved
  }
})

test('FE-1: the page shows the connection as lost once it is not open for 3 s, at once when down', () => {
  assert.equal(logic.connLost('open', 0, 10000), false)
  assert.equal(logic.connLost('down', 9999, 10000), true)
  assert.equal(logic.connLost('connecting', 8000, 10000), false)
  assert.equal(logic.connLost('connecting', 6000, 10000), true)
})

test('a screen reader span never stretches the document: .sr-only pins itself to the corner of its containing block', () => {
  // without top and left it stands where it would flow; inside the page column that has no positioned ancestor, so
  // the spans of a long list (the origin chips of the GitHub rows) reached past the window and the document scrolled
  // with the column: a jump to a section (ctl.openSection) moved the whole page and left a blank band under it
  const css = read('style.css')
  const rule = css.slice(css.indexOf('.sr-only {'), css.indexOf('}', css.indexOf('.sr-only {')))
  assert.match(rule, /position: absolute/)
  assert.match(rule, /top: 0/)
  assert.match(rule, /left: 0/)
})

test('FE-1 / FE-3: warnings name a lost connection, a stale model and a failed pass, at every width', () => {
  const t = text.TABLES.en
  const base = { conn: 'open', connMs: 0, now: 10000, model: { stale: false }, loading: { pass: null, last_error: null } }
  assert.deepEqual(logic.pageWarnings(base, t), [])
  const words = st => logic.pageWarnings({ ...base, ...st }, t).map(w => w.word)
  assert.deepEqual(words({ conn: 'down' }), [t.connLost])
  assert.deepEqual(words({ conn: 'connecting', connMs: 0 }), [t.connLost])
  assert.deepEqual(words({ model: { stale: true } }), [t.staleModel])
  assert.deepEqual(words({ loading: { pass: null, last_error: { message: 'timeout' } } }), [t.loadFailed('timeout')])
  assert.deepEqual(words({ loading: { pass: 'full', last_error: { message: 'timeout' } } }), [])
  const css = read('style.css')
  const narrow = css.slice(css.indexOf('@media (max-width: 899px)'), css.indexOf('@media (max-width: 640px)'))
  for (const cls of ['hdr-asof', 'hdr-warn', 'mobile-status', 'hdr-relay']) {
    assert.doesNotMatch(narrow, new RegExp(`\\.${cls}[^{]*\\{[^}]*display:\\s*none`), `${cls} hidden below 900 px`)
  }
  // from 900 to 1279 px the header keeps its warnings and gives way with the as-of time alone
  const at = css.indexOf('@media (max-width: 1279px)')
  const medium = css.slice(at, css.indexOf('@media', at + 1))
  assert.ok(at >= 0 && medium.includes('.hdr-asof'), 'the medium block names the as-of')
  for (const cls of ['hdr-asof', 'hdr-warn']) {
    assert.doesNotMatch(medium, new RegExp(`\\.${cls}\\s*(,[^{]*)?\\{[^}]*display:\\s*none`), `${cls} hidden from 900 to 1279 px`)
  }
  assert.match(medium, /\.hdr \.hdr-asof \.asof-text\s*\{[^}]*display:\s*none/)
  const src = readComponents()
  assert.match(src, /pageWarnings\(/)
  // below 900 px the warnings and the relay state have their own line under the header
  const sw = src.match(/function MobileSwitch\([\s\S]*?\n\}/)[0]
  assert.match(sw, /<\$\{AsOf\}/)
  assert.match(sw, /<\$\{RelayBadge\}/)
})

test('FE-2: single-key shortcuts do nothing while a drawer or a confirmation is open; Escape and g t still work', () => {
  const open = { confirm: null, drawer: 'notes' }
  for (const key of ['c', 'a', 'w', 'v', 'b', 'x', 'j', 'k', 'Enter', 'r', '/', '?']) {
    assert.equal(logic.modalKeyAllowed(open, key, false), false, key)
    assert.equal(logic.modalKeyAllowed({ confirm: { kind: 'approve_all' }, drawer: null }, key, false), false, key)
  }
  assert.equal(logic.modalKeyAllowed({ confirm: null, drawer: 'tabs' }, 'g', false), true)
  assert.equal(logic.modalKeyAllowed({ confirm: null, drawer: 'tabs' }, 't', true), true)
  // g a (to the areas of the start page) works over a drawer as g t does; a alone still does not
  assert.equal(logic.modalKeyAllowed({ confirm: null, drawer: 'tabs' }, 'a', true), true)
  assert.equal(logic.modalKeyAllowed({ confirm: null, drawer: 'tabs' }, 'a', false), false)
  assert.equal(logic.modalKeyAllowed({ confirm: null, drawer: null }, 'c', false), true)
  assert.match(read('app.js'), /modalKeyAllowed\(/)
})

test('FE-4: details reload after the model moved on or an action touched them; an error waits for a retry', () => {
  assert.equal(logic.detailNeedsLoad(undefined, 5), true)
  assert.equal(logic.detailNeedsLoad({ status: 'ok', ver: 5 }, 5), false)
  assert.equal(logic.detailNeedsLoad({ status: 'ok', ver: 4 }, 5), true)
  assert.equal(logic.detailNeedsLoad({ status: 'ok', ver: 5, stale: true }, 5), true)
  assert.equal(logic.detailNeedsLoad({ status: 'loading', ver: 4 }, 5), false)
  assert.equal(logic.detailNeedsLoad({ status: 'error', ver: 4 }, 5), false)
  const details = { inbox: { 'a-1': { status: 'ok', ver: 5 }, 'b-2': { status: 'ok', ver: 5 } }, task: { 'demo-task': { status: 'ok', ver: 5 } } }
  const out = logic.invalidateDetails(details, { inbox_id: 'a-1', task: 'demo-task' })
  assert.equal(out.inbox['a-1'].stale, true)
  assert.equal(out.task['demo-task'].stale, true)
  assert.equal(out.inbox['b-2'].stale, undefined)
  assert.equal(logic.invalidateDetails(details, null), details)
  assert.match(readComponents(), /t\.retry/)
})

test('FE-5: fetched "more" items count only for the run they came from', () => {
  const more = { 'today/activity': { items: [1, 2], total: 2, ver: 100 }, 'x/y': { items: [], total: 0, ver: 90 } }
  assert.deepEqual(Object.keys(logic.freshMore(more, { collected_ms: 100 })), ['today/activity'])
  assert.deepEqual(logic.freshMore(more, null), {})
  const same = { a: { ver: 7 } }
  assert.equal(logic.freshMore(same, { collected_ms: 7 }), same)
})

test('FE-6: Tab cycles inside an open dialog, both ways', () => {
  assert.equal(logic.nextFocusIndex(3, 2, false), 0)
  assert.equal(logic.nextFocusIndex(3, 0, true), 2)
  assert.equal(logic.nextFocusIndex(3, -1, false), 0)
  assert.equal(logic.nextFocusIndex(3, -1, true), 2)
  assert.equal(logic.nextFocusIndex(0, -1, false), -1)
  const src = readComponents()
  assert.match(src, /nextFocusIndex\(/)
  assert.match(src, /opener/)
})

test('FE-7: below 900 px the relay state keeps a written word next to its dot', () => {
  const css = read('style.css')
  const narrow = css.slice(css.indexOf('@media (max-width: 899px)'), css.indexOf('@media (max-width: 640px)'))
  assert.doesNotMatch(narrow, /\.hdr-relay[^{]*\{[^}]*clip/)
  assert.doesNotMatch(narrow, /state-line[^{]*\{[^}]*(clip|position:\s*absolute)/)
})

test('FE-8: at phone width page tables stack, so the actions stay in view', () => {
  const css = read('style.css')
  const phone = css.slice(css.indexOf('@media (max-width: 640px)'))
  assert.doesNotMatch(phone.slice(0, phone.indexOf('\n}\n')), /min-width:\s*34rem/)
  assert.match(phone, /\.tbl tr\b[^{]*\{[^}]*display:\s*(block|grid|flex)/)
})

test('task check: rows filter per verdict or changed, sort by verdict, priority or quiet, count per verdict', () => {
  const r = (key, verdict, priority, days, extra = {}) => ({ key, title: key, priority, review: { verdict, days_since_activity: days, ...extra } })
  const rows = [r('a', 'continue', 'P0', 1), r('b', 'close', 'P2', 4), r('c', 'stale', 'P1', 40, { changed: true }),
    r('d', 'close', 'P1', 2), { key: 'e', title: 'e', review: null }]
  assert.deepEqual(logic.reviewRows(rows).map(x => x.key), ['d', 'b', 'c', 'a'])
  assert.deepEqual(logic.reviewRows(rows, 'close').map(x => x.key), ['d', 'b'])
  assert.deepEqual(logic.reviewRows(rows, 'changed').map(x => x.key), ['c'])
  assert.deepEqual(logic.reviewRows(rows, 'all', 'priority').map(x => x.key), ['a', 'd', 'c', 'b'])
  assert.deepEqual(logic.reviewRows(rows, 'all', 'activity').map(x => x.key), ['c', 'b', 'd', 'a'])
  const n = logic.verdictCounts(rows)
  assert.equal(n.all, 4)
  assert.equal(n.close, 2)
  assert.equal(n.changed, 1)
  assert.equal(n.waiting, 0)
  assert.equal(logic.confidenceDots('medium'), '●●○')
  assert.equal(logic.confidenceDots(undefined), '○○○')
  assert.equal(logic.centsText(0.42, 'de'), '0,42')
  assert.equal(logic.centsText(2.1, 'en'), '2.10')
  assert.equal(logic.verdictToken('close'), 'danger')
})

test('task check: every verdict and close reason has a word in both languages', () => {
  for (const lang of ['en', 'de']) {
    text.setLanguage(lang)
    const t = text.T()
    for (const v of logic.VERDICT_ORDER) {
      assert.ok(t.verdictName[v] && t.verdictTag[v], `${lang} ${v}`)
    }
  }
})

test('the check page survives a model update: fixPage keeps every page of the tab order, Alt follows it', () => {
  const body = read('app.js').match(/function fixPage\(\) \{[\s\S]*?\n\}/)[0]
  assert.match(body, /pageOrder\(s\)/)
  const order = readComponents().match(/function pageList\(s\) \{[\s\S]*?\n\}/)[0]
  for (const page of ["'briefing'", 'SESSIONS_PAGE', 'WORKERS_PAGE', 'CHAT_PAGE', 'CHECK_PAGE']) assert.ok(order.includes(page), page)
  assert.match(readComponents(), /export const CHECK_PAGE = '@check'/)
  assert.match(read('app.js'), /const ids = pageOrder\(s\)/)
})

test('round 6 b: setPage and fixPage lead a page through flowPageFor with the state, Running now opens in the middle', () => {
  // one place for every way to the Sessions tab (a link, a note, the tour, the areas, a stored page): setPage
  const set = read('app.js').match(/  setPage\(id\) \{[\s\S]*?\n  \},/)[0]
  assert.match(set, /flowPageFor\(id, s\)/)
  assert.match(set, /flowTo\.flowView/)
  const fix = read('app.js').match(/function fixPage\(\) \{[\s\S]*?\n\}/)[0]
  assert.match(fix, /flowPageFor\(s\.ui\.page, s\)/)
})

// ---------------------------------------------------------------- motion.js and the drawings

test('motion: a spring starts at 0, arrives at 1 and never overshoots at zeta 0.95', () => {
  assert.equal(motion.spring(0, 0), 0)
  assert.equal(motion.spring(-1, 0), 0)
  let prev = 0
  for (let T = 0.01; T < 2; T += 0.01) {
    const k = motion.spring(T, 0)
    assert.ok(k <= 1.0001, `overshoot at ${T}`)
    prev = k
  }
  assert.ok(prev > 0.999)
})

test('motion: a new target in mid move bends the value, it never jumps', () => {
  const moves = [[0, 100], [0.15, 20]]
  let prev = motion.springTo(0, 0, moves)
  for (let T = 0.005; T < 1.5; T += 0.005) {
    const v = motion.springTo(T, 0, moves)
    assert.ok(Math.abs(v - prev) < 8, `jump of ${v - prev} at ${T}`)
    prev = v
  }
  assert.ok(Math.abs(prev - 20) < 0.5)
  assert.equal(motion.settled(0.1, moves), false)
  assert.equal(motion.settled(3, moves), true)
})

test('motion: a hit rises in 80 ms and decays; points on a rail stay inside it', () => {
  assert.equal(motion.flash(0, [1]), 0)
  assert.ok(Math.abs(motion.flash(1.08, [1]) - 1) < 1e-9)
  assert.ok(motion.flash(2, [1]) < 0.1)
  for (const u of motion.flowPoints(7.3, 4)) assert.ok(u >= 0 && u < 1)
  assert.equal(motion.flowAlpha(0), 0)
  assert.equal(motion.flowAlpha(0.5, 0.2), 0)
  assert.equal(motion.flowAlpha(0.5), 1)
})

test('drawings: the check flow names its tiers, the cheaper one feeds the next', () => {
  const flow = logic.checkFlow({ reviewed: 13, cached: 2, tiers: [
    { model: 'haiku-5-5', answered: 10, cost_ct: 0.47 }, { model: 'sonnet-5-5', answered: 1, cost_ct: 2 }] })
  assert.equal(flow.total, 13)
  assert.equal(flow.cached, 2)
  assert.deepEqual(flow.tiers.map(x => x.fromPrev), [false, true])
  // a direct closer look (escalate) asks only the strong model: it draws from the tasks
  assert.deepEqual(logic.checkFlow({ reviewed: 1, tiers: [{ model: 'sonnet-5-5', answered: 1, cost_ct: 2 }] }).tiers[0].fromPrev, false)
  assert.equal(logic.checkFlow(null), null)
})

test('drawings: verdict segments follow the verdict order and fill the bar', () => {
  const seg = logic.verdictSegments({ continue: 6, close: 1, waiting: 2, stale: 1, unclear: 0 })
  assert.deepEqual(seg.map(x => x.verdict), ['close', 'stale', 'waiting', 'continue'])
  assert.ok(Math.abs(seg.reduce((n, x) => n + x.w, 0) - 1) < 1e-9)
  assert.equal(seg[1].x, 0.1)
  assert.deepEqual(logic.verdictSegments({}), [])
})

test('drawings: agent lanes sit inside the window, an old agent starts at the left edge', () => {
  const lane = logic.agentLane([{ id: 'a', since_ms: NOW - 600000 }, { id: 'b', since_ms: NOW - 7200000 }], NOW, 1800000)
  assert.ok(Math.abs(lane[0].x0 - 2 / 3) < 1e-9)
  assert.equal(lane[1].x0, 0)
  assert.equal(lane[1].older, true)
  assert.equal(logic.laneWindow([{ since_ms: NOW - 60000 }], NOW), 600000)
  assert.equal(logic.laneWindow([{ since_ms: NOW - 1200000 }], NOW), 1500000)
  assert.equal(logic.laneWindow([{ since_ms: NOW - 9e6 }], NOW), 3600000)
  const p = logic.runProgress({ started_ms: NOW - 40000 }, NOW, 28)
  assert.equal(p.over, true)
  assert.equal(p.frac, 0.97)
  assert.equal(logic.runProgress(null, NOW, 28), null)
})

test('drawings: a gauge fills against its max or the section, marks the time and says when it runs ahead', () => {
  const items = [{ meter: { value: 120, unit: '$' } }, { meter: { value: 30, unit: '$' } }, { meter: { value: 74, max: 100, unit: '%' } }, {}]
  assert.equal(logic.meterScale(items), 120)
  assert.deepEqual(logic.meterView(items[1].meter, 120), { frac: 0.25, pace: null, ahead: false, relative: true })
  const quota = logic.meterView({ value: 74, max: 100, unit: '%', elapsed: 0.5 }, 0)
  assert.equal(quota.ahead, true)
  assert.equal(logic.meterView({ value: 40, max: 100, unit: '%', elapsed: 0.5 }, 0).ahead, false)
  assert.equal(logic.meterView(null, 0), null)
  assert.equal(logic.meterText({ value: 74, max: 100, unit: '%' }, 74, 'de'), '74 %')
  assert.equal(logic.meterText({ value: 12.5, unit: '$' }, 12.5, 'de'), '$12.50')
  assert.equal(logic.meterText({ value: 10, max: 1000, unit: 'EUR' }, 10, 'en'), '10 / 1000 EUR')
})

test('drawings: a gauge is a half circle from the left, bands only where the source names them', () => {
  const at = (f, r) => logic.gaugePoint(f, r)
  assert.deepEqual(at(0, 80).map(Math.round), [20, 100])
  assert.deepEqual(at(1, 80).map(Math.round), [180, 100])
  assert.deepEqual(at(0.5, 80).map(Math.round), [100, 20])
  assert.ok(logic.gaugeArc(0, 1, 80).startsWith('M 20.00 100.00 A 80 80'))
  assert.equal(logic.gaugeArc(0.3, 0.3, 80), '')
  assert.deepEqual(logic.gaugeBands({ value: 74, max: 100, warn: 80, bad: 95 }).map(b => [b.token, b.from, b.to]),
    [['success', 0, 0.8], ['warning', 0.8, 0.95], ['danger', 0.95, 1]])
  assert.deepEqual(logic.gaugeBands({ value: 74, max: 100 }), [])
  assert.equal(logic.gaugeSection([{ meter: { value: 1, max: 100 } }, { meter: { value: 2, max: 10 } }]), true)
  assert.equal(logic.gaugeSection([{ meter: { value: 1, max: 100 } }, { title: 'x' }]), false)
  assert.equal(logic.gaugeSection([]), false)
})

test('tab view: a terminal reads as chat lines, blank runs collapse', () => {
  const lines = logic.screenLines('❯ fix the readme\n\n\n⏺ Reading README.md\n  ⎿  42 lines\nmore output\n\n> next\n\n')
  assert.deepEqual(lines.map(l => l.kind), ['user', 'gap', 'claude', 'tool', 'plain', 'gap', 'user'])
  assert.equal(lines[2].text, '⏺ Reading README.md')
  assert.deepEqual(logic.screenLines(''), [])
})

test('tab view: a bare prompt is what you type next, and only an indented line goes on with what you typed', () => {
  const lines = logic.screenLines('> fix it\n  second line\n\nanswer without a mark\n────\n❯\n────')
  assert.deepEqual(lines.map(l => l.kind), ['user', 'user', 'gap', 'plain', 'frame', 'user', 'frame'])
  // a shell: what a command prints is no part of what you typed, only a wrapped line is, and that one is indented
  assert.deepEqual(logic.screenLines('❯ echo hi\nhi\n❯ sleep 3\n^C').map(l => l.kind), ['user', 'plain', 'user', 'plain'])
})

test('tab view: a line carries its tone: diff, a tool at work, the hints, a rule', () => {
  const tone = text => logic.screenLines(text)[0].tone ?? null
  assert.equal(tone('     12 +  const a = 1'), 'add')
  assert.equal(tone('     12 -  const a = 0'), 'del')
  assert.equal(tone('✻ Thinking… (12s · esc to interrupt)'), 'work')
  assert.equal(tone('  ⏵⏵ auto mode on (shift+tab to cycle)'), 'hint')
  assert.equal(tone('────────────────'), 'rule')
  assert.equal(tone('- a list, no diff'), null)
  assert.equal(tone('1 + 1 = 2 has no indent, so no diff'), null)
})

test('tab view: a line in pieces, its mark, paths, links and the two result marks, nothing lost', () => {
  const kinds = text => logic.termParts(text).map(p => [p.c ?? '', p.t])
  assert.deepEqual(kinds('⏺ Read scripts/web/style.css:1058 ok'),
    [['mark', '⏺'], ['', ' Read '], ['path', 'scripts/web/style.css:1058'], ['', ' ok']])
  assert.deepEqual(kinds('  ⎿  see https://example.com/a?b=1, then'),
    [['', '  '], ['mark', '⎿'], ['', '  see '], ['url', 'https://example.com/a?b=1'], ['', ', then']])
  assert.deepEqual(kinds('✓ done ✗ failed'), [['ok', '✓'], ['', ' done '], ['bad', '✗'], ['', ' failed']])
  assert.deepEqual(kinds('in ~/Developer/bks und ./run.sh'), [['', 'in '], ['path', '~/Developer/bks'], ['', ' und '], ['path', './run.sh']])
  // the words a sentence holds stay words: no slash, no extension, a slash command
  for (const plain of ['Ja/Nein und und/oder', 'z.B. so', 'siehe /briefing workflow', '']) assert.equal(logic.termParts(plain).map(p => p.t).join(''), plain)
  assert.deepEqual(logic.termParts('Ja/Nein z.B. /briefing').filter(p => p.c), [])
  // whatever the pieces, they read as the line
  const line = '  ❯ 1. ✔ a/b.txt https://x.y/z ✘'
  assert.equal(logic.termParts(line).map(p => p.t).join(''), line)
})

test('the terminal: a key press as what it sends, the Mac and the browser keep theirs', () => {
  const key = (k, mods = {}) => logic.termKey({ key: k, ...mods })
  for (const [press, sends] of [['Enter', 'enter'], ['Escape', 'escape'], ['Tab', 'tab'], ['Backspace', 'backspace'], ['Delete', 'delete'],
    ['ArrowUp', 'up'], ['ArrowDown', 'down'], ['ArrowLeft', 'left'], ['ArrowRight', 'right'], ['Home', 'home'], ['End', 'end'], ['PageUp', 'pageup'], ['PageDown', 'pagedown']]) {
    assert.deepEqual(key(press), { key: sends }, press)
  }
  assert.deepEqual(key('Tab', { shiftKey: true }), { key: 'shift+tab' })
  assert.deepEqual(key('c', { ctrlKey: true }), { key: 'ctrl+c' })
  assert.deepEqual(key('Z', { ctrlKey: true, shiftKey: true }), { key: 'ctrl+z' })
  // text comes through the input event, so a dead key and an Option character arrive as what they make
  for (const plain of ['a', 'ä', ' ', '@', 'Dead', 'Shift', 'F5']) assert.equal(key(plain), null, plain)
  assert.equal(key('@', { altKey: true }), null)
  // Cmd stays the Mac's: copy, paste, a new browser tab
  for (const k of ['c', 'v', 't', 'Enter', 'ArrowLeft']) assert.equal(key(k, { metaKey: true }), null, k)
  assert.equal(key('Enter', { isComposing: true }), null, 'Enter ends a composition first')
})

test('the terminal: keys wait in order, text runs together, a held key does not grow a batch without end', () => {
  let q = []
  for (const step of [{ text: 'gi' }, { text: 't' }, { key: 'tab' }, { text: 'x' }]) q = logic.termQueue(q, step)
  assert.deepEqual(q, [{ text: 'git' }, { key: 'tab' }, { text: 'x' }])
  assert.deepEqual(logic.termQueue([{ paste: 'a' }], { text: 'b' }), [{ paste: 'a' }, { text: 'b' }])
  assert.deepEqual(logic.termQueue([{ text: 'x'.repeat(4000) }], { text: 'y' }), [{ text: 'x'.repeat(4000) }, { text: 'y' }])
})

test('the terminal: what you typed shows at once, until the screen has it', () => {
  assert.equal(logic.termEcho('', { text: 'gi' }), 'gi')
  assert.equal(logic.termEcho('gi', { text: 't' }), 'git')
  assert.equal(logic.termEcho('git', { key: 'backspace' }), 'gi')
  assert.equal(logic.termEcho('git', { paste: ' x' }), 'git x')
  for (const k of ['enter', 'ctrl+c', 'up', 'tab', 'escape']) assert.equal(logic.termEcho('git', { key: k }), '', k)
})

test('the terminal: a paste loses its control codes and keeps its lines', () => {
  assert.equal(logic.termPaste('a\u001b[2J\tb\nc\u0000'), 'a[2J\tb\nc')
})

test('workers: tones, strip marks, facets that count without themselves, groups in view order', () => {
  const runs = [
    { id: 'a', title: 'Mail', kind: 'interval', sphere: 'work', state: 'in_sync', host: 'm', system: 'mail', findings: [] },
    { id: 'b', title: 'Pilot', kind: 'daemon', sphere: 'work', state: 'absent', host: 'm', system: 'board', findings: [{ severity: 'high' }] },
    { id: 'c', title: 'Old', kind: 'interval', sphere: 'privat', state: 'drifted', host: 'm', system: 'mail', findings: [{ severity: 'info' }] },
  ]
  assert.equal(logic.workerTone(runs[0]), 'ok')
  assert.equal(logic.workerTone(runs[1]), 'bad')
  assert.equal(logic.workerTone({ state: 'brand_new' }), 'warn')
  assert.deepEqual(logic.stripMark({ verdict: 'failed' }), ['✗', 'bad'])
  assert.deepEqual(logic.stripMark({ verdict: 'odd' }), ['?', 'warn'])
  assert.deepEqual(logic.filterWorkers(runs, { attention: true }).map(r => r.id), ['b'])
  // an outage is the engine's high (jobCounts' failing): the red tile of Background jobs opens on those only
  assert.deepEqual(logic.filterWorkers([...runs, { id: 'd', state: 'drifted', severity: 'medium', findings: [] }], { outage: true }).map(r => r.id), ['b'])
  assert.deepEqual(logic.filterWorkers(runs, { q: 'pil' }).map(r => r.id), ['b'])
  const f = logic.workerFacets(runs, { kind: 'interval' })
  assert.deepEqual(f.kind, { interval: 2, daemon: 1 })      // the facet itself is not applied to its own counts
  assert.deepEqual(f.sphere, { work: 1, privat: 1 })
  assert.deepEqual(logic.groupBySystem(runs, [{ id: 'board', title: 'Board' }, { id: 'mail', title: 'Mail' }]).map(g => [g.title, g.runs.length]),
    [['Board', 1], ['Mail', 2]])
})

test('background jobs: an outage is what the engine files high, upkeep what it files medium; only the outage is loud', () => {
  const run = (id, severity, extra = {}) => ({ id, findings: severity ? [{ severity }] : [], ...extra })
  const view = { stats: { in_service: 6 }, runs: [run('a', 'high'), run('b', 'medium'), run('c', 'medium'), run('d', 'info'), run('e', null),
    run('f', 'high', { retired: true }), run('g', 'info', { severity: 'high' })] }
  // the run's own severity (its worst finding) wins; without one, its findings say it; a retired run never counts
  assert.deepEqual(logic.jobCounts(view), { all: 6, failing: 2, upkeep: 2, ok: 2 })
  assert.deepEqual(logic.jobCounts(null), { all: 0, failing: 0, upkeep: 0, ok: 0 })
  assert.equal(logic.jobSeverity({ severity: 'none', findings: [] }), null)
  assert.equal(logic.jobSeverity({ findings: [{ severity: 'info' }, { severity: 'medium' }] }), 'medium')
  // stopped and a failed last run are an outage, red like a missing run, never the orange of upkeep
  assert.equal(logic.workerTone({ state: 'stopped' }), 'bad')
  assert.equal(logic.workerTone({ state: 'last_run_failed' }), 'bad')
  assert.equal(logic.workerTone({ state: 'drifted' }), 'warn')
})

test('a job finding marked seen is grey and counts toward no tile, badge, alarm or attention filter', () => {
  const failed = { id: 'chat-bot', host: 'mini', state: 'last_run_failed', severity: 'high', findings: [{ severity: 'high', state: 'last_run_failed' }] }
  const seen = { ...failed, acked: { day: '2026-10-28', note: 'a planned restart' } }
  assert.equal(logic.jobSeverity(seen), 'info')
  assert.equal(logic.workerTone(seen), 'dim')
  assert.deepEqual(logic.jobCounts({ runs: [seen] }), { all: 1, failing: 0, upkeep: 0, ok: 1 })
  assert.deepEqual(logic.jobCounts({ runs: [failed] }), { all: 1, failing: 1, upkeep: 0, ok: 0 })
  assert.deepEqual(logic.filterWorkers([seen], { outage: true }), [])
  assert.deepEqual(logic.filterWorkers([seen], { attention: true }), [])
})

test('a sub page tile: red with its findings, orange with what needs a look, green only where an alarm reports nothing', () => {
  const sec = (id, items, extra = {}) => ({ id, title: id, status: 'ok', items, count: items.length, total: items.length,
    bad: items.filter(x => x.tone === 'bad').length, ...extra })
  const machines = sec('Machines', [{ title: 'box' }, { title: 'printer', tone: 'dim' }, { title: 'watch', tone: 'dim' }])
  // devices nothing measures live: the size of the first section and how its rows stand, never green
  const plain = logic.subPageTile({ sections: [machines] })
  assert.deepEqual([plain.tone, plain.big, plain.lead, plain.counts, plain.note], ['neutral', 3, 'Machines', { ok: 1, problems: 0, off: 2 }, null])
  // an alarm section that reports nothing is a live all clear
  const quiet = sec('Findings', [], { alarm: true })
  assert.equal(logic.subPageTile({ sections: [machines, quiet] }).tone, 'success')
  // a finding anywhere on the page counts, in a section drawn only with a finding (hide_ok) too, and it never leads
  const cloud = sec('Cloud', [{ title: 'fn-a', tone: 'bad' }, { title: 'fn-b' }], { hide_ok: true })
  const red = logic.subPageTile({ sections: [cloud, machines, quiet] })
  assert.deepEqual([red.tone, red.big, red.note, red.lead], ['danger', 1, 'fn-a', 'Machines'])
  const warn = logic.subPageTile({ sections: [machines, sec('Disk', [{ title: 'disk at 85 %', tone: 'warn' }])] })
  assert.deepEqual([warn.tone, warn.big, warn.note, warn.warnIn], ['warning', 1, 'disk at 85 %', null])
  // several warnings say how many and where, not the title of the first log line
  const logs = sec('Logs (24 h)', [1, 2, 3, 4].map(n => ({ title: `host-${n} Journal`, tone: 'warn' })), { view: 'groups' })
  const many = logic.subPageTile({ sections: [machines, sec('Findings', [], { alarm: true }), logs] })
  assert.deepEqual([many.tone, many.big, many.note, many.warnIn], ['warning', 4, null, ['Logs (24 h)']])
  assert.equal(text.TABLES.en.subPageWarn(4, ['Logs (24 h)']), '4 warnings in Logs (24 h)')
  assert.equal(text.TABLES.de.subPageWarn(4, ['Logs (24 h)']), '4 Warnungen in Logs (24 h)')
  assert.match(read('views/nav.js'), /tile\.warnIn \? t\.subPageWarn\(tile\.big, tile\.warnIn\)/)
  // a source that could not be read says why, in red
  const broken = logic.subPageTile({ sections: [sec('Remotes', [], { status: 'error', reason: 'ssh failed' }), quiet] })
  assert.deepEqual([broken.tone, broken.error, broken.note], ['danger', true, 'ssh failed'])
  assert.equal(logic.subPageTile(null).tone, 'neutral')
})

test('logic: drawn sections filter by search, state, group and tags; a tag facet counts without its own choice', () => {
  const rows = [
    { title: 'fn-a', tone: null, group: 'Azure', tags: { Kind: 'Function App', State: 'running' } },
    { title: 'fn-b', tone: 'dim', group: 'Azure', tags: { Kind: 'Function App', State: 'stopped' } },
    { title: 'kv', tone: null, group: 'Azure', tags: { Kind: 'Key Vault', State: 'present', Region: 'westeurope' } },
    { title: 'other', tone: 'bad', group: 'CF' },
  ]
  assert.deepEqual(logic.filterRows(rows, { tags: { Kind: 'Function App' } }).map(r => r.title), ['fn-a', 'fn-b'])
  assert.deepEqual(logic.filterRows(rows, { tone: 'off' }).map(r => r.title), ['fn-b'])
  assert.deepEqual(logic.filterRows(rows, { q: 'stopped' }).map(r => r.title), ['fn-b'])     // tag values are searched
  assert.deepEqual(logic.filterRows(rows, { group: 'CF', tags: { Kind: null } }).map(r => r.title), ['other'])
  const f = logic.tagFacets(rows, { tags: { Kind: 'Key Vault' } })
  assert.deepEqual(f.map(x => x.key), ['Kind', 'State'])                    // Region has one value: no chips
  assert.deepEqual(f[0].values, [['Function App', 2], ['Key Vault', 1]])     // Kind counted without its own choice
  assert.deepEqual(f[1].values, [['present', 1], ['running', 0], ['stopped', 0]])
})

test('chat: a chat of today shows its time, an older one day and time', () => {
  const now = new Date(2026, 9, 10, 16, 0).getTime()
  assert.equal(logic.chatStamp(new Date(2026, 9, 10, 9, 5).getTime(), now, 'de'), '09:05')
  assert.equal(logic.chatStamp(new Date(2026, 9, 9, 14, 30).getTime(), now, 'de'), '9.10. 14:30')
  assert.equal(logic.chatStamp(new Date(2026, 9, 9, 14, 30).getTime(), now, 'en'), '10/9 14:30')
  assert.equal(logic.chatStamp(undefined, now, 'de'), '')
})

test('chat: no canned prompt buttons, the answer streams in, the chat is a page of its own', () => {
  const comp = readComponents()
  const de = text.TABLES.de
  for (const k of ['btnSort', 'btnPlan', 'btnEvening']) assert.equal(de[k], undefined)
  assert.ok(!/c\.ask\('(overview|plan_day|evening)'/.test(comp))
  assert.match(comp, /export const CHAT_PAGE = '@chat'/)
  assert.match(fs.readFileSync(path.join(WEB, 'api.js'), 'utf8'), /'quick_live'/)
  assert.equal(de.claudeAnswered('x'), 'Claude hat geantwortet auf «x»')
})

test('logic: groupRows keeps the order of first appearance, ungrouped rows last', () => {
  const g = logic.groupRows([{ title: 'a', group: 'x' }, { title: 'b' }, { title: 'c', group: 'y' }, { title: 'd', group: 'x' }])
  assert.deepEqual(g.map(x => [x.key, x.rows.map(r => r.title)]), [['x', ['a', 'd']], ['y', ['c']], ['', ['b']]])
})

test('logic: weekdayNames comes from the platform, Monday first, without a trailing dot', () => {
  assert.equal(logic.weekdayNames('de')[0], 'Mo')
  assert.equal(logic.weekdayNames('de')[6], 'So')
  assert.equal(logic.weekdayNames('en')[0], 'Mon')
})

test('no component file calls a logic.js export it forgot to import', () => {
  for (const file of COMPONENT_FILES) {
    const src = read(file)
    const imported = (src.match(/import \{([^}]*)\} from '(?:\.\.?\/)+logic\.js'/)?.[1] ?? '').split(',').map(x => x.trim()).filter(Boolean)
    const own = new Set([...src.matchAll(/function (\w+)/g)].map(m => m[1]))
    const missing = Object.keys(logic).filter(n => typeof logic[n] === 'function' && !imported.includes(n) && !own.has(n)
      && new RegExp(`[^.\\w]${n}\\(`).test(src))
    assert.deepEqual(missing, [], file)
  }
})

test('the components stand in files of a readable size: a small root, one file per area', () => {
  assert.ok(VIEW_FILES.length >= 8, `views/: ${VIEW_FILES.length} files`)
  assert.ok(read(COMPONENT_FILES[0]).split('\n').length <= 300, 'components.js holds only the root and the page router')
  for (const file of VIEW_FILES) assert.ok(read(file).split('\n').length <= 800, `${file}: ${read(file).split('\n').length} lines`)
})

test('every component file imports what it uses from the other files: no name only one file knows', () => {
  // the names every component file can reach: the top level of each, and what each imports from elsewhere
  const DECL = /^(?:export )?(?:async )?(?:function\*? |const |let |class )([A-Za-z_$][\w$]*)/gm
  const importsOf = src => new Set([...src.matchAll(/^import \{([\s\S]*?)\} from/gm)]
    .flatMap(m => m[1].split(',').map(x => x.trim().split(/\s+as\s+/).pop()).filter(Boolean)))
  const known = new Set()
  for (const f of COMPONENT_FILES) {
    const src = read(f)
    for (const m of src.matchAll(DECL)) known.add(m[1])
    for (const n of importsOf(src)) known.add(n)
  }
  for (const f of COMPONENT_FILES) {
    const src = read(f)
    // comments and re-exports name what they do not use
    const code = src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '').replace(/ \/\/ .*$/gm, '')
      .replace(/^export \{[^}]*\} from '[^']+'/gm, '')
    const own = new Set([...src.matchAll(DECL)].map(m => m[1]))
    const reach = importsOf(src)
    // a name the file declares itself further in (a parameter, a local const) is its own, not the other file's
    const local = n => new RegExp(`(?:const|let|var|function)\\s+${n}\\b|(?:const|let|var)\\s*[{[][^=]*\\b${n}\\b`).test(code)
    const missing = [...known].filter(n => !own.has(n) && !reach.has(n) && !local(n)
      && new RegExp(`(?<![\\w$.])${n.replace(/\$/g, '\\$')}(?![\\w$])`).test(code))
    assert.deepEqual(missing, [], f)
  }
})

test('jev is optional: the page loads without scripts/web/jev/, no tab, no call, no import while off', async () => {
  // a copy of the page without the Jev folder, imported as ES modules under node
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'bridge-cockpit-nojev-'))
  try {
    fs.cpSync(WEB, path.join(dir, 'web'), { recursive: true, filter: src => !src.startsWith(path.join(WEB, 'jev')) })
    fs.writeFileSync(path.join(dir, 'web', 'package.json'), '{"type":"module"}')
    const comp = await import(pathToFileURL(path.join(dir, 'web', 'components.js')).href)
    const pages = { model: { pages: [{ id: 'x' }] } }
    // the daily tabs first, then what stands behind More (Sessions, Workers, Agents, Check, Jev, pages with group more)
    assert.deepEqual(comp.pageOrder({ ...pages, jev: { enabled: false } }), ['@start', 'briefing', '@files', '@chat', 'x', '@sessions', '@workers', '@check', '@settings'])
    assert.ok(!comp.pageOrder({ ...pages }).includes('@jev'))                       // no jev state at all: off
    assert.ok(comp.pageOrder({ ...pages, jev: { enabled: true, ready: false } }).includes('@jev'))
    // the demo mode runs without the Jev files too, and shows Jev as off
    const mock = await import(pathToFileURL(path.join(dir, 'web', 'mock.js')).href)
    assert.deepEqual(mock.buildState().jev, { enabled: false, ready: false, reason: 'off' })
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
  const comp = readComponents()
  assert.doesNotMatch(comp, /^import[^\n]*jev\//m)                                  // never a static import
  assert.match(comp, /useJevPage\(!!\(s\.jev\?\.enabled && s\.jev\?\.ready\)\)/)    // loaded only when on and ready
  assert.match(comp, /\$\{s\.jev\?\.enabled && !workPageOf\(s\.model\?\.pages\)\?\.jev \? tab\(JEV_PAGE/)   // the tab only when on, and not folded into the work tab
  assert.doesNotMatch(read('index.html'), /jev/)
  // the page asks /api/jev only through jevRun (the Jev page), jevRank (the order of a work page), jevWork
  // (the Jev view of the work tab, the order of its work page), and Prio's flowPrioOrder (the kept or daily order)
  // and flowPrioRead (a read-in with Jev or Haiku)
  const app = read('app.js')
  assert.equal((app.match(/\/api\/jev/g) ?? []).length, 5)
  assert.match(app, /async flowPrioRead\(page, ranker\) \{[\s\S]{0,600}api\.post\('\/api\/jev\/rank', \{ page, force: true, ranker, rows/)
  assert.match(app, /jevWork: async[^\n]*\n\s*const res = await api\.post\('\/api\/jev\/rank', \{ page, force: !!force, daily: !force \}\)/)
  assert.match(app, /jevRun: \([^)]*\) => api\.post\('\/api\/jev\/run'/)
  assert.match(app, /const res = await api\.post\('\/api\/jev\/rank'/)
  // the order strip stands only where Jev is on and ready, and only it calls jevRank
  assert.match(comp, /page\.jev && !work && s\.jev\?\.enabled && s\.jev\?\.ready \? html`<\$\{WorkOrder\}/)
  assert.equal((comp.match(/\.jevRank\(/g) ?? []).length, 2)
  for (const name of ['app.js', 'components.js', 'api.js', 'logic.js', 'mock.js']) {
    assert.doesNotMatch(read(name).replace(/jevRun: \([^)]*\) => api\.post/, ''), /\.jevRun\(/, name)
  }
})

test('agents: the Agents tab only where the Bridge knows a peer, and a message only through agentSend', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'bridge-cockpit-agents-'))
  try {
    fs.cpSync(WEB, path.join(dir, 'web'), { recursive: true })
    fs.writeFileSync(path.join(dir, 'web', 'package.json'), '{"type":"module"}')
    const comp = await import(pathToFileURL(path.join(dir, 'web', 'components.js')).href)
    assert.ok(!comp.pageOrder({ agents: { peers: [] } }).includes('@agents'))
    assert.ok(!comp.pageOrder({}).includes('@agents'))
    assert.deepEqual(comp.pageOrder({ agents: { peers: [{ id: 'a' }] } }).slice(4, 7), ['@sessions', '@workers', '@agents'])
    assert.ok(comp.morePages({ agents: { peers: [{ id: 'a' }] } }).has('@agents'))
    // the Chat as cmux carries the agents as its A2A area: no tab of their own there (bridge_cockpit_chat_a2a.test.mjs)
    assert.ok(!comp.pageOrder({ agents: { peers: [{ id: 'a' }] }, rooms: { layout: 'workspaces' } }).includes('@agents'))
    assert.ok(comp.pageOrder({ agents: { peers: [{ id: 'a' }] }, rooms: { layout: 'classic' } }).includes('@agents'))
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
  // nothing sends on its own: a2a_ask appears once in app.js, inside agentSend, called only from the send box
  const app = read('app.js')
  assert.equal((app.match(/'a2a_ask'/g) ?? []).length, 1)
  assert.match(app, /agentSend: async \(peer, text, mode, conv\) => \{\n\s+const r = await act\('a2a_ask'/)
  assert.equal((readComponents().match(/c\.agentSend\(/g) ?? []).length, 1)
})

test('agents: a conversation is removed only on a second click and the page goes back to a new chat', () => {
  const app = read('app.js')
  assert.match(app, /agentForget: async conv => \{\n\s+const r = await act\('a2a_forget', \{ conv \}\)/)
  assert.match(app, /agentForget[\s\S]{0,200}agentConv: ui\.agentConv === conv \? null/)
  const page = readComponents().match(/function AgentsPage\(\{ s, c(?:, embedded = false)? \}\) \{[\s\S]*?\n\}/)[0]
  // the first click only arms the button, the second removes
  assert.match(page, /forgetArmed === conv\.id \? c\.agentForget\(conv\.id\) : setForgetArmed\(conv\.id\)/)
  assert.equal((read('text.js').match(/agentForgetSure:/g) ?? []).length, 2)
})

test('agents: a draft never travels to another agent, held answers show on the card', () => {
  const src = readComponents()
  const page = src.match(/function AgentsPage\(\{ s, c(?:, embedded = false)? \}\) \{[\s\S]*?\n\}/)[0]
  assert.match(page, /useEffect\(\(\) => \{[^}]*setText\(''\)[^}]*\}, \[peer\?\.id\]\)/)
  // the page's list and the Chat's A2A list count the held answers the same way
  assert.match(page, /held=\$\{heldOf\(convs, p\.id\)\}/)
  assert.match(src, /const heldOf = \(convs, id\) => convs\.filter\(x => x\.peer === id && !x\.running && x\.turns\.at\(-1\)\?\.waiting\)\.length/)
})

test('history: a close offers undo at once and later; a task comes back as it was or as still to be done', () => {
  const app = read('app.js')
  const comp = readComponents()
  assert.match(app, /if \(r\.undo\?\.length && r\.ok\) \{\s*pushNote\(\{[^}]*action: 'undo', undo: r\.undo \}/)
  // the toast restores the status the task had before the close (#384); older entries fall back to doing
  assert.match(app, /undo: async \(u, as = u\.args\?\.as \?\? 'doing'\) =>/)
  // the server's own note of the same text is often first: the undo must still reach the toast
  // (what the twin gives is logic.js giveTwin, tested in bridge_cockpit_toast_go.test.mjs)
  assert.match(app, /const twin = giveTwin\(s\.toasts, note\)/)
  // the history restores that status too, never a forced doing (the clicks: bridge_cockpit_render.test.mjs)
  const buttons = comp.match(/function UndoButtons\([\s\S]*?\n\}/)[0]
  assert.doesNotMatch(buttons, /c\.undo\(u, 'doing'\)/)
  assert.match(buttons, /c\.undo\(u\)/)
  assert.match(buttons, /c\.undo\(u, 'backlog'\)/)
  assert.match(comp, /s\.ui\.drawer === 'history' \? html`<\$\{HistoryDrawer\}/)
})

test('triage: a row finds its sorting by task or inbox id, filters count what each would show', () => {
  const map = { 'task:a': { verdict: 'close', doer: 'ai', effort: 'small' }, 'task:b': { verdict: 'continue', doer: 'you' },
    'inbox:x': { verdict: 'unclear', doer: 'either', effort: 'large' } }
  const rows = [{ task: 'a' }, { task: 'b' }, { inbox: 'x' }, { task: 'unsorted' }, { title: 'no key' }]
  assert.equal(logic.triageKey(rows[2]), 'inbox:x')
  assert.equal(logic.triageKey(rows[4]), null)
  // an inbox item that belongs to a task is sorted as the item, not as its task
  assert.equal(logic.triageKey({ inbox: 'x', task: 'a' }), 'inbox:x')
  assert.deepEqual(logic.triageCounts(rows, map), { all: 5, close: 1, ai: 1, you: 1, unclear: 2 })
  // a row that is neither task nor inbox item is never filtered away
  assert.deepEqual(rows.filter(r => logic.triageShows(r, map, 'unclear')).map(r => r.task ?? r.inbox ?? r.title),
    ['x', 'unsorted', 'no key'])
  assert.deepEqual(rows.filter(r => logic.triageShows(r, map, 'ai')).map(r => r.task ?? r.inbox ?? r.title), ['a', 'no key'])
  assert.equal(rows.every(r => logic.triageShows(r, map, 'all')), true)
  assert.deepEqual([logic.effortDots('small'), logic.effortDots('large'), logic.effortDots(null)], [1, 3, 0])
})

test('logic: a page item acts through the briefing row, else through one made from the item', () => {
  const own = { key: 'inbox:a', settle: ['done'] }
  const byKey = new Map([['inbox:a', own]])
  assert.equal(logic.actionRow({ inbox: 'a', title: 'x' }, byKey), own)
  assert.deepEqual(logic.actionRow({ inbox: 'b', title: 'y' }, byKey), { key: 'inbox:b', title: 'y', inbox_id: 'b', settle: ['done', 'not_doing'], runs: false })
  // an item that runs on (its lines name the day to look again) can open again
  assert.equal(logic.actionRow({ inbox: 'c', title: 'w', lines: [{ kind: 'look', text: '2026-10-19' }] }, byKey).runs, true)
  assert.equal(logic.taskLane({ state: 'review' }), 'review')
  assert.equal(logic.taskLane({ state: 'doing', lines: [{ kind: 'blocked', text: 'Ada' }] }), 'runs')
  assert.equal(logic.taskLane({ state: 'backlog' }), 'next')
  assert.equal(logic.taskLane({ state: 'doing' }), 'now')
  assert.equal(logic.actionRow({ task: 't', title: 'z' }, byKey).key, 'task:t')
  assert.equal(logic.actionRow({ title: 'none' }, byKey), null)
})

test('a command row with its own steps shows them as a two-click menu that acts through row_action', () => {
  const src = readComponents()
  const steps = src.match(/function RowSteps\(\{[\s\S]*?\n\}/)[0]
  assert.match(steps, /c\.act\('row_action', \{ page, section, index: it\.index, action \}\)/)
  assert.match(src, /it\.actions\?\.length && it\.row_id \? html`<\$\{RowSteps\}/)
})

test('GitHub work: an issue of yours no task tracks carries a chip and a figure that filters, in both languages', () => {
  for (const t of Object.values(text.TABLES)) {
    assert.ok(t.gh.figure.untasked && t.gh.figureTitle.untasked({ n: 2 }), 'figure label and title')
    assert.ok(t.gh.untaskedChip && t.gh.untaskedChipTitle, 'chip text and title')
  }
  const gh = read('views/github.js')
  assert.match(gh, /const LOUD = \{[^}]*\buntasked: '[a-z-]+'/)          // a reason to look: loud when not zero
  assert.match(gh, /g\.untasked \? html`<span class="ghl-chip ghl-chip-untasked" title=\$\{t\.gh\.untaskedChipTitle\}>\$\{t\.gh\.untaskedChip\}/)
  assert.match(read('style.css'), /\.ghl-chip-untasked \{[^}]*var\(--/)
  // the demo shows one: a row flagged untasked and a figure that counts it
  const mock = read('mock.js')
  assert.match(mock, /\{ id: 'untasked', n: 1 \}/)
  assert.match(mock, /flags: \[[^\]]*'untasked'[^\]]*\][\s\S]*?gh: \{[^\n]*untasked: true/)
  // and offers Make it a task there, as the server does; a row whose issue a task syncs does not
  assert.match(mock, /untasked: true[^\n]*\n\s*row_id: [^\n]*\{ id: 'adopt'/)
  assert.doesNotMatch(mock, /task: 'demo-task'[^\n]*\n\s*row_id: [^\n]*\{ id: 'adopt'/)
})

test('logic: the item drawer turns URLs in a detail into links, http and https only', () => {
  const parts = logic.linkParts('see https://example.org/a?b=1, then javascript:alert(1) and http://example.org/c.')
  assert.deepEqual(parts, [{ text: 'see ' }, { href: 'https://example.org/a?b=1', text: 'https://example.org/a?b=1' },
    { text: ', then javascript:alert(1) and ' }, { href: 'http://example.org/c', text: 'http://example.org/c' }, { text: '.' }])
  assert.deepEqual(logic.linkParts(''), [])
  assert.deepEqual(logic.linkParts(null), [])
})

test('logic: how an inbox item closes, in words, and its events newest first', () => {
  for (const t of Object.values(text.TABLES)) {
    const said = logic.probeText({ any: [{ gh_pr: 'org/repo#7', state: 'merged' }, { after: '2026-10-20' }] }, t)
    assert.match(said, /org\/repo#7/)
    assert.match(said, /20\.10\.2026|2026-10-20/)
    assert.ok(said.includes(t.probe.or), said)
    assert.match(logic.probeText({ all: [{ path_exists: 'a.md' }, { task_status: 'x', status: 'done' }] }, t), /a\.md[\s\S]*x/)
    assert.match(logic.probeText({ command: ['make', 'check'] }, t), /make check/)
    assert.match(logic.probeText({ gh_issue: 'o/r#3' }, t), /o\/r#3/)
    assert.match(logic.probeText({ unseen_for: { hours: 24 } }, t), /24/)
    assert.equal(logic.probeText(null, t), null)
    assert.equal(typeof logic.probeText({ weird: 1 }, t), 'string')
  }
  const ev = [{ at: '2026-10-09T09:11', verb: 'seen' }, { at: '2026-10-10T08:00', verb: 'note' }, { at: null, verb: 'x' }]
  assert.deepEqual(logic.newestFirst(ev).map(e => e.verb), ['note', 'seen', 'x'])
  assert.equal(ev[0].verb, 'seen')                                     // the input stays as it was
})

test('inbox and task rows open the item drawer on a click or Enter, never from a button inside the row', () => {
  const src = readComponents()
  const row = src.match(/function InfoRow\(\{[\s\S]*?\n\}/)[0]
  assert.match(row, /c\.openItem\(/)
  assert.match(row, /rowClickOpens\(e\)/)
  assert.match(row, /e\.key === 'Enter'/)
  assert.match(src, /function rowClickOpens\(e\) \{[\s\S]*?closest\('button, a, input, select, textarea, summary, label, \[role=menu\], \[role=menuitem\]'\)/)
  // the drawer reads only, through the two detail endpoints, and nothing in it starts a timer
  const drawer = src.match(/function ItemDrawer\(\{[\s\S]*?\n\}/)[0]
  assert.doesNotMatch(drawer, /setInterval|setTimeout/)
  assert.match(src, /s\.ui\.drawer === 'item' && s\.ui\.item \? html`<\$\{ItemDrawer\}/)
  const app = read('app.js')
  assert.match(app, /openItem\(/)
  assert.match(app, /closeItem\(/)
})

test('the page bar keeps the daily tabs in front and the rest behind More, in the order Alt counts', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'bridge-cockpit-more-'))
  try {
    fs.cpSync(WEB, path.join(dir, 'web'), { recursive: true })
    fs.writeFileSync(path.join(dir, 'web', 'package.json'), '{"type":"module"}')
    const comp = await import(pathToFileURL(path.join(dir, 'web', 'components.js')).href)
    const s = { model: { pages: [{ id: 'inbox' }, { id: 'llm', group: 'more' }, { id: 'tasks', group: 'main' }, { id: 'today', group: 'day' }] } }
    assert.deepEqual(comp.pageOrder(s), ['@start', 'briefing', '@files', '@chat', 'inbox', 'tasks', '@sessions', '@workers', '@check', 'llm', '@settings'])
    assert.deepEqual([...comp.morePages(s)], ['@sessions', '@workers', '@check', 'llm', '@settings'])
    // a page of group day has no tab: its sections stand under the day list of Today
    assert.ok(!comp.pageOrder(s).includes('today'))
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
  const comp = readComponents()
  // a tab's tooltip names the tab and its key, never the key alone
  assert.doesNotMatch(comp, /title=\$\{i >= 0 && i < 9 \? `Alt \$\{i \+ 1\}`/)
})

test('the day column: waiting tabs stand in the left column only where no tab column stands beside it', () => {
  const day = readComponents().match(/function DayColumn\([\s\S]*?\n\}/)[0]
  assert.match(day, /s\.layout === 'wide' \? null : html`<\$\{WaitingTabs\}/)
})

test('the chat decides per message: ask (read only) or solve it in a real Claude tab in cmux', () => {
  const foot = readComponents().match(/function ChatFoot\([\s\S]*?\n\}/)[0]
  // a new problem opens a tab at once, saying how the route chip chose it (audit only)
  assert.match(foot, /c\.act\('chat_tab', \{ text: v, routed \}\)/)
  // a chat goes on in a tab; an empty box adds no order (the server refused an empty text, the click came to nothing)
  assert.match(foot, /c\.act\('quick_handoff', \{ conv: conv\.id, to: 'tab', \.\.\.\(v \? \{ text: v \} : \{\}\) \}\)/)
  const box = readComponents().match(/function SendBox\([\s\S]*?\n\}/)[0]
  assert.match(box, /e\.metaKey \|\| e\.ctrlKey/)                                   // Cmd or Ctrl Enter takes the second way
  for (const lang of ['en', 'de']) {
    const t = text.TABLES[lang]
    for (const k of ['chatAsk', 'chatSolve', 'chatSolveTitle']) assert.ok(t[k], `${lang} ${k}`)
  }
})

test('every card and row of a page opens its details: tables, resource tiles, gauges, grouped rows', () => {
  const comp = readComponents()
  const app = read('app.js')
  assert.match(app, /openInfo\(it, page, section(, \{ beside = false, walk = null \} = \{\})?\) \{/)
  assert.match(comp, /s\.ui\.drawer === 'info' && s\.ui\.info \? html`<\$\{InfoDrawer\}/)
  for (const name of ['InfoRow', 'ResTile', 'GaugeTile', 'GroupsView']) {
    const body = comp.match(new RegExp(`function ${name}\\([\\s\\S]*?\\n\\}`))[0]
    assert.match(body, /c\.openInfo\(/, name)
  }
  const drawer = comp.match(/function InfoDrawer\([\s\S]*?\n\}/)[0]
  for (const part of ['RowSteps', 'StatusMenu', "c.ask('info'", 'Lines', 'MeterBar']) assert.ok(drawer.includes(part), part)
})

test('a worker schedule reads as words, not as RRULE or seconds', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const de = s => logic.scheduleText(s, 'de')
  assert.equal(de('every 300s'), 'alle 5 min')
  assert.equal(de('every 45s'), 'alle 45 s')
  assert.equal(de('every 7200s'), 'alle 2 h')
  assert.equal(de('continuous'), 'läuft dauernd')
  assert.equal(de('FREQ=DAILY at 07:00; FREQ=DAILY at 12:30'), 'täglich 07:00, 12:30')
  assert.equal(de('FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR at 08:00'), 'Mo bis Fr 08:00')
  assert.equal(de('FREQ=WEEKLY;BYDAY=SU at 10:00'), 'So 10:00')
  assert.equal(de('FREQ=WEEKLY;BYDAY=MO,WE at 09:00'), 'Mo, Mi 09:00')
  assert.equal(de('2 path(s) watched'), 'beobachtet 2 Pfade')
  assert.equal(de('something new'), 'something new')
  assert.equal(logic.scheduleText('every 300s', 'en'), 'every 5 min')
  assert.equal(logic.scheduleText('FREQ=DAILY at 07:00', 'en'), 'daily 07:00')
})

test('a worker day note reads as words, the last run in local time', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const de = s => logic.dayNoteText(s, 'de')
  assert.equal(de('nothing says this schedule is behind'), 'im Takt')
  assert.equal(de('nothing says this schedule is behind; last run 08:00 local (2026-10-12T06:00:04Z)'), 'im Takt · zuletzt 08:00')
  const iso = '2026-10-13T04:34:59Z'
  const local = new Date(iso).toLocaleTimeString('de', { hour: '2-digit', minute: '2-digit' })
  assert.equal(de(`last run ${iso}, not placed on the axis: the declaration states no time zone, and the stamp is UTC`), `zuletzt ${local}`)
  assert.equal(de('nothing here can judge this schedule'), 'Takt nicht prüfbar')
  assert.equal(de('fires when a path changes, so it has no place on a clock'), 'reagiert auf Dateiänderungen')
  assert.equal(de(''), '')
})

test('a row detail line names kind and gate in words, never the machine value', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const t = text.TABLES.de
  assert.equal(logic.detailText('finding · your-yes', t), 'Befund · braucht dein Ja')
  assert.equal(logic.detailText('question · free', t), 'Frage · darf allein')
  assert.equal(logic.detailText('P1 · Bridge', t), 'P1 · Bridge')
  assert.equal(logic.detailText('', t), '')
})

test('the status list: a failed source is loud with its reason, a skipped one waits for the full pass, a count is no alarm', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const rows = [
    { title: 'quiet', count: 0, probe: false, state: 'ok' },
    { title: 'broken', count: 0, probe: false, state: 'error', reason: 'boom' },
    { title: 'later', count: 0, probe: false, state: 'skipped', left_out: true },
    { title: 'probe', count: 2, probe: true, state: 'ok' },
    { title: 'counted', count: 5, probe: false, state: 'ok' },
    // a source that cannot run here never comes with the full pass: loud, with its reason (18.10.)
    { title: 'no tool', count: 0, probe: false, state: 'skipped', reason: 'icalBuddy not installed' },
  ]
  const { loud, quiet } = logic.statusSplit(rows)
  assert.deepEqual(loud.map(x => [x.title, x.tone]), [['broken', 'danger'], ['probe', 'warning'], ['no tool', 'warning'], ['counted', 'info']])
  assert.deepEqual(quiet.map(x => [x.title, x.tone]), [['quiet', 'success'], ['later', 'neutral']])
})

test('the briefing headline counts what the Briefing tab counts, the header does not repeat it', () => {
  const comp = readComponents()
  const header = comp.match(/function Header\([\s\S]*?\n\}/)[0]
  assert.doesNotMatch(header, /m\?\.headline/)
  // (the middle's headline, the server's count and its rest, is a render test: "Work under an area filter")
})

test('the agent tab column stands only where work is handed to the AI: the work tab and the chat', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  for (const p of ['@start', '@sessions', '@workers', '@check', '@agents', 'calendar', 'github', 'ops', undefined])
    assert.equal(logic.railShown(p), false, String(p))
  for (const p of ['briefing', '@chat']) assert.equal(logic.railShown(p), true, p)
  assert.equal(logic.railShown('@chat', 'workspaces'), false)          // the chat as cmux holds the tabs itself
  assert.equal(logic.railShown('briefing', 'workspaces'), true)
  // hidden by the person it stands nowhere, the header's Tabs button takes over
  for (const p of ['briefing', '@chat']) assert.equal(logic.railShown(p, 'classic', true), false, p)
})

test('a slim tab card offers one next step: answer, go on, close, else go to the tab', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const all = () => true
  assert.deepEqual(logic.tabNextStep({ state: 'needs-you' }, all), ['yes', 'no'])
  // round 6d: a tab that neither works nor asks offers its close beside going on (or going to it at its shell)
  assert.deepEqual(logic.tabNextStep({ state: 'waiting' }, all), ['go_on', 'close'])
  assert.deepEqual(logic.tabNextStep({ state: 'waiting', ask: { text: 'Go on?' } }, all), ['go_on'])
  assert.deepEqual(logic.tabNextStep({ state: 'shell' }, all), ['jump', 'close'])
  // every waiting tab has its last words read off the screen: only a question, options or a draft ask (the quiet
  // rule of model.py is_idle), the last words of a tab that finished ask nothing (28.10.: no close anywhere live)
  const said = { text: 'Done, the report is filed.', options: [], yes_no: false, draft: false }
  assert.deepEqual(logic.tabNextStep({ state: 'waiting', ask: said }, all), ['go_on', 'close'])
  assert.deepEqual(logic.tabNextStep({ state: 'waiting', ask: { ...said, yes_no: true } }, all), ['go_on'])
  // go on types words, refused by the server while the input line holds text: the tab itself is the next step
  assert.deepEqual(logic.tabNextStep({ state: 'waiting', ask: { ...said, draft: true } }, all), ['jump'])
  assert.deepEqual(logic.tabNextStep({ state: 'waiting', ask: { ...said, options: [{ n: 1, label: 'Yes' }] } }, all), ['go_on'])
  assert.deepEqual(logic.tabNextStep({ state: 'waiting', filed_by: 'x' }, all), ['close'])
  assert.deepEqual(logic.tabNextStep({ state: 'working' }, all), ['jump'])
  assert.deepEqual(logic.tabNextStep({ state: 'waiting', is_control: true }, all), ['jump'])
  // without the rights for a step the card falls back to viewing the screen, and with none to nothing
  assert.deepEqual(logic.tabNextStep({ state: 'needs-you' }, k => k === 'screen'), ['view'])
  assert.deepEqual(logic.tabNextStep({ state: 'working' }, () => false), [])
})

test('the agent tab column shows slim cards that open to every control', () => {
  const comp = readComponents()
  assert.match(comp.match(/function TabCard\([\s\S]*?\n\}/)[0], /tab\.settled/)
  const col = comp.match(/function TabsColumn\([\s\S]*?\n\}/)[0]
  assert.match(col, /<\$\{TabCard\}[^>]*slim/)
  const card = comp.match(/function TabCard\([\s\S]*?\n\}/)[0]
  assert.match(card, /aria-expanded/)
  // the buttons of the slim TabControls are rendered in bridge_cockpit_render.test.mjs
})

test('a tab preview is plain text: no code fences, no runs of blanks', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  assert.equal(logic.previewText('``` 2 for you today\n\n  free'), '2 for you today free')
  assert.equal(logic.previewText('❯ ─── ok'), 'ok')
})

test('small words: today instead of 0 days, one step in the singular', () => {
  const de = text.TABLES.de
  assert.equal(de.rvDays(0), 'heute')
  assert.equal(de.rvDays(1), '1 Tag')
  assert.equal(de.rvDays(4), '4 Tage')
  assert.equal(de.chip({ kind: 'steps', count: 1 }), '1 Schritt offen')
  assert.equal(de.chip({ kind: 'steps', count: 3 }), '3 Schritte offen')
})

test('token counts read short: thousands and millions in the page language', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  assert.equal(logic.tokenText(0, 'de'), '0')
  assert.equal(logic.tokenText(950, 'de'), '950')
  assert.equal(logic.tokenText(340_400, 'de'), '340 Tsd.')
  assert.equal(logic.tokenText(1_234_567, 'de'), '1,2 Mio.')
  assert.equal(logic.tokenText(1_234_567, 'en'), '1.2M')
  assert.equal(logic.tokenText(12_000, 'en'), '12k')
  assert.equal(logic.tokenText(1_564_000_000, 'de'), '1,6 Mrd.')
  assert.equal(logic.tokenText(1_564_000_000, 'en'), '1.6B')
  assert.equal(logic.tokenText(51_200_000, 'de'), '51 Mio.')
})

test('an overview tile sums up its section: count, the loudest tone, the first loud row, a peak gauge', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const quiet = logic.sectionTile({ id: 'm', title: 'Maschinen', count: 3, total: 22, items: [{ title: 'a' }, { title: 'b', tone: 'dim' }] })
  assert.deepEqual(quiet, { count: 22, loud: 0, tone: 'neutral', note: null, peak: null, counts: null, state: 'ok' })
  const probes = logic.sectionTile({ id: 'p', alarm: true, count: 2, items: [{ title: 'Karte weg', tone: 'bad' }, { title: 'x', tone: 'warn' }] })
  assert.equal(probes.tone, 'danger')
  assert.equal(probes.loud, 2)
  assert.equal(probes.note, 'Karte weg')
  assert.equal(logic.sectionTile({ id: 'p', alarm: true, count: 0, items: [] }).tone, 'success')
  // a gauge row carries its value in the title too ("Woche: 17 %"); the tile names the gauge once
  const gauges = logic.sectionTile({ id: 'g', count: 2, items: [{ title: 'Woche: 17 %', meter: { value: 17, max: 100, warn: 80, bad: 95 } },
    { title: 'Sitzung', meter: { value: 3, max: 100, warn: 80, bad: 95 } }] })
  assert.deepEqual(gauges.peak, { title: 'Woche', percent: 17 })
  assert.equal(gauges.tone, 'success')
  const high = logic.sectionTile({ id: 'g', count: 1, items: [{ title: 'Woche', meter: { value: 85, max: 100, warn: 80, bad: 95 } }] })
  assert.equal(high.tone, 'warning')
  // a gauge without limits is a count (workers fine, machines online): no peak, higher is not worse
  const plain = logic.sectionTile({ id: 'o', count: 2, items: [{ title: 'Worker', meter: { value: 63, max: 90 } }, { title: 'Online', meter: { value: 1, max: 1 } }] })
  assert.equal(plain.peak, null)
  assert.deepEqual(plain.counts, [{ title: 'Worker', value: 63, max: 90 }, { title: 'Online', value: 1, max: 1 }])
  assert.equal(plain.tone, 'neutral')
  assert.equal(logic.sectionTile({ id: 'e', status: 'error', reason: 'x', items: [] }).state, 'error')
  assert.equal(logic.sectionTile({ id: 'e', status: 'error', reason: 'x', items: [] }).tone, 'danger')
  assert.equal(logic.sectionTile({ id: 's', status: 'skipped', items: [] }).state, 'skipped')
})

test('the week of tokens as bars (stackBars, the one the costs page draws): each day split by source, scaled to the largest day', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const src = (session, subagent, worker) => ({ session: { output: session }, subagent: { output: subagent }, worker: { output: worker } })
  const usage = { days: [{ day: '2026-10-12', output: 300, sources: src(200, 100, 0) }, { day: '2026-10-13', output: 150, sources: src(0, 0, 150) }] }
  const bars = logic.stackBars(usage.days, d => logic.usageParts(d, 'source'), { order: logic.USAGE_SOURCES })
  assert.equal(bars.max, 300)
  assert.deepEqual(bars.days[0].parts.map(p => [p.key, p.value]), [['session', 200], ['subagent', 100]])
  assert.deepEqual(bars.days[1].parts.map(p => [p.key, p.frac]), [['worker', 0.5]])
  // today against the usual day: the mean of the earlier days that had any use
  assert.deepEqual(logic.usageToday(usage), { today: 150, usual: 300 })
  assert.deepEqual(logic.usageToday({ days: [] }), { today: 0, usual: null })
})

test('the words of the overview page exist in both languages', () => {
  for (const lang of ['de', 'en']) {
    const t = text.TABLES[lang]
    for (const k of ['usageTitle', 'usageWhere', 'usageSource', 'usageOutlier', 'usageUsual', 'usageLoading', 'usageNone',
      'usageModels', 'usageProjects', 'usageInput', 'overviewWorkers', 'workersOnHost', 'workersOpen']) {
      assert.ok(t[k], `${lang}.${k}`)
    }
  }
})

test('a work page in the order of Jev: ranked rows first, each with its label, the rest after it', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const kinds = { inbox: 'Posteingang', tasks: 'Aufgabe', workplace: 'Arbeitsplatz' }
  const sections = [
    { id: 'inbox', kind: 'inbox', title: 'Wartet auf dich', items: [{ index: 0, title: 'A', inbox: 'a' }, { index: 1, title: 'B', inbox: 'b' }] },
    { id: 'ideen', kind: 'inbox', title: 'Ideen (Telegram fragt)', items: [{ index: 0, title: 'I', inbox: 'i' }] },
    { id: 'tasks', kind: 'tasks', title: 'Aufgaben', items: [{ index: 0, title: 'T', task: 't' }] },
    { id: 'bewerbungen', kind: 'command', title: 'Bewerbungen', items: [{ index: 0, title: 'Firma' }] },
    { id: 'workplace', kind: 'workplace', title: 'Arbeitsplatz heute', items: [{ index: 0, title: 'T', task: 't' }] },
  ]
  assert.equal(logic.workLabel(sections[0], kinds), 'Posteingang')
  assert.equal(logic.workLabel(sections[1], kinds), 'Ideen')
  assert.equal(logic.workLabel(sections[3], kinds), 'Bewerbungen')
  const order = { items: [{ key: 'task:t', rank: 1, urgency: 1, impact: 0.667, effort: 0.333, only_me: 0.9 }, { key: 'inbox:b', rank: 2 }] }
  const list = logic.jevList(sections, order, kinds)
  assert.deepEqual(list.ranked.map(r => [r.it.title, r.section, r.label, r.rank]), [['T', 'tasks', 'Aufgabe', 1], ['B', 'inbox', 'Posteingang', 2]])
  assert.deepEqual(list.ranked[0].judge, { urgency: 3, impact: 2, effort: 1, onlyMe: true })
  // the rest keeps the page order; a row standing in two sections (workplace and tasks) shows once
  assert.deepEqual(list.rest.map(r => [r.it.title, r.label]), [['A', 'Posteingang'], ['I', 'Ideen'], ['Firma', 'Bewerbungen']])
  assert.deepEqual(logic.jevList(sections, null, kinds).ranked, [])
})

test('a page of group work folds into the work tab, and with it the Jev tab', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'bridge-cockpit-work-'))
  try {
    fs.cpSync(WEB, path.join(dir, 'web'), { recursive: true })
    fs.writeFileSync(path.join(dir, 'web', 'package.json'), '{"type":"module"}')
    const comp = await import(pathToFileURL(path.join(dir, 'web', 'components.js')).href)
    const pages = [{ id: 'work', title: 'Work', group: 'work', jev: true }, { id: 'ops' }]
    const s = { model: { pages }, jev: { enabled: true, ready: true } }
    // no tab for the work page and none for Jev: both are views of the one work tab
    assert.deepEqual(comp.pageOrder(s), ['@start', 'briefing', '@files', '@chat', 'ops', '@sessions', '@workers', '@check', '@settings'])
    // without a work page the Jev tab stays where it was
    assert.ok(comp.pageOrder({ model: { pages: [{ id: 'ops' }] }, jev: { enabled: true } }).includes('@jev'))
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

test('the work tab opens on what is due and switches to by source and by Jev', () => {
  const work = { id: 'work', group: 'work', jev: true }
  assert.equal(logic.workPageOf([{ id: 'ops' }, work]), work)
  assert.equal(logic.workPageOf([{ id: 'ops' }]), null)
  const ready = { enabled: true, ready: true }
  // the files are a tab of their own beside it (round 6c)
  assert.deepEqual(logic.workViews(work, ready), ['due', 'area', 'jev'])
  assert.deepEqual(logic.workViews(work, { enabled: false }), ['due', 'area'])
  assert.deepEqual(logic.workViews({ ...work, jev: false }, ready), ['due', 'area'])
  assert.deepEqual(logic.workViews(null, ready), ['due'])
  // a remembered view the tab cannot show falls back to what is due, the default
  assert.equal(logic.workViewOf('jev', work, ready), 'jev')
  assert.equal(logic.workViewOf('jev', work, { enabled: false }), 'due')
  assert.equal(logic.workViewOf('area', null, ready), 'due')
  assert.equal(logic.workViewOf(undefined, work, ready), 'due')
})

test('with a work tab the day stands in the middle of Due, and on Start in the bridge and tiles views', () => {
  const comp = readComponents()
  // one component holds the day: dates, status, clear and hygiene, the workplace, the pages of group day
  const day = comp.slice(comp.indexOf('function DayView('), comp.indexOf('function StatusList('))
  assert.match(day, /m\.agenda/)
  assert.match(day, /<\$\{StatusList\} rows=\$\{m\.status\}/)
  assert.match(day, /p\.group === 'day'/)
  // Start shows it where a work page exists and the shelf is chosen, as a shelf of its own, in both start page styles;
  // the pages of group day follow the work page alone, they have no other place without Due
  const home = comp.slice(comp.indexOf('function HomePage('), comp.indexOf('function HomePage(') + 9000)
  assert.equal((home.match(/\$\{daily\}/g) ?? []).length, 2)
  assert.match(home, /const withDay = !!workPageOf\(s\.model\?\.pages\)/)
  assert.match(home, /const daily = withDay && on\.has\('s:day'\) \? html`<\$\{HomeShelf\} id="home-day" title=\$\{h\.dayTitle\}/)
  assert.match(home, /const diary = withDay \? html`<\$\{DayPages\}/)
  // there it looks like the other shelves: one card per block; on the stage above the project chips, which do not filter it
  const cards = day.slice(day.indexOf('if (cards)'), day.indexOf('const [agenda, status'))
  assert.match(cards, /class=\$\{`hcard day-card day-\$\{b\.id\}`\}/)
  // (the order day, areas, chips is a render test in bridge_cockpit_render.test.mjs)
  // what happened today is long and read last: on Start a shelf of its own at the end, not one of the day cards
  assert.doesNotMatch(cards, /DayPages/)
  assert.match(day.slice(day.indexOf('const [agenda, status')), /<\$\{DayPages\} s=\$\{s\} c=\$\{c\} \/>/)
  assert.equal((home.match(/\$\{shelves\}\s*\$\{diary\}/g) ?? []).length, 2)
  // the shelf does not repeat the title of the card on the stage
  assert.notEqual(text.TABLES.de.home.dayTitle, text.TABLES.de.overviewTitle)
  assert.ok(text.TABLES.en.home.dayTitle)
  // (that the middle of Due shows the day, with or without a work page, is a render test)
})

test('the words of the Jev order exist in both languages', () => {
  for (const lang of ['de', 'en']) {
    const t = text.TABLES[lang]
    assert.ok(t.workOrder, `${lang}.workOrder`)
    for (const k of ['label', 'byArea', 'byJev', 'run', 'rerun', 'running', 'never', 'last', 'left', 'rest', 'what', 'judge', 'kinds', 'failed']) {
      assert.ok(t.workOrder[k], `${lang}.workOrder.${k}`)
    }
  }
})

test('a page with inbox and task rows filters by kind: one chip per label with its count, empty ones left out', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const kinds = { inbox: 'Posteingang', tasks: 'Aufgabe', workplace: 'Arbeitsplatz' }
  const sections = [
    { id: 'inbox', kind: 'inbox', title: 'Wartet auf dich', total: 37, items: [{ inbox: 'a' }] },
    { id: 'ideen', kind: 'inbox', title: 'Ideen (Telegram)', total: 1, items: [{ inbox: 'i' }] },
    { id: 'debrief', kind: 'command', title: 'Offene Debrief-Punkte', total: 0, items: [] },
    { id: 'tasks', kind: 'tasks', title: 'Aufgaben', total: 9, items: [{ task: 't' }] },
  ]
  assert.deepEqual(logic.workKinds(sections, kinds), [
    { label: 'Posteingang', n: 37, sections: ['inbox'] }, { label: 'Ideen', n: 1, sections: ['ideen'] },
    { label: 'Aufgabe', n: 9, sections: ['tasks'] }])
  // only where inbox and task rows stand together
  assert.deepEqual(logic.workKinds(sections.slice(0, 2), kinds), [])
})

test('the task check lives on the page where inbox and tasks stand together, under the tasks label', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const kinds = { inbox: 'Posteingang', tasks: 'Aufgabe' }
  const work = { id: 'arbeit', sections: [{ id: 'inbox', kind: 'inbox', total: 3 }, { id: 'tasks', kind: 'tasks', total: 2 }] }
  const apart = [{ id: 'inbox', sections: [{ id: 'inbox', kind: 'inbox', total: 3 }] }, { id: 'tasks', sections: [{ id: 'tasks', kind: 'tasks', total: 2 }] }]
  assert.deepEqual(logic.reviewHome([{ id: 'x', sections: [] }, work], kinds), { page: 'arbeit', label: 'Aufgabe' })
  assert.equal(logic.reviewHome(apart, kinds), null)      // apart, the check keeps its own tab
  assert.equal(logic.reviewHome(undefined, kinds), null)
})

test('a tab offers only what the terminal driver serves; before the driver answered, everything shows', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  assert.equal(logic.canTab({ driver: { caps: null } }, 'key'), true)
  assert.equal(logic.canTab({}, 'focus'), true)
  assert.equal(logic.canTab({ driver: { caps: ['tabs', 'send', 'focus'] } }, 'focus'), true)
  assert.equal(logic.canTab({ driver: { caps: ['tabs', 'send', 'focus'] } }, 'screen'), false)
  assert.equal(logic.canTab({ driver: { caps: [] } }, 'key'), false)
})

test('the tmux driver counts as a driver: no cmux banner, Start control offered, no text names cmux', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const TMUX = ['tabs', 'sessions', 'open', 'launch', 'send', 'rename', 'control', 'caps', 'focus', 'key', 'screen', 'close']
  // the banner says no driver lists the tabs: not with tmux, not while the driver has not answered yet
  assert.equal(logic.noTabDriver({ cmux: { ok: false, error: 'cmux CLI not found' }, driver: { caps: TMUX } }), false)
  assert.equal(logic.noTabDriver({ cmux: { ok: true }, driver: { caps: [] } }), false)
  assert.equal(logic.noTabDriver({ cmux: { ok: false }, driver: { caps: null } }), false)
  assert.equal(logic.noTabDriver({ cmux: { ok: false }, driver: { caps: [] } }), true)
  const tabs = read('views/tabs.js')
  assert.match(tabs, /\$\{noTabDriver\(s\) \? html`<p class="banner">/)
  assert.doesNotMatch(tabs, /\$\{!s\.cmux\?\.ok \? html`<p class="banner">/)
  // Start control asks the driver for a control tab: tmux can, without cmux
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'bridge-cockpit-control-'))
  try {
    fs.cpSync(WEB, path.join(dir, 'web'), { recursive: true })
    fs.writeFileSync(path.join(dir, 'web', 'package.json'), '{"type":"module"}')
    const header = await import(pathToFileURL(path.join(dir, 'web', 'views', 'header.js')).href)
    const relay = { enabled: true, online: false, reason: 'no_control' }
    assert.equal(header.canStartControl({ relay, cmux: { ok: false }, driver: { caps: TMUX } }), true)
    assert.equal(header.canStartControl({ relay: { ...relay, reason: 'no_heartbeat' }, cmux: { ok: false }, driver: { caps: TMUX } }), true)
    assert.equal(header.canStartControl({ relay, cmux: { ok: true }, driver: { caps: [] } }), false)    // no driver: nothing to start in
    assert.equal(header.canStartControl({ relay: { ...relay, online: true }, cmux: { ok: false }, driver: { caps: TMUX } }), false)
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
  // the texts of tabs and sessions name no driver; cmux stays in the texts of its own features
  const CMUX_ONLY = new Set(['errors.cmux_unavailable'])
  for (const lang of [text.TABLES.en, text.TABLES.de]) {
    for (const [at, value] of leaves(lang)) {
      if (CMUX_ONLY.has(at)) continue
      assert.doesNotMatch(String(value), /cmux/i, at)
    }
  }
})

test('the start page reckons a quota per day and where it ends at the reset', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  // a week with 19 % used after 24.5 % of it: 11.1 a day against a budget of 14.3, 77.6 at the reset
  const week = logic.meterPace({ value: 19, max: 100, elapsed: 0.245, window_h: 168 })
  assert.equal(week.perDay.toFixed(1), '11.1')
  assert.equal(week.budget.toFixed(1), '14.3')
  assert.equal(week.projected.toFixed(1), '77.6')
  assert.equal(week.over, false)
  assert.equal(logic.meterPace({ value: 40, max: 100, elapsed: 0.25, window_h: 168 }).over, true)
  // a window shorter than a day has no share per day, only the projection
  const session = logic.meterPace({ value: 30, max: 100, elapsed: 0.5, window_h: 5 })
  assert.equal(session.perDay, null)
  assert.equal(session.projected, 60)
  // too early in the window, or no window at all: nothing to reckon
  assert.equal(logic.meterPace({ value: 1, max: 100, elapsed: 0.01, window_h: 168 }), null)
  assert.equal(logic.meterPace({ value: 5, max: 100, elapsed: null }), null)
})

test('the start page offers every tile to choose, and without a choice only a lean default', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const model = { pages: [
    { id: 'dates', title: 'Dates', badge: { kind: 'count', n: 4 }, sections: [{ id: 'cal', kind: 'calendar', items: [] }] },
    { id: 'work', title: 'Work', badge: { kind: 'count', n: 9 }, sections: [{ id: 'tasks', kind: 'tasks', items: [] }] },
    { id: 'ops', title: 'Ops', sections: [{ id: 'quota', kind: 'command', items: [
      { title: 'Session (5 h): 3 %', meter: { value: 3, max: 100, unit: '%', window_h: 5 } },
      { title: 'Week, all models: 19 %', meter: { value: 19, max: 100, unit: '%', window_h: 168 } },
      { title: 'Cost', meter: { value: 4, unit: '$' } }] }] }] }
  assert.equal(logic.tileSlug('Week, all Modelle: Ä'), 'week-all-modelle-a')
  const ids = logic.homeCatalog(model).map(x => x.id)
  assert.deepEqual(ids, ['q:quota:session-5-h', 'q:quota:week-all-models', 'c:waiting', 'c:returns', 'c:tabs', 'c:agents', 'c:workers', 'c:next', 'c:done',
    'p:dates', 'p:work', 'p:ops', 's:day', 's:areas', 's:focus', 's:returns', 's:pinned', 's:continue', 's:waiting', 's:tasks', 's:starts',
    'o:today', 'o:preview', 'o:trend', 'o:title', 'o:project', 'o:pulse', 'o:stage', 'o:classic', 'o:list', 'o:focusview', 'k:scan', 'k:brief',
    'd:waiting', 'd:guide', 'd:tabs', 'd:day'])
  // a Bridge without a worker view offers no Workers station: it would lead to a tab that is not there
  assert.equal(logic.homeCatalog(model, { workers: false }).some(x => x.id === 'c:workers'), false)
  // no choice yet: the weekly quota, what waits on you, the next date, the work page, every shelf and option
  assert.deepEqual(logic.homeChosen(model, null),
    ['q:quota:week-all-models', 'c:waiting', 'c:returns', 'c:agents', 'c:workers', 'c:next', 'p:work', 's:day', 's:areas', 's:focus', 's:returns', 's:continue',
      's:waiting', 's:tasks', 's:starts', 'o:today', 'o:preview', 'o:trend', 'o:title', 'o:project', 'o:pulse', 'o:stage', 'k:scan'])
  // a choice keeps its order, an empty one too; what the chooser had offered is never added back
  const all = ids
  assert.deepEqual(logic.homeChosen(model, { tiles: ['p:work', 'p:dates'], seen: all }), ['p:work', 'p:dates'])
  assert.deepEqual(logic.homeChosen(model, { tiles: [], seen: all }), [])
  // a tile the chooser did not offer yet comes with its default, at the end
  assert.deepEqual(logic.homeChosen(model, { tiles: ['p:dates'], seen: all.filter(x => x !== 'c:next') }), ['p:dates', 'c:next'])
  // ids of tiles that no longer exist are dropped
  assert.deepEqual(logic.homeChosen(model, { tiles: ['p:gone', 'p:dates'], seen: all }), ['p:dates'])
  // a station moves past the next station, whatever stands between them in the list
  const list = ['c:a', 's:x', 'c:b', 'o:y', 'c:c']
  const among = id => id.startsWith('c:')
  assert.deepEqual(logic.moveAmong(list, among, 'c:b', -1), ['c:b', 's:x', 'c:a', 'o:y', 'c:c'])
  assert.deepEqual(logic.moveAmong(list, among, 'c:b', 1), ['c:a', 's:x', 'c:c', 'o:y', 'c:b'])
  assert.deepEqual(logic.moveAmong(list, among, 'c:a', -1), list)
  assert.deepEqual(logic.moveAmong(list, among, 's:x', 1), list)
  // dropped on another station it takes that one's place, the ones between move by one
  assert.deepEqual(logic.dropAmong(list, among, 'c:c', 'c:a'), ['c:c', 's:x', 'c:a', 'o:y', 'c:b'])
  assert.deepEqual(logic.dropAmong(list, among, 'c:a', 'c:c'), ['c:b', 's:x', 'c:c', 'o:y', 'c:a'])
  assert.deepEqual(logic.dropAmong(list, among, 'c:a', 'c:a'), list)
  assert.deepEqual(logic.dropAmong(list, among, 'c:a', 'c:gone'), list)
})

test('the start page picks one next step, the next date, and counts by project', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const rowNow = { key: 'inbox:1', title: 'Answer' }
  const task = { key: 'task:a', task: 'a', priority: 'P1', title: 'A' }
  const model = { sections: [{ id: 'now', rows: [rowNow] }, { id: 'work', rows: [{ key: 'task:b', task: 'b', priority: 'P3' }, task] }] }
  const tabs = [{ ref: 'c', state: 'needs-you', is_control: true }, { ref: 't', state: 'waiting' }]
  assert.equal(logic.focusPick(tabs, model).row, rowNow)                       // what waits on you first
  const asking = [...tabs, { ref: 'n', state: 'needs-you', name: 'x' }]
  assert.equal(logic.focusPick(asking, model).tab.ref, 'n')                     // a tab that asks you beats it
  assert.equal(logic.focusPick([], { sections: [{ id: 'now', rows: [] }, model.sections[1]] }).row, task)   // else the first P0/P1 task
  assert.equal(logic.focusPick([], { sections: [] }), null)
  const now = Date.parse('2026-10-13T20:00')
  const pages = [{ id: 'dates', sections: [{ id: 'cal', kind: 'calendar', items: [
    { title: 'Past', at: '2026-10-13T09:00' }, { title: 'Weekly', at: '2026-10-14T18:00' }, { title: 'Soon', at: '2026-10-13T21:30' },
    { title: 'No time' }] }] }]
  const next = logic.nextEvent({ pages }, now)
  assert.equal(next.it.title, 'Soon')
  assert.equal(next.ms - now, 90 * 60000)
  assert.equal(logic.nextEvent({ pages: [] }, now), null)
  // every coming event in time order, for the list beside an opened one
  assert.deepEqual(logic.upcomingEvents({ pages }, now).map(x => x.it.title), ['Soon', 'Weekly'])
  assert.deepEqual(logic.upcomingEvents({ pages }, now, 1).map(x => x.it.title), ['Soon'])
  assert.equal(logic.untilText(90 * 60000), '1 h 30 min')
  assert.equal(logic.untilText(25 * 60000), '25 min')
  assert.equal(logic.untilText(26 * 3600000), '1 d 2 h')
  // a page's items in a project, by mark or area
  assert.equal(logic.countInProject([{ mark: { label: 'ACME' } }, { area: 'acme' }, { mark: null }], 'ACME'), 2)
})

test('the bridge stage lays its stations around the core and draws the same dust every time', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const spots = logic.stageSpots(6)
  assert.equal(spots.length, 6)
  for (const p of spots) {
    assert.ok(p.x > 40 && p.x < logic.STAGE.w - 40 && p.y > 40 && p.y < logic.STAGE.h - 40, `inside the stage: ${p.x},${p.y}`)
    // every link leaves the core at its rim and bends
    assert.ok(Math.hypot(p.from.x - logic.STAGE.cx, (p.from.y - logic.STAGE.cy) / logic.STAGE.squash) > 100)
    assert.match(p.path, /^M[\d.]+ [\d.]+ Q[\d.]+ [\d.]+ [\d.]+ [\d.]+$/)
  }
  // no two stations on top of each other
  for (let i = 0; i < spots.length; i++) for (let j = i + 1; j < spots.length; j++) {
    assert.ok(Math.hypot(spots[i].x - spots[j].x, spots[i].y - spots[j].y) > 110)
  }
  assert.equal(logic.stageSpots(0).length, 0)
  assert.equal(logic.stageSpots(20).length, 14)              // at most fourteen stations
  const many = logic.stageSpots(14)
  for (let i = 0; i < many.length; i++) for (let j = i + 1; j < many.length; j++) {
    assert.ok(Math.hypot(many[i].x - many[j].x, many[i].y - many[j].y) > 95, 'fourteen still apart')
  }
  for (const p of many) assert.ok(p.x > 30 && p.x < logic.STAGE.w - 30 && p.y > 30 && p.y < logic.STAGE.h - 30)
  assert.deepEqual(logic.stageDust(40, 7), logic.stageDust(40, 7))
  assert.equal(logic.stageDust(40, 7).length, 40)
})

test('a station beats faster the worse it stands', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const beats = ['danger', 'warning', 'info', 'success'].map(logic.pulseSpeed)
  assert.deepEqual([...beats].sort((a, b) => a - b), beats)          // red fastest, green calmest
  assert.equal(logic.pulseSpeed('muted'), null)
})

test('the return channel takes the tab state live and keeps what the server knows of answers', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const r = { key: 'task:a', item: 'a', at_ms: 1000, stage: 'working', tab: { ref: 'surface:1' } }
  assert.equal(logic.liveStage(r, [{ ref: 'surface:1', state: 'needs-you' }], 2000), 'asks')
  assert.equal(logic.liveStage(r, [{ ref: 'surface:9', slug: 'a', state: 'working' }], 2000), 'working')
  assert.equal(logic.liveStage(r, [], 2000), 'started')
  assert.equal(logic.liveStage(r, [], 1000 + 4 * 60000), 'lost')
  assert.equal(logic.liveStage({ ...r, stage: 'result' }, [], 9e9), 'result')
  assert.equal(logic.liveStage(r, [{ ref: 'surface:1', state: 'working', is_control: true }], 2000), 'started')
  assert.equal(logic.stageTone('asks'), 'warning')
  assert.equal(logic.stageTone('lost'), 'danger')
})

test('a quiet tab the server calls idle shows as quiet, never as asking', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const r = { key: 'task:a', item: 'a', at_ms: 1000, stage: 'idle', tab: { ref: 'surface:1' } }
  assert.equal(logic.liveStage(r, [{ ref: 'surface:1', state: 'waiting' }], 2000), 'idle')
  // the tab turned to a dialog since: it asks, whatever the server said a moment ago
  assert.equal(logic.liveStage(r, [{ ref: 'surface:1', state: 'needs-you' }], 2000), 'asks')
  assert.equal(logic.liveStage(r, [{ ref: 'surface:1', state: 'working' }], 2000), 'working')
  // an older server without idle: a still tab asks, as before
  assert.equal(logic.liveStage({ ...r, stage: 'working' }, [{ ref: 'surface:1', state: 'waiting' }], 2000), 'asks')
  assert.equal(logic.stageTone('idle'), 'muted')
  // a quiet start is one to check, not a question
  const g = logic.aiGroups([r], [{ ref: 'surface:1', state: 'waiting' }], 2000)
  assert.deepEqual([g.check.length, g.asks.length], [1, 0])
  const { HOME } = await import(pathToFileURL(path.join(WEB, 'text-areas.js')).href)
  assert.deepEqual([HOME.en.returnStage.idle, HOME.de.returnStage.idle], ['quiet', 'still'])
  // the steps of a start light the asks step for idle and name it quiet there
  const home = fs.readFileSync(path.join(WEB, 'views', 'home.js'), 'utf8')
  assert.match(home.match(/function ReturnSteps\([\s\S]*?\n\}/)[0], /'idle'/)
})

test('the live feed reads what happened between two states of the page', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const row = (key, title, extra = {}) => ({ key, title, ...extra })
  const before = { sections: [{ id: 'now', rows: [row('inbox:a', 'A'), row('inbox:b', 'B', { urgency: 'later' })] }],
    pages: [{ id: 'ops', title: 'Ops', badge: { kind: 'count', n: 2 } }], alarms: [], returns: [{ key: 'task:x', title: 'X', stage: 'working' }] }
  const after = { sections: [{ id: 'now', rows: [row('inbox:b', 'B', { urgency: 'now' }), row('inbox:c', 'C')] }],
    pages: [{ id: 'ops', title: 'Ops', badge: { kind: 'bad', n: 1 } }],
    alarms: [{ page_id: 'ops', page_title: 'Ops', section_title: 'Probes', count: 1 }],
    returns: [{ key: 'task:x', title: 'X', stage: 'result' }] }
  const tabsBefore = [{ ref: 's1', name: 'ORBIT', state: 'working' }]
  const tabsAfter = [{ ref: 's1', name: 'ORBIT', state: 'needs-you' }, { ref: 's2', name: 'New', state: 'working' }]
  const ev = logic.feedEvents(before, after, tabsBefore, tabsAfter, 1000)
  const kinds = ev.map(e => `${e.kind}:${e.title}`)
  assert.deepEqual(kinds.sort(), ['alarm:Probes', 'answer:X', 'gone:A', 'new:C', 'tabAsks:ORBIT', 'urgent:B'].sort())
  assert.ok(ev.every(e => e.at === 1000))
  assert.equal(ev.find(e => e.kind === 'new').key, 'inbox:c')
  // the first state has no before: nothing happened yet
  assert.deepEqual(logic.feedEvents(null, after, null, tabsAfter, 1000), [])
  // a feed keeps the newest first and no more than its cap; the same event twice in a row counts once
  let feed = []
  feed = logic.addFeed(feed, ev, 50)
  feed = logic.addFeed(feed, [{ kind: 'new', key: 'inbox:c', title: 'C', at: 2000 }], 50)
  assert.equal(feed.filter(e => e.kind === 'new' && e.key === 'inbox:c').length, 1)
  assert.equal(logic.addFeed([], Array.from({ length: 80 }, (_, i) => ({ kind: 'new', key: `k${i}`, title: 't', at: i })), 50).length, 50)
})

test('the live feed keeps a row that leaves and comes back, and a thing that happens again later', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const now = rows => ({ sections: [{ id: 'now', rows }] })
  const disk = { key: 'inbox:disk', title: 'Disk' }
  const min = 60000
  let feed = []
  const step = (prev, next, at) => { feed = logic.addFeed(feed, logic.feedEvents(prev, next, [], [], at), 50) }
  step(now([]), now([disk]), 8 * 60 * min)
  step(now([disk]), now([]), 16 * 60 * min)
  step(now([]), now([disk]), 16 * 60 * min + 4 * min)
  // the newest word about the row is that it is back, not that it left
  assert.deepEqual(feed.map(e => e.kind), ['new', 'gone', 'new'])
  // the same event twice within a few minutes still counts once
  assert.equal(logic.addFeed(feed, [{ kind: 'new', key: 'inbox:disk', title: 'Disk', at: 16 * 60 * min + 5 * min }], 50).length, 3)
  // a tab that asks again an hour later, and a finding that comes back, are news again
  const ask = at => ({ kind: 'tabAsks', ref: 's1', title: 'ORBIT', at })
  assert.equal(logic.addFeed([ask(0)], [ask(60 * min)], 50).length, 2)
  const alarm = at => ({ kind: 'alarm', page: 'ops', title: 'Probes', at })
  assert.equal(logic.addFeed([alarm(0)], [alarm(2 * 60 * min)], 50).length, 2)
  // a finding of the same name on another page is another thing
  assert.equal(logic.addFeed([alarm(0)], [{ ...alarm(min), page: 'lab' }], 50).length, 2)
  // an answer is one event: its later step from result to done says nothing new
  const ret = stage => ({ sections: [], returns: [{ key: 'task:x', title: 'X', stage }] })
  assert.deepEqual(logic.feedEvents(ret('result'), ret('done'), [], [], 1).map(e => e.kind), [])
  assert.deepEqual(logic.feedEvents(ret('working'), ret('done'), [], [], 1).map(e => e.kind), ['answer'])
})

test('the start page reads the background jobs again after each briefing pass', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  assert.equal(logic.workersDue({ collected_ms: 1 }, { collected_ms: 2 }, { status: 'ok' }), true)
  assert.equal(logic.workersDue({ collected_ms: 2 }, { collected_ms: 2 }, { status: 'ok' }), false)
  assert.equal(logic.workersDue(null, { collected_ms: 2 }, { status: 'ok' }), false)
  // a Bridge without workers asks nothing, and a read under way is not started twice
  assert.equal(logic.workersDue({ collected_ms: 1 }, { collected_ms: 2 }, { status: 'none' }), false)
  assert.equal(logic.workersDue({ collected_ms: 1 }, { collected_ms: 2 }, { status: 'loading' }), false)
  const app = fs.readFileSync(path.join(WEB, 'app.js'), 'utf8')
  assert.match(app.match(/\n  view\(model\) \{[\s\S]*?\n  \},/)[0], /workersDue\([\s\S]*loadWorkers\(\)/)
})

test('the inner room lays the net out, projects it and wanders through it', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const nodes = [
    { id: 'bridge-config.yaml', group: 'core', label: 'bridge-config', degree: 2 },
    { id: 'identity/personas/me.yaml', group: 'identity', label: 'me', title: 'The persona', degree: 2 },
    { id: 'infra/remotes/box.yaml', group: 'infra', label: 'box', degree: 3 },
    { id: 'workflow/workloads/job.yaml', group: 'workflow', label: 'job', degree: 1 },
    { id: 'docs/alone.md', group: 'docs', label: 'alone', degree: 0 },
  ]
  const edges = [{ s: nodes[0].id, t: nodes[1].id }, { s: nodes[0].id, t: nodes[2].id }, { s: nodes[3].id, t: nodes[2].id },
    { s: nodes[1].id, t: nodes[2].id }, { s: nodes[1].id, t: 'gone.yaml' }]
  const g = logic.seedGraph(nodes, edges)
  // an edge to a node that is not in the net is dropped; adjacency runs both ways
  assert.equal(g.links.length, 4)
  assert.deepEqual([...g.adj[2]].sort(), [0, 1, 3])
  // the same tree grows into the same net
  assert.deepEqual([...logic.seedGraph(nodes, edges).pos], [...g.pos])
  let moved = Infinity
  for (let k = 0; k < 300; k++) moved = logic.stepGraph(g)
  assert.ok(moved < 0.5, `the net settles (${moved})`)
  assert.ok([...g.pos].every(Number.isFinite))
  // the camera's target sits in the middle of the screen; behind the camera nothing is drawn
  const cam = { yaw: 0, pitch: 0, dist: 500, target: [10, 20, 30], fov: 1 }
  const mid = logic.projectPoint(10, 20, 30, cam, 800, 600)
  assert.equal(mid.x, 400)
  assert.equal(mid.y, 300)
  assert.ok(logic.projectPoint(10, 20, -600, cam, 800, 600).scale === 0)
  assert.ok(logic.projectPoint(10, 20, 200, cam, 800, 600).scale < mid.scale)
  // a journey goes to a neighbour not seen yet, then jumps to an unseen connected node
  const visited = new Set([0])
  const hop = logic.nextHop(g, 0, visited, () => 0)
  assert.ok([1, 2].includes(hop))
  assert.equal(logic.nextHop(g, 3, new Set([0, 1, 2, 3]), () => 0), 2)
  // the search: the name first, then its start, then the title
  assert.deepEqual(logic.graphFind(nodes, 'box'), [2])
  assert.deepEqual(logic.graphFind(nodes, 'persona'), [1])
  assert.deepEqual(logic.graphFind(nodes, ''), [])
})

test('the picture of the day is read from the page data and the verdict keeps to its three lines', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const now = Date.parse('2026-10-13T10:00:00Z')
  const model = {
    sections: [
      { id: 'now', rows: [{ key: 'inbox:a', title: 'Answer the vendor', priority: 'P1' }] },
      { id: 'give', rows: [{ key: 'inbox:g', title: 'Approve the plan' }] },
      { id: 'work', rows: [{ key: 'task:t', title: 'Ship it', task: 't', priority: 'P2' }] },
      { id: 'later', rows: [{ key: 'inbox:l1', title: 'Someday' }, { key: 'inbox:l2', title: 'Maybe' }] },
    ],
    pages: [{ id: 'llm', sections: [
      { id: 'usage', items: [
        { title: 'Weekly: 40 %', meter: { unit: '%', value: 40, max: 100, elapsed: 0.2, window_h: 168 } },
        { title: 'Session: 70 %', meter: { unit: '%', value: 70, max: 100, elapsed: 0.9, window_h: 5, warn: 80 } },
      ] },
      { id: 'cal', kind: 'calendar', items: [{ title: 'Standup', at: '2026-10-13T11:30:00Z' }] },
    ] }],
    alarms: [{ page_id: 'ops', page_title: 'Ops', section_title: 'Probes', count: 2 }],
    returns: [{ key: 'task:x', title: 'X', stage: 'result' }, { key: 'task:y', title: 'Y', stage: 'lost' }],
  }
  const tabs = [{ ref: 's1', name: 'ORBIT', state: 'needs-you' }, { ref: 's2', name: 'Docs', state: 'working' }, { ref: 'c', name: 'ctl', state: 'working', is_control: true }]
  const sit = logic.situation(model, tabs, now)
  assert.equal(sit.first.kind, 'tab')
  assert.equal(sit.asking.length, 1)
  assert.deepEqual(sit.working.map(t => t.name), ['Docs'])
  assert.equal(sit.answers[0].key, 'task:x')
  assert.equal(sit.lost[0].key, 'task:y')
  assert.equal(sit.next.it.title, 'Standup')
  // the weekly quota runs over its pace (40 % after a fifth), so it is the tightest, not the higher session gauge
  assert.equal(sit.quota.label, 'Weekly')
  assert.ok(sit.quota.over)
  const text = logic.situationText(sit, now, 'de')
  assert.match(text, /^Wartet auf dich: P1 Answer the vendor$/m)
  assert.match(text, /^Tabs, die dich fragen: ORBIT$/m)
  assert.match(text, /^Nächster Termin: Standup in 1 h 30 min$/m)
  assert.match(text, /^Engstes Kontingent: Weekly 40 %, \d+ % pro Tag, reicht nicht/m)
  assert.match(text, /^Später: 2$/m)
  assert.doesNotMatch(text, /ctl/)
  // the verdict: three labelled lines, in either language, markdown around them ignored
  assert.deepEqual(logic.parseVerdict('**Zuerst:** ORBIT antworten.\nDann: Ship it.\n- Kann warten: Someday.'),
    { first: 'ORBIT antworten.', then: 'Ship it.', later: 'Someday.' })
  assert.deepEqual(logic.parseVerdict('First: a\nThen: b\nCan wait: c'), { first: 'a', then: 'b', later: 'c' })
  assert.equal(logic.parseVerdict('Just some prose.'), null)
})

test('the net knows what is alive: tabs on tasks, answers, quiet starts, workers with findings', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const nodes = ['work/tasks/alpha/STATUS.md', 'work/streams/beta/STATUS.md', 'workflow/workloads/job.yaml', 'workflow/workloads/ok.yaml', 'work/tasks/gamma/STATUS.md']
    .map(id => ({ id, group: 'work', label: id }))
  const g = logic.seedGraph(nodes, [])
  const live = logic.graphLive(g,
    [{ ref: 's1', name: 'Alpha tab', slug: 'alpha', state: 'working' }, { ref: 's2', name: 'Beta tab', slug: 'beta', state: 'needs-you' },
      { ref: 'c', slug: 'alpha', state: 'needs-you', is_control: true }],
    [{ key: 'task:alpha', item: 'alpha', title: 'Alpha', stage: 'result' }, { key: 'task:gamma', item: 'gamma', title: 'Gamma', stage: 'lost' }],
    [{ id: 'job', title: 'Nightly', severity: 'high' }, { id: 'ok', severity: 'info' }])
  // a tab waiting beats an answer, an answer beats a tab at work; the control tab counts for nothing
  assert.deepEqual(live.get(0), { tone: 'answer', text: 'Alpha', key: 'task:alpha' })
  assert.deepEqual(live.get(1), { tone: 'asks', text: 'Beta tab', ref: 's2' })
  assert.equal(live.get(2).tone, 'alarm')
  assert.equal(live.has(3), false)
  assert.equal(live.get(4).tone, 'lost')
})

test('short cuts a title at a word, not in the middle of one', () => {
  assert.equal(logic.short('An application open for 16 days without an answer', 26), 'An application open for…')
  assert.equal(logic.short('kurz', 10), 'kurz')
  assert.equal(logic.short('Donaudampfschifffahrtsgesellschaft', 10), 'Donaudamp…')   // one long word: cut it
})

// ---------------------------------------------------------------- ?theme= and the demo badge

test('themeOverride: ?theme=light|dark forces the mode, anything else is no override', () => {
  assert.equal(logic.themeOverride('?theme=dark'), 'dark')
  assert.equal(logic.themeOverride('?mock=1&theme=light&lang=de'), 'light')
  for (const search of ['', '?', '?theme=', '?theme=auto', '?theme=DARK', '?theme=blue', '?mock=1', undefined, null]) {
    assert.equal(logic.themeOverride(search), null, String(search))
  }
})

/** Runs theme.js (a classic script) against a fake page: the URL, the stored choice and the system mode */
async function runThemeScript({ search = '', stored = null, systemDark = false }) {
  const vm = await import('node:vm')
  const classes = new Set()
  const attrs = {}
  const writes = []
  const window = {
    location: { search },
    localStorage: {
      getItem: key => (key === 'bridge-cockpit.theme' ? stored : null),
      setItem: (key, value) => writes.push([key, value]),
      removeItem: key => writes.push([key, null]),
    },
    matchMedia: () => ({ matches: systemDark }),
  }
  const document = {
    documentElement: {
      classList: { toggle: (name, on) => (on ? classes.add(name) : classes.delete(name)) },
      setAttribute: (name, value) => { attrs[name] = value },
    },
  }
  vm.runInNewContext(read('theme.js'), { window, document, URLSearchParams })
  return { dark: classes.has('dark'), light: classes.has('light'), mode: attrs['data-theme-mode'], writes }
}

test('theme.js: ?theme= forces the mode for this load and never writes the stored choice', async () => {
  const forced = await runThemeScript({ search: '?mock=1&theme=dark', stored: 'light' })
  assert.deepEqual([forced.dark, forced.light, forced.mode, forced.writes], [true, false, 'dark', []])
  const light = await runThemeScript({ search: '?theme=light', systemDark: true })
  assert.deepEqual([light.dark, light.light, light.mode, light.writes], [false, true, 'light', []])
})

test('theme.js: without a valid ?theme= the stored choice or the system decides, as before', async () => {
  assert.equal((await runThemeScript({ search: '?theme=bogus', stored: 'light', systemDark: true })).dark, false)
  assert.equal((await runThemeScript({ stored: 'dark' })).dark, true)
  const auto = await runThemeScript({ systemDark: true })
  assert.deepEqual([auto.dark, auto.mode, auto.writes], [true, 'auto', []])
  assert.equal((await runThemeScript({ search: '?theme=auto', systemDark: false })).dark, false)
})

test('app.js: the initial theme takes ?theme= first and does not save it', () => {
  const src = read('app.js')
  assert.match(src, /themeOverride\(window\.location\.search\)/)
  assert.match(src, /theme: THEME_OVERRIDE \?\? load\('bridge-cockpit\.theme', 'auto'\)/)
})

test('demo badge: a short text in both tables, shown in the header in mock mode only', () => {
  for (const lang of ['en', 'de']) {
    const v = text.TABLES[lang].demoBadge
    assert.equal(typeof v, 'string', lang)
    assert.ok(v.length > 0 && v.length <= 32, `${lang}: short`)
    assert.ok(text.TABLES[lang].demoBadgeShort.length <= 6, `${lang}: fits a phone header`)
  }
  assert.notEqual(text.TABLES.en.demoBadge, text.TABLES.de.demoBadge)
  const header = readComponents().match(/function Header\(\{[\s\S]*?\n\}/)[0]
  assert.match(header, /s\.mock \? html`<span class="hdr-demo" title=\$\{t\.mockNote\}>[^`]*\$\{t\.demoBadge\}[^`]*\$\{t\.demoBadgeShort\}/)
  assert.match(read('style.css'), /\.hdr-demo \{/)
})

test('a page item a person can act on gets the same row as an inbox item: Do it, Advise, Settle', () => {
  const it = { title: 'Backup stale', key: 'item:systems/checks/backup', actionable: true }
  assert.deepEqual(logic.actionRow(it, new Map()), { key: 'item:systems/checks/backup', title: 'Backup stale', settle: ['done', 'not_doing'] })
  assert.equal(logic.pageItemActs(it), true)
  // nothing to do on it, or it has an inbox item or a task of its own (their path stays): no buttons
  assert.equal(logic.pageItemActs({ ...it, actionable: false }), false)
  assert.equal(logic.pageItemActs({ ...it, inbox: 'x' }), false)
  assert.equal(logic.pageItemActs({ ...it, task: 't' }), false)
  assert.equal(logic.actionRow({ title: 'plain', key: 'item:a/b/c', actionable: false }, new Map()), null)
})

// One count per word (16.10.): a number that stands on a tab, a station of the start page and a page
// headline is the same number everywhere, from one helper, so the page never contradicts itself.
test('sessionCounts: sessions are the sessions, agents are the running subagents and workflows', () => {
  assert.deepEqual(logic.sessionCounts(undefined), { sessions: 0, agents: 0 })
  assert.deepEqual(logic.sessionCounts([]), { sessions: 0, agents: 0 })
  assert.deepEqual(logic.sessionCounts([
    { agents: { running_count: 2 }, workflows: [{ name: 'w' }] },
    { agents: { running_count: 0 }, workflows: [] },
    { agents: { running_count: 1 } },
    {},
  ]), { sessions: 4, agents: 4 })
})

test('the Sessions tab and the Sessions station show the same number from sessionCounts', () => {
  const src = readComponents()
  assert.doesNotMatch(src, /agentsActive/)
  const uses = src.match(/sessionCounts\(s\.sessions\?\.sessions\)/g) ?? []
  assert.ok(uses.length >= 2, `sessionCounts used ${uses.length} times, expected tab and station`)
})

test('the Workers tab marks an outage like a page with findings, never as a bare number beside the station count', () => {
  const src = readComponents()
  // the bare grey number of findings beside "Workers" read as the count of workers (5 on Start, 2 on the tab)
  assert.doesNotMatch(src, /pbadge is-quiet"><span class="mono">\$\{s\.workers\.data\.stats\.with_findings\}/)
  assert.match(src, /tab\(WORKERS_PAGE[^\n]*\n[^\n]*overviewWorkers/)
})

test('demo: the coloured Today number and the waits-for-you count agree, and count the asks of Now', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'bridge-cockpit-count-'))
  try {
    fs.cpSync(WEB, path.join(dir, 'web'), { recursive: true })
    fs.writeFileSync(path.join(dir, 'web', 'package.json'), '{"type":"module"}')
    const mock = await import(pathToFileURL(path.join(dir, 'web', 'mock.js')).href)
    const m = mock.buildState().model
    const now = m.sections.find(x => x.id === 'now')
    assert.equal(m.briefing_badge, m.counts.now)
    // every inbox row carries its art, and the count is the rows of Now that ask (an idea or a report does not)
    for (const r of m.sections.flatMap(x => x.rows)) if (r.inbox_id) assert.ok(['ask', 'report', 'idea'].includes(r.art), r.key)
    assert.equal(m.counts.now, now.rows.filter(r => !r.inbox_id || r.art === 'ask').length)
    for (const id of ['give', 'work', 'later']) assert.equal(m.counts[id], m.sections.find(x => x.id === id).total, id)
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

// The page tabs keep their own row on every width (16.10.): folded into the header of a wide screen,
// the tabs shared the room with the tools, so at 1600 px Sessions, Workers, Check and Jev stood behind
// More, the command box shrank to a symbol and Ask lost its word, while 1100 px showed all of it.
test('the page bar has its own row on a wide screen too, never inside the header', () => {
  const src = readComponents()
  assert.doesNotMatch(src, /merged/)
  assert.match(src, /\n    <\$\{Header\} s=\$\{s\} c=\$\{ctl\} \/>\n    <\$\{PageBar\} s=\$\{s\} c=\$\{ctl\} \/>\n/)
  const css = read('style.css')
  assert.doesNotMatch(css, /is-merged/)
})

// Start keeps one block beside the bridge (17.10.): a click on a station showed its inspector and, on a wide
// screen, Today as a second block beside it. Now the block shows one thing: Today, or the station looked at.
// Today is a station of the ring itself, its click brings Today back.
test('start: one block beside the bridge, Today is a station of the ring that brings it back', () => {
  const src = readComponents()
  assert.doesNotMatch(src, /stage-today|has-today/)
  assert.match(src, /const tiles = shownTiles\(catalog, chosen\)\.slice\(0, MAX_STATIONS - 1\)/)
  assert.match(src, /id: '@today', label: h\.cardTitle/)
  assert.match(src, /const ring = \[today, \.\.\.stations\]/)
  assert.match(src, /const spots = stageSpots\(ring\.length\)/)
  // the station Today clears the selection, the block shows Today when nothing is looked at
  assert.match(src, /st\.id === '@today' \? setSel\(null\)/)
  assert.match(src, /: html`<\$\{StageCard\} s=\$\{s\} c=\$\{c\} tabs=\$\{tabs\} project=\$\{project\} onWeigh=\$\{\(\) => runMode\('k:brief'\)\} \/>`\}\n      <\/div>\n    <\/div>/)
  assert.doesNotMatch(read('style.css'), /stage-today|has-today/)
})

test('one as-of time per screen: the header says it, a section only when it was measured at another time', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  assert.equal(logic.sectionStamp('10:58', '11:10'), '10:58')
  assert.equal(logic.sectionStamp('11:10', '11:10'), null)
  assert.equal(logic.sectionStamp(null, '11:10'), null)
  const comp = readComponents()
  assert.doesNotMatch(comp.match(/function TabsColumn\([\s\S]*?\n\}/)[0], /formatClock/)
  const sec = comp.match(/function PageSection\([\s\S]*?\n\}/)[0]
  assert.doesNotMatch(sec, /sourceAsOf/)
  assert.match(sec, /measuredAt/)
  assert.equal(read('text.js').match(/^  measuredAt: time =>/gm)?.length, 2)
})

// The row under the bridge (17.10.): its heading said "on a click on Bridge" while a click on a name ran it
// at once; the pin beside each name was the only thing the heading described. Now the row runs now and says
// so, what joins a click on Bridge is chosen in the chooser. The focus span is gone (it only counted down),
// speech moved into the question line at the top and fills the field instead of asking on its own.
test('start: the row under the bridge runs now, no focus span, speech sits in the question line', () => {
  const src = readComponents()
  const css = read('style.css')
  const stage = src.match(/function BridgeStage\([\s\S]*?\n\}/)[0]
  // no row under the bridge any more: Reload is in the header, the assessment sits in the card Today it replaces
  assert.doesNotMatch(stage, /core-modes|core-mode-pin|k:voice|k:focus|useVoice/)
  assert.doesNotMatch(css, /\.core-mode/)
  const card = src.match(/function StageCard\([\s\S]*?\n\}/)[0]
  assert.match(card, /onWeigh/)
  assert.match(card, /h\.weighDay/)
  assert.match(stage, /<\$\{StageCard\} s=\$\{s\} c=\$\{c\} tabs=\$\{tabs\} project=\$\{project\} onWeigh=/)
  assert.doesNotMatch(src + css + read('app.js'), /focusUntil|clockLeft|c\.setFocus\(|setFocus\(until|in-focus|is-clock|core-mode-pin/)
  assert.equal(logic.clockLeft, undefined)
  const prompt = src.match(/function StagePrompt\([\s\S]*?\n\}/)[0]
  assert.match(prompt, /useVoice\(/)
  assert.match(prompt, /setText\(/)
  assert.doesNotMatch(src.match(/function CoreInspector\([\s\S]*?\n\}/)[0], /voice/)
  for (const lang of ['de', 'en']) {
    const h = text.TABLES[lang].home
    for (const k of ['coreFocus', 'coreVoice', 'focusRunning', 'focusHint', 'focusEnd', 'runNow', 'modeRun']) assert.equal(h[k], undefined, `${lang}.${k}`)
    assert.ok(h.weighDay, `${lang}.weighDay`)
    for (const k of ['denied', 'nothing', 'network', 'other']) assert.ok(h.voiceError[k], `${lang}.voiceError.${k}`)
  }
})

test('a speech recognition error names its cause instead of going quiet', () => {
  assert.equal(logic.speechError('not-allowed'), 'denied')
  assert.equal(logic.speechError('service-not-allowed'), 'denied')
  assert.equal(logic.speechError('audio-capture'), 'denied')
  assert.equal(logic.speechError('no-speech'), 'nothing')
  assert.equal(logic.speechError('network'), 'network')
  assert.equal(logic.speechError('aborted'), null)     // stopped by hand: no message
  assert.equal(logic.speechError('bad-grammar'), 'other')
  assert.equal(logic.speechError(undefined), 'other')
})

test('the assessment recommends to the reader, it does not claim to start anything itself', () => {
  const de = text.TABLES.de.home.briefAsk('X')
  const en = text.TABLES.en.home.briefAsk('X')
  assert.match(de, /womit du jetzt anfängst/)
  assert.doesNotMatch(de, /womit ich/)
  assert.match(en, /what you start with now/)
  assert.doesNotMatch(en, /what I start with/)
  // the three line labels the verdict parser reads stay as they were
  assert.match(de, /Zuerst:[\s\S]*Dann:[\s\S]*Kann warten:/)
  assert.match(en, /First:[\s\S]*Then:[\s\S]*Can wait:/)
})

test('a tab whose start is settled (its item closed, its task done) offers to close, like a filed result', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const all = () => true
  assert.deepEqual(logic.tabNextStep({ state: 'waiting' }, all, true), ['close'])
  // settled but still working or asking: the tab is not done with you yet
  assert.deepEqual(logic.tabNextStep({ state: 'working' }, all, true), ['jump'])
  assert.deepEqual(logic.tabNextStep({ state: 'needs-you' }, all, true), ['yes', 'no'])
  // without the close right it stays at going to the tab
  assert.deepEqual(logic.tabNextStep({ state: 'waiting' }, k => k !== 'close', true), ['go_on'])
})

test('a tab closes only while it neither works nor asks, never the control tab, and says what stands behind it', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const s = { driver: { caps: ['close'] }, tabs: { tabs: [] }, model: { returns: [] }, now: 1 }
  const offer = tab => logic.tabCloseOffer({ ref: 'surface:1', ...tab }, s)
  for (const state of ['working', 'needs-you']) assert.equal(offer({ state }), null, state)
  assert.equal(offer({ state: 'waiting', ask: { text: 'Shall I?' } }), null)
  assert.equal(offer({ state: 'waiting', is_control: true }), null)
  assert.equal(logic.tabCloseOffer({ ref: 'surface:1', state: 'waiting' }, { ...s, driver: { caps: ['focus'] } }), null)
  // nothing behind it and nothing came back from it: only Close tab, at once (round 6d fix: unseen means a result
  // came back that nobody looked at, not merely that nothing is settled)
  assert.deepEqual(offer({ state: 'waiting' }), { done: false, unseen: false, keys: [] })
  const back = { ...s, model: { returns: [{ key: 'inbox:x', item: 'x', stage: 'result', tab: { ref: 'surface:1' }, result: { text: 'Done.' }, at_ms: 0 }] } }
  assert.equal(logic.tabCloseOffer({ ref: 'surface:1', state: 'waiting' }, back).unseen, true)
  assert.equal(offer({ state: 'waiting', filed_by: 'ref:issue-1' }).unseen, true)
  assert.deepEqual(offer({ state: 'shell', settled: 'item' }), { done: false, unseen: false, keys: [] })
  // what the server says stands behind it, never a guess from its name
  assert.deepEqual(offer({ state: 'waiting', name: 'inbox-some-item', behind: { task: 'a-task', item: '20261028-0736-x-a1b2' } }),
    { done: true, unseen: false, keys: ['task:a-task', 'inbox:20261028-0736-x-a1b2'] })
  assert.deepEqual(offer({ state: 'waiting', name: 'a-task' }).keys, [])
  // a start of it that settled counts as seen
  const settled = { ...s, tabs: { tabs: [{ ref: 'surface:1', state: 'waiting' }] }, model: { returns: [{ key: 'inbox:x', item: 'x', stage: 'done', tab: { ref: 'surface:1' }, at_ms: 0 }] } }
  assert.equal(logic.tabCloseOffer({ ref: 'surface:1', state: 'waiting' }, settled).unseen, false)
})

test('the starts handed to the AI fall into: to check, done, needs you, working, no word', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const now = 10 * 60000
  const returns = [
    { key: 'inbox:a', item: 'a', at_ms: 0, stage: 'done', tab: { ref: 'surface:1' } },
    { key: 'inbox:b', item: 'b', at_ms: 0, stage: 'result', tab: null },
    { key: 'task:c', item: 'c', at_ms: 0, stage: 'working', tab: { ref: 'surface:3' } },
    { key: 'task:d', item: 'd', at_ms: 0, stage: 'working', tab: { ref: 'surface:4' } },
    { key: 'task:e', item: 'e', at_ms: now - 1000, stage: 'started', tab: null },
    { key: 'task:f', item: 'f', at_ms: 0, stage: 'started', tab: null },
  ]
  const tabs = [
    { ref: 'surface:1', state: 'waiting' },
    { ref: 'surface:3', state: 'needs-you' },
    { ref: 'surface:4', state: 'working' },
  ]
  const g = logic.aiGroups(returns, tabs, now)
  // a settled start has nothing left to check: it is done, an answer is the one to check
  assert.deepEqual(g.check.map(r => r.key), ['inbox:b'])
  assert.deepEqual(g.done.map(r => r.key), ['inbox:a'])
  assert.deepEqual(g.asks.map(r => r.key), ['task:c'])
  assert.deepEqual(g.working.map(r => r.key), ['task:d', 'task:e'])
  assert.deepEqual(g.lost.map(r => r.key), ['task:f'])
  // the tab of a settled start is the one to close; a result that is not closed yet is not
  assert.deepEqual([...logic.settledRefs(returns, tabs, now)], ['surface:1'])
  // what waits on you there: the checks and the settled starts whose tab is still open, plus the questions
  assert.equal(logic.aiWaiting(returns, tabs, now), 2)
  assert.equal(logic.aiWaiting([], [], now), 0)
  // a tab settled on its own (its item or task closed, no start of the cockpit) counts once as well
  assert.equal(logic.aiWaiting(returns, [...tabs, { ref: 'surface:7', state: 'waiting', settled: 'item' },
    { ref: 'surface:1', state: 'waiting', settled: 'item' }].filter((x, i, a) => a.findIndex(y => y.ref === x.ref) === i), now), 3)
  assert.equal(logic.aiWaiting([], [{ ref: 'surface:8', state: 'working', settled: 'task' }], now), 0)
})

test('the sessions page leads with what the AI did, grouped by what it wants of you', () => {
  const src = fs.readFileSync(path.join(WEB, 'views', 'sessions.js'), 'utf8')
  const page = src.match(/export function SessionsPage\([\s\S]*?\n\}/)[0]
  assert.match(page, /<\$\{AiReturns\}/)
  const ai = src.match(/function AiReturns\([\s\S]*?\n\}/)[0]
  assert.match(ai, /aiGroups\(/)
  for (const g of ['check', 'done', 'asks', 'working', 'lost']) assert.match(ai, new RegExp(`'${g}'`))
  // a tab settled on its own (no start of the cockpit names it) stands under done as well
  assert.match(ai, /settled && /)
  assert.match(ai, /<\$\{TabCard\}/)
})

// The session card (the full tab from the tab list, its last line, settled, the slim controls), the
// return card (closing a settled tab), TabControls (settled reaches the next step) and the header's
// scratch hint are rendered against mock states in bridge_cockpit_render.test.mjs, which asserts on
// what they show and send instead of on their source.

test('the sessions tab counts what the AI left for you', () => {
  const src = fs.readFileSync(path.join(WEB, 'views', 'header.js'), 'utf8')
  assert.match(src, /aiWaiting\(/)
})

// ---------------------------------------------------------------- the model an agent tab starts with (launch)

const LAUNCH = {
  enabled: true, manual: true, auto: true, effort: true, models: ['haiku', 'sonnet', 'opus'], efforts: ['low', 'medium', 'high', 'xhigh'],
  default_model: 'sonnet', default_effort: null, router: 'jev',
}
const ROUTE = { model: 'sonnet', effort: 'high', routed_by: 'jev', level: 1.2, confidence: 0.8, why: 'a change in two files' }

test('launch: the start picker offers per switch, nothing while off or on an older server', () => {
  assert.equal(logic.launchOptions(undefined), null)
  assert.equal(logic.launchOptions(null), null)
  assert.equal(logic.launchOptions({ ...LAUNCH, enabled: false }), null)
  assert.deepEqual(logic.launchOptions(LAUNCH), { models: ['auto', 'haiku', 'sonnet', 'opus'], efforts: ['auto', 'standard', 'low', 'medium', 'high', 'xhigh'], readOnly: false })
  // without Auto: the models only, the effort without its own Auto
  assert.deepEqual(logic.launchOptions({ ...LAUNCH, auto: false }), { models: ['haiku', 'sonnet', 'opus'], efforts: ['standard', 'low', 'medium', 'high', 'xhigh'], readOnly: false })
  // without manual choice: Auto stands alone and read only
  assert.deepEqual(logic.launchOptions({ ...LAUNCH, manual: false, effort: false }), { models: ['auto'], efforts: [], readOnly: true })
  assert.deepEqual(logic.launchOptions({ ...LAUNCH, manual: false, auto: false, effort: false }), { models: [], efforts: [], readOnly: true })
  // the choice: Auto while Auto is on, else the default model; a stored choice the switches no longer offer falls back
  assert.deepEqual(logic.launchChoice(LAUNCH, {}), { model: 'auto', effort: 'auto' })
  assert.deepEqual(logic.launchChoice({ ...LAUNCH, auto: false }, {}), { model: 'sonnet', effort: 'standard' })
  assert.deepEqual(logic.launchChoice({ ...LAUNCH, auto: false, default_effort: 'high' }, {}), { model: 'sonnet', effort: 'high' })
  assert.deepEqual(logic.launchChoice(LAUNCH, { launchModel: 'opus', launchEffort: 'low' }), { model: 'opus', effort: 'low' })
  assert.deepEqual(logic.launchChoice({ ...LAUNCH, manual: false }, { launchModel: 'opus' }), { model: 'auto', effort: 'auto' })
  assert.deepEqual(logic.launchChoice({ ...LAUNCH, auto: false }, { launchModel: 'auto', launchEffort: 'auto' }), { model: 'sonnet', effort: 'standard' })
})

test('launch: start args stay exactly as before while off; on, the choice goes along, Auto as its cached recommendation', () => {
  const args = { keys: ['task:a'], target: 'tab' }
  // off, missing or not a start verb: the very same object, nothing added
  for (const launch of [undefined, null, { ...LAUNCH, enabled: false }]) {
    for (const verb of logic.START_VERBS) assert.equal(logic.withLaunch(verb, args, launch, { launchModel: 'opus' }, {}), args, verb)
  }
  assert.equal(logic.withLaunch('drop', { key: 'task:a' }, LAUNCH, {}, {}).model, undefined)
  assert.deepEqual(logic.START_VERBS, ['tab_new', 'workspace_new', 'do_it', 'advise', 'start_agent', 'collect_context', 'team_role', 'session_resume', 'chat_tab', 'quick_handoff',
    'return_analyse'])
  // Auto without a recommendation: the server decides
  assert.deepEqual(logic.withLaunch('do_it', args, LAUNCH, {}, {}), { ...args, model: 'auto', effort: 'auto' })
  // Auto with one cached: its concrete model and effort, so the server need not route again
  const routes = { 'task:a': { title: 'A', status: 'ok', route: ROUTE } }
  assert.deepEqual(logic.withLaunch('do_it', args, LAUNCH, {}, routes), { ...args, model: 'sonnet', effort: 'high' })
  assert.deepEqual(logic.withLaunch('collect_context', { key: 'task:a' }, LAUNCH, {}, routes), { key: 'task:a', model: 'sonnet', effort: 'high' })
  // still loading or failed: auto
  assert.deepEqual(logic.withLaunch('do_it', args, LAUNCH, {}, { 'task:a': { title: 'A', status: 'loading' } }), { ...args, model: 'auto', effort: 'auto' })
  assert.deepEqual(logic.withLaunch('do_it', args, LAUNCH, {}, { 'task:a': { title: 'A', status: 'error' } }), { ...args, model: 'auto', effort: 'auto' })
  // several rows at once: one model for all is no recommendation, the server routes each
  assert.deepEqual(logic.withLaunch('advise', { keys: ['task:a', 'task:b'] }, LAUNCH, {}, routes), { keys: ['task:a', 'task:b'], model: 'auto', effort: 'auto' })
  // a manual pick, Standard effort sent as such (the server drops the flag), the effort switch off sends none
  assert.deepEqual(logic.withLaunch('do_it', args, LAUNCH, { launchModel: 'opus', launchEffort: 'standard' }, routes), { ...args, model: 'opus', effort: 'standard' })
  assert.deepEqual(logic.withLaunch('chat_tab', { text: 'x' }, { ...LAUNCH, effort: false }, { launchModel: 'haiku' }, {}), { text: 'x', model: 'haiku' })
  assert.deepEqual(logic.withLaunch('session_resume', { session: 's1' }, { ...LAUNCH, effort: false }, {}, {}), { session: 's1', model: 'auto' })
  // a manual model with effort Auto: the recommendation's effort belongs to its model, so the server decides
  assert.deepEqual(logic.withLaunch('do_it', args, LAUNCH, { launchModel: 'haiku' }, routes), { ...args, model: 'haiku', effort: 'auto' })
  // Auto read only (manual off) still sends Auto
  assert.deepEqual(logic.withLaunch('do_it', args, { ...LAUNCH, manual: false, effort: false }, { launchModel: 'opus' }, {}), { ...args, model: 'auto' })
  // the controller sends every action through withLaunch, with the routes it cached
  const act = read('app.js').match(/async function act\(verb, args = \{\}, opts = \{\}\) \{[\s\S]*?\n\}/)[0]
  assert.match(act, /api\.action\(verb, withLaunch\(verb, p\.args, st\.launch, st\.ui, st\.launchRoutes\)\)/)
})

test('launch: the recommendation reads short in both languages, its reason as the tooltip', () => {
  for (const lang of ['en', 'de']) {
    const t = text.TABLES[lang]
    assert.equal(logic.routeText(ROUTE, t, lang), lang === 'de' ? 'Auto: Sonnet · hoch (Jev, Stufe 1,2)' : 'Auto: Sonnet · high (Jev, level 1.2)')
    assert.equal(logic.routeText({ ...ROUTE, routed_by: 'haiku', level: 2 }, t, lang), lang === 'de' ? 'Auto: Sonnet · hoch (Haiku)' : 'Auto: Sonnet · high (Haiku)')
    assert.equal(logic.routeText({ model: 'opus', effort: null, routed_by: 'default', level: null }, t, lang), lang === 'de' ? 'Auto: Opus (Standard)' : 'Auto: Opus (default)')
    assert.equal(logic.routeText(null, t, lang), null)
  }
})

test('launch: the route cache fetches once per key and again when the title changed, at most 20 at a time', () => {
  const items = [{ key: 'a', title: 'A' }, { key: 'b', title: 'B' }, { key: 'c', title: 'C' }]
  const cache = { a: { title: 'A', status: 'ok', route: ROUTE }, b: { title: 'old B', status: 'ok', route: ROUTE }, c: { title: 'C', status: 'error' } }
  assert.deepEqual(logic.routesToFetch(items, cache), ['b'])                      // a error stays quiet, no retry loop
  assert.deepEqual(logic.routesToFetch(items, {}), ['a', 'b', 'c'])
  assert.equal(logic.routesToFetch(Array.from({ length: 30 }, (_, i) => ({ key: `k${i}`, title: 'x' })), {}).length, 20)
  // the api posts the keys to /api/route with the token
  const calls = []
  const a = api.createApi({ get: async () => ({}), post: async (p, b, csrf) => { calls.push([p, b, csrf]); return { ok: true } }, events: () => ({}) })
  a.setCsrf('tok')
  a.route(['task:a'])
  assert.deepEqual(calls, [['/api/route', { keys: ['task:a'] }, 'tok']])
  const app = read('app.js')
  assert.match(app, /launchRoute: async items => \{/)
  assert.match(app, /routesToFetch\(items, store\.get\(\)\.launchRoutes\)/)
})

test('launch: the picker stands in every start block and only there through one shared component', () => {
  const comp = readComponents()
  const pick = read('views/launch.js')
  assert.match(pick, /export function LaunchPick\(\{ s, c, items = \[\], label = null \}\)/)
  assert.match(pick, /const opts = launchOptions\(s\.launch\)/)
  assert.match(pick, /if \(!opts\) return null/)
  // one central choice, kept in this browser
  const app = read('app.js')
  assert.match(app, /launchModel: load\('bridge-cockpit\.launchModel', null\)/)
  assert.match(app, /launchEffort: load\('bridge-cockpit\.launchEffort', null\)/)
  assert.match(app, /setLaunchModel: m => \{ save\('bridge-cockpit\.launchModel', m\); setUi\(\{ launchModel: m \}\) \}/)
  assert.match(app, /launch: payload\.launch \?\? s\.launch/)
  // the row panel (every row, every view, a selection too) and the chat foot; the bulk bars open the panel
  for (const name of ['RowPanel', 'ChatFoot']) {
    const body = comp.match(new RegExp(`function ${name}\\([\\s\\S]*?\\n\\}`))[0]
    assert.match(body, /<\$\{LaunchPick\}/, name)
  }
  for (const lang of ['en', 'de']) {
    const t = text.TABLES[lang]
    for (const m of ['auto', 'haiku', 'sonnet', 'opus']) assert.ok(t.launch.model[m], `${lang} ${m}`)
    for (const e of ['auto', 'standard', 'low', 'medium', 'high', 'xhigh']) assert.ok(t.launch.effort[e], `${lang} ${e}`)
  }
})

test('settings: a page of its own behind More, always there, with the launch group and room for more', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'bridge-cockpit-settings-'))
  try {
    fs.cpSync(WEB, path.join(dir, 'web'), { recursive: true })
    fs.writeFileSync(path.join(dir, 'web', 'package.json'), '{"type":"module"}')
    const comp = await import(pathToFileURL(path.join(dir, 'web', 'components.js')).href)
    assert.ok(comp.pageOrder({}).includes('@settings'))
    assert.ok(comp.morePages({}).has('@settings'))
    assert.equal(comp.pageOrder({ model: { pages: [{ id: 'z', group: 'more' }] } }).at(-1), '@settings')
    // its button in the start page's quick access carries its name, never the raw id
    const home = await import(pathToFileURL(path.join(dir, 'web', 'views', 'home.js')).href)
    const texts = await import(pathToFileURL(path.join(dir, 'web', 'text.js')).href)
    assert.equal(home.pageTitleOf({}, '@settings'), texts.T().settings.title)
    // the demo: the page works without a server, a save changes the settings, a reset puts the config back
    const mock = await import(pathToFileURL(path.join(dir, 'web', 'mock.js')).href)
    assert.equal(mock.buildState().launch.enabled, true)
    const tr = mock.createMockTransport({ lang: 'en', latency: 0 })
    let r = await tr.post('/api/action', { verb: 'launch_settings', args: { settings: { auto: false } } })
    assert.equal(r.ok, true)
    let st = (await tr.get('/api/state')).data
    assert.equal(st.launch.settings.auto, false)
    assert.equal(st.launch.auto, false)
    assert.deepEqual(st.launch.overridden, ['auto'])
    r = await tr.post('/api/route', { keys: ['task:demo'] })
    assert.equal(r.ok, false)
    assert.equal(r.error.code, 'launch_off')
    await tr.post('/api/action', { verb: 'launch_settings_reset', args: {} })
    st = (await tr.get('/api/state')).data
    assert.equal(st.launch.settings.auto, true)
    assert.deepEqual(st.launch.overridden, [])
    r = await tr.post('/api/route', { keys: ['task:demo'] })
    assert.equal(r.ok, true)
    assert.ok(['haiku', 'sonnet', 'opus'].includes(r.data.routes['task:demo'].model))
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
  const page = read('views/settings.js')
  assert.match(page, /export function SettingsPage\(\{ s, c \}\)/)
  assert.match(page, /const SECTIONS = \['setup', 'features', 'start', 'look', 'workspaces', 'machine', 'launch', 'ticker', 'guide', 'boards'\]/)          // the areas; a later one joins the list
  assert.match(page, /const AREAS = \{ setup: SetupArea, features: FeaturesArea, start: StartArea, look: LookArea, workspaces: WorkspaceSettings, machine: MachineSettings, launch: LaunchArea, ticker: TickerSettings, guide: GuideSettings, boards: BoardSettings \}/)
  // the ticker's group draws with the page's own parts, no copies of them
  for (const part of ['Switch', 'Card', 'Row']) assert.match(page, new RegExp(`^export function ${part}\\(`, 'm'), part)
  const tickerView = read('views/ticker.js')
  assert.match(tickerView, /^import \{ Card, Row, Switch \} from '\.\/settings\.js'/m)
  assert.doesNotMatch(tickerView, /function Ticker(Card|Row|Switch)\b/)
  assert.doesNotMatch(tickerView, /class="set-row|class=\$\{`panel set-card|role="switch"/)
  assert.match(page, /disabled=\$\{busy \|\| \(k !== 'enabled' && !on\)/)                  // the switches below the main one grey while it is off
  assert.match(page, /\$\{st\.auto \? html`/)                                               // Auto's details only while Auto is on
  assert.match(page, /import \{ TickerSettings \} from '\.\/ticker\.js'/)
  assert.match(page, /c\.resetLaunch\(\)/)
  assert.match(page, /overridden/)
  assert.match(read('components.js'), /s\.ui\.page === SETTINGS_PAGE\) return html`<\$\{SettingsPage\}/)
  const app = read('app.js')
  assert.match(app, /saveLaunch: async settings => \{\n\s+const r = await act\('launch_settings', \{ settings \}\)/)
  assert.match(app, /resetLaunch: async \(\) => \{\n\s+const r = await act\('launch_settings_reset', \{\}\)/)
})

test('settings: a change sends only what changed; Standard is no effort; the Jev name and bands are checked', () => {
  assert.deepEqual(logic.launchPatch('auto', false), { auto: false })
  assert.deepEqual(logic.launchPatch('default_effort', 'standard'), { default_effort: null })
  assert.deepEqual(logic.launchPatch('default_effort', 'high'), { default_effort: 'high' })
  assert.deepEqual(logic.launchPatch('jev_model', ' jev-1.14.0 '), { jev_model: 'jev-1.14.0' })
  for (const ok of ['jev-1.14.0', 'jev-2.0', 'jev-10.3.12']) assert.equal(logic.jevModelValid(ok), true, ok)
  for (const bad of ['jev', 'jev-1', 'Jev-1.2', 'jev-1.2.3.4', 'jev-1.x', '']) assert.equal(logic.jevModelValid(bad), false, bad)
  const bands = [{ below: 0.75, model: 'haiku', effort: 'medium' }, { below: 1.3, model: 'sonnet', effort: 'medium' }, { below: null, model: 'opus', effort: 'xhigh' }]
  assert.equal(logic.bandsProblem(bands), null)
  assert.equal(logic.bandsProblem([{ below: 1.3, model: 'sonnet' }, { below: 0.75, model: 'haiku' }, { below: null, model: 'opus' }]), 'order')
  assert.equal(logic.bandsProblem([{ below: 3.5, model: 'sonnet' }, { below: null, model: 'opus' }]), 'range')
  assert.equal(logic.bandsProblem([{ below: Number.NaN, model: 'sonnet' }, { below: null, model: 'opus' }]), 'range')
  assert.equal(logic.bandsProblem([{ below: 1, model: 'sonnet' }, { below: 2, model: 'opus' }]), 'last')
  for (const lang of ['en', 'de']) {
    const t = text.TABLES[lang]
    for (const k of ['title', 'launchTitle', 'reset', 'changed', 'jevModelBad', 'save']) assert.ok(t.settings[k], `${lang} ${k}`)
    for (const k of ['order', 'range', 'last']) assert.ok(t.settings.bandsBad[k], `${lang} ${k}`)
    for (const k of ['enabled', 'manual', 'auto', 'effort', 'default_model', 'default_effort', 'max_model', 'router', 'jev_model', 'jev_bands', 'haiku_map']) {
      assert.ok(t.settings.label[k], `${lang} label ${k}`)
      assert.ok(t.settings.explain[k], `${lang} explain ${k}`)
    }
  }
})

test('launch: Standard effort goes out explicitly; a missing effort only while the effort switch is off', () => {
  const args = { keys: ['task:a'] }
  const routes = { 'task:a': { title: 'A', status: 'ok', route: ROUTE } }
  assert.deepEqual(logic.withLaunch('do_it', args, LAUNCH, { launchModel: 'sonnet', launchEffort: 'standard' }, {}), { ...args, model: 'sonnet', effort: 'standard' })
  assert.deepEqual(logic.withLaunch('do_it', args, LAUNCH, { launchEffort: 'standard' }, routes), { ...args, model: 'sonnet', effort: 'standard' })
  assert.deepEqual(logic.withLaunch('do_it', args, { ...LAUNCH, auto: false }, {}, {}), { ...args, model: 'sonnet', effort: 'standard' })
  assert.equal('effort' in logic.withLaunch('do_it', args, { ...LAUNCH, effort: false }, { launchEffort: 'standard' }, {}), false)
})

test('launch: a launch event replaces the block and clears the recommendations', () => {
  assert.match(read('api.js'), /const EVENTS = \[[^\]]*'launch'/)
  const app = read('app.js')
  assert.match(app, /\n  launch\(l\) \{\n\s+clearRoutes\(l\)\n\s+\},/)
  assert.match(app, /function clearRoutes\(launch\) \{\n\s+routeGen \+= 1\n\s+store\.set\(s => \(\{ \.\.\.s, launch: launch \?\? s\.launch, launchRoutes: \{\} \}\)\)/)
  assert.match(app, /async function freshLaunch\(r\) \{[\s\S]*?clearRoutes\(launch\)/)
})

test('launch: an answer of /api/route that comes after the cache was cleared is dropped', () => {
  const route = read('app.js').match(/launchRoute: async items => \{[\s\S]*?\n  \},/)[0]
  // the generation is taken before the request and compared after it; nothing is written for an old one
  assert.ok(route.indexOf('const gen = routeGen') < route.indexOf('await api.route(keys)'))
  assert.match(route, /const res = await api\.route\(keys\)\n\s+if \(gen !== routeGen\) return/)
  assert.match(route, /put\(k => \(\{ title: titles\.get\(k\), status: 'loading' \}\)\)/)
})

// ---------------------------------------------------------------- the daily check names the model (triage)

const CHECK_SETTINGS = {
  triage_jev: false, max_model: 'opus',
  jev_bands: [{ below: 0.75, model: 'haiku', effort: 'medium' }, { below: 1.3, model: 'sonnet', effort: 'medium' },
    { below: 1.9, model: 'sonnet', effort: 'high' }, { below: 2.6, model: 'opus', effort: 'high' }, { below: null, model: 'opus', effort: 'xhigh' }],
  haiku_map: [{ model: 'haiku', effort: 'medium' }, { model: 'sonnet', effort: 'medium' }, { model: 'sonnet', effort: 'high' }, { model: 'opus', effort: 'high' }],
}
const CHECK_LAUNCH = { enabled: true, auto: true, manual: true, effort: true, settings: CHECK_SETTINGS }

test('triage: the model the check implies, as the server reckons it (model_route.from_check)', () => {
  const pick = (tri, launch = CHECK_LAUNCH) => logic.checkPick(tri, launch)
  // Haiku's level through the Haiku levels
  assert.deepEqual(pick({ doer: 'ai', level: 2, jev: 0.3 }), { model: 'sonnet', effort: 'high' })
  assert.deepEqual(pick({ doer: 'either', level: 0, jev: null }), { model: 'haiku', effort: 'medium' })
  // with triage_jev on, Jev's score through the bands; a level stands in where Jev gave nothing
  const jevOn = { ...CHECK_LAUNCH, settings: { ...CHECK_SETTINGS, triage_jev: true } }
  assert.deepEqual(pick({ doer: 'ai', level: 0, jev: 2.0 }, jevOn), { model: 'opus', effort: 'high' })
  assert.deepEqual(pick({ doer: 'ai', level: 0, jev: 2.6 }, jevOn), { model: 'opus', effort: 'xhigh' })
  assert.deepEqual(pick({ doer: 'ai', level: 1, jev: null }, jevOn), { model: 'sonnet', effort: 'medium' })
  assert.deepEqual(pick({ doer: 'ai', level: 1, jev: 3.5 }, jevOn), { model: 'sonnet', effort: 'medium' })
  // capped at max_model
  const capped = { ...jevOn, settings: { ...jevOn.settings, max_model: 'sonnet' } }
  assert.deepEqual(pick({ doer: 'ai', level: 0, jev: 2.9 }, capped), { model: 'sonnet', effort: 'xhigh' })
  assert.deepEqual(pick({ doer: 'ai', level: 3, jev: null }, { ...CHECK_LAUNCH, settings: { ...CHECK_SETTINGS, max_model: 'haiku' } }), { model: 'haiku', effort: 'high' })
  // effort only where the effort switch is on
  assert.deepEqual(pick({ doer: 'ai', level: 2 }, { ...CHECK_LAUNCH, effort: false }), { model: 'sonnet', effort: null })
  // nothing: you do it, no number, launch or Auto off, a level out of range or not whole
  for (const [tri, launch] of [[{ doer: 'you', level: 2 }], [{ doer: 'ai', level: null, jev: null }], [{ doer: 'ai' }],
    [{ doer: 'ai', level: 2 }, { ...CHECK_LAUNCH, enabled: false }], [{ doer: 'ai', level: 2 }, { ...CHECK_LAUNCH, auto: false }],
    [{ doer: 'ai', level: 2 }, null], [{ doer: 'ai', level: 4 }], [{ doer: 'ai', level: 1.5 }], [null]]) {
    assert.equal(pick(tri, launch === undefined ? CHECK_LAUNCH : launch), null, JSON.stringify([tri, launch]))
  }
  for (const lang of ['en', 'de']) {
    const t = text.TABLES[lang]
    assert.equal(logic.checkPickText({ model: 'sonnet', effort: 'high' }, t), lang === 'de' ? 'Sonnet · hoch' : 'Sonnet · high')
    assert.equal(logic.checkPickText({ model: 'opus', effort: null }, t), 'Opus')
    // the recommendation from the check and from a STATUS.md says so
    assert.equal(logic.routeText({ ...ROUTE, routed_by: 'check', level: 2 }, t, lang), lang === 'de' ? 'Auto: Sonnet · hoch (Prüfung)' : 'Auto: Sonnet · high (check)')
    assert.equal(logic.routeText({ ...ROUTE, routed_by: 'status', level: null }, t, lang), 'Auto: Sonnet · ' + (lang === 'de' ? 'hoch' : 'high') + ' (STATUS)')
  }
  // the hint stands on the triage marks of a row
  const gist = read('triage.js').match(/export function TriageGist\([\s\S]*?\n\}/)[0]
  assert.match(gist, /const pick = checkPick\(tri, s\.launch\)/)
  assert.match(gist, /checkPickText\(pick, t\)/)
})

test('settings: the daily check may ask Jev too, a switch below Auto, grey while launch or Auto is off', () => {
  const page = read('views/settings.js')
  assert.match(page, /changedMark\('auto', l\)[\s\S]*?<\$\{LRow\} k="triage_jev"/)
  assert.match(page, /\(k === 'triage_jev' && !st\.auto\)/)
  assert.match(page, /s\.jev\?\.ready \? null : html`<span class="muted small set-aside">\$\{w\.triageJevNeedsJev\}<\/span>`/)
  for (const lang of ['en', 'de']) {
    const t = text.TABLES[lang]
    assert.ok(t.settings.label.triage_jev && t.settings.explain.triage_jev && t.settings.triageJevNeedsJev, lang)
  }
  assert.equal(text.TABLES.de.settings.label.triage_jev, 'Jev bei der täglichen Prüfung mitbewerten')
  assert.equal(text.TABLES.en.settings.label.triage_jev, 'Also ask Jev in the daily check')
  assert.deepEqual(logic.launchPatch('triage_jev', true), { triage_jev: true })
})

// ---------------------------------------------------------------- the news ticker (work/tasks/cockpit-newsticker)

/** A start page store with nothing to report: every ticker rule stays quiet on it */
function quietStore(over = {}) {
  return {
    model: { pages: [], alarms: [], status: [], stale: false, returns: [], counts: { now: 0 },
      review: { running: null, error: null, last: null } },
    tabs: { tabs: [], error: null }, sessions: { sessions: [] }, agents: { peers: [], convs: [] },
    triage: { running: null, error: null }, loading: { pass: null, last_error: null },
    relay: { enabled: false, online: false }, jev: { enabled: false, ready: false }, notes: [], conn: 'open',
    workers: { status: 'idle', data: null },
    ticker: { enabled: true, settings: { status: { enabled: true, kinds: [...logic.TICKER_KINDS] } }, items: [],
      perf: { passes: [], outliers: [] }, limits: { timeout_ms: 120000 } },
    ...over,
  }
}

/** The one status item a store gives, by key */
const statusOf = (s, key) => logic.tickerStatus(s, NOW, logic.TICKER_KINDS).filter(x => x.key === key)

test('ticker: a quiet store says nothing; the kinds are the seven of the contract', () => {
  assert.deepEqual(logic.TICKER_KINDS, ['running', 'waiting', 'slow', 'failing', 'quota', 'offline', 'notes'])
  assert.deepEqual(logic.tickerStatus(quietStore(), NOW, logic.TICKER_KINDS), [])
})

test('ticker: without Due the sources, the pass, the load and the triage lead to the day status on Start (round 6 B)', () => {
  const off = over => quietStore({ work: { flow: { enabled: true }, views: ['files', 'flow'] }, ...over })
  const model = extra => ({ ...quietStore().model, ...extra })
  const start = { kind: 'page', id: '@start', at: '.day-status' }
  for (const [s, key] of [
    [off({ model: model({ status: [{ title: 'Mail', state: 'error', reason: 'token expired' }] }) }), 'sourceFailed'],
    [off({ model: model({ status: [{ title: 'Mail', state: 'error', reason: 'took longer than the time limit' }] }) }), 'sourceSlow'],
    [off({ model: model({ status: [{ title: 'Mail', status: 'skipped', reason: 'no such command' }] }) }), 'sourceCannotRun'],
    [off({ loading: { pass: null, last_error: { message: 'boom' } } }), 'loadFailed'],
    [off({ ticker: { ...quietStore().ticker, perf: { passes: [{ took_ms: 70000 }], outliers: [] } } }), 'passSlow'],
    [off({ triage: { running: true, error: null } }), 'triageRuns'],
    [off({ triage: { running: null, error: 'boom' } }), 'triageFailed'],
  ]) assert.deepEqual(statusOf(s, key)[0]?.target, start, key)
  // what waits on you still opens the work tab, and with Due on offer the status keeps it too
  assert.deepEqual(statusOf(off({ model: model({ counts: { now: 2 } }) }), 'waitsForYou')[0].target, { kind: 'page', id: 'briefing' })
  assert.deepEqual(statusOf(quietStore({ triage: { running: null, error: 'boom' } }), 'triageFailed')[0].target, { kind: 'page', id: 'briefing' })
  // the way there opens the page, then brings the part it names into view
  assert.match(read('views/home.js'), /case 'page': \{[\s\S]*?target\.at[\s\S]*?scrollIntoView/)
})

test('ticker: each status rule names its kind, tone and where a click leads', () => {
  const mk = over => quietStore(over)
  const model = extra => ({ ...quietStore().model, ...extra })
  const one = (s, key) => { const l = statusOf(s, key); assert.equal(l.length, 1, key); return l[0] }
  const check = (s, key, cat, tone, target) => {
    const it = one(s, key)
    assert.equal(it.cat, cat, key); assert.equal(it.tone, tone, key)
    if (target !== undefined) assert.deepEqual(it.target, target, key)
    return it
  }
  // 1 alarms
  check(mk({ model: model({ alarms: [{ page_id: 'systems', page_title: 'Systems', section_title: 'Checks', count: 1 }] }) }),
    'alarm', 'failing', 'bad', { kind: 'page', id: 'systems' })
  // 2 quota meters: bad at the bad mark, warn at the warn mark or when the pace runs over
  const quota = (value, elapsed = 0.9) => model({ pages: [{ id: 'usage', sections: [{ id: 'quota',
    items: [{ title: 'Week: 1 %', meter: { value, max: 100, unit: '%', elapsed, warn: 80, bad: 95, window_h: 168 } }] }] }] })
  const qb = check(mk({ model: quota(96) }), 'quota', 'quota', 'bad')
  assert.equal(qb.target.kind, 'info'); assert.equal(qb.target.page, 'usage'); assert.equal(qb.target.section, 'quota')
  check(mk({ model: quota(82) }), 'quota', 'quota', 'warn')
  check(mk({ model: quota(40, 0.2) }), 'quota', 'quota', 'warn')          // 40 % after a fifth of the window runs over
  assert.equal(statusOf(mk({ model: quota(40, 0.6) }), 'quota').length, 0)
  // 3 token outliers
  check(mk({ ticker: { ...quietStore().ticker, perf: { passes: [], outliers: [{ source: 'subagent', today: 9, usual: 2, factor: 4.5 }] } } }),
    'outlier', 'quota', 'warn', { kind: 'page', id: '@sessions' })
  // 4 a failed pass, 5 a pass that runs far longer than its estimate
  check(mk({ loading: { pass: null, last_error: { message: 'boom' } } }), 'loadFailed', 'failing', 'bad', { kind: 'page', id: 'briefing' })
  check(mk({ loading: { pass: 'full', started_ms: NOW - 40000, eta_ms: 10000 } }), 'loadSlow', 'slow', 'warn', null)
  assert.equal(statusOf(mk({ loading: { pass: 'full', started_ms: NOW - 20000, eta_ms: 10000 } }), 'loadSlow').length, 0)
  // 6 the last pass: near the time limit bad, over a minute warn
  const pass = took => mk({ ticker: { ...quietStore().ticker, perf: { passes: [{ kind: 'full', took_ms: 1000, ok: true }, { kind: 'full', took_ms: took, ok: true }], outliers: [] } } })
  check(pass(110000), 'passSlow', 'slow', 'bad', { kind: 'page', id: 'briefing' })
  check(pass(95000), 'passSlow', 'slow', 'warn')
  assert.equal(statusOf(pass(30000), 'passSlow').length, 0)
  // 7 a source in error: slow when it ran out of time, else failing
  check(mk({ model: model({ status: [{ title: 'Mail', state: 'error', reason: 'took longer than 60 s' }] }) }), 'sourceSlow', 'slow', 'warn', { kind: 'page', id: 'briefing' })
  check(mk({ model: model({ status: [{ title: 'Mail', state: 'error', reason: 'token expired' }] }) }), 'sourceFailed', 'failing', 'bad')
  // 8 stale, 9 connection down, 10 tabs unreadable
  check(mk({ model: model({ stale: true }) }), 'stale', 'failing', 'warn', null)
  check(mk({ conn: 'down' }), 'connDown', 'offline', 'bad', null)
  check(mk({ tabs: { tabs: [], error: 'no cmux' } }), 'tabsError', 'failing', 'bad', { kind: 'drawer', id: 'tabs' })
  // 11 to 13 the agent tabs
  const tab = (ref, state, extra = {}) => ({ ref, name: ref, state, waiting: false, long: null, is_control: false, ...extra })
  check(mk({ tabs: { tabs: [tab('a', 'waiting', { long: 'waiting' })] } }), 'tabLong', 'slow', 'warn', { kind: 'tab', ref: 'a' })
  check(mk({ tabs: { tabs: [tab('a', 'needs-you', { waiting: true })] } }), 'tabWaits', 'waiting', 'warn', { kind: 'tab', ref: 'a' })
  const three = mk({ tabs: { tabs: ['a', 'b', 'c'].map(r => tab(r, 'working')) } })
  assert.equal(statusOf(three, 'tabWorks').length, 3)
  assert.deepEqual(statusOf(three, 'tabWorks')[0].target, { kind: 'tab', ref: 'a' })
  const four = mk({ tabs: { tabs: ['a', 'b', 'c', 'd'].map(r => tab(r, 'working')) } })
  assert.equal(statusOf(four, 'tabWorks').length, 0)
  const many = check(four, 'tabsWork', 'running', 'info', { kind: 'drawer', id: 'tabs' })
  assert.deepEqual(many.vars, [4])
  assert.equal(statusOf(mk({ tabs: { tabs: [tab('c', 'working', { is_control: true })] } }), 'tabWorks').length, 0)   // the control tab is not news
  // 14 sessions at work
  const ss = check(mk({ sessions: { sessions: [{ status: 'busy', agents: { running_count: 2 }, workflows: [{}] }, { status: 'idle' }] } }),
    'sessions', 'running', 'info', { kind: 'page', id: '@sessions' })
  assert.deepEqual(ss.vars, [1, 3])
  assert.equal(statusOf(mk({ sessions: { sessions: [{ status: 'idle' }] } }), 'sessions').length, 0)
  // 15 the return channel, by live stage
  const ret = (stage, extra = {}) => mk({ model: model({ returns: [{ key: 'task:x', title: 'X', stage, at_ms: NOW - 1000, item: 'x', ...extra }] }) })
  check(ret('started'), 'returnWorks', 'running', 'info', { kind: 'row', key: 'task:x' })
  check(ret('result'), 'returnResult', 'waiting', 'ok')
  check(mk({ ...ret('started', { tab: { ref: 't1' } }), tabs: { tabs: [tab('t1', 'needs-you')] } }), 'returnAsks', 'waiting', 'warn', { kind: 'tab', ref: 't1' })
  check(ret('started', { at_ms: NOW - 600000 }), 'returnLost', 'failing', 'warn')
  // a tab that is gone is no target: the row opens instead; an answer that is there opens the answer
  check(ret('started', { at_ms: NOW - 600000, tab: { ref: 'gone' } }), 'returnLost', 'failing', 'warn', { kind: 'row', key: 'task:x' })
  check(ret('result', { tab: { ref: 'gone' }, result: { key: 'inbox:a1', text: 'done' } }), 'returnResult', 'waiting', 'ok', { kind: 'item', key: 'inbox:a1' })
  check(mk({ ...ret('result', { tab: { ref: 't1' } }), tabs: { tabs: [tab('t1', 'waiting')] } }), 'returnResult', 'waiting', 'ok', { kind: 'tab', ref: 't1' })
  assert.equal(logic.tickerStatus(ret('done'), NOW, logic.TICKER_KINDS).length, 0)
  // 16 what waits on you
  check(mk({ model: model({ counts: { now: 2 } }) }), 'waitsForYou', 'waiting', 'warn', { kind: 'page', id: 'briefing' })
  // 17 the task check
  const rv = review => mk({ model: model({ review }) })
  check(rv({ running: { started_ms: NOW }, error: null, last: null }), 'reviewRuns', 'running', 'info', { kind: 'review' })
  check(rv({ running: null, error: 'boom', last: null }), 'reviewFailed', 'failing', 'bad', { kind: 'review' })
  check(rv({ running: null, error: null, last: { to_close: 2 } }), 'toClose', 'waiting', 'info', { kind: 'review' })
  // 18 the daily check
  check(mk({ triage: { running: { started_ms: NOW } } }), 'triageRuns', 'running', 'info', { kind: 'page', id: 'briefing' })
  check(mk({ triage: { running: null, error: 'boom' } }), 'triageFailed', 'failing', 'bad')
  // 19 and 20 the agents
  check(mk({ agents: { peers: [{ id: 'peer-a', name: 'Peer A', reach: 'unreachable' }], convs: [] } }), 'peerDown', 'offline', 'warn', { kind: 'page', id: '@agents' })
  // the target stays @agents in either layout: it is a known page wherever a peer is, and the controller's
  // setPage opens the Chat's A2A area for it in the workspaces layout
  for (const rooms of [null, { layout: 'workspaces' }]) {
    const down = mk({ rooms, agents: { peers: [{ id: 'peer-a', reach: 'unreachable' }], convs: [] } })
    assert.equal(logic.tickerPage(down, '@agents', []), '@agents')
  }
  assert.equal(statusOf(mk({ agents: { peers: [{ id: 'peer-a', reach: 'ok' }], convs: [] } }), 'peerDown').length, 0)
  check(mk({ agents: { peers: [], convs: [{ id: 'c1', peer: 'peer-a', running: true, started_ms: NOW - 200000, turns: [{ q: 'x', at_ms: NOW - 200000 }] }] } }),
    'convSlow', 'slow', 'warn', { kind: 'conv', id: 'c1' })
  check(mk({ agents: { peers: [], convs: [{ id: 'c1', peer: 'peer-a', running: false, turns: [{ q: 'x', waiting: true }] }] } }),
    'convWaits', 'waiting', 'warn', { kind: 'conv', id: 'c1' })
  // 21 background jobs
  const runs = list => mk({ workers: { status: 'ok', data: { runs: list } } })
  check(runs([{ id: 'j', title: 'j', state: 'absent', strip: [] }]), 'jobFailed', 'failing', 'bad', { kind: 'workers' })
  check(runs([{ id: 'j', title: 'j', state: 'in_sync', strip: [{ verdict: 'ok' }, { verdict: 'failed' }] }]), 'jobFailed', 'failing', 'bad')
  check(runs([{ id: 'j', title: 'j', state: 'drifted', strip: [] }]), 'jobWarn', 'failing', 'warn')
  // an outage the engine files high is news in red; upkeep it files medium is no news at all
  check(runs([{ id: 'j', title: 'j', state: 'stopped', severity: 'high', strip: [] }]), 'jobFailed', 'failing', 'bad')
  assert.equal(statusOf(runs([{ id: 'j', title: 'j', state: 'drifted', severity: 'medium', strip: [] }]), 'jobWarn').length, 0)
  assert.equal(statusOf(runs([{ id: 'j', title: 'j', state: 'in_sync', strip: [{ verdict: 'ok' }] }]), 'jobFailed').length, 0)
  // 22 machines, clouds and LLM sources that are down
  const items = list => mk({ model: model({ pages: [{ id: 'sys', sections: [{ id: 'res', items: list }] }] }) })
  const off = check(items([{ id: 'machine:box', title: 'box', tone: 'bad' }]), 'offline', 'offline', 'bad')
  assert.equal(off.target.kind, 'info')
  assert.equal(statusOf(items([{ id: 'llm:openai:error', title: 'OpenAI', tone: 'bad' }]), 'offline').length, 1)
  assert.equal(statusOf(items([{ id: 'machine:box', title: 'box', tone: 'ok' }, { id: 'other:x', title: 'x', tone: 'bad' }]), 'offline').length, 0)
  // 23 Jev, 24 the control session, 25 notes
  check(mk({ jev: { enabled: true, ready: false } }), 'jevNotReady', 'failing', 'warn', { kind: 'page', id: '@jev' })
  check(mk({ relay: { enabled: true, online: false } }), 'controlOffline', 'offline', 'warn', { kind: 'claude' })
  const fresh = NOW - 60000
  const notes = statusOf(mk({ notes: [{ text: 'a', tone: 'bad', ms: fresh }, { text: 'b', tone: 'ok', ms: fresh }, { text: 'c', tone: 'warn', ms: fresh },
    { text: 'd', tone: 'warn', ms: fresh }, { text: 'e', tone: 'bad', ms: fresh }] }), 'note')
  assert.deepEqual(notes.map(n => n.vars[0]), ['c', 'd', 'e'])
  // only recent notes are news: an old one, and a server note replayed with ms 0, stay out of the band
  const aged = statusOf(mk({ notes: [{ text: 'old', tone: 'bad', ms: NOW - 16 * 60000 }, { text: 'replayed', tone: 'bad', ms: 0 },
    { text: 'nomark', tone: 'warn' }, { text: 'new', tone: 'warn', ms: NOW - 14 * 60000 }] }), 'note')
  assert.deepEqual(aged.map(n => n.vars[0]), ['new'])
  assert.equal(notes[0].cat, 'notes'); assert.equal(notes[2].tone, 'bad'); assert.equal(notes[0].target, null)
  // a note about a tab the status already names (it waits, it is long in one state) says it once, through the tab
  const tabNote = { text: 'Tab „ORBIT“ waits', tone: 'warn', ms: fresh, go: { kind: 'tab', ref: 's1' } }
  const twice = mk({ tabs: { tabs: [{ ref: 's1', name: 'ORBIT', state: 'needs-you', waiting: true }], error: null }, notes: [tabNote] })
  assert.deepEqual(logic.tickerStatus(twice, NOW, logic.TICKER_KINDS).filter(x => x.key === 'tabWaits' || x.key === 'note').map(x => x.key), ['tabWaits'])
  const other = mk({ tabs: { tabs: [{ ref: 's2', name: 'Other', state: 'needs-you', waiting: true }], error: null }, notes: [tabNote] })
  assert.equal(statusOf(other, 'note').length, 1)
  // a tab that only works does not stand in for its warning, nor does a waiting tab whose kind is switched off
  const works = mk({ tabs: { tabs: [{ ref: 's1', name: 'ORBIT', state: 'working' }], error: null }, notes: [tabNote] })
  assert.equal(statusOf(works, 'note').length, 1)
  assert.deepEqual(logic.tickerStatus(twice, NOW, ['notes']).map(x => x.key), ['note'])
  // the kinds filter leaves out whole categories
  const loud = mk({ conn: 'down', model: model({ counts: { now: 2 } }) })
  assert.deepEqual(logic.tickerStatus(loud, NOW, ['offline']).map(x => x.key), ['connDown'])
  assert.deepEqual(logic.tickerStatus(loud, NOW, []).map(x => x.key), [])
  // every key has a text in both languages, and the ids are unique
  const all = logic.tickerStatus(mk({ conn: 'down', model: model({ counts: { now: 2 }, stale: true }), notes: [{ text: 'n', tone: 'bad', ms: NOW }] }), NOW, logic.TICKER_KINDS)
  assert.equal(all.filter(x => x.key === 'note').length, 1)
  assert.equal(new Set(all.map(x => x.id)).size, all.length)
  for (const lang of ['en', 'de']) {
    for (const it of all) assert.ok(logic.tickerText(it, text.TABLES[lang]).length > 0, `${lang} ${it.key}`)
  }
})

test('ticker: a page target opens pages the controller routes itself, Today only for a name nowhere', () => {
  const s = quietStore({ model: { ...quietStore().model, pages: [{ id: 'work', group: 'work' }, { id: 'day1', group: 'day' }, { id: 'systems' }] } })
  const order = ['briefing', 'systems', '@sessions']
  assert.equal(logic.tickerPage(s, 'systems', order), 'systems')
  assert.equal(logic.tickerPage(s, 'work', order), 'work')         // a work page: setPage opens its view of the work tab
  assert.equal(logic.tickerPage(s, 'day1', order), 'day1')         // a day page: setPage opens Today itself
  assert.equal(logic.tickerPage(s, '@jev', order), '@jev')         // Jev, wherever it lives
  assert.equal(logic.tickerPage(s, '@sessions', order), '@sessions')
  assert.equal(logic.tickerPage(s, 'gone', order), 'briefing')
  assert.equal(logic.tickerPage({ model: null }, 'gone', []), 'briefing')
  // the band leads through goTo, which toasts and notes share (views/home.js)
  const tk = read('views/home.js')
  assert.match(tk, /case 'page': \{\s*const done = c\.setPage\(tickerPage\(s, target\.id, pageOrder\(s\)\)\)/)
  assert.match(tk, /case 'item': return c\.openItem\(target\.key, null\)/)
})

test('ticker: an older ticker state never replaces a newer one; refresh and edit answers leave the store to the event', () => {
  assert.equal(logic.newerTicker(null, { rev: 1 }), true)
  assert.equal(logic.newerTicker({ rev: 5 }, { rev: 4 }), false)
  assert.equal(logic.newerTicker({ rev: 5 }, { rev: 5 }), true)
  assert.equal(logic.newerTicker({ rev: 5 }, { rev: 6 }), true)
  assert.equal(logic.newerTicker({}, {}), true)                   // a server without rev: last one wins
  assert.equal(logic.newerTicker({ rev: 5 }, null), false)
  const app = read('app.js')
  assert.match(app, /ticker\(tk\) \{\n\s+store\.set\(s => \(newerTicker\(s\.ticker, tk\) \? \{ \.\.\.s, ticker: tk \} : s\)\)/)
  assert.match(app, /if \(newerTicker\(s\.ticker, r\?\.ticker\)\)/)
  // the answer of a refresh or an edit may arrive after the event that ended it: its state is not stored
  assert.match(app, /tickerRefresh: async \(\) => act\('ticker_refresh', \{\}\),/)
  assert.match(app, /tickerEdit: async \(\) => act\('ticker_edit', \{\}\),/)
})

test('ticker: items put bad before warn before info before ok, then the feeds; empty while off', () => {
  const feed = { id: 'f1', feed: 'demo', source: 'Demo', title: 'News', short: null, url: 'https://example.org/a', published_ms: NOW, fresh: false }
  const s = quietStore({ conn: 'down', model: { ...quietStore().model, counts: { now: 1 }, review: { running: { started_ms: NOW }, last: { to_close: 0 } },
    returns: [{ key: 'task:x', title: 'X', stage: 'result', at_ms: NOW }] } })
  s.ticker = { ...s.ticker, items: [feed, { ...feed, id: 'f2', url: 'javascript:alert(1)' }, feed] }
  const list = logic.tickerItems(s, NOW)
  assert.deepEqual(list.map(x => x.tone ?? 'feed'), ['bad', 'warn', 'info', 'ok', 'feed'])
  assert.equal(list.at(-1).kind, 'feed'); assert.equal(list[0].kind, 'status')
  assert.equal(list.filter(x => x.kind === 'feed').length, 1)                       // a bad link and a twin drop out
  assert.deepEqual(logic.tickerItems({ ...s, ticker: { ...s.ticker, enabled: false } }, NOW), [])
  assert.deepEqual(logic.tickerItems({ ...s, ticker: null }, NOW), [])
  const noStatus = { ...s, ticker: { ...s.ticker, settings: { status: { enabled: false, kinds: [...logic.TICKER_KINDS] } } } }
  assert.deepEqual(logic.tickerItems(noStatus, NOW).map(x => x.kind), ['feed'])
  const onlyWaiting = { ...s, ticker: { ...s.ticker, settings: { status: { enabled: true, kinds: ['waiting'] } } } }
  assert.ok(logic.tickerItems(onlyWaiting, NOW).filter(x => x.kind === 'status').every(x => x.cat === 'waiting'))
})

test('ticker: status and news split; the status list keeps the band order, the news only feeds', () => {
  const s = quietStore()
  s.conn = 'down'
  s.model = { ...s.model, counts: { now: 2 } }
  const feed = { id: 'f1', feed: 'demo-ai', source: 'Demo', title: 'T', url: 'https://example.org/a' }
  s.ticker = { ...s.ticker, items: [feed, { ...feed, id: 'f2', url: 'javascript:alert(1)' }] }
  const all = logic.tickerItems(s, NOW)
  assert.deepEqual(logic.tickerStatusItems(s, NOW), all.filter(x => x.kind === 'status'))
  assert.deepEqual(logic.tickerStatusItems(s, NOW).map(x => x.tone), ['bad', 'warn'])
  assert.deepEqual(logic.tickerFeedItems(s).map(x => x.id), ['f1'])
  assert.ok(logic.tickerFeedItems(s).every(x => x.kind === 'feed'))
  assert.deepEqual(logic.tickerStatusItems({ ...s, ticker: { ...s.ticker, enabled: false } }, NOW), [])
  assert.deepEqual(logic.tickerFeedItems({ ...s, ticker: { ...s.ticker, enabled: false } }), [])
  assert.deepEqual(logic.tickerStatusItems({ ...s, ticker: { ...s.ticker, settings: { status: { enabled: false } } } }, NOW), [])
  assert.deepEqual(logic.tickerStatusItems({ ...s, ticker: { ...s.ticker, settings: { status: { enabled: true, kinds: [] } } } }, NOW), [])
  assert.deepEqual(logic.tickerStatusItems({ ...s, ticker: null }, NOW), [])
})

/** The palette the server renders as /colors.css, resolved by design.py itself (fallback chain, dark set), so
 *  the test reads a DESIGN.md exactly as the page does. BRIDGE_DESIGN_MD points it at another DESIGN.md, e.g.
 *  the generic open-bridge one: BRIDGE_DESIGN_MD=/path/to/DESIGN.md node --test scripts/tests/<this file> */
function serverPalette() {
  const file = process.env.BRIDGE_DESIGN_MD || path.join(ROOT, 'DESIGN.md')
  const code = 'import json, sys\nfrom pathlib import Path\nfrom bridge_cockpit import design\n'
    + 'print(json.dumps(design.palette(design.front_matter(Path(sys.argv[1])))))'
  const out = execFileSync('python3', ['-c', code, file], {
    cwd: path.join(ROOT, 'scripts', 'lib'), encoding: 'utf8',
    env: { ...process.env, PYTHONPATH: path.join(ROOT, 'scripts', 'lib') },
  })
  return JSON.parse(out)
}

test('ticker: a feed keeps its source colour, one of three non-state tokens, the same on every load', () => {
  const ids = ['demo-ai', 'demo-research', 'demo-tools', 'openai', 'huggingface', 'tech-review', 'a', 'b']
  for (const id of ids) {
    assert.ok(logic.TICKER_SOURCE_TOKENS.includes(logic.tickerSourceToken(id)), id)
    assert.equal(logic.tickerSourceToken(id), logic.tickerSourceToken(id))
  }
  assert.ok(logic.TICKER_SOURCE_TOKENS.includes(logic.tickerSourceToken(undefined)))
  // the tokens look different in both modes once design.py has resolved the palette: a DESIGN.md that names
  // few keys (the generic open-bridge one has no colorsDark and no border-strong) falls back along CHAIN,
  // and two tokens that land on the same key would show one colour
  const pal = serverPalette()
  for (const mode of ['light', 'dark']) {
    const hex = logic.TICKER_SOURCE_TOKENS.map(k => pal[mode][k]?.toUpperCase())
    assert.ok(hex.every(Boolean), `${mode}: every token is in the palette`)
    assert.equal(new Set(hex).size, hex.length, `${mode}: the source tokens differ (${hex.join(', ')})`)
  }
  // no state tone (DESIGN.md: state colours only where the data IS a state): a source never reads as ok or a warning
  for (const k of logic.TICKER_SOURCE_TOKENS) assert.ok(!['danger', 'warning', 'success', 'info'].includes(k), k)
  // a palette may put secondary and accent close together, so each token tints its chip to a strength of its own
  const css = read('style.css')
  const mix = logic.TICKER_SOURCE_TOKENS.map(k => {
    const m = css.match(new RegExp(`\\.ticker-src\\.tk-${k} \\{ --tk: var\\(--${k}\\); --tk-mix: (\\d+)%; \\}`))
    assert.ok(m, k)
    return m[1]
  })
  assert.equal(new Set(mix).size, mix.length, 'each token its own tint strength')
  // the colour sits in a dot before the source's name, the name itself the surface's muted text
  assert.match(css, /\.ticker-src::before \{[^}]*background: var\(--tk, var\(--border-strong\)\)/)
  assert.match(read('views/ticker.js'), /ticker-src tk-\$\{tickerSourceToken\(it\.feed \?\? it\.source, order\)\}/)
})

test('ticker: the configured feeds take the source colours in turn, so the default feeds spread evenly', () => {
  // the ids the server ships when bridge-config.yaml names no feeds
  const py = fs.readFileSync(path.join(ROOT, 'scripts', 'lib', 'bridge_cockpit', 'ticker.py'), 'utf8')
  const defaults = py.slice(py.indexOf('DEFAULT_FEEDS = ['), py.indexOf(']', py.indexOf('DEFAULT_FEEDS = [')))
  const ids = [...defaults.matchAll(/"id": "([^"]+)"/g)].map(m => m[1])
  assert.ok(ids.length >= 4, ids.join(','))
  const n = logic.TICKER_SOURCE_TOKENS.length
  const tokens = ids.map(id => logic.tickerSourceToken(id, ids))
  // every round of n feeds uses every token once
  for (let i = 0; i + n <= ids.length; i += n) assert.equal(new Set(tokens.slice(i, i + n)).size, n, tokens.join(','))
  const counts = Object.values(tokens.reduce((a, k) => ({ ...a, [k]: (a[k] ?? 0) + 1 }), {}))
  assert.ok(Math.max(...counts) - Math.min(...counts) <= 1, tokens.join(','))
  // the same order gives the same colours, an id outside it keeps its plain hash
  assert.deepEqual(ids.map(id => logic.tickerSourceToken(id, [...ids])), tokens)
  assert.equal(logic.tickerSourceToken('elsewhere', ids), logic.tickerSourceToken('elsewhere'))
  // the demo's three feeds take three different colours
  const demo = ['demo-ai', 'demo-research', 'demo-tools']
  assert.equal(new Set(demo.map(id => logic.tickerSourceToken(id, demo))).size, 3)
  // the band passes the configured order, disabled feeds included, so switching one off moves no colour
  assert.match(read('views/ticker.js'), /const order = \(tk\?\.settings\?\.feeds \?\? \[\]\)\.map\(f => f\.id\)/)
})

test('ticker: duration clamps, a patch sends whole sub blocks, a feed is checked like the server does', () => {
  assert.equal(logic.tickerDuration(7000, 'normal'), 100)
  assert.equal(logic.tickerDuration(100, 'fast'), 20)
  assert.equal(logic.tickerDuration(1e6, 'slow'), 600)
  assert.equal(logic.tickerDuration(4000, 'slow'), 100)
  assert.equal(logic.tickerDuration(4000, 'unknown'), logic.tickerDuration(4000, 'normal'))
  const cur = { enabled: true, speed: 'normal', status: { enabled: true, kinds: ['running'] }, editor: { enabled: true, interests: '', max_picks: 12, shorten: true } }
  assert.deepEqual(logic.tickerPatch('enabled', false, cur), { enabled: false })
  assert.deepEqual(logic.tickerPatch('speed', 'fast', cur), { speed: 'fast' })
  assert.deepEqual(logic.tickerPatch('editor.interests', '  agents ', cur), { editor: { enabled: true, interests: 'agents', max_picks: 12, shorten: true } })
  assert.deepEqual(logic.tickerPatch('status.kinds', ['slow'], cur), { status: { enabled: true, kinds: ['slow'] } })
  assert.deepEqual(logic.tickerPatch('feeds', [{ id: ' a ', name: ' A ', url: ' https://example.org/f ', enabled: true }], cur),
    { feeds: [{ id: 'a', name: 'A', url: 'https://example.org/f', enabled: true }] })
  const ok = { id: 'demo-1', name: 'Demo', url: 'https://example.org/feed.xml', enabled: true }
  assert.equal(logic.tickerFeedValid(ok), true)
  assert.equal(logic.tickerFeedValid({ ...ok, url: 'http://example.org/rss' }), true)
  for (const url of ['javascript:alert(1)', 'ftp://example.org/x', 'https://user:pw@example.org/x', 'https://user@example.org/x',
    'file:///etc/passwd', 'https://exa mple.org/', '', 'not a url', `https://example.org/${'a'.repeat(500)}`]) {
    assert.equal(logic.tickerFeedValid({ ...ok, url }), false, url)
  }
  for (const id of ['', 'Demo', '-a', 'a_b', 'a'.repeat(41)]) assert.equal(logic.tickerFeedValid({ ...ok, id }), false, id)
  for (const name of ['', ' ', 'x'.repeat(61), 'a\u0007b']) assert.equal(logic.tickerFeedValid({ ...ok, name }), false, JSON.stringify(name))
  assert.equal(logic.tickerFeedValid(null), false)
})

/** The source of each call of fn(...) in src, its parentheses balanced */
function callBodies(src, fn) {
  const out = []
  for (const m of src.matchAll(new RegExp(`\\b${fn}\\(`, 'g'))) {
    let depth = 0
    let i = m.index + m[0].length - 1
    for (; i < src.length; i += 1) {
      if (src[i] === '(') depth += 1
      else if (src[i] === ')') { depth -= 1; if (depth === 0) break }
    }
    out.push(src.slice(m.index, i + 1))
  }
  return out
}

test('ticker: wired into both start page layouts, the store, the events; links open safely; Haiku only on a click', () => {
  const home = read('views/home.js')
  assert.match(home, /import \{ TickerBand, TickerStatusList \} from '\.\/ticker\.js'/)
  // on the stage the news run beside the greeting, inside .stage-term; nothing of the ticker under the circle
  const stage = read('views/stage.js')
  assert.match(stage, /import \{ TickerBand, TickerStatusList \} from '\.\/ticker\.js'/)
  const term = stage.slice(stage.indexOf('<div class="stage-term">'), stage.indexOf('<div class="stage-body">'))
  assert.ok(term.length > 0, 'stage-term stands before stage-body')
  assert.match(term, /<div class="stage-greet">[\s\S]*?<\$\{StagePrompt\}/)
  assert.doesNotMatch(stage, /stage-tools|openSettings\('start'\)/)
  assert.doesNotMatch(stage.slice(stage.indexOf('<div class="stage-body">')), /TickerBand/)
  // the status stands still in the live section of the side card, above the live feed
  assert.match(stage, /<div class="feed">\n\s+<h3 class="label-caps feed-head">[^\n]*<\/h3>\n\s+<\$\{TickerStatusList\} s=\$\{s\} c=\$\{c\} \/>\n\s+\$\{\(s\.feed/)
  // under status rows the live feed does not say "quiet": a short line of its own, the long one only when both are empty
  assert.match(stage, /: tickerStatusItems\(s, s\.now \|\| Date\.now\(\)\)\.length \? html`<p class="stage-row-sub">\$\{h\.liveQuiet\}<\/p>`\n\s+: html`<p class="stage-row-sub">\$\{h\.liveEmpty\}<\/p>`/)
  for (const lang of ['en', 'de']) {
    const q = text.TABLES[lang].home.liveQuiet
    assert.equal(typeof q, 'string', lang)
    assert.ok(q.length < text.TABLES[lang].home.liveEmpty.length / 2, lang)
    assert.doesNotMatch(q, /^(Quiet|Ruhig)/, lang)
  }
  // the tiles view: the news under the greeting only when switched on for the start page, the status under it
  // (where the news band shows on the start page, and only when switched on there, is a render test)
  assert.doesNotMatch(home, /home bridge-home`\}>\n\s+<\$\{TickerBand\}/)
  const tk = read('views/ticker.js')
  assert.match(tk, /export function TickerBand\(\{ s, c, only \}\)/)
  assert.match(tk, /export function TickerStatusList\(\{ s, c \}\)/)
  assert.match(tk, /const STATUS_MAX = 6\b/)
  assert.match(tk, /export function TickerSettings\(\{ s, c \}\)/)
  for (const a of tk.matchAll(/<a [^>]*>/g)) {
    assert.match(a[0], /target="_blank"/, a[0]); assert.match(a[0], /rel="noopener noreferrer"/, a[0])
  }
  assert.ok([...tk.matchAll(/<a [^>]*>/g)].length >= 1)
  assert.doesNotMatch(tk, /window\.open|style=/)
  assert.match(tk, /aria-hidden="true" inert/)
  assert.match(read('api.js'), /const EVENTS = \[[^\]]*'ticker'[^\]]*\]/)
  const app = read('app.js')
  assert.match(app, /ticker: payload\.ticker \?\? s\.ticker/)
  assert.match(app, /ticker: null,/)
  assert.match(app, /ticker\(tk\) \{/)
  for (const verb of ['ticker_settings', 'ticker_settings_reset', 'ticker_refresh', 'ticker_edit']) assert.match(app, new RegExp(`act\\('${verb}'`))
  for (const src of [tk, app]) {
    for (const fn of ['useEffect', 'setInterval', 'setTimeout']) {
      for (const body of callBodies(src, fn)) assert.doesNotMatch(body, /tickerEdit|ticker_edit|\/api\/ticker/, body.slice(0, 80))
    }
  }
  assert.match(tk, /onClick=\$\{\(\) => c\.tickerEdit\(\)\}/)
  const css = read('style.css')
  assert.match(css, /@keyframes ticker-run/)
  assert.doesNotMatch(css, /\.stage-body > \.ticker|\.stage-body > \.stage-side/)
  // two columns only where the stage is wide, by the home container, never the viewport
  assert.match(css, /@container home \(min-width: \d+px\) \{[^}]*\.stage-term \{[^}]*grid-template-columns/)
  assert.match(css, /\.stage-term > \.ticker \{[^}]*min-width: 0/)
  assert.match(css, /\.ticker-src::before \{[^}]*var\(--tk/)
  assert.match(css, /\.ticker-status-list \{/)
  assert.match(css, /@media \(prefers-reduced-motion: reduce\) \{[^}]*\.ticker-track \{[^}]*animation: none/)
  // hover, keyboard focus and the Pause button (WCAG 2.2.2) all stop the band
  assert.match(css, /\.ticker:hover \.ticker-track, \.ticker:focus-within \.ticker-track, \.ticker\.is-paused \.ticker-track \{ animation-play-state: paused; \}/)
  for (const lang of ['en', 'de']) {
    const t = text.TABLES[lang].ticker
    for (const k of ['label', 'edit', 'editing', 'refresh', 'refreshing', 'fresh', 'newsLabel', 'statusLabel', 'less']) assert.ok(t[k], `${lang} ${k}`)
    assert.match(t.more(3), /3/)
    // the band is off the start page unless switched on there, as one line under the head (kept per browser)
    assert.match(t.settings.explain.onStart, lang === 'de' ? /Startseite/ : /start page/)
    assert.ok(t.settings.label.onStart, lang)
    for (const k of logic.TICKER_KINDS) assert.ok(t.settings.kind[k], `${lang} kind ${k}`)
    for (const k of ['enabled', 'speed', 'max_items', 'per_feed', 'refresh_minutes', 'feeds', 'status', 'kinds', 'interests', 'max_picks', 'shorten']) {
      assert.ok(t.settings.label[k], `${lang} label ${k}`); assert.ok(t.settings.explain[k], `${lang} explain ${k}`)
    }
  }
})

test('ticker: the demo saves and resets its settings, refreshes and edits with invented titles', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'bridge-cockpit-ticker-'))
  try {
    fs.cpSync(WEB, path.join(dir, 'web'), { recursive: true })
    fs.writeFileSync(path.join(dir, 'web', 'package.json'), '{"type":"module"}')
    const mock = await import(pathToFileURL(path.join(dir, 'web', 'mock.js')).href)
    const st0 = mock.buildState()
    assert.equal(st0.ticker.enabled, true)
    assert.ok(st0.ticker.items.length >= 3)
    assert.ok(st0.ticker.perf.passes.some(p => p.took_ms === 95000))
    assert.equal(typeof st0.ticker.rev, 'number')             // like the server: newerTicker compares it
    const revs = []
    const tr = mock.createMockTransport({ lang: 'en', latency: 0 })
    const events = []
    tr.events(new Proxy({}, { get: (_, name) => p => events.push([name, p]) }), () => {})
    let r = await tr.post('/api/action', { verb: 'ticker_settings', args: { settings: { speed: 'fast' } } })
    assert.equal(r.ok, true)
    assert.equal(r.data.ticker.settings.speed, 'fast')
    revs.push(r.data.ticker.rev)
    let st = (await tr.get('/api/state')).data
    assert.deepEqual(st.ticker.overridden, ['speed'])
    await tr.post('/api/action', { verb: 'ticker_settings_reset', args: {} })
    st = (await tr.get('/api/state')).data
    assert.deepEqual(st.ticker.overridden, [])
    assert.equal(st.ticker.settings.speed, 'normal')
    revs.push(st.ticker.rev)
    r = await tr.post('/api/action', { verb: 'ticker_refresh', args: {} })
    assert.equal(r.data.ticker.refreshing, true)
    revs.push(r.data.ticker.rev)
    r = await tr.post('/api/action', { verb: 'ticker_edit', args: {} })
    assert.ok(r.data.ticker.editor.running)
    revs.push(r.data.ticker.rev)
    await new Promise(res => setTimeout(res, 50))      // the demo refreshes after 1.5 s at latency 1, at once at 0
    const last = events.filter(([n]) => n === 'ticker').at(-1)?.[1]
    assert.ok(last, 'a ticker event came')
    assert.equal(last.editor.running, null)
    assert.ok(last.editor.last && last.editor.last.picked > 0)
    assert.ok(last.items.some(x => x.short))
    assert.equal(last.refreshing, false)
    revs.push(last.rev)
    assert.ok(revs.every((v, i) => typeof v === 'number' && (i === 0 || v > revs[i - 1])), revs.join(','))
    // each later state passes newerTicker over the earlier one, never the other way round
    assert.ok(logic.newerTicker({ rev: revs[0] }, { rev: revs.at(-1) }) && !logic.newerTicker({ rev: revs.at(-1) }, { rev: revs[0] }))
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

// Every route the server answers, read from its source: what the page may ask, the mock answers too.
// /api/events is the event stream (the transport's events()), /api/health is for scripts, never the page.
// /api/flow/doc streams a document's bytes into a tab of its own: the page never fetches it, it links it (api.docHref,
// in the demo a Blob of invented text through transport.href).
const MOCK_ROUTE_ALLOW = new Set(['GET /api/events', 'GET /api/health', 'GET /api/flow/doc'])

// Reads the routes out of the handler source. A route the class misses would be skipped in silence,
// so every `path == "/api/` and every jev route literal must come out as a route, or the reader throws.
function extractRoutes(server, jev) {
  const postAt = server.indexOf('    def post(self)')
  assert.ok(postAt > 0, 'server.py has its post handler')
  const out = []
  for (const m of server.matchAll(/path == "(\/api\/[a-z0-9_/-]+)"/g)) out.push(`${m.index < postAt ? 'GET' : 'POST'} ${m[1]}`)
  const written = server.split('path == "/api/').length - 1
  assert.equal(out.length, written, `server.py has ${written} route comparisons, ${out.length} read: a route the reader cannot read`)
  const jevRoutes = jev.match(/if path not in \(([^)]*)\)/)
  assert.ok(jevRoutes, 'jev.py names its routes')
  const jevOut = [...jevRoutes[1].matchAll(/"(\/api\/jev\/[a-z0-9_/-]+)"/g)].map(m => `POST ${m[1]}`)
  const jevWritten = jevRoutes[1].split('"/api/').length - 1
  assert.equal(jevOut.length, jevWritten, `jev.py names ${jevWritten} routes, ${jevOut.length} read: a route the reader cannot read`)
  return [...new Set([...out, ...jevOut])]
}

function serverRoutes() {
  const server = fs.readFileSync(path.join(ROOT, 'scripts', 'lib', 'bridge_cockpit', 'server.py'), 'utf8')
  const jev = fs.readFileSync(path.join(ROOT, 'scripts', 'lib', 'bridge_cockpit', 'jev.py'), 'utf8')
  return extractRoutes(server, jev)
}

test('mock parity: the route reader sees every route spelling, and refuses one it cannot read', () => {
  const server = [
    '    def get(self):', '        if path == "/api/state":', '        elif path == "/api/new-thing2":',
    '    def post(self):', '        if path == "/api/do_it":',
  ].join('\n')
  const jev = 'if path not in ("/api/jev/run", "/api/jev/re-rank"):'
  assert.deepEqual(extractRoutes(server, jev).sort(),
    ['GET /api/new-thing2', 'GET /api/state', 'POST /api/do_it', 'POST /api/jev/re-rank', 'POST /api/jev/run'])
  assert.throws(() => extractRoutes(server + '\n        elif path == "/api/Odd.Name":', jev), /route the reader cannot read/)
})

test('mock parity: every server route has a well-formed mock answer, unless it is allowlisted', async () => {
  const routes = serverRoutes()
  for (const r of ['GET /api/usage', 'GET /api/graph', 'GET /api/graph/node', 'GET /api/history', 'GET /api/agents',
    'GET /api/ticker', 'POST /api/triage/run', 'POST /api/jev/run', 'POST /api/jev/rank']) assert.ok(routes.includes(r), `found ${r}`)
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'bridge-cockpit-parity-'))
  try {
    fs.cpSync(WEB, path.join(dir, 'web'), { recursive: true })
    fs.writeFileSync(path.join(dir, 'web', 'package.json'), '{"type":"module"}')
    const mock = await import(pathToFileURL(path.join(dir, 'web', 'mock.js')).href)
    const tr = mock.createMockTransport({ lang: 'en', latency: 0 })
    const st = (await tr.get('/api/state')).data
    const page = st.model.pages.find(p => p.sections.length)
    const jevPage = st.model.pages.find(p => p.jev)
    const node = (await tr.get('/api/graph')).data?.nodes?.[0]?.id ?? ''
    const inbox = st.model.sections.flatMap(s => s.rows).find(r => r.inbox_id)
    const query = {
      '/api/page': `page=${page.id}&section=${page.sections[0].id}`, '/api/tab/screen': `ref=${encodeURIComponent(st.tabs.tabs[0].ref)}`,
      '/api/task': 'slug=demo-task', '/api/find': 'q=demo', '/api/timeline': 'q=demo', '/api/inbox': `id=${inbox.inbox_id}`, '/api/github': `ref=${encodeURIComponent('example/repo#12')}`,
      '/api/graph/node': `id=${encodeURIComponent(node)}`, '/api/flow/activity': 'key=task:demo-task', '/api/a2a/exchange': 'id=tsk-demo-0007',
    }
    const body = {
      '/api/action': { verb: 'snapshot_list', args: {} }, '/api/ask': { kind: 'free', args: { text: 'hi' }, via: 'quick' },
      '/api/route': { keys: ['task:demo-task'] }, '/api/reload': {}, '/api/triage/run': { fresh: false },
      '/api/jev/run': {}, '/api/jev/rank': { page: jevPage?.id ?? '', force: true },
      '/api/flow/attach': { key: 'task:demo-task', name: 'notes.txt', data: 'aGk=' },
    }
    for (const route of routes) {
      if (MOCK_ROUTE_ALLOW.has(route)) continue
      const [method, p] = route.split(' ')
      const res = method === 'GET' ? await tr.get(query[p] ? `${p}?${query[p]}` : p) : await tr.post(p, body[p] ?? {})
      assert.notEqual(res.error?.message, 'unknown path', `${route}: the mock has no answer; add one to mock.js or allowlist it here`)
      assert.equal(res.ok, true, `${route}: ${JSON.stringify(res.error)}`)
      assert.notEqual(res.data?.ok, false, route)
    }
    // the shapes the pages read: usage.view(), graph.view() and node(), history, agents, ticker, triage, a Jev order
    const usage = (await tr.get('/api/usage')).data.usage
    assert.equal(usage.days.length, 7)
    for (const d of usage.days) for (const k of ['session', 'subagent', 'worker']) assert.equal(typeof d.sources[k].output, 'number', `${d.day} ${k}`)
    assert.ok(logic.stackBars(usage.days, d => logic.usageParts(d, 'source')).max > 0, 'the usage card draws bars')
    const graph = (await tr.get('/api/graph')).data
    const ids = new Set(graph.nodes.map(n => n.id))
    assert.ok(graph.nodes.length >= 8 && graph.edges.length >= 6)
    for (const n of graph.nodes) assert.ok(logic.GRAPH_GROUPS.includes(n.group), n.id)
    for (const e of graph.edges) assert.ok(ids.has(e.s) && ids.has(e.t), `${e.s} -> ${e.t}`)
    const detail = (await tr.get(`/api/graph/node?id=${encodeURIComponent(node)}`)).data
    assert.equal(detail.id, node)
    assert.equal(typeof detail.text, 'string')
    assert.ok(Array.isArray(detail.out) && Array.isArray(detail.in) && detail.out.length + detail.in.length > 0)
    assert.equal((await tr.get('/api/graph/node?id=nowhere.md')).error.code, 'not_found')
    const history = (await tr.get('/api/history')).data.entries
    assert.ok(history.length >= 2)
    for (const e of history) assert.ok(typeof e.at_ms === 'number' && e.items.length && e.items.every(it => it.title && it.kind && it.did), e.id)
    const agents = (await tr.get('/api/agents')).data
    assert.ok(agents.peers.length >= 1 && agents.peers.every(p => p.id && p.reach))
    assert.ok(agents.convs.every(c => agents.peers.some(p => p.id === c.peer) && c.turns.length))
    assert.deepEqual(st.agents.peers.map(p => p.id), agents.peers.map(p => p.id), 'the state carries the same peers')
    assert.ok((await tr.get('/api/ticker')).data.ticker.items.length >= 3)
    assert.ok(Object.keys(st.triage.items).length >= 3, 'the state carries a triage')
    const tri = await tr.post('/api/triage/run', { fresh: false })
    assert.equal(tri.status, 202)
    assert.ok(tri.data.triage.running)
    assert.ok(jevPage, 'a page with jev: in the mock')
    const order = (await tr.post('/api/jev/rank', { page: jevPage.id, force: true })).data.order
    assert.ok(order.items.length >= 1 && order.items.every((x, i) => x.rank === i + 1 && x.key))
    assert.equal(order.first, order.items[0].key)
    const kept = (await tr.post('/api/jev/rank', { page: jevPage.id, force: false })).data.order
    assert.equal(kept.at_ms, order.at_ms, 'without force the kept order comes back')
    assert.equal((await tr.post('/api/jev/rank', { page: 'nowhere' })).error.code, 'not_found')
    // a close lands in the history with its undo, and the undo takes it back
    await tr.post('/api/action', { verb: 'done', args: { key: inbox.key } })
    const top = (await tr.get('/api/history')).data.entries[0]
    assert.deepEqual([top.verb, top.items[0].key, top.items[0].undo], ['done', inbox.key, { verb: 'inbox_reopen', args: { id: inbox.inbox_id } }])
    await tr.post('/api/action', { verb: 'inbox_reopen', args: { id: inbox.inbox_id } })
    assert.equal(typeof (await tr.get('/api/history')).data.entries[0].items[0].undone_ms, 'number')
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

test('ticker names a token source as the usage page does, not by its raw id', () => {
  const it = { key: 'outlier', vars: ['worker', 6.9] }
  assert.match(logic.tickerText(it, text.TABLES.de), /Programme \(claude -p\)/)
  assert.match(logic.tickerText(it, text.TABLES.en), /Programs \(claude -p\)/)
  assert.doesNotMatch(logic.tickerText({ key: 'outlier', vars: ['subagent', 2] }, text.TABLES.de), /von subagent/)
})

test('a page of group day opens where its sections stand: Due when the work tab offers it, else the start page', () => {
  assert.equal(logic.dayPagesOnWork(['due', 'flow']), true)
  assert.equal(logic.dayPagesOnWork(['flow']), false)
  assert.equal(logic.dayPagesOnWork([]), false)
})

test('settings: every choice of the start page is explained in both languages', () => {
  const ids = logic.homeCatalog({ pages: [] }).filter(x => ['shelf', 'option', 'core', 'desk'].includes(x.kind)).map(x => x.id)
  for (const lang of ['en', 'de']) {
    const w = text.TABLES[lang].settings
    for (const id of ['start', 'look', 'launch']) assert.ok(w.section[id].title && w.section[id].sub, `${lang} ${id}`)
    for (const id of ids.filter(x => !['o:stage', 'o:classic', 'o:list', 'o:focusview'].includes(x))) assert.ok(w.explainOption[id], `${lang} ${id}`)
    for (const k of ['quota', 'count', 'page']) assert.ok(w.kind[k], `${lang} ${k}`)
  }
})

test('ticker: a new duration keeps the band where it stands instead of jumping', () => {
  // half way through a 100 s pass stays half way through a 200 s one
  assert.equal(logic.tickerResume(50000, 100, 200), 100000)
  // past one pass it keeps only the part of the current pass
  assert.equal(logic.tickerResume(250000, 100, 100), 50000)
  // nothing known yet: start from the beginning
  assert.equal(logic.tickerResume(null, 100, 200), 0)
  assert.equal(logic.tickerResume(1000, 0, 200), 0)
  const tk = read('views/ticker.js')
  assert.match(tk, /tickerResume\(/)        // the band uses it when its duration changes
})

test('drop: the scope a reason mutes is the one inbox.py writes', () => {
  const item = { from: 'mini/daily-health', key: 'mini-health:crash:1a20', kind: 'finding' }
  assert.deepEqual(logic.muteScope(item, 'family'), { source: 'mini/daily-health', key_prefix: 'mini-health:crash:' })
  assert.deepEqual(logic.muteScope({ ...item, key: 'plain' }, 'family'), { source: 'mini/daily-health', kind: 'finding' })
  assert.deepEqual(logic.muteScope({ ...item, key: null }, 'family'), { source: 'mini/daily-health', kind: 'finding' })
  assert.deepEqual(logic.muteScope({ ...item, key: 'a:b:' }, 'family'), { source: 'mini/daily-health', key_prefix: 'a:' })
  assert.deepEqual(logic.muteScope(item, 'source'), { source: 'mini/daily-health', days: 30 })
  assert.equal(logic.muteScope(item, 'once'), null)
  assert.equal(logic.muteScope(item, 'duplicate'), null)
  assert.equal(logic.muteScope({ key: 'a:b' }, 'family'), null)   // no source, nothing to say
})

test('noise: only sources a person dropped from, most clicks first, at most eight', () => {
  const src = (source, filed, dropped, extra = {}) => ({ source, filed, dropped, muted: 0, done: 0, open: 0,
    share: filed ? Math.round(dropped / filed * 100) / 100 : 0, reasons: {}, ...extra })
  const noise = { days: 30, mutes: [], sources: [src('a', 4, 3), src('b', 30, 0), src('c', 2, 2), src('d', 10, 1, { muted: 4 })] }
  const rows = logic.noiseRows(noise)
  assert.deepEqual(rows.map(r => r.source), ['a', 'c', 'd'])
  assert.deepEqual(rows.map(r => r.percent), [75, 100, 10])
  const many = { days: 30, mutes: [], sources: Array.from({ length: 12 }, (_, i) => src(`s${i}`, 5, 1)) }
  assert.equal(logic.noiseRows(many).length, 8)
  assert.deepEqual(logic.noiseRows(null), [])
})

test('drop: an inbox row asks why, from the close menu and from the c key', () => {
  const app = read('app.js')
  const overlays = read('views/overlays.js')
  assert.match(app, /case 'drop':\s*\n\s*return row\.inbox_id \? ctl\.askDrop\(row\) : act\('drop', \{ key: row\.key \}\)/)
  assert.match(app, /c\?\.kind === 'drop'/)
  assert.match(overlays, /conf\.kind === 'drop'\) return html`<\$\{DropDialog\}/)
  assert.match(read('views/day.js'), /c\.askDrop\(one\)/)
  for (const lang of ['en', 'de']) {
    const t = text.TABLES[lang]
    for (const r of ['once', 'duplicate', 'family', 'source']) assert.ok(t.dropReason[r], `${lang} dropReason.${r}`)
  }
})

test('noise: the overview page shows the noise card and lifts a mute through the action', () => {
  // the profile places the live cards (`cards:`); a page with overview and no cards keeps usage and noise at its end
  assert.match(read('components.js'), /const cards = cardPlan\(page\)/)
  assert.match(read('views/pages.js'), /id === 'noise'\) return html`<\$\{NoiseCard\} page=\$\{page\} s=\$\{s\} c=\$\{c\} \/>`/)
  assert.match(read('views/pages.js'), /export function NoiseCard/)
  assert.match(read('app.js'), /api\.get\('\/api\/inbox\/noise'\)/)
  assert.match(read('app.js'), /act\('inbox_unmute', \{ id \}\)/)
})

test('github rows: the board priority shows as a chip and sorts P1 before P2 before P3 within a board', () => {
  const row = (n, priority, state = 'ready', changed = '2026-10-0' + n) => ({ index: n, gh: { priority, state, changed } })
  const rows = [row(1, 'P3'), row(2, null), row(3, 'P1'), row(4, 'P2'), row(5, 'P1', 'blocked')]
  // by priority: the lowest number first, a row without one last; equal ones in the work's order, then newest
  assert.deepEqual(logic.ghSortRows(rows, 'priority').map(r => r.index), [5, 3, 4, 1, 2])
  // the other orders stay as they were
  assert.deepEqual(logic.ghSortRows(rows, 'recent').map(r => r.index), [5, 4, 3, 2, 1])
  assert.deepEqual(logic.ghSortRows(rows, 'state').map(r => r.index), [5, 4, 3, 2, 1])
  assert.ok(logic.prioRank('P0') < logic.prioRank('P1') && logic.prioRank('P9') < logic.prioRank('High'))
  assert.ok(logic.prioRank('Low') < logic.prioRank(null))
  const gh = read('views/github.js')
  assert.match(gh, /<\$\{PrioChip\} priority=\$\{g\.priority\} \/>/)
  assert.match(gh, /ghSortRows\(/)
  for (const lang of ['en', 'de']) assert.ok(text.TABLES[lang].gh.sort.priority, lang)
})

test('github rows: Oldest first puts the row opened longest ago on top, to work through and close old ones', () => {
  const row = (n, created, changed) => ({ index: n, gh: { state: 'ready', created, changed } })
  const rows = [row(1, '2026-05-01T08:00', '2026-10-01T08:00'), row(2, null, '2026-10-02T08:00'),
    row(3, '2025-12-01T08:00', '2026-10-03T08:00'), row(4, '2026-05-01T08:00', '2026-10-04T08:00'),
    row(5, '2026-08-01T08:00', null)]
  // opened longest ago first; opened the same day: the one quiet the longest first; a row that does not say last
  assert.deepEqual(logic.ghSortRows(rows, 'oldest').map(r => r.index), [3, 1, 4, 5, 2])
  // the other orders do not look at it
  assert.deepEqual(logic.ghSortRows(rows, 'recent').map(r => r.index), [4, 3, 2, 1, 5])
  const gh = read('views/github.js')
  assert.match(gh, /\['state', 'priority', 'recent', 'oldest'\] : \['state', 'recent', 'oldest'\]/)
  // the row names when it was opened beside when it last changed
  assert.match(gh, /t\.gh\.openedAgo\(ago\(g\.created\)\)/)
  assert.match(gh, /t\.gh\.changedAgo\(ago\(g\.changed\)\)/)
  // the order picked is kept per viewer, as the folded boards are, and one no longer offered falls back
  assert.match(gh, /const SORT_KEY = 'cockpit\.github\.sort'/)
  assert.match(gh, /sorts\.includes\(by\) \? by : 'state'/)
  for (const lang of ['en', 'de']) {
    const t = text.TABLES[lang].gh
    assert.ok(t.sort.oldest, lang)
    assert.ok(t.openedAgo('x').includes('x') && t.changedAgo('x').includes('x'), lang)
  }
  assert.equal(text.TABLES.de.gh.sort.oldest, 'Älteste zuerst')
})

// ---------------------------------------------------------------- the GitHub page's filter bar (round 6c)

/** Rows in the shape the server sends (model.parse_gh): two boards, a row the search alone found, a draft card */
function ghRows() {
  const row = (index, gh, flags = []) => ({ index, flags, gh: { type: 'issue', people: [], labels: [], also_on: [], ...gh } })
  return [
    row(1, { repo: 'example/app', board: 'Demo board', status: 'In Progress', people: ['demo-user'], author: 'teammate' }, ['mine']),
    row(2, { repo: 'example/app', board: 'Demo board', status: 'Todo', people: ['teammate'], author: 'demo-user', by_me: true }),
    row(3, { repo: 'example/tools', board: 'Docs board', status: 'Todo', people: [], type: 'pr', also_on: ['Demo board'] }),
    row(4, { repo: 'example/tools', board: null, status: 'open', people: ['other-dev'], type: 'pr', author: 'other-dev' }, ['ask_review']),
    row(5, { repo: null, board: 'Docs board', status: 'Todo', people: [], type: 'draft' }),
  ]
}

test('github filter bar: each row has its values per dimension, you as Me, nobody and no board as their own value', () => {
  const rows = ghRows()
  const me = logic.ghMyLogin(rows)
  assert.equal(me, 'demo-user', 'the author of a row you opened')
  assert.equal(logic.ghMyLogin([rows[0]]), 'demo-user', 'else the only assignee of a row assigned to you')
  assert.equal(logic.ghMyLogin([rows[2]]), null)
  const v = (i, d) => logic.ghValues(rows[i], d, me)
  assert.deepEqual(logic.GH_DIMS, ['board', 'assignee', 'author', 'repo', 'type', 'status'], 'Person is split in two (round 6d)')
  // Assigned to: you as Me, your own login not twice, nobody as its own value; Opened by: you as Me, the author
  assert.deepEqual(v(0, 'assignee'), [logic.GH_ME], 'assigned to you')
  assert.deepEqual(v(0, 'author'), ['teammate'], 'opened by a teammate')
  assert.deepEqual(v(1, 'assignee'), ['teammate'])
  assert.deepEqual(v(1, 'author'), [logic.GH_ME], 'you opened it')
  assert.deepEqual(v(2, 'assignee'), [logic.GH_NONE], 'nobody assigned')
  assert.deepEqual(v(2, 'author'), [], 'no author known: no value, never nobody')
  assert.deepEqual(logic.ghValues({ flags: ['my_pr'], gh: { type: 'pr', people: [], author: 'someone' } }, 'author'), [logic.GH_ME],
    'a pull request of yours, your login unknown')
  assert.deepEqual(logic.ghValues({ flags: ['mine'], gh: { people: [] } }, 'assignee'), [logic.GH_ME], 'yours even when the people are missing')
  assert.deepEqual(v(2, 'board'), ['Docs board', 'Demo board'], 'a card on two boards stands on both')
  assert.deepEqual(v(3, 'board'), [logic.GH_NONE])
  assert.deepEqual(v(3, 'status'), [], 'a row on no board has no board column')
  assert.deepEqual(v(4, 'repo'), [], 'a draft card has no repository')
  assert.deepEqual(v(3, 'type'), ['pr'])
  // an older server sends no board: the group stands in for it unless it is the repository
  assert.deepEqual(logic.ghValues({ group: 'Demo board', gh: { repo: 'example/app', status: 'Todo' } }, 'board'), ['Demo board'])
  assert.deepEqual(logic.ghValues({ group: 'example/app', gh: { repo: 'example/app', status: 'open' } }, 'board'), [logic.GH_NONE])
})

test('github filter bar: the choices combine, a figure filters too, and each option counts beside the other choices', () => {
  const rows = ghRows()
  const me = logic.ghMyLogin(rows)
  const shown = f => rows.filter(it => logic.ghPasses(it, f, me)).map(it => it.index)
  assert.deepEqual(shown(null), [1, 2, 3, 4, 5])
  assert.deepEqual(shown({ board: 'Demo board' }), [1, 2, 3])
  assert.deepEqual(shown({ board: 'Demo board', type: 'pr' }), [3])
  assert.deepEqual(shown({ assignee: logic.GH_ME }), [1])
  assert.deepEqual(shown({ author: logic.GH_ME }), [2])
  assert.deepEqual(shown({ assignee: logic.GH_NONE }), [3, 5])
  assert.deepEqual(shown({ assignee: 'teammate' }), [2], 'everything assigned to one person')
  assert.deepEqual(shown({ author: 'teammate' }), [1])
  assert.deepEqual(shown({ assignee: 'teammate', author: logic.GH_ME }), [2], 'the two combine')
  assert.deepEqual(shown({ assignee: 'teammate', author: 'teammate' }), [])
  assert.deepEqual(shown({ board: logic.GH_NONE }), [4])
  assert.deepEqual(shown({ status: 'Todo', repo: 'example/tools' }), [3])
  assert.deepEqual(shown({ flag: 'ask_review' }), [4])
  assert.deepEqual(shown({ flag: 'open', board: 'Docs board' }), [3, 5], 'the figure open is every row')
  assert.equal(logic.ghFiltered(null), false)
  assert.equal(logic.ghFiltered({ board: null, assignee: null, author: null }), false)
  assert.equal(logic.ghFiltered({ author: 'teammate' }), true)
  assert.equal(logic.ghFiltered({ type: 'pr' }), true)
  const facets = logic.ghFacets(rows, { type: 'issue' }, me, { board: ['Docs board', 'Demo board'] })
  // the boards in the registry's order, no board last; the counts as if Board were open, beside Kind issue
  assert.deepEqual(facets.board.map(o => [o.value, o.n]), [['Demo board', 2]])
  // Me first, nobody last, the others by count
  assert.deepEqual(logic.ghFacets(rows, null, me).assignee.map(o => [o.value, o.n]),
    [[logic.GH_ME, 1], ['other-dev', 1], ['teammate', 1], [logic.GH_NONE, 2]])
  assert.deepEqual(logic.ghFacets(rows, null, me).author.map(o => [o.value, o.n]),
    [[logic.GH_ME, 1], ['other-dev', 1], ['teammate', 1]], 'no nobody among the authors')
  // each counts beside the other: opened by you, then who of those is assigned
  assert.deepEqual(logic.ghFacets(rows, { author: logic.GH_ME }, me).assignee.map(o => [o.value, o.n]), [['teammate', 1]])
  assert.deepEqual(logic.ghFacets(rows, null, me, { board: ['Docs board', 'Demo board'] }).board.map(o => o.value),
    ['Docs board', 'Demo board', logic.GH_NONE])
  // a value chosen earlier that no row has any more stays listed with 0, so the choice can be seen and taken back
  assert.deepEqual(logic.ghFacets(rows, { repo: 'example/gone' }, me).repo.find(o => o.value === 'example/gone'), { value: 'example/gone', n: 0 })
})

test('github filter bar: the kept choice is read back clean, per section, a broken one is no choice', () => {
  assert.deepEqual(logic.ghFilterKept({ 'github/boards': { board: 'Demo board', person: 5, flag: 'quiet', evil: 'x' }, bad: 'x', '': {} }),
    { 'github/boards': { board: 'Demo board', flag: 'quiet' } })
  assert.deepEqual(logic.ghFilterKept(null), {})
  assert.deepEqual(logic.ghFilterKept({ 'a/b': {} }), {}, 'nothing chosen is not kept')
  // a Person kept before round 6d becomes Assigned to (Me, a login, nobody: the same rows assigned); a broken one goes
  assert.deepEqual(logic.ghFilterKept({ 'a/b': { person: 'teammate', board: 'Demo board' }, 'c/d': { person: logic.GH_ME },
    'e/f': { person: logic.GH_NONE }, 'g/h': { person: 7 }, 'i/j': { person: 'teammate', assignee: 'other-dev' } }),
  { 'a/b': { board: 'Demo board', assignee: 'teammate' }, 'c/d': { assignee: logic.GH_ME }, 'e/f': { assignee: logic.GH_NONE },
    'i/j': { assignee: 'other-dev' } })
  assert.deepEqual(logic.ghFilterKept({ 'a/b': { author: 'teammate', assignee: logic.GH_NONE } }), { 'a/b': { assignee: logic.GH_NONE, author: 'teammate' } })
  const app = read('app.js')
  assert.match(app, /ghFilter: loadGhFilter\(\)/)
  assert.match(app, /save\('bridge-cockpit\.ghFilter', /)
  assert.match(app, /save\('bridge-cockpit\.ghGroup', /)
})

// ---------------------------------------------------------------- the chat as cmux: roomsOf

test('roomsOf: workspaces in the terminal order, pinned first, with their tabs, the chats in the control one', () => {
  const tab = (ref, state, workspace, extra = {}) => ({ ref, state, workspace, name: ref, ...extra })
  const s = {
    rooms: { layout: 'workspaces', root: '/u/bridge', control: 'Bridge', bridges: [
      { id: 'acme', name: 'acme-bridge', path: '/u/a1/acme-bridge' }, { id: 'family', name: 'family', path: '/u/family' }] },
    tabs: {
      workspaces: [
        { ref: 'w:2', title: 'Bigcorp', cwd: '/u/bridge', unread: 2, statuses: [{ name: 'claude_code', text: 'Idle' }] },
        { ref: 'w:1', title: 'Bridge', cwd: '/u/bridge', pinned: true, statuses: [{ name: 'claude_code', text: 'Waiting' }] },
        { ref: 'w:3', title: 'A1', cwd: '/u/a1/acme-bridge/sub' }],
      tabs: [tab('s:1', 'working', 'Bridge'), tab('s:2', 'needs-you', 'Bridge'), tab('s:3', 'waiting', 'Bigcorp'),
        tab('s:4', 'waiting', 'Gone')],
    },
    quick: { convs: [{ id: 'q1', running: false, turns: [{ q: 'hi' }] }] },
    agents: { peers: [{ id: 'peer-a' }] },
  }
  const r = logic.roomsOf(s)
  assert.deepEqual(r.workspaces.map(w => w.title), ['Bridge', 'Bigcorp', 'A1', 'Gone'])
  const [bridge, step, a1, gone] = r.workspaces
  assert.deepEqual(bridge.tabs.map(t => t.ref), ['s:2', 's:1'])        // needs-you first
  assert.equal(bridge.chats.length, 1)                                  // the chats live in the control workspace
  assert.equal(step.chats.length, 0)
  assert.equal(bridge.state, 'needs-you')                              // its most urgent tab
  assert.equal(a1.state, null)
  assert.equal(step.unread, 2)
  assert.equal(a1.bridge?.id, 'acme')                                   // a workspace in another Bridge says which
  assert.equal(bridge.bridge, null)
  assert.equal(gone.known, false)                                       // tabs of a workspace the list does not name still show
  assert.deepEqual(r.bridges.map(b => b.id), ['family'])                // a Bridge with a workspace is not listed twice
  assert.deepEqual(r.agents.map(a => a.id), ['peer-a'])
  assert.equal(r.waiting, 3)
})

test('roomsOf: without the workspace list the tabs still group, the chats get their own place', () => {
  const r = logic.roomsOf({ rooms: { control: 'Bridge' }, tabs: { workspaces: null, tabs: [{ ref: 's:1', state: 'waiting', workspace: 'Demo', name: 'x' }] },
    quick: { convs: [{ id: 'q1', turns: [] }] } })
  assert.deepEqual(r.workspaces.map(w => [w.title, w.known]), [['Demo', false]])
  assert.equal(r.chats.length, 1)                                       // no control workspace: the chats stand on their own
})

test('roomsOf: the page keeps state.rooms, so the chat layout reaches the router', () => {
  const app = read('app.js')
  assert.match(app, /rooms: payload\.rooms \?\? s\.rooms,/)
  assert.match(readComponents(), /s\.rooms\?\.layout === 'workspaces' \? html`<\$\{RoomsPage\}/)
})

test('roomsOf: the longest Bridge path wins, the real folder counts, workspaces go by ref', () => {
  const r = logic.roomsOf({
    rooms: { bridges: [{ id: 'outer', path: '/u/a' }, { id: 'inner', path: '/u/a/b' }, { id: 'linked', path: '/real/x' }] },
    tabs: { workspaces: [{ ref: 'w:1', title: 'Same', cwd: '/u/a/b/c' }, { ref: 'w:2', title: 'Same', cwd: '/link/x', cwd_real: '/real/x' }],
      tabs: [{ ref: 's:1', ws_ref: 'w:2', workspace: 'Same', state: 'waiting', name: 'one' }] },
  })
  assert.deepEqual(r.workspaces.map(w => [w.ref, w.bridge?.id, w.tabs.length]), [['w:1', 'inner', 0], ['w:2', 'linked', 1]])
  assert.deepEqual(r.workspaces.map(w => w.key), ['w:1', 'w:2'])
  assert.deepEqual(r.bridges.map(b => b.id), ['outer'])
})

// ---------------------------------------------------------------- agent counts per tab and workspace (agentLoad)

const sess = (ref, wsRef, workspace, over = {}) => ({ status: 'idle', agents: { running_count: 0 }, workflows: [],
  tab: ref ? { ref, ws_ref: wsRef, workspace, name: ref } : null, ...over })

test('agentLoad sums busy sessions, running subagents and workflows per tab ref', () => {
  const load = logic.agentLoad([
    sess('s:1', 'w:1', 'Bridge', { status: 'busy', agents: { running_count: 2 }, workflows: [{ status: 'running', agents: 3 }] }),
    sess('s:1', 'w:1', 'Bridge', { status: 'busy', agents: { running_count: 1 } }),            // two sessions on one tab
    sess('s:2', 'w:1', 'Bridge'),
  ], [])
  assert.deepEqual(load.byTab['s:1'], { sessions: 2, busy: 2, subagents: 3, workflows: 1 })
  assert.deepEqual(load.byTab['s:2'], { sessions: 1, busy: 0, subagents: 0, workflows: 0 })
  assert.deepEqual(load.byWorkspace['w:1'], { sessions: 3, busy: 2, subagents: 3, workflows: 1 })
  assert.deepEqual(load.total, { busy: 2, subagents: 3, workflows: 1, workflowAgents: 3 })
  assert.deepEqual(logic.agentLoad(undefined, undefined).total, { busy: 0, subagents: 0, workflows: 0, workflowAgents: 0 })
})

test('agentLoad joins workspaces by ws_ref, not by title', () => {
  const load = logic.agentLoad([
    sess('s:1', 'w:1', 'Same', { status: 'busy' }),
    sess('s:2', null, 'Same', { agents: { running_count: 4 } }),                                // ws_ref from the tab list
    { status: 'busy', agents: { running_count: 0 }, workflows: [], tab: { ref: 's:9', workspace: 'Lone', name: 'x' } },
  ], [{ ref: 's:2', ws_ref: 'w:2', workspace: 'Same' }])
  assert.deepEqual(load.byWorkspace['w:1'], { sessions: 1, busy: 1, subagents: 0, workflows: 0 })
  assert.deepEqual(load.byWorkspace['w:2'], { sessions: 1, busy: 0, subagents: 4, workflows: 0 })
  assert.equal(load.byWorkspace['title:Same'], undefined)                                     // never both by title
  assert.deepEqual(load.byWorkspace['title:Lone'], { sessions: 1, busy: 1, subagents: 0, workflows: 0 })   // no ref at all: the title
})

test('agentLoad keeps sessions without a tab out of total and in elsewhere', () => {
  const load = logic.agentLoad([
    sess('s:1', 'w:1', 'Bridge', { status: 'busy' }),
    sess(null, null, null, { status: 'busy', agents: { running_count: 2 }, workflows: [{ status: 'running', agents: 5 }] }),
  ], [])
  assert.equal(load.unmapped.length, 1)
  assert.deepEqual(load.total, { busy: 1, subagents: 0, workflows: 0, workflowAgents: 0 })
  assert.deepEqual(load.elsewhere, { busy: 1, subagents: 2, workflows: 1, workflowAgents: 5 })
  assert.deepEqual(Object.keys(load.byTab), ['s:1'])
})

test('agentLoad leaves paused workflows out of the working count', () => {
  const load = logic.agentLoad([sess('s:1', 'w:1', 'Bridge', { workflows: [
    { status: 'running', agents: 4 }, { status: 'paused', agents: 2 }, { status: 'pending' }] })], [])
  assert.equal(load.byTab['s:1'].workflows, 2)
  assert.deepEqual(load.total, { busy: 0, subagents: 0, workflows: 2, workflowAgents: 4 })
})

test('roomsOf puts load on every tab and every workspace', () => {
  const r = logic.roomsOf({
    tabs: { workspaces: [{ ref: 'w:1', title: 'Same' }, { ref: 'w:2', title: 'Same' }, { ref: 'w:3', title: 'Quiet' }],
      tabs: [{ ref: 's:1', ws_ref: 'w:1', workspace: 'Same', state: 'working', name: 'a' },
        { ref: 's:2', ws_ref: 'w:1', workspace: 'Same', state: 'waiting', name: 'b' },
        { ref: 's:3', ws_ref: 'w:2', workspace: 'Same', state: 'shell', name: 'c' }] },
    sessions: { sessions: [sess('s:1', 'w:1', 'Same', { status: 'busy', agents: { running_count: 2 } }),
      sess('s:2', 'w:1', 'Same', { workflows: [{ status: 'running' }] })] },
  })
  const [one, two, quiet] = r.workspaces
  assert.deepEqual(one.tabs.map(t => [t.ref, t.load.busy, t.load.subagents, t.load.workflows]), [['s:2', 0, 0, 1], ['s:1', 1, 2, 0]])
  assert.deepEqual(one.load, { sessions: 2, busy: 1, subagents: 2, workflows: 1 })
  assert.deepEqual(two.load, { sessions: 0, busy: 0, subagents: 0, workflows: 0 })       // the same title shares nothing
  assert.deepEqual(two.tabs[0].load, { sessions: 0, busy: 0, subagents: 0, workflows: 0 })
  assert.deepEqual(quiet.load, { sessions: 0, busy: 0, subagents: 0, workflows: 0 })
})

test('roomsOf gives a room built from tabs the shared ws_ref of its tabs', () => {
  const r = logic.roomsOf({ tabs: { workspaces: null, tabs: [
    { ref: '%1', ws_ref: '$1', workspace: 'One', state: 'waiting', name: 'a' },
    { ref: '%2', ws_ref: '$1', workspace: 'One', state: 'working', name: 'b' },
    { ref: '%3', ws_ref: '$2', workspace: 'Mixed', state: 'working', name: 'c' },
    { ref: '%4', ws_ref: '$3', workspace: 'Mixed', state: 'working', name: 'd' },
    { ref: '%5', workspace: 'Bare', state: 'working', name: 'e' }] },
    sessions: { sessions: [sess('%2', '$1', 'One', { status: 'busy' })] } })
  assert.deepEqual(r.workspaces.map(w => [w.title, w.ref, w.known]), [['One', '$1', false], ['Mixed', null, false], ['Bare', null, false]])
  assert.equal(r.workspaces[0].load.busy, 1)
  assert.deepEqual(r.workspaces.map(w => w.key), ['title:One', 'title:Mixed', 'title:Bare'])   // the key stays what it was
})

test('roomsOf without ui keeps the terminal order', () => {
  const s = { tabs: { workspaces: [{ ref: 'w:1', title: 'Calm' }, { ref: 'w:2', title: 'Loud' }],
    tabs: [{ ref: 's:1', ws_ref: 'w:1', workspace: 'Calm', state: 'shell', name: 'a' },
      { ref: 's:2', ws_ref: 'w:2', workspace: 'Loud', state: 'needs-you', name: 'b' }] } }
  assert.deepEqual(logic.roomsOf(s).workspaces.map(w => w.title), ['Calm', 'Loud'])
  assert.deepEqual(logic.roomsOf({ ...s, ui: { roomsSort: 'terminal' } }).workspaces.map(w => w.title), ['Calm', 'Loud'])
  assert.deepEqual(logic.roomsOf({ ...s, ui: {} }).workspaces.map(w => w.title), ['Calm', 'Loud'])
})

test('roomsOf in urgency mode orders rooms needs-you, waiting, working, idle with pinned, terminal index and title as tie breaks', () => {
  const tab = (ref, ws, title, state) => ({ ref, ws_ref: ws, workspace: title, state, name: ref })
  const s = { ui: { roomsSort: 'urgency' }, tabs: {
    workspaces: [{ ref: 'w:1', title: 'Empty' }, { ref: 'w:2', title: 'Shell' }, { ref: 'w:3', title: 'Busy B' },
      { ref: 'w:4', title: 'Asks' }, { ref: 'w:5', title: 'Waits' }, { ref: 'w:6', title: 'Busy A', pinned: true },
      { ref: 'w:7', title: 'Busy C' }],
    tabs: [tab('s:1', 'w:2', 'Shell', 'shell'), tab('s:2', 'w:3', 'Busy B', 'working'), tab('s:3', 'w:4', 'Asks', 'needs-you'),
      tab('s:4', 'w:4', 'Asks', 'shell'), tab('s:5', 'w:5', 'Waits', 'waiting'), tab('s:6', 'w:6', 'Busy A', 'working'),
      tab('s:7', 'w:7', 'Busy C', 'working'),
      // rooms built from tabs have no index: the title breaks the tie
      tab('%1', null, 'Zeta', 'working'), tab('%2', null, 'Alpha', 'working')] } }
  assert.deepEqual(logic.roomsOf(s).workspaces.map(w => w.title),
    ['Asks', 'Waits', 'Busy A', 'Busy B', 'Busy C', 'Alpha', 'Zeta', 'Empty', 'Shell'])
})

test('statusQueue lays every tab out by status, the longest waiting first, the control tab never', () => {
  const tab = (ref, state, since, name = ref) => ({ ref, state, since_ms: since, name, workspace: 'W' })
  const tabs = [tab('s:1', 'working', 50), tab('s:2', 'waiting', 30), tab('s:3', 'needs-you', 40), tab('s:4', 'waiting', 10),
    tab('s:5', 'shell', 5), tab('s:6', 'needs-you', 20), { ...tab('s:7', 'waiting', 1), is_control: true }, tab('s:8', 'odd', 2),
    tab('s:9', 'waiting', 10, 'a'), tab('s:10', 'working', null)]
  const q = logic.statusQueue(tabs)
  assert.deepEqual(q.map(g => g.state), ['needs-you', 'waiting', 'working', 'shell'])
  assert.deepEqual(q.map(g => g.tabs.map(t => t.ref)), [['s:6', 's:3'], ['s:9', 's:4', 's:2'], ['s:1', 's:10'], ['s:8', 's:5']])
  // an empty status has no group
  assert.deepEqual(logic.statusQueue([tab('s:1', 'working', 1)]).map(g => g.state), ['working'])
  assert.deepEqual(logic.statusQueue(null), [])
})

test('tabWalkView walks the snapshot, keeps the place of a tab answered meanwhile and adds tabs that started waiting', () => {
  const tab = (ref, state, since) => ({ ref, state, since_ms: since, name: `n-${ref}`, workspace: 'W' })
  const tabs = [tab('a', 'needs-you', 1), tab('b', 'working', 2), tab('c', 'waiting', 3), tab('d', 'waiting', 4), tab('e', 'waiting', 9)]
  assert.deepEqual(logic.walkRefs(tabs), ['a', 'c', 'd', 'e'])
  // b was answered after the walk began (in the snapshot, working now): it keeps its place, the rest goes on
  const v = logic.tabWalkView(tabs, ['a', 'b', 'c', 'd'], 'b')
  assert.deepEqual([v.pos, v.total, v.prev.key, v.next.map(x => x.key)], [2, 5, 'a', ['c', 'd', 'e']])
  assert.equal(v.next[0].title, 'n-c')
  // e started waiting after the snapshot: it comes at the end; a closed tab drops out
  const w = logic.tabWalkView(tabs.filter(t => t.ref !== 'c'), ['a', 'b', 'c', 'd'], 'a')
  assert.deepEqual([w.pos, w.total, w.next.map(x => x.key)], [1, 3, ['d', 'e']])
  // a tab outside the walk has no place in it
  assert.equal(logic.tabWalkView(tabs, ['a', 'c'], 'b'), null)
  assert.equal(logic.tabWalkView(tabs, null, 'a').total, 4)
})

test('header and rooms take counts only from sessionCounts or agentLoad', () => {
  for (const file of ['views/header.js', 'views/rooms.js']) {
    const src = read(file)
    assert.doesNotMatch(src, /running_count|\.workflows\s*\?\?|\.workflows\?\.|workflows\.(length|filter|reduce)|workflowAgents\s*[+=]/, file)   // no count of their own
  }
  assert.match(read('views/header.js'), /agentLoad\(s\.sessions\?\.sessions, s\.tabs\?\.tabs\)/)
  assert.match(read('logic.js'), /export function roomsOf[\s\S]*?agentLoad\(s\.sessions\?\.sessions, s\.tabs\?\.tabs\)/)
})

test('rooms: every quick chat in the sidebar can be removed, by a button beside the row, never inside it', () => {
  const rooms = read('views/rooms.js')
  assert.match(rooms, /class=\$\{`room-chat-row/)
  assert.match(rooms, /class="room-x"[^`]*onClick=\$\{\(\) => c\.quickForget\(x\.id\)\}/)
  // one still answering stays, and an archived one (round 6d) is gone already
  assert.match(rooms, /x\.running \|\| archived \? null : html`<button type="button" class="room-x"/)
  assert.match(read('style.css'), /\.room-chat-row:hover \.room-x/)
})

test('listedChats: the picture of the day and chats past keep_hours stay out of the lists', () => {
  const now = Date.UTC(2026, 9, 18, 20)
  const h = 3600000
  const convs = [{ id: 'q1', last_ms: now - h }, { id: 'q2', last_ms: now - 25 * h }, { id: 'q3', last_ms: now - h, place: 'core' },
    { id: 'q4', started_ms: now - 30 * h, last_ms: now - 30 * h, running: true }, { id: 'q5', started_ms: now - 2 * h }]
  assert.deepEqual(logic.listedChats(convs, 24, now).map(x => x.id), ['q1', 'q4', 'q5'])
  assert.deepEqual(logic.listedChats(convs, 0, now).map(x => x.id), ['q1', 'q2', 'q4', 'q5'])     // 0: no day limit
  assert.deepEqual(logic.listedChats(convs, undefined, now).map(x => x.id), ['q1', 'q2', 'q4', 'q5'])
  const r = logic.roomsOf({ rooms: { control: 'Bridge' }, now, tabs: { workspaces: [{ ref: 'w:1', title: 'Bridge' }], tabs: [] },
    quick: { keep_hours: 24, convs } })
  assert.deepEqual(r.workspaces[0].chats.map(x => x.id), ['q1', 'q4', 'q5'])
  assert.match(read('views/chat.js'), /listedChats\(q\.convs, q\.keep_hours, s\.now\)/)       // the Chat tab lists the same
})

test('listedChats: a handed question counts from its handoff or what came back, as the server keeps it (quick.py _since)', () => {
  const now = Date.UTC(2026, 9, 18, 20)
  const h = 3600000
  const convs = [
    { id: 'back', started_ms: now - 40 * h, last_ms: now - 30 * h, handed: { at_ms: now - 29 * h, outcome: { text: 'Done', at_ms: now - h } } },
    { id: 'handed', started_ms: now - 40 * h, last_ms: now - 30 * h, handed: { at_ms: now - 2 * h } },
    { id: 'old', started_ms: now - 40 * h, last_ms: now - 30 * h, handed: { at_ms: now - 29 * h } }]
  assert.deepEqual(logic.listedChats(convs, 24, now).map(x => x.id), ['back', 'handed'])
})

test('agents list hides conversations past keep_hours like chats', () => {
  const now = Date.UTC(2026, 9, 18, 20)
  const h = 3600000
  const convs = [{ id: 'g1', peer: 'a', last_ms: now - h, turns: [{ q: 'x' }] },
    { id: 'g2', peer: 'a', last_ms: now - 30 * h, turns: [{ q: 'old' }] },
    { id: 'g3', peer: 'a', last_ms: now - 30 * h, running: true, turns: [{ q: 'sent' }] },
    { id: 'g4', peer: 'a', last_ms: now - 30 * h, turns: [{ q: 'held', waiting: true }] }]
  // the server keeps a running or a held conversation past the limit (agents.py expire), the page does too
  assert.deepEqual(logic.listedChats(convs, 24, now).map(x => x.id), ['g1', 'g3', 'g4'])
  assert.deepEqual(logic.listedChats(convs, 0, now).map(x => x.id), ['g1', 'g2', 'g3', 'g4'])
  const agents = read('views/agents.js')
  assert.match(agents, /listedChats\(a\.convs, a\.keep_hours, s\.now\)/)
  // the agents state the page loads keeps keep_hours, like the pushed event
  assert.match(read('logic.js'), /convs: res\.data\.convs \?\? \[\],\s*\.\.\.\(res\.data\.keep_hours != null \? \{ keep_hours: res\.data\.keep_hours \} : \{\}\)/)
  // picking an agent opens its latest conversation the list shows, never one already past keep_hours
  // (the action stands in views/nav.js chatAreaActions; bridge_cockpit_chat_a2a.test.mjs drives it)
  assert.match(read('views/nav.js'), /pickAgent: peer => \{\s*const s = get\(\)\s*const latest = listedChats\(s\.agents\?\.convs, s\.agents\?\.keep_hours, now\(\)\)\.filter\(x => x\.peer === peer\)/)
})

test('rooms: a quick chat shows a speech bubble, not a question mark; the core asks with place core', () => {
  const rooms = read('views/rooms.js')
  assert.doesNotMatch(rooms, />\?<\/span>/)
  assert.match(rooms, /<\$\{Icon\} name="chat"/)
  assert.match(read('views/parts.js'), /\n  chat: '/)
  assert.match(read('app.js'), /askQuiet: [^\n]*\n[^\n]*api\.ask\('free', \{ text \}, \{ via: 'quick', place: 'core'/)
  assert.match(read('text.js'), /allChats: n => `alle \$\{n\} Chats`/)
})

test('rooms: the pane never jumps on its own, the header knows the rail is gone, the copy command is quoted', () => {
  const rooms = read('views/rooms.js')
  assert.doesNotMatch(rooms, /x\.state === 'waiting'\)\)/)                 // no auto pick of a waiting tab
  assert.match(read('views/header.js'), /railOn\(s\)/)
  assert.equal(logic.shellQuote("/u/it's here"), "'/u/it'\\''s here'")
  assert.match(rooms, /cd \$\{shellQuote\(b\.path\)\} && claude/)
})

test('hidden page: visibilitychange flags the stream so the server stops polling for it (#373)', async () => {
  const saved = globalThis.document
  const listeners = {}
  globalThis.document = { visibilityState: 'visible', addEventListener: (name, fn) => { listeners[name] = fn }, removeEventListener: () => {} }
  try {
    const calls = []
    let given = null
    const a = api.createApi({
      get: async () => ({}),
      post: async (p, b, csrf) => { calls.push([p, b, csrf]); return { ok: true } },
      events: handlers => { given = handlers; return { close() {} } },
    })
    a.setCsrf('tok')
    const seen = []
    a.events({ hello: p => seen.push(p) }, () => {})
    given.hello({ version: 'x', client: 'c1' })
    assert.equal(seen.length, 1, 'the page still gets its hello')
    assert.deepEqual(calls, [], 'a visible page says nothing')
    globalThis.document.visibilityState = 'hidden'
    listeners.visibilitychange()
    assert.deepEqual(calls.at(-1), ['/api/presence', { client: 'c1', visible: false }, 'tok'])
    globalThis.document.visibilityState = 'visible'
    listeners.visibilitychange()
    assert.deepEqual(calls.at(-1), ['/api/presence', { client: 'c1', visible: true }, 'tok'])
    // a reconnect while hidden (new client id) reports hidden at once
    globalThis.document.visibilityState = 'hidden'
    calls.length = 0
    given.hello({ version: 'x', client: 'c2' })
    assert.deepEqual(calls, [['/api/presence', { client: 'c2', visible: false }, 'tok']])
  } finally {
    globalThis.document = saved
  }
})

test('due dates: overdue, today, tomorrow, else the day itself', async () => {
  const logic = await import(pathToFileURL(path.join(WEB, 'logic.js')).href)
  const now = new Date(2026, 9, 18, 19, 0).getTime()
  assert.deepEqual(logic.dueWhen('2026-10-13', now), { kind: 'overdue', days: 5 })
  assert.deepEqual(logic.dueWhen('2026-10-17T09:00', now), { kind: 'overdue', days: 1 })
  assert.deepEqual(logic.dueWhen('2026-10-18', now), { kind: 'today', days: 0 })
  assert.deepEqual(logic.dueWhen('2026-10-19T15:00', now), { kind: 'tomorrow', days: 1 })
  assert.deepEqual(logic.dueWhen('2026-10-27', now), { kind: 'later', days: 9 })
  assert.equal(logic.dueWhen('', now), null)
  // a why that names the due date again is left out where the row shows the date itself
  assert.deepEqual(logic.whyWithoutDue(['due 13.10', 'only you', 'fällig 16.10 09:00', 'back on 19.10']), ['only you', 'back on 19.10'])
})

test('errorText: a missing quick-question CLI is named as such, not as cmux, in both languages', () => {
  for (const lang of ['en', 'de']) {
    text.setLanguage(lang)
    const t = text.T()
    for (const provider of ['claude', 'codex']) {
      const said = logic.errorText({ code: 'cli_unavailable', message: `the ${provider} CLI is not available` }, t)
      assert.match(said, new RegExp(`\\b${provider}\\b`), `${lang} ${provider}`)
      assert.match(said, /CLI/, lang)
      assert.doesNotMatch(said, /cmux/i, lang)
    }
    // without a readable provider the text still says what is missing
    const bare = logic.errorText({ code: 'cli_unavailable', message: '' }, t)
    assert.match(bare, /CLI/, lang)
    assert.doesNotMatch(bare, /cmux|undefined/i, lang)
    assert.equal(logic.errorText({ code: 'cmux_unavailable', message: 'x' }, t), t.errors.cmux_unavailable)
  }
  text.setLanguage('en')
})

test('the style files: every class selector is used by the page, or built from an allowed prefix', () => {
  // a rule nobody draws is dead weight that the next reader has to keep working; the leftovers of the
  // retired briefing-ui mod (ask box, its records, the skill list) were such rules
  const css = STYLE_FILES.map(read).join('\n').replace(/\/\*[\s\S]*?\*\//g, '')
  const classes = new Set()
  for (const m of css.matchAll(/([^{}]+)\{/g)) {
    const selector = m[1].trim()
    if (selector.startsWith('@')) continue
    for (const c of selector.replace(/\[[^\]]*\]/g, '').matchAll(/\.(-?[A-Za-z_][\w-]*)/g)) classes.add(c[1])
  }
  const files = []
  const walk = dir => {
    for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
      const p = path.join(dir, e.name)
      if (e.isDirectory()) { if (e.name !== 'vendor' && e.name !== 'fonts') walk(p) }
      else if (/\.(js|html)$/.test(e.name) && e.name !== 'mock.js') files.push(p)
    }
  }
  walk(WEB)
  // comment lines out, so a class only a comment names does not count as used
  const src = files.map(f => fs.readFileSync(f, 'utf8').split('\n')
    .filter(line => !/^\s*(\/\/|\/\*|\*)/.test(line)).join('\n')).join('\n')
  // prefixes a view completes at run time (`tk-${tone}`, `day-${b.id}`): each must still be built somewhere.
  // null takes any completion; a list names the only ones the view can build, so a dead rule there shows
  const DYNAMIC = {
    'btn-': null, 'day-': null, 'fdot-': null, 'g-': null, 'hist-': null, 'is-': null, 'lane-': null,
    'layout-': null, 'mc-': null, 'md-h': null, 'rdot-': null, 'rt-': null, 'sm-': null, 'st-': null, 'tk-': null,
    'sr-': ['0', '1', '2', '3'], 'view-thumb-': null, 'vs-': null,
    'ticker-': ['slow', 'normal', 'fast'],
    'tri-': ['ai', 'either'],
    // how loud an event is, an A2A traffic row or log line by its severity (views/a2a.js, a2a_journal.py sev_of)
    'sev-': ['err', 'wait', 'ok', 'info'],
    'kind-': ['task', 'stream', 'done_task', 'done_stream', 'inbox', 'issue', 'other'],
    // a line of a tab's screen: its kind, its tone, a piece of it (logic.js screenLines, termParts; views/tabs.js)
    'term-': ['user', 'claude', 'tool', 'frame', 'plain', 'gap', 'rule', 'work', 'hint', 'add', 'del', 'mark', 'path', 'url', 'ok', 'bad'],
    // a suggestion of the list of Work through, by its verb (views/flowlist.js)
    'flow-sug-': ['done', 'drop', 'later', 'do', 'you'],
    // who takes a next step, as a chip by its kind (views/parts.js WhoChip, logic.js whoKind; stage 4)
    'flow-who-': ['me', 'bridge', 'person'],
    // a tag of a taskboard card, by its kind (taskboard.js tbTags, views/taskboard.js)
    'tb-tag-': ['decide', 'area', 'backlog', 'tab', 'waitingOn', 'with', 'lookAgain', 'lookDue', 'due', 'stepOld'],
  }
  for (const p of Object.keys(DYNAMIC)) assert.ok(src.includes(`${p}\${`), `allowed prefix ${p} is built nowhere any more`)
  const built = c => Object.entries(DYNAMIC).some(([p, ok]) => c.startsWith(p) && (ok === null || ok.includes(c.slice(p.length))))
  const used = c => new RegExp(`(^|[^\\w-])${c.replace(/[-]/g, '\\-')}($|[^\\w-])`).test(src)
  const dead = [...classes].filter(c => !used(c) && !built(c)).sort()
  assert.deepEqual(dead, [])
})

// ---------------------------------------------------------------- load errors (#389)

/** The loaders of logic.js against a fake store and api: what the page shows after each answer */
function loaderRig(answers) {
  let state = { boot: { status: 'ready' }, agents: null, history: [], triage: {}, ui: { busy: {} }, notes: [] }
  const posts = []
  const pending = {}
  const api = {
    get: async p => answers[p],
    post: (p, b) => { posts.push([p, b]); return pending.post ? pending.post : Promise.resolve(answers[p]) },
  }
  const set = f => { state = f(state) }
  const fail = logic.createFailNote(
    () => set(s => ({ ...s, boot: { ...s.boot, status: 'unauthorized' } })),
    res => set(s => ({ ...s, notes: [...s.notes, { text: logic.errorText(res.error, text.TABLES.en), tone: 'bad' }] })))
  const withBusy = logic.createWithBusy(() => state.ui.busy, f => set(s => ({ ...s, ui: { ...s.ui, busy: f(s.ui.busy) } })),
    () => set(s => ({ ...s, notes: [...s.notes, { text: 'busy', tone: 'warn' }] })))
  const loaders = logic.createLoaders({ api, set, fail, withBusy })
  return { loaders, posts, pending, get: () => state }
}

test('loaders: a failed agents, history or triage answer leaves an error note, never a silent empty list', async () => {
  const err = { ok: false, status: 500, error: { code: 'internal', message: 'boom' } }
  for (const name of ['loadAgents', 'loadHistory', 'triageRun']) {
    const r = loaderRig({ '/api/agents': err, '/api/history': err, '/api/triage/run': err })
    await r.loaders[name](false)
    assert.equal(r.get().notes.length, 1, name)
    assert.equal(r.get().notes[0].tone, 'bad', name)
    assert.equal(r.get().boot.status, 'ready', name)
  }
  // a network drop (no status at all) is an error note too
  const r = loaderRig({ '/api/triage/run': { ok: false, error: { code: 'network', message: 'offline' } } })
  await r.loaders.triageRun(false)
  assert.equal(r.get().notes.length, 1)
})

test('loaders: a 401 from any of them goes to the sign-in page, as a reload does', async () => {
  const unauth = { ok: false, status: 401, error: { code: 'unauthorized', message: 'no' } }
  for (const name of ['loadAgents', 'loadHistory', 'triageRun']) {
    const r = loaderRig({ '/api/agents': unauth, '/api/history': unauth, '/api/triage/run': unauth })
    await r.loaders[name](false)
    assert.equal(r.get().boot.status, 'unauthorized', name)
    assert.deepEqual(r.get().notes, [], name)
  }
})

test('loaders: a good answer fills the store as before', async () => {
  const r = loaderRig({
    '/api/agents': { ok: true, data: { peers: ['p'], convs: [{ id: 'c' }] } },
    '/api/history': { ok: true, data: { entries: [{ verb: 'task_close' }] } },
    '/api/triage/run': { ok: true, data: { triage: { running: true } } },
  })
  await r.loaders.loadAgents()
  await r.loaders.loadHistory()
  await r.loaders.triageRun(true)
  assert.deepEqual(r.get().agents, { peers: ['p'], convs: [{ id: 'c' }] })
  assert.deepEqual(r.get().history, [{ verb: 'task_close' }])
  assert.deepEqual(r.get().triage, { running: true })
  assert.deepEqual(r.posts, [['/api/triage/run', { fresh: true }]])
  assert.deepEqual(r.get().notes, [])
})

test('loaders: while a triage run is pending a second one sends no POST and the button reads as running', async () => {
  const r = loaderRig({})
  let release
  r.pending.post = new Promise(res => { release = res })
  const first = r.loaders.triageRun(false)
  assert.equal(r.get().ui.busy[logic.TRIAGE_BUSY], 'triage')
  assert.equal(logic.triageRunning(r.get()), true)
  assert.equal(await r.loaders.triageRun(false), null)
  assert.equal(r.posts.length, 1)
  release({ ok: true, data: { triage: { running: false } } })
  await first
  assert.deepEqual(r.get().ui.busy, {})
  assert.equal(logic.triageRunning(r.get()), false)
  assert.equal(logic.triageRunning({ triage: { running: true }, ui: { busy: {} } }), true)
  // the page wires them: app.js builds its failNote and loaders here, the button reads triageRunning
  const app = read('app.js')
  assert.match(app, /const failNote = createFailNote\(/)
  assert.match(app, /createLoaders\(\{ api: \{[^}]*\}, set: store\.set, fail: failNote, withBusy \}\)/)
  assert.doesNotMatch(app, /api\.post\('\/api\/triage\/run'/)
  assert.match(read('triage.js'), /const running = triageRunning\(s\)/)
})

test('loaders: a 409 for a triage run already on is an answer, not an error: its state is applied', async () => {
  const on = { running: { started_ms: 1, why: 'daily' } }
  const r = loaderRig({ '/api/triage/run': { status: 409, ok: false, data: { ok: false, triage: on }, error: { code: 'unknown', message: '' } } })
  await r.loaders.triageRun(false)
  assert.deepEqual(r.get().notes, [])
  assert.deepEqual(r.get().triage, on)
  assert.equal(logic.triageRunning(r.get()), true)
  // a 409 without a triage state stays an error
  const bare = loaderRig({ '/api/triage/run': { status: 409, ok: false, data: { ok: false }, error: { code: 'conflict', message: 'x' } } })
  await bare.loaders.triageRun(false)
  assert.equal(bare.get().notes.length, 1)
  assert.equal(bare.get().notes[0].tone, 'bad')
})

// ---------------------------------------------------------------- notes and toasts (#390)

// what pushNote in app.js does: pushNoteState decides, the toast's timer later drops it again
const failed = { text: 'The server does not answer.', tone: 'bad', at: '12:00' }
const dismiss = (s, id) => ({ ...s, toasts: s.toasts.filter(t => t.id !== id) })

test('notes: the same error twice within a second shows one toast and one note', () => {
  let s = { notes: [], toasts: [] }
  const first = logic.pushNoteState(s, failed, 0, 1)
  assert.equal(first.dup, false)
  assert.equal(first.toast.id, 1)
  s = first
  const again = logic.pushNoteState(s, failed, 800, 2)
  assert.equal(again.dup, true)
  assert.equal(again.toast, undefined)
  assert.equal(again.toasts.length, 1)
  assert.equal(again.notes.length, 1)
  // another tone is another message
  assert.equal(logic.pushNoteState(s, { ...failed, tone: 'warn' }, 900, 2).toasts.length, 2)
})

test('a section that cannot run on this machine says why and offers the fix; one left out waits for the full pass', () => {
  const t = text.TABLES.de
  assert.equal(logic.skipText({ state: 'skipped', left_out: true, reason: 'left out' }, t), t.skippedSection)
  assert.equal(logic.skipText({ status: 'skipped', reason: 'no calendar tool (icalBuddy not installed)' }, t),
    t.cannotRun('no calendar tool (icalBuddy not installed)'))
  assert.equal(logic.skipFixable({ status: 'skipped', reason: 'x' }), true)
  assert.equal(logic.skipFixable({ status: 'skipped', left_out: true, reason: 'x' }), false)
  assert.equal(logic.skipFixable({ status: 'ok' }), false)
  assert.match(t.skippedFixOrder('Termine', 'kein Kalenderwerkzeug'), /Termine/)
  const tile = logic.sectionTile({ status: 'skipped', reason: 'no tool', items: [] })
  assert.equal(tile.tone, 'warning')
  assert.equal(logic.sectionTile({ status: 'skipped', left_out: true, items: [] }).tone, 'neutral')
})

test('the header warns while no terminal driver can start an agent tab', () => {
  const t = text.TABLES.en
  const base = { conn: 'open', connMs: 0, now: 10000, model: { stale: false }, loading: { pass: null, last_error: null } }
  assert.deepEqual(logic.pageWarnings({ ...base, driver: { caps: null } }, t), [])           // not known yet
  assert.deepEqual(logic.pageWarnings({ ...base, driver: { caps: ['tabs', 'launch'] } }, t), [])
  const [w] = logic.pageWarnings({ ...base, driver: { caps: [] } }, t)
  assert.equal(w.word, t.noDriver)
  assert.equal(w.kind, 'driver')
  assert.match(w.title, /workplace\.driver/)
})

test('a failed action that brings its own note shows that note, never "the action failed" beside it', () => {
  // 18.10.: a start without a terminal driver showed "starting", the whole agent prompt, and "Die Aktion ging nicht"
  const t = text.TABLES.de
  const manual = { status: 200, ok: false, error: { code: 'unknown', message: '', field: null },
    data: { ok: false, note: 'Nicht gestartet (AI machen lassen): ...', manual: ['Task: claude -n x \'go\''] } }
  assert.deepEqual(logic.actionFailNote(manual, t),
    { text: 'Nicht gestartet (AI machen lassen): ...', tone: 'bad', action: 'copy', copy: "Task: claude -n x 'go'" })
  const own = { ...manual, data: { ok: false, note: 'Notiz ging nicht: x' } }
  assert.deepEqual(logic.actionFailNote(own, t), { text: 'Notiz ging nicht: x', tone: 'bad' })
  const refused = { status: 409, ok: false, error: { code: 'network', message: '', field: null }, data: null }
  assert.deepEqual(logic.actionFailNote(refused, t), { text: t.errors.network, tone: 'bad' })
  // the server's note event usually comes first: the twin hands the copy over with its action
  const s = logic.pushNoteState({ notes: [], toasts: [] }, { text: 'n', tone: 'bad', at: '12:00', action: 'copy', copy: 'c' }, 0, 1)
  assert.equal(s.toasts[0].copy, 'c')
})

test('a reply whose send the driver refused shows that note beside the field, a refusal its error', () => {
  // 21.10.: cmux refused a send into a tab with a typed draft; the field said only "Die Aktion ging nicht"
  const failed = { status: 200, ok: false, error: { code: 'unknown', message: 'OK', field: null },
    data: { ok: false, verb: 'tab_send', note: 'Sending failed: draft in prompt', steps: [] } }
  assert.deepEqual(logic.replyRefusal(failed), failed.data)
  const refused = { status: 409, ok: false, error: { code: 'tab_draft', message: 'x', field: null },
    data: { ok: false, error: { code: 'tab_draft', message: 'x' } } }
  assert.deepEqual(logic.replyRefusal(refused), { refused: true, error: refused.error })
  const down = { status: 0, ok: false, error: { code: 'network', message: '', field: null }, data: null }
  assert.deepEqual(logic.replyRefusal(down), { refused: true, error: down.error })
})

test('chat reminders: the marker lines become cards and leave the answer', () => {
  const answer = 'Der Brief ist noch offen.\n\n[[remind: 2026-10-20 | Einschreiben zur Post]]\n[[remind: synMedico anrufen]]'
  assert.deepEqual(logic.chatReminders(answer), {
    text: 'Der Brief ist noch offen.',
    reminders: [{ date: '2026-10-20', text: 'Einschreiben zur Post' }, { date: null, text: 'synMedico anrufen' }],
  })
  assert.deepEqual(logic.chatReminders('Nothing to remind.'), { text: 'Nothing to remind.', reminders: [] })
  // a marker inside a sentence is quoted, not a card
  assert.equal(logic.chatReminders('Write `[[remind: x]]` to get one.').reminders.length, 0)
  // what the server takes: a day after today, else right away
  assert.deepEqual(logic.reminderArgs({ date: '2026-10-20', text: 'a' }, '2026-10-18'), { text: 'a', until: '2026-10-20' })
  assert.deepEqual(logic.reminderArgs({ date: '2026-10-18', text: 'a' }, '2026-10-18'), { text: 'a' })
  assert.deepEqual(logic.reminderArgs({ date: null, text: 'a' }, '2026-10-18'), { text: 'a' })
})

test('notes: the same error after its toast is gone shows a new toast and a new note', () => {
  let s = logic.pushNoteState({ notes: [], toasts: [] }, failed, 0, 1)
  s = dismiss(s, 1)                                   // the toast's own 6 s are over
  const retry = logic.pushNoteState(s, failed, 7000, 2)
  assert.equal(retry.dup, false)
  assert.equal(retry.toast.id, 2)
  assert.deepEqual(retry.toasts.map(t => t.text), [failed.text])
  assert.equal(retry.notes.length, 2)
  // while a toast stays up longer, the same text stays one, however late it comes
  const long = logic.pushNoteState({ notes: [], toasts: [] }, failed, 0, 1)
  assert.equal(logic.pushNoteState(long, failed, 15000, 2).dup, true)
})

test('notes: without a toast the note is kept, the newest four toasts stay up', () => {
  const quiet = logic.pushNoteState({ notes: [], toasts: [] }, failed, 0, 1, false)
  assert.equal(quiet.notes.length, 1)
  assert.equal(quiet.toasts.length, 0)
  let s = { notes: [], toasts: [] }
  for (let i = 0; i < 6; i++) s = logic.pushNoteState(s, { text: `n${i}`, tone: 'info', at: '12:00' }, i, i + 1)
  assert.deepEqual(s.toasts.map(t => t.id), [3, 4, 5, 6])
  assert.equal(s.notes.length, 6)
})

// ---------------------------------------------------------------- toasts that wait, row actions busy per row (#391)

/** A clock the test moves by hand: setTimer and clearTimer as createToastTimers takes them */
function handClock() {
  let at = 0
  let seq = 0
  const due = new Map()
  return {
    now: () => at,
    setTimer: (fn, ms) => { seq += 1; due.set(seq, { fn, when: at + ms }); return seq },
    clearTimer: id => { due.delete(id) },
    advance(ms) {
      at += ms
      for (const [id, d] of [...due].sort((a, b) => a[1].when - b[1].when)) {
        if (d.when > at) continue
        due.delete(id)
        d.fn()
      }
    },
  }
}

test('createToastTimers: a toast with focus inside it outlives its linger time and goes once focus leaves', () => {
  const clock = handClock()
  const gone = []
  const timers = logic.createToastTimers({ ...clock, expire: id => gone.push(id) })
  timers.start(1, 6000)
  timers.start(2, 6000)
  clock.advance(1000)
  timers.pause(1, 'focus')
  clock.advance(9000)
  assert.deepEqual(gone, [2], 'the toast without focus went on time, the focused one stays')
  timers.resume(1, 'focus')
  clock.advance(4999)
  assert.deepEqual(gone, [2], 'it keeps the 5 s it had left when the focus came')
  clock.advance(1)
  assert.deepEqual(gone, [2, 1])
})

test('createToastTimers: hover and focus each hold the toast, it runs again only when both have left', () => {
  const clock = handClock()
  const gone = []
  const timers = logic.createToastTimers({ ...clock, expire: id => gone.push(id) })
  timers.start(1, 6000)
  timers.pause(1, 'hover')
  timers.pause(1, 'focus')
  timers.resume(1, 'hover')
  clock.advance(60000)
  assert.deepEqual(gone, [])
  timers.resume(1, 'focus')
  clock.advance(6000)
  assert.deepEqual(gone, [1])
  // a dismissed toast leaves no timer behind, and a hover on it afterwards starts none
  timers.start(3, 6000)
  timers.stop(3)
  timers.pause(3, 'hover')
  timers.resume(3, 'hover')
  clock.advance(60000)
  assert.deepEqual(gone, [1])
})

test('toastLinger: a bad toast stays until dismissed, every other tone keeps its linger', () => {
  const clock = handClock()
  const gone = []
  const timers = logic.createToastTimers({ ...clock, expire: id => gone.push(id) })
  assert.equal(logic.toastLinger('bad', 6000), null)
  for (const tone of ['info', 'ok', 'warn']) assert.equal(logic.toastLinger(tone, 6000), 6000)
  timers.start(1, logic.toastLinger('bad', 6000))
  timers.pause(1, 'hover')
  timers.resume(1, 'hover')
  clock.advance(24 * 3600 * 1000)
  assert.deepEqual(gone, [], 'no timer ever takes a bad toast away')
})

test('busyKey: a row action is busy per row, other actions keep their key', () => {
  const at = index => logic.busyKey('row_action', { page: 'dates', section: 'cal', index, action: 'prep' })
  assert.equal(at(1), 'row_action:dates:cal:1')
  assert.notEqual(at(1), at(2))
  assert.notEqual(at(1), logic.busyKey('row_action', { page: 'dates', section: 'other', index: 1 }))
  assert.equal(logic.rowActionKey({ page: 'dates', section: 'cal', index: 1 }), at(1), 'the views read the same key')
  assert.equal(logic.planBusy('row_action', { page: 'dates', section: 'cal', index: 2, action: 'prep' }, {}).key, at(2))
  assert.equal(logic.busyKey('task_close', { key: 'task:a' }), 'task:a')
  assert.equal(logic.busyKey('home_tiles', { ids: ['a'] }), 'home_tiles')
})

test('errorText appends the server detail for a code whose entry takes one', () => {
  for (const lang of ['en', 'de']) {
    text.setLanguage(lang)
    const t = text.T()
    assert.equal(typeof t.errors.unreadable, 'function', lang)
    const got = logic.errorText({ code: 'unreadable', message: 'cmux: no such surface' }, t)
    assert.match(got, /cmux: no such surface/, lang)
    assert.notEqual(got, 'cmux: no such surface', lang)
    assert.equal(typeof logic.errorText({ code: 'unreadable', message: '' }, t), 'string', lang)
    assert.match(logic.errorText({ code: 'unreadable', message: 'x', field: 'ref' }, t), /ref/, lang)
  }
  text.setLanguage('en')
})

// ---------------------------------------------------------------- quick_live as deltas (#400)

test('applyQuickLive appends each new piece once and ignores what the page already has', () => {
  let m = {}
  m = logic.applyQuickLive(m, { conv: 'q1', seq: 1, at: 0, text: '', doing: 'Read work/board.md' })
  assert.deepEqual(m.q1, { seq: 1, end: 0, text: '', doing: 'Read work/board.md' })
  m = logic.applyQuickLive(m, { conv: 'q1', seq: 2, at: 0, text: 'Seven ', doing: null })
  m = logic.applyQuickLive(m, { conv: 'q1', seq: 3, at: 6, text: 'of eleven.', doing: null })
  assert.equal(m.q1.text, 'Seven of eleven.')
  // an event that came before the state the page connected with is in that state already
  const same = logic.applyQuickLive(m, { conv: 'q1', seq: 3, at: 6, text: 'of eleven.', doing: null })
  assert.equal(same, m)
  // a piece that does not continue where the page stands is never glued on
  assert.equal(logic.applyQuickLive(m, { conv: 'q1', seq: 9, at: 40, text: 'later', doing: null }), m)
  // a new message comes whole and takes the place of the old text
  m = logic.applyQuickLive(m, { conv: 'q1', seq: 4, at: 0, text: 'Found it.', doing: null, full: true })
  assert.deepEqual(m.q1, { seq: 4, end: 9, text: 'Found it.', doing: null })
  // the turn is over
  m = logic.applyQuickLive(m, { conv: 'q1', text: null, doing: null })
  assert.deepEqual(m, {})
  // a piece of an answer the page never saw begin waits for the state: only a start at 0 opens one
  assert.deepEqual(logic.applyQuickLive({}, { conv: 'q2', seq: 5, at: 3, text: 'x', doing: null }), {})
})

test('quickLiveSnapshot takes the whole text a connecting page gets in its state', () => {
  const m = logic.quickLiveSnapshot({ q1: { conv: 'q1', seq: 7, at: 0, text: 'Seven of eleven.', doing: null, full: true } })
  assert.deepEqual(m, { q1: { seq: 7, end: 16, text: 'Seven of eleven.', doing: null } })
  assert.equal(logic.applyQuickLive(m, { conv: 'q1', seq: 7, at: 6, text: 'of eleven.', doing: null }), m)
  assert.equal(logic.applyQuickLive(m, { conv: 'q1', seq: 8, at: 16, text: ' Done.', doing: null }).q1.text, 'Seven of eleven. Done.')
  assert.deepEqual(logic.quickLiveSnapshot(null), {})
})

test('whenShown runs a render tick only while the tab is in view', () => {
  const doc = { hidden: true }
  let ticks = 0
  const tick = logic.whenShown(doc, () => { ticks += 1 })
  tick(); tick()
  assert.equal(ticks, 0, 'a hidden tab renders nothing')
  doc.hidden = false
  tick()
  assert.equal(ticks, 1)
})

test('app.js runs its render ticks through whenShown and keeps the live text out of the store', () => {
  const src = fs.readFileSync(path.join(WEB, 'app.js'), 'utf8')
  for (const m of src.matchAll(/setInterval\(([^\n]*)/g)) assert.match(m[1], /^tick\b|^whenShown\(/, m[0])
  assert.doesNotMatch(src, /quickLive:/, 'the live text has its own small store (views/chat.js quickLive)')
  const handler = src.match(/\n  quick_live\(p\) \{\n([\s\S]*?)\n  \},/)
  assert.ok(handler, 'the quick_live handler')
  assert.doesNotMatch(handler[1], /store\.set/, 'a piece of an answer never renders the whole page')
  assert.match(src, /addEventListener\('visibilitychange'/, 'a tab coming back into view catches up at once')
})

test('rovingIndex: arrows step around the ends, Home and End jump, other keys and empty groups do nothing (#401)', () => {
  assert.equal(logic.rovingIndex(4, 1, 'ArrowRight'), 2)
  assert.equal(logic.rovingIndex(4, 1, 'ArrowDown'), 2)
  assert.equal(logic.rovingIndex(4, 3, 'ArrowRight'), 0)
  assert.equal(logic.rovingIndex(4, 1, 'ArrowLeft'), 0)
  assert.equal(logic.rovingIndex(4, 0, 'ArrowUp'), 3)
  assert.equal(logic.rovingIndex(4, 2, 'Home'), 0)
  assert.equal(logic.rovingIndex(4, 0, 'End'), 3)
  assert.equal(logic.rovingIndex(4, 1, 'Enter'), -1)
  assert.equal(logic.rovingIndex(0, 0, 'ArrowRight'), -1)
  assert.equal(logic.rovingIndex(3, -1, 'ArrowRight'), 0)
})

test('aria roles: every radio group and tab list takes the arrow keys, every menu is a popover that moves focus (#401)', () => {
  for (const file of ['triage.js', ...COMPONENT_FILES]) {
    const src = read(file)
    const groups = [...src.matchAll(/<[a-z]+\b[^>]*role="(radiogroup|tablist)"[^>]*>/g)]
    for (const [tag, role] of groups) assert.match(tag, /onKeyDown=\$\{/, `${file}: a ${role} without the arrow keys: ${tag}`)
    if (/role="radio"/.test(src)) assert.match(src, /role="radiogroup"/, `${file}: role="radio" outside a radiogroup`)
    if (/role="tab"/.test(src)) assert.match(src, /role="tablist"/, `${file}: role="tab" outside a tablist`)
    if (/role="menu"/.test(src)) assert.match(src, /usePopover\(/, `${file}: a menu without usePopover`)
    if (file !== 'views/parts.js') assert.doesNotMatch(src, /const esc = e => \{ if \(e\.key === 'Escape'\) \{ e\.stopPropagation\(\); setOpen\(false\) \} \}/,
      `${file}: a popover of its own instead of usePopover`)
  }
})

// ---------------------------------------------------------------- the tab view's screen poll (#387)

test('screenPoll: an unchanged answer keeps the screen object and slows the poll down to its ceiling', () => {
  const { screenPoll, SCREEN_POLL_MS, SCREEN_POLL_MAX_MS } = logic
  const first = { ref: 'surface:7', text: '> hi', hash: 'aa11' }
  const a = screenPoll(null, first)
  assert.equal(a.screen, first)
  assert.equal(a.delay, SCREEN_POLL_MS)
  let delay = a.delay
  const delays = []
  for (let i = 0; i < 6; i++) {
    const next = screenPoll(first, { ref: 'surface:7', unchanged: true, hash: 'aa11' }, delay)
    assert.equal(next.screen, first, 'the held object stays, so the view does not render again')
    assert.ok(next.delay >= delay, `the interval never shrinks while idle: ${next.delay} < ${delay}`)
    delay = next.delay
    delays.push(delay)
  }
  assert.ok(delays[0] > SCREEN_POLL_MS, 'the first idle answer already waits longer')
  assert.equal(delays.at(-1), SCREEN_POLL_MAX_MS)
  // the same text sent in full (another page asked first, a server without since) counts as unchanged too
  assert.equal(screenPoll(first, { ...first }, delay).screen, first)
  // a change replaces the screen and the poll is fast again
  const changed = { ref: 'surface:7', text: '> hi\n⏺ ok', hash: 'bb22' }
  const b = screenPoll(first, changed, SCREEN_POLL_MAX_MS)
  assert.equal(b.screen, changed)
  assert.equal(b.delay, SCREEN_POLL_MS)
})

test('api.tabScreen names the hash the page holds, and asks plainly without one', async () => {
  const got = []
  const a = api.createApi({ get: async p => { got.push(p); return { ok: true } }, post: async () => ({ ok: true }), events: () => ({}) })
  await a.tabScreen('surface:7')
  await a.tabScreen('surface:7', '0123abcd')
  assert.deepEqual(got, ['/api/tab/screen?ref=surface%3A7', '/api/tab/screen?ref=surface%3A7&since=0123abcd'])
})

test('api: the activity of a point, fresh on demand; an attachment posted with the token; a document linked, never fetched', async () => {
  const got = []
  const posted = []
  const a = api.createApi({ get: async p => { got.push(p); return { ok: true } }, post: async (p, b, csrf) => { posted.push([p, b, csrf]); return { ok: true } },
    events: () => ({}) })
  a.setCsrf('tok')
  await a.activity('task:demo-task')
  await a.activity('inbox:20261009-0900-a b', true)
  assert.deepEqual(got, ['/api/flow/activity?key=task%3Ademo-task', '/api/flow/activity?key=inbox%3A20261009-0900-a%20b&fresh=1'])
  await a.attach('task:demo-task', 'Offer v2.pdf', 'aGk=')
  assert.deepEqual(posted, [['/api/flow/attach', { key: 'task:demo-task', name: 'Offer v2.pdf', data: 'aGk=' }, 'tok']])
  // the link of a document: the path itself on the real server, whatever the transport makes of it in the demo
  const href = '/api/flow/doc?slug=demo-task&path=deliverables%2FOffer%20v2.pdf'
  assert.equal(a.docHref('demo-task', 'deliverables/Offer v2.pdf'), href)
  const b = api.createApi({ get: async () => ({}), post: async () => ({}), events: () => ({}), href: p => `blob:${p.length}` })
  assert.equal(b.docHref('demo-task', 'deliverables/Offer v2.pdf'), `blob:${href.length}`)
  assert.equal(got.length, 2, 'linking fetched nothing')
})

test('the demo answers the tab screen like the server: a hash, and unchanged without text to it', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'bridge-cockpit-screen-'))
  try {
    fs.cpSync(WEB, path.join(dir, 'web'), { recursive: true })
    fs.writeFileSync(path.join(dir, 'web', 'package.json'), '{"type":"module"}')
    const mock = await import(pathToFileURL(path.join(dir, 'web', 'mock.js')).href)
    const tr = mock.createMockTransport({ lang: 'en', latency: 0 })
    const ref = encodeURIComponent((await tr.get('/api/state')).data.tabs.tabs[0].ref)
    const full = (await tr.get(`/api/tab/screen?ref=${ref}`)).data
    assert.ok(full.text && /^[0-9a-f]{8,}$/.test(full.hash), JSON.stringify(full))
    const same = (await tr.get(`/api/tab/screen?ref=${ref}&since=${full.hash}`)).data
    assert.equal(same.unchanged, true)
    assert.equal(same.text, undefined)
    assert.equal((await tr.get(`/api/tab/screen?ref=${ref}&since=0000`)).data.text, full.text)
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})

// ---------------------------------------------------------------- what a tab waits for, answered from the page

const ASK_HASH = '0123456789abcdef'
const askTab = (over = {}) => ({ ref: 'surface:7', name: 'alpha', workspace: 'Ops', state: 'needs-you', waiting: true,
  is_control: false, filed_by: null, last: '', ask: { text: 'Do you want to proceed?', hash: ASK_HASH, yes_no: true, draft: false,
    options: [{ n: 1, label: 'Yes' }, { n: 2, label: 'Yes, and do not ask again' }, { n: 3, label: 'No, tell Claude what to do' }] }, ...over })
const allCaps = { driver: { caps: ['tabs', 'send', 'key', 'focus', 'screen'] } }
const verbsOf = r => r.buttons.map(b => b.verb)

test('replyOptions gives one button per option for needs-you and no text box', () => {
  const en = text.TABLES.en
  const r = logic.replyOptions(askTab(), allCaps, en)
  assert.equal(r.textBox, false)
  assert.deepEqual(r.buttons.filter(b => b.verb === 'tab_option').map(b => [b.label, b.args.n]),
    [['Yes', 1], ['Yes, and do not ask again', 2], ['No, tell Claude what to do', 3]])
  // "Yes" is never "press 1" on a dialog: no tab_yes beside the options, the tab itself stays one click away
  assert.deepEqual(verbsOf(r), ['tab_option', 'tab_option', 'tab_option', 'tab_jump'])
  assert.equal(r.buttons.at(-1).label, en.reply.openTab)
  assert.equal(new Set(r.buttons.map(b => b.id)).size, r.buttons.length)
  // a dialog that could not be read: the tab, and today's yes and no
  const unread = logic.replyOptions(askTab({ ask: null }), allCaps, en)
  assert.deepEqual(verbsOf(unread), ['tab_jump', 'tab_yes', 'tab_no'])
  assert.equal(unread.textBox, false)
})

test('replyOptions gives yes and no only for a yes or no question', () => {
  const en = text.TABLES.en
  const waiting = askTab({ ref: 'surface:12', name: 'research', state: 'waiting',
    ask: { text: 'Should I summarise them?', hash: ASK_HASH, yes_no: true, draft: false, options: [] } })
  const r = logic.replyOptions(waiting, allCaps, en)
  assert.deepEqual(verbsOf(r), ['tab_send', 'tab_send', 'tab_go_on'])
  assert.deepEqual(r.buttons.slice(0, 2).map(b => [b.label, b.args.text]), [[en.reply.yes, en.reply.yesText], [en.reply.no, en.reply.noText]])
  assert.equal(r.textBox, true)
  const de = logic.replyOptions(waiting, allCaps, text.TABLES.de)
  assert.deepEqual(de.buttons.slice(0, 2).map(b => b.args.text), ['Ja', 'Nein'])
})

test('replyOptions gives go on and a text box for a summary, go on hidden when filed', () => {
  const en = text.TABLES.en
  const summary = askTab({ state: 'waiting', ask: { text: 'Done, the tests are green.', hash: ASK_HASH, yes_no: false, draft: false, options: [] } })
  const r = logic.replyOptions(summary, allCaps, en)
  assert.deepEqual(verbsOf(r), ['tab_go_on'])
  assert.equal(r.buttons[0].label, en.reply.goOn)
  assert.equal(r.textBox, true)
  const filed = logic.replyOptions({ ...summary, filed_by: 'inbox:x', waiting: false }, allCaps, en)
  assert.deepEqual(verbsOf(filed), [])
  assert.equal(filed.textBox, true)
  // without a question read (no screen right, nothing readable): the same as a summary
  assert.deepEqual(verbsOf(logic.replyOptions({ ...summary, ask: null }, allCaps, en)), ['tab_go_on'])
  // the control session answers through its own box, and a tab at work waits for nothing
  assert.deepEqual(logic.replyOptions({ ...summary, is_control: true }, allCaps, en), { buttons: [], textBox: false })
  assert.deepEqual(logic.replyOptions({ ...summary, state: 'working' }, allCaps, en), { buttons: [], textBox: false })
})

test('replyOptions leads with the answer a waiting tab holds ready and offers nothing that types text beside it', () => {
  const en = text.TABLES.en
  const de = text.TABLES.de
  const ready = askTab({ state: 'waiting', ask: { text: 'Soll ich es noch einmal versuchen?', hash: ASK_HASH, yes_no: true, draft: true,
    suggestion: 'ja, Kontakt nochmal versuchen', options: [] } })
  const r = logic.replyOptions(ready, allCaps, de)
  assert.deepEqual(verbsOf(r), ['tab_accept'])
  assert.equal(r.buttons[0].label, '„ja, Kontakt nochmal versuchen“ senden')
  assert.deepEqual(r.buttons[0].args, { tab_ref: 'surface:7', text: 'ja, Kontakt nochmal versuchen', seen: ASK_HASH, name: 'alpha' })
  // the server refuses typed words while the input line holds text (tab_draft): no field for them either
  assert.equal(r.textBox, false)
  assert.equal(logic.replyOptions(ready, allCaps, en).buttons[0].label, 'Send "ja, Kontakt nochmal versuchen"')
  // without the key right of the driver: nothing extra, and still nothing that types
  const noKey = { driver: { caps: ['tabs', 'send', 'focus'] } }
  // (only the way to the tab, where the draft is sent or cleared)
  assert.deepEqual(verbsOf(logic.replyOptions(ready, noKey, en)), ['tab_jump'])
  assert.equal(logic.replyOptions(ready, noKey, en).textBox, false)
  // something typed that offers no answer (`❯ #`): nothing that types, nothing to accept, the way to the tab
  const typed = { ...ready, ask: { ...ready.ask, suggestion: null } }
  assert.deepEqual(verbsOf(logic.replyOptions(typed, allCaps, en)), ['tab_jump'])
  assert.equal(logic.replyOptions(typed, allCaps, en).textBox, false)
})

test('replyOptions never offers an answer the server refuses in the state the tab is in', () => {
  // a draft in the input line: the server refuses tab_send and tab_go_on (actions_tabs.py guard_fresh, tab_draft)
  const types = b => b.verb === 'tab_send' || b.verb === 'tab_go_on'
  for (const t of [text.TABLES.en, text.TABLES.de]) {
    for (const yes_no of [true, false]) {
      for (const suggestion of ['go on', null]) {
        const tab = askTab({ state: 'waiting', ask: { text: 'Go on?', hash: ASK_HASH, yes_no, draft: true, suggestion, options: [] } })
        const r = logic.replyOptions(tab, allCaps, t)
        assert.ok(!r.buttons.some(types), JSON.stringify(r.buttons))
        assert.equal(r.textBox, false)
        // the answer it holds ready is pressed only with the question it was read for
        assert.ok(r.buttons.every(b => b.verb !== 'tab_accept' || b.args.seen === ASK_HASH))
      }
    }
  }
  // without the hash of the question there is no accept (the server needs it)
  const unhashed = askTab({ state: 'waiting', ask: { text: 'Go on?', hash: null, yes_no: true, draft: true, suggestion: 'go on', options: [] } })
  assert.deepEqual(verbsOf(logic.replyOptions(unhashed, allCaps, text.TABLES.en)), ['tab_jump'])
})

test('replyOptions hides key buttons without the key cap and text replies without send', () => {
  const en = text.TABLES.en
  const noKey = { driver: { caps: ['tabs', 'send', 'focus'] } }
  assert.deepEqual(verbsOf(logic.replyOptions(askTab(), noKey, en)), ['tab_jump'])
  assert.deepEqual(verbsOf(logic.replyOptions(askTab({ ask: null }), noKey, en)), ['tab_jump'])
  const noSend = { driver: { caps: ['tabs', 'key'] } }
  const waiting = askTab({ state: 'waiting', ask: { text: 'Go on?', hash: ASK_HASH, yes_no: true, draft: false, options: [] } })
  assert.deepEqual(logic.replyOptions(waiting, noSend, en), { buttons: [], textBox: false })
  assert.deepEqual(verbsOf(logic.replyOptions(askTab(), noSend, en)), ['tab_option', 'tab_option', 'tab_option'])
  // before the driver answered every control shows, as canTab says
  assert.deepEqual(verbsOf(logic.replyOptions(waiting, { driver: { caps: null } }, en)), ['tab_send', 'tab_send', 'tab_go_on'])
})

test('replies carry expect, the ask hash and the tab name', () => {
  const en = text.TABLES.en
  const options = logic.replyOptions(askTab(), allCaps, en).buttons
  assert.deepEqual(options[1].args, { tab_ref: 'surface:7', n: 2, seen: ASK_HASH, name: 'alpha' })
  assert.deepEqual(options.at(-1).args, { tab_ref: 'surface:7' })
  const waiting = askTab({ state: 'waiting', ask: { text: 'Go on?', hash: ASK_HASH, yes_no: true, draft: false, options: [] } })
  const [yes, , goOn] = logic.replyOptions(waiting, allCaps, en).buttons
  assert.deepEqual(yes.args, { tab_ref: 'surface:7', text: en.reply.yesText, expect: 'waiting', seen: ASK_HASH, name: 'alpha' })
  assert.deepEqual(goOn.args, { tab_ref: 'surface:7', seen: ASK_HASH, name: 'alpha' })
  assert.deepEqual(logic.replySend(waiting, 'please go on'),
    { verb: 'tab_send', args: { tab_ref: 'surface:7', text: 'please go on', expect: 'waiting', seen: ASK_HASH, name: 'alpha' } })
  // no question read: no seen, the rest stays
  assert.deepEqual(logic.replySend({ ...waiting, ask: null }, 'x').args, { tab_ref: 'surface:7', text: 'x', expect: 'waiting', name: 'alpha' })
  assert.deepEqual(logic.replyOptions(askTab({ ask: null }), allCaps, en).buttons[1].args, { tab_ref: 'surface:7', name: 'alpha' })
})

test('a reply names the tab only by a name the server can take: 1 to 120 characters, no control characters', () => {
  const en = text.TABLES.en
  const waiting = askTab({ state: 'waiting', ask: { text: 'Go on?', hash: ASK_HASH, yes_no: true, draft: false, options: [] } })
  // a title of only a status glyph reads as '', a long one is past the validator: neither may refuse every answer
  for (const name of ['', 'x'.repeat(121), 'bell\u0007tab', null, undefined]) {
    const args = logic.replySend({ ...waiting, name }, 'go').args
    assert.ok(!('name' in args), JSON.stringify(name))
    assert.equal(args.seen, ASK_HASH)
    const [yes] = logic.replyOptions({ ...waiting, name }, allCaps, en).buttons
    assert.ok(!('name' in yes.args))
  }
  assert.equal(logic.replySend({ ...waiting, name: 'x'.repeat(120) }, 'go').args.name, 'x'.repeat(120))
})

test('an answer marks only the occurrence of the question it went to', () => {
  const tab = askTab({ state: 'waiting', since_ms: 5000, ask: { text: 'Run npm test?', hash: ASK_HASH, yes_no: true, draft: false, options: [] } })
  const mark = logic.answerMark(tab, 'Yes', 9000)
  assert.deepEqual(mark, { hash: ASK_HASH, q: 'Yes', ms: 9000, since: 5000, state: 'waiting' })
  assert.equal(logic.isAnswered(mark, tab), true)
  // the same words asked again later: the tab went to work and came back, its state started anew
  assert.equal(logic.isAnswered(mark, { ...tab, since_ms: 12000 }), false)
  assert.equal(logic.isAnswered(mark, { ...tab, state: 'needs-you' }), false)
  assert.equal(logic.isAnswered(mark, { ...tab, ask: { ...tab.ask, hash: 'f'.repeat(16) } }), false)
  assert.equal(logic.isAnswered(null, tab), false)
  assert.equal(logic.isAnswered({ ...mark, hash: null }, { ...tab, ask: null }), false)
})

test('pruneAnswered forgets an answer after two minutes and keeps the object when nothing goes', () => {
  const answered = { 'surface:7': { hash: ASK_HASH, q: 'Yes', ms: 1000 }, 'surface:9': { hash: null, q: 'x', ms: 100000 } }
  assert.equal(logic.pruneAnswered(answered, 100000), answered)
  assert.deepEqual(Object.keys(logic.pruneAnswered(answered, 1000 + logic.ANSWERED_KEEP_MS)), ['surface:9'])
  assert.deepEqual(logic.pruneAnswered(undefined, 5), {})
})

test('text tables: the reply words of a tab in both languages, with the answer they name', () => {
  for (const t of Object.values(text.TABLES)) {
    for (const k of ['asks', 'yes', 'no', 'goOn', 'yesText', 'noText', 'placeholder', 'send', 'movedOn', 'unreadable', 'openTab', 'draft']) {
      assert.equal(typeof t.reply[k], 'string', k)
    }
    assert.match(t.reply.answered('Yes'), /Yes/)
    assert.equal(typeof t.errors.tab_moved, 'string')
    assert.equal(typeof t.errors.tab_draft, 'string')
  }
  assert.equal(text.TABLES.en.reply.asks, 'Waiting for you')
  assert.equal(text.TABLES.de.reply.asks, 'Wartet auf dich')
})

// ---------------------------------------------------------------- renaming a tab or a workspace

test('canRename hides rename for task tabs, the control tab, glyph-state agent tabs and without the cap', () => {
  const s = { driver: { caps: ['tabs', 'rename'] } }
  const own = { ref: 's:1', name: 'scratch', state: 'waiting', slug: null, item: null, team: null, is_control: false }
  assert.equal(logic.canRename(s, own), true)
  assert.equal(logic.canRename(s, { ...own, state_source: 'hook' }), true)
  assert.equal(logic.canRename(s, { ...own, slug: 'demo-task' }), false)
  assert.equal(logic.canRename(s, { ...own, item: '20261009-0910-tidy-labels-c3d4' }), false)
  assert.equal(logic.canRename(s, { ...own, team: 'build' }), false)
  assert.equal(logic.canRename(s, { ...own, is_control: true }), false)
  // a state read off the title glyph goes with a name of its own; a shell has none to lose
  assert.equal(logic.canRename(s, { ...own, state_source: 'glyph' }), false)
  assert.equal(logic.canRename(s, { ...own, state_source: 'glyph', state: 'shell' }), true)
  assert.equal(logic.canRename({ driver: { caps: ['tabs'] } }, own), false)
  assert.equal(logic.canRename({ driver: { caps: null } }, own), true)       // not known yet: offered
  assert.equal(logic.canRename(s, null), false)
})

test('canRenameWorkspace needs a ref and the cap and works for a tmux room built from tabs', () => {
  const caps = { driver: { caps: ['tabs', 'rename', 'rename_workspace'] } }
  const listed = { ...caps, rooms: { control: 'Control' }, tabs: { workspaces: [
    { ref: 'workspace:1', title: 'Control' }, { ref: 'workspace:2', title: 'Demo' }], tabs: [] } }
  const [control, demo] = logic.roomsOf(listed).workspaces
  assert.equal(logic.canRenameWorkspace(listed, demo), true)
  assert.equal(logic.canRenameWorkspace(listed, control), false)            // the control workspace keeps its name
  assert.equal(logic.canRenameWorkspace({ ...listed, driver: { caps: ['tabs', 'rename'] } }, demo), false)
  assert.equal(logic.canRenameWorkspace(listed, { ...demo, ref: null }), false)
  // tmux lists no workspaces: the room takes the session id its tabs share
  const tmux = { ...caps, rooms: {}, tabs: { workspaces: null, tabs: [
    { ref: '%1', ws_ref: '$2', workspace: 'Work', name: 'one', state: 'shell' },
    { ref: '%2', ws_ref: '$2', workspace: 'Work', name: 'two', state: 'shell' }] } }
  const [work] = logic.roomsOf(tmux).workspaces
  assert.equal(work.ref, '$2')
  assert.equal(logic.canRenameWorkspace(tmux, work), true)
  // a room whose tabs do not share one ref cannot be addressed
  const mixed = { ...tmux, tabs: { ...tmux.tabs, tabs: [tmux.tabs.tabs[0], { ...tmux.tabs.tabs[1], ws_ref: null }] } }
  assert.equal(logic.canRenameWorkspace(mixed, logic.roomsOf(mixed).workspaces[0]), false)
  // the room of the control tab keeps its name too, whatever it is called
  const ctl = { ...tmux, tabs: { ...tmux.tabs, tabs: [{ ...tmux.tabs.tabs[0], is_control: true }] } }
  assert.equal(logic.canRenameWorkspace(ctl, logic.roomsOf(ctl).workspaces[0]), false)
})

// ---------------------------------------------------------------- organize with AI (views/organize.js)

const ORG_STATE = {
  rooms: { control: 'Control' },
  tabs: {
    workspaces: [{ ref: 'workspace:1', title: 'Control' }, { ref: 'workspace:2', title: 'Demo', color_name: 'Blue' },
      { ref: 'workspace:6', title: 'misc' }],
    tabs: [{ ref: 'surface:11', ws_ref: 'workspace:2', workspace: 'Demo', name: 'free tab', state: 'working' },
      { ref: 'surface:14', ws_ref: 'workspace:2', workspace: 'Demo', name: 'Notes', state: 'shell' },
      { ref: 'surface:16', ws_ref: 'workspace:6', workspace: 'misc', name: 'lonely', state: 'shell' }],
  },
}
const ORG_PROPOSAL = { id: 'o0123456789', at_ms: 1, scope: 2, items: [
  { id: 'ws_color:workspace:2', kind: 'ws_color', ref: 'workspace:2', from: 'Blue', to: 'Teal', why: 'c', cap: 'set_color' },
  { id: 'tab_title:surface:11', kind: 'tab_title', ref: 'surface:11', from: 'free tab', to: 'Docs build', why: 'n', cap: 'rename' },
  { id: 'tab_move:surface:14', kind: 'tab_move', ref: 'surface:14', from: 'workspace:2', to: 'workspace:6', why: 'm', cap: 'move_tab' },
  { id: 'ws_title:workspace:6', kind: 'ws_title', ref: 'workspace:6', from: 'misc', to: 'App', why: 't', cap: 'rename_workspace' },
  { id: 'ws_description:workspace:6', kind: 'ws_description', ref: 'workspace:6', from: null, to: 'The app', why: 'd', cap: 'set_description' },
] }

test('organizeGroups groups by workspace and ticks nothing by default', () => {
  const groups = logic.organizeGroups(ORG_PROPOSAL, logic.roomsOf(ORG_STATE))
  assert.deepEqual(groups.map(g => [g.ref, g.title, g.items.map(i => i.id)]), [
    ['workspace:2', 'Demo', ['ws_color:workspace:2', 'tab_title:surface:11', 'tab_move:surface:14']],
    ['workspace:6', 'misc', ['ws_title:workspace:6', 'ws_description:workspace:6']],
  ])
  const move = groups[0].items.find(i => i.kind === 'tab_move')
  assert.deepEqual([move.fromText, move.toText, move.subject], ['Demo', 'misc', 'Notes'])
  const color = groups[0].items[0]
  assert.deepEqual([color.fromText, color.toText, color.subject], ['Blue', 'Teal', 'Demo'])
  assert.equal(groups[1].items[1].fromText, '')
  // a workspace the rooms no longer show still gets its group, by its ref
  const lost = logic.organizeGroups({ ...ORG_PROPOSAL, items: [{ ...ORG_PROPOSAL.items[3], ref: 'workspace:77' }] }, logic.roomsOf(ORG_STATE))
  assert.deepEqual(lost.map(g => [g.ref, g.title]), [['workspace:77', 'workspace:77']])
  // nothing ticked until a person ticks it
  assert.deepEqual(logic.organizeTicks.ids({}, ORG_PROPOSAL), [])
  assert.deepEqual(logic.organizeTicks.ids(logic.organizeTicks.all(ORG_PROPOSAL), ORG_PROPOSAL), ORG_PROPOSAL.items.map(i => i.id))
  assert.equal(logic.organizeGroups(null, logic.roomsOf(ORG_STATE)).length, 0)
})

test('a group tick ticks only that workspace', () => {
  const [demo, misc] = logic.organizeGroups(ORG_PROPOSAL, logic.roomsOf(ORG_STATE))
  const t = logic.organizeTicks
  let ticks = t.group({}, misc, true)
  assert.deepEqual(t.ids(ticks, ORG_PROPOSAL), ['ws_title:workspace:6', 'ws_description:workspace:6'])
  assert.equal(t.groupState(ticks, misc), 'all')
  assert.equal(t.groupState(ticks, demo), 'none')
  ticks = t.toggle(ticks, 'tab_move:surface:14')
  assert.equal(t.groupState(ticks, demo), 'some')
  ticks = t.group(ticks, misc, false)
  assert.deepEqual(t.ids(ticks, ORG_PROPOSAL), ['tab_move:surface:14'])
  // a tick of an id the proposal does not hold is never sent
  assert.deepEqual(t.ids({ ...ticks, 'tab_title:surface:99': true }, ORG_PROPOSAL), ['tab_move:surface:14'])
})

test('apply is disabled until one item is ticked', () => {
  const t = logic.organizeTicks
  assert.equal(t.canApply({}, ORG_PROPOSAL), false)
  assert.equal(t.canApply({ 'ws_color:workspace:2': false }, ORG_PROPOSAL), false)
  assert.equal(t.canApply({ 'ws_color:workspace:2': true }, ORG_PROPOSAL), true)
  assert.equal(t.canApply({ 'ws_color:workspace:2': true }, null), false)
})

// ---------------------------------------------------------------- the chat: one field, two fixed buttons (round 6d C4), handoff status (package 5)

test('6d C4: the chat no longer guesses a route: no routeOf, no route word lists, no hint under the field', () => {
  assert.equal(logic.routeOf, undefined)
  for (const lang of ['en', 'de']) {
    const t = text.TABLES[lang]
    assert.equal(t.route, undefined, lang)
    assert.equal(t.chatSolveHint, undefined, lang)
    assert.ok(t.chatPlaceholder && !/Cmd|Ctrl|Enter/.test(t.chatPlaceholder), lang)
  }
  assert.equal(text.TABLES.de.chatPlaceholder, 'Frage oder Auftrag')
  assert.equal(text.TABLES.de.chatAsk, 'Fragen')
  assert.equal(text.TABLES.de.chatSolve, 'AI machen lassen')
})

// ---------------------------------------------------------------- the questions kept a week (round 6d C1)

test('6d C1: the questions say how long they stay, in days from a day on, else in hours, and nothing when kept for good', () => {
  const de = text.TABLES.de.asks.kept
  const en = text.TABLES.en.asks.kept
  assert.equal(de(168), 'Fragen bleiben 7 Tage in der Liste, danach stehen sie im Archiv.')
  assert.equal(en(24), 'Questions stay in the list for 1 day, then they stand in the archive.')
  assert.equal(en(36), 'Questions stay in the list for 36 hours, then they stand in the archive.')
  assert.equal(de(1), 'Fragen bleiben 1 Stunde in der Liste, danach stehen sie im Archiv.')
  assert.equal(de(0), 'Fragen bleiben in der Liste, bis du sie entfernst.')
  assert.equal(logic.keepHoursOf({ keep_hours: 168 }), 168)
  assert.equal(logic.keepHoursOf({}), 24, 'the server default (config.py chat_keep_hours)')
  assert.equal(logic.keepHoursOf(null), 24)
})

// ---------------------------------------------------------------- the Chat opens where you were (round 6d C3)

test('6d C3: the room kept in this browser is read back only in its known shapes', () => {
  assert.deepEqual(logic.roomKept('{"kind":"tab","id":"surface:12"}'), { kind: 'tab', id: 'surface:12', kept: true })
  assert.deepEqual(logic.roomKept('{"kind":"chat"}'), { kind: 'chat', kept: true })
  assert.deepEqual(logic.roomKept('{"kind":"ws","id":"workspace:2"}'), { kind: 'ws', id: 'workspace:2', kept: true })
  for (const bad of [null, '', 'surface:12', '{"kind":"tab"}', '{"kind":"door","id":"x"}', '[1]', '{"kind":"tab","id":5}',
    JSON.stringify({ kind: 'tab', id: 'x'.repeat(300) })]) {
    assert.equal(logic.roomKept(bad), null, String(bad))
  }
  // what is written is the room without its mark
  assert.equal(logic.roomToKeep({ kind: 'tab', id: 'surface:12', kept: true }), '{"kind":"tab","id":"surface:12"}')
  assert.equal(logic.roomToKeep({ kind: 'chat' }), '{"kind":"chat"}')
  assert.equal(logic.roomToKeep(null), null)
})

test('6d C3: a kept room that is gone gives way to the chat, a room picked by hand keeps saying it is closed', () => {
  const tabs = { tabs: [{ ref: 'surface:7', name: 'a', state: 'waiting' }] }
  assert.deepEqual(logic.roomShown({ ui: { room: { kind: 'tab', id: 'surface:9', kept: true } }, tabs }), { kind: 'chat' })
  assert.deepEqual(logic.roomShown({ ui: { room: { kind: 'tab', id: 'surface:7', kept: true } }, tabs }), { kind: 'tab', id: 'surface:7', kept: true })
  assert.deepEqual(logic.roomShown({ ui: { room: { kind: 'tab', id: 'surface:9' } }, tabs }), { kind: 'tab', id: 'surface:9' })
  // before the first list of tabs nothing is known gone yet
  assert.deepEqual(logic.roomShown({ ui: { room: { kind: 'tab', id: 'surface:9', kept: true } }, tabs: null }), { kind: 'tab', id: 'surface:9', kept: true })
  assert.deepEqual(logic.roomShown({ ui: { room: null } }), { kind: 'chat' })
  assert.deepEqual(logic.roomShown({ ui: { room: { kind: 'ws', id: 'workspace:9', kept: true } }, tabs: { ...tabs, workspaces: [] } }), { kind: 'chat' })
})

test('6d C3: with nothing kept the Chat picks once: an open or freshly answered question, else the first tab that wants you', () => {
  const now = 1_000_000_000
  const conv = (id, ago, a = 'An answer.') => ({ id, started_ms: now - ago, last_ms: now - ago, running: false, turns: [{ q: `q ${id}`, a, error: null }] })
  const waiting = { tabs: [{ ref: 'surface:3', is_control: true, state: 'waiting' }, { ref: 'surface:7', name: 'x', state: 'needs-you', since_ms: now - 60000 }] }
  const s = (convs, tabs = waiting) => ({ now, quick: { convs, keep_hours: 168 }, tabs, model: null, ui: { room: null, quickConv: null } })
  assert.deepEqual(logic.chatLanding(s([conv('q0000000001', 5 * 60000)]), 'en'), { room: { kind: 'chat' }, conv: 'q0000000001' })
  assert.deepEqual(logic.chatLanding(s([conv('q0000000002', 3 * 3600000, null)]), 'en'), { room: { kind: 'chat' }, conv: 'q0000000002' })
  // answered long ago: the tab that wants you comes first
  assert.deepEqual(logic.chatLanding(s([conv('q0000000003', 3 * 3600000)]), 'en'), { room: { kind: 'tab', id: 'surface:7' }, conv: null })
  assert.equal(logic.chatLanding(s([], { tabs: [] }), 'en'), null)
  // something kept or picked already: no landing
  assert.equal(logic.chatLanding({ ...s([conv('q0000000001', 60000)]), ui: { room: { kind: 'chat' }, quickConv: null } }, 'en'), null)
  assert.equal(logic.chatLanding({ ...s([conv('q0000000001', 60000)]), ui: { room: null, quickConv: 'q0000000001' } }, 'en'), null)
})

// ---------------------------------------------------------------- where a tab came from (round 6d C5)

test('6d C5: a tab names what it came from: the question it was handed on from, a job, an inbox item or a task', () => {
  const conv = { id: 'q00000000c5', started_ms: 1, last_ms: 2, running: false, turns: [{ q: 'Why did the bot fail?', a: 'It ran out.' }],
    about: { kind: 'handoff', inbox: '20261028-0736-why-did-the-bot-c3d4' } }
  const model = {
    sections: [{ rows: [
      { key: 'inbox:20261028-0736-why-did-the-bot-c3d4', title: 'Why did the bot fail?', inbox_key: 'q00000000c5' },
      { key: 'inbox:20261028-0800-job-b6b6', title: 'Background job chat-bot on homebox: last run failed', inbox_key: 'worker:homebox:chat-bot' },
      { key: 'inbox:20261028-0900-label-tidy-c1c1', title: 'Tidy the labels', inbox_key: null },
    ] }],
    task_rows: [{ key: 'task:demo-task', title: 'The demo task' }],
    returns: [
      { key: 'inbox:20261028-0736-why-did-the-bot-c3d4', item: '20261028-0736-why-did-the-bot-c3d4', title: 'Why did the bot fail?', conv: 'q00000000c5', tab: { ref: 'surface:21' } },
      { key: 'inbox:20261028-0800-job-b6b6', item: '20261028-0800-job-b6b6', title: 'Background job chat-bot on homebox', tab: { ref: 'surface:22' } },
      { key: 'task:other-task', item: 'other-task', title: 'Step text of the start', tab: { ref: 'surface:25' } },
    ],
  }
  const s = { now: 3, model, quick: { convs: [conv] }, workers: { data: { runs: [{ host: 'homebox', id: 'chat-bot', title: 'Chat bot', state: 'last_run_failed' }] } } }
  const of = tab => logic.tabOrigin(s, tab, 'en')
  assert.deepEqual(of({ ref: 'surface:21', item: '20261028-0736-why-did-the-bot-c3d4' }),
    { kind: 'ask', key: 'ask:q00000000c5', conv: 'q00000000c5', title: 'Why did the bot fail?' })
  // the question is found by its handoff too, with no start on record
  assert.equal(logic.tabOrigin({ ...s, model: { ...model, returns: [] } }, { ref: 'surface:29', item: '20261028-0736-why-did-the-bot-c3d4' }, 'en').kind, 'ask')
  assert.deepEqual(of({ ref: 'surface:22', item: '20261028-0800-job-b6b6' }),
    { kind: 'job', key: 'worker:homebox:chat-bot', title: 'Chat bot · homebox' })
  assert.deepEqual(of({ ref: 'surface:23', item: '20261028-0900-label-tidy-c1c1' }),
    { kind: 'item', key: 'inbox:20261028-0900-label-tidy-c1c1', title: 'Tidy the labels' })
  assert.deepEqual(of({ ref: 'surface:24', slug: 'demo-task' }), { kind: 'task', key: 'task:demo-task', title: 'The demo task' })
  // a start found by its tab alone: the task's own title before the step text of the start
  assert.deepEqual(of({ ref: 'surface:25' }), { kind: 'task', key: 'task:other-task', title: 'other-task' })
  assert.equal(of({ ref: 'surface:3', is_control: true, item: '20261028-0900-label-tidy-c1c1' }), null)
  assert.equal(of({ ref: 'surface:26' }), null)
  assert.equal(of(null), null)
  // an item without a row keeps the title its start carried
  assert.deepEqual(logic.tabOrigin({ ...s, model: { returns: [{ key: 'inbox:20261028-1000-gone-a1a1', item: '20261028-1000-gone-a1a1', title: 'Gone from the page', tab: null }] } },
    { ref: 'surface:27', item: '20261028-1000-gone-a1a1' }, 'en'), { kind: 'item', key: 'inbox:20261028-1000-gone-a1a1', title: 'Gone from the page' })
  for (const lang of ['en', 'de']) assert.equal(typeof text.TABLES[lang].rooms.from, 'function', lang)
  assert.equal(text.TABLES.de.rooms.from('Tidy the labels'), 'aus: Tidy the labels')
})

const H = (over = {}) => ({ to: 'control', at_ms: 1000, status: 'queued', relay_id: 'r1', ...over })

test('handoffStatus maps queued, submitted, answered, offline, expired and stuck', () => {
  const st = (handed, records = [], tabs = []) => logic.handoffStatus(handed, records, tabs)
  assert.equal(st(null), null)
  assert.deepEqual(st(H({ status: 'starting' })), { word: 'starting', tone: 'info', action: null })
  assert.equal(st(H()).word, 'waiting')
  assert.equal(st(H(), [{ id: 'r1', status: 'submitted' }]).word, 'arrived')
  assert.equal(st(H(), [{ id: 'r1', status: 'answered' }]).word, 'answered')
  assert.equal(st(H(), [{ id: 'r1', status: 'expired' }]).word, 'expired')
  assert.equal(st(H(), [{ id: 'r1', status: 'stuck' }]).word, 'stuck')
  assert.equal(st(H(), [{ id: 'other', status: 'answered' }]).word, 'waiting', 'another record says nothing of this one')
  // offline: typed into the control tab when it waits, else tried again
  const off = H({ status: 'offline' })
  const control = { ref: 'surface:3', is_control: true, state: 'waiting' }
  assert.deepEqual(st(off, [{ id: 'r1', status: 'offline' }], [control]), { word: 'offline', tone: 'warning', action: 'ask_via_tab' })
  assert.equal(st(off, [], [{ ...control, state: 'working' }]).action, 'retry')
  assert.equal(st(H({ status: 'failed' })).action, 'retry')
  // the words exist in both languages
  for (const lang of ['en', 'de']) {
    const t = text.TABLES[lang].handoff
    for (const k of ['starting', 'started', 'waiting', 'arrived', 'answered', 'offline', 'sentToTab', 'running', 'failed',
      'manual', 'nothing', 'retry', 'expired', 'stuck', 'askViaTab', 'jump']) assert.ok(t[k], `${lang} ${k}`)
    assert.match(t.inTab('Docs'), /Docs/)
  }
})

test('handoffStatus maps every launch outcome', () => {
  // a minute after the start: no tab yet is no loss (a later moment without a tab is `gone`, below)
  const st = status => logic.handoffStatus({ to: 'tab', at_ms: 1, status, inbox_id: 'i1' }, [], [], 60_000)
  assert.deepEqual(st('started'), { word: 'started', tone: 'info', action: null })
  assert.equal(st('running').word, 'running')
  assert.equal(st('busy').word, 'running')
  assert.deepEqual(st('failed'), { word: 'failed', tone: 'danger', action: 'retry' })
  assert.deepEqual(st('partly'), { word: 'failed', tone: 'danger', action: 'retry' })
  assert.deepEqual(st('manual'), { word: 'manual', tone: 'warning', action: null })
  assert.deepEqual(st('nothing'), { word: 'nothing', tone: 'warning', action: 'retry' })
})

test('handoffStatus finds the started tab by its inbox item', () => {
  const tabs = [{ ref: 'surface:20', name: 'Other', item: 'i0' }, { ref: 'surface:21', name: 'Fix the printer', item: 'i1' }]
  for (const status of ['started', 'running', 'busy']) {
    assert.deepEqual(logic.handoffStatus({ to: 'tab', at_ms: 1, status, inbox_id: 'i1' }, [], tabs),
      { word: 'inTab', tone: 'success', action: 'jump', ref: 'surface:21', tab: 'Fix the printer' })
  }
  // a handoff still starting shows that, whatever tab carries the item
  assert.equal(logic.handoffStatus({ to: 'tab', at_ms: 1, status: 'starting', inbox_id: 'i1' }, [], tabs).word, 'starting')
})

test('handoffStatus reads what came back from the item: a result, a question, a close without a word', () => {
  // 28.10.: the chat still said "arrived in the tab" after the tab had closed the item with its note
  const tabs = [{ ref: 'surface:21', name: 'Fix the printer', item: 'i1' }]
  const st = (outcome, t = []) => logic.handoffStatus({ to: 'tab', at_ms: 1, status: 'started', inbox_id: 'i1', outcome }, [], t)
  assert.deepEqual(st({ text: 'Result: the bot runs', closed: true, at_ms: 5, asks: false }),
    { word: 'result', tone: 'success', action: null, text: 'the bot runs', at_ms: 5 })
  assert.deepEqual(st({ text: 'Question: close it?', closed: false, at_ms: 5, asks: true }, tabs),
    { word: 'asks', tone: 'warning', action: 'jump', ref: 'surface:21', tab: 'Fix the printer', text: 'close it?', at_ms: 5 })
  assert.equal(st({ text: 'Vendor wants 3.0', closed: false, at_ms: 5, asks: false }).tone, 'info')
  assert.deepEqual(st({ text: '', closed: true, at_ms: 5, asks: false }), { word: 'closed', tone: 'success', action: null, text: '', at_ms: 5 })
  for (const lang of ['en', 'de']) {
    const t = text.TABLES[lang].handoff
    assert.match(t.result('x1'), /x1/)
    assert.match(t.asks('x2'), /x2/)
    assert.ok(t.closed)
  }
  assert.equal(text.TABLES.de.handoff.result('ok'), 'Ergebnis: ok')
  assert.equal(text.TABLES.de.handoff.asks('ok?'), 'Fragt dich: ok?')
})

test('a start whose item note asks stays a question when its tab is gone, and works once its tab works again', () => {
  const r = { key: 'inbox:i1', item: 'i1', at_ms: 1000, stage: 'asks', tab: null, result: { kind: 'note', text: 'Question: close it?', asks: true } }
  assert.equal(logic.liveStage(r, [], 9e9), 'asks')
  assert.equal(logic.liveStage(r, [{ ref: 'surface:3', item: 'i1', state: 'working' }], 9e9), 'working')
})

// round 6d: questions found again. A question gets a title from what it is about, a handed one its marker
test('askTitle: by what it is about (job and state, row, task), else the first sentence cut at a word', () => {
  const s = { model: { sections: [{ rows: [{ key: 'inbox:i7', title: 'Renew the test certificate' }, { key: 'task:alpha', title: 'Ship the alpha' }] }] },
    workers: { data: { runs: [{ host: 'mini', id: 'chat-bot', title: 'chat-bot', state: 'last_run_failed' }] } } }
  const conv = (about, q = 'Something else entirely') => ({ id: 'q0000000001', about, turns: [{ q }] })
  assert.equal(logic.askTitle(conv({ kind: 'worker', key: 'worker:mini:chat-bot' }), s, 'de'), 'chat-bot · mini · letzter Lauf fehlgeschlagen')
  assert.equal(logic.askTitle(conv({ kind: 'worker', key: 'worker:mini:gone' }), s, 'en'), 'gone · mini')
  assert.equal(logic.askTitle(conv({ kind: 'row', key: 'inbox:i7', inbox: 'i7' }), s, 'en'), 'Renew the test certificate')
  assert.equal(logic.askTitle(conv({ kind: 'handoff', inbox: 'i7' }), s, 'en'), 'Renew the test certificate')
  assert.equal(logic.askTitle(conv({ kind: 'free', key: 'task:alpha', task: 'alpha' }), s, 'en'), 'Ship the alpha')
  assert.equal(logic.askTitle(conv({ title: 'Named by the page' }), s, 'en'), 'Named by the page')
  // the Stand of a failure is its day (spec 6d item 3: job, machine, state and day, never the copied trace)
  const failed = { ...s, workers: { data: { runs: [{ host: 'mini', id: 'chat-bot', title: 'chat-bot', state: 'last_run_failed',
    strip: [{ at: '2026-10-12T12:00:00Z', verdict: 'ok' }, { at: '2026-10-16T12:00:00Z', verdict: 'failed' }] }] } } }
  assert.equal(logic.askTitle(conv({ kind: 'worker', key: 'worker:mini:chat-bot' }), failed, 'de'), 'chat-bot · mini · letzter Lauf fehlgeschlagen 16.10.')
  // a question asked about a job before it carried what it is about: read from its own words, never the English trace
  assert.equal(logic.askTitle(conv(null, 'Hintergrundjob chat-bot auf mini: letzter Lauf fehlgeschlagen. the last run of chat-bot ended with 75 Was ist zu tun und warum?'), failed, 'de'),
    'chat-bot · mini · letzter Lauf fehlgeschlagen 16.10.')
  assert.equal(logic.askTitle(conv(null, 'Background job other on box: last run failed. It ended with 75. What now?'), s, 'en'),
    'other · box · last run failed')
  // nothing known: the first sentence, or the title in guillemets a row's prompt carries, cut at a word
  assert.equal(logic.askTitle(conv(null, 'Look at the backup. It ended with 75. What now?'), s, 'en'), 'Look at the backup.')
  assert.equal(logic.askTitle(conv(null, 'Briefing item: «Renew the old demo certificate» («demo»). Look at it.'), s, 'en'), 'Renew the old demo certificate')
  const long = logic.askTitle(conv(null, 'word '.repeat(40)), s, 'en')
  assert.ok(long.length <= 60 && long.endsWith('…') && !/wor…$/.test(long), long)
})

test('askOutcome and askMark: handed questions are marked in tab, done (with the outcome) or asks you', () => {
  // the one shape quick.py handoff_outcome writes on the handed record, also read by handoffStatus
  assert.equal(logic.askOutcome({}), null)
  assert.equal(logic.askOutcome({ handed: { outcome: { text: '', closed: false, at_ms: 1, asks: false } } }), null)
  assert.deepEqual(logic.askOutcome({ handed: { outcome: { text: 'Result: Restarted the job', closed: true, at_ms: 5, asks: false } } }),
    { text: 'Restarted the job', asks: false, closed: true, at_ms: 5 })
  assert.deepEqual(logic.askOutcome({ handed: { outcome: { text: 'Frage: Which machine?', closed: false, at_ms: 6, asks: true } } }),
    { text: 'Which machine?', asks: true, closed: false, at_ms: 6 })
  assert.deepEqual(logic.askOutcome({ handed: { outcome: { text: '', closed: true, at_ms: 7, asks: false } } }),
    { text: null, asks: false, closed: true, at_ms: 7 })
  const tabs = [{ ref: 'surface:21', name: 'Look at it', item: 'i1', state: 'working' }]
  const back = (text, closed = true, asks = false) => ({ outcome: { text, closed, at_ms: 5, asks } })
  const handed = (over = {}) => ({ id: 'q0000000002', turns: [{ q: 'x', a: 'y' }], handed: { to: 'tab', status: 'started', inbox_id: 'i1', ...over } })
  assert.deepEqual(logic.askMark(handed(), tabs), { word: 'inTab', tone: 'info', text: null, ref: 'surface:21' })
  assert.deepEqual(logic.askMark(handed(back('Nothing to do')), []), { word: 'done', tone: 'success', text: 'Nothing to do', ref: null })
  // a note while the item is open and its tab still works is no end yet
  assert.equal(logic.askMark(handed(back('Vendor wants 3.0', false)), tabs).word, 'inTab')
  assert.equal(logic.askMark(handed(), [{ ...tabs[0], state: 'needs-you' }]).word, 'asksYou')
  assert.equal(logic.askMark(handed(back('Question: Which one?', false, true)), []).word, 'asksYou')
  assert.equal(logic.askMark(handed({ status: 'failed' }), tabs), null)
  assert.equal(logic.askMark({ id: 'q0000000003', turns: [{ q: 'x', a: 'y' }] }, tabs), null)
})

test('askList: open and handed questions first, then the answered ones; equal titles get their time', () => {
  const now = new Date(2026, 9, 28, 9, 0).getTime()
  const at = (h, m, day = 28) => new Date(2026, 9, day, h, m).getTime()
  const q = (id, ms, over = {}) => ({ id, started_ms: ms, last_ms: ms, turns: [{ q: 'Job chat-bot failed. Why?', a: 'Because.' }], ...over })
  const convs = [q('q1', at(7, 34)), q('q2', at(7, 35), { handed: { to: 'tab', status: 'started', inbox_id: 'i1' } }),
    q('q3', at(8, 10), { turns: [{ q: 'Something new?', a: 'Yes.' }] }), q('q4', at(7, 0, 27), { running: true, turns: [{ q: 'Job chat-bot failed. Why?', a: null }] })]
  const list = logic.askList(convs, { now, tabs: { tabs: [] } }, 'de')
  assert.deepEqual(list.map(x => x.conv.id), ['q2', 'q4', 'q3', 'q1'])
  assert.deepEqual(list.map(x => x.open), [true, true, false, false])
  assert.equal(list[0].title, 'Job chat-bot failed. · heute 07:35')
  assert.equal(list[1].title, 'Job chat-bot failed. · gestern 07:00')
  assert.equal(list[2].title, 'Something new?')
  assert.equal(list[3].title, 'Job chat-bot failed. · heute 07:34')
  assert.equal(list[0].mark.word, 'inTab')
  assert.equal(logic.askStamp(at(7, 34, 20), now, 'de'), '20.10. 07:34')
  assert.equal(logic.askStamp(at(7, 34), now, 'en'), 'today 07:34')
})

test('handoffStatus: a tab that waits on you before anything came back says so, and every word keeps the jump', () => {
  const tabs = [{ ref: 'surface:21', name: 'Look at it', item: 'i1', state: 'needs-you' }]
  const handed = { to: 'tab', at_ms: 1, status: 'started', inbox_id: 'i1' }
  assert.deepEqual(logic.handoffStatus(handed, [], tabs), { word: 'asksYou', tone: 'warning', action: 'jump', ref: 'surface:21', tab: 'Look at it' })
  const done = logic.handoffStatus({ ...handed, outcome: { text: 'Result: Done.', closed: true, at_ms: 5, asks: false } }, [], [{ ...tabs[0], state: 'working' }])
  assert.equal(done.word, 'result')
  assert.equal(done.action, 'jump')
})

test('the last question opened is kept in this browser, so a reload and the header find it again', () => {
  const app = read('app.js')
  assert.match(app, /quickConv: lastAsk\(\)/)
  assert.match(app.match(/function lastAsk\(\) \{[\s\S]*?\n\}/)[0], /load\('bridge-cockpit\.lastAsk'/)
  assert.match(app, /save\('bridge-cockpit\.lastAsk', id\)/)
})

test('ChatFoot never offers a one click control handoff', () => {
  const foot = readComponents().match(/function ChatFoot\([\s\S]*?\n\}/)[0]
  assert.doesNotMatch(foot, /to: 'control'/)
  assert.doesNotMatch(foot, /quickToControl|askControl/)
})

test('app.ask sends the situation for free questions only, not for the core', () => {
  const app = read('app.js')
  const ask = app.match(/async function ask\(kind[\s\S]*?\n\}/)[0]
  assert.match(ask, /kind === 'free' \? askContext\(/)
  const core = app.match(/askQuiet: [\s\S]*?\n {2}\}\),\n/)[0]
  assert.match(core, /place: 'core'/)
  assert.doesNotMatch(core, /context/)
  // the context: the page's own picture plus the working counts, never more than the server takes
  const ctx = logic.askContext({ model: null, tabs: { tabs: [{ ref: 'surface:5', state: 'working', name: 'Build', ws_ref: 'workspace:2' }] },
    sessions: { sessions: [{ status: 'busy', tab: { ref: 'surface:5', ws_ref: 'workspace:2' }, agents: { running_count: 2 }, workflows: [] }] },
    now: 0 }, 'en')
  assert.match(ctx, /Build/)
  assert.match(ctx, /1 session busy, 2 subagents, 0 workflows/)
  assert.equal(logic.askContext({ model: null, tabs: { tabs: [] }, sessions: { sessions: [] }, now: 0 }, 'en').includes('0 sessions busy'), true)
})

// The workspaces heading row (label, the order toggle, Organize with AI) needs about 374 px; the sidebar
// gives it 268 to 326, so without wrapping the last button was cut to two letters at every width.
test('the workspaces heading row wraps its buttons instead of cutting them off', () => {
  const css = read('style.css')
  const rule = css.match(/\.room-group-head \{([^}]*)\}/)
  assert.ok(rule, 'no .room-group-head rule')
  assert.match(rule[1], /flex-wrap: wrap/)
  assert.doesNotMatch(rule[1], /justify-content: space-between/)
})

// ---------------------------------------------------------------- every row the same

test('startMode: one start button per row, its word follows the row state', () => {
  const r = extra => ({ key: 'task:a', task: 'a', inbox_id: null, bucket: 'do', tab: null, ...extra })
  assert.equal(logic.startMode(r()), 'do')
  assert.equal(logic.startMode(r({ tab: { ref: 'surface:1', live: true } })), 'tab')
  assert.equal(logic.startMode(r({ tab: { ref: 'surface:1', live: false } })), 'restart')
  assert.equal(logic.startMode(r({ inbox_id: 'x', inbox_state: 'approved' })), 'approved')
  assert.equal(logic.startMode(r({ bucket: 'waiting' })), 'note')
  assert.equal(logic.startMode(r({ inbox_id: 'x', gate: 'only-you' })), 'note')
  assert.equal(logic.startMode({ key: 'ref:o/r#1', bucket: 'do' }), 'do')          // a foreign row is filed, then started
  assert.equal(logic.startMode(r({ task: 's', stream: true })), 'do')              // a stream starts like any task
})

test('one row bar everywhere: every view shows RowBar, none builds its own start and close pair', () => {
  for (const f of ['views/day.js', 'views/home.js', 'views/stage.js', 'views/overlays.js', 'views/pages.js', 'views/detail.js', 'views/list.js', 'views/focus.js']) {
    const src = read(f)
    assert.match(src, /<\$\{RowBar\}/, `${f} renders RowBar`)
    assert.doesNotMatch(src, /act\('start_agent'/, `${f}: one start verb, do_it`)
    assert.doesNotMatch(src, /<\$\{RowActions\}/, `${f}: no buttons beside the bar`)
  }
  assert.doesNotMatch(read('views/pages.js'), /<\$\{SettleMenu\} rows=\$\{\[actionRow/, 'the page row closes through its bar')
  // the triage strip closes through the same menu, not a second one with fewer ways
  assert.doesNotMatch(read('triage.js'), /function CloseAll/)
  assert.match(read('triage.js'), /<\$\{SettleMenu\} rows=\$\{closable\}/)
})

test('row panel: two doors, each with its own groups and its own meaning of the one sentence', () => {
  const day = read('views/day.js')
  const panel = day.slice(day.indexOf('function RowPanel'), day.indexOf('export function StartMenu'))
  const startPart = panel.slice(panel.indexOf('const startPart'), panel.indexOf('const settlePart'))
  const settlePart = panel.slice(panel.indexOf('const settlePart'), panel.indexOf('if (asking)'))
  assert.match(panel, /part === 'start' \? startPart\(\) : settlePart\(\)/)
  // Let AI do it ▾: the sentence is the order for the agent; it hands on and asks, it never closes or puts off
  assert.match(startPart, /c\.act\('do_it', \{ keys, \.\.\.\(x \? \{ note: x \} : \{\}\) \}\)/)
  assert.match(startPart, /c\.act\('advise', \{ keys, \.\.\.\(x \? \{ note: x \} : \{\}\) \}\)/)
  assert.match(startPart, /c\.act\('collect_context'/)
  assert.match(startPart, /target: 'workspace'/)
  assert.match(startPart, /<\$\{LaunchPick\}/)                                                      // the model, on every row
  assert.match(startPart, /inbox_reopen/)
  assert.match(startPart, /'follow_up'/)
  assert.match(startPart, /c\.ask\('row', \{ key: one\.key \}\)/)
  for (const g of ['close', 'later', 'keep']) assert.doesNotMatch(startPart, new RegExp(`t\\.grp\\.${g}`), `no ${g} behind the start door`)
  // Close ▾: the sentence is a comment; done or discard, not now, keep it; never a start
  const at = k => settlePart.indexOf(`t.grp.${k}`)
  assert.ok(at('close') > 0 && at('close') < at('later') && at('later') < at('keep'), 'group order')
  assert.doesNotMatch(settlePart, /c\.act\('(do_it|advise|collect_context)'/, 'no start behind the close door')
  assert.match(settlePart, /settle\('done'\)/)
  assert.match(panel, /c\.act\('settle', \{ keys, outcome, \.\.\.\(x \? \{ text: x \} : \{\}\)/)   // the reason, any row
  assert.match(settlePart, /c\.askRunsOn\(rows, x\)/)                                                  // what it waits on
  assert.match(settlePart, /item\(t\.settleNot, discard/)
  assert.match(panel, /c\.askDrop\(one\)/)                                                              // an inbox item without a reason asks why
  assert.match(panel, /stream: true/)
  // not now takes the sentence to the server with the day, which keeps it where the row lives (write_note)
  assert.match(settlePart, /c\.laterDays\(r, 1, x\)/)
  assert.match(settlePart, /c\.laterMonday\(r, x\)/)
  assert.match(settlePart, /c\.laterDays\(r, 7, x\)/)
  assert.match(settlePart, /onClick=\$\{untilDay\}/)
  assert.match(panel, /c\.act\('later', \{ key: r\.key, until: iso, \.\.\.\(x \? \{ text: x \} : \{\}\) \}\)/)
  assert.match(read('app.js'), /laterDays\(row, days, text = ''\) \{\s*return act\('later', \{ key: row\.key, until: isoDate\(today\(\) \+ days \* DAY\), \.\.\.\(text \? \{ text \} : \{\}\) \}\)/)
  // a note on any row and on several: the server puts it on the task, the inbox item, or into the log
  assert.match(settlePart, /rows\.forEach\(r => c\.act\('note', \{ key: r\.key, text: x \}\)\)/)
  assert.doesNotMatch(panel, /askClose/, 'no second close dialog: the sentence is the reason')
  assert.match(panel, /t\.streamEndAsk/)
  // the field says what the sentence becomes behind this door
  assert.match(panel, /part === 'start' \? t\.panelTextStart : t\.panelTextSettle/)
  // each door opens its part
  const start = day.slice(day.indexOf('export function StartMenu'), day.indexOf('export function StartMany'))
  const settle = day.slice(day.indexOf('export function SettleMenu'), day.indexOf('export function RowBar'))
  assert.match(start, /<\$\{RowPanel\} rows=\$\{\[row\]\}[^>]*part="start"/)
  assert.match(settle, /<\$\{RowPanel\} rows=\$\{ok\}[^>]*part="settle"/)
  const bar = day.slice(day.indexOf('export function RowBar'), day.indexOf('export function RowBar') + 700)
  assert.match(bar, /<\$\{StartMenu\}[\s\S]*<\$\{SettleMenu\}[\s\S]*<\$\{PinStar\}/)
  // a row that left the list takes its open detail along, whatever closed it
  const act = read('app.js')
  assert.match(act, /if \(sel && r\.settled\.includes\(sel\)\)/)
})

test('row panel: no second place for a note, a model or a start beside it', () => {
  const detail = read('views/detail.js')
  assert.doesNotMatch(detail, /<\$\{NoteBlock\}/, 'the note lives in the panel')
  assert.doesNotMatch(detail, /<\$\{LaunchPick\}/, 'the model lives in the panel')
  assert.doesNotMatch(detail, /t\.startTitle/, 'the start lives in the panel')
  assert.doesNotMatch(read('views/overlays.js'), /<\$\{LaunchPick\}/)
  for (const lang of [text.TABLES.en, text.TABLES.de]) {
    for (const k of ['panelTextStart', 'panelStartHint', 'panelTextSettle', 'panelSettleHint', 'startNeedsHint', 'sendHint', 'startMore', 'approvedBack', 'btnSaveNote',
      'laterTomorrow', 'laterMonday', 'laterWeek', 'streamEndAsk', 'streamEndYes', 'streamEndNo', 'settleReopen']) assert.ok(lang[k], k)
    for (const g of ['start', 'ask', 'close', 'later', 'keep']) assert.ok(lang.grp?.[g], `grp.${g}`)
  }
  assert.equal(text.TABLES.de.grp.start, 'Weitergeben')
  assert.equal(text.TABLES.de.grp.close, 'Abschließen')
})

test('row panel: stands fixed in the window, so no column, card or table clips it', () => {
  const day = read('views/day.js')
  const panel = day.slice(day.indexOf('function RowPanel'), day.indexOf('export function StartMenu'))
  assert.match(panel, /anchor\.current\?\.getBoundingClientRect\(\)/)
  assert.match(panel, /window\.innerWidth/)
  assert.match(panel, /window\.innerHeight/)
  assert.match(panel, /addEventListener\('scroll', place, true\)/)            // any scrolling column moves it along
  assert.doesNotMatch(panel, /is-left/)
  for (const door of ['export function StartMenu', 'export function SettleMenu']) {
    const body = day.slice(day.indexOf(door), day.indexOf(door) + 2400)
    assert.match(body, /anchor=\$\{box\}/, `${door} anchors the panel at itself`)
  }
  const css = read('style.css')
  assert.match(css, /\.row-panel \{[^}]*position: fixed/)
  // a transform on an ancestor would make fixed relative to it: no entrance animation keeps one, no card lifts while open
  assert.match(css, /\.row-in \{ animation: row-in 360ms ease-out backwards;/)
  assert.match(css, /\.hcard:has\(\.row-panel\) \{ transform: none; \}/)
  assert.ok(css.indexOf('.hcard:has(.row-panel) { transform: none; }') > css.indexOf('.hcard:hover { transform'), 'after the hover, or the hover wins')
  // a container on an ancestor (the start page, the day column) would move a fixed panel: its origin is measured out
  assert.match(panel, /origin\.current\?\.getBoundingClientRect\(\)/)
  assert.match(css, /\.fixed-origin \{ position: fixed; left: 0; top: 0;/)
  assert.match(panel, /left: left - o\.left/)
})

// ---------------------------------------------------------------- what a row is

test('rowKind: four kinds and a rest, read from the row alone', () => {
  assert.deepEqual(logic.rowKind({ key: 'task:a', task: 'a' }), { kind: 'task', task: 'a' })
  assert.deepEqual(logic.rowKind({ key: 'task:s', task: 's', stream: true }), { kind: 'stream', task: 's' })
  assert.deepEqual(logic.rowKind({ key: 'inbox:x', inbox_id: 'x', task: null }), { kind: 'inbox', task: null, taskKind: null })
  assert.deepEqual(logic.rowKind({ key: 'inbox:x', inbox_id: 'x', task: 'a' }), { kind: 'inbox', task: 'a', taskKind: 'task' })     // a report about a task
  assert.deepEqual(logic.rowKind({ key: 'ref:o/r#12', ref: 'o/r#12', sources: ['boards'] }), { kind: 'issue', ref: 'o/r#12', task: null, taskKind: null })
  assert.deepEqual(logic.rowKind({ key: 'ref:2026-10/app', ref: '2026-10/app', sources: ['Bewerbungen'] }), { kind: 'other', source: 'Bewerbungen' })
  assert.deepEqual(logic.rowKind({ key: 'item:x' }), { kind: 'other', source: null })
})

test('rowKind: the work kind the server sends wins, a report and an issue name the stream they are about', () => {
  // an inbox row about a stream: the server's work_kind, never the stream flag that only a task row carries
  assert.deepEqual(logic.rowKind({ key: 'inbox:x', inbox_id: 'x', task: 's', work_kind: 'stream', stream: false }),
    { kind: 'inbox', task: 's', taskKind: 'stream' })
  assert.deepEqual(logic.rowKind({ key: 'task:s', task: 's', work_kind: 'stream' }), { kind: 'stream', task: 's' })
  assert.deepEqual(logic.rowKind({ key: 'task:d', task: 'd', work_kind: 'done_task' }), { kind: 'done_task', task: 'd' })
  assert.deepEqual(logic.rowKind({ key: 'task:e', task: 'e', work_kind: 'done_stream' }), { kind: 'done_stream', task: 'e' })
  // an issue a stream syncs: an issue, about that stream (no longer called the task it belongs to)
  assert.deepEqual(logic.rowKind({ key: 'ref:o/r#3', ref: 'o/r#3', about_task: 's', about_kind: 'stream', work_kind: 'stream' }),
    { kind: 'issue', ref: 'o/r#3', task: 's', taskKind: 'stream' })
  assert.deepEqual(logic.rowKind({ key: 'ref:o/r#4', ref: 'o/r#4', task: 'a', work_kind: 'task' }),
    { kind: 'issue', ref: 'o/r#4', task: 'a', taskKind: 'task' })
})

test('originOf and workKindOf: what the server classified, the task list as the fallback', () => {
  const o = { category: 'bot', word_key: null, detail: 'radar', raw: 'host/radar', ref: null, via_cockpit: false }
  assert.equal(logic.originOf({ origin: o }), o)
  assert.equal(logic.originOf({ origin: null }), null)
  assert.equal(logic.originOf({}), null)
  assert.equal(logic.originOf({ origin: { category: 'made-up' } }), null)
  assert.deepEqual(logic.ORIGIN_CATEGORIES, ['github', 'tracker', 'calendar', 'bot', 'session', 'skill', 'work', 'person', 'bridge', 'other'])
  const s = { model: { sections: [], hidden: [], task_rows: [{ key: 'task:s', task: 's', work_kind: 'stream' }] } }
  assert.equal(logic.workKindOf({ work_kind: 'done_task' }, s), 'done_task')
  assert.equal(logic.workKindOf({ task: 's' }, s), 'stream')                     // through indexRows
  assert.equal(logic.workKindOf({ about_task: 's' }, s), 'stream')
  assert.equal(logic.workKindOf({ task: 'x', stream: true }, s), 'stream')       // an older server: the flag
  assert.equal(logic.workKindOf({ task: 'x' }, s), 'task')
  assert.equal(logic.workKindOf({ title: 'nothing' }, s), null)
  assert.equal(logic.workKindOf(null, null), null)
})

test('the kind stands first on every row, in the detail head and in the drawer head', () => {
  const day = read('views/day.js')
  const meta = day.slice(day.indexOf('export function RowMeta'), day.indexOf('export function RowMeta') + 500)
  assert.match(meta, /<\$\{KindTag\} row=\$\{row\}/, 'first thing in the meta line')
  assert.match(day, /export function KindTag\(/)
  const tag = day.slice(day.indexOf('export function KindTag('), day.indexOf('export function KindTag(') + 1400)
  assert.match(tag, /t\.kind\[k\.kind\]/)
  assert.match(tag, /t\.kindAbout/)                              // a report names the task it is about
  assert.match(tag, /c\.select\(`task:\$\{k\.task\}`\)/)
  assert.match(read('views/detail.js'), /<\$\{KindTag\} row=\$\{row\} s=\$\{s\} c=\$\{c\} link \/>/)
  // the drawer head draws the whole kind tag now (it named only the word before), the about part with it
  assert.match(read('views/overlays.js'), /<\$\{KindTag\} row=\$\{kindRow\} s=\$\{s\} \/>/)
  assert.match(read('views/stage.js'), /<\$\{KindTag\}/)
  // the origin stands right after the kind, and every renderer of a work row draws both
  assert.match(meta, /<\$\{KindTag\} row=\$\{row\} s=\$\{s\} \/>`, html`<\$\{OriginTag\} row=\$\{row\} \/>`\]/, 'kind, then origin')
  for (const f of ['views/day.js', 'views/pages.js', 'views/github.js', 'jev/page.js', 'views/dossier.js', 'views/focus.js',
    'views/detail.js', 'views/overlays.js', 'views/list.js', 'views/stage.js', 'views/home.js', 'views/check.js']) {
    assert.match(read(f), /<\$\{OriginTag\}/, `${f} draws the origin`)
    // a board row keeps its own task or stream chip (ghl-chip-task), the rest draw the kind tag
    if (f !== 'views/github.js') assert.match(read(f), /<\$\{KindTag\}/, `${f} draws the kind`)
  }
  assert.match(read('views/check.js'), /<\$\{KindTag\}/, 'the check table names task or stream')
  for (const lang of [text.TABLES.en, text.TABLES.de]) {
    for (const k of ['task', 'stream', 'inbox', 'issue', 'other']) assert.ok(lang.kind?.[k], `kind.${k}`)
    assert.ok(lang.kindAbout && lang.kindTitle?.stream && lang.streamHint, 'about, titles, the stream hint')
    assert.ok(lang.helpTopics.rows.some(([k]) => k === lang.kindHelp), 'the help names the kinds')
  }
  assert.equal(text.TABLES.de.kind.inbox, 'Meldung')
  assert.equal(text.TABLES.de.kind.stream, 'Stream')
  for (const lang of [text.TABLES.en, text.TABLES.de]) {
    for (const k of ['github', 'tracker', 'calendar', 'bot', 'session', 'skill', 'person', 'bridge', 'other']) {
      assert.ok(typeof lang.origin?.[k] === 'string' && lang.origin[k], `origin.${k}`)
    }
    for (const k of ['github', 'tracker', 'calendar', 'bot', 'session', 'skill', 'work', 'person', 'bridge', 'other']) {
      assert.ok(lang.originTitle?.[k], `originTitle.${k}`)
    }
    for (const k of ['task', 'stream', 'done_task', 'done_stream']) assert.ok(lang.origin.work?.[k], `origin.work.${k}`)
    assert.ok(lang.originHelp && lang.originSpoken && lang.originViaCockpit && lang.meta.from, 'help, spoken prefix, via cockpit, detail row')
    for (const k of ['done_task', 'done_stream']) assert.ok(lang.kind[k] && lang.kindTitle[k], `kind.${k}`)
    assert.ok(lang.helpTopics.rows.some(([k]) => k === lang.originHelp), 'the help names where a row comes from')
  }
  // task or stream reads the same everywhere: the board chip says Stream too
  assert.match(text.TABLES.de.gh.streamChip('x'), /^Stream /)
  assert.equal(text.TABLES.de.origin.other, 'Andere Quelle')
  const panel = day.slice(day.indexOf('function RowPanel'), day.indexOf('export function StartMenu'))
  assert.match(panel, /t\.streamHint/)
})

test('the start door opens the panel: a sentence can go with every start, a click never starts at once', () => {
  const day = read('views/day.js')
  const start = day.slice(day.indexOf('export function StartMenu'), day.indexOf('export function SettleMenu'))
  assert.doesNotMatch(start, /c\.rowAction\(row, 'do'\)/, 'no start on one click')
  assert.doesNotMatch(start, /c\.act\('do_it'/, 'the panel starts, the door only opens it')
  assert.match(start, /\$\{t\.action\.do\} ▾/)
  assert.match(start, /mode === 'tab'/)                      // To tab still goes there at once: it starts nothing
  const panel = day.slice(day.indexOf('function RowPanel'), day.indexOf('export function StartMenu'))
  // Cmd or Ctrl with Enter in the sentence starts from the start door
  assert.match(panel, /\(e\.metaKey \|\| e\.ctrlKey\) && e\.key === 'Enter'/)
})

test('issues from boards stand grouped by repo, the other sections as they are', () => {
  assert.deepEqual(logic.repoGroups([
    { key: 'ref:a/x#1', ref: 'a/x#1' }, { key: 'ref:b/y#2', ref: 'b/y#2' }, { key: 'ref:a/x#3', ref: 'a/x#3' },
    { key: 'ref:2026-10/app', ref: '2026-10/app' },
  ]).map(g => [g.repo, g.rows.map(r => r.key)]), [
    ['a/x', ['ref:a/x#1', 'ref:a/x#3']], ['b/y', ['ref:b/y#2']], [null, ['ref:2026-10/app']]])
  const day = read('views/day.js')
  const sec = day.slice(day.indexOf('function Section('), day.indexOf('function TabMini('))
  assert.match(sec, /section\.id === 'track'/)
  assert.match(sec, /repoGroups\(rows\)/)
  assert.match(sec, /class="row-group-head"/)
})

// ---------------------------------------------------------------- the panel on many rows, the check, the keys

test('a selection starts through the same panel: one door, a sentence for all, the model folded in', () => {
  const day = read('views/day.js')
  const bar = day.slice(day.indexOf('function SelectionBar'), day.indexOf('function HiddenList'))
  assert.doesNotMatch(bar, /c\.act\('do_it'/, 'no start on one click')
  assert.doesNotMatch(bar, /c\.act\('advise'/)
  assert.doesNotMatch(bar, /<\$\{LaunchPick\}/, 'the model lives in the panel')
  assert.match(bar, /<\$\{StartMany\} rows=/)
  assert.match(bar, /<\$\{SettleMenu\} rows=/)
  const many = day.slice(day.indexOf('export function StartMany'), day.indexOf('export function SettleMenu'))
  assert.match(many, /<\$\{RowPanel\} rows=\$\{ok\}[^>]*part="start"/)
  assert.match(many, /t\.startMany\(ok\.length\)/)
  const panel = day.slice(day.indexOf('function RowPanel'), day.indexOf('export function StartMenu'))
  // several rows: start, advise, each in its own workspace, all with the sentence, and one model for all
  assert.match(panel, /t\.startManyGo\(starts\.length\)/)
  assert.match(panel, /const go = \(\) => c\.act\('do_it', \{ keys: one \? keys : starts\.map\(r => r\.key\), \.\.\.\(x \? \{ note: x \} : \{\}\) \}\)/)
  assert.match(panel, /item\(t\.startManyGo\(starts\.length\), \(\) => done\(go\)/)
  assert.match(panel, /c\.act\('advise', \{ keys: starts\.map\(r => r\.key\), \.\.\.\(x \? \{ note: x \} : \{\}\) \}\)/)
  assert.match(panel, /items=\$\{starts\.map\(r => \(\{ key: r\.key, title: r\.title \}\)\)\}/)
  for (const lang of [text.TABLES.en, text.TABLES.de]) assert.ok(lang.startMany && lang.startManyGo, 'labels')
  assert.equal(text.TABLES.de.startMany(3), 'AI machen lassen (3)')
})

test('the check uses the panel: no own close dialog, no start button that only advises', () => {
  const check = read('views/check.js')
  assert.doesNotMatch(check, /askClose/, 'closing goes through the panel')
  assert.doesNotMatch(check, /t\.bulkStart/, 'the old button said do and only advised')
  assert.doesNotMatch(check, /<\$\{LaunchPick\}/)
  assert.match(check, /<\$\{StartMany\} rows=\$\{pickedRows\}/)
  assert.match(check, /<\$\{SettleMenu\} rows=\$\{pickedRows\}/)
  assert.doesNotMatch(check, /<\$\{SettleMenu\} rows=\$\{\[row\]\}/, 'a task detail has one close door, in its actions (bridge_cockpit_settle.test.mjs)')
  assert.doesNotMatch(read('app.js'), /askClose/)
  assert.doesNotMatch(read('views/overlays.js'), /function CloseDialog/)
  const day = read('views/day.js')
  const panel = day.slice(day.indexOf('function RowPanel'), day.indexOf('export function StartMenu'))
  assert.match(panel, /useState\(seed \?\? ''\)/)
  assert.match(panel, /t\.taskDoneLiveTab/, 'the panel still warns of a live tab')
})

test('keyboard shortcuts are off unless switched on in the settings, this browser only', () => {
  const app = read('app.js')
  assert.match(app, /shortcuts: load\('bridge-cockpit\.shortcuts', 'off'\) === 'on'/)
  assert.match(app, /setShortcuts\(on\) \{\s*save\('bridge-cockpit\.shortcuts', on \? 'on' : 'off'\)/)
  // Escape still closes what is open; every other key waits for the switch
  const onKey = app.slice(app.indexOf('function onKey(e)'), app.indexOf('// ---------------------------------------------------------------- boot'))
  const esc = onKey.indexOf("e.key === 'Escape'")
  const gate = onKey.indexOf('if (!s.ui.shortcuts) return')
  assert.ok(esc > 0 && gate > esc, 'the gate stands after Escape')
  assert.ok(gate < onKey.indexOf("key === '?'") && gate < onKey.indexOf('e.altKey && !e.metaKey'), 'and before every shortcut')
  const settings = read('views/settings.js')
  assert.match(settings, /function KeysCard/)
  assert.match(settings, /c\.setShortcuts\(v === 'on'\)/)
  assert.match(settings.slice(settings.indexOf('function LookArea')), /<\$\{KeysCard\}/)
  assert.match(read('views/header.js'), /s\.ui\.shortcuts \? html`<\$\{CommandBox\}/, 'the code box only with shortcuts on')
  // the keys stand in the look-up card on the same page (the help left the header): off, it says the card above switches them on
  assert.match(settings.slice(settings.indexOf('function LookupCard')), /t\.keysOff/)
  assert.match(settings.slice(settings.indexOf('function LookArea')), /<\$\{LookupCard\}/)
  for (const lang of [text.TABLES.en, text.TABLES.de]) assert.ok(lang.keysOff && lang.settings.keysTitle && lang.settings.keysIntro, 'labels')
})

// ---------------------------------------------------------------- the decision guide (guide.py, views/guide.js)

const guideEntry = (over = {}) => ({ ref: 'surface:12', key: ASK_HASH, state: 'waiting', running: false, error: null, auto: true,
  where: 'Three sources found, nothing written yet.', waits_for: 'Whether to summarise them.', source: 'transcript',
  at_ms: 1000, cost_usd: 0.002, pick: 1, options: [
    { label: 'Summarise', send: 'Yes, summarise them in team.md.', n: null, why: 'the sources are read', risky: false },
    { label: 'List first', send: 'List the three sources first.', n: null, why: 'check them', risky: false },
    { label: 'Publish', send: 'Summarise and push it.', n: null, why: '', risky: true },
  ], ...over })
const guideTab = (over = {}) => askTab({ ref: 'surface:12', name: 'research', state: 'waiting', since_ms: 500,
  ask: { text: 'Should I summarise them?', hash: ASK_HASH, yes_no: true, draft: false, options: [] }, ...over })
const guideState = (entries = {}, over = {}) => ({ ...allCaps, guide: { enabled: true, auto: true, per_hour: 30, available: true,
  overridden: [], rev: 1, entries, ...over } })

test('guideKey names the question a tab asks, else its state and since when', () => {
  assert.equal(logic.guideKey(guideTab()), ASK_HASH)
  assert.equal(logic.guideKey(guideTab({ ask: null })), 'waiting:500')
})

test('guideOf tells off, none, running, error, stale and fresh apart', () => {
  const tab = guideTab()
  assert.equal(logic.guideOf({ ...allCaps }, tab).status, 'off')
  assert.equal(logic.guideOf(guideState({}, { enabled: false }), tab).status, 'off')
  assert.equal(logic.guideOf(guideState(), { ...tab, is_control: true }).status, 'off')
  assert.equal(logic.guideOf(guideState(), { ...tab, state: 'working' }).status, 'off')
  assert.equal(logic.guideOf(guideState(), tab).status, 'none')
  assert.equal(logic.guideOf(guideState({ 'surface:12': guideEntry({ running: true }) }), tab).status, 'running')
  assert.equal(logic.guideOf(guideState({ 'surface:12': guideEntry({ error: 'rate limited' }) }), tab).status, 'error')
  assert.equal(logic.guideOf(guideState({ 'surface:12': guideEntry({ key: 'ffffffffffffffff' }) }), tab).status, 'stale')
  assert.equal(logic.guideOf(guideState({ 'surface:12': guideEntry({ state: 'needs-you' }) }), tab).status, 'stale')
  const fresh = logic.guideOf(guideState({ 'surface:12': guideEntry() }), tab)
  assert.equal(fresh.status, 'fresh')
  assert.equal(fresh.entry.where, 'Three sources found, nothing written yet.')
})

test('guideChoices sends a waiting tab its words through the guarded tab_send', () => {
  const tab = guideTab()
  const choices = logic.guideChoices(tab, guideEntry(), guideState())
  assert.deepEqual(choices.map(c => c.verb), ['tab_send', 'tab_send', 'tab_send'])
  assert.deepEqual(choices[0].args, { tab_ref: 'surface:12', text: 'Yes, summarise them in team.md.', expect: 'waiting', seen: ASK_HASH, name: 'research' })
  assert.deepEqual(choices.map(c => c.picked), [false, true, false])
  assert.deepEqual(choices.map(c => c.risky), [false, false, true])
  assert.equal(new Set(choices.map(c => c.id)).size, 3)
  // without the driver's send there is nothing to press
  assert.deepEqual(logic.guideChoices(tab, guideEntry(), { ...guideState(), driver: { caps: ['tabs', 'key'] } }), [])
})

test('guideChoices presses a dialog option by its number, only with the question it was read for', () => {
  const tab = askTab()
  const entry = guideEntry({ ref: 'surface:7', state: 'needs-you', pick: 0, options: [
    { label: 'Yes', send: null, n: 1, why: 'a plain edit', risky: false }, { label: 'No, tell Claude what to do', send: null, n: 3, why: '', risky: false }] })
  const choices = logic.guideChoices(tab, entry, guideState())
  assert.deepEqual(choices.map(c => [c.verb, c.args.n, c.args.seen]), [['tab_option', 1, ASK_HASH], ['tab_option', 3, ASK_HASH]])
  assert.deepEqual(logic.guideChoices({ ...tab, ask: { ...tab.ask, hash: undefined } }, entry, guideState()), [])
  assert.deepEqual(logic.guideChoices(tab, entry, { ...guideState(), driver: { caps: ['tabs', 'send'] } }), [])
})

// ---------------------------------------------------------------- the first-run tour (views/tour.js)

test('tourOffered: a first visit offers the tour, an ended one or a switched off one does not', () => {
  assert.equal(logic.tourOffered({ enabled: true, done: null }), true)
  assert.equal(logic.tourOffered({ enabled: true, done: { how: 'skipped', v: 1, at: '2026-10-20' } }), false)
  assert.equal(logic.tourOffered({ enabled: false, done: null }), false)
  assert.equal(logic.tourOffered(null), false)       // an older server: no tour by itself
  assert.equal(logic.tourOffered(undefined), false)
})

test('tourOffered: a tour that ended for an older version is offered again', () => {
  const done = how => ({ enabled: true, done: { how, v: 1, at: '2026-10-20' } })
  assert.equal(logic.tourOffered(done('finished'), 1), false)
  assert.equal(logic.tourOffered(done('finished'), 2), true)
  assert.equal(logic.tourOffered(done('skipped'), 2), true)
})

test('setupPageOf: the page that holds the setup checks and how many of its rows are findings', () => {
  const page = (id, sections) => ({ id, sections })
  const checks = items => ({ id: 'setup-checks', items })
  assert.equal(logic.setupPageOf(null), null)
  assert.equal(logic.setupPageOf({ pages: [page('work', [{ id: 'inbox', items: [] }])] }), null)
  assert.deepEqual(logic.setupPageOf({ pages: [page('setup', [checks([])])] }), { page: 'setup', findings: 0 })
  const found = logic.setupPageOf({ pages: [page('ops', [checks([{ tone: 'warn' }, { tone: 'bad' }, { tone: 'dim' }, { tone: null }])])] })
  assert.deepEqual(found, { page: 'ops', findings: 2 })       // a profile may place the section on a page of its own
  assert.equal(logic.setupWanted({ pages: [page('setup', [checks([])])] }), false)
  assert.equal(logic.setupWanted({ pages: [page('setup', [checks([{ tone: 'warn' }])])] }), true)
})

test('settingsBadgeOf: a finding of the setup checks in Settings shows on its tab, nothing else does', () => {
  const sp = (badge, group = 'settings') => ({ pages: [{ id: 'setup', group, badge, sections: [] }] })
  assert.equal(logic.settingsBadgeOf(null), null)
  assert.equal(logic.settingsBadgeOf(sp({ kind: 'ok' })), null)
  assert.equal(logic.settingsBadgeOf(sp({ kind: 'none' })), null)
  assert.deepEqual(logic.settingsBadgeOf(sp({ kind: 'count', n: 2, warn: true })), { kind: 'count', n: 2, warn: true })
  assert.deepEqual(logic.settingsBadgeOf(sp({ kind: 'bad', n: 1 })), { kind: 'bad', n: 1 })
  // placed on a page of the profile's own, the checks count on that page's tab, not twice
  assert.equal(logic.settingsBadgeOf(sp({ kind: 'bad', n: 1 }, 'main')), null)
})

test('settingsPageOf: a page of the settings group opens Settings at its area, any other page is its own', () => {
  const model = { pages: [{ id: 'setup', group: 'settings', sections: [] }, { id: 'ops', group: 'main', sections: [] }] }
  assert.equal(logic.settingsAreaOf(model, 'setup'), 'setup')
  assert.equal(logic.settingsAreaOf(model, 'ops'), null)
  assert.equal(logic.settingsAreaOf(model, '@start'), null)
  // the start page offers no tile of it: it is no page of its own
  assert.ok(!logic.homeCatalog(model).some(x => x.id === 'p:setup'))
  assert.ok(logic.homeCatalog(model).some(x => x.id === 'p:ops'))
})

test('hintsFor: Settings at its Setup area explains the three lists', () => {
  const ids = logic.hintsFor({ ui: { page: '@settings', settingsSection: 'setup' }, layout: 'wide' }).filter(h => h.group === 'page').map(h => h.id)
  for (const id of ['setupChecks', 'setupAvailable', 'setupOn']) assert.ok(ids.includes(id), id)
  const look = logic.hintsFor({ ui: { page: '@settings', settingsSection: 'look' }, layout: 'wide' }).map(h => h.id)
  assert.ok(!look.includes('setupChecks'))
  for (const lang of ['en', 'de']) assert.ok(text.TABLES[lang].tour.setupFirst && text.TABLES[lang].tour.setupHint, lang)
})

test('tourIndex: the step is kept by id, so a narrow layout without the tab step does not move it', () => {
  const wide = { layout: 'wide', ui: { tour: { id: 'ask' } } }
  const narrow = { ...wide, layout: 'narrow' }
  assert.equal(logic.tourSteps(wide)[logic.tourIndex(wide)].id, 'ask')
  assert.equal(logic.tourSteps(narrow)[logic.tourIndex(narrow)].id, 'ask')
  assert.equal(logic.tourIndex({ layout: 'narrow', ui: { tour: { id: 'tabs' } } }), 0)   // gone in this layout: the start
})

test('tourSteps: a welcome first and an end last, the tab column only where the layout shows one', () => {
  const wide = logic.tourSteps({ layout: 'wide' })
  assert.equal(wide[0].id, 'welcome')
  assert.equal(wide.at(-1).id, 'done')
  assert.ok(wide.some(x => x.id === 'tabs'))
  assert.equal(new Set(wide.map(x => x.id)).size, wide.length)
  assert.ok(wide.every(x => !x.target || typeof x.target === 'string'))
  const narrow = logic.tourSteps({ layout: 'narrow' })
  assert.ok(!narrow.some(x => x.id === 'tabs'))
  // Explain is the first item of Help (decision 6, menue.md): the tour shows Help, which stands at every width
  assert.equal(wide.find(x => x.id === 'help')?.target, '.hdr-help')
  assert.ok(!wide.some(x => x.id === 'explain' || x.target === '.hdr-explain'))
  for (const lang of ['en', 'de']) assert.ok(text.TABLES[lang].tour.steps.help && !text.TABLES[lang].tour.steps.explain, lang)
  // a step that shows a page names one the page knows
  assert.ok(wide.filter(x => x.page).every(x => ['@start', 'briefing', '@files', '@sessions', '@chat', '@settings'].includes(x.page)))
  // the files tab has its step where it stands in the bar (round 6c), none where cockpit.work_views leaves it out
  assert.equal(wide[wide.findIndex(x => x.id === 'work') + 1]?.id, 'files')
  assert.ok(!logic.tourSteps({ layout: 'wide', work: { views: ['flow'], flow: { enabled: true } } }).some(x => x.id === 'files'))
})

test('tourPlace: below the area when it fits, above when not, inside a large one, never off the screen', () => {
  const view = { width: 1200, height: 800 }
  const box = { width: 320, height: 180 }
  const below = logic.tourPlace({ top: 60, left: 100, width: 400, height: 40 }, box, view)
  assert.equal(below.side, 'below')
  assert.equal(below.top, 60 + 40 + 12)
  const above = logic.tourPlace({ top: 700, left: 100, width: 200, height: 60 }, box, view)
  assert.equal(above.side, 'above')
  assert.equal(above.top, 700 - 12 - 180)
  const inside = logic.tourPlace({ top: 100, left: 0, width: 1200, height: 700 }, box, view)
  assert.equal(inside.side, 'inside')
  const beside = logic.tourPlace({ top: 100, left: 980, width: 410, height: 790 }, box, view)
  assert.deepEqual(beside, { side: 'left', top: 100, left: 980 - 12 - 320 })
  const right = logic.tourPlace({ top: 10, left: 1150, width: 40, height: 30 }, box, view)
  assert.ok(right.left + box.width <= view.width - 16 && right.left >= 16)
  const center = logic.tourPlace(null, box, view)
  assert.deepEqual(center, { side: 'center', top: (800 - 180) / 2, left: (1200 - 320) / 2 })
})

// ---------------------------------------------------------------- the explain overlay (views/hints.js)

const HINT_PAGES = ['@start', 'briefing', '@files', '@flow', '@chat', '@sessions', '@workers', '@agents', '@check', '@jev', '@settings', 'some-profile-page']
const WORK_AREA = { ui: { page: 'briefing', workView: 'area' }, layout: 'wide', model: { pages: [{ id: 'w', group: 'work', sections: [] }] } }

test('hintsFor: the page\'s own areas first, then the header, each once, each with its words in both languages', () => {
  for (const page of HINT_PAGES) {
    const list = logic.hintsFor({ ui: { page }, layout: 'wide' })
    assert.equal(new Set(list.map(h => h.id)).size, list.length, page)
    assert.ok(list.every(h => typeof h.target === 'string' && h.target), page)
    for (const lang of ['en', 'de']) for (const h of list) assert.ok(text.TABLES[lang].hints.items[h.id]?.title, `${lang} ${h.id}`)
    // the page's own parts stand before the header's, and every page has some of its own
    const groups = list.map(h => h.group)
    assert.ok(groups.indexOf('head') > 0 && groups.lastIndexOf('page') < groups.indexOf('head'), page)
    assert.ok(list.filter(h => h.group === 'page').length >= 3, `${page} explains itself`)
    assert.equal(list.at(-1).id, 'help', page)    // the header's Help comes last everywhere, Explain is its first item
    assert.ok(list.some(h => h.id === 'notes' && h.target === '.hdr-notes'), `${page}: the bell`)
    for (const gone of ['reload', 'explain']) assert.ok(!list.some(h => h.id === gone), `${page}: ${gone} left the header`)
  }
  const start = logic.hintsFor({ ui: { page: '@start' }, layout: 'wide' }).map(h => h.id)
  assert.equal(start[0], 'prompt')
  const day = logic.hintsFor({ ui: { page: 'briefing' }, layout: 'wide' }).map(h => h.id)
  for (const id of ['secHead', 'rowMain', 'rowActs', 'detail', 'tabcol']) assert.ok(day.includes(id), id)
  // the work tab showing a page instead of the day's columns explains that page's parts, not the day list
  const view = logic.hintsFor(WORK_AREA).map(h => h.id)
  assert.ok(!view.includes('rowMain') && view.includes('workSwitch') && view.includes('table'))
  // a page of the profile gets the parts every such page is built from
  const prof = logic.hintsFor({ ui: { page: 'some-profile-page' }, layout: 'wide' }).map(h => h.id)
  for (const id of ['pageBadge', 'table', 'ghFigures', 'costBars', 'calDays']) assert.ok(prof.includes(id), id)
})

test('hints: the work switch explains the views it offers, no other (round 6 B)', () => {
  const s = { ui: { page: 'briefing', workView: 'flow' }, layout: 'wide', work: { flow: { enabled: true }, views: ['files', 'due', 'flow'] },
    model: { pages: [{ id: 'w', group: 'work', sections: [] }] } }
  const sw = logic.hintsFor(s).find(h => h.id === 'workSwitch')
  assert.deepEqual(sw.vars, [['due', 'flow']])
  const de = logic.hintText(text.TABLES.de.hints.items.workSwitch, sw.vars).body
  assert.equal(de, 'Dran: nach Datum. Abarbeiten: alles Offene genau einmal, Punkt für Punkt.')
  // the files are a tab of their own (round 6c): the switch's words never name them
  for (const gone of ['Akten', 'Nach Quelle', 'Nach Jev']) assert.ok(!de.includes(gone), gone)
  const en = logic.hintText(text.TABLES.en.hints.items.workSwitch, sw.vars).body
  assert.ok(en.startsWith('Due: ') && en.includes('Work through: ') && !/Files|By source|By Jev/.test(en), en)
  // every view on offer names itself, in the order of the switch
  const all = logic.hintsFor({ ...WORK_AREA, work: { flow: { enabled: true } } }).find(h => h.id === 'workSwitch')
  assert.deepEqual(all.vars, [['due', 'area', 'flow']])
  assert.match(logic.hintText(text.TABLES.de.hints.items.workSwitch, all.vars).body, /^Dran: .*Nach Quelle: .*Abarbeiten: /)
  assert.ok(!logic.hintText(text.TABLES.de.hints.items.workSwitch).body.includes('Akten'), 'nor without a list')
  // a hint whose words do not depend on the page stays as it is
  assert.equal(logic.hintText(text.TABLES.en.hints.items.ask), text.TABLES.en.hints.items.ask)
  // the overlay measures and draws the words of the page it explains
  assert.match(read('views/hints.js'), /hintText\(words\[h\.id\], h\.vars\)/)
})

test('hints: the bar of Explain speaks of the mouse, it names no key (mouse first)', () => {
  for (const lang of ['en', 'de']) {
    const h = text.TABLES[lang].hints
    for (const w of [h.bar, h.barOne]) assert.ok(!/Esc|Arrow|Pfeil|key|Taste/i.test(w), `${lang}: ${w}`)
  }
})

test('hints: every explanation in the texts belongs to an area some page points at, in both languages alike', () => {
  const used = new Set([...HINT_PAGES.map(page => ({ ui: { page }, layout: 'wide' })), WORK_AREA,
    { ui: { page: '@settings', settingsSection: 'setup' }, layout: 'wide' }]
    .flatMap(s => logic.hintsFor(s).map(h => h.id)))
  for (const lang of ['en', 'de']) {
    const items = text.TABLES[lang].hints.items
    assert.deepEqual(Object.keys(items).filter(id => !used.has(id)), [], `${lang}: words no page uses`)
    for (const [id, w] of Object.entries(items)) {
      // words that name what the page offers (the work switch): the fewest and the most it can name
      const bodies = typeof w.body === 'function' ? [w.body(['due', 'flow']), w.body(['due', 'area', 'jev', 'flow'])] : [w.body]
      for (const b of bodies) assert.ok(b.length >= 30 && b.length <= (bodies.length > 1 ? 200 : 160), `${lang} ${id}: ${b.length} characters`)
    }
  }
  assert.deepEqual(Object.keys(text.TABLES.en.hints.items).sort(), Object.keys(text.TABLES.de.hints.items).sort())
})

test('hintRounds: the page first, the header after it, every area in one round, an area scrolled away counted', () => {
  const view = { width: 1000, height: 700 }
  const note = { width: 260, height: 120 }
  const items = [
    ...Array.from({ length: 8 }, (_, k) => ({ id: `p${k}`, group: 'page', note,
      rect: { top: 140 + Math.floor(k / 4) * 260, left: 20 + (k % 4) * 240, width: 120, height: 30 } })),
    { id: 'gone', group: 'page', note, rect: { top: 1600, left: 20, width: 200, height: 40 } },
    { id: 'above', group: 'page', note, rect: { top: -400, left: 20, width: 200, height: 40 } },
    { id: 'none', group: 'page', note, rect: null },
    { id: 'h0', group: 'head', note, rect: { top: 10, left: 600, width: 90, height: 30 } },
    { id: 'h1', group: 'head', note, rect: { top: 10, left: 700, width: 90, height: 30 } },
  ]
  const { rounds, away } = logic.hintRounds(items, view)
  assert.deepEqual(away, ['gone'])            // further down counts, scrolled past above does not
  const groups = rounds.map(r => r.group)
  assert.ok(groups.includes('page') && groups.includes('head'))
  assert.ok(groups.lastIndexOf('page') < groups.indexOf('head'), 'the page before the header')
  const ids = rounds.flatMap(r => r.placed.map(p => p.id))
  assert.deepEqual([...ids].sort(), ['h0', 'h1', 'p0', 'p1', 'p2', 'p3', 'p4', 'p5', 'p6', 'p7'])
  assert.ok(rounds.length > 2, 'eight notes of this size need more than one round')
  const meet = (a, b) => a.left < b.left + b.width && b.left < a.left + a.width && a.top < b.top + b.height && b.top < a.top + a.height
  for (const r of rounds) {
    assert.deepEqual(r.placed.map(p => p.n), r.placed.map((_, k) => k + 1))
    for (const a of r.placed) for (const b of r.placed) if (a !== b) assert.ok(!meet(a.note, b.note), `${a.id} over ${b.id}`)
  }
  assert.deepEqual(logic.hintRounds([], view), { rounds: [], away: [] })
})

test('hintLayout: every note beside its area, no two notes over each other, an arrow from note to ring', () => {
  const view = { width: 1400, height: 900 }
  const note = { width: 220, height: 80 }
  const items = [
    { id: 'a', rect: { top: 60, left: 20, width: 1360, height: 40 }, note },     // the tab bar
    { id: 'b', rect: { top: 12, left: 700, width: 90, height: 32 }, note },      // a header button
    { id: 'c', rect: { top: 12, left: 800, width: 90, height: 32 }, note },      // the one beside it
    { id: 'd', rect: { top: 120, left: 20, width: 600, height: 760 }, note },    // a whole column
  ]
  const { placed, dropped } = logic.hintLayout(items, view)
  assert.deepEqual(placed.map(p => p.id), ['a', 'b', 'c', 'd'])
  assert.deepEqual(dropped, [])
  const box = n => ({ x1: n.left, y1: n.top, x2: n.left + n.width, y2: n.top + n.height })
  const meet = (p, q) => p.x1 < q.x2 && q.x1 < p.x2 && p.y1 < q.y2 && q.y1 < p.y2
  for (let i = 0; i < placed.length; i++) {
    const n = box(placed[i].note)
    assert.ok(n.x1 >= 12 && n.y1 >= 12 && n.x2 <= view.width - 12 && n.y2 <= view.height - 12, placed[i].id)
    for (let j = i + 1; j < placed.length; j++) assert.ok(!meet(n, box(placed[j].note)), `${placed[i].id} over ${placed[j].id}`)
  }
  assert.deepEqual(placed.map(p => p.n), [1, 2, 3, 4])
  // a whole column takes its note inside, near its top, and needs no arrow
  const col = placed.find(p => p.id === 'd')
  assert.ok(col.note.top < 120 + 760 / 2 && col.note.left >= 20 && col.note.left + col.note.width <= 620)
  assert.equal(col.arrow, null)
  // a small area is circled, a long or large one framed
  assert.equal(placed.find(p => p.id === 'b').shape, 'ellipse')
  assert.equal(placed.find(p => p.id === 'a').shape, 'frame')
  // the arrow starts on the note's edge and ends on the ring's
  for (const p of placed.filter(x => x.arrow)) {
    const n = p.note
    const onNote = p.arrow.x1 >= n.left - 0.5 && p.arrow.x1 <= n.left + n.width + 0.5 && p.arrow.y1 >= n.top - 0.5 && p.arrow.y1 <= n.top + n.height + 0.5
    assert.ok(onNote, p.id)
    const r = p.ring
    assert.ok(p.arrow.x2 >= r.left - 0.5 && p.arrow.x2 <= r.left + r.width + 0.5 && p.arrow.y2 >= r.top - 0.5 && p.arrow.y2 <= r.top + r.height + 0.5, p.id)
  }
})

test('hintLayout: an area off the screen or without room for its note is left out, never drawn over another', () => {
  const view = { width: 400, height: 300 }
  const note = { width: 220, height: 120 }
  const { placed, dropped } = logic.hintLayout([
    { id: 'gone', rect: { top: 900, left: 10, width: 100, height: 40 }, note },
    { id: 'one', rect: { top: 20, left: 20, width: 80, height: 30 }, note },
    { id: 'two', rect: { top: 20, left: 110, width: 80, height: 30 }, note },
    { id: 'three', rect: { top: 20, left: 200, width: 80, height: 30 }, note },
  ], view)
  assert.ok(dropped.includes('gone'))
  assert.ok(placed.length >= 1 && placed.length < 3)
  assert.equal(placed.length + dropped.length, 4)
  assert.deepEqual(logic.hintLayout([], view), { placed: [], dropped: [] })
})

test('a2aTrouble: a raw card or send error becomes one plain reason the profile can explain', () => {
  const k = e => logic.a2aTrouble(e)
  assert.equal(k(null), null)
  assert.equal(k('unreachable: [Errno 8] nodename nor servname provided, or not known'), 'name')
  assert.equal(k('<urlopen error [Errno -2] Name or service not known>'), 'name')
  assert.equal(k('unreachable: [Errno 61] Connection refused'), 'down')
  assert.equal(k('timeout'), 'down')
  assert.equal(k('peer refused the call (403): token missing, wrong, or bound to another identity'), 'token')
  assert.equal(k('HTTP 401'), 'token')
  assert.equal(k('card at https://x.example/c.json answered 404'), 'nocard')
  assert.equal(k('HTTP 404'), 'nocard')
  assert.equal(k('HTTP 502'), 'server')
  assert.equal(k('peer answered HTTP 500'), 'server')
  assert.equal(k('Expecting value: line 1 column 1 (char 0)'), 'garbled')
  assert.equal(k('peer needs a token and skills/secrets is not installed to resolve it'), 'secret')
  assert.equal(k('something odd'), 'other')
})

test('a2aHost: the host of a card address, nothing for one that is not a URL', () => {
  assert.equal(logic.a2aHost('https://box.tail0000.ts.net:8445/.well-known/agent-card.json'), 'box.tail0000.ts.net')
  assert.equal(logic.a2aHost(null), null)
  assert.equal(logic.a2aHost('not a url'), null)
})

test('nextInQueue: the entry after the open one that still exists, also when the open one is gone', () => {
  const q = [{ key: 'a', title: 'A' }, { key: 'b', title: 'B' }, { key: 'c', title: 'C' }, { key: 'd', title: 'D' }]
  const all = () => true
  assert.equal(logic.nextInQueue(q, 'a', all).key, 'b')
  assert.equal(logic.nextInQueue(q, 'd', all), null)
  // b was settled and left the model: from a the next is c, and from b itself (now gone) too
  const alive = e => e.key !== 'b'
  assert.equal(logic.nextInQueue(q, 'a', alive).key, 'c')
  assert.equal(logic.nextInQueue(q, 'b', alive).key, 'c')
  // a key not in the queue, or no queue, has no next
  assert.equal(logic.nextInQueue(q, 'x', all), null)
  assert.equal(logic.nextInQueue(null, 'a', all), null)
})

test('queueView: position, previous and the next few of the open entry, settled ones left out', () => {
  const q = ['a', 'b', 'c', 'd', 'e'].map(k => ({ key: k, title: k.toUpperCase() }))
  const v = logic.queueView(q, 'b', () => true)
  assert.equal(v.pos, 2)
  assert.equal(v.total, 5)
  assert.equal(v.prev.key, 'a')
  assert.deepEqual(v.next.map(e => e.key), ['c', 'd', 'e'])   // the next one and two after it
  // c was settled: it neither counts nor shows; the open entry counts even when it is gone itself
  const w = logic.queueView(q, 'b', e => e.key !== 'c' && e.key !== 'b')
  assert.equal(w.total, 4)
  assert.deepEqual(w.next.map(e => e.key), ['d', 'e'])
  assert.equal(logic.queueView(q, 'e', () => true).next.length, 0)
  assert.equal(logic.queueView(q, 'a', () => true).prev, null)
  assert.equal(logic.queueView(q, 'x', () => true), null)
  assert.equal(logic.queueView(null, 'a', () => true), null)
})

test('queueLiveKeys: the briefing rows and every inbox item or task the pages hold now', () => {
  const model = { sections: [{ rows: [{ key: 'r1', title: 'R1' }] }],
    pages: [{ id: 'w', sections: [{ id: 'inbox', items: [{ inbox: 'i1', title: 'I' }, { task: 't1', title: 'T' }, { title: 'plain' }] }] }] }
  const keys = logic.queueLiveKeys(model, { 'w/inbox': { items: [{ inbox: 'i2', title: 'more' }] } })
  for (const k of ['r1', 'inbox:i1', 'task:t1', 'inbox:i2']) assert.ok(keys.has(k), k)
  assert.equal(keys.has('inbox:gone'), false)
})

test('n and p walk the list of an open detail, also inside the item drawer; other single keys stay blocked there', () => {
  const ui = { confirm: null, drawer: 'item', queue: [{ key: 'a' }] }
  assert.equal(logic.modalKeyAllowed(ui, 'n', false), true)
  assert.equal(logic.modalKeyAllowed(ui, 'p', false), true)
  assert.equal(logic.modalKeyAllowed(ui, 'x', false), false)
  assert.equal(logic.modalKeyAllowed({ ...ui, queue: null }, 'n', false), false)
  assert.equal(logic.modalKeyAllowed({ ...ui, drawer: 'notes' }, 'n', false), false)
  assert.equal(logic.modalKeyAllowed({ ...ui, confirm: { kind: 'x' } }, 'n', false), false)
})

test('dayQueue: the Today list walks every row in section order, also the ones folded behind "more"', () => {
  const model = { sections: [
    { id: 'later', rows: [{ key: 'l1', title: 'L1' }] },
    { id: 'now', rows: [{ key: 'n1', title: 'N1' }, { key: 'n2', title: 'N2' }], compact: ['n1'] },
    { id: 'work', rows: [{ key: 'w1', title: 'W1' }] },
  ] }
  const q = logic.dayQueue(model)
  assert.deepEqual(q.map(e => e.key), ['n1', 'n2', 'w1', 'l1'])
  assert.deepEqual(q[0], { how: 'select', key: 'n1', title: 'N1' })
  assert.deepEqual(logic.dayQueue(null), [])
})

test('start page: three views to choose, the list shows each thing once', () => {
  // the view is read from the options; the control view (areas) is what nobody chose
  assert.equal(logic.homeView(['c:waiting']), 'areas')
  assert.equal(logic.homeView(['o:stage']), 'stage')
  assert.equal(logic.homeView(['o:classic']), 'tiles')
  assert.equal(logic.homeView(['o:list']), 'list')
  assert.equal(logic.homeView(['o:list', 'o:classic']), 'list')
  // a pick sets one view and keeps everything else in its place
  assert.deepEqual(logic.homeViewSet(['c:waiting', 'o:classic', 's:tasks'], 'list'), ['c:waiting', 's:tasks', 'o:list'])
  assert.deepEqual(logic.homeViewSet(['c:waiting', 'o:list'], 'tiles'), ['c:waiting', 'o:classic'])
  assert.deepEqual(logic.homeViewSet(['o:classic', 'o:list'], 'stage'), ['o:stage'])
  assert.deepEqual(logic.homeViewSet(['o:classic', 'o:stage'], 'areas'), [])
  assert.deepEqual(logic.homeViewSet(['o:list'], 'list'), ['o:list'])
  assert.equal(logic.homeView(['o:focusview']), 'focus')
  assert.equal(logic.homeView(['o:classic', 'o:focusview']), 'focus')
  assert.deepEqual(logic.homeViewSet(['o:list', 'c:next'], 'focus'), ['c:next', 'o:focusview'])
  assert.deepEqual(logic.homeViewSet(['o:focusview'], 'stage'), ['o:stage'])

  const tabs = [
    { ref: 'ctl', name: 'control', is_control: true, state: 'needs-you' },
    { ref: 'sh', name: 'zsh', state: 'shell' },
    { ref: 'ask', name: 'ask', state: 'needs-you', workspace: 'Ops' },
    { ref: 'run', name: 'run', state: 'working', workspace: 'Docs' },
    { ref: 'job', name: 'job', state: 'working', slug: 'guide', workspace: 'Demo' },
    { ref: 'idle', name: 'idle', state: 'waiting', workspace: 'Ops' },
    { ref: 'rep', name: 'rep', state: 'waiting', slug: 'report', workspace: 'Demo' },
  ]
  const model = { sections: [
    { id: 'now', rows: [{ key: 'n1', title: 'Review the report', task: 'report', area: 'Demo' }, { key: 'n2', title: 'Answer', area: 'Ops' }] },
    { id: 'work', rows: [{ key: 't1', title: 'Guide', task: 'guide', priority: 'P1', area: 'Demo' },
      { key: 't2', title: 'Index', task: 'index', area: 'Docs' }, { key: 'n1', title: 'Review the report', task: 'report', area: 'Demo' },
      { key: 't3', title: 'Pinned one', task: 'pin', area: 'Ops' }] },
  ] }
  const keys = xs => xs.map(x => x.key ?? x.ref)
  const p = logic.homeListParts(tabs, model, { pins: ['t3', 'gone'] })
  // the tab that asks leads; the control tab and bare shells never show
  assert.equal(p.lead.kind, 'tab')
  assert.equal(p.lead.tab.ref, 'ask')
  assert.deepEqual(keys(p.asking), [])
  assert.deepEqual(keys(p.waiting), ['n1', 'n2'])
  // a pinned row stands under Pinned, not again under Tasks; a row already waiting is not a task again
  assert.deepEqual(keys(p.pinned), ['t3'])
  assert.deepEqual(keys(p.tasks), ['t1', 't2'])
  // a tab that belongs to a shown row stands on that row, not again under Running or Resting
  assert.deepEqual(keys(p.running), ['run'])
  assert.deepEqual(keys(p.resting), ['idle'])
  assert.equal(p.tabOf('t1').ref, 'job')
  assert.equal(p.tabOf('n1').ref, 'rep')
  assert.equal(p.tabOf('t2'), null)
  // a project narrows every part
  const ops = logic.homeListParts(tabs, model, { project: 'Ops', pins: ['t3'] })
  assert.equal(ops.lead.tab.ref, 'ask')
  assert.deepEqual(keys(ops.waiting), ['n2'])
  assert.deepEqual(keys(ops.running), [])
  assert.deepEqual(keys(ops.resting), ['idle'])
  assert.deepEqual(keys(ops.tasks), [])
  // with no tab asking, the first waiting row leads and is not listed twice
  const calm = logic.homeListParts(tabs.filter(x => x.ref !== 'ask'), model, {})
  assert.equal(calm.lead.kind, 'row')
  assert.equal(calm.lead.row.key, 'n1')
  assert.deepEqual(keys(calm.waiting), ['n2'])
  assert.deepEqual(keys(calm.resting), ['idle'])
  // a tab that asks for a row's work leads as that row, with the tab on it, and neither shows twice
  const bound = logic.homeListParts(tabs.map(x => (x.ref === 'ask' ? { ...x, slug: 'index' } : x)), model, { pins: ['t3'] })
  assert.equal(bound.lead.kind, 'row')
  assert.equal(bound.lead.row.key, 't2')
  assert.equal(bound.tabOf('t2').ref, 'ask')
  assert.deepEqual(keys(bound.asking), [])
  assert.deepEqual(keys(bound.tasks), ['t1'])
  // nothing at all: no lead, every part empty
  const none = logic.homeListParts([], {}, {})
  assert.equal(none.lead, null)
  for (const k of ['asking', 'waiting', 'running', 'resting', 'tasks', 'pinned']) assert.deepEqual(none[k], [])
})

test('start page, focus view: one queue of what needs you, the next step first', () => {
  const tabs = [
    { ref: 'ask', name: 'ask', state: 'needs-you' },
    { ref: 'ask2', name: 'ask2', state: 'needs-you' },
    { ref: 'run', name: 'run', state: 'working' },
  ]
  const model = { sections: [
    { id: 'now', rows: [{ key: 'n1', title: 'Answer' }] },
    { id: 'work', rows: [{ key: 't0', title: 'Urgent', task: 'u', priority: 'P0' }, { key: 't1', title: 'Later', task: 'l', priority: 'P2' }] },
  ] }
  const q = logic.homeQueue(logic.homeListParts(tabs, model, {}))
  // the lead, the other tabs that ask, the rows waiting, then the urgent tasks; nothing that merely runs
  assert.deepEqual(q.map(x => x.id), ['ask', 'ask2', 'n1', 't0'])
  assert.deepEqual(q.map(x => x.kind), ['tab', 'tab', 'row', 'row'])
  // with nothing asking, an urgent task still leads; nothing at all is an empty queue
  assert.deepEqual(logic.homeQueue(logic.homeListParts([], { sections: [model.sections[1]] }, {})).map(x => x.id), ['t0'])
  assert.deepEqual(logic.homeQueue(logic.homeListParts([], {}, {})), [])
})

// ---------------------------------------------------------------- the start page walks like the lists

test('homeRowQueue: an inbox item or task opens in its drawer, any other row beside the page, in the order given', () => {
  const q = logic.homeRowQueue([{ key: 'inbox:a', title: 'A' }, { key: 'task:b', title: 'B' }, { key: 'ref:o/r#1', title: 'C' }])
  assert.deepEqual(q.map(e => [e.how, e.key, e.title]), [['item', 'inbox:a', 'A'], ['item', 'task:b', 'B'], ['peek', 'ref:o/r#1', 'C']])
  assert.deepEqual(q[0].where, {})
  assert.equal(q[0].it.key, 'inbox:a')
  assert.deepEqual(logic.homeRowQueue([{ key: 'inbox:a' }, { key: 'inbox:a' }]).map(e => e.key), ['inbox:a'])
})

test('focusIndex: the focus holds its entry by id, the next moves up when it is settled, the start is the first', () => {
  const q = ids => ids.map(id => ({ id }))
  assert.equal(logic.focusIndex(q(['a', 'b', 'c']), null), 0)
  assert.equal(logic.focusIndex(q(['a', 'b', 'c']), { id: 'b', i: 1 }), 1)
  assert.equal(logic.focusIndex(q(['x', 'a', 'b', 'c']), { id: 'b', i: 1 }), 2, 'a tab that asks moves to the front: the card stays')
  assert.equal(logic.focusIndex(q(['a', 'c']), { id: 'b', i: 1 }), 1, 'b settled: c moves up into its place')
  assert.equal(logic.focusIndex(q(['a']), { id: 'c', i: 2 }), 0, 'the last settled: the one before it')
  assert.equal(logic.focusIndex([], { id: 'c', i: 2 }), 0)
})

// ---------------------------------------------------------------- one state on load (review C33)

function fakeStreamApi() {
  const api = { stateCalls: 0, opened: null }
  api.state = async () => { api.stateCalls += 1; return { ok: true, data: { from: 'get' } } }
  api.events = (handlers, onConn) => { api.opened = { handlers, onConn } }
  return api
}

test('openStream: the stream brings the first state, no second GET of /api/state', async () => {
  const api = fakeStreamApi()
  const applied = []
  logic.openStream(api, { state: p => applied.push(p) }, () => {}, { apply: p => applied.push(p), fail: () => {} })
  api.opened.onConn('open')
  api.opened.handlers.state({ from: 'stream' })
  api.opened.onConn('down')
  await Promise.resolve()
  assert.deepEqual(applied, [{ from: 'stream' }])
  assert.equal(api.stateCalls, 0)
})

test('openStream: a stream that fails before its first state falls back to one GET', async () => {
  const api = fakeStreamApi()
  const applied = []
  logic.openStream(api, { state: p => applied.push(p) }, () => {}, { apply: p => applied.push(p), fail: () => {} })
  api.opened.onConn('down')
  api.opened.onConn('down')
  await new Promise(r => setTimeout(r, 0))
  assert.deepEqual(applied, [{ from: 'get' }])
  assert.equal(api.stateCalls, 1)
})

// ---------------------------------------------------------------- only changed pages (review C34)

test('mergePages: the changed pages go in by id, the others stay, the order follows the server', () => {
  const a = { id: 'a', title: 'A' }
  const b = { id: 'b', title: 'B' }
  const model = { seq: 4, headline: 'h', pages: [a, b] }
  const next = logic.mergePages(model, { seq: 5, order: ['b', 'a'], pages: [{ id: 'a', title: 'A2' }] })
  assert.deepEqual(next.pages.map(p => p.title), ['B', 'A2'])
  assert.equal(next.pages[0], b, 'an unchanged page is the same object')
  assert.equal(next.seq, 5)
  assert.equal(next.headline, 'h')
  assert.equal(logic.mergePages(model, { seq: 3, order: ['a', 'b'], pages: [] }), null, 'an older seq is not applied')
  assert.equal(logic.mergePages(model, { seq: 6, order: ['a', 'c'], pages: [] }), null, 'a page it does not know: ask for all')
  assert.equal(logic.mergePages(null, { seq: 6, order: [], pages: [] }), null)
})

test('api: the page listens to view_pages', () => {
  assert.match(fs.readFileSync(path.join(WEB, 'api.js'), 'utf8'), /'view_pages'/)
})

test('the start page helpers every view shares: project, work page, greeting, date', () => {
  assert.equal(logic.rowProject({ area_names: ['Demo'] }), 'Demo')
  assert.equal(logic.rowProject({ mark: { label: 'Ops' } }), 'Ops')
  assert.equal(logic.workPageId({ pages: [{ id: 'a', sections: [{ kind: 'x' }] }, { id: 'w', sections: [{ kind: 'tasks' }] }] }), 'w')
  assert.equal(logic.workPageId({ pages: [] }), 'briefing')
  const g = { early: 'Good morning', day: 'Hello', evening: 'Good evening', night: 'Good night' }
  assert.equal(logic.greetingText(9, 'Sam', g), 'Good morning, Sam')
  assert.equal(logic.greetingText(14, null, g), 'Hello')
  assert.equal(logic.dayLabel(new Date(2026, 9, 9), 'en'), 'Friday 9 October')
})

test('To tab and its arrow stand together as one split button', () => {
  const src = read('views/day.js')
  const start = src.slice(src.indexOf('export function StartMenu'), src.indexOf('export function StartMany'))
  assert.match(start, /<span class="btn-split"><\$\{Btn\}[^]*?t\.action\.to_tab[^]*?label=\$\{t\.startMore\}[^]*?<\/span>/)
})

test('the next date says "none" in a word when there is none, never a lone dot', () => {
  const stage = read('views/stage.js')
  const next = stage.slice(stage.indexOf("x.id === 'c:next'"), stage.indexOf("x.id === 'c:done'"))
  assert.match(next, /value: h\.nextNoneShort/)
  assert.doesNotMatch(next, /value: '·'/)
  assert.doesNotMatch(read('views/home.js'), /n="·"/)
  assert.equal(text.TABLES.en.home.nextNoneShort, 'none')
})

test('the demo opens a task with its own front, not one fixed page (review C12)', async () => {
  const mock = await import(pathToFileURL(path.join(WEB, 'mock.js')).href)
  const tr = mock.createMockTransport({ lang: 'en', latency: 0 })
  const st = (await tr.get('/api/state')).data
  const tasks = [...new Map(st.model.sections.flatMap(s => s.rows ?? []).filter(r => r.task && !r.inbox_id).map(r => [r.task, r])).values()]
  assert.ok(tasks.length >= 2)
  const [a, b] = await Promise.all(tasks.slice(0, 2).map(r => tr.get(`/api/task?slug=${r.task}`)))
  assert.equal(a.data.front.headline, tasks[0].title)
  assert.equal(b.data.front.headline, tasks[1].title)
  assert.notEqual(a.data.front.headline, b.data.front.headline)
  for (const [res, r] of [[a, tasks[0]], [b, tasks[1]]]) if (r.priority) assert.equal(res.data.front.priority, r.priority)
})

test('the page view is measured on every page and view change, and once at boot after the first model', () => {
  const app = read('app.js')
  assert.match(app.match(/setPage\(id[^)]*\) \{[\s\S]*?\n  \},/)[0], /pageSeen\(id\)/)
  assert.match(app, /setWorkView: v => \{[^\n]*pageSeen\('briefing'\)/)
  // at boot the remembered view and the start view need the model and the home settings: measured once they came
  const boot = app.match(/async function boot\(\) \{[\s\S]*?\n\}/)[0]
  assert.doesNotMatch(boot, /pageSeen\(/)
  const apply = app.match(/function applyState\(payload\) \{[\s\S]*?\n\}/)[0]
  assert.match(apply, /if \(!bootSeen && payload\.model\) pageSeen\(store\.get\(\)\.ui\.page\)/)
  // a page measured with the model at hand (fixPage moving the page) is the first one: no second line
  assert.match(app.match(/function pageSeen\(page\) \{[\s\S]*?\n\}/)[0], /if \(s\.model\) bootSeen = true/)
  assert.match(read('api.js'), /seen[\s\S]{0,80}\/api\/seen/)
})

test('cockpit.work_view names the view by its word: due, source, jev, files; anything else names none', () => {
  assert.equal(logic.workViewId('due'), 'due')
  assert.equal(logic.workViewId('source'), 'area')
  assert.equal(logic.workViewId('jev'), 'jev')
  assert.equal(logic.workViewId('files'), 'dossier')
  for (const x of ['dossier', 'area', '', null, undefined, 3]) assert.equal(logic.workViewId(x), null, String(x))
})

test('the config sets the view the work tab opens on; a click on the switch holds until the config changes', () => {
  // an older server sends no view: the remembered one, and nothing is kept as seen
  assert.deepEqual(logic.workViewStart('area', null, undefined), { view: 'area', seen: null })
  assert.deepEqual(logic.workViewStart(null, null, undefined), { view: 'due', seen: null })
  // the default on a browser that never saw a config: the remembered view stays, so nobody sees a change
  assert.deepEqual(logic.workViewStart('area', null, 'due'), { view: 'area', seen: 'due' })
  assert.deepEqual(logic.workViewStart(null, null, 'due'), { view: 'due', seen: 'due' })
  // the config switched to files: the tab opens on it, the remembered view gives way once
  assert.deepEqual(logic.workViewStart('due', null, 'files'), { view: 'dossier', seen: 'files' })
  assert.deepEqual(logic.workViewStart('area', 'due', 'files'), { view: 'dossier', seen: 'files' })
  // seen before: a click on the switch since then holds
  assert.deepEqual(logic.workViewStart('due', 'files', 'files'), { view: 'due', seen: 'files' })
  assert.deepEqual(logic.workViewStart(null, 'files', 'files'), { view: 'dossier', seen: 'files' })
  // switched back: the old default again
  assert.deepEqual(logic.workViewStart('dossier', 'files', 'due'), { view: 'due', seen: 'due' })
  // a word the page does not know counts as no config
  assert.deepEqual(logic.workViewStart('area', 'due', 'tiles'), { view: 'area', seen: 'due' })
})

test('the first state sets the work view from the config once a visit, before the page view is measured', () => {
  const app = read('app.js')
  assert.match(app, /work: payload\.work \?\? s\.work/)
  const fn = app.match(/function workDefault\(\) \{[\s\S]*?\n\}/)[0]
  assert.match(fn, /workTab: load\('bridge-cockpit\.workTab', null\), workTabSeen: load\('bridge-cockpit\.workTabSeen', null\)/)
  assert.match(fn, /workViewWrites\(stored, s\.work\?\.view\)/)
  assert.match(fn, /save\(`bridge-cockpit\.\$\{k\}`, v\)/)
  const apply = app.match(/function applyState\(payload\) \{[\s\S]*?\n\}/)[0]
  assert.ok(apply.indexOf('workDefault()') > 0 && apply.indexOf('workDefault()') < apply.indexOf('pageSeen('), 'set before the measure')
  // before fixPage: a remembered check that moved onto a page opens it in By source (openReview), and that
  // view, the one shown, is the one measured; the config's view would otherwise replace it unmeasured
  assert.ok(apply.indexOf('workDefault()') < apply.indexOf('fixPage()'), 'set before the check is reopened')
})

test('a visit keeps the two remembered words of the work view: the config wins once, a click holds after it', () => {
  // a browser's storage across visits, the way workDefault reads and writes it
  const visit = (stored, configured) => {
    const { view, writes } = logic.workViewWrites(stored, configured)
    Object.assign(stored, writes)
    return { view, writes }
  }
  const stored = {}
  // the default config on a fresh browser: the old default, only the seen word is kept
  assert.deepEqual(visit(stored, 'due'), { view: 'due', writes: { workTabSeen: 'due', workTab: 'due' } })
  // a click on By source, then a visit with the config unchanged: the click holds, nothing written
  stored.workTab = 'area'
  assert.deepEqual(visit(stored, 'due'), { view: 'area', writes: {} })
  // the config switched to files: the files view once, both words kept
  assert.deepEqual(visit(stored, 'files'), { view: 'dossier', writes: { workTabSeen: 'files', workTab: 'dossier' } })
  // a click on Due after it holds on the next visit, the config the same
  stored.workTab = 'due'
  assert.deepEqual(visit(stored, 'files'), { view: 'due', writes: {} })
  assert.deepEqual(stored, { workTab: 'due', workTabSeen: 'files' })
  // an older server without the config: the remembered view, nothing written
  assert.deepEqual(visit(stored, undefined), { view: 'due', writes: {} })
  // the app reads and writes through it
  const fn = read('app.js').match(/function workDefault\(\) \{[\s\S]*?\n\}/)[0]
  assert.match(fn, /workViewWrites\(/)
})

test('n and p walk the focus; past the last step n leads into the files view only with cockpit.focus_to_files', () => {
  const q = [{ id: 'a' }, { id: 'b' }]
  assert.deepEqual(logic.focusStep(q, null, 'n', false), { to: 1 })
  assert.deepEqual(logic.focusStep(q, { id: 'b', i: 1 }, 'p', false), { to: 0 })
  assert.equal(logic.focusStep(q, { id: 'b', i: 1 }, 'n', false), null)
  assert.deepEqual(logic.focusStep(q, { id: 'b', i: 1 }, 'n', true), { files: true })
  assert.equal(logic.focusStep(q, null, 'p', true), null, 'p before the first step goes nowhere')
  // one step only: n goes on into the files view at once
  assert.deepEqual(logic.focusStep([{ id: 'a' }], null, 'n', true), { files: true })
  // the step held by its id moved: n goes on from where it stands now
  assert.deepEqual(logic.focusStep(q, { id: 'a', i: 1 }, 'n', true), { to: 1 })
})

test('with cockpit.focus_to_files, n on the last step of the focus leads on into the files view', () => {
  const app = read('app.js')
  const body = app.match(/\/\/ n \/ p on the start page in the focus view[\s\S]*?\n  \}/)[0]
  assert.match(body, /focusStep\(queue, s\.ui\.focusAt, key, !!s\.work\?\.focus_to_files\)/)
  assert.match(body, /step\?\.files \? ctl\.openFiles\(\)/)
  // into the files tab, walking (the search of the command box opens it on its search); the work tab's view stays
  const open = app.match(/openFiles\(q = null\) \{[\s\S]*?\n  \},/)[0]
  assert.match(open, /\{ dossierOpen: null, filesWalk: true \}/)
  assert.match(open, /ctl\.setPage\(FILES_PAGE\)/)
  assert.doesNotMatch(open, /save\('bridge-cockpit\.workTab'/)
})

test('the demo takes the two work switches from its address: ?work=files and ?focus_to_files=1', () => {
  assert.match(read('app.js'), /work: params\.get\('work'\), focusToFiles: params\.get\('focus_to_files'\) === '1'/)
})

test('the describe view reaches the page live: the describe event and an action answer, cleared by the next model for its rows', () => {
  assert.match(read('api.js'), /const EVENTS = \[[^\]]*'describe'[^\]]*\]/)
  const app = read('app.js')
  assert.match(app, /describe: \{\},/)
  assert.match(app, /describe\(ev\) \{/)
  assert.match(app, /r\.describe && p\.args\.key/)
  // a new model drops the live views of the keys it has rows of, never those of items without a row (logic.js)
  assert.match(app, /model, describe: liveDescribeAfter\(s\.describe, model\), more: freshMore\(s\.more, model\)/)
  // the card reads the live view before what the row carries (views/card.js describeOf)
  assert.match(read('views/card.js'), /s\?\.describe\?\.\[key\]/)
})

test('6d fix: a handed question whose tab is gone and that brought nothing back says so, with a way to start again', () => {
  // live 28.10.: at 08:46 the chat still said "Started, the tab is opening" for a handoff at 07:36, its chip "in its tab",
  // while Work said "Tab gone" for the same item. Past the start's grace (returns.py GRACE_MS) with no tab, both say it
  const at = 1_000_000
  const handed = { to: 'tab', at_ms: at, status: 'started', inbox_id: 'i1' }
  const late = at + 4 * 60_000
  assert.equal(logic.handoffStatus(handed, [], [], at + 60_000).word, 'started', 'within the grace it is still starting')
  for (const status of ['started', 'running', 'busy']) {
    assert.deepEqual(logic.handoffStatus({ ...handed, status }, [], [], late), { word: 'gone', tone: 'warning', action: 'retry', item: 'i1' })
  }
  // a tab that carries it, or what came back, wins
  assert.equal(logic.handoffStatus(handed, [], [{ ref: 'surface:2', name: 'x', item: 'i1' }], late).word, 'inTab')
  assert.equal(logic.handoffStatus({ ...handed, outcome: { text: 'Result: ok', closed: false, at_ms: at, asks: false } }, [], [], late).word, 'result')
  const conv = { id: 'q0000000009', turns: [{ q: 'x', a: 'y' }], handed }
  assert.equal(logic.askMark(conv, [], at + 60_000).word, 'inTab')
  assert.deepEqual(logic.askMark(conv, [], late), { word: 'gone', tone: 'warning', text: null, ref: null })
  assert.equal(logic.askList([conv], { now: late, tabs: { tabs: [] } }, 'en')[0].mark.word, 'gone')
  for (const lang of ['en', 'de']) {
    const t = text.TABLES[lang]
    assert.ok(t.handoff.gone && t.handoff.restart && t.handoff.openItem && t.asks.mark.gone, lang)
  }
  assert.equal(text.TABLES.de.asks.mark.gone, 'Tab beendet')
})

test('6d fix: no keyboard hints in the question fields and on the button that starts a tab', () => {
  for (const lang of ['en', 'de']) {
    const t = text.TABLES[lang]
    for (const said of [t.quickReply, t.chatPlaceholder, t.chatSolveTitle]) {
      assert.doesNotMatch(said, /Cmd|Ctrl|Enter|[?!] (asks|fragt|starts|startet|hands|gibt)/, `${lang}: ${said}`)
    }
  }
})

test('6d fix: no key named in the notes and hints a mouse reads, and one name for a new question', () => {
  for (const lang of ['en', 'de']) {
    const t = text.TABLES[lang]
    for (const said of [t.hints.items.prompt.body, t.panelStartHint, t.inner.hint, t.inner.hintTour, t.inner.search]) {
      assert.doesNotMatch(said, /Cmd|Ctrl|Enter|Esc|Space|Leertaste|\(\/\)/, `${lang}: ${said}`)
    }
  }
  // the Chat page and the questions window call a new one the same, and an open question's field reads as C4 says
  const chat = read('views/chat.js')
  assert.doesNotMatch(chat, /t\.quickNew/)
  assert.doesNotMatch(chat, /t\.quickReply/)
  assert.doesNotMatch(read('views/rooms.js'), /t\.quickNew/)
  assert.equal(text.TABLES.de.rooms.allAsks, 'Auch frühere Fragen')
  // the model picker under the Chat's field says which button it is for: Ask has its own picker on top
  assert.match(chat, /<\$\{LaunchPick\} s=\$\{s\} c=\$\{c\} label=\$\{t\.launch\.forSolve\} \/>/)
  assert.equal(text.TABLES.de.launch.forSolve, 'Modell für AI machen lassen')
  assert.match(read('views/launch.js'), /export function LaunchPick\(\{ s, c, items = \[\], label = null \}\)/)
})

// ---------------------------------------------------------------- the click origin log (round 6d, item 10)

/** A stand-in for an element as the click log reads it: tag, classes, role, data-u, a parent and the selectors it
 *  matches (this file has no DOM) */
function el({ tag = 'div', cls = '', role = null, u = null, parent = null, sels = [], text = '' } = {}) {
  return { nodeType: 1, tagName: tag.toUpperCase(), className: cls, parentNode: parent, textContent: text,
    getAttribute: name => (name === 'role' ? role : name === 'data-u' ? u : name === 'class' ? cls : null),
    matches: sel => sels.includes(sel) }
}

test('usage: a control is named by data-u or its own classes, never by its words', () => {
  const list = el({ sels: ['.chat-list'] })
  const row = el({ tag: 'button', cls: 'btn btn-ghost btn-xs chat-row is-on', parent: list, text: 'Telegram bot exit 75' })
  const label = el({ tag: 'span', cls: 'btn-label', parent: row, text: 'Telegram bot exit 75' })
  assert.equal(logic.usageControl(label), 'chat-row')                      // the button it stands in, its own class
  assert.equal(logic.usageControl(el({ tag: 'button', cls: 'btn chat-row', u: 'chat-sort' })), 'chat-sort')
  assert.equal(logic.usageControl(el({ tag: 'button', cls: 'btn row-12 tab-3f9a' })), 'button')   // no class with a digit
  assert.equal(logic.usageControl(el({ cls: 'seg', role: 'tab' })), 'seg')
  assert.equal(logic.usageControl(el({ tag: 'a', cls: 'A Title With Words' })), 'a')            // nothing that is not a name
  assert.equal(logic.usageControl(el({ cls: 'chat-list', parent: el() })), null)               // no control: no click
  assert.equal(logic.usageControl(null), null)
})

test('usage: the area is the innermost area of the explain overlay the click stands in', () => {
  const s = { ui: { page: '@chat' }, layout: 'wide' }
  const list = el({ sels: ['.chat-list'] })
  const row = el({ tag: 'button', cls: 'chat-row', parent: list })
  assert.equal(logic.usageArea(s, row), 'chatList')
  assert.equal(logic.usageArea(s, el({ tag: 'button', parent: el({ sels: ['.hdr-ask'] }) })), 'ask')   // the header too
  assert.equal(logic.usageArea(s, el({ tag: 'button', parent: el({ role: 'dialog' }) })), 'dialog')
  assert.equal(logic.usageArea(s, el({ tag: 'button' })), '-')
  assert.deepEqual(logic.usagePlace(s), { page: '@chat', view: '-' })
  assert.deepEqual(logic.usagePlace({ ui: { page: 'briefing', workView: 'flow' }, work: { flow: { enabled: true } } }),
    { page: 'briefing', view: 'flow' })
})

test('usage: clicks are counted, sent in small batches, and a verb keeps the place of the click before it', () => {
  const sent = []
  let now = 1000
  const log = logic.createUsageLog({ send: events => sent.push(events), now: () => now, max: 3 })
  const at = { page: '@chat', view: '-', area: 'chatList', control: 'chat-row' }
  log.click({ ...at, title: 'Telegram bot exit 75' })
  log.click(at)
  now += 500
  log.verb('advise')                          // half a second after the click: from there
  now += 10_000
  log.verb('flow_themes_run')                 // no click before it: no use of a control, not counted
  assert.equal(sent.length, 0)
  log.flush()
  assert.deepEqual(sent, [[{ kind: 'click', ...at, verb: '-', n: 2 }, { kind: 'verb', ...at, verb: 'advise', n: 1 }]])
  assert.ok(!JSON.stringify(sent).includes('Telegram'), 'a title passed by mistake is not sent')
  log.flush()
  assert.equal(sent.length, 1, 'nothing to send, nothing sent')
  for (const area of ['a', 'b', 'c']) log.click({ ...at, area })
  assert.equal(sent.length, 2, 'the batch goes once it holds max events')
  assert.equal(sent[1].length, 3)
  log.click({ page: '@chat' })                // a click outside any control is no use
  log.flush()
  assert.equal(sent.length, 2)
})

test('usage: the page sends clicks only where the server says so, and the explain window holds the field', () => {
  // asserted as booleans: a whole file as `actual` would print it entire on a failure
  assert.ok(/config\?\.clicks === true/.test(read('app.js')), 'app.js sends clicks only when the server says so')
  assert.ok(/'\/api\/clicks'/.test(read('api.js')), 'api.js posts to /api/clicks')
  assert.ok(/explainNote/.test(read('views/hints.js')), 'the explain window saves its note')
  for (const lang of ['en', 'de']) {
    const h = text.TABLES[lang].hints
    for (const w of [h.noteOpen, h.notePlaceholder, h.notePick, h.noteSaved]) {
      assert.ok(w && !/Esc|Enter|key|Taste/i.test(w), `${lang}: ${w}`)
    }
  }
  assert.equal(text.TABLES.de.hints.noteOpen, 'Was stört hier?')
})

test('every top-level key of the server state reaches the page store (prio was left out once, so Haiku never showed)', () => {
  const server = fs.readFileSync(path.join(ROOT, 'scripts', 'lib', 'bridge_cockpit', 'server.py'), 'utf8')
  const body = server.match(/def state_payload\(self\) -> dict:[\s\S]*?\n\n/)[0]
  // the keys of the nested objects (server, driver, rooms) and ok are not store slices of their own
  const nested = new Set(['ok', 'version', 'started_ms', 'person', 'caps', 'layout', 'root', 'control', 'bridges'])
  const keys = [...body.matchAll(/"(\w+)":/g)].map(m => m[1]).filter(k => !nested.has(k))
  assert.ok(keys.includes('prio') && keys.includes('jev') && keys.length > 15, keys.join(','))
  const apply = read('app.js').match(/function applyState\(payload\) \{[\s\S]*?\n\}/)[0]
  for (const k of keys) assert.match(apply, new RegExp(`payload\\.${k}\\b`), `applyState drops ${k}`)
})
