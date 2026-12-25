// SPDX-License-Identifier: MIT
// The page "Projects" (views/delegations.js), no npm dependencies.
//
//   node --test scripts/tests/bridge_cockpit_delegations.test.mjs
import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { pathToFileURL } from 'node:url'
import { WEB, cockpitState, loadCockpit, mount, recorder, redraw, settle, waitFor } from './cockpit_render.mjs'

// a second click soon after the first is ignored: a test that means two clicks lets the clock go on between them
const realNow = Date.now
let ahead = 0
Date.now = () => realNow() + ahead
const later = (ms = 900) => { ahead += ms }

const { html, views, text, mock, logic } = await loadCockpit()
const { DelegationsPage, delegationsActions, lanes } = views.delegations
const nav = views.nav
const PAGE = '@delegations'
const NOW = Date.parse('2026-12-01T12:00:00Z')
const en = text.TABLES.en.delegations

const agent = (description, id = description) => ({ id, type: 'general-purpose', description, since_ms: NOW - 180000, background: false })
const part = (id, state = 'open', over = {}) => ({ id, what: `Deliver ${id}`, state, shown: state, needs: [], after: [], waits_for: [], column: 0, github: null, ci: null, asks: false, held: null, agents: [], answer: null, ...over })
const card = over => ({ key: 'tasks/export', slug: 'export', stream: false, title: 'Export for app', problem: null, done: 1, total: 3, edges: [], agents: [], running: 0, more_agents: 0, tab: null, at_work: false, asks: 0, contradictions: [],
  parts: [part('plan', 'done'), part('api', 'building', { needs: ['plan'], column: 1 }), part('page', 'open', { needs: ['api'], waits_for: ['api'], column: 2 })], ...over })
const flowing = over => card({ edges: [['plan', 'api'], ['api', 'page']], ...over })
const ask = over => ({ key: 'inbox:20261201-0900-merge-aaaa', id: '20261201-0900-merge-aaaa', kind: 'decision', gate: 'your-yes', urgency: 'today', summary: 'Merge the export?', detail: 'Recommendation: yes.', task: 'export', title: 'Export for app', part: 'api', yes: { do: 'start' }, ...over })
const data = over => ({ cards: [card()], questions: [], loose: [], running: 0, rev: 1, sources: { sessions: true, inbox: true, asking: false }, ...over })
const state = (over = {}, ui = {}) => cockpitState(NOW, { delegations: { on: true, waiting: 0, rev: 1 }, projects: { status: 'ok', data: data(over), error: null }, ui: { page: PAGE, projectView: 'tiles', projectPart: null, ...ui } })
// an open part is drawn, read and put away before its drawer reaches for the focus, which this DOM has none of
const page = (s, c = recorder()) => {
  const el = mount(html`<${DelegationsPage} s=${s} c=${c} />`)
  if (s.ui.projectPart) queueMicrotask(() => redraw(el, null))
  return el
}
const typedIn = el => { const f = el.$('.dlg-say input'); return f.value ?? f.getAttribute('value') }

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
  const s = state({ cards: [card({ parts: [part('plan', 'done', { after: ['api'] }), api, part('page', 'open')] })] }, { projectPart: 'tasks/export/api' })
  const el = page(s, c)
  const panel = el.$('[role="dialog"]')
  for (const w of ['Deliver api', en.state.checking, 'Deliver plan', 'Deliver page', 'acme/app#7', en.github.open, en.ci.running, 'feat/api', 'Kim ran it', 'api: look at it']) assert.ok(panel.text().includes(w), w)
  assert.equal(panel.$('a').getAttribute('href'), 'https://example.org/7')
  assert.equal(el.$$('button.dlg-tile').filter(x => x.getAttribute('class').includes('is-picked')).length, 1)
  panel.$$('button.dlg-link')[0].click()
  assert.deepEqual(c.calls.at(-1), ['projectPart', 'tasks/export/plan'])
  // a part that is gone opens nothing
  assert.equal(page(state({}, { projectPart: 'tasks/export/gone' })).$('[role="dialog"]'), null)
})

test('what nobody could ask reads as unknown, never as fine', () => {
  const el = page(state({ cards: [card({ parts: [part('api', 'checking', { pr: 'acme/app#7', url: 'https://example.org/7' })] })] }, { projectPart: 'tasks/export/api' }))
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
  const el = page(state({ cards: [card({ contradictions: [{ kind: 'no_question', parts: ['api', 'page'], red: ['api'] }, { kind: 'nobody', parts: ['api'] }] })] }))
  const rows = el.$$('.dlg-odd li').map(x => x.text())
  assert.equal(rows.length, 2)
  assert.ok(rows[0].includes('api, page') && rows[0].includes('Export for app') && rows[0].includes('no question is open') && rows[0].includes('api hangs on red CI'))
  assert.ok(rows[1].includes('no session'))
  assert.equal(page(state()).$('.dlg-odd'), null)
  for (const kind of ['no_question', 'asked_again', 'still_open', 'merged', 'closed', 'nobody']) {
    for (const l of ['en', 'de']) for (const n of [1, 2]) assert.ok(text.TABLES[l].delegations.odd[kind](n).includes('{ids}'), `${l} ${kind}`)
  }
})

