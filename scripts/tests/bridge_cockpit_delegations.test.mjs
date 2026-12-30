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
// the lines delegations.py sends with a card (lib/parts.py open_lines), worked out from the parts the test gives
const linesOf = (parts, questionOf = {}) => {
  const by = new Map(parts.map(p => [p.id, p]))
  const ground = id => by.get(id)?.state === 'done' || (by.get(id)?.state === 'decision' && !!by.get(id)?.checked)
  const waits = p => (p.shown === 'stuck' ? { on: 'ci', ci: 'failing' } : p.shown === 'ci_wait' ? { on: 'ci', ci: 'running' } : p.shown === 'answered' ? { on: null } : p.state === 'decision' ? { on: 'you', question: questionOf[p.id] ?? null }
    : (p.needs ?? []).some(n => by.has(n) && !ground(n)) ? { on: 'parts', parts: p.needs.filter(n => by.has(n) && !ground(n)).map(n => ({ id: n, what: by.get(n).what })) }
    : p.github === 'open' && ['running', 'failing'].includes(p.ci) ? { on: 'ci', ci: p.ci } : { on: null })
  return { done: parts.filter(p => p.state === 'done').length, total: parts.filter(p => p.state !== 'dropped').length,
    open: parts.filter(p => ['open', 'building', 'checking', 'decision'].includes(p.state)).map(p => ({ id: p.id, what: p.what, state: p.state, word: ['ci_wait', 'answered', 'stuck'].includes(p.shown) ? p.shown : p.state,
      who: (p.agents ?? []).map(a => ({ kind: 'agent', name: a.description })), waits: waits(p) })) }
}
const withLines = x => (x.lines ? x : { ...x, lines: linesOf(x.parts, x.questionOf) })
const card = over => withLines({ there: [], next_said: null, key: 'tasks/export', slug: 'export', stream: false, title: 'Export for app', problem: null, done: 1, total: 3, edges: [], agents: [], running: 0, more_agents: 0, tab: null, at_work: false, asks: 0, contradictions: [], band: 'now', quiet_since_ms: null, next: [], status: 'doing', close: null, start: false, go_on: null, next_said: null, tab_asks: false,
  parts: [part('plan', 'done'), part('api', 'building', { needs: ['plan'], column: 1 }), part('page', 'open', { needs: ['api'], waits_for: ['api'], column: 2 })], ...over })
const flowing = over => card({ edges: [['plan', 'api'], ['api', 'page']], ...over })
const ask = over => ({ key: 'inbox:20261201-0900-merge-aaaa', id: '20261201-0900-merge-aaaa', kind: 'decision', gate: 'your-yes', urgency: 'today', summary: 'Merge the export?', detail: 'Recommendation: yes.', task: 'export', title: 'Export for app', part: 'api', yes: { do: 'start' }, ...over })
const data = over => ({ cards: [card()], questions: [], seen: [], also: [], ended: [], beyond: null, running: 0, rev: 1, sources: { sessions: true, inbox: true, asking: false }, ...over })
const state = (over = {}, ui = {}) => cockpitState(NOW, { delegations: { on: true, waiting: 0, rev: 1 }, projects: { status: 'ok', data: data(over), error: null }, ui: { page: PAGE, projectView: 'tiles', projectPart: null, projectFinished: true, ...ui } })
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
  assert.equal(text.TABLES.de.delegations.tab, 'Projects')
})

test('a card leads with one line per open part: state, who works on it, what it waits for; done parts are counted', () => {
  const parts = [part('plan', 'done'), part('api', 'building', { agents: [agent('api: build it')] }), part('page', 'open', { needs: ['api'] }), part('copy', 'decision'),
    part('ship', 'decision', { shown: 'ci_wait', checked: 'Kim ran it', github: 'open', ci: 'running' }), part('old', 'dropped')]
  const lines = { ...linesOf(parts, { copy: 'Which tone, plain or warm?' }) }
  lines.open = lines.open.map(x => (x.id === 'page' ? { ...x, waits: { on: 'slot', slot: 'build acme/app', holds: false } } : x.id === 'api' ? { ...x, waits: { on: 'slot', slot: 'merge acme/app', holds: true } } : x))
  const el = page(state({ cards: [card({ parts, lines })] }))
  const rows = el.$$('button.dlg-pline')
  assert.deepEqual(rows.map(x => x.getAttribute('data-part')), ['api', 'page', 'copy', 'ship'], 'done and dropped parts are not listed')
  assert.ok(el.$('.dlg-card .dlg-count').text().includes('1 of 5 done'))
  const L = en.lines
  assert.ok(rows[0].text().includes('Deliver api') && rows[0].text().includes(L.state.building) && rows[0].text().includes('api: build it') && rows[0].text().includes(`${L.waits} ${L.nothing}, ${L.holds} merge acme/app`))
  assert.ok(rows[1].text().includes(`${L.who} ${L.nobody}`) && rows[1].text().includes(`${L.slot} build acme/app`) && !rows[1].text().includes(L.holds))
  assert.ok(rows[2].text().includes(L.state.decision) && rows[2].text().includes('Which tone, plain or warm?'))
  assert.ok(rows[3].text().includes(L.state.ci_wait) && rows[3].text().includes(L.ci))
  assert.equal(el.$$('button.dlg-tile').length, 0, 'the list view has no tiles')
  const waitsOn = page(state({ cards: [card()] })).$$('button.dlg-pline')[1]
  assert.ok(waitsOn.text().includes(`${L.waits} Deliver api`), 'a part it needs is named by what it delivers')
  rows[1].click()
})

test('a red CI on a decision reads as that, an unknown session as not known, and a done status with an open part says so', () => {
  const parts = [part('ship', 'decision', { shown: 'stuck', github: 'open', ci: 'failing' }), part('page', 'open')]
  const lines = { done: 0, total: 2, open: [{ id: 'ship', what: 'Deliver ship', state: 'decision', word: 'stuck', who: null, waits: { on: 'ci', ci: 'failing' } },
    { id: 'page', what: 'Deliver page', state: 'open', word: 'open', who: null, waits: { on: null } }] }
  const el = page(state({ cards: [card({ parts, lines, status: 'done', status_open: ['ship', 'page'] })] }))
  const [ship, pg] = el.$$('button.dlg-pline')
  assert.ok(ship.text().includes(en.lines.red) && !ship.text().includes(en.lines.state.decision) && ship.text().includes(en.state.stuck), ship.text())
  assert.ok(pg.text().includes(`${en.lines.who} ${en.lines.unknown}`) && !pg.text().includes(en.lines.nobody))
  assert.ok(el.$('[data-status-open]').text().includes('Deliver ship, Deliver page'))
  assert.equal(page(state({ cards: [card({ status_open: [] })] })).$('[data-status-open]'), null)
})

test('a part with an open question names it in its line, beside a red CI too', () => {
  const lines = { done: 0, total: 2, open: [{ id: 'api', what: 'Deliver api', state: 'building', word: 'stuck', who: [], waits: { on: 'ci', ci: 'failing', question: 'Which library?' } },
    { id: 'page', what: 'Deliver page', state: 'open', word: 'open', who: [], waits: { on: 'you', question: 'Start now?' } }] }
  const [api, pg] = page(state({ cards: [card({ lines })] })).$$('button.dlg-pline')
  assert.ok(api.text().includes(`${en.lines.waits} ${en.lines.red}, ${en.lines.andYou} “Which library?”`), api.text())
  assert.ok(pg.text().includes(`${en.lines.waits} ${en.lines.you} “Start now?”`), pg.text())
})

test('a question is added to what a part waits for, beside other parts and a slot', () => {
  const lines = { done: 0, total: 2, open: [{ id: 'page', what: 'Deliver page', state: 'open', word: 'open', who: [], waits: { on: 'parts', parts: [{ id: 'api', what: 'Deliver api' }], question: 'Start now?' } },
    { id: 'docs', what: 'Deliver docs', state: 'open', word: 'open', who: [], waits: { on: 'slot', slot: 'build acme/app', holds: false, question: 'Which slot?' } }] }
  const [pg, docs] = page(state({ cards: [card({ lines })] })).$$('button.dlg-pline')
  assert.ok(pg.text().includes(`${en.lines.waits} Deliver api, ${en.lines.andYou} “Start now?”`), pg.text())
  assert.ok(docs.text().includes(`${en.lines.slot} build acme/app, ${en.lines.andYou} “Which slot?”`), docs.text())
})

test('a session at work on the project stands where no agent names the part, and nothing open is said so', () => {
  const lines = { done: 2, total: 3, open: [{ id: 'api', what: 'Deliver api', state: 'building', word: 'building', who: [{ kind: 'session', name: 'tab 1' }], waits: { on: null } }] }
  assert.ok(page(state({ cards: [card({ lines })] })).$('button.dlg-pline').text().includes(`${en.lines.session} tab 1`))
  const none = page(state({ cards: [card({ lines: { done: 2, total: 2, open: [] } })] }))
  assert.ok(none.$('.dlg-count').text().includes(`2 of 2 done, ${en.lines.none}`) && !none.$('button.dlg-pline'))
})

