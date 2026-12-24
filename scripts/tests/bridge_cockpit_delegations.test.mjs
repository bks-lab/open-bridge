// SPDX-License-Identifier: MIT
// The page "Projects" (views/delegations.js), no npm dependencies.
//
//   node --test scripts/tests/bridge_cockpit_delegations.test.mjs
import test from 'node:test'
import assert from 'node:assert/strict'
import { cockpitState, loadCockpit, mount, recorder } from './cockpit_render.mjs'

const { html, views, text, mock } = await loadCockpit()
const { DelegationsPage, delegationsActions } = views.delegations
const nav = views.nav
const PAGE = '@delegations'
const NOW = Date.parse('2026-12-01T12:00:00Z')
const en = text.TABLES.en.delegations

const agent = (description, id = description) => ({ id, type: 'general-purpose', description, since_ms: NOW - 180000, background: false })
const part = (id, state = 'open', over = {}) => ({ id, what: `Deliver ${id}`, state, shown: state, needs: [], after: [], waits_for: [], column: 0, github: null, ci: null, asks: false, agents: [], ...over })
const card = over => ({ slug: 'export', stream: false, title: 'Export for app', problem: null, done: 1, total: 3, edges: [], agents: [], running: 0, more_agents: 0, tab: null, at_work: false, asks: 0, contradictions: [],
  parts: [part('plan', 'done'), part('api', 'building', { needs: ['plan'], column: 1 }), part('page', 'open', { needs: ['api'], waits_for: ['api'], column: 2 })], ...over })
const flowing = over => card({ edges: [['plan', 'api'], ['api', 'page']], ...over })
const ask = over => ({ key: 'inbox:20261201-0900-merge-aaaa', id: '20261201-0900-merge-aaaa', kind: 'decision', gate: 'your-yes', urgency: 'today', summary: 'Merge the export?', detail: 'Recommendation: yes.', task: 'export', title: 'Export for app', part: 'api', ...over })
const data = over => ({ cards: [card()], questions: [], loose: [], running: 0, rev: 1, sources: { sessions: true, inbox: true, asking: false }, ...over })
const state = (over = {}, ui = {}) => cockpitState(NOW, { delegations: { on: true, waiting: 0, rev: 1 }, projects: { status: 'ok', data: data(over), error: null }, ui: { page: PAGE, projectView: 'tiles', projectPart: null, ...ui } })
const page = (s, c = recorder()) => mount(html`<${DelegationsPage} s=${s} c=${c} />`)

test('the tab stands after the briefing, only where a task has parts, and counts what waits for the person', () => {
  const on = state()
  const order = nav.pageOrder(on)
  assert.equal(order[order.indexOf('briefing') + 1], PAGE)
  assert.ok(!nav.pageOrder({ ...on, delegations: { on: false, waiting: 0, rev: 0 } }).includes(PAGE))
  assert.ok(!nav.pageOrder({ ...on, delegations: undefined }).includes(PAGE))
  assert.equal(nav.delegationsTabCount({ ...on, delegations: { on: true, waiting: 2, rev: 1 } }), 2)
  assert.equal(views.home.pageTitleOf(on, PAGE), 'Projects')
  assert.equal(text.TABLES.de.delegations.tab, 'Vorhaben')
})

test('a project shows its parts as tiles, each a button with its state in words', () => {
  const el = page(state({ cards: [card({ parts: [part('plan', 'done'), part('api', 'building', { agents: [agent('api: build it')] }), part('page', 'open', { waits_for: ['api'] }), part('x', 'decision', { shown: 'stuck' })] })] }))
  const tiles = el.$$('button.dlg-tile')
  assert.equal(tiles.length, 4)
  assert.ok(tiles[0].text().includes(en.state.done) && tiles[0].text().includes('Deliver plan'))
  assert.ok(tiles[1].text().includes(en.state.building) && tiles[1].text().includes('1 agent'))
  assert.ok(tiles[2].text().includes('waiting for api'))
  assert.ok(tiles[3].text().includes(en.state.stuck))
  assert.ok(el.$('.dlg-card').text().includes('1 of 3 done'))
})

test('a list that does not hold shows the sentence that says why', () => {
  const el = page(state({ cards: [card({ parts: [], total: 0, done: 0, problem: "plan: state 'finished' is none of open" })] }))
  assert.ok(el.text().includes("plan: state 'finished' is none of open"))
  assert.equal(el.$$('button.dlg-tile').length, 0)
})

