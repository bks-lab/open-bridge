// SPDX-License-Identifier: MIT
// Tests of what a walk through a filled cockpit at 1180 and 620 px found, no npm dependencies.
//
//   node --test scripts/tests/bridge_cockpit_walkthrough.test.mjs
//
// A tab the terminal has not started yet is a state of its own in the Chat and in the tab window, a read that failed
// says why where the screen would stand, the A2A traffic page speaks one language, and the files tab claims nothing
// about records it still reads. What only a browser can see (what overlaps, what runs out of the page) is in
// test_cockpit_demo_smoke.py.
import test from 'node:test'
import assert from 'node:assert/strict'
import { cockpitState, loadCockpit, mount, recorder, waitFor } from './cockpit_render.mjs'

const { html, render, views, logic, text, mock } = await loadCockpit()
const en = text.TABLES.en
const de = text.TABLES.de
const NOW = new Date(2026, 11, 14, 12, 0, 0).getTime()
const { RoomsPage } = views.rooms
const UNSTARTED = { ok: true, ref: 'surface:12', name: 'demo-task research', state: 'waiting', workspace: 'Demo', at_ms: NOW, unstarted: true }

// ---------------------------------------------------------------- a tab the terminal has not started

test('screenPoll: a tab not started yet is read seldom, keeps one object, and is back at the fast pace once it runs', () => {
  const { screenPoll, SCREEN_POLL_MS, SCREEN_POLL_MAX_MS, SCREEN_UNSTARTED_MS } = logic
  assert.ok(SCREEN_UNSTARTED_MS > SCREEN_POLL_MAX_MS)
  const a = screenPoll(null, UNSTARTED)
  assert.equal(a.screen, UNSTARTED)
  assert.equal(a.delay, SCREEN_UNSTARTED_MS)
  const b = screenPoll(UNSTARTED, { ...UNSTARTED, at_ms: NOW + 10000 }, a.delay)
  assert.equal(b.screen, UNSTARTED, 'the held object stays, so the view does not render again')
  assert.equal(b.delay, SCREEN_UNSTARTED_MS)
  const runs = { ref: 'surface:12', text: '> hi', hash: 'aa11' }
  const c = screenPoll(UNSTARTED, runs, b.delay)
  assert.equal(c.screen, runs)
  assert.equal(c.delay, SCREEN_POLL_MS)
})

// the small DOM has no focus and no querySelector of its own; the tab window takes the focus as it opens
const proto = Object.getPrototypeOf(document.body)
proto.focus ??= function focus() { document.activeElement = this }
proto.querySelector ??= function querySelector(sel) { return this.$(sel) }

/** `vnodeOf` mounted on surface:12, whose screen reads answer what `answer()` gives */
function shown(vnodeOf, answer, ui) {
  const saved = document.visibilityState
  document.visibilityState = 'visible'
  const rec = recorder()
  const own = { calls: rec.calls, tabScreen: async () => answer(), tabHistory: async () => ({ ok: true, data: null }) }
  const c = new Proxy(own, { get: (o, prop) => (prop in o ? o[prop] : rec[prop]) })
  const el = mount(vnodeOf(cockpitState(NOW, { ui }), c))
  return { el, c, done: () => { render(null, el); document.visibilityState = saved } }
}
const chat = answer => shown((s, c) => html`<${RoomsPage} s=${s} c=${c} />`, answer, { room: { kind: 'tab', id: 'surface:12' }, tabView: null })
const dialog = answer => shown((s, c) => html`<${views.tabs.TabView} s=${s} c=${c} />`, answer, { tabView: 'surface:12' })
const acts = c => c.calls.filter(x => x[0] === 'act')

test('the Chat says a tab was not started yet, offers the way to it and nothing that types into it', async () => {
  const { el, c, done } = chat(() => ({ ok: true, data: UNSTARTED }))
  try {
    await waitFor(() => el.$('.screen-note.is-unstarted'))
    const note = el.$('.screen-note.is-unstarted')
    assert.ok(note.text().includes(en.tabUnstarted))
    assert.equal(el.$('.tabview-live').text(), en.tabUnstartedWord)
    assert.ok(!el.$('.tabview-live').hasClass('is-live'))
    assert.ok(!el.text().includes(en.loading), 'nothing loads for ever')
    assert.equal(el.$('.term-input'), null, 'no keyboard for a tab that does not run')
    assert.equal(el.$('.answer'), null, 'no answers that could not arrive')
    for (const word of [en.tools.commands, en.tools.write, en.tools.keys]) {
      assert.ok(el.$$('.tool').find(b => b.getAttribute('aria-label') === word).hasAttribute('disabled'), word)
    }
    note.button(en.reply.openTab).click()
    assert.deepEqual(acts(c).at(-1), ['act', 'tab_jump', { tab_ref: 'surface:12' }])
  } finally { done() }
})