test('a decision is answered with the verbs that exist, one at a time', async () => {
  const c = recorder()
  const el = page(state({ questions: [ask(), ask({ key: 'inbox:b', id: 'b', summary: 'Second?' })] }), c)
  const box = el.$('.dlg-ask')
  assert.ok(box.text().includes('Merge the export?') && box.text().includes('Recommendation: yes.') && box.text().includes('1 of 2') && !box.text().includes('Second?'))
  box.button(en.more).click()
  assert.deepEqual(c.calls.at(-1), ['openItem', 'inbox:20261201-0900-merge-aaaa'])
  box.button(en.yes).click()
  assert.deepEqual(c.calls.at(-1), ['projectAnswer', ask(), 'yes', ''])
})

test('a question that is no yes or no takes words, and what only the person can do gets no yes', () => {
  const words = page(state({ questions: [ask({ kind: 'question', yes: null })] })).$('.dlg-ask').$$('button').map(x => x.text())
  assert.ok(!words.includes(en.yes) && !words.includes(en.no) && words.includes(en.answer))
  const mine = page(state({ questions: [ask({ gate: 'only-you', yes: null })] })).$('.dlg-ask').$$('button').map(x => x.text())
  assert.ok(!mine.includes(en.yes) && mine.includes(en.answer))
})

test('the answers send do_it with what the page said, or settle with the words, and read the page again', async () => {
  const sent = []
  const read = []
  const undone = []
  let res = { ok: true, yes_did: 'approve', undo: [{ title: 'x', undo: { verb: 'inbox_reopen', args: { id: 'a' } } }] }
  const c = delegationsActions({ set: () => {}, setUi: () => {}, save: () => {}, problem: String, undo: async u => { undone.push(u); return { ok: true } },
    read: async q => { read.push(q); return { ok: true, data: data() } }, act: async (verb, args) => { sent.push([verb, args]); return res } })
  const q = ask()
  assert.deepEqual(await c.projectAnswer(q, 'yes', ''), { ok: true, undo: [{ verb: 'inbox_reopen', args: { id: 'a' } }], did: 'approve', note: '' })
  await c.projectAnswer(q, 'no', ' too early ')
  await c.projectAnswer(q, 'no', '')
  await c.projectAnswer(q, 'words', 'Take the second')
  await c.projectAnswer(q, 'words', '  ')
  const keys = [q.key]
  assert.deepEqual(sent, [['do_it', { keys, yes: true, said: 'start', was: 'open' }], ['settle', { keys, outcome: 'not_doing', text: 'No: too early', was: 'open', unanswered: true }],
    ['settle', { keys, outcome: 'not_doing', text: 'No', was: 'open', unanswered: true }], ['settle', { keys, outcome: 'done', text: 'Take the second', was: 'open', unanswered: true }]])
  await c.projectAnswer(ask({ yes: { do: 'run', command: 'x', saw: '0123456789abcdef' } }), 'yes', '')
  assert.deepEqual(sent.pop()[1], { keys, yes: true, said: 'run', saw: '0123456789abcdef', was: 'open' })
  read.pop()
  assert.deepEqual(read, new Array(4).fill({ fresh: true }))
  assert.equal(await c.projectUndo([{ verb: 'inbox_reopen', args: { id: 'a' } }]), true)
  assert.equal(undone.length, 1)
  res = null                                    // refused: nothing was answered
  assert.equal((await c.projectAnswer(q, 'yes', '')).ok, false)
  res = { ok: false, note: 'no agent', undo: [{ undo: { verb: 'inbox_reopen', args: { id: 'a' } } }] }     // the yes went in, the start failed
  assert.deepEqual([(await c.projectAnswer(q, 'yes', '')).ok, (await c.projectAnswer(q, 'yes', '')).note], [true, 'no agent'])
})

// ---------------------------------------------------------------- one click answers one question, and it stays

const B = ask({ key: 'inbox:b', id: 'b', summary: 'Ship the page?' })
const C = ask({ key: 'inbox:c', id: 'c', summary: 'Rename the button?' })
/** The page over a controller whose answers the test counts; `show` draws it with other questions, as a live update does */
function asking(list, answer = async () => ({ ok: true, undo: [{ verb: 'inbox_reopen' }], did: 'start', note: '' })) {
  const calls = []
  const c = new Proxy({}, { get: (_, name) => (name === 'projectAnswer' ? async (...a) => { calls.push([a[0].key, a[1], a[2]]); return answer(...a) }
    : name === 'projectUndo' ? async u => { calls.push(['undo', u]); return true } : () => {}) })
  const draw = (questions, inbox = true) => html`<${DelegationsPage} s=${state({ questions, sources: { sessions: true, inbox, asking: false } })} c=${c} />`
  const el = mount(draw(list))
  return { el, calls, show: async (questions, inbox) => { redraw(el, draw(questions, inbox)); await settle() }, box: () => el.$('.dlg-ask'), type: v => { const f = el.$('.dlg-say input'); f.value = v; f.dispatch('input') } }
}

test('a second click on Yes answers nothing, whatever came in meanwhile', async () => {
  const x = asking([ask(), B, C])
  const yes = x.box().button(en.yes)
  yes.click()
  yes.click()                                   // before the page was drawn again
  await settle()
  await x.show([B, C])                          // the answered one left the list
  assert.ok(!x.box().button(en.yes), 'no Yes stands where the first one was')
  assert.ok(x.box().text().includes('Merge the export?') && !x.box().text().includes('Ship the page?'))
  assert.ok(x.box().text().includes(`${en.answered} ${en.yes}`) && x.box().text().includes(en.did.start) && x.box().text().includes('2 more'))
  assert.deepEqual(x.calls, [['inbox:20261201-0900-merge-aaaa', 'yes', '']])
  const last = x.box().$$('.btn-row button').at(-1)
  assert.equal(last.text(), en.next)            // at the far right, never the first of the row
  last.click()
  await settle()
  assert.ok(x.box().text().includes('Ship the page?') && x.box().button(en.yes))
})

