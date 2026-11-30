// SPDX-License-Identifier: MIT
// The A2A traffic tab (views/a2a.js) in the approved design, no npm dependencies.
//
//   node --test scripts/tests/bridge_cockpit_a2a_traffic.test.mjs
//
// The page only draws what GET /api/a2a/traffic, /api/a2a/log and /api/a2a/exchange return (the journal query of
// skills/a2a/scripts/a2a_journal.py): the needs, the tiles, the rows with their tabs and tones, the trace marks and
// every "not recorded". Invented ids and peers.
import test from 'node:test'
import assert from 'node:assert/strict'
import { cockpitState, loadCockpit, mount, recorder, settle } from './cockpit_render.mjs'

const { html, views, text } = await loadCockpit()
const { A2ATrafficPage } = views.a2a
const nav = views.nav
const en = text.TABLES.en
const de = text.TABLES.de
const a = en.a2a

const NOW = Date.parse('2026-11-30T12:30:00.000Z')
const iso = min => new Date(NOW - min * 60000).toISOString()
const row = over => ({ id: 'k-1', short_id: 'k-1', direction: 'out', peer: 'peer-b', kind: 'question', subject: null, question: null,
  state: 'working', tone: 'working', waiting_on: 'machine', error: null, opened: iso(10), last_change: iso(9),
  message_id: 'm-1', task_id: 'k-1', context_id: 'c-1', trace_id: 'f'.repeat(32), agent: null, reason: 'issue#7', session: null,
  recorded_level: 'content', count: null, events: 3, tokens: null, tabs: ['outbound', 'open'], ...over })
const ROWS = [
  row({ id: 'k-held', short_id: 'k-held', direction: 'in', peer: 'peer-b', state: 'awaiting_approval', tone: 'me', waiting_on: 'me',
    question: 'Darf ich die Liste sehen?', agent: 'demo-bob', tabs: ['inbound', 'open'], last_change: iso(2) }),
  row(),
  row({ id: 'card-1', short_id: 'card-1', state: 'send_failed', tone: 'failed', waiting_on: 'me', error: 'connection_refused',
    message_id: null, task_id: null, tabs: ['outbound', 'open'], last_change: iso(60 * 30) }),
]
const NEEDS = [
  { key: 'in:k-held', direction: 'in', id: 'k-held', short_id: 'k-held', peer: 'peer-b', agent: 'demo-bob', state: 'awaiting_approval',
    tone: 'me', error: null, task_id: 'k-held', action: 'approve', what: 'awaiting_approval', polls: 0, twin: null, rank: 0, since: iso(2),
    can: { ok: false, why: 'no_backend' } },
  { key: 'out:k-f', direction: 'out', id: 'k-f', short_id: 'k-f', peer: 'peer-f', agent: null, state: 'working', tone: 'working',
    error: 'http_500', task_id: 'k-f', action: 'follow_up', what: 'poll_failed', polls: 2, twin: null, rank: 1, since: iso(20),
    can: { ok: true, verb: 'a2a_follow_up', args: { peer: 'peer-f', task: 'k-f' } } },
]
const KPIS = { open: { n: 3, inbound: 1, outbound: 2 }, me: { n: 2, approvals: 1 }, errors: { n: 1, send: 1, poll: 0, refused: 0 },
  answer: { median_ms: 6300, n: 8 }, tokens_24h: 5700 }
const CARDS = { days: ['2026-11-24', '2026-11-25', '2026-11-26', '2026-11-27', '2026-11-28', '2026-11-29', '2026-11-30'], max: 3, cards: [
  { peer: 'peer-b', n: 3, out: 1, in: 2, completed: 1, answer_ms: 9600, errors: 0, refused: 0, me: 2, tokens: 950,
    vol: [0, 0, 0, 0, 0, 0, 3], levels: ['content'], level_now: 'content', accept_ms: null, turn_ms: 1500,
    badges: [{ kind: 'me', n: 2 }], loud: 'warning' }] }
