// SPDX-License-Identifier: MIT
// The A2A traffic tab (views/a2a.js), no npm dependencies.
//
//   node --test scripts/tests/bridge_cockpit_a2a_traffic.test.mjs
//
// The page only draws what GET /api/a2a/traffic and /api/a2a/exchange return (the journal query of
// skills/a2a/scripts/a2a_journal.py): which tab a row stands under is the row's own `tabs`, the counts are the
// server's, and a gap the journal did not record reads as not recorded. Invented ids and peers.
import test from 'node:test'
import assert from 'node:assert/strict'
import { cockpitState, loadCockpit, mount, recorder, settle } from './cockpit_render.mjs'

const { html, views, text } = await loadCockpit()
const { A2ATrafficPage } = views.a2a
const nav = views.nav
const en = text.TABLES.en
const de = text.TABLES.de

const NOW = new Date(2026, 10, 30, 12, 0, 0).getTime()
const row = over => ({ id: 'k-1', direction: 'out', peer: 'peer-b', kind: 'question', subject: null, state: 'working',
  waiting_on: 'machine', error: null, opened: '2026-11-30T11:00:00.000Z', last_change: '2026-11-30T11:05:00.000Z',
  message_id: 'm-1', task_id: 'k-1', context_id: 'c-1', trace_id: null, agent: null, reason: 'issue#7', session: null,
  recorded_level: 'states', events: 2, tokens: null, tabs: ['outbound', 'open'], ...over })
const traffic = {
  overview: { hours: 48, peer: null, level: 'states', share: 'none', counts: { inbound: 1, outbound: 2, open: 2, info_only: 0 },
    rows: [row(), row({ id: 'm-2', task_id: null, peer: 'peer-c', state: 'send_failed', waiting_on: 'me', error: 'ssl_eof' }),
      row({ id: 'k-3', direction: 'in', peer: 'peer-c', state: 'completed', waiting_on: 'none', tabs: ['inbound'], reason: null })] },
  health: { rows: [{ peer: 'peer-c', day: '2026-11-30', out: 1, in: 1, completed: 1, errors: 1, open: 1, tokens: 0,
    median_accept_ms: null, median_turn_ms: null, recorded_levels: ['states'], level_now: 'states', share_now: 'none' }], peers: {} },
  peers: ['peer-b', 'peer-c'], warnings: [],
}
const exchange = { row: row(), steps: 'not_recorded', tokens: null, waiting_on: 'machine', chain: [
  { event: 'prepared', ts: '2026-11-30T11:00:00.000Z', at_ms: 0, where: 'me', level: 'states' },
  { event: 'accepted', ts: '2026-11-30T11:00:01.000Z', at_ms: 1000, where: 'peer', state: 'working', level: 'states' },
  { event: 'gap', what: 'peer_steps', recorded: false, why: 'the peer shares no steps' },
  { event: 'wait', waiting_on: 'machine', since: '2026-11-30T11:00:01.000Z', running_ms: 300000 },
] }
const state = (a2a = {}, ui = {}) => cockpitState(NOW, { a2a: { status: 'ok', data: traffic, error: null, hours: 48, peer: '',
  exchange: null, ...a2a }, ui: { page: nav.A2A_TRAFFIC_PAGE, ...ui } })
const texts = root => root.text().replace(/\s+/g, ' ')

test('the tab stands behind More where the server says the Bridge has A2A traffic to show', () => {
  const on = { boot: { config: { a2a_traffic: true } } }
  assert.ok(nav.pageOrder(on).includes(nav.A2A_TRAFFIC_PAGE))
  assert.ok(nav.morePages(on).has(nav.A2A_TRAFFIC_PAGE))
  assert.ok(!nav.pageOrder({ boot: { config: {} } }).includes(nav.A2A_TRAFFIC_PAGE))
})

test('it asks for the traffic once it shows, with the hours and peer it holds', async () => {
  const c = recorder()
  mount(html`<${A2ATrafficPage} s=${state({ status: 'idle', data: null, hours: 24, peer: 'peer-c' })} c=${c} />`)
  await settle()
  assert.deepEqual(c.calls.find(x => x[0] === 'loadA2A'), ['loadA2A', { hours: 24, peer: 'peer-c' }])
})