test('an answer is taken back from its place, and a refused one asks again', async () => {
  const x = asking([ask()])
  x.box().button(en.yes).click()
  await settle()
  await x.show([])
  x.box().button(en.undo).click()
  await x.show([ask()])
  assert.deepEqual(x.calls.at(-1), ['undo', [{ verb: 'inbox_reopen' }]])
  assert.ok(x.box().button(en.yes))
  const no = asking([ask()], async () => ({ ok: false }))
  no.box().button(en.yes).click()
  await settle()
  assert.ok(no.box().button(en.yes) && !no.box().text().includes(en.answered))
})

// ---------------------------------------------------------------- through the page's own way to the server

/** The real `act` and `reply` of app.js, which mounts the whole page and so is not imported, over the real api.js and a
 *  server whose answers the test gives: {posts, notes, ctl} */
async function throughApp(answer) {
  const { createApi } = await import(pathToFileURL(path.join(WEB, 'api.js')).href)
  const source = fs.readFileSync(path.join(WEB, 'app.js'), 'utf8')
  const code = source.slice(source.indexOf('const refusals = new WeakMap()'), source.indexOf('/** Mark `key` busy'))
  const spread = source.match(/\.\.\.delegationsActions\((\{.*\})\),\n/)[1]
  const posts = []
  const notes = []
  const was = globalThis.fetch
  globalThis.fetch = async (url, init) => {
    if (init?.method === 'POST') posts.push(JSON.parse(init.body))
    const [status, body] = init?.method === 'POST' ? answer(posts.at(-1)) : [200, { ok: true, ...data() }]
    return { ok: status < 400, status, statusText: '', json: async () => body }
  }
  const store = { value: { ui: { busy: {} } }, get() { return this.value }, set(fn) { this.value = fn(this.value) } }
  const setUi = x => store.set(s => ({ ...s, ui: { ...s.ui, ...(typeof x === 'function' ? x(s.ui) : x) } }))
  const deps = { ...logic, api: createApi(), store: { get: () => store.get(), set: f => store.set(f) }, setUi, T: text.T, pushNote: n => notes.push(n), failNote: r => notes.push(r), applyState: () => {}, save: () => {},
    rowIndex: () => new Map(), ctl: { undo: async () => true }, withBusy: (key, verb, fn) => fn(), delegationsActions }
  const ctl = new Function(...Object.keys(deps), `${code}\nreturn delegationsActions(${spread})`)(...Object.values(deps))
  return { posts, notes, ctl, done: () => { globalThis.fetch = was } }
}

test('a yes whose agent could not be started says so with the reason and an Undo, through the real act and api', async () => {
  const x = await throughApp(() => [200, { ok: false, verb: 'do_it', note: 'Yes given: Merge · Start failed (Do it): no terminal', yes_did: 'failed', yes_failed: 'no terminal', steps: [], settled: [],
    undo: [{ title: 'Merge', kind: 'inbox', undo: { verb: 'inbox_reopen', args: { id: 'a' } } }] }])
  try {
    const shown = asking([ask()], (...a) => x.ctl.projectAnswer(...a))
    shown.box().button(en.yes).click()
    await waitFor(() => shown.box().button(en.undo))
    await shown.show([])
    const said = shown.box().text()
    assert.ok(said.includes(`${en.answered} ${en.yes}`) && said.includes(`${en.did.failed} no terminal`) && !said.includes(en.gone), said)
    assert.equal(x.posts.length, 1)
    assert.deepEqual(x.notes, [], 'the card says it, no second message')
  } finally { x.done() }
})

test('a refused answer leaves the question open and says why, through the real act and api', async () => {
  const x = await throughApp(() => [409, { ok: false, error: { code: 'command_moved', message: 'm', field: null } }])
  try {
    const now = ask({ yes: { do: 'run', command: 'python3 y.py', saw: '0123456789abcdef' } })
    const shown = asking([ask({ yes: { do: 'run', command: 'python3 x.py', saw: 'fedcba9876543210' } })], (...a) => x.ctl.projectAnswer(...a))
    shown.box().button(en.yes).click()
    await waitFor(() => x.notes.length)
    await shown.show([now])
    assert.equal(x.posts[0].args.saw, 'fedcba9876543210')
    assert.ok(shown.box().button(en.yes) && shown.box().text().includes('python3 y.py'))
    assert.equal(x.notes[0].text, text.TABLES.en.errors.command_moved)
  } finally { x.done() }
})