const traffic = (over = {}) => ({
  overview: { hours: 48, peer: null, level: 'content', share: 'none', counts: { inbound: 1, outbound: 2, open: 3, info_only: 0 }, rows: ROWS },
  health: { rows: [{ peer: 'peer-b', day: '2026-11-30', out: 1, in: 2, completed: 1, errors: 0, refused: 0, open: 2, tokens: 950,
    median_accept_ms: null, median_turn_ms: 1500, recorded_levels: ['content'], level_now: 'content', share_now: 'none' }], peers: {} },
  health_cards: CARDS, needs: NEEDS, kpis: KPIS, peers: ['peer-b', 'peer-f'], warnings: [], ...over })
const CHAIN = [
  { event: 'received', ts: iso(10), at_ms: 0, delta_ms: 0, where: 'me', sev: 'info', level: 'content', direction: 'in', peer: 'peer-b',
    task_id: 'k-held', message_id: 'm-in', trace_id: 'f'.repeat(32), kind: 'question', local: { session: 's-1' } },
  { event: 'turn_started', ts: iso(9.98), at_ms: 1200, delta_ms: 1200, where: 'me', sev: 'info', level: 'content', turn: 1, model: 'sonnet' },
  { event: 'turn_finished', ts: iso(9.955), at_ms: 2700, delta_ms: 1500, where: 'me', sev: 'info', level: 'content', turn: 1, model: 'sonnet',
    duration_ms: 1500, tokens: 950, outcome: 'ok' },
  { event: 'approval_requested', ts: iso(9.95), at_ms: 3000, delta_ms: 300, where: 'me', sev: 'wait', level: 'content', what: 'answer' },
  { event: 'wait', waiting_on: 'me', since: iso(9.95), running_ms: 597000, sev: 'wait' },
]
const EXCHANGE = { row: ROWS[0], chain: CHAIN, steps: 'recorded', tokens: 950, waiting_on: 'me', total_ms: 3000,
  also: [{ direction: 'out', id: 'k-held', short_id: 'k-held', state: 'unknown' }],
  content: [{ role: 'question', event: 'received', ts: iso(10), text: 'Darf ich die Liste sehen?', subject: null, length: 25, truncated: false }],
  content_status: 'recorded', content_level: 'content',
  raw: { events: ['{"v":1,"event":"received"}', '{"v":1,"event":"turn_started"}'], content: ['{"v":1,"text":"Darf ich die Liste sehen?"}'] },
  trace: { t0: iso(10), end_ms: 600000, open: true, direction: 'in', agent: 'demo-bob', peer: 'peer-b',
    notes: { broker: { code: 'direct_inbound' }, peer: { code: 'own_journal', peer: 'peer-b' } },
    marks: [
      { lane: 'me', kind: 'dot', a: 0, sev: 'info', i: 0 }, { lane: 'me', kind: 'dot', a: 1200, sev: 'info', i: 1 },
      { lane: 'me', kind: 'dot', a: 2700, sev: 'info', i: 2 }, { lane: 'me', kind: 'dot', a: 3000, sev: 'wait', i: 3 },
      { lane: 'me', kind: 'bar', a: 1200, b: 2700, i: 2, model: 'sonnet', duration_ms: 1500, tokens: 950 },
      { lane: 'me', kind: 'wait', who: 'me', a: 3000, b: 600000, open: true, inner: false, what: 'open' }] } }
const LOG = { total: 3, event_types: ['approval_requested', 'poll_failed', 'received'], counts: { approval_requested: 1, poll_failed: 2, received: 1 },
  peers: ['peer-b', 'peer-f'], rows: [
    { ts: iso(9.95), direction: 'in', peer: 'peer-b', event: 'approval_requested', what: 'answer', task_id: 'k-held', xid: 'k-held', sev: 'wait', level: 'content' },
    { ts: iso(10), direction: 'in', peer: 'peer-b', event: 'received', task_id: 'k-held', xid: 'k-held', sev: 'info', level: 'content' },
    { ts: iso(60 * 30), direction: 'out', peer: 'peer-f', event: 'poll_failed', error: 'http_500', task_id: 'k-f', xid: 'k-f', sev: 'err', level: 'steps' }] }

const state = (over = {}, ui = {}) => cockpitState(NOW, { now: NOW, a2a: { status: 'ok', data: traffic(), error: null, hours: 48, peer: '',
  exchange: null, log: null, ...over }, ui: { page: nav.A2A_TRAFFIC_PAGE, ...ui } })