test('the tab window says the same and shows no box to write into', async () => {
  const { el, c, done } = dialog(() => ({ ok: true, data: UNSTARTED }))
  try {
    await waitFor(() => el.$('.screen-note.is-unstarted'))
    assert.equal(el.$$('textarea').length, 0)
    el.$('.screen-note').button(en.reply.openTab).click()
    assert.deepEqual(acts(c).at(-1), ['act', 'tab_jump', { tab_ref: 'surface:12' }])
  } finally { done() }
})

test('a screen that cannot be read says why in its own place, a word in the head, and does not claim to load', async () => {
  const why = 'driver example failed (exit 1): example_driver: read-screen failed: Error: no such surface, and a long tail behind it'
  const { el, done } = chat(() => ({ ok: false, error: { code: 'unreadable', message: why } }))
  try {
    await waitFor(() => el.$('.screen-note'))
    assert.equal(el.$('.tabview-live').text(), en.tabViewFailedWord)
    assert.equal(el.$('.tabview-live').getAttribute('title'), en.tabViewFailed(why))
    assert.equal(el.$('.screen-note').text(), en.tabViewFailed(why))
    assert.ok(!el.$('.tabview-head').text().includes('example_driver'))
    assert.ok(!el.text().includes(en.loading))
  } finally { done() }
})

test('the lists say of a tab not started what it is, never that its question cannot be read', () => {
  const tab = { ref: 'surface:12', state: 'waiting', name: 'research', last: '', ask: null, unstarted: true, live: true }
  const line = tab => mount(html`<div><${views.reply.AskLine} tab=${tab} /></div>`).text()
  assert.equal(line(tab), en.tabUnstarted)
  assert.equal(line({ ...tab, unstarted: false }), en.reply.unreadable)
  assert.equal(line({ ...tab, last: 'Three sources found' }), 'Three sources found', 'its last words, where they are known')
  // the one answer that helps is the way to the tab: a key or words would not arrive
  const s = cockpitState(NOW)
  for (const state of ['waiting', 'needs-you']) {
    const got = logic.replyOptions({ ...tab, state }, s, en)
    assert.deepEqual(got.buttons.map(b => b.verb), ['tab_jump'], state)
    assert.equal(got.textBox, false)
  }
})

test('the demo carries the flag for every tab, as the server gives it', async () => {
  const tr = mock.createMockTransport({ lang: 'en', latency: 0 })
  const st = (await tr.get('/api/state')).data
  assert.ok(st.tabs.tabs.length && st.tabs.tabs.every(t => t.unstarted === false))
})

// ---------------------------------------------------------------- the A2A traffic page in one language

/** Every text of a table with its path, a function called with invented values (one, and more than one) */
function words(v, path = []) {
  const at = path.join('.')
  if (typeof v === 'string') return [[at, v]]
  if (typeof v === 'function') return [[at, String(v(1, 1, 1))], [at, String(v(2, 2, 2))]]
  return v && typeof v === 'object' ? Object.entries(v).flatMap(([k, x]) => words(x, [...path, k])) : []
}

test('the A2A traffic page speaks German where German is set: no English word of the interface stays', () => {
  const left = /\b(overview|health|inbound|outbound|exchanges?|info-only|open|waiting on|share|level|trace|peers?|raw|subject|stage|log)\b/i
  // names stay names: the ids of a journal line as the search takes them, a file, a command of the skill
  const names = new Set(['log.search', 'events.rawContent', 'events.rawEvents', 'health.tableNote', 'needs.why.peer_not_declared'])
  const found = words(de.a2a).filter(([path, w]) => !names.has(path) && left.test(w))
  assert.deepEqual(found, [])
})

test('whom an exchange waits for reads as a sentence, and one of a thing is no plural', () => {
  assert.equal(`${de.a2a.waitingOn} ${de.a2a.waiting.me}`, 'wartet auf: dich')
  assert.equal(de.a2a.trace.openLabel(de.a2a.waiting.me), 'wartet auf: dich')
  assert.equal(de.a2a.trace.legend.me, 'wartet auf dich')
  assert.equal(de.a2a.kpi.meSub(1, 0), '1 Freigabe, 0 andere')
  assert.equal(de.a2a.kpi.meSub(2, 1), '2 Freigaben, 1 andere')
  assert.equal(en.a2a.kpi.meSub(1, 0), '1 approval, 0 other')
  assert.equal(de.a2a.list.exchanges(1), '1 Vorgang')
  assert.equal(de.a2a.list.exchanges(4), '4 Vorgänge')
})

// ---------------------------------------------------------------- the files tab while it reads

test('the files tab does not say there is no record while it still reads them', () => {
  const f = en.dossier.start
  const note = records => {
    const s = cockpitState(NOW, { records })
    s.work = { ...s.work, files_search: { enabled: true, block: [], left: 5 } }
    return mount(html`<${views.dossier.DossierView} s=${s} c=${recorder()} />`).$('.fs-ask-note').text()
  }
  assert.equal(note({ status: 'loading', data: null, error: null, at: 0 }), f.loading)
  assert.equal(note({ status: 'ok', data: { ok: true, total: 0, records: [] }, error: null, at: NOW }), f.noneToSend)
})