test('a result that comes late never takes the focus out of the next answer', async () => {
  const proto = Object.getPrototypeOf(document.createElement('div'))
  let active = null
  let root = null
  Object.defineProperty(document, 'activeElement', { configurable: true, get: () => (active && root?.contains(active) ? active : document.body) })
  proto.focus = function focus() { active = this }
  proto.querySelector = function querySelector(q) { return this.$(q) }
  try {
    let finish
    const x = asking([ask(), B], () => new Promise(r => { finish = r }))
    root = x.el
    x.box().button(en.yes).click()
    await settle()
    assert.equal(active, x.el.$('[data-line]'))           // with the click the focus goes to what the card says
    x.box().button(en.next).click()
    await settle()
    x.box().button(en.answer).click()
    await settle()
    const field = x.el.$('.dlg-say input')
    assert.equal(active, field)
    finish({ ok: true, undo: [], did: 'start', note: '' })
    await settle()
    assert.equal(active, field)
    // and where the result takes away what has the focus, it stays in the card
    x.el.$('.dlg-say').dispatch('submit')
    x.box().button(en.cancel)?.click()
    await settle()
    finish({ ok: false })
    await settle()
    assert.ok(x.box().contains(active) && root.contains(active))
  } finally {
    delete document.activeElement
    delete proto.focus
    delete proto.querySelector
  }
})

test('the second click of a double click neither closes the field nor skips a question', async () => {
  const x = asking([ask(), B, C])
  for (const word of [en.no, en.answer]) {
    x.box().button(word).click()
    await settle()
    later(600)
    x.box().button(word).click()
    await settle()
    assert.ok(x.el.$('.dlg-say'), word)
  }
  later()
  x.box().button(en.answer).click()                       // a click of its own still closes it
  await settle()
  assert.equal(x.el.$('.dlg-say'), null)
  x.box().button(en.next).click()
  await settle()
  later(600)
  x.box().button(en.next).click()
  await settle()
  assert.ok(x.box().text().includes('Ship the page?'))
})

test('a question asked again after the answer shows the answer beside it', () => {
  const said = answer => page(state({ cards: [card({ contradictions: [{ kind: 'asked_again', parts: ['api'], answer }] })] })).$('.dlg-odd li').text()
  assert.ok(said({ how: 'drop', text: 'No: too early' }).endsWith('Your answer was: No: too early'))
  assert.ok(said({ how: 'drop', text: '' }).endsWith(`: ${en.no}`) && said({ how: 'approve', text: '' }).endsWith(`: ${en.yes}`))
  assert.ok(said({ how: 'close', text: '' }).endsWith(en.closed) && said({ how: 'approve', text: '' }).includes('asked again after your answer'))
})

test('a yes taken back says that the agent it started keeps running, and only then', async () => {
  for (const did of ['start', 'approve', 'failed']) {
    const x = asking([ask()], async () => ({ ok: true, undo: [{ verb: 'inbox_reopen' }], did, note: '' }))
    x.box().button(en.yes).click()
    await settle()
    x.box().button(en.undo).click()
    await settle()
    assert.ok(x.box().button(en.yes))
    assert.equal(x.box().text().includes(en.runs), did === 'start', did)
  }
})

test('a part whose question is answered says so instead of waiting for the person', () => {
  for (const [answer, words] of Object.entries(en.given)) {
    const el = page(state({ cards: [card({ parts: [part('api', 'decision', { shown: 'answered', answer })] })] }))
    const tile = el.$('button.dlg-tile').text()
    assert.ok(tile.includes(en.state.answered) && tile.includes(words) && !tile.includes(en.state.decision), tile)
    assert.ok(el.$('.dlg-bar .is-answered') && !el.$('.dlg-bar .is-decision'))
  }
})

test('a live update changes the count, never the question or what is being typed', async () => {
  const x = asking([ask(), B])
  x.box().button(en.answer).click()
  await settle()
  const field = x.el.$('.dlg-say input')
  x.type('Take the second')
  await x.show([C, B, ask()])                   // an urgent one went to the front
  assert.ok(x.box().text().includes('Merge the export?') && x.box().text().includes('3 of 3') && !x.box().text().includes('Rename'))
  assert.equal(x.el.$('.dlg-say input'), field)
  assert.equal(typedIn(x.el), 'Take the second')
  x.box().button(en.next).click()
  await settle()
  assert.ok(x.box().text().includes('Rename the button?') && !x.el.$('.dlg-say'))
  later()
  x.box().button(en.next).click()
  await settle()
  later()
  x.box().button(en.next).click()
  await settle()
  assert.ok(x.box().text().includes('Merge the export?'))
  assert.equal(typedIn(x.el), 'Take the second')
  x.el.$('.dlg-say').dispatch('submit')
  await settle()
  assert.deepEqual(x.calls, [['inbox:20261201-0900-merge-aaaa', 'words', 'Take the second']])
})

test('a question settled elsewhere says so in its place and keeps what was typed; a silent inbox settles nothing', async () => {
  const x = asking([ask(), B])
  x.box().button(en.answer).click()
  await settle()
  x.type('Take the second')
  await x.show([], false)
  assert.ok(x.box().button(en.yes) && typedIn(x.el) === 'Take the second')
  await x.show([B])
  assert.ok(x.box().text().includes(en.gone) && x.box().text().includes('Merge the export?') && x.box().text().includes('Take the second') && !x.box().button(en.yes))
  await x.show([ask(), B])                      // and back again
  assert.ok(x.box().button(en.yes))
})

test('Escape in the field closes it, keeps the text and goes no further', async () => {
  const x = asking([ask()])
  x.box().button(en.answer).click()
  await settle()
  x.type('Take the second')
  let further = 0
  x.el.addEventListener('keydown', () => { further++ })
  x.el.$('.dlg-say input').dispatch('keydown', { key: 'Escape' })
  await settle()
  assert.equal(x.el.$('.dlg-say'), null)
  assert.equal(further, 0)
  later()
  x.box().button(en.answer).click()
  await settle()
  assert.equal(typedIn(x.el), 'Take the second')
})