const withEx = (over = {}) => state({ exchange: { status: 'ok', id: 'k-held', direction: 'in', data: EXCHANGE }, ...over })
const calls = (c, name) => c.calls.filter(x => x[0] === name)
const wide = () => { globalThis.innerWidth = 1440 }
const narrow = () => { globalThis.innerWidth = 700 }
const at = (search = '') => {
  const replaced = []
  globalThis.location = { search, pathname: '/' }
  globalThis.history = { replaceState: (_s, _t, url) => replaced.push(url) }
  return replaced
}

test('the tab stands behind More where the server says the Bridge has A2A traffic to show', () => {
  assert.ok(nav.pageOrder({ boot: { config: { a2a_traffic: true } } }).includes(nav.A2A_TRAFFIC_PAGE))
  assert.ok(!nav.pageOrder({ boot: { config: {} } }).includes(nav.A2A_TRAFFIC_PAGE))
})

test('it asks for the traffic once it shows, with the hours and peer it holds', async () => {
  wide(); at()
  const c = recorder()
  mount(html`<${A2ATrafficPage} s=${state({ status: 'idle', data: null, hours: 24, peer: 'peer-f' })} c=${c} />`)
  await settle()
  assert.deepEqual(calls(c, 'loadA2A')[0], ['loadA2A', { hours: 24, peer: 'peer-f' }])
})

test('needs: the server order, an action the cockpit can do runs its verb, one it cannot is disabled with the reason', async () => {
  wide(); at()
  const c = recorder()
  const root = mount(html`<${A2ATrafficPage} s=${state()} c=${c} />`)
  const cards = root.$$('.nd')
  assert.equal(cards.length, 2)
  assert.ok(cards[0].text().includes(a.needs.what.awaiting_approval) && cards[0].text().includes(a.needs.held('demo-bob')))
  assert.ok(cards[1].text().includes(a.needs.what.poll_failed(2)) && cards[1].text().includes('http_500'))
  const approve = cards[0].$('.nd-acts .btn-primary')
  assert.ok(approve.hasAttribute('disabled'))
  assert.equal(approve.getAttribute('title'), a.needs.why.no_backend)
  cards[1].$('.nd-acts .btn-primary').click()
  assert.deepEqual(calls(c, 'a2aFollowUp')[0], ['a2aFollowUp', 'peer-f', 'k-f'])
  cards[1].$('.nd-acts .btn-ghost').click()
  assert.deepEqual(calls(c, 'openA2AExchange').at(-1), ['openA2AExchange', 'k-f', 'out'])
})

test('kpi tiles: the figures of the server, and each tile leads somewhere', async () => {
  wide(); at()
  const c = recorder()
  const root = mount(html`<${A2ATrafficPage} s=${state()} c=${c} />`)
  const tiles = root.$$('.kt')
  assert.equal(tiles.length, 5)
  assert.ok(tiles[0].text().includes('3') && tiles[0].text().includes(a.kpi.openSub(1, 2)))
  assert.ok(tiles[3].text().includes(`6${a.decimal}3 s`))
  tiles[1].click()
  await settle()
  assert.deepEqual(root.$$('.xr').map(x => x.getAttribute('data-k')), ['in:k-held', 'out:card-1'])
  tiles[2].click()
  await settle()
  assert.ok(root.$('.lg-head'), 'the error tile opens the Log')
  assert.ok(calls(c, 'loadA2ALog').some(x => x[1].events === 'send_failed,poll_failed,refused'))
  root.$$('.kt')[3].click()
  await settle()
  assert.ok(root.$('.hcards'), 'the answer time tile opens Health')
})

test('the list: All plus the four tabs with counts, day groups, relative times and the start of the question', async () => {
  wide(); at()
  const root = mount(html`<${A2ATrafficPage} s=${state()} c=${recorder()} />`)
  const segs = root.$$('.mas-head .seg-btn').map(b => b.text())
  assert.deepEqual(segs, [`${a.tabs.all} 3`, `${a.tabs.inbound} 1`, `${a.tabs.outbound} 2`, `${a.tabs.open} 3`, `${a.tabs.info_only} 0`])
  const days = root.$$('.day').map(d => d.text())
  assert.equal(days.length, 2)
  assert.ok(days[0].startsWith(a.list.today))
  const first = root.$('.xr[data-k="in:k-held"]')
  assert.ok(first.text().includes('Darf ich die Liste sehen?') && first.text().includes(a.list.ago('2 min')))
  root.$$('.mas-head .seg-btn')[1].click()
  await settle()
  assert.deepEqual(root.$$('.xr').map(x => x.getAttribute('data-k')), ['in:k-held'])
  root.$$('.mas-head .seg-btn')[4].click()
  await settle()
  assert.ok(root.text().includes(a.list.infoTitle))
})