test('the Overview tabs carry the server counts and show the rows that name the tab', async () => {
  const root = mount(html`<${A2ATrafficPage} s=${state()} c=${recorder()} />`)
  const tabs = root.$$('[role="tab"]').map(b => b.text().replace(/\s+/g, ' ').trim())
  assert.deepEqual(tabs, [`${en.a2a.tabs.inbound} 1`, `${en.a2a.tabs.outbound} 2`, `${en.a2a.tabs.open} 2`, `${en.a2a.tabs.info_only} 0`])
  // Open is the first view: what still waits on someone
  const ids = root.$$('[data-exchange]').map(r => r.getAttribute('data-exchange'))
  assert.deepEqual(ids, ['k-1', 'm-2'])
  const t = texts(root)
  assert.ok(t.includes(en.a2a.waiting.me) && t.includes('ssl_eof') && t.includes('issue#7'))
  root.$('[role="tab"]').click()
  await settle()
  assert.deepEqual(root.$$('[data-exchange]').map(r => r.getAttribute('data-exchange')), ['k-3'])
})

test('a filter change asks the server again, and a row opens its exchange', async () => {
  const c = recorder()
  const root = mount(html`<${A2ATrafficPage} s=${state()} c=${c} />`)
  root.$('button[data-hours="168"]').click()
  root.$('[data-exchange="k-1"] button').click()
  await settle()
  assert.ok(c.calls.some(x => x[0] === 'loadA2A' && x[1].hours === 168))
  // the row names its direction: an inbound and an outbound exchange can share a task id (found in the demo)
  assert.ok(c.calls.some(x => x[0] === 'openA2AExchange' && x[1] === 'k-1' && x[2] === 'out'))
})

test('the Exchange view draws the chain and says not recorded for a gap', () => {
  const root = mount(html`<${A2ATrafficPage} s=${state({ exchange: { status: 'ok', id: 'k-1', data: exchange } })} c=${recorder()} />`)
  const t = texts(root)
  // the reason is the page's own words in the page's language, not the server's English
  assert.ok(t.includes(en.a2a.notRecorded) && t.includes(en.a2a.gapWhy.peer_steps))
  assert.ok(!t.includes('the peer shares no steps'))
  assert.ok(t.includes(en.a2a.event.prepared) && t.includes(en.a2a.event.wait))
})

test('the Health table has one row per peer and day', () => {
  const root = mount(html`<${A2ATrafficPage} s=${state()} c=${recorder()} />`)
  const rows = root.$$('[data-health]')
  assert.equal(rows.length, 1)
  assert.equal(rows[0].getAttribute('data-health'), 'peer-c 2026-11-30')
})

test('an empty journal says how to get one', () => {
  const empty = { ...traffic, overview: { ...traffic.overview, rows: [], counts: { inbound: 0, outbound: 0, open: 0, info_only: 0 } }, health: { rows: [], peers: {} } }
  const root = mount(html`<${A2ATrafficPage} s=${state({ data: empty })} c=${recorder()} />`)
  assert.ok(texts(root).includes(en.a2a.empty))
})

test('the page texts exist in both languages', () => {
  assert.deepEqual(Object.keys(en.a2a).sort(), Object.keys(de.a2a).sort())
  for (const k of ['tabs', 'waiting', 'event', 'gapWhy']) assert.deepEqual(Object.keys(en.a2a[k]).sort(), Object.keys(de.a2a[k]).sort())
})


test('demo: Health counts the refusals per peer and day', () => {
  const withRefused = { ...traffic, health: { ...traffic.health, rows: [{ ...traffic.health.rows[0], refused: 4 }] } }
  const root = mount(html`<${A2ATrafficPage} s=${state({ data: withRefused })} c=${recorder()} />`)
  const t = texts(root)
  assert.ok(t.includes(en.a2a.col.refused))
  assert.ok(root.$('[data-health]').text().includes('4'))
})

test('demo: an inbound row opens the inbound side of a shared task id', async () => {
  const c = recorder()
  const root = mount(html`<${A2ATrafficPage} s=${state()} c=${c} />`)
  root.$('[role="tab"]').click()
  await settle()
  root.$('[data-exchange="k-3"] button').click()
  assert.ok(c.calls.some(x => x[0] === 'openA2AExchange' && x[1] === 'k-3' && x[2] === 'in'))
})