test('what the Yes does stands under the buttons', () => {
  const said = yes => page(state({ questions: [ask({ yes })] })).$('.dlg-does').text()
  assert.equal(said({ do: 'start' }), en.does.start)
  assert.equal(said({ do: 'approve', why: 'works' }), en.does.works)
  assert.equal(said({ do: 'approve', why: 'no_driver' }), en.does.no_driver)
  assert.equal(said({ do: 'run', command: 'python3 scripts/merge.py --pr 7' }), `${en.does.run} python3 scripts/merge.py --pr 7`)
})

test('a part that waits for the person keeps saying so, with its red CI and its put-off question beside it', () => {
  const tile = over => page(state({ cards: [card({ parts: [part('api', 'decision', over)] })] })).$('button.dlg-tile').text()
  const red = tile({ github: 'open', ci: 'failing' })
  assert.ok(red.includes(en.state.decision) && red.includes(en.ci.failing) && !red.includes(en.state.stuck))
  assert.ok(tile({ held: { state: 'deferred', until: '2026-12-20' } }).includes('put off until'))
  assert.ok(tile({ held: { state: 'waiting', until: null } }).includes(en.held.waits))
})

test('a line that skips a column gets a free slot in it', () => {
  const p = (id, column) => part(id, 'open', { column })
  const list = [p('a', 0), p('b', 1), p('c', 2), p('d', 3), p('e', 1)]
  const { cols, ways } = lanes(list, [['a', 'b'], ['b', 'c'], ['c', 'd'], ['a', 'd'], ['a', 'e']])
  assert.deepEqual(ways['a>d'], ['a', 'a@1', 'a@2', 'd'])
  assert.deepEqual(cols.map(x => x.map(n => n.id ?? n.slot).sort()), [['a'], ['a@1', 'b', 'e'], ['a@2', 'c'], ['d']])
  const el = page(state({ cards: [card({ parts: list, edges: [['a', 'b'], ['b', 'c'], ['c', 'd'], ['a', 'd'], ['a', 'e']] })] }, { projectView: 'flow' }))
  assert.equal(el.$$('[data-slot]').length, 2)
})

test('foreign text is isolated, a task and a stream of one name are told apart, the header counts who works', () => {
  const title = '\u05D0\u05D1\u05D2 (1)'
  const el = page(state({ questions: [ask({ title, summary: title })], cards: [card({ title, at_work: true }), card({ key: 'streams/export', stream: true })] }, { projectPart: 'streams/export/api' }))
  assert.ok(el.$$('bdi').filter(x => x.text() === title).length >= 3)
  assert.equal(el.$$('button.dlg-tile').filter(x => x.getAttribute('class').includes('is-picked')).length, 1)
  assert.equal(new Set(el.$$('.dlg-card h3').map(x => x.getAttribute('id'))).size, 2)
  assert.ok(el.$('.dlg-top').text().includes('2 projects, 1 at work'))
})

test('sessions with agents and no task stand under their own heading', () => {
  const el = page(state({ loose: [{ id: 's2', name: 'tidy', project: 'app', tab: { ref: 'surface:2', name: 'tidy tab', workspace: 'Docs', state: 'working' }, running: 1, more_agents: 0, agents: [agent('sort the notes')] }] }))
  const box = el.$('.dlg-loose')
  assert.ok(box.text().includes(en.loose) && box.text().includes('tidy tab') && box.text().includes('Docs') && box.text().includes('sort the notes'))
})

test('nothing on the page belongs to what is built later', () => {
  const el = page(state({ questions: [ask()], cards: [card({ contradictions: [{ kind: 'nobody', parts: ['api'] }] })] }))
  for (const w of ['Ask the coordinator']) assert.ok(!el.text().includes(w), w)
})

test('with a listener the line under Yes says that the coordinator is told, and no more', () => {
  assert.equal(page(state({ questions: [ask({ yes: { do: 'approve', why: 'listens' } })] })).$('.dlg-does').text(), 'Yes approves it. The coordinator is told.')
  assert.equal(page(state({ questions: [ask({ yes: { do: 'approve', why: 'works' } })] })).$('.dlg-does').text(), en.does.works)
})

test('after the answer it waits for the coordinator until the listener reported it', async () => {
  const c = new Proxy({}, { get: (_, name) => (name === 'projectAnswer' ? async () => ({ ok: true, undo: [{ verb: 'inbox_reopen' }], did: 'approve', note: '' }) : () => {}) })
  const draw = over => html`<${DelegationsPage} s=${state(over)} c=${c} />`
  const el = mount(draw({ questions: [ask()] }))
  el.$('.dlg-ask').button(en.yes).click()
  await waitFor(() => el.$('.dlg-ask').button(en.undo))
  const said = async answers => { redraw(el, draw({ questions: [], answers })); await settle(); return el.$('.dlg-told')?.text() ?? null }
  assert.equal(await said([]), null)
  assert.equal(await said(undefined), null)
  assert.equal(await said([{ id: ask().id, card: 'tasks/export', told: false }]), en.waits)
  assert.equal(await said([{ id: ask().id, card: 'tasks/export', told: true }]), en.told)
  assert.ok(el.$('.dlg-ask').button(en.undo))
})