test('a row opens its exchange and writes ?sel= into the address', async () => {
  wide()
  const replaced = at()
  const c = recorder()
  const root = mount(html`<${A2ATrafficPage} s=${state()} c=${c} />`)
  root.$('.xr[data-k="out:card-1"]').click()
  assert.deepEqual(calls(c, 'openA2AExchange').at(-1), ['openA2AExchange', 'card-1', 'out'])
  assert.ok(replaced.some(u => u.includes('sel=out%3Acard-1')))
})

test('deep links: ?view=log&sel= opens the Log and the exchange', async () => {
  wide(); at('?view=log&sel=in%3Ak-held')
  const c = recorder()
  const root = mount(html`<${A2ATrafficPage} s=${state({ log: { status: 'ok', data: LOG, filters: {} } })} c=${c} />`)
  await settle()
  assert.ok(root.$('.lg-head'))
  assert.deepEqual(calls(c, 'openA2AExchange')[0], ['openA2AExchange', 'k-held', 'in'])
})

test('the detail: facts, ids in full behind a copy button, the counterpart link', async () => {
  wide(); at()
  const c = recorder()
  const root = mount(html`<${A2ATrafficPage} s=${withEx()} c=${c} />`)
  const det = root.$('.det')
  assert.ok(det.text().includes(a.titleIn(a.kind.question, 'peer-b')))
  assert.ok(det.text().includes(a.detail.facts.agent) && det.text().includes('agents/demo-bob'))
  const trace = det.$$('.idc').find(x => x.text().startsWith('trace'))
  trace.$('.cp').click()
  assert.deepEqual(calls(c, 'copy').at(-1), ['copy', 'f'.repeat(32)])
  det.$('.also .btn-link').click()
  assert.deepEqual(calls(c, 'openA2AExchange').at(-1), ['openA2AExchange', 'k-held', 'out'])
})

test('the trace: three lanes, the model run as a bar, the open wait hatched, a mark opens its event below', async () => {
  wide(); at()
  const root = mount(html`<${A2ATrafficPage} s=${withEx()} c=${recorder()} />`)
  assert.equal(root.$$('.wf-row[data-lane]').length, 3)
  assert.ok(root.$('.wf-bar'), 'the model run')
  assert.ok(root.$('.wf-wait.tk-warning'), 'the open wait on me')
  assert.ok(root.$$('.wf-tick').some(x => x.text() === a.trace.now))
  assert.ok(root.text().includes(a.trace.notes.direct_inbound))
  root.$('.wf-bar').click()
  await settle()
  const open = root.$('.ev.is-open')
  assert.ok(open && open.text().includes(a.event.turn_finished))
  assert.ok(root.$('.ev-more'))
})

test('event rows: key=value pills, a click shows every field with a copy button, the wording at level content', async () => {
  wide(); at()
  const c = recorder()
  const root = mount(html`<${A2ATrafficPage} s=${withEx()} c=${c} />`)
  const rows = root.$$('.ev')
  assert.ok(rows[2].text().includes('duration_ms=1500') && rows[2].text().includes('tokens=950'))
  assert.equal(rows[1].$('.ev-d').text(), `+1${a.decimal}2 s`)
  rows[0].click()
  await settle()
  const more = root.$('.ev-more')
  assert.ok(more.text().includes('local.session') && more.text().includes('trace_id'))
  assert.ok(more.text().includes('Darf ich die Liste sehen?') && more.text().includes(a.events.chars(25)))
  more.$$('.cp').find(b => b.text().includes(a.copyLine)).click()
  assert.deepEqual(calls(c, 'copy').at(-1), ['copy', '{"v":1,"event":"received"}'])
  assert.ok(root.$$('.ev.is-derived').length >= 1, 'the open wait as a derived row')
})