test('tiles and flow show the same parts and states, the flow in columns with one line per need', () => {
  const said = el => el.$$('button.dlg-tile').map(x => x.text()).sort()
  const tiles = page(state({ cards: [flowing()] }))
  const flow = page(state({ cards: [flowing()] }, { projectView: 'flow' }))
  assert.deepEqual(said(tiles), said(flow))
  assert.equal(tiles.$$('.dlg-col').length, 0)
  assert.equal(flow.$$('.dlg-col').length, 3)
  assert.deepEqual(flow.$$('path[data-edge]').map(x => x.getAttribute('data-edge')), ['plan>api', 'api>page'])
  // without any need there is nothing to draw: the tiles stay
  assert.equal(page(state({}, { projectView: 'flow' })).$$('.dlg-col').length, 0)
})

test('the choice of view goes to the controller and is kept', () => {
  const kept = {}
  let ui = { projectView: 'tiles' }
  const c = delegationsActions({ get: () => ({ ui }), set: () => {}, setUi: x => { ui = { ...ui, ...x } }, save: (k, v) => { kept[k] = v }, read: null, problem: String })
  c.projectView('flow')
  assert.equal(ui.projectView, 'flow')
  assert.deepEqual(kept, { 'bridge-cockpit.projectView': 'flow' })
})

test('a part opens with state, needs, what comes after it, pull request, branch, check and agents', () => {
  const api = part('api', 'checking', { needs: ['plan'], after: ['page'], pr: 'acme/app#7', url: 'https://example.org/7', github: 'open', ci: 'running', branch: 'feat/api', checked: 'Kim ran it', agents: [agent('api: look at it')] })
  const c = recorder()
  const s = state({ cards: [card({ parts: [part('plan', 'done', { after: ['api'] }), api, part('page', 'open')] })] }, { projectPart: 'export/api' })
  const el = page(s, c)
  const panel = el.$('[role="dialog"]')
  for (const w of ['Deliver api', en.state.checking, 'Deliver plan', 'Deliver page', 'acme/app#7', en.github.open, en.ci.running, 'feat/api', 'Kim ran it', 'api: look at it']) assert.ok(panel.text().includes(w), w)
  assert.equal(panel.$('a').getAttribute('href'), 'https://example.org/7')
  assert.equal(el.$$('button.dlg-tile').filter(x => x.getAttribute('class').includes('is-picked')).length, 1)
  panel.$$('button.dlg-link')[0].click()
  assert.deepEqual(c.calls.at(-1), ['projectPart', 'export/plan'])
  // a part that is gone opens nothing
  assert.equal(page(state({}, { projectPart: 'export/gone' })).$('[role="dialog"]'), null)
})

test('what nobody could ask reads as unknown, never as fine', () => {
  const el = page(state({ cards: [card({ parts: [part('api', 'checking', { pr: 'acme/app#7', url: 'https://example.org/7' })] })] }, { projectPart: 'export/api' }))
  assert.ok(el.$('[role="dialog"]').text().includes(en.github.unknown))
  assert.ok(page(state({ sources: { sessions: false, inbox: false, asking: false } })).text().includes(en.noInbox))
})

test('agents without a part stand on the project, and what the scan cut off is counted', () => {
  const el = page(state({ cards: [card({ agents: [agent('look around')], running: 4, more_agents: 3 })], running: 4 }))
  assert.ok(el.$('.dlg-now').text().includes('look around') && el.$('.dlg-now').text().includes('3 more'))
  assert.equal(el.$$('button.dlg-tile').filter(x => x.text().includes('look around')).length, 0)
  assert.ok(page(state()).text().includes(en.noAgent))
})

test('contradictions are sentences with the parts in them', () => {
  const el = page(state({ cards: [card({ contradictions: [{ kind: 'no_question', parts: ['api', 'page'], red: ['api'], answered: ['page'] }, { kind: 'nobody', parts: ['api'] }] })] }))
  const rows = el.$$('.dlg-odd li').map(x => x.text())
  assert.equal(rows.length, 2)
  assert.ok(rows[0].includes('api, page') && rows[0].includes('Export for app') && rows[0].includes('no question is open') && rows[0].includes('api hangs on red CI') && rows[0].includes('answered the question about page'))
  assert.ok(rows[1].includes('no session'))
  assert.equal(page(state()).$('.dlg-odd'), null)
  for (const kind of ['no_question', 'still_open', 'merged', 'closed', 'nobody']) {
    for (const l of ['en', 'de']) for (const n of [1, 2]) assert.ok(text.TABLES[l].delegations.odd[kind](n).includes('{ids}'), `${l} ${kind}`)
  }
})