test('a list that does not hold shows the sentence that says why', () => {
  const el = page(state({ cards: [card({ parts: [], total: 0, done: 0, problem: "plan: state 'finished' is none of open" })] }))
  assert.ok(el.text().includes("plan: state 'finished' is none of open"))
  assert.equal(el.$$('button.dlg-tile').length, 0)
})

test('the list shows the open parts, the flow every part in columns with one line per need', () => {
  const list = { parts: [part('plan', 'done'), ...card().parts.slice(1)] }
  const tiles = page(state({ cards: [flowing(list)] }))
  const flow = page(state({ cards: [flowing(list)] }, { projectView: 'flow' }))
  assert.deepEqual(tiles.$$('button[data-part]').map(x => x.getAttribute('data-part')), ['api', 'page'])
  assert.deepEqual(flow.$$('button[data-part]').map(x => x.getAttribute('data-part')).sort(), ['api', 'page', 'plan'])
  assert.ok(flow.$('.dlg-count').text().includes('1 of 3 done'))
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
  assert.equal(el.$$('button.dlg-pline').filter(x => x.getAttribute('class').includes('is-picked')).length, 1)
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
    const tile = el.$('button.dlg-pline').text()
    assert.ok(tile.includes(en.lines.state.answered) && tile.includes(words) && !tile.includes(en.lines.state.decision) && tile.includes(`${en.lines.waits} ${en.lines.nothing}`), tile)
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
  const tile = over => page(state({ cards: [card({ parts: [part('api', 'decision', over)] })] })).$('button.dlg-pline').text()
  const red = tile({ github: 'open', ci: 'failing' })
  assert.ok(red.includes(en.lines.state.decision) && red.includes(en.ci.failing) && !red.includes(en.state.stuck))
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

test('foreign text is isolated, a task and a stream of one name are told apart', () => {
  const title = '\u05D0\u05D1\u05D2 (1)'
  const el = page(state({ questions: [ask({ title, summary: title })], cards: [card({ title, at_work: true }), card({ key: 'streams/export', stream: true })] }, { projectPart: 'streams/export/api' }))
  assert.ok(el.$$('bdi').filter(x => x.text() === title).length >= 3)
  assert.equal(el.$$('button.dlg-pline').filter(x => x.getAttribute('class').includes('is-picked')).length, 1)
  assert.equal(new Set(el.$$('.dlg-card h4').map(x => x.getAttribute('id'))).size, 2)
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

test('the start beside a question asks too where the project has a note, and says why it was refused', async () => {
  const cards = [card({ start: true, next_said: 'Not before Friday', next: ['page'] })]
  const x = living({ cards, questions: [ask({ card: 'tasks/export', mine: true })] }, (verb, args, change) => {
    change({ cards: [{ ...cards[0], next_said: 'Never' }] })
    return { refused: true, error: { code: 'point_moved', message: 'x' } }
  })
  const box = () => x.el.$('.dlg-ask')
  await x.click(box().button(en.startCoordinator))
  assert.ok(!x.sent.length && ['“Not before Friday”', '“Deliver page”', en.go.sure].every(w => box().text().includes(w)))
  await x.live({ cards: [{ ...cards[0], next_said: 'On Friday' }] })
  assert.ok(!box().$('.dlg-sure'), 'other words ask anew')
  await x.click(box().button(en.startCoordinator))
  await x.click(box().button(en.go.start))
  assert.deepEqual(x.sent, [['coordinator_start', { slug: 'export', saw: 'On Friday' }]])
  await x.live({})
  assert.ok(box().text().includes(en.go.moved))
  // a row says it as well: the note came after the page was drawn
  const row = living({ cards: [RESTING('r')] }, () => ({ refused: true, error: { code: 'point_moved', message: 'x' } }))
  await row.click(row.row('tasks/r').button(en.goOn))
  assert.ok(row.row('tasks/r').text().includes(en.go.moved))
})

test('who is perhaps at it already is named, with the way to the tab', () => {
  const there = [{ id: 's1', name: 'session 1', tab: { ref: 'surface:4', name: 'by hand', workspace: 'W', state: 'working' } }, { id: 's2', name: 'no tab', tab: null }]
  const jumps = recorder()
  for (const one of [card({ there }), RESTING('r', { there }), card({ there, unsplit: 'maybe', parts: [], total: 0 })]) {
    const el = page(state({ cards: [one] }), jumps)
    assert.ok([en.there, 'by hand', 'no tab'].every(w => el.$('.dlg-there').text().includes(w)))
    assert.equal(el.$('.dlg-there').$$('[data-u="project-there-tab"]').length, 1)
  }
  assert.ok(page(state({ cards: [card({ there, unsplit: 'maybe', parts: [], total: 0 })] })).text().includes(en.unsplit.maybe))
  assert.equal(page(state()).$('.dlg-there'), null)
})

test('"Not here" takes a session off a project, says so in its place, and is taken back', async () => {
  const one = { id: 's1', sid: '00000000-0000-4000-8000-000000000001', name: 'session 1', tab: null }
  for (const make of [more => card({ key: 'tasks/r', slug: 'r', ...more }), more => RESTING('r', more)]) {
    const x = living({ cards: [make({ there: [one], start: false, go_on: null })] }, (verb, args, change) => {
      if (verb === 'session_unlink') { change({ cards: [make({ there: [], start: false, go_on: null })] }); return { ok: true, note: '', undo: [{ undo: { verb: 'session_unrefuse', args } }] } }
      change({ cards: [make({ there: [one], start: false, go_on: null })] })
      return { ok: true }
    })
    const line = () => x.row('tasks/r').$('.dlg-there')
    const button = line().button(en.notHere.button)
    assert.equal(button.getAttribute('aria-label'), 'Not here: session 1')
    later()
    button.click()
    button.click()
    await settle()
    await x.live({})
    assert.deepEqual(x.sent, [['session_unlink', { session: one.sid, slug: 'r' }]])
    assert.ok(line().text().includes(en.notHere.done('session 1')) && !line().text().includes(en.there))
    await x.click(line().button(en.undo))
    await x.live({})
    assert.deepEqual(x.sent.at(-1), ['session_unrefuse', { session: one.sid, slug: 'r' }])
    assert.ok(line().text().includes(en.there) && line().button(en.notHere.button))
  }
  const no = living({ cards: [RESTING('r', { there: [one] })] }, () => ({ refused: true, error: { code: 'stale_row', message: 'x' } }))
  await no.click(no.row('tasks/r').button(en.notHere.button))
  assert.ok(no.row('tasks/r').$('.dlg-there').text().includes(en.notHere.failed))
})

test('a row without Close says that its status is the reason', () => {
  for (const one of [FINISHED('a', {}, { close: null, no_close: 'status' }), card({ key: 'tasks/a', close: null, no_close: 'status' })]) {
    assert.ok(living({ cards: [one] }).row('tasks/a').text().includes(en.noClose.status))
  }
  assert.ok(!living({ cards: [FINISHED('a')] }).el.text().includes(en.noClose.status))
})

test('the start goes to the server and the page is read again', async () => {
  const sent = []
  const acts = delegationsActions({ set: () => {}, setUi: () => {}, save: () => {}, undo: () => {}, problem: String,
    act: async (verb, args) => { sent.push([verb, args]); return { ok: true } }, read: async q => { sent.push(['read', q]); return { ok: true, data: data() } } })
  assert.deepEqual(await acts.projectCoordinator('export', 'Print it'), { ok: true, why: null })
  assert.deepEqual(sent, [['coordinator_start', { slug: 'export', saw: 'Print it' }], ['read', { fresh: true }]])
})

test('both languages have the same words', () => {
  const keys = (o, p = '') => Object.entries(o).flatMap(([k, v]) => (v && typeof v === 'object' ? keys(v, `${p}${k}.`) : [`${p}${k}`])).sort()
  assert.deepEqual(keys(text.TABLES.en.delegations), keys(text.TABLES.de.delegations))
})

test('the demo shows the page with invented data: every state, a question, a contradiction', async () => {
  const m = mock.createMockTransport({ lang: 'en', latency: 0 })
  const d = (await m.get('/api/delegations')).data
  assert.ok(d.ok && d.cards.length >= 2 && d.questions.length >= 1 && d.seen.length >= 1)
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
  const x = forming(async () => null, { seen: [SEEN] }, { boot: { ...launching.boot, config: { person: { pages: [], verbs: [] } } }, ui: { projectForm: 'new' } })
  assert.ok(!x.el.text().includes(en.form.open) && !x.el.text().includes(en.found.keep) && !x.form())
})

const UNSPLIT = { parts: [], total: 0, done: 0, edges: [] }
test('a project not split yet says who is on it, and offers the start with what failed', () => {
  const c = recorder()
  const nobody = page(state({ cards: [card({ ...UNSPLIT, unsplit: 'nobody', start: true, failed: 'no window to open it in' })] }), c).$('.dlg-card')
  assert.ok(nobody.text().includes(en.unsplit.nobody) && nobody.text().includes(`${en.startFailed} no window to open it in`))
  assert.ok(!nobody.text().includes('0 of 0'))
  nobody.button(en.startCoordinator).click()
  assert.deepEqual(c.calls.at(-1), ['projectCoordinator', 'export', ''])
  const cannot = page(state({ cards: [card({ ...UNSPLIT, unsplit: 'nobody', start: false })] })).$('.dlg-card')
  assert.ok(cannot.text().includes(en.unsplit.nobody) && !cannot.button(en.startCoordinator))
  const busy = page(state({ cards: [card({ ...UNSPLIT, unsplit: 'splitting' })] })).$('.dlg-card')
  assert.ok(busy.text().includes(en.unsplit.splitting) && !busy.button(en.startCoordinator))
})

const SEEN = { band: 'now', workspace: 'demo', started_ms: NOW - 3600000, quiet_since_ms: null, active_min: 70, task: null, goal: 'Tidy the notes\nof the last month', id: 's2', sid: '00000000-0000-4000-8000-000000000002', name: 'tidy', project: 'app', tab: { ref: 'surface:2', name: 'tidy the notes', workspace: 'demo', state: 'working' }, running: 1, more_agents: 0, agents: [agent('sort')] }
test('a session becomes a project with the same form, its name and its area filled in, also without a driver', async () => {
  const x = forming(async () => ({ ok: true, project: { slug: 'tidy-the-notes' } }), { seen: [SEEN] }, { driver: { caps: ['tabs'] } })
  x.el.$('.dlg-found').button(en.found.keep).click()
  assert.equal(valueOf(x.form().$('textarea')), SEEN.goal, 'the goal is what the person asked first')
  assert.equal(valueOf(x.form().$('input')), 'tidy the notes')
  assert.equal(picked(x.form()), 'Demo')
  assert.ok(x.form().text().includes(en.form.sessionSub))
  x.type('textarea', 'Tidy them')
  x.submit()
  await waitFor(() => !x.form())
  assert.deepEqual({ ...x.sent[0][1], form: null }, { form: null, goal: 'Tidy them', name: 'tidy the notes', area: 'Demo', session: SEEN.sid })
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

// ---------------------------------------------------------------- now, resting, finished

const over = (id, more = {}) => part(id, 'done', more)
const shut = (stays = {}) => ({ saw: '00000000000000aa', steps: [], steps_more: 0, items: [], items_more: 0, parts: [], pulls: [], unread: false, next: null, there: [], ...stays })
const DAY = 86400000
const FINISHED = (slug, stays, more = {}) => card({ key: `tasks/${slug}`, slug, title: `Title ${slug}`, band: 'finished', quiet_since_ms: NOW - 2 * DAY, done: 2, total: 2, parts: [over('a'), over('b')], close: shut(stays), ...more })
const RESTING = (slug, more = {}) => card({ key: `tasks/${slug}`, slug, title: `Title ${slug}`, band: 'resting', quiet_since_ms: NOW - 3 * DAY, next: ['page'], start: true, go_on: { how: 'start' }, close: shut({ parts: ['api', 'page'] }), ...more })
const QUIET = { ...SEEN, id: 's3', sid: '00000000-0000-4000-8000-000000000003', name: 'compare', tab: { ref: 'surface:3', name: 'compare formats', workspace: 'demo', state: 'waiting' }, band: 'resting', running: 0, agents: [], quiet_since_ms: NOW - 2 * 3600000, task: { slug: 'x', title: 'Another thing', stream: false } }

/** The page with the real actions over a server that holds its own data: `answer(verb, args, change)` is what it says to a
 *  verb or an undo, `change` writes what the next reading shows; `live` is an update that comes on its own */
function living(first, answer = () => null) {
  let world = data(first)
  let s = { ...state(first), ...launching }
  s.ui = { ...s.ui, projectForm: null, projectDrafts: {}, projectMade: null }
  const sent = []
  const change = x => { world = { ...world, ...x } }
  const set = f => { s = f(s); redraw(el, draw()) }
  const setUi = x => set(v => ({ ...v, ui: { ...v.ui, ...(typeof x === 'function' ? x(v.ui) : x) } }))
  const say = async (verb, args) => { sent.push([verb, args]); return answer(verb, args, change) }
  const acts = delegationsActions({ get: () => s, set, setUi, save: () => {}, act: say, undo: u => say(u.verb, u.args), problem: e => logic.errorText(e, text.T()), read: async () => ({ ok: true, data: world }) })
  let reply = async () => null
  const c = new Proxy(acts, { get: (o, name) => (name === 'loadDelegations' ? () => {} : name === 'reply' ? reply : o[name] ?? (() => {})) })
  const draw = () => html`<${DelegationsPage} s=${s} c=${c} />`
  const el = mount(draw())
  const row = key => el.$$('[data-row]').find(x => x.getAttribute('data-row') === key) ?? null
  return { el, sent, row, band: id => el.$$('.dlg-sec').find(x => x.getAttribute('data-band') === id) ?? null, get s() { return s }, ui: x => setUi(x), reach(more, answers) { reply = answers; set(v => ({ ...v, ...more })) },
    async live(x) { change(x); set(v => ({ ...v, projects: { status: 'ok', data: world, error: null } })); await settle() },
    async click(b, wait = true) { if (wait) later(); assert.ok(b, 'the button is there'); b.click(); await settle() } }
}
/** A server that closes, reopens, hides and shows again, as the contract says */
const serving = (cards, seen = []) => {
  const out = new Set()
  return (verb, args, change) => {
    const id = args.slug ?? args.session
    if (verb === 'project_close' || verb === 'work_hide') out.add(id)
    else out.delete(id)
    change({ cards: cards.filter(x => !out.has(x.slug)), seen: seen.filter(x => !out.has(x.sid)), also: seen.filter(x => out.has(x.sid)).map(({ id, sid, name, workspace, tab }) => ({ id, sid, name, workspace, tab })) })
    const undo = verb === 'project_close' ? { verb: 'task_reopen', args: { slug: id, as: 'doing' } } : verb === 'work_hide' ? { verb: 'work_unhide', args: { session: id } } : null
    return { ok: true, note: '', ...(undo ? { undo: [{ title: 'x', undo }] } : {}) }
  }
}
/** Runs `fn` with a DOM that knows the focus: `focus.on` is what has it, null where nothing does */
async function focusing(el, fn) {
  const proto = Object.getPrototypeOf(document.createElement('div'))
  const names = ['focus', 'querySelector', 'querySelectorAll']
  const was = names.map(n => Object.getOwnPropertyDescriptor(proto, n))
  const focus = { on: null }
  Object.defineProperty(document, 'activeElement', { configurable: true, get: () => (focus.on && el.contains(focus.on) ? focus.on : document.body) })
  Object.assign(proto, { focus() { focus.on = this }, querySelector(q) { return this.$(q) }, querySelectorAll(q) { return this.$$(q) } })
  try { await fn(focus) } finally {
    delete document.activeElement
    names.forEach((n, i) => { delete proto[n]; if (was[i]) Object.defineProperty(proto, n, was[i]) })
  }
}

test('the bands stand in their order under what waits and what does not add up, and an empty one does not show', () => {
  const x = living({ questions: [ask()], cards: [card({ contradictions: [{ kind: 'nobody', parts: ['api'] }] }), RESTING('r'), FINISHED('f')], seen: [SEEN, QUIET] })
  const heads = x.el.$$('h3').map(h => h.text())
  assert.deepEqual(heads, [`${en.asks} (1)`, en.answerHere, en.oddTitle, en.band.now, en.band.resting, `${en.band.finished} (1)`])
  assert.deepEqual(x.el.$$('.dlg-sec').map(b => b.$$('[data-row]').map(r => r.getAttribute('data-row'))), [['tasks/export', 'seen/s2'], ['tasks/r', 'seen/s3'], ['tasks/f']])
  assert.ok(x.el.$('.dlg-top').text().includes('1 running, 2 resting, 1 finished, one waits for you'))
  const bare = living({ cards: [RESTING('r')] })
  assert.deepEqual(bare.el.$$('h3').map(h => h.text()), [en.band.now, en.band.resting])
  assert.ok(bare.band('now').text().includes(en.idle) && bare.el.$('.dlg-top').text().includes('Nothing running, 1 resting, no project waits for you'))
  assert.ok(living({ cards: [] }).band('now').text().includes(en.empty))
})

test('the finished projects stay off the main list behind one toggle with their count, kept like the view', async () => {
  const saved = []
  let s = state({ cards: [card(), FINISHED('f'), FINISHED('g')] }, { projectFinished: false })
  const c = new Proxy({}, { get: (o, name) => (name === 'projectFinished' ? v => { saved.push(v) } : () => {}) })
  const el = page(s, c)
  const toggle = el.$('[data-u="project-finished"]')
  assert.ok(toggle.text().includes(`${en.band.finished} (2)`) && toggle.getAttribute('aria-expanded') === 'false')
  assert.equal(el.$$('[data-row]').filter(x => ['tasks/f', 'tasks/g'].includes(x.getAttribute('data-row'))).length, 0)
  toggle.click()
  assert.deepEqual(saved, [true])
  const open = page(state({ cards: [card(), FINISHED('f'), FINISHED('g')] }), c)
  assert.equal(open.$$('.dlg-sec[data-band="finished"] [data-row]').length, 2)
  // the controller keeps the choice
  const kept = []
  const acts = delegationsActions({ get: () => s, set: () => {}, setUi: x => kept.push(x), save: (k, v) => kept.push([k, v]), read: async () => ({ ok: true, data: data() }), act: async () => null, undo: async () => null, problem: () => '' })
  acts.projectFinished(true)
  assert.deepEqual(kept, [['bridge-cockpit.projectFinished', 'open'], { projectFinished: true }])
})

test('what waits for the person across all projects is one short list on top, each with the way to the inbox', () => {
  const c = recorder()
  const questions = [ask(), ask({ key: 'inbox:20261201-0901-tone-bbbb', id: '20261201-0901-tone-bbbb', summary: 'Which tone, plain or warm?', task: 'site', title: 'New site', card: 'tasks/site', part: null })]
  const el = page(state({ questions: questions.map(q => ({ card: 'tasks/export', ...q })) }), c)
  const box = el.$('.dlg-wait')
  assert.ok(box && el.$$('section')[0] === box, 'it stands first')
  const rows = box.$$('li')
  assert.equal(rows.length, 2)
  assert.ok(rows[0].text().includes('Merge the export?') && rows[0].text().includes('Export for app') && rows[0].text().includes('Deliver api'))
  assert.ok(rows[1].text().includes('Which tone, plain or warm?') && rows[1].text().includes('New site'))
  rows[1].$('[data-u="project-wait-open"]').click()
  assert.deepEqual(c.calls.at(-1), ['openItem', 'inbox:20261201-0901-tone-bbbb'])
  assert.equal(page(state()).$('.dlg-wait'), null, 'nothing waits: no list')
})

test('what could not be read is not said to be nothing', () => {
  const el = living({ cards: [RESTING('r')], sources: { sessions: false, inbox: false, asking: false } }).el
  assert.ok(!el.text().includes(en.idle) && !el.text().includes('othing running') && !el.text().includes('no project waits for you'))
  assert.ok(el.text().includes(en.noSessions) && el.$('.dlg-top').text().includes(en.head.unknown))
})

test('the finished parts of a project at work are counted in one line, the flow draws them too', async () => {
  const x = living({ cards: [flowing({ parts: [over('plan'), part('api', 'building', { needs: ['plan'], column: 1 }), part('page', 'open', { needs: ['api'], waits_for: ['api'], column: 2 }), part('old', 'dropped')] })] })
  const names = () => x.el.$$('.dlg-pline-what').map(t => t.text())
  assert.deepEqual(names(), ['Deliver api', 'Deliver page'])
  assert.ok(x.el.$('.dlg-count').text().includes('1 of 3 done') && !x.el.$('.dlg-fold'))
  await x.live({ rev: 5 })
  assert.equal(names().length, 2)
  x.ui({ projectView: 'flow' })
  assert.deepEqual([x.el.$$('.dlg-col').length, x.el.$$('.dlg-tile .dlg-what').length], [3, 4], 'the flow draws the finished ones too')
  assert.equal(x.el.$$('[data-edge]').length, 2)
  x.ui({ projectView: 'tiles' })
  assert.equal(names().length, 2)
})

test('a finished project shows no line until its row is opened, and it stays open over an update', async () => {
  const x = living({ cards: [FINISHED('f')] })
  const row = () => x.row('tasks/f')
  assert.ok(row().text().includes('2 of 2 done, last moved on') && !x.el.$('.dlg-count'))
  await x.click(row().$('.dlg-row-open'))
  assert.ok(row().$('.dlg-count').text().includes(`2 of 2 done, ${en.lines.none}`) && !row().$('button.dlg-pline'))
  await x.live({ rev: 7 })
  assert.ok(row().$('.dlg-count'))
  assert.ok(living({ cards: [FINISHED('f', {}, { quiet_since_ms: NOW })] }).el.text().includes(en.movedToday))
})

test('a resting project says since when and what could come next, and goes on with one click', async () => {
  const cards = [RESTING('r'), RESTING('q')]
  const x = living({ cards }, (verb, args, change) => { change({ cards: [{ ...cards[0], band: 'now', start: false, close: null, quiet_since_ms: null }, cards[1]] }); return { ok: true } })
  assert.ok(x.row('tasks/r').text().includes('1 of 3 done, quiet since') && x.row('tasks/r').text().includes('Could come next: “Deliver page”'))
  const button = x.row('tasks/r').button(en.goOn)
  later()
  button.click()
  button.click()
  x.row('tasks/q').button(en.goOn).click()                 // what the first click put under the pointer
  await settle()
  assert.deepEqual(x.sent, [['coordinator_start', { slug: 'r', saw: '' }]])
  assert.ok(x.band('now').$('.dlg-card').text().includes('Title r'))
  assert.ok(x.band('resting').$('[data-left]').text().includes(en.went), 'its place says where it went')
  assert.equal(x.band('resting').$$('.dlg-row').length, 2)
})

test('a finished project closes with one click, once, and can be taken back in its place', async () => {
  const cards = [FINISHED('a'), FINISHED('b')]
  const x = living({ cards }, serving(cards))
  later()
  const button = x.row('tasks/a').button(en.close.close)
  button.click()
  button.click()
  await settle()
  x.el.button(en.undo)?.click()                            // the second click of a slow double click
  await settle()
  assert.deepEqual(x.sent, [['project_close', { slug: 'a', saw: '00000000000000aa' }]])
  const rows = () => x.band('finished').$$('.dlg-row').map(r => r.text())
  assert.ok(rows()[0].includes(en.close.closed) && rows()[0].includes('Title a') && rows()[1].includes('Title b'))
  assert.ok(x.el.$('.dlg-top').text().includes('1 finished'))
  await x.live({ rev: 8 })
  assert.ok(rows()[0].includes(en.close.closed), 'it stays until the page is left')
  await x.click(x.el.button(en.undo))
  assert.deepEqual(x.sent.at(-1), ['task_reopen', { slug: 'a', as: 'doing' }])
  assert.ok(!x.el.text().includes(en.close.closed) && x.row('tasks/a').button(en.close.close))
})

test('a project with something open is asked about once, in its place, with all of it', async () => {
  const cards = [FINISHED('a', { steps: ['Tell the office'], items: [{ id: 'i1', summary: 'Ask Kim' }], pulls: ['acme/app#7'] }, { parts: [over('a'), over('b', { github: 'open', pr: 'acme/app#7' })] })]
  const x = living({ cards, questions: [ask({ card: 'tasks/a', summary: 'Keep the old one?' })] }, serving(cards))
  const row = () => x.row('tasks/a')
  for (const w of [en.stays.steps(1), en.stays.items(1), en.stays.pulls(1)]) assert.ok(row().text().includes(w), w)
  await x.click(row().button(en.close.ask))
  assert.deepEqual(x.sent, [])
  const asked = row().$('.dlg-sure')
  for (const w of ['“Tell the office”', '“Ask Kim”', '“acme/app#7”', en.close.sure]) assert.ok(asked.text().includes(w), w)
  asked.button(en.close.anyway).click()                    // too soon: it belongs to the first click
  await settle()
  assert.deepEqual(x.sent, [])
  await x.click(asked.button(en.cancel))
  assert.ok(!row().$('.dlg-sure'))
  await x.click(row().button(en.close.ask))
  await x.click(row().$('.dlg-sure').button(en.close.anyway))
  assert.equal(x.sent.length, 1)
  assert.ok(x.band('finished').text().includes(en.close.closed))
})

test('what the list leaves out is counted, open parts are named, a silent inbox asks too', async () => {
  const x = living({ cards: [RESTING('r', { close: shut({ steps: ['One', 'Two'], steps_more: 1, items: null, parts: ['api', 'page'] }) })] })
  assert.ok(x.row('tasks/r').text().includes(en.stays.unknown()))
  await x.click(x.row('tasks/r').button(en.close.ask))
  const words = x.el.$('.dlg-sure').text()
  for (const w of [en.stays.steps(3), en.stays.unknown(), `${en.stays.parts(2)}: “Deliver api”, “Deliver page”`]) assert.ok(words.includes(w), w)
  const silent = living({ cards: [FINISHED('f', { items: null })] })
  await silent.click(silent.row('tasks/f').button(en.close.ask))
  assert.ok(silent.el.$('.dlg-sure') && !silent.sent.length)
})

test('a note on what comes next and a list that cannot be read are asked about before a close', async () => {
  for (const [stays, words] of [[{ next: 'Tell Kim' }, [en.stays.next(1), '“Tell Kim”']], [{ unread: true }, [en.stays.unread()]], [{ parts: ['b'], there: [{ id: 's1', name: 'by hand' }] }, [en.stays.there(1), '“by hand”']]]) {
    const x = living({ cards: [FINISHED('a', stays)] })
    await x.click(x.row('tasks/a').button(en.close.ask))
    assert.ok(!x.sent.length && words.every(w => x.el.$('.dlg-sure').text().includes(w)), words[0])
  }
})

test('without `close` there is no button to close', () => {
  const x = living({ cards: [card(), RESTING('r', { close: null, stream: true }), FINISHED('f', {}, { close: null })] })
  assert.ok(!x.el.$$('button').some(b => b.getAttribute('data-u').startsWith('project-close')))
  assert.ok(living({ cards: [card({ close: shut(), quiet_since_ms: NOW })] }).row('tasks/export').button(en.close.close), 'a project of today with nobody at it has one')
})

test('a refused close says that something changed and shows it as it is', async () => {
  const cards = [FINISHED('a')]
  const x = living({ cards }, (verb, args, change) => {
    change({ cards: [FINISHED('a', { steps: ['Tell the office'], saw: '00000000000000bb' })] })
    return { refused: true, error: { code: 'point_moved', message: 'x', field: 'saw' } }
  })
  await x.click(x.row('tasks/a').button(en.close.close))
  assert.ok(x.row('tasks/a').text().includes(en.close.moved) && x.row('tasks/a').text().includes(en.stays.steps(1)))
  assert.ok(!x.el.text().includes(en.close.closed))
  await x.click(x.row('tasks/a').button(en.close.ask))
  assert.ok(x.el.$('.dlg-sure').text().includes('“Tell the office”') && x.sent.length === 1)
})

test('no answer to a close: listed still it says so, gone it says that, and neither claims a close', async () => {
  const lost = { refused: true, error: { code: 'timeout', message: 'x', field: null } }
  const still = living({ cards: [FINISHED('a')] }, () => lost)
  await still.click(still.row('tasks/a').button(en.close.close))
  assert.ok(still.row('tasks/a').text().includes(en.close.unsure))
  const gone = living({ cards: [FINISHED('a')] }, (v, a, change) => { change({ cards: [] }); return lost })
  await gone.click(gone.row('tasks/a').button(en.close.close))
  assert.ok(gone.el.text().includes(en.close.away) && !gone.el.button(en.undo))
})

test('a project taken back elsewhere is a project again', async () => {
  const cards = [FINISHED('a')]
  const x = living({ cards }, serving(cards))
  await x.click(x.row('tasks/a').button(en.close.close))
  await x.live({ cards })
  assert.ok(!x.el.text().includes(en.close.closed) && x.row('tasks/a').button(en.close.close))
})

test('an undo that is refused keeps the line and says so', async () => {
  const cards = [FINISHED('a')]
  const serve = serving(cards)
  const x = living({ cards }, (verb, ...a) => (verb === 'task_reopen' ? null : serve(verb, ...a)))
  await x.click(x.row('tasks/a').button(en.close.close))
  await x.click(x.el.button(en.undo))
  assert.ok(x.el.text().includes(en.close.notBack) && x.el.button(en.undo))
})

test('"Close all" closes one after the other, leaves out and names what has something open, and is one undo', async () => {
  const cards = [FINISHED('a'), FINISHED('b', { steps: ['One'] }), FINISHED('c')]
  const serve = serving(cards)
  let running = 0
  const x = living({ cards }, async (...a) => {
    assert.equal(++running, 1, 'never two at once')
    await new Promise(r => setTimeout(r, 1))
    running -= 1
    return serve(...a)
  })
  later()
  const all = x.el.button(en.close.all)
  all.click()
  all.click()
  await waitFor(() => x.el.text().includes(en.close.closedAll(2)))
  assert.deepEqual(x.sent.map(y => [y[0], y[1].slug]), [['project_close', 'a'], ['project_close', 'c']])
  assert.ok(x.el.$('.dlg-out').text().includes('“Title b”') && x.row('tasks/b') && !x.el.button(en.close.all))
  await x.click(x.el.button(en.undo))
  await waitFor(() => x.row('tasks/c'))
  assert.deepEqual(x.sent.slice(2).map(y => [y[0], y[1].slug]), [['task_reopen', 'a'], ['task_reopen', 'c']])
  assert.ok(x.row('tasks/a') && x.row('tasks/c') && !x.el.$('.dlg-out'))
  const none = living({ cards: [FINISHED('a', { steps: ['One'] }), FINISHED('b', { steps: ['One'] })] })
  assert.equal(none.el.button(en.close.all), null, 'nothing it could close, so no button')
})

test('"No project" says so in its place, the session moves to the line, and Undo brings it back', async () => {
  const x = living({ cards: [], seen: [SEEN] }, serving([], [SEEN]))
  assert.ok(x.row('seen/s2').text().includes(en.found.chip) && x.band('now').text().includes(en.nowSub))
  await x.click(x.row('seen/s2').button(en.found.not))
  assert.deepEqual(x.sent, [['work_hide', { session: SEEN.sid }]])
  assert.ok(x.row('seen/s2').text().includes(en.found.gone) && x.el.$('.dlg-else').button('tidy the notes'))
  await x.click(x.el.button(en.undo))
  assert.deepEqual(x.sent.at(-1), ['work_unhide', { session: SEEN.sid }])
  assert.ok(x.row('seen/s2').button(en.found.not) && !x.el.$('.dlg-else'))
})

test('a recognised session that rests is a row, and its task is a note, never the title', () => {
  const x = living({ cards: [], seen: [QUIET] })
  const row = x.band('resting').$('.dlg-row')
  assert.equal(row.$('h4').text(), 'compare formats')
  for (const w of [en.found.chip, 'quiet for 2:00 h', `${en.found.task} Another thing`]) assert.ok(row.text().includes(w), w)
  assert.ok(row.button(text.T().btnToTab) && row.button(en.found.keep))
})

test('an update while a question stands: other words are named, a click right then counts for nothing, and it can vanish', async () => {
  const cards = [FINISHED('a', { steps: ['One'] })]
  const x = living({ cards }, serving(cards))
  await x.click(x.row('tasks/a').button(en.close.ask))
  await x.live({ rev: 3 })
  assert.ok(x.el.$('.dlg-sure') && !x.el.$('.dlg-sure').text().includes(en.close.changed))
  later()
  await x.live({ cards: [FINISHED('a', { steps: ['One', 'Two'], saw: '00000000000000cc' })] })
  assert.ok(x.el.$('.dlg-sure').text().includes(en.close.changed) && x.el.$('.dlg-sure').text().includes('“Two”'))
  await x.click(x.el.$('.dlg-sure').button(en.close.anyway), false)
  assert.deepEqual(x.sent, [])
  await x.live({ cards: [{ ...FINISHED('a'), close: null }] })
  assert.ok(x.el.$('.dlg-sure').text().includes(en.close.busy) && !x.el.$('.dlg-sure').button(en.close.anyway))
  await x.live({ cards: [] })
  assert.ok(!x.el.$('.dlg-sure') && x.band('finished').text().includes(en.close.away))
})

test('a button that an update put under the pointer takes no click', async () => {
  const cards = [FINISHED('a'), FINISHED('b')]
  const x = living({ cards }, serving(cards))
  await focusing(x.el, async () => {
    // a row stands as far down as there are rows above it
    const proto = Object.getPrototypeOf(document.createElement('div'))
    Object.defineProperty(proto, 'offsetTop', { configurable: true, get() { return x.el.$$('[data-spot]').indexOf(this) } })
    try {
      await x.live({ rev: 2 })
      later()
      await x.live({ cards: [cards[1]] })
      const hit = { detail: 1, clientX: 5, clientY: 5 }
      x.row('tasks/b').button(en.close.close).dispatch('click', hit)
      await settle()
      assert.deepEqual(x.sent, [])
      later()
      x.row('tasks/b').button(en.close.close).dispatch('click', hit)
      await settle()
      assert.equal(x.sent.length, 1)
    } finally { delete proto.offsetTop }
  })
})

test('two projects closed fast, one after the other, are both closed', async () => {
  const cards = [FINISHED('a'), FINISHED('b')]
  const x = living({ cards }, serving(cards))
  later()
  x.row('tasks/a').button(en.close.close).dispatch('click', { detail: 1, clientX: 5, clientY: 5 })
  x.row('tasks/b').button(en.close.close).dispatch('click', { detail: 1, clientX: 5, clientY: 65 })
  await settle()
  assert.deepEqual(x.sent.map(y => y[1].slug), ['a', 'b'])
})

test('the focus follows what was clicked, and an update never drops it', async () => {
  const cards = [FINISHED('a'), RESTING('r')]
  const x = living({ cards }, serving(cards))
  await focusing(x.el, async focus => {
    const press = async b => { focus.on = b; await x.click(b) }
    await x.click(x.row('tasks/a').button(en.close.close))      // Safari gives a clicked button no focus
    assert.equal(focus.on.getAttribute('data-left'), 'tasks/a')
    await press(x.el.button(en.undo))
    assert.equal(focus.on.getAttribute('data-head'), 'tasks/a')
    // the row with the focus moves to another band
    focus.on = x.row('tasks/r').button(en.goOn)
    await x.live({ cards: [cards[0], { ...cards[1], band: 'now', start: false }] })
    assert.equal(focus.on.getAttribute('data-head'), 'tasks/r')
    await press(x.row('tasks/r').button(en.close.ask))
    await press(x.el.$('.dlg-sure').button(en.cancel))
    assert.equal(focus.on.getAttribute('data-head'), 'tasks/r')
    await x.live({ cards: [cards[0]] })
    assert.equal(focus.on.getAttribute('data-head'), 'page', 'gone for good: the heading of the page')
    // a button that goes busy drops the focus: the field has it while the words are on their way, then what is said of them
    let sent
    const y = steered({ cards: [card({ tab: TAB })] }, () => new Promise(r => { sent = r }))
    Object.defineProperty(document, 'activeElement', { configurable: true, get: () => (focus.on && y.el.contains(focus.on) ? focus.on : document.body) })
    await y.click(y.el.button(en.msg.open))
    assert.equal(focus.on, y.field())
    await y.write('Go')
    focus.on = null
    await y.click(y.el.$('.dlg-msg').button(en.send))
    assert.equal(focus.on, y.field())
    sent({ ok: true })
    await settle()
    assert.equal(focus.on.getAttribute('data-said'), 'tasks/export')
  })
})

test('an update from the server keeps the opened form and what was typed over a session', async () => {
  const x = living({ cards: [], seen: [SEEN] })
  focusable(x.el)
  await x.click(x.row('seen/s2').button(en.found.keep))
  const field = x.el.$('.dlg-form textarea')
  assert.equal(valueOf(field), SEEN.goal)
  field.value = 'Something else'
  field.dispatch('input')
  await x.live({ seen: [{ ...SEEN, goal: 'Tidy more' }] })
  assert.equal(x.el.$('.dlg-form textarea'), field)
  assert.equal(valueOf(field), 'Something else')
  await x.live({ seen: [] })
  assert.equal(valueOf(x.el.$('.dlg-form textarea')), 'Something else')
})

test('a refusal is said on the page and in no note beside it, through the real act and api', async () => {
  const x = await throughApp(() => [409, { ok: false, error: { code: 'point_moved', message: 'moved', field: 'saw' } }])
  try {
    const res = await x.ctl.projectClose({ ...card(), close: shut() })
    assert.deepEqual([res.ok, res.gone, res.why], [false, false, en.close.moved])
    assert.deepEqual(x.posts[0], { ...x.posts[0], verb: 'project_close', args: { slug: 'export', saw: '00000000000000aa' } })
    assert.deepEqual(x.notes, [])
  } finally { x.done() }
})

test('the German texts say Projects, and no other word for it is left', () => {
  for (const f of ['web/text-delegations.js', 'web/text.js', 'web/mock.js', 'web/views/delegations.js', 'web/views/delegations-bands.js', 'lib/bridge_cockpit/text.py']) {
    assert.ok(!/vorhaben/i.test(fs.readFileSync(path.join(WEB, '..', f), 'utf8')), f)
  }
  const de = text.TABLES.de.delegations
  assert.deepEqual([de.tab, de.form.open, de.found.keep, de.head.now(2)], ['Projects', 'Neues Project', 'Als Project behalten', '2 laufen'])
})

test('the demo has every band, and closes, refuses, hides and takes back as the server does', async () => {
  const m = mock.createMockTransport({ lang: 'en', latency: 0 })
  const read = async () => (await m.get('/api/delegations')).data
  const act = (verb, args) => m.post('/api/action', { verb, args })
  const d = await read()
  const of = band => d.cards.filter(x => x.band === band)
  assert.ok(of('now').length && of('resting').length && of('finished').length >= 3)
  assert.ok(d.ended.length && d.beyond.inbox && d.cards.some(x => x.tab_asks) && of('resting').some(x => x.go_on?.how === 'tab') && of('resting').some(x => x.next_said))
  assert.deepEqual(d.seen.map(x => x.band), ['now', 'resting'])
  assert.ok(of('now').some(x => !x.at_work && x.quiet_since_ms), 'one moved today without an agent')
  const [clear] = of('finished').filter(x => !views.delegations.staysOpen(x).length)
  const closed = await act('project_close', { slug: clear.slug, saw: clear.close.saw })
  assert.ok(!(await read()).cards.some(x => x.slug === clear.slug))
  await act(closed.data.undo[0].undo.verb, closed.data.undo[0].undo.args)
  assert.ok((await read()).cards.some(x => x.slug === clear.slug))
  assert.equal((await act('project_close', { slug: clear.slug, saw: '0000000000000000' })).error.code, 'point_moved')
  const late = of('finished').find(x => x.slug === 'old-forms')
  assert.equal((await act('project_close', { slug: late.slug, saw: late.close.saw })).error.code, 'point_moved')
  const again = (await read()).cards.find(x => x.slug === late.slug)
  assert.equal(again.close.items.length, 1)
  assert.ok((await act('project_close', { slug: late.slug, saw: again.close.saw })).ok)
  const hidden = await act('work_hide', { session: d.seen[0].sid })
  assert.ok((await read()).also.some(x => x.sid === d.seen[0].sid))
  await act(hidden.data.undo[0].undo.verb, hidden.data.undo[0].undo.args)
  assert.equal((await read()).seen.length, 2)
})

// ---------------------------------------------------------------- steering: a word to a tab, going on, what ended

const TAB = { ref: 'surface:4', name: 'export work', workspace: 'demo', state: 'waiting' }
const steering = { driver: { caps: ['tabs', 'launch', 'send', 'key', 'focus', 'screen'] } }
/** living() with a terminal that takes words; `reply` is what it says to one */
function steered(first, reply = async () => ({ ok: true }), tabs = []) {
  const x = living(first)
  const words = []
  x.reach({ ...steering, tabs: { tabs } }, async (verb, args) => { words.push([verb, args]); return reply(verb, args) })
  return { ...x, get s() { return x.s }, words, field: () => x.el.$('.dlg-msg textarea'), async write(v) { const f = x.el.$('.dlg-msg textarea'); f.value = v; f.dispatch('input'); await settle() } }
}

test('a message goes to exactly the tab the card named, once, and the page says sent and no more', async () => {
  const x = steered({ cards: [card({ tab: TAB })] })
  assert.ok(!x.field(), 'closed at first')
  await x.click(x.el.button(en.msg.open))
  assert.ok(x.el.$('.dlg-msg').text().includes(en.msg.label('export work')))
  await x.write('  Take the second one ')
  // the coordinator got another tab while the person typed: the words are for the one that was named
  await x.live({ cards: [card({ tab: { ...TAB, ref: 'surface:9', name: 'other' } })] })
  later()
  const send = x.el.$('.dlg-msg').button(en.send)
  send.click()
  send.click()
  x.el.$('.dlg-msg').dispatch('submit')
  await settle()
  assert.deepEqual(x.words, [['tab_send', { tab_ref: 'surface:4', text: 'Take the second one', name: 'export work' }]])
  assert.ok(x.el.text().includes(en.msg.sent('export work')) && !x.field() && !x.el.$('.dlg-card').text().toLowerCase().includes('done.'))
})

test('a refused message keeps its words and says why, no answer is no claim', async () => {
  const x = steered({ cards: [card({ tab: TAB })] }, async () => ({ refused: true, error: { code: 'tab_moved', message: 'x', field: null } }))
  await x.click(x.el.button(en.msg.open))
  await x.write('Go left')
  await x.click(x.el.$('.dlg-msg').button(en.send))
  assert.equal(valueOf(x.field()), 'Go left')
  assert.ok(x.el.$('.dlg-msg').text().includes(text.TABLES.en.errors.tab_moved) && !x.el.text().includes(en.msg.sent('export work')))
  const dialog = steered({ cards: [card({ tab: TAB })] }, async () => ({ refused: true, error: { code: 'tab_dialog', message: 'x' } }))
  await dialog.click(dialog.el.button(en.msg.open))
  await dialog.write('Go left')
  await dialog.click(dialog.el.$('.dlg-msg').button(en.send))
  assert.ok(dialog.el.$('.dlg-msg').text().includes('shows a dialog') && valueOf(dialog.field()) === 'Go left')
  const lost = steered({ cards: [card({ tab: TAB })] }, async () => null)
  await lost.click(lost.el.button(en.msg.open))
  await lost.write('Go left')
  await lost.click(lost.el.$('.dlg-msg').button(en.send))
  assert.ok(lost.el.text().includes(en.msg.unsure) && valueOf(lost.field()) === 'Go left')
})

test('an update while a message is typed loses nothing: the field stays, moves with its card, and survives its end', async () => {
  const x = steered({ cards: [card({ tab: TAB })], seen: [] })
  await x.click(x.el.button(en.msg.open))
  await x.write('Half a thought')
  const field = x.field()
  await x.live({ rev: 4 })
  assert.equal(x.field(), field)
  await focusing(x.el, async focus => {
    focus.on = field
    await x.live({ cards: [RESTING('r'), card({ tab: null, band: 'resting' })] })
    assert.equal(valueOf(x.field()), 'Half a thought')
    assert.equal(focus.on, x.field(), 'and the focus goes with it')
  })
  await x.live({ cards: [RESTING('r')] })
  assert.ok(x.el.text().includes(`${en.kept} Half a thought`))
})

test('Escape closes the field and keeps the words, Cancel forgets them', async () => {
  const x = steered({ cards: [card({ tab: TAB })] })
  await x.click(x.el.button(en.msg.open))
  await x.write('Later')
  x.field().dispatch('keydown', { key: 'Escape' })
  await settle()
  assert.ok(!x.field())
  await x.click(x.el.button(en.msg.open))
  assert.equal(valueOf(x.field()), 'Later')
  x.el.$('.dlg-msg').button(en.cancel).click()
  await settle()
  await x.click(x.el.button(en.msg.open))
  assert.ok(!valueOf(x.field()))
})

test('a tab that asks shows on its card with its answers, and is no second question where one is open', async () => {
  const asking = { ...TAB, state: 'needs-you' }
  const live = { ...asking, ask: { text: 'Allow the edit?', hash: 'aaaa', options: [{ n: 1, label: 'Allow once' }, { n: 2, label: 'Never' }] } }
  const x = steered({ cards: [card({ tab: asking, tab_asks: true })], seen: [{ ...SEEN, tab_asks: true }] }, undefined, [live])
  const box = x.el.$('.dlg-card')
  assert.ok(box.text().includes(en.asksInTab) && box.text().includes('Allow the edit?') && !box.button(en.msg.open))
  assert.ok(x.el.$('.dlg-top').text().includes('2 wait for you'))
  await x.click(box.button('Allow once'))
  assert.deepEqual(x.words[0], ['tab_option', { tab_ref: 'surface:4', n: 1, seen: 'aaaa', name: 'export work' }])
  await x.live({ questions: [ask({ card: 'tasks/export' })], seen: [] })
  assert.ok(x.el.$('.dlg-top').text().includes('one waits for you'))
})

test('"Look in" stands beside "To the tab", and only where the terminal can show a screen', () => {
  const x = steered({ cards: [card({ tab: TAB })] })
  assert.deepEqual(x.el.$('.dlg-card-head').$$('button').map(b => b.text()), [en.look, text.T().btnToTab])
  assert.equal(living({ cards: [card({ tab: TAB })] }).el.button(en.look), null)
  assert.equal(living({ cards: [card({ tab: TAB })] }).el.button(en.msg.open), null, 'no word where nothing can be sent')
})

test('Continue: a start, a field for a tab that is open, a question first where the project says what comes next', async () => {
  const start = steered({ cards: [RESTING('r')] })
  await start.click(start.row('tasks/r').button(en.goOn))
  assert.deepEqual(start.sent, [['coordinator_start', { slug: 'r', saw: '' }]])
  const tab = steered({ cards: [RESTING('r', { go_on: { how: 'tab' }, start: false, tab: TAB })] })
  await tab.click(tab.row('tasks/r').button(en.goOn))
  assert.ok(tab.field() && !tab.sent.length && !tab.words.length)
  assert.equal(living({ cards: [RESTING('r', { go_on: null, start: false })] }).el.button(en.goOn), null)
  const said = steered({ cards: [RESTING('r', { next_said: 'Wait for the printer' })] })
  const row = () => said.row('tasks/r')
  assert.ok(row().text().includes('Note: “Wait for the printer”') && row().text().includes('Could come next: “Deliver page”'))
  await said.click(row().button(en.goOn))
  assert.ok(!said.sent.length && ['“Wait for the printer”', '“Deliver page”'].every(w => row().$('.dlg-sure').text().includes(w)))
  later()
  await said.live({ cards: [RESTING('r', { next_said: 'Print it' })] })
  await said.click(row().button(en.go.start), false)
  assert.equal(said.sent.length, 0, 'the words changed under the click')
  await said.click(row().button(en.go.start))
  assert.deepEqual(said.sent, [['coordinator_start', { slug: 'r', saw: 'Print it' }]])
  const now = steered({ cards: [card({ start: true, next_said: 'Print it' })] })
  await now.click(now.el.$('.dlg-card').button(en.startCoordinator))
  assert.ok(!now.sent.length && now.el.$('.dlg-sure'), 'a card of now asks as well')
})

const ENDED = { id: 's7', sid: '00000000-0000-4000-8000-000000000007', name: 'Old photos', ended_ms: NOW - 3 * 3600000, task: null, goal: 'Find the photos that exist twice' }
test('what ended without a project is one folded line; it can be kept and hidden', async () => {
  const x = living({ cards: [], ended: [ENDED, { ...ENDED, id: 's8', sid: '00000000-0000-4000-8000-000000000008', name: 'Formats' }] }, (verb, args, change) => {
    if (verb === 'project_new') { change({ ended: [], cards: [card({ slug: 'p', key: 'tasks/p', ...UNSPLIT, unsplit: 'nobody', start: true })] }); return { ok: true, project: { slug: 'p' } } }
    return { ok: true, undo: [{ undo: { verb: 'work_unhide', args } }] }
  })
  focusable(x.el)
  assert.ok(x.band('resting').text().includes(en.ended.title(2)) && !x.el.text().includes('Old photos'))
  assert.ok(x.el.$('.dlg-top').text().includes('Nothing running, no project waits for you'), 'it is not counted as resting')
  await x.click(x.el.$('.dlg-ended-open'))
  assert.ok(x.row('seen/s7').text().includes('ended 3:00 h ago') && !x.el.text().includes(ENDED.goal))
  await x.click(x.row('seen/s7').$('.dlg-row-open'))
  assert.ok(x.row('seen/s7').text().includes(`${en.ended.first} ${ENDED.goal}`))
  await x.click(x.row('seen/s8').button(en.found.not))
  assert.deepEqual(x.sent[0], ['work_hide', { session: '00000000-0000-4000-8000-000000000008' }])
  assert.ok(x.row('seen/s8').text().includes(en.found.gone) && x.el.text().includes(en.ended.title(1)))
  await x.click(x.row('seen/s7').button(en.found.keep))
  assert.equal(valueOf(x.el.$('.dlg-form textarea')), ENDED.goal)
  assert.ok(x.el.$('.dlg-form').text().includes(en.form.endedSub))
  x.el.$('.dlg-form').dispatch('submit')
  await waitFor(() => !x.el.$('.dlg-form'))
  assert.equal(x.sent.at(-1)[1].session, ENDED.sid)
  assert.ok(x.el.button(en.startCoordinator))
})

test('while sessions are still being read the page says why nothing can be started or closed', () => {
  const x = more => living({ sources: { sessions: true, read: false, reading: false, unread: 0, ended: true, inbox: true, asking: false, ...more } }).el.text()
  assert.ok(x({ reading: true }).includes(en.reading) && !x({ reading: true }).includes(en.unread(1)))
  assert.ok(x({ unread: 1 }).includes('One session could not be read') && !x({ unread: 1 }).includes(en.reading))
})

test('ended work that is still being read is said to be, and no more once it was read', () => {
  const x = over => living({ cards: [], sources: { sessions: true, ended: false, inbox: true, asking: false }, ...over })
  assert.ok(x().band('resting').text().includes(en.ended.reading))
  assert.ok(!x({ ended: [ENDED] }).el.text().includes(en.ended.reading) && !living({ cards: [] }).el.text().includes(en.ended.reading))
  assert.deepEqual([en.ended.reading, text.TABLES.de.delegations.ended.reading], ['Ended work is still being read ...', 'Beendete Arbeit wird noch gelesen ...'])
})

test('the head and the foot say what this page does not cover, and nothing where it is not known', () => {
  const beyond = { tasks: 4, tasks_doing: 1, inbox: 3, closed: 0, bridges: ['team'] }
  const x = living({ cards: [card({ at_work: true })], beyond })
  const top = over => living({ cards: [card({ at_work: true })], beyond, ...over }).el.$('.dlg-top').text()
  assert.ok(top().includes('1 running, no project waits for you, 3 entries wait in the inbox') && !top().includes('closed'))
  assert.ok(top({ questions: [ask()] }).includes('one waits for you, 3 more in the inbox'))
  assert.ok(top({ beyond: { ...beyond, inbox: 1, closed: 1 } }).includes('1 entry waits in the inbox, including 1 question from a closed project'))
  const foot = x.el.$('.dlg-beyond')
  assert.ok(foot.text().includes('4 open tasks have no parts') && foot.text().includes('1 of them in work') && foot.text().includes('team'))
  const dark = living({ cards: [card()], beyond: { ...beyond, inbox: null } })
  assert.ok(!dark.el.$('.dlg-top').text().includes('in the inbox') && !dark.el.text().includes('null'))
  assert.ok(!living({ cards: [card()], beyond: null }).el.text().includes('open tasks have no parts'))
  assert.ok(!living({ cards: [card()] }).el.$('.dlg-top').text().includes('1 running'), 'a card of now with nobody at it is not called running')
})

// ------------------------------------------------------------ the watch: CI, pull requests, standing still, ended

test('a checked part whose CI still runs says so and does not wait for the person', () => {
  const el = page(state({ cards: [card({ parts: [part('api', 'decision', { shown: 'ci_wait', checked: 'Kim ran it', github: 'open', ci: 'running' }), part('page', 'decision')] })] }))
  const [api, pg] = el.$$('button.dlg-pline')
  assert.ok(api.text().includes('checked, CI running') && !api.text().includes(en.lines.state.decision), api.text())
  assert.ok(!api.text().includes(en.ci.running), 'the state says it already')
  assert.ok(pg.text().includes(en.lines.state.decision) && pg.text().includes(en.lines.youNoQuestion))
  assert.equal(text.TABLES.de.delegations.state.ci_wait, 'geprüft, CI läuft')
})

test('each open pull request says in plain words where it stands, a conflict first', () => {
  const open = (id, over) => part(id, 'checking', { github: 'open', ...over })
  const el = page(state({ cards: [card({ parts: [open('a', { conflict: true, ci: 'not_started' }), open('b', { ci: 'cancelled' }), open('c', { ci: 'failing' }),
    open('d', { ci: 'running', behind: 57 }), open('e', { ci: 'passed', behind: 0 }), part('f', 'done', { github: 'merged', ci: 'passed' })] })] }))
  const said = el.$$('button.dlg-pline').map(x => [...x.$$('[data-pull]').map(y => y.text()), ...x.$$('[data-waits="ci"]').map(y => y.text().replace(`${en.lines.waits} `, ''))])
  assert.deepEqual(said, [['conflict with the target branch', 'CI not started'], ['CI cancelled, no result'], [en.lines.red], ['57 commits behind its target', en.lines.ci], ['CI is green']])   // the merged one is counted, and says nothing of a CI
})

test('a coordinator that ended says so and resumes only on a click, through the same start', async () => {
  const calls = []
  const c = new Proxy({}, { get: (_, name) => (name === 'projectCoordinator' ? slug => { calls.push(slug); return Promise.resolve({ ok: true }) } : () => {}) })
  const gone = { since_ms: NOW - 3 * 3600000, name: 'session 1' }
  const el = page(state({ cards: [card({ gone, start: true, go_on: { how: 'start' } })] }), c)
  const line = el.$('.dlg-gone')
  assert.ok(line.text().includes('Coordinator ended') && line.text().includes('last seen at'), line.text())
  assert.deepEqual(calls, [])                                // never by itself
  line.button('Resume').click()
  await settle()
  assert.deepEqual(calls, ['export'])
  assert.equal(page(state({ cards: [card({ gone, start: false })] })).$('.dlg-gone').button('Resume'), null, 'no terminal to start it in: only the words')
  const row = page(state({ cards: [card({ gone, start: true, go_on: { how: 'start' }, band: 'resting', quiet_since_ms: NOW - 3 * 3600000 })] })).$('.dlg-row')
  assert.ok(row.text().includes('Coordinator ended') && row.button('Resume'))
})

test('a project that stands still says since when and what it waits for', () => {
  const at = Date.parse('2026-12-01T10:05:00')
  const still = { since_ms: at, waits: { kind: 'ci', parts: ['api'] } }
  const el = page(state({ cards: [card({ still })] }))
  const said = el.$('[data-still]').text()
  assert.ok(said.includes('Stands still since 10:05') && said.includes('It waits for the CI of Deliver api.'), said)
  assert.ok(page(state({ cards: [card({ still: { since_ms: at, waits: { kind: 'note', text: 'Ask Kim first' } } })] })).$('[data-still]').text().includes('Its note says: “Ask Kim first”'))
  assert.equal(page(state({ cards: [card({ still: { since_ms: at, waits: null } })] })).$('[data-still]').text().trim(), 'Stands still since 10:05')
  assert.equal(page(state()).$('[data-still]'), null)
})

test('a project whose parts are done and whose status is review says that it waits for acceptance, on a card and on a row', () => {
  for (const band of ['now', 'finished']) {
    const el = page(state({ cards: [card({ band, accept: true })] }))
    assert.equal(el.$('[data-accept]')?.textContent.trim(), 'All parts are done. It waits for your acceptance.', band)
  }
  assert.equal(page(state({ cards: [card({ accept: false })] })).$('[data-accept]'), null)
})

test('a session tied to nothing that works may be the coordinator: not seen, named with the way to its tab, and no Resume', () => {
  const calls = []
  const c = new Proxy({}, { get: (_, name) => (name === 'projectCoordinator' ? slug => calls.push(slug) : () => {}) })
  const unseen = [{ id: 's2', sid: 'x', name: 'session 2', tab: { ref: 'surface:2', name: 'tab 2', workspace: 'Export', state: 'working' } }]
  const el = page(state({ cards: [card({ unseen, gone: null, start: false })] }), c)
  const box = el.$('.dlg-unseen')
  assert.ok(box.text().includes('Coordinator not seen') && box.text().includes('session 2'), box.text())
  assert.ok(box.button('session 2'), 'the way to its tab')
  assert.equal(el.$('.dlg-card').button('Resume'), null)
  assert.equal(el.$('.dlg-card').button(en.startCoordinator), null)
  const row = page(state({ cards: [card({ unseen, start: false, band: 'resting', quiet_since_ms: NOW - 3600000 })] })).$('.dlg-row')
  assert.ok(row.text().includes('Coordinator not seen') && !row.button('Resume'))
})

test('Start anyway beside a session that may be the coordinator asks first with its names, and Not this task marks it', async () => {
  const calls = []
  const c = new Proxy({}, { get: (_, name) => (name === 'projectCoordinator' ? (slug, saw, anyway) => { calls.push(['start', slug, anyway]); return { ok: true } }
    : name === 'act' ? (verb, args) => { calls.push([verb, args]); return { ok: true } } : () => {}) })
  const unseen = [{ id: 's2', sid: 'sid-2', name: 'session 2', tab: { ref: 'surface:2', name: 'tab 2', workspace: 'Export', state: 'working' } }]
  let el = page(state({ cards: [card({ unseen, anyway: 'abcdef0123456789', gone: null, start: false })] }), c)
  el.$('.dlg-unseen').button('Start anyway').click()
  await settle()
  assert.deepEqual(calls, [], 'never on the first click')
  const sure = el.$('.dlg-unseen [role="alert"]')
  assert.ok(sure.text().includes('session 2') && sure.text().includes('second coordinator'), sure.text())
  sure.button('Start the coordinator anyway').click()
  await settle()
  assert.deepEqual(calls, [['start', 'export', 'abcdef0123456789']])
  calls.length = 0
  el = page(state({ cards: [card({ unseen, anyway: 'abcdef0123456789', gone: null, start: false })] }), c)
  el.$('.dlg-unseen').button('Not this project').click()
  await settle()
  assert.deepEqual(calls, [['session_unlink', { session: 'sid-2', slug: 'export' }]])
  assert.equal(page(state({ cards: [card({ unseen, anyway: null, start: false })] })).$('.dlg-unseen').button('Start anyway'), null, 'no terminal: only the words')
})

test('green whose required checks could not be read says so, and a part that waits for you is counted on the card', () => {
  const el = page(state({ cards: [card({ waits_you: ['api'], parts: [part('api', 'decision', { github: 'open', ci: 'passed', required_unknown: true })] })] }))
  assert.ok(el.$('[data-pull="passed"]').text().includes('CI is green, required checks unknown'))
  assert.ok(el.$('.dlg-card').text().includes('1 waits for you'))
})