test('below level content the wording says it was not recorded', async () => {
  wide(); at()
  const ex = { ...EXCHANGE, content: [], content_status: 'not_recorded', content_level: 'steps',
    chain: CHAIN.map(x => (x.level ? { ...x, level: 'steps' } : x)), row: { ...ROWS[0], recorded_level: 'steps' } }
  const root = mount(html`<${A2ATrafficPage} s=${state({ exchange: { status: 'ok', id: 'k-held', direction: 'in', data: ex } })} c=${recorder()} />`)
  root.$$('.ev')[0].click()
  await settle()
  assert.ok(root.$('.ct-none').text().includes(a.events.notRecorded('steps').slice(0, 30)))
  assert.ok(de.a2a.events.notRecorded('steps').startsWith('Wortlaut nicht aufgezeichnet (Level steps)'))
})

test('Raw JSON shows the journal lines and the content lines', async () => {
  wide(); at()
  const root = mount(html`<${A2ATrafficPage} s=${withEx()} c=${recorder()} />`)
  root.$$('.det .toggle').find(b => b.text().includes(a.events.raw)).click()
  await settle()
  const pres = root.$$('.rawall')
  assert.equal(pres.length, 2)
  assert.ok(pres[0].text().includes('{"v":1,"event":"received"}') && pres[1].text().includes('Darf ich'))
})

test('the Log: types with counts from the server, a type asks the server, a row opens its exchange', async () => {
  wide(); at()
  const c = recorder()
  const root = mount(html`<${A2ATrafficPage} s=${state({ log: { status: 'ok', data: LOG, filters: {} } })} c=${c} />`)
  root.$$('.a2-views .seg-btn').find(b => b.text() === a.views.log).click()
  await settle()
  assert.ok(calls(c, 'loadA2ALog').length >= 1)
  const chips = root.$$('.lg-types .fchip').map(x => x.text())
  assert.ok(chips.includes('poll_failed 2'))
  root.$$('.lg-types .fchip').find(x => x.text().startsWith('poll_failed')).click()
  assert.ok(calls(c, 'loadA2ALog').some(x => x[1].events === 'poll_failed'))
  assert.equal(root.$$('.lr').length, 3)
  assert.ok(root.$$('.lday').length >= 1)
  root.$('.lr[data-k="out:k-f"]').click()
  assert.deepEqual(calls(c, 'openA2AExchange').at(-1), ['openA2AExchange', 'k-f', 'out'])
})

test('Health: cards with badges and a week of bars, and the table toggle', async () => {
  wide(); at()
  const root = mount(html`<${A2ATrafficPage} s=${state()} c=${recorder()} />`)
  root.$$('.a2-views .seg-btn').find(b => b.text() === a.views.health).click()
  await settle()
  const card = root.$('.hc')
  assert.ok(card.text().includes('peer-b') && card.text().includes(a.health.badge.me(2)))
  assert.equal(card.$$('rect.b').length, 1)
  root.$$('.h-head .seg-btn').find(b => b.text() === a.health.table).click()
  await settle()
  assert.equal(root.$$('.tbl tbody tr').length, 1)
})

test('narrow: a selected exchange opens as a drawer and Escape closes it', async () => {
  narrow(); at()
  const root = mount(html`<${A2ATrafficPage} s=${withEx()} c=${recorder()} />`)
  root.$('.xr[data-k="in:k-held"]').click()
  await settle()
  assert.ok(root.$('.a2md.drawer'))
  root.$('.a2t').dispatch('keydown', { key: 'Escape' })
  await settle()
  assert.equal(root.$('.a2md.drawer'), null)
  wide()
})

test('the page texts exist in both languages, key for key', () => {
  const keys = (o, p = '') => Object.entries(o).flatMap(([k, v]) => (v && typeof v === 'object' && !Array.isArray(v) ? keys(v, `${p}${k}.`) : [`${p}${k}`]))
  assert.deepEqual(keys(en.a2a).sort(), keys(de.a2a).sort())
})

test('the tab in the page bar carries the count of what waits on me, as the mockup shows it', () => {
  assert.equal(nav.a2aTabCount(state()), 2)
  assert.equal(nav.a2aTabCount(state({ data: null })), 0)
})