test('a decision is answered with the verbs that exist, one at a time', async () => {
  const c = recorder()
  const el = page(state({ questions: [ask(), ask({ key: 'inbox:b', id: 'b', summary: 'Second?' })] }), c)
  const box = el.$('.dlg-ask')
  assert.ok(box.text().includes('Merge the export?') && box.text().includes('Recommendation: yes.') && box.text().includes('1 of 2') && !box.text().includes('Second?'))
  box.button(en.yes).click()
  assert.deepEqual(c.calls.at(-1), ['projectAnswer', 'inbox:20261201-0900-merge-aaaa', 'yes', ''])
  box.button(en.more).click()
  assert.deepEqual(c.calls.at(-1), ['openItem', 'inbox:20261201-0900-merge-aaaa'])
})

test('a question that is no yes or no takes words, and what only the person can do gets no yes', () => {
  const words = page(state({ questions: [ask({ kind: 'question' })] })).$('.dlg-ask').$$('button').map(x => x.text())
  assert.ok(!words.includes(en.yes) && !words.includes(en.no) && words.includes(en.answer))
  const mine = page(state({ questions: [ask({ gate: 'only-you' })] })).$('.dlg-ask').$$('button').map(x => x.text())
  assert.ok(!mine.includes(en.yes) && mine.includes(en.answer))
})

test('the answers send do_it with the yes, or settle with the words, and read the page again', async () => {
  const sent = []
  const read = []
  const c = delegationsActions({ get: () => ({ ui: {} }), set: () => {}, setUi: () => {}, save: () => {}, problem: String,
    read: async q => { read.push(q); return { ok: true, data: data() } }, act: async (verb, args) => { sent.push([verb, args]); return { ok: true } } })
  const key = 'inbox:20261201-0900-merge-aaaa'
  await c.projectAnswer(key, 'yes', '')
  await c.projectAnswer(key, 'no', ' too early ')
  await c.projectAnswer(key, 'no', '')
  await c.projectAnswer(key, 'words', 'Take the second')
  await c.projectAnswer(key, 'words', '  ')
  assert.deepEqual(sent, [['do_it', { keys: [key], yes: true, was: 'open' }], ['settle', { keys: [key], outcome: 'not_doing', text: 'No: too early', was: 'open' }],
    ['settle', { keys: [key], outcome: 'not_doing', text: 'No', was: 'open' }], ['settle', { keys: [key], outcome: 'done', text: 'Take the second', was: 'open' }]])
  assert.deepEqual(read, new Array(4).fill({ fresh: true }))
})

test('sessions with agents and no task stand under their own heading', () => {
  const el = page(state({ loose: [{ id: 's2', name: 'tidy', project: 'app', tab: { ref: 'surface:2', name: 'tidy tab', workspace: 'Docs', state: 'working' }, running: 1, more_agents: 0, agents: [agent('sort the notes')] }] }))
  const box = el.$('.dlg-loose')
  assert.ok(box.text().includes(en.loose) && box.text().includes('tidy tab') && box.text().includes('Docs') && box.text().includes('sort the notes'))
})

test('nothing on the page belongs to what is built later', () => {
  const el = page(state({ questions: [ask()], cards: [card({ contradictions: [{ kind: 'nobody', parts: ['api'] }] })] }))
  for (const w of ['New project', 'Ask the coordinator']) assert.ok(!el.text().includes(w), w)
})

test('both languages have the same words', () => {
  const keys = (o, p = '') => Object.entries(o).flatMap(([k, v]) => (v && typeof v === 'object' ? keys(v, `${p}${k}.`) : [`${p}${k}`])).sort()
  assert.deepEqual(keys(text.TABLES.en.delegations), keys(text.TABLES.de.delegations))
})

test('the demo shows the page with invented data: every state, a question, a contradiction', async () => {
  const m = mock.createMockTransport({ lang: 'en', latency: 0 })
  const d = (await m.get('/api/delegations')).data
  assert.ok(d.ok && d.cards.length >= 2 && d.questions.length >= 1 && d.loose.length >= 1)
  const states = new Set(d.cards.flatMap(x => x.parts.map(p => p.shown)))
  for (const st of ['open', 'building', 'checking', 'decision', 'done', 'stuck']) assert.ok(states.has(st), st)
  assert.ok(d.cards.some(x => x.contradictions.length) && d.cards.some(x => x.edges.length))
})