test('a question asked again after an answer was taken back says whether the coordinator heard of that', () => {
  for (const back of ['waits', 'told']) assert.equal(page(state({ questions: [ask({ back })] })).$('.dlg-runs').text(), en.back[back])
  assert.equal(page(state({ questions: [ask({ back: null })] })).$('.dlg-runs'), null)
})

test('where nobody is there a click starts the coordinator, once', async () => {
  const calls = []
  let finish
  const c = new Proxy({}, { get: (_, name) => (name === 'projectCoordinator' ? slug => { calls.push(slug); return new Promise(r => { finish = r }) } : () => {}) })
  const mine = { card: 'tasks/export', mine: true }
  const el = page(state({ cards: [card({ start: true })], questions: [ask(mine)] }), c)
  assert.ok(el.$('.dlg-card').button(en.startCoordinator) && el.$('.dlg-ask').text().includes(en.noCoordinator))
  assert.deepEqual(calls, [])
  const button = el.$('.dlg-ask').button(en.startCoordinator)
  button.click()
  button.click()
  await settle()
  assert.deepEqual(calls, ['export'])
  finish(true)
  assert.equal(page(state({ questions: [ask(mine)] })).$('.dlg-start'), null)
  assert.equal(page(state({ cards: [card({ start: true })], questions: [ask({ card: 'tasks/export', mine: false })] })).$('.dlg-ask').button(en.startCoordinator), null)
})

test('the start goes to the server and the page is read again', async () => {
  const sent = []
  const acts = delegationsActions({ set: () => {}, setUi: () => {}, save: () => {}, undo: () => {}, problem: String,
    act: async (verb, args) => { sent.push([verb, args]); return { ok: true } }, read: async q => { sent.push(['read', q]); return { ok: true, data: data() } } })
  assert.equal(await acts.projectCoordinator('export'), true)
  assert.deepEqual(sent, [['coordinator_start', { slug: 'export' }], ['read', { fresh: true }]])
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

// ---------------------------------------------------------------- a new project, and a session that becomes one

// the drawer looks for the field to focus: the small DOM of cockpit_render.mjs gets that much, for these tests
function focusable(el) {
  let p = el
  while (p && !Object.hasOwn(p, 'getAttribute')) p = Object.getPrototypeOf(p)
  p.querySelector ??= function (sel) { try { return this.$(sel) } catch { return null } }
  p.querySelectorAll ??= function () { return [] }
  p.focus ??= () => {}
}
const isOff = b => !!b.disabled || b.hasAttribute('disabled')
const valueOf = f => f.value ?? f.getAttribute('value')
const launching = { driver: { caps: ['tabs', 'launch'] }, boot: { status: 'ok', error: null, version: '0.1.0', config: { areas: ['Demo', 'Ops'] }, scratch: null } }

/** The page over a small store with the real actions; `answer(verb, args)` is what the server says */
function forming(answer, over = {}, more = {}) {
  let s = { ...state(over), ...launching, ...more }
  s.ui = { ...s.ui, projectForm: null, projectDrafts: {}, projectMade: null, ...(more.ui ?? {}) }
  const sent = []
  const set = f => { s = f(s); redraw(el, draw()) }
  const setUi = x => set(v => ({ ...v, ui: { ...v.ui, ...(typeof x === 'function' ? x(v.ui) : x) } }))
  const acts = delegationsActions({ get: () => s, set, setUi, save: () => {}, undo: () => {}, problem: e => logic.errorText(e, text.T()),
    act: async (verb, args) => { sent.push([verb, args]); return answer(verb, args) }, read: async () => ({ ok: true, data: s.projects.data }) })
  const copied = []
  const c = new Proxy(acts, { get: (o, name) => (name === 'copy' ? x => { copied.push(x) } : name === 'loadDelegations' ? () => {} : o[name] ?? (() => {})) })
  const draw = () => html`<${DelegationsPage} s=${s} c=${c} />`
  const el = mount(draw())
  focusable(el)
  const form = () => el.$('.dlg-form')
  const type = (sel, v) => { const f = form().$(sel); f.value = v; f.dispatch('input') }
  return { el, sent, copied, form, type, set, get s() { return s }, c, submit: () => form().dispatch('submit') }
}
const areasOf = f => f.$('select')?.$$('option').map(o => o.text())
const picked = f => f.$('select')?.$$('option').find(o => o.selected === true || o.hasAttribute('selected'))?.text()

test('the button opens a form that says what always stays with the person', async () => {
  const x = forming(async () => null)
  x.el.button(en.form.open).click()
  assert.ok(x.form().text().includes(en.form.always))
  for (const l of ['en', 'de']) assert.ok(/deploy/i.test(text.TABLES[l].delegations.form.always) && /money|Geld/.test(text.TABLES[l].delegations.form.always) && /messages|Nachrichten/.test(text.TABLES[l].delegations.form.always) && /unless|wenn du sie/.test(text.TABLES[l].delegations.form.always))
  assert.equal(x.form().$$('textarea').length, 2)
  assert.ok(x.form().$('textarea').hasAttribute('data-autofocus'))
  assert.deepEqual(areasOf(x.form()), [en.form.noArea, 'Demo', 'Ops'])
  assert.equal(picked(x.form()), en.form.noArea)
  assert.ok(isOff(x.form().$('[data-u="project-create"]')), 'a goal is required')
  const inOps = forming(async () => null, {}, { ui: { area: 'ops' } })
  inOps.el.button(en.form.open).click()
  assert.equal(picked(inOps.form()), 'Ops')
})

test('the form sends what was typed, untouched, and an empty field not at all; a made project closes it', async () => {
  const x = forming(async () => ({ ok: true, project: { slug: 'export' } }))
  x.c.projectForm('new')
  x.type('textarea', ' Ship it\n---\n"now" ')
  x.submit()
  await waitFor(() => !x.form())
  const [verb, args] = x.sent[0]
  assert.equal(verb, 'project_new')
  assert.match(args.form, /^[A-Za-z0-9-]{8,64}$/)
  assert.deepEqual({ ...args, form: null }, { form: null, goal: ' Ship it\n---\n"now" ' })
  assert.deepEqual(x.s.ui.projectDrafts, {})
  x.c.projectForm('new')
  x.type('textarea', 'Another')
  x.form().$$('textarea')[1].value = ' merge when green\n'
  x.form().$$('textarea')[1].dispatch('input')
  x.submit()
  await waitFor(() => !x.form())
  assert.equal(x.sent[1][1].released, ' merge when green\n')
  assert.notEqual(x.sent[1][1].form, args.form, 'another form has another id')
})

test('a double click sends once; no answer keeps the form and sends the same id again', async () => {
  const answers = []
  const x = forming(() => new Promise(r => answers.push(r)))
  x.c.projectForm('new')
  x.type('textarea', 'Ship it')
  x.submit()
  x.submit()
  await settle()
  assert.equal(x.sent.length, 1)
  assert.ok(x.form().text().includes(en.form.sending))
  answers[0]({ refused: true, error: { code: 'network', message: 'x' } })
  await waitFor(() => x.form().text().includes(en.form.unsure))
  assert.equal(valueOf(x.form().$('textarea')), 'Ship it')
  x.submit()
  await settle()
  assert.equal(x.sent[1][1].form, x.sent[0][1].form)
  answers[1]({ ok: true, project: { slug: 'ship-it', again: true } })
  await waitFor(() => !x.form())
})

test('a failed start closes the form, a refusal keeps it with the reason', async () => {
  const failed = forming(async () => ({ ok: false, note: 'New project · Start failed: no window', project: { slug: 'export' } }))
  failed.c.projectForm('new')
  failed.type('textarea', 'Ship it')
  failed.submit()
  await waitFor(() => !failed.form())
  const cases = [[{ ok: false, note: 'The task was not created: disk full' }, 'disk full'], [{ refused: true, error: { code: 'driver_cannot', message: 'm' } }, en.form.noLaunch],
    [{ refused: true, error: { code: 'project_made', message: 'm' } }, text.TABLES.en.errors.project_made], [null, en.form.unsure]]
  for (const [answer, says] of cases) {
    const x = forming(async () => answer)
    x.c.projectForm('new')
    x.type('textarea', 'Ship it')
    x.submit()
    await waitFor(() => x.form().$('[role="alert"]'))
    assert.ok(x.form().$('[role="alert"]').text().includes(says), says)
    assert.equal(valueOf(x.form().$('textarea')), 'Ship it')
  }
})

test('what was typed outlives Escape and a live update; Cancel forgets it', () => {
  const x = forming(async () => null)
  x.c.projectForm('new')
  x.type('textarea', 'Half a thought')
  const id = x.s.ui.projectDrafts.new.id
  x.set(s => ({ ...s, projects: { ...s.projects, data: data({ cards: [], rev: 9 }) }, delegations: { on: true, waiting: 0, rev: 9 } }))
  assert.equal(valueOf(x.form().$('textarea')), 'Half a thought')
  x.c.projectForm(null)
  assert.equal(x.form(), null)
  x.c.projectForm('new')
  assert.equal(valueOf(x.form().$('textarea')), 'Half a thought')
  assert.equal(x.s.ui.projectDrafts.new.id, id)
  x.form().button(en.cancel).click()
  assert.equal(x.form(), null)
  x.c.projectForm('new')
  assert.equal(x.s.ui.projectDrafts.new.goal, '')
  assert.notEqual(x.s.ui.projectDrafts.new.id, id)
})

test('the second click of a double click on the button does not close the form it opened', () => {
  const x = forming(async () => null)
  x.el.button(en.form.open).click()
  x.el.$('.overlay').click()
  assert.ok(x.form())
  later()
  x.el.$('.overlay').click()
  assert.equal(x.form(), null)
})

test('Escape on the page closes the form before anything else', () => {
  const source = fs.readFileSync(path.join(WEB, 'app.js'), 'utf8')
  assert.ok(source.indexOf('ctl.projectForm(null)') > 0 && source.indexOf('ctl.projectForm(null)') < source.indexOf('ctl.projectPart(null)'))
})

test('without a terminal that starts tabs the button is off and the reason stands beside it', () => {
  const x = forming(async () => null, {}, { driver: { caps: ['tabs', 'send'] } })
  assert.ok(isOff(x.el.button(en.form.open)))
  assert.ok(x.el.text().includes(en.form.noLaunch))
  assert.ok(!forming(async () => null).el.text().includes(en.form.noLaunch))
  x.c.projectForm('new')                        // open already when the terminal went away
  x.type('textarea', 'Ship it')
  assert.ok(isOff(x.form().$('[data-u="project-create"]')))
  x.submit()
  assert.deepEqual(x.sent, [])
})

test('the page is offered behind More where a project can be started, and to nobody else', () => {
  const off = { ...state(), ...launching, delegations: { on: false, waiting: 0, rev: 0 } }
  assert.ok(nav.pageOrder(off).includes(PAGE) && nav.morePages(off).has(PAGE))
  assert.ok(!nav.morePages({ ...off, delegations: { on: true, waiting: 0, rev: 0 } }).has(PAGE))
  assert.ok(!nav.pageOrder({ ...off, driver: { caps: ['tabs'] } }).includes(PAGE))
  assert.ok(!nav.pageOrder({ ...off, boot: { ...off.boot, config: { person: { pages: ['briefing'] } } } }).includes(PAGE))
})

test('a signed-in person sees neither button', () => {
  const x = forming(async () => null, { loose: [LOOSE] }, { boot: { ...launching.boot, config: { person: { pages: [], verbs: [] } } }, ui: { projectForm: 'new' } })
  assert.ok(!x.el.text().includes(en.form.open) && !x.el.text().includes(en.form.fromSession) && !x.form())
})

const UNSPLIT = { parts: [], total: 0, done: 0, edges: [] }
test('a project not split yet says who is on it, and offers the start with what failed', () => {
  const c = recorder()
  const nobody = page(state({ cards: [card({ ...UNSPLIT, unsplit: 'nobody', start: true, failed: 'no window to open it in' })] }), c).$('.dlg-card')
  assert.ok(nobody.text().includes(en.unsplit.nobody) && nobody.text().includes(`${en.startFailed} no window to open it in`))
  assert.ok(!nobody.text().includes('0 of 0'))
  nobody.button(en.startCoordinator).click()
  assert.deepEqual(c.calls.at(-1), ['projectCoordinator', 'export'])
  const cannot = page(state({ cards: [card({ ...UNSPLIT, unsplit: 'nobody', start: false })] })).$('.dlg-card')
  assert.ok(cannot.text().includes(en.unsplit.nobody) && !cannot.button(en.startCoordinator))
  const busy = page(state({ cards: [card({ ...UNSPLIT, unsplit: 'splitting' })] })).$('.dlg-card')
  assert.ok(busy.text().includes(en.unsplit.splitting) && !busy.button(en.startCoordinator))
})

const LOOSE = { id: 's2', sid: '00000000-0000-4000-8000-000000000002', name: 'tidy', project: 'app', tab: { ref: 'surface:2', name: 'tidy the notes', workspace: 'demo', state: 'working' }, running: 1, more_agents: 0, agents: [agent('sort')] }
test('a session becomes a project with the same form, its name and its area filled in, also without a driver', async () => {
  const x = forming(async () => ({ ok: true, project: { slug: 'tidy-the-notes' } }), { loose: [LOOSE] }, { driver: { caps: ['tabs'] } })
  x.el.$('.dlg-loose').button(en.form.fromSession).click()
  assert.equal(valueOf(x.form().$('input')), 'tidy the notes')
  assert.equal(picked(x.form()), 'Demo')
  assert.ok(x.form().text().includes(en.form.sessionSub))
  x.type('textarea', 'Tidy them')
  x.submit()
  await waitFor(() => !x.form())
  assert.deepEqual({ ...x.sent[0][1], form: null }, { form: null, goal: 'Tidy them', name: 'tidy the notes', area: 'Demo', session: LOOSE.sid })
  assert.equal(x.sent.length, 1, 'nothing else is sent, no word into the tab')
})

test('a session that does not know of its project yet: one sentence to copy, made of the path alone', () => {
  const x = forming(async () => null, { cards: [card({ ...UNSPLIT, title: 'Hostile title', unsplit: 'unaware' })] })
  const box = x.el.$('.dlg-card')
  assert.ok(box.text().includes(en.unsplit.unaware) && !box.button(en.startCoordinator))
  box.button(en.unsplit.copy).click()
  assert.deepEqual(x.copied, [en.unsplit.say('work/tasks/export/STATUS.md')])
  assert.ok(!x.copied[0].includes('Hostile'))
})

test('a refused form says why in its place, through the real act and api', async () => {
  const x = await throughApp(() => [200, { ok: false, verb: 'project_new', note: 'New project: x · Start failed', project: { slug: 'x' }, steps: [], settled: [] }])
  try {
    x.ctl.projectForm('new')
    x.ctl.projectType('new', { goal: 'x' })
    assert.equal(await x.ctl.projectCreate('new'), true)
    assert.equal(x.posts[0].verb, 'project_new')
  } finally { x.done() }
})

test('the demo makes a project from the form', async () => {
  const m = mock.createMockTransport({ lang: 'en', latency: 0 })
  const made = await m.post('/api/action', { verb: 'project_new', args: { form: 'r-0000000000000000', goal: 'Ship the export\nsoon' } })
  assert.ok(made.data.project.slug)
  const again = await m.post('/api/action', { verb: 'project_new', args: { form: 'r-0000000000000000', goal: 'Ship the export\nsoon' } })
  assert.equal(again.data.project.slug, made.data.project.slug)
  const cards = (await m.get('/api/delegations')).data.cards.filter(x => x.unsplit)
  assert.deepEqual(cards.map(x => [x.title, x.unsplit]), [['Ship the export', 'splitting']])
})
